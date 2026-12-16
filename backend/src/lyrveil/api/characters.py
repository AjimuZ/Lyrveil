"""Character routes of docs/api.md (Characters): list, create with the whole card, read and save the card, its
versions with diff and restore, duplicate, archive, purge, the tag vocabulary the Creator offers, the assisted
draft, the exchange routes (export, import and the JSON Schema of the format), the card import routes (P10.2a), the
card conversion route (P10.3), the save of an import through the create route (P10.4), the card export (P10.5a), the
load of the demo characters, and the avatar both imports queue for a character they leave without one (ADR 0066).
Not in the committed OpenAPI document yet, for the reason given in lyrveil.api.conversations.
"""

import json
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, Body, Depends, File, Query, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool

from lyrveil.api.conversations import backup_erasure
from lyrveil.api.jobs import JobOut, wake_worker
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.characters import CharacterSummary, StoredCharacter, VersionSummary
from lyrveil.domain.errors import ValidationFailedError
from lyrveil.domain.exchange import MAX_IMPORT_BYTES, json_schema
from lyrveil.images.tags import CARD_CATEGORIES, load_vocabulary
from lyrveil.media.store import MediaStore
from lyrveil.services.card_conversion import CardConversionService
from lyrveil.services.card_export import CardExportService
from lyrveil.services.card_import import CardImportService, ImportView
from lyrveil.services.card_roundtrip import EmbeddedLyrveil
from lyrveil.services.character_creator import CharacterCreatorService
from lyrveil.services.character_exchange import CharacterExchangeService
from lyrveil.services.characters import CharacterService
from lyrveil.services.demo_characters import DemoCharacterService
from lyrveil.services.import_avatar import queue_missing_avatar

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


class CreatedCharacterOut(CharacterOut):
    """The character a create made. `avatar_job` is the avatar drawing queued for a saved import that left the
    character without an avatar (ADR 0066); null for a character made in the Creator, for an import that brought its
    avatar, and when the queue was full."""

    avatar_job: JobOut | None = None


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


class CardPreviewOut(BaseModel):
    name: str
    nickname: str
    creator: str
    version: str
    tags: list[str]
    creator_notes: str
    system_prompt: str
    post_history_instructions: str
    greeting_count: int
    has_avatar: bool
    has_lorebook: bool


class ConversionOut(BaseModel):
    """The `card_conversion` job of an import: its state, its failure and, once it completed, its result."""

    job_id: str
    status: str
    error_code: str | None
    error_detail: str | None
    result: dict[str, Any] | None


class EmbeddedLyrveilOut(BaseModel):
    """The Lyrveil card embedded in an imported card, already validated: the card to preselect, whether the file's text
    still matches it, and the texts that were edited elsewhere."""

    text_matches: bool
    changed_fields: list[str]
    card: dict[str, Any]


class CardImportOut(BaseModel):
    """An import of docs/api.md (Character cards). `direct_draft` and `report` hold the direct mapping (null only for a
    row stored before P10.2b), `embedded_lyrveil` is null for a card without a usable Lyrveil card, and
    `conversion_job_id` and `conversion` until a conversion starts."""

    id: str
    status: str
    format: str
    container: str
    source_sha256: str
    preview: CardPreviewOut
    direct_draft: dict[str, Any] | None
    report: dict[str, Any] | None
    embedded_lyrveil: EmbeddedLyrveilOut | None
    conversion_job_id: str | None
    conversion: ConversionOut | None
    expires_at: str


class DemoOut(BaseModel):
    """The demo characters a load created, and the full names it skipped as already loaded."""

    created: list[CharacterOut]
    skipped: list[str]


class DraftBody(BaseModel):
    """The length limit is checked by the service, which answers 422 with an Italian detail."""

    model_config = ConfigDict(extra="forbid")

    description: str
    character_id: str | None = None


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


def _queue_avatar(request: Request, character_id: str) -> JobOut | None:
    """Queues the avatar of `character_id`, which an import has just created, when it has none, wakes the worker and
    returns the job; returns None when the character has an avatar or the queue is full. Needs a worker thread, as
    wake_worker does."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    job = queue_missing_avatar(engine, request.app.state.media, character_id)
    if job is None:
        return None
    wake_worker(request)
    return JobOut(id=job.id, kind=job.kind, status=job.status, queue_position=job.queue_position)


def _embedded_out(embedded: EmbeddedLyrveil) -> EmbeddedLyrveilOut:
    return EmbeddedLyrveilOut(
        text_matches=embedded.text_matches,
        changed_fields=list(embedded.changed_fields),
        card=embedded.card.model_dump(mode="json"),
    )


def _import_out(view: ImportView) -> CardImportOut:
    stored = view.stored
    return CardImportOut(
        id=stored.id,
        status=stored.status,
        format=stored.format,
        container=stored.container,
        source_sha256=stored.source_sha256,
        preview=CardPreviewOut(**asdict(view.preview)),
        direct_draft=None if stored.direct_draft_json is None else json.loads(stored.direct_draft_json),
        report=None if stored.report_json is None else json.loads(stored.report_json),
        embedded_lyrveil=None if view.embedded is None else _embedded_out(view.embedded),
        conversion_job_id=stored.conversion_job_id,
        conversion=None if view.conversion is None else ConversionOut(**asdict(view.conversion)),
        expires_at=stored.expires_at,
    )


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
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    return CharacterService(engine, media=request.app.state.media, erasure=backup_erasure(request, engine))


Service = Depends(get_service)


def get_exchange(request: Request) -> CharacterExchangeService:
    """Returns the exchange service on the application's engine and media store."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    media: MediaStore = request.app.state.media
    return CharacterExchangeService(engine, media)


Exchange = Depends(get_exchange)


def get_card_imports(request: Request) -> CardImportService:
    """Returns the card import service on the application's engine and media store."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    media: MediaStore = request.app.state.media
    return CardImportService(engine, media)


CardImports = Depends(get_card_imports)


def get_card_exports(request: Request) -> CardExportService:
    """Returns the card export service on the application's engine and media store."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    media: MediaStore = request.app.state.media
    return CardExportService(engine, media)


CardExports = Depends(get_card_exports)


@router.get("", response_model=CharacterList)
def list_characters(
    status: str = "active", q: str | None = Query(default=None, max_length=200), service: CharacterService = Service
) -> CharacterList:
    """Lists the characters in `status` (`active` by default, or `archived`), newest update first. `q` keeps those whose
    full name contains it, ignoring case. Answers 422 for another status."""
    return CharacterList(items=[_out(item) for item in service.list_characters(status, q)])


@router.post("", response_model=CreatedCharacterOut, status_code=201)
def create_character(
    body: Annotated[dict[str, Any], Body()],
    request: Request,
    service: CharacterService = Service,
    card_imports: CardImportService = CardImports,
) -> CreatedCharacterOut:
    """Creates an active character from a card. The body is either `{"identity": {...}, "traits": [...],
    "communication": {...}, "visual": {...}}` or the flat form with the identity fields at the top level; only the first
    name and the age are required. Answers 422 `VALIDATION_ERROR` with an Italian detail for an age under 18 or over
    120, an empty name, a value outside the closed lists, an unknown field, a slot tag the vocabulary lacks or an outfit
    with a reserved key, and 422 `CONTENT_POLICY_BLOCKED`, naming the field, when a text describes a minor.

    With `import_id` (beside the card, in either form) the card is the reviewed draft of that card import, and the save
    is one transaction: the character at version 1 with actor `import`, the source card, the avatar of the import and,
    unless `create_scenarios` is `false` (default `true`), the scenarios of its greetings. The import becomes `saved`.
    When the import brought no avatar, the drawing of one is then queued and answered as `avatar_job` (ADR 0066); a
    full queue leaves it null and the character saved. Also answers 404 `NOT_FOUND` for an unknown import and 409
    `CONFLICT` for one that was saved or has expired; a blank or non-text `import_id` or a non-boolean
    `create_scenarios` is 422 `VALIDATION_ERROR`."""
    fields = dict(body)
    import_id = fields.pop("import_id", None)
    create_scenarios = fields.pop("create_scenarios", None)
    if import_id is None:
        if create_scenarios is not None:
            raise ValidationFailedError("«create_scenarios» richiede «import_id».")
        return CreatedCharacterOut(**_out(service.create(_as_card(fields))).model_dump())
    if not isinstance(import_id, str) or not import_id.strip():
        raise ValidationFailedError("Il campo «import_id» non è valido.")
    if create_scenarios is not None and not isinstance(create_scenarios, bool):
        raise ValidationFailedError("Il campo «create_scenarios» deve essere vero o falso.")
    created = card_imports.save(import_id.strip(), _as_card(fields), create_scenarios=create_scenarios is not False)
    return CreatedCharacterOut(**_out(created).model_dump(), avatar_job=_queue_avatar(request, created.id))


@router.post("/drafts", response_model=JobOut, status_code=202)
def start_draft(body: DraftBody, request: Request) -> JobOut:
    """Queues a `character_draft` job that drafts a card from `description` and answers it with `202`. The job's result
    (`GET /jobs/{id}`) holds the card to review; no character is written until the user saves it. With `character_id`
    the draft rewrites that character's card and keeps its locked traits and visual fields. Answers 422
    `VALIDATION_ERROR` for a blank description or one over 2000 characters, 422 `CONTENT_POLICY_BLOCKED` when the
    description describes a minor (no job is queued), 404 `NOT_FOUND` for an unknown character and 409 `CONFLICT` when
    the queue is full."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    job = CharacterCreatorService(engine).start_draft(body.description, body.character_id)
    wake_worker(request)
    return JobOut(id=job.id, kind=job.kind, status=job.status, queue_position=job.queue_position)


@router.post("/import", response_model=ImportOut, status_code=201)
async def import_character(
    file: Annotated[UploadFile, File()], request: Request, exchange: CharacterExchangeService = Exchange
) -> ImportOut:
    """Creates a new active character, at version 1 with actor `import`, from an uploaded `.lyrveil-character.json`
    file, and stores its images. It never overwrites a character. Answers `201`; `assets_without_data` counts listed
    assets that carried no bytes. When the file leaves the character without an avatar, the drawing of one is then
    queued and answered as `avatar_job` (ADR 0066); a full queue leaves it null and the character imported. Answers 413
    `PAYLOAD_TOO_LARGE` over 64 MB and 422 `IMPORT_INVALID`, with an Italian detail, for a file that is not valid JSON,
    is of another or a newer format, breaks the card rules (an age under 18 among them), holds an unknown field or has
    an image whose hash or bytes are wrong, and 422 `CONTENT_POLICY_BLOCKED` when a text of the card describes a minor.
    Nothing is written then."""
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


@router.post("/imports", response_model=CardImportOut, status_code=201)
async def import_card(
    file: Annotated[UploadFile, File()], card_imports: CardImportService = CardImports
) -> CardImportOut:
    """Reads a V1, V2 or V3 character card (JSON, or PNG or APNG with a `ccv3` or `chara` chunk) and answers `201` with
    the stored import: the parsed card is kept unchanged with the file's SHA-256, the avatar of a PNG card is staged
    re-encoded, and no character is written. The card is only read; no remote `uri` is fetched. Answers 413
    `PAYLOAD_TOO_LARGE` over 64 MB (or for an avatar over the upload limits), 415 `UNSUPPORTED_MEDIA` for a file that is
    neither JSON nor PNG, a CHARX archive included, 422 `IMPORT_INVALID` for a broken chunk, base64 or JSON or a missing
    or unknown `spec`, and 422 `CONTENT_POLICY_BLOCKED` naming the source path when a string describes a minor. Nothing
    is stored in those cases. A card with `extensions.lyrveil` also answers `embedded_lyrveil` with the validated native
    card; one whose hash matches but whose embedded card breaks a card rule is 422 `IMPORT_INVALID` as a whole."""
    data = await file.read(MAX_IMPORT_BYTES + 1)
    return _import_out(await run_in_threadpool(card_imports.import_file, data))


@router.get("/imports/{import_id}", response_model=CardImportOut)
def read_card_import(import_id: str, card_imports: CardImportService = CardImports) -> CardImportOut:
    """Returns the import with its preview. Answers 404 `NOT_FOUND` for an unknown import and for one that expired
    unsaved. Declared before `/{character_id}`, so "imports" is no id."""
    return _import_out(card_imports.get(import_id))


@router.post("/imports/{import_id}/conversion", response_model=JobOut, status_code=202)
def start_card_conversion(import_id: str, request: Request) -> JobOut:
    """Queues a `card_conversion` job that has the text model write the import's card as a draft in Italian, and answers
    it with `202`. The card text is not read here. `GET /characters/imports/{id}` shows the job's state and result, and
    the job fails with `CARD_TOO_LONG` before any generation when the card leaves too little room in the context.
    Answers 404 `NOT_FOUND` for an unknown or expired import and 409 `CONFLICT` for a saved import, while a conversion
    of the same import is queued or running, and when the queue is full."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    job = CardConversionService(engine).start(import_id)
    wake_worker(request)
    return JobOut(id=job.id, kind=job.kind, status=job.status, queue_position=job.queue_position)


@router.get("/imports/{import_id}/source")
def read_card_import_source(import_id: str, card_imports: CardImportService = CardImports) -> Response:
    """Returns the parsed card of the import exactly as it was stored. Answers 404 `NOT_FOUND` as the import route."""
    return Response(content=card_imports.source_json(import_id), media_type="application/json")


@router.delete("/imports/{import_id}", status_code=204)
def discard_card_import(import_id: str, card_imports: CardImportService = CardImports) -> Response:
    """Discards an unsaved import and its staged avatar. Answers 204, 404 `NOT_FOUND` for an unknown import and 409
    `CONFLICT` for one that was saved as a character."""
    card_imports.discard(import_id)
    return Response(status_code=204)


@router.post("/demo", response_model=DemoOut, status_code=201)
def load_demo_characters(request: Request) -> DemoOut:
    """Adds the original demo characters that are not loaded yet, as new active characters flagged `is_demo`, and
    answers `201` with the ones created and the names skipped because a demo of that name exists. It never overwrites
    or changes an existing character, so calling it twice adds nothing the second time."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the character routes need a database")
    result = DemoCharacterService(engine, request.app.state.media).load()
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


@router.put("/{character_id}", response_model=CharacterDetail)
def save_character(
    character_id: str, body: Annotated[dict[str, Any], Body()], service: CharacterService = Service
) -> CharacterDetail:
    """Saves the whole card, in the same two forms as the create route. It creates a version when anything changed and
    answers the character; a card equal to the stored one creates none. The locks in the body are the new locks. Answers
    404 `NOT_FOUND` for an unknown character and 422 `VALIDATION_ERROR` or `CONTENT_POLICY_BLOCKED` as the create route
    does."""
    return _detail(service.update(character_id, _as_card(body)))


@router.get("/{character_id}/source")
def read_character_source(character_id: str, card_imports: CardImportService = CardImports) -> Response:
    """Returns the card an imported character came from, exactly as it was stored. Answers 404 `NOT_FOUND` for an
    unknown character and for one that was not imported from a card."""
    return Response(content=card_imports.character_source_json(character_id), media_type="application/json")


@router.get("/{character_id}/card")
def export_card(
    character_id: str,
    card_format: Annotated[str, Query(alias="format")] = "v3json",
    scenario_ids: Annotated[list[str] | None, Query()] = None,
    cards: CardExportService = CardExports,
) -> Response:
    """Returns the character as a Character Card, sent as a download named after its first name. `format` is `v3json`
    (the default), `v2json` or `png`: the PNG is the primary avatar with a `ccv3` and a `chara` chunk. The free text is
    rendered from the current card, `extensions.lyrveil` holds the complete native card, and an imported character keeps
    its source's unknown `extensions` keys, tags, creator, creator notes, source, version and creation date.
    `scenario_ids`, repeated or separated by commas, picks the scenarios that become `scenario`, `first_mes` and the
    alternate greetings. Conversations, memories, personas, other images and the user's name are never included. Answers
    404 `NOT_FOUND` for an unknown character or scenario, 409 `CONFLICT` for `png` without a primary avatar and 422
    `VALIDATION_ERROR` for another format."""
    ids = [item.strip() for value in scenario_ids or [] for item in value.split(",") if item.strip()]
    exported = cards.export(character_id, card_format, ids)
    return Response(
        content=exported.content,
        media_type=exported.media_type,
        headers={"Content-Disposition": f'attachment; filename="{exported.file_name}"'},
    )


@router.get("/{character_id}/export")
def export_character(
    character_id: str, include_assets: bool = False, exchange: CharacterExchangeService = Exchange
) -> JSONResponse:
    """Returns the character as a `lyrveil.character` file, sent as a download named after its first name and ending in
    `.lyrveil-character.json`. The assets are listed with their media type and SHA-256; with `include_assets=true` they
    also carry their bytes in `data_base64`. Conversations and memories are never included. Answers 404 `NOT_FOUND` for
    an unknown character."""
    exported = exchange.export(character_id, include_assets)
    return JSONResponse(
        exported.document, headers={"Content-Disposition": f'attachment; filename="{exported.file_name}"'}
    )


@router.post("/{character_id}/duplicate", response_model=CharacterOut, status_code=201)
def duplicate_character(character_id: str, service: CharacterService = Service) -> CharacterOut:
    """Creates an active character with a copy of the card, named "<first name> (copia)", at version 1 with actor
    `duplicate`. No conversation, memory or older version is copied. Answers 404 `NOT_FOUND` for an unknown
    character and 422 `CONTENT_POLICY_BLOCKED` when the stored card holds text the content guard refuses today."""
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
