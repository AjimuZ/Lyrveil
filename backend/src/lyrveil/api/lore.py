"""Lore routes of docs/api.md (Lore): worlds, books, entries and links, and a character's own book.

The draft route queues the text model, whose proposal the user saves through the other routes. The match route runs the
keyword matcher with no model. The import and export routes of a book read and write `lorebook_v3` files
(lyrveil.services.lorebook); an own book also takes the lore of a card of another application
(lyrveil.services.ai_card). Not in the committed OpenAPI document yet, like the persona routes:
`include_in_schema` is off until `backend/openapi.json` is regenerated with Docker.

Every route that changes a book or a link publishes `lore.updated` once the change is stored; the entry routes do not.
"""

from typing import Annotated, Any

import anyio.from_thread
from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool

from lyrveil.api.ai_card import card_file
from lyrveil.api.jobs import JobOut, job_out
from lyrveil.domain.card import LanguageCode
from lyrveil.domain.exchange import MAX_IMPORT_BYTES
from lyrveil.domain.lore import BookKind, BookStatus, ChatBookReasonKind, LoreBook, LoreEntry, LoreLink
from lyrveil.ports.events import LORE_UPDATED
from lyrveil.services.lore import LoreService
from lyrveil.services.lore_matcher import MatchReason
from lyrveil.services.story_drafts import StoryDraftService

router = APIRouter(tags=["lore"], include_in_schema=False)

# A pasted test text is a few messages at most; the bound keeps one request from holding the worker on a huge text.
MAX_MATCH_TEXT_CHARS = 20_000
MAX_LANGUAGE_CHARS = 16
# How many entries one request saves. A proposal of the text model has at most 8, and the user can add others.
MAX_ENTRIES_PER_REQUEST = 50


class BookOut(BaseModel):
    """A world or a character's own book. `character_id` is null for a world; `entry_count` is how many entries it
    holds."""

    id: str
    kind: BookKind
    character_id: str | None
    name: str
    description: str
    scan_depth: int
    token_budget: int | None
    status: BookStatus
    entry_count: int
    created_at: str
    updated_at: str


class BookList(BaseModel):
    items: list[BookOut]


class WorldImportOut(BaseModel):
    """The world a `lorebook_v3` file became, and the import report: `entries` imported, how many of them are
    `disabled`, and `items`, each with `index`, `title`, `reason`, `keys` and an Italian `detail`."""

    book: BookOut
    report: dict[str, Any]


class CardLoreReport(BaseModel):
    """How many `entries` of a card came in, how many of them are `disabled`, and how many were `left_out`."""

    entries: int
    disabled: int
    left_out: int


class CardLoreOut(BaseModel):
    """The own book that took the lore of a card, and what became of its entries."""

    book: BookOut
    report: CardLoreReport


class BookIn(BaseModel):
    """The editable fields of a book. A PUT replaces all of them; one left out takes its default. The values are not
    typed here, so the service refuses a wrong one with an Italian detail that names the field and its limit."""

    model_config = ConfigDict(extra="forbid")

    name: Any = None
    description: Any = None
    scan_depth: Any = None
    token_budget: Any = None


class EntryOut(BaseModel):
    """An entry as the editor shows it. `never_inserted` is true when its rendered line is over its block's maximum:
    the entry is stored but no prompt reads it."""

    id: str
    book_id: str
    title: str
    content: str
    keys: list[str]
    secondary_keys: list[str]
    exclude_keys: list[str]
    case_sensitive: bool
    constant: bool
    enabled: bool
    priority: int
    insertion_order: int
    note: str
    never_inserted: bool
    created_at: str
    updated_at: str


class EntryList(BaseModel):
    items: list[EntryOut]


class EntryIn(BaseModel):
    """The editable fields of an entry. A PUT replaces all of them; one left out takes its default. The values are
    not typed here, for the reason given at BookIn."""

    model_config = ConfigDict(extra="forbid")

    title: Any = None
    content: Any = None
    keys: Any = None
    secondary_keys: Any = None
    exclude_keys: Any = None
    case_sensitive: Any = None
    constant: Any = None
    enabled: Any = None
    priority: Any = None
    insertion_order: Any = None
    note: Any = None


class WorldIn(BookIn):
    """A world to create, with the entries it starts with. Those of one that exists change with the entry routes, so a
    PUT refuses `entries`."""

    entries: list[EntryIn] = Field(default=[], max_length=MAX_ENTRIES_PER_REQUEST)


class EntriesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entries: list[EntryIn] = Field(min_length=1, max_length=MAX_ENTRIES_PER_REQUEST)


class DraftIn(BaseModel):
    """What the text model is asked: a world, or more entries for the world `book_id`. The service checks the length of
    the description and answers 422 with an Italian detail."""

    model_config = ConfigDict(extra="forbid")

    description: str
    language: LanguageCode = "it"
    book_id: str | None = None


class LinkOut(BaseModel):
    """A world linked to one target: exactly one of the three ids is set."""

    id: str
    book_id: str
    character_id: str | None
    scenario_id: str | None
    conversation_id: str | None
    created_at: str


class LinkList(BaseModel):
    items: list[LinkOut]


class TargetLinkOut(LinkOut):
    """A link as a target's screen lists it: with the name and status of the linked world."""

    book_name: str
    book_status: BookStatus


class TargetLinkList(BaseModel):
    items: list[TargetLinkOut]


class ChatBookReasonOut(BaseModel):
    """Why a chat reads a book: the world is linked to the chat (`conversation`) or to one of its characters
    (`character`), or it is the character's own book (`own`). `link_id` is the link to remove, null for an own book; the
    character is null for a link of the chat."""

    kind: ChatBookReasonKind
    link_id: str | None
    character_id: str | None
    character_name: str | None


class ChatBookOut(BaseModel):
    """A book of a chat. `read` is false for an archived world, which no reply reads until it is restored."""

    book_id: str
    kind: BookKind
    name: str
    status: BookStatus
    entry_count: int
    read: bool
    reasons: list[ChatBookReasonOut]


class ChatBookList(BaseModel):
    items: list[ChatBookOut]


class LinkIn(BaseModel):
    """The target of a link: exactly one of the three ids. The service refuses any other count."""

    model_config = ConfigDict(extra="forbid")

    character_id: str | None = None
    scenario_id: str | None = None
    conversation_id: str | None = None


class MatchIn(BaseModel):
    """The text to try the keywords on, and the language that stems it (a code such as `it` or `en`; blank means the
    language of the book's keys)."""

    model_config = ConfigDict(extra="forbid")

    text: str = Field(max_length=MAX_MATCH_TEXT_CHARS)
    language: str | None = Field(default=None, max_length=MAX_LANGUAGE_CHARS)


class EntryMatchOut(BaseModel):
    """One entry's outcome. `reason` is `matched` or `constant` when `active`, else why it stayed inactive. The three
    keys are the texts as typed: the primary key that matched, the secondary key that matched, and the exclude key that
    deactivated the entry."""

    entry_id: str
    title: str
    active: bool
    reason: MatchReason
    matched_key: str | None
    matched_secondary_key: str | None
    excluded_key: str | None


class MatchOut(BaseModel):
    items: list[EntryMatchOut]


def _book_out(book: LoreBook) -> BookOut:
    return BookOut(
        id=book.id,
        kind=book.kind,
        character_id=book.character_id,
        name=book.name,
        description=book.description,
        scan_depth=book.scan_depth,
        token_budget=book.token_budget,
        status=book.status,
        entry_count=book.entry_count,
        created_at=book.created_at,
        updated_at=book.updated_at,
    )


def _entry_out(entry: LoreEntry) -> EntryOut:
    return EntryOut(
        id=entry.id,
        book_id=entry.book_id,
        title=entry.title,
        content=entry.content,
        keys=list(entry.keys),
        secondary_keys=list(entry.secondary_keys),
        exclude_keys=list(entry.exclude_keys),
        case_sensitive=entry.case_sensitive,
        constant=entry.constant,
        enabled=entry.enabled,
        priority=entry.priority,
        insertion_order=entry.insertion_order,
        note=entry.note,
        never_inserted=entry.never_inserted,
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


def _link_out(link: LoreLink) -> LinkOut:
    return LinkOut(
        id=link.id,
        book_id=link.book_id,
        character_id=link.character_id,
        scenario_id=link.scenario_id,
        conversation_id=link.conversation_id,
        created_at=link.created_at,
    )


def _engine(request: Request) -> Engine:
    """Returns the application's engine; startup always opens one before it serves routes."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the lore routes need a database")
    return engine


def get_service(request: Request) -> LoreService:
    return LoreService(_engine(request))


Service = Depends(get_service)


def _changed(request: Request, book_id: str) -> None:
    """Tells the open pages that a book or one of its links changed (docs/api.md, Event WebSocket). It is for the
    routes that run in a worker thread; one on the event loop publishes directly."""
    anyio.from_thread.run_sync(request.app.state.events.publish, LORE_UPDATED, {"book_id": book_id})


@router.get("/lore/worlds", response_model=BookList)
def list_worlds(
    status: BookStatus = BookStatus.ACTIVE,
    q: str | None = Query(default=None, max_length=200),
    service: LoreService = Service,
) -> BookList:
    """Lists the worlds in `status` (default active) by name. `q` keeps those whose name or description contains every
    word of it, ignoring case and accents."""
    return BookList(items=[_book_out(book) for book in service.list_worlds(status, q)])


@router.post("/lore/worlds", response_model=BookOut, status_code=201)
def create_world(body: WorldIn, request: Request, service: LoreService = Service) -> BookOut:
    """Creates an active world with its `entries`, up to 50: 422 `VALIDATION_ERROR` for a blank name or a value out of
    its limit, naming the field, and 422 `CONTENT_POLICY_BLOCKED` for a name or a description that describes a minor. An
    entry is refused as its own route does, with `Voce 2: ` before the detail of the second one, and nothing is created
    then."""
    fields = body.model_dump(exclude_none=True)
    entries = fields.pop("entries")
    book = service.create_world(fields, entries)
    _changed(request, book.id)
    return _book_out(book)


@router.post("/lore/drafts", response_model=JobOut, status_code=202)
def start_draft(body: DraftIn, request: Request) -> JobOut:
    """Queues a `story_draft` job in which the text model writes a world from `description` and answers it with `202`;
    with `book_id`, more entries for that world. The job's result (`GET /jobs/{id}`) is a proposal: nothing is written
    until the user saves it. Answers 422 `VALIDATION_ERROR` for a blank description or one over 2000 characters, 422
    `CONTENT_POLICY_BLOCKED` when it describes a minor, as the name or the description of the world, 404 for an unknown
    world, and 409 `CONFLICT` for the own book of a character, a world with 500 entries and a full queue. No job is
    queued in any of these."""
    service = StoryDraftService(_engine(request))
    return job_out(request, service.start_world(body.description, body.language, body.book_id))


@router.post("/lore/worlds/import", response_model=WorldImportOut, status_code=201)
async def import_world(
    file: Annotated[UploadFile, File()], request: Request, service: LoreService = Service
) -> WorldImportOut:
    """Creates an active world from an uploaded `lorebook_v3` file and answers `201` with it and the import report.
    Answers 413 `PAYLOAD_TOO_LARGE` over 64 MB, 422 `IMPORT_INVALID` for a file that is not UTF-8 JSON, has another
    `spec` or a known field of the wrong type, and 422 `CONTENT_POLICY_BLOCKED` naming the path of a string that
    describes a minor. Nothing is written in those cases."""
    # One byte over the limit is enough to refuse, so a larger file is never read whole into memory.
    data = await file.read(MAX_IMPORT_BYTES + 1)
    book, report = await run_in_threadpool(service.import_world, data)
    request.app.state.events.publish(LORE_UPDATED, {"book_id": book.id})
    return WorldImportOut(book=_book_out(book), report=report)


@router.get("/lore/books/{book_id}/export")
def export_book(book_id: str, service: LoreService = Service) -> Response:
    """Answers the book, a world or an own book, as a `lorebook_v3` JSON download named after it; 404 for an unknown
    book."""
    file_name, content = service.export_book(book_id)
    return Response(
        content=content,
        media_type="application/json",
        headers={"Content-Disposition": f'attachment; filename="{file_name}"'},
    )


@router.get("/lore/books/{book_id}", response_model=BookOut)
def get_book(book_id: str, service: LoreService = Service) -> BookOut:
    """Returns a world or an own book in any status; 404 when it does not exist."""
    return _book_out(service.get_book(book_id))


@router.put("/lore/books/{book_id}", response_model=BookOut)
def put_book(book_id: str, body: BookIn, request: Request, service: LoreService = Service) -> BookOut:
    """Replaces the name, description, scan depth and token budget: 404 for an unknown book and the refusals of the
    create route."""
    book = service.update_book(book_id, body.model_dump(exclude_none=True))
    _changed(request, book_id)
    return _book_out(book)


@router.post("/lore/books/{book_id}/duplicate", response_model=BookOut, status_code=201)
def duplicate_world(book_id: str, request: Request, service: LoreService = Service) -> BookOut:
    """Creates an active copy of a world with all its entries and no link, "(copia)" after its name: 404 for an unknown
    book, 409 `CONFLICT` for an own book, which follows its character, and 422 for a stored text that the content policy
    now refuses."""
    book = service.duplicate_world(book_id)
    _changed(request, book.id)
    return _book_out(book)


@router.post("/lore/books/{book_id}/archive", response_model=BookOut)
def archive_world(book_id: str, request: Request, service: LoreService = Service) -> BookOut:
    """Moves a world to the archived list: no reply reads it, and its entries and links stay for the day it is restored.
    404 for an unknown book and 409 `CONFLICT` for an own book, which follows its character. Archiving an archived world
    changes nothing."""
    book = service.set_archived(book_id, True)
    _changed(request, book_id)
    return _book_out(book)


@router.post("/lore/books/{book_id}/unarchive", response_model=BookOut)
def unarchive_world(book_id: str, request: Request, service: LoreService = Service) -> BookOut:
    """Brings an archived world back to the active list; the refusals of the archive route."""
    book = service.set_archived(book_id, False)
    _changed(request, book_id)
    return _book_out(book)


@router.delete("/lore/books/{book_id}", status_code=204)
def delete_book(book_id: str, request: Request, service: LoreService = Service) -> Response:
    """Deletes a world with its entries and links: 404 when it does not exist and 409 `CONFLICT` for an own book, which
    goes only with its character."""
    service.delete_world(book_id)
    _changed(request, book_id)
    return Response(status_code=204)


@router.get("/characters/{character_id}/lore", response_model=BookOut)
def get_character_lore(character_id: str, service: LoreService = Service) -> BookOut:
    """Returns the character's own book, creating it empty on first use; 404 when the character does not exist."""
    return _book_out(service.own_book(character_id))


@router.get("/conversations/{conversation_id}/lore", response_model=ChatBookList)
def get_conversation_lore(conversation_id: str, service: LoreService = Service) -> ChatBookList:
    """Lists the books that the replies of a chat read, each with every reason: its worlds by name, archived ones
    included, then the own books of its characters that have an entry. It creates no book. 404 for an unknown
    conversation."""
    return ChatBookList(
        items=[
            ChatBookOut(
                book_id=item.book.id,
                kind=item.book.kind,
                name=item.book.name,
                status=item.book.status,
                entry_count=item.book.entry_count,
                read=item.read,
                reasons=[
                    ChatBookReasonOut(
                        kind=reason.kind,
                        link_id=reason.link_id,
                        character_id=reason.character_id,
                        character_name=reason.character_name,
                    )
                    for reason in item.reasons
                ],
            )
            for item in service.books_of_conversation(conversation_id)
        ]
    )


@router.post("/characters/{character_id}/lore/import", response_model=CardLoreOut, status_code=201)
async def import_card_lore(character_id: str, request: Request, service: LoreService = Service) -> CardLoreOut:
    """Fills the character's own book with the lore of a Character Card of another application (multipart `file`, a PNG
    or JSON file) and answers `201` with the book and how many entries came in. Answers 404 for an unknown character,
    409 `CONFLICT` when the own book has entries, 422 `IMPORT_INVALID` for a card without an entry that can be used,
    and the refusals of `POST /characters/ai-card` for the file and its card. Nothing is written in those cases."""
    data = await card_file(request)
    book, report = await run_in_threadpool(service.import_card_lore, character_id, data)
    request.app.state.events.publish(LORE_UPDATED, {"book_id": book.id})
    return CardLoreOut(book=_book_out(book), report=CardLoreReport.model_validate(report))


@router.get("/lore/books/{book_id}/entries", response_model=EntryList)
def list_entries(
    book_id: str,
    enabled: bool | None = None,
    q: str | None = Query(default=None, max_length=200),
    service: LoreService = Service,
) -> EntryList:
    """Lists the entries of a book by `insertion_order`. `enabled` keeps the enabled or the disabled ones; `q` keeps
    those whose title, content, keys or note contains every word of it, ignoring case and accents. 404 for an unknown
    book."""
    return EntryList(items=[_entry_out(entry) for entry in service.list_entries(book_id, enabled, q)])


@router.post("/lore/books/{book_id}/entries", response_model=EntryOut, status_code=201)
def create_entry(book_id: str, body: EntryIn, service: LoreService = Service) -> EntryOut:
    """Creates an entry: 404 for an unknown book, 422 `VALIDATION_ERROR` naming the field and its limit (an empty
    content, a text over its length, more than 16 keys, a key with no stem such as `lui`), 422
    `CONTENT_POLICY_BLOCKED` for a title or content that describes a minor, and 409 `CONFLICT` for a 501st entry."""
    return _entry_out(service.create_entry(book_id, body.model_dump(exclude_none=True)))


@router.post("/lore/books/{book_id}/entries/batch", response_model=EntryList, status_code=201)
def create_entries(book_id: str, body: EntriesIn, service: LoreService = Service) -> EntryList:
    """Creates 1 to 50 entries, all or none, and lists them in the order given: the refusals of the route for one entry,
    with `Voce 2: ` before the detail when the second one is refused, and 409 `CONFLICT` when the book would go over 500
    entries."""
    entries = [entry.model_dump(exclude_none=True) for entry in body.entries]
    return EntryList(items=[_entry_out(entry) for entry in service.create_entries(book_id, entries)])


@router.get("/lore/entries/{entry_id}", response_model=EntryOut)
def get_entry(entry_id: str, service: LoreService = Service) -> EntryOut:
    """Returns one entry; 404 when it does not exist."""
    return _entry_out(service.get_entry(entry_id))


@router.put("/lore/entries/{entry_id}", response_model=EntryOut)
def put_entry(entry_id: str, body: EntryIn, service: LoreService = Service) -> EntryOut:
    """Replaces every editable field and stems the keys again: 404 for an unknown entry and the refusals of the create
    route."""
    return _entry_out(service.update_entry(entry_id, body.model_dump(exclude_none=True)))


@router.delete("/lore/entries/{entry_id}", status_code=204)
def delete_entry(entry_id: str, service: LoreService = Service) -> Response:
    """Deletes an entry; 404 when it does not exist."""
    service.delete_entry(entry_id)
    return Response(status_code=204)


@router.post("/lore/books/{book_id}/match", response_model=MatchOut)
def match_book(book_id: str, body: MatchIn, service: LoreService = Service) -> MatchOut:
    """Runs the keyword matcher on `text`, as one message, and answers every entry of the book by `insertion_order` with
    whether it is active, the key that matched or the reason it stayed inactive. It loads no model and changes nothing.
    404 for an unknown book, 422 `VALIDATION_ERROR` for a missing or over-long text."""
    return MatchOut(
        items=[
            EntryMatchOut(
                entry_id=entry.id,
                title=entry.title,
                active=result.active,
                reason=result.reason,
                matched_key=result.matched_key,
                matched_secondary_key=result.matched_secondary_key,
                excluded_key=result.excluded_key,
            )
            for entry, result in service.match(book_id, body.text, body.language)
        ]
    )


@router.get("/lore/books/{book_id}/links", response_model=LinkList)
def list_links(book_id: str, service: LoreService = Service) -> LinkList:
    """Lists what a book is linked to, oldest first; 404 when the book does not exist."""
    return LinkList(items=[_link_out(link) for link in service.list_links(book_id)])


@router.post("/lore/books/{book_id}/links", response_model=LinkOut, status_code=201)
def create_link(book_id: str, body: LinkIn, request: Request, service: LoreService = Service) -> LinkOut:
    """Links a world to exactly one character, scenario or conversation: 422 `VALIDATION_ERROR` unless one target is
    given, 404 for an unknown book or target, and 409 `CONFLICT` for an own book or a target already linked."""
    link = service.add_link(
        book_id,
        character_id=body.character_id,
        scenario_id=body.scenario_id,
        conversation_id=body.conversation_id,
    )
    _changed(request, book_id)
    return _link_out(link)


@router.get("/lore/links", response_model=TargetLinkList)
def list_target_links(
    character_id: str | None = None,
    scenario_id: str | None = None,
    conversation_id: str | None = None,
    service: LoreService = Service,
) -> TargetLinkList:
    """Lists the worlds linked to one target, oldest link first, with each world's name and status. Give exactly one of
    `character_id`, `scenario_id` and `conversation_id`: 422 `VALIDATION_ERROR` otherwise, and 404 for an unknown
    target."""
    return TargetLinkList(
        items=[
            TargetLinkOut(**_link_out(link).model_dump(), book_name=book.name, book_status=book.status)
            for link, book in service.list_target_links(
                character_id=character_id, scenario_id=scenario_id, conversation_id=conversation_id
            )
        ]
    )


@router.delete("/lore/links/{link_id}", status_code=204)
def delete_link(link_id: str, request: Request, service: LoreService = Service) -> Response:
    """Removes a link, never the world or its target; 404 when the link does not exist."""
    _changed(request, service.delete_link(link_id))
    return Response(status_code=204)
