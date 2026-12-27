"""Character routes of docs/api.md (Characters): list, create with the whole card, read and save the card, its
versions with diff and restore, duplicate, archive, purge, the tag vocabulary the Creator offers, the assisted
draft and its tags, the portrait of a card that is not saved yet (ADR 0109), the exchange routes (export as a file or a
character picture, import and the JSON Schema of the format, ADR 0073), the load of the demo characters, the avatar an
import queues for a character it leaves without one (ADR 0066), and the translation a create or a save queues for a look
that waits for English tags (ADR 0110). Not in the committed OpenAPI document yet, for the reason given in
lyrveil.api.conversations.
"""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Body, Depends, File, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool

from lyrveil.api.conversations import backup_erasure
from lyrveil.api.jobs import JobOut, wake_worker
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_draft import DraftLanguage
from lyrveil.domain.characters import CharacterSummary, StoredCharacter, VersionSummary
from lyrveil.domain.exchange import MAX_IMPORT_BYTES, json_schema
from lyrveil.domain.messages import JobRef
from lyrveil.images.tags import CARD_CATEGORIES, load_vocabulary
from lyrveil.media.store import MediaStore
from lyrveil.services.character_creator import CharacterCreatorService
from lyrveil.services.character_exchange import CharacterExchangeService
from lyrveil.services.characters import CharacterService
from lyrveil.services.demo_characters import DemoCharacterService
from lyrveil.services.import_avatar import queue_missing_avatar
from lyrveil.services.portraits import PortraitService
from lyrveil.services.visual_profile_translation import VisualProfileTranslationService

router = APIRouter(prefix="/characters", tags=["characters"], include_in_schema=False)

# The parts of a card besides `identity`; in the flat body they sit beside the identity fields.
_CARD_SECTIONS = ("traits", "communication", "visual")


class CharacterOut(BaseModel):
    """A character as the lists show it. `occupation` is the card's job, null when the card has none. `avatar_url` is
    the thumbnail route of the character's primary avatar, the same one the conversation list gives, null while it has
    none."""

    id: str
    first_name: str
    last_name: str | None
    full_name: str
    age: int
    grammatical_gender: str
    primary_language: str
    status: str
    created_at: str
    updated_at: str
    occupation: str | None = None
    avatar_url: str | None = None


class CreatedOut(CharacterOut):
    """The character a create stored. `tags_job` is the translation queued because its look waits for English tags (ADR
    0110), null when it needs none or the queue was full."""

    tags_job: JobOut | None = None


class CharacterList(BaseModel):
    items: list[CharacterOut]


class CharacterDetail(BaseModel):
    id: str
    full_name: str
    status: str
    is_demo: bool
    current_version_no: int
    created_at: str
    updated_at: str
    card: CharacterCard


class SavedOut(CharacterDetail):
    """The character after a save. `tags_job` is the translation that waits for its look (ADR 0110), null when no field
    needs new tags or the queue was full."""

    tags_job: JobOut | None = None


class VersionOut(BaseModel):
    version_no: int
    change_summary: str
    actor: str
    created_at: str


class VersionList(BaseModel):
    items: list[VersionOut]


class VersionDetail(VersionOut):
    card: CharacterCard


class FieldChangeOut(BaseModel):
    field: str
    before: Any
    after: Any


class VersionDiff(BaseModel):
    from_version_no: int
    to_version_no: int
    changes: list[FieldChangeOut]


class VocabularyEntryOut(BaseModel):
    tag: str
    category: str
    aliases_it: list[str]


class VocabularyOut(BaseModel):
    items: list[VocabularyEntryOut]


class PurgePreview(BaseModel):
    conversations: int
    messages: int
    versions: int


class ImportOut(BaseModel):
    """The character an import created, with how many images it stored and how many listed assets had no bytes.
    `avatar_job` is the avatar drawing queued because the file left the character without an avatar (ADR 0066), null
    when it brought one or the queue was full."""

    character: CharacterOut
    assets_imported: int
    assets_without_data: int
    avatar_job: JobOut | None = None


class DemoOut(BaseModel):
    """The demo characters a load created, and the full names it skipped as already loaded."""

    created: list[CharacterOut]
    skipped: list[str]


class DraftBody(BaseModel):
    """The length limits and the cards are checked by the service, which answers 422 with an Italian detail. `language`
    is the one of the interface, read only beside `ai_card_text`."""

    model_config = ConfigDict(extra="forbid")

    description: str
    character_id: str | None = None
    card: dict[str, Any] | None = None
    draft_job_id: str | None = None
    ai_card_text: str | None = None
    language: DraftLanguage = "it"


class UnsavedCardBody(BaseModel):
    """The card is checked by the service, which answers 422 with an Italian detail."""

    model_config = ConfigDict(extra="forbid")

    card: dict[str, Any]
    draft_job_id: str | None = None


def _version_out(version: VersionSummary) -> VersionOut:
    return VersionOut(
        version_no=version.version_no,
        change_summary=version.change_summary,
        actor=version.actor,
        created_at=version.created_at,
    )


def _out(character: CharacterSummary) -> CharacterOut:
    return CharacterOut(
        id=character.id,
        first_name=character.first_name,
        last_name=character.last_name,
        full_name=character.full_name,
        age=character.age,
        grammatical_gender=character.grammatical_gender,
        primary_language=character.primary_language,
        status=character.status,
        created_at=character.created_at,
        updated_at=character.updated_at,
        occupation=character.occupation or None,
        avatar_url=(
            None if character.avatar_asset_id is None else f"/media/assets/{character.avatar_asset_id}/thumbnail"
        ),
    )


def _engine(request: Request) -> Engine:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    return engine


def _job_out(request: Request, job: JobRef) -> JobOut:
    """Wakes the worker for `job`, just queued, and returns it as the routes answer it. Needs a worker thread, as
    wake_worker does."""
    wake_worker(request)
    return JobOut(id=job.id, kind=job.kind, status=job.status, queue_position=job.queue_position)


def _queue_tags(request: Request, character_id: str) -> JobOut | None:
    """Queues the translation of the look of `character_id`, which a route has just stored, when a field of it waits for
    English tags, and returns the job; None when nothing waits or the queue is full."""
    job = VisualProfileTranslationService(_engine(request)).queue_waiting(character_id)
    return None if job is None else _job_out(request, job)


def _queue_avatar(request: Request, character_id: str) -> JobOut | None:
    """Queues the avatar of `character_id`, which an import has just created, when it has none, wakes the worker and
    returns the job; returns None when the character has an avatar or the queue is full."""
    job = queue_missing_avatar(_engine(request), request.app.state.media, character_id)
    return None if job is None else _job_out(request, job)


def _detail(character: StoredCharacter) -> CharacterDetail:
    identity = character.card.identity
    return CharacterDetail(
        id=character.id,
        full_name=identity.first_name if not identity.last_name else f"{identity.first_name} {identity.last_name}",
        status=character.status,
        is_demo=character.is_demo,
        current_version_no=character.current_version_no,
        created_at=character.created_at,
        updated_at=character.updated_at,
        card=character.card,
    )


def _as_card(body: dict[str, Any]) -> dict[str, Any]:
    """Returns the nested card of `body`. A body with an `identity` key already is one; otherwise it is the flat form of
    the minimal chat form, where the identity fields sit at the top level beside the card sections."""
    if "identity" in body:
        return body
    sections = {name: body[name] for name in _CARD_SECTIONS if name in body}
    return {"identity": {key: value for key, value in body.items() if key not in _CARD_SECTIONS}, **sections}


def get_service(request: Request) -> CharacterService:
    """Returns the service on the application's engine and media store; startup always opens one before it serves
    routes."""
    engine = _engine(request)
    return CharacterService(engine, media=request.app.state.media, erasure=backup_erasure(request, engine))


Service = Depends(get_service)


def get_exchange(request: Request) -> CharacterExchangeService:
    """Returns the exchange service on the application's engine and media store."""
    media: MediaStore = request.app.state.media
    return CharacterExchangeService(_engine(request), media)


Exchange = Depends(get_exchange)


def get_portraits(request: Request) -> PortraitService:
    """Returns the portrait service on the application's engine and media store."""
    return PortraitService(_engine(request), request.app.state.media)


Portraits = Depends(get_portraits)


@router.get("", response_model=CharacterList)
def list_characters(
    status: str = "active", q: str | None = Query(default=None, max_length=200), service: CharacterService = Service
) -> CharacterList:
    """Lists the characters in `status` (`active` by default, or `archived`), newest update first. `q` keeps those whose
    full name contains it, ignoring case. Answers 422 for another status."""
    return CharacterList(items=[_out(item) for item in service.list_characters(status, q)])


@router.post("", response_model=CreatedOut, status_code=201)
def create_character(
    body: Annotated[dict[str, Any], Body()],
    request: Request,
    draft_job_id: Annotated[str | None, Query()] = None,
    portrait_job_id: Annotated[str | None, Query()] = None,
    service: CharacterService = Service,
    portraits: PortraitService = Portraits,
) -> CreatedOut:
    """Creates an active character from a card. The body is either `{"identity": {...}, "traits": [...],
    "communication": {...}, "visual": {...}}` or the flat form with the identity fields at the top level; only the first
    name and the age are required. Answers 422 `VALIDATION_ERROR` with an Italian detail for an age under 18 or over
    120, an empty name, a value outside the closed lists, an unknown field, a slot tag the vocabulary lacks or an outfit
    with a reserved key, 422 `CONTENT_POLICY_BLOCKED`, naming the field, when a text describes a minor, and 422
    `REAL_PERSON_REFUSED`, naming the field, when the looks or the free tags ask for the likeness of a real person. A
    look that waits for English tags queues its translation, answered as `tags_job`. `draft_job_id` is the draft or the
    portrait the card was edited from: a text the user rewrote after it waits for new tags too. `portrait_job_id` is the
    portrait that becomes the avatar: `avatar_url` stays null when it is gone. An unknown job is ignored."""
    drafted = CharacterCreatorService(_engine(request)).drafted_look(draft_job_id)
    created = service.create(_as_card(body), drafted)
    if portrait_job_id is not None:
        created = portraits.keep(portrait_job_id, created.id) or created
    return CreatedOut(**_out(created).model_dump(), tags_job=_queue_tags(request, created.id))


@router.post("/drafts", response_model=JobOut, status_code=202)
def start_draft(body: DraftBody, request: Request) -> JobOut:
    """Queues a `character_draft` job that drafts a card from `description` and answers it with `202`. The job's result
    (`GET /jobs/{id}`) holds the card to review; no character is written until the user saves it. With `character_id`
    the description changes that character's stored card, and with `card`, in the forms of the create route, a card not
    saved yet; locked traits and visual fields stay. `draft_job_id` is the draft or the portrait that `card` was edited
    from. Answers 422 `VALIDATION_ERROR` for a blank description or one over 2000 characters and for a `card` beside a
    `character_id`, 422 `CONTENT_POLICY_BLOCKED` when the description describes a minor, 422 `REAL_PERSON_REFUSED` when
    it asks for the likeness of a real person, 422 as the create route does for a card it refuses (no job is queued in
    any of these), 404 `NOT_FOUND` for an unknown character and 409 `CONFLICT` when the queue is full.

    With `ai_card_text`, the text that `POST /characters/ai-card` gave and the user may have corrected, the draft is a
    new character written in `language`. `description`, which can be blank then, says what the user wants different, and
    the result also holds `opening` and `card_shortened`. The text is refused with the same codes, and with 422
    `VALIDATION_ERROR` beside a `card` or a `character_id`, blank or over 30,000 characters."""
    card = None if body.card is None else _as_card(body.card)
    service = CharacterCreatorService(_engine(request))
    job = service.start_draft(
        body.description,
        body.character_id,
        card,
        body.draft_job_id,
        ai_card_text=body.ai_card_text,
        language=body.language,
    )
    return _job_out(request, job)


@router.post("/drafts/tags", response_model=JobOut, status_code=202)
def start_draft_tags(body: UnsavedCardBody, request: Request) -> JobOut:
    """Queues a `character_draft` job that only writes the English tags of `card`, a card not saved yet, and answers it
    with `202`: the retry after a draft whose result has a `tags_error`. `draft_job_id` is that draft: the look fields
    that still wait for tags after it get them; without it, those with a text and no tag. The job's result has the shape
    of a draft's, and no character is written. Answers 422 as the create route does for a card it refuses, 422
    `VALIDATION_ERROR` when no field waits for tags and 409 `CONFLICT` when the queue is full."""
    service = CharacterCreatorService(_engine(request))
    return _job_out(request, service.start_tags(_as_card(body.card), body.draft_job_id))


@router.post("/portraits", response_model=JobOut, status_code=202)
def start_portrait(body: UnsavedCardBody, request: Request, portraits: PortraitService = Portraits) -> JobOut:
    """Queues an `image_request` job that draws the portrait of `card`, a card not saved yet, with a new seed, and
    answers it with `202`. `draft_job_id` is the draft or the earlier portrait that the card was edited from. The job's
    result holds `width`, `height` and `seed`, and `GET /media/portraits/{job id}/original` the picture, for 24 hours or
    until `POST /characters?portrait_job_id=` makes it an avatar. No character is written. Answers 422 as the create
    route does for a card it refuses, and 409 `CONFLICT` when the queue is full."""
    drafted = CharacterCreatorService(_engine(request)).drafted_look(body.draft_job_id)
    return _job_out(request, portraits.start(_as_card(body.card), drafted))


@router.delete("/portraits/{job_id}", status_code=204)
def discard_portrait(job_id: str, request: Request, portraits: PortraitService = Portraits) -> Response:
    """Removes a portrait that no character took, with its picture; one that is being drawn stops. Answers 404
    `NOT_FOUND` for any other id."""
    portraits.discard(job_id)
    wake_worker(request)
    return Response(status_code=204)


@router.post("/import", response_model=ImportOut, status_code=201)
async def import_character(
    file: Annotated[UploadFile, File()], request: Request, exchange: CharacterExchangeService = Exchange
) -> ImportOut:
    """Creates a new active character, at version 1 with actor `import`, from an uploaded `.lyrveil-character.json`
    file or `.lyrveil.png` character picture (ADR 0073), and stores its images; a picture's image becomes the primary
    avatar. It never overwrites a character. Answers `201`; `assets_without_data` counts listed assets that carried no
    bytes. When the file leaves the character without an avatar, the drawing of one is then queued and answered as
    `avatar_job` (ADR 0066); a full queue leaves it null and the character imported. Answers 413 `PAYLOAD_TOO_LARGE`
    over 64 MB and 422 `IMPORT_INVALID`, with an Italian detail, for a file that is not valid JSON or a valid picture,
    a picture with no character or with two, or whose document flags a primary avatar, a file of another or a newer
    format, one that breaks the card rules (an age under 18 among them), holds an unknown field or has an image whose
    hash or bytes are wrong, 422 `CHARACTER_CARD` for the Character Card of another application, which
    `POST /characters/ai-card` reads (ADR 0119), 422 `CONTENT_POLICY_BLOCKED` when a text of the card describes a minor,
    and 422 `REAL_PERSON_REFUSED` when its looks ask for the likeness of a real person. Nothing is written then."""
    # One byte over the limit is enough to refuse, so a larger file is never read whole into memory.
    data = await file.read(MAX_IMPORT_BYTES + 1)
    result = await run_in_threadpool(exchange.import_file, data)
    avatar_job = await run_in_threadpool(_queue_avatar, request, result.character.id)
    return ImportOut(
        character=_out(result.character),
        assets_imported=result.assets_imported,
        assets_without_data=result.assets_without_data,
        avatar_job=avatar_job,
    )


@router.post("/demo", response_model=DemoOut, status_code=201)
def load_demo_characters(request: Request) -> DemoOut:
    """Adds the original demo characters that are not loaded yet, as new active characters flagged `is_demo`, and
    answers `201` with the ones created and the names skipped because a demo of that name exists. It never overwrites
    or changes an existing character, so calling it twice adds nothing the second time."""
    result = DemoCharacterService(_engine(request), request.app.state.media).load()
    return DemoOut(created=[_out(item) for item in result.created], skipped=result.skipped)


@router.get("/format-schema")
def read_format_schema() -> JSONResponse:
    """Returns the JSON Schema of the exchange format, generated from the model the import validates with. Declared
    before `/{character_id}`, so "format-schema" is no id."""
    return JSONResponse(json_schema(), media_type="application/schema+json")


@router.get("/vocabulary", response_model=VocabularyOut)
def read_vocabulary() -> VocabularyOut:
    """Returns the tag vocabulary of the card categories, in file order: the tags the Creator offers for each identity
    slot, with the Italian words its search matches. The scene categories are left out: no card slot takes them.
    Declared before `/{character_id}`, so "vocabulary" is no id."""
    return VocabularyOut(
        items=[
            VocabularyEntryOut(tag=entry.tag, category=entry.category, aliases_it=list(entry.aliases_it))
            for entry in load_vocabulary().entries
            if entry.category in CARD_CATEGORIES
        ]
    )


@router.get("/{character_id}", response_model=CharacterDetail)
def read_character(character_id: str, service: CharacterService = Service) -> CharacterDetail:
    """Returns the character with its whole card. Answers 404 `NOT_FOUND` when no character has that id."""
    return _detail(service.get(character_id))


@router.put("/{character_id}", response_model=SavedOut)
def save_character(
    character_id: str,
    body: Annotated[dict[str, Any], Body()],
    request: Request,
    base_version: Annotated[int | None, Query(ge=1)] = None,
    draft_job_id: Annotated[str | None, Query()] = None,
    service: CharacterService = Service,
) -> SavedOut:
    """Saves the whole card, in the same two forms as the create route. It creates a version when anything changed and
    answers the character; a card equal to the stored one creates none. The locks in the body are the new locks.
    `base_version` is the version the user was editing: the English tags that the body still holds as that version had
    them take their stored value, so tags translated meanwhile are not undone. `draft_job_id` is as in the create route.
    A look that waits for English tags after the save queues its translation, answered as `tags_job`. Answers 404
    `NOT_FOUND` for an unknown character or base version and 422 `VALIDATION_ERROR`, `CONTENT_POLICY_BLOCKED` or
    `REAL_PERSON_REFUSED` as the create route does."""
    drafted = CharacterCreatorService(_engine(request)).drafted_look(draft_job_id)
    saved = _detail(service.update(character_id, _as_card(body), base_version, drafted))
    return SavedOut(**dict(saved), tags_job=_queue_tags(request, character_id))


@router.get("/{character_id}/export")
def export_character(
    character_id: str,
    include_assets: bool = False,
    file_format: Annotated[Literal["json", "png"], Query(alias="format")] = "json",
    exchange: CharacterExchangeService = Exchange,
) -> Response:
    """Returns the character as a download named after its first name. With `format=json`, the default, it is a
    `lyrveil.character` file ending in `.lyrveil-character.json`: the assets are listed with their media type and
    SHA-256, and with `include_assets=true` they also carry their bytes in `data_base64`. With `format=png` it is the
    character picture ending in `.lyrveil.png` (ADR 0073): the primary avatar as a PNG with the same document, minus
    that avatar, in its `lyrveil.character` chunk. Conversations and memories are never included. Answers 404
    `NOT_FOUND` for an unknown character, 409 `CONFLICT` for `png` without a primary avatar and 422
    `VALIDATION_ERROR` for another format."""
    if file_format == "png":
        picture = exchange.export_picture(character_id, include_assets)
        return Response(
            content=picture.content,
            media_type=picture.media_type,
            headers={"Content-Disposition": f'attachment; filename="{picture.file_name}"'},
        )
    exported = exchange.export(character_id, include_assets)
    return JSONResponse(
        exported.document, headers={"Content-Disposition": f'attachment; filename="{exported.file_name}"'}
    )


@router.post("/{character_id}/duplicate", response_model=CharacterOut, status_code=201)
def duplicate_character(character_id: str, service: CharacterService = Service) -> CharacterOut:
    """Creates an active character with a copy of the card, named "<first name> (copia)", at version 1 with actor
    `duplicate`. No conversation, memory or older version is copied. Answers 404 `NOT_FOUND` for an unknown
    character and 422 `CONTENT_POLICY_BLOCKED` or `REAL_PERSON_REFUSED` when a save would refuse the stored card
    today."""
    return _out(service.duplicate(character_id))


@router.post("/{character_id}/archive", response_model=CharacterOut)
def archive_character(character_id: str, service: CharacterService = Service) -> CharacterOut:
    """Hides the character, and its conversations, from the active lists; nothing is deleted. Archiving an archived
    character answers it unchanged. Answers 404 `NOT_FOUND` for an unknown character."""
    return _out(service.archive(character_id))


@router.post("/{character_id}/unarchive", response_model=CharacterOut)
def unarchive_character(character_id: str, service: CharacterService = Service) -> CharacterOut:
    """Shows an archived character again. Answers 404 `NOT_FOUND` for an unknown character."""
    return _out(service.unarchive(character_id))


@router.get("/{character_id}/purge-preview", response_model=PurgePreview)
def purge_preview(character_id: str, service: CharacterService = Service) -> PurgePreview:
    """Counts what a purge deletes besides the character itself. Answers 404 `NOT_FOUND` for an unknown character."""
    counts = service.purge_preview(character_id)
    return PurgePreview(conversations=counts.conversations, messages=counts.messages, versions=counts.versions)


@router.post("/{character_id}/purge", status_code=204)
def purge_character(character_id: str, service: CharacterService = Service) -> Response:
    """Deletes the character for good, with its conversations, messages, memories, versions, assets and images (their
    files after the commit), and leaves no copy in the database files or the newer backups (ADR 0063). It takes no
    body: the interface asks once. Answers 204, 404 `NOT_FOUND` for an unknown character and 409 `CONFLICT` while a
    job of the character is running; nothing is deleted in those cases."""
    service.purge(character_id)
    return Response(status_code=204)


@router.get("/{character_id}/versions", response_model=VersionList)
def list_versions(character_id: str, service: CharacterService = Service) -> VersionList:
    """Lists the versions, newest first. Answers 404 `NOT_FOUND` for an unknown character."""
    return VersionList(items=[_version_out(item) for item in service.list_versions(character_id)])


@router.get("/{character_id}/versions/{version_no}", response_model=VersionDetail)
def read_version(character_id: str, version_no: int, service: CharacterService = Service) -> VersionDetail:
    """Returns one version with its card. Answers 404 `NOT_FOUND` for an unknown character or version."""
    found = service.get_version(character_id, version_no)
    return VersionDetail(**_version_out(found.summary).model_dump(), card=found.card)


@router.get("/{character_id}/versions/{from_no}/diff/{to_no}", response_model=VersionDiff)
def diff_versions(character_id: str, from_no: int, to_no: int, service: CharacterService = Service) -> VersionDiff:
    """Compares two versions field by field: `changes` lists each dotted field path with its value in `from_no` and in
    `to_no`. Answers 404 `NOT_FOUND` for an unknown character or version."""
    changes = service.diff(character_id, from_no, to_no)
    return VersionDiff(
        from_version_no=from_no,
        to_version_no=to_no,
        changes=[FieldChangeOut(field=item.field, before=item.before, after=item.after) for item in changes],
    )


@router.post("/{character_id}/versions/{version_no}/restore", response_model=CharacterDetail)
def restore_version(character_id: str, version_no: int, service: CharacterService = Service) -> CharacterDetail:
    """Appends a new version holding the card of `version_no` and answers the character. Answers 404 `NOT_FOUND` for an
    unknown character or version, and 422 `CONTENT_POLICY_BLOCKED`, appending nothing, when the old card holds text the
    content guard refuses today."""
    return _detail(service.restore(character_id, version_no))
