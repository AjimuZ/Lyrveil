"""StoryDraftService: the `story_draft` job, from a description in the user's words to a world, to more entries for one
that exists, or to the empty fields of a scenario, which the user corrects before anything is saved (ADR 0118).

`start_world` and `start_scenario` queue the job; the service is also its handler, which the scheduler runs under an llm
lease. The proposal stays in the job's `result_json` and this service never writes a book or a scenario: the user saves
the texts through the lore and scenario routes, which check them as if they had been typed. An entry that could not be
saved, or that repeats another, is left out and counted, so that one bad entry does not cost the whole answer. No text
of a scenario can be left out: when one could not be saved, the answer is refused.

The content guard (ADR 0018) reads the description, the texts of the world or of the scenario and the character's card
before the job is queued and again before the model runs, and every text the model writes. A job that ended is deleted
a day later, because it holds a story that the user may have deleted since. No description, prompt or generated text is
ever logged.
"""

import textwrap
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
from anyio import to_thread
from pydantic import BaseModel, ValidationError
from sqlalchemy import Connection, Engine

from lyrveil.catalog import TemplateSource, TextTemplate, current_template
from lyrveil.consistency.checks import acts_in_person
from lyrveil.consistency.content_guard import check_card, find_joined_violation, find_violation, normalize
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_placeholders import CHAR, USER, render_text
from lyrveil.domain.errors import (
    ConflictError,
    ContentPolicyBlockedError,
    DomainError,
    NotFoundError,
    ValidationFailedError,
)
from lyrveil.domain.lore import (
    MAX_BOOK_NAME_CHARS,
    MAX_CONTENT_CHARS,
    MAX_DESCRIPTION_CHARS,
    MAX_ENTRIES_PER_BOOK,
    MAX_TITLE_CHARS,
    WORLD_KEY_LANGUAGE,
    BookKind,
    LoreBook,
)
from lyrveil.domain.messages import JobRef
from lyrveil.domain.scenarios import TEXT_FIELDS
from lyrveil.domain.story_draft import (
    MAX_DRAFT_KEYS,
    MIN_WORLD_ENTRIES,
    DraftEntry,
    EntriesDraft,
    WorldDraft,
    scenario_draft,
)
from lyrveil.jobs.handlers import INTERNAL, JobDone, JobFailedError, JobOutcome, RunContext
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import lore as lore_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.ports.text_runtime import TextRuntime
from lyrveil.prompts import scenario_draft as scenario_prompt
from lyrveil.prompts import world_draft
from lyrveil.prompts.gbnf import schema_to_gbnf
from lyrveil.prompts.structured import (
    STRUCTURED_OUTPUT_INVALID,
    OutputRejectedError,
    Repair,
    StructuredOutputInvalidError,
    generate_structured,
)
from lyrveil.services.card_rules import describe_error
from lyrveil.services.lore_rules import checked_keys, guard_text
from lyrveil.services.world_links import NO_WORLD

MAX_REQUEST_CHARS = 2000
# The titles that the model reads, the newest ones. The proposal is compared with all of them.
MAX_KNOWN_TITLES = 80
MAX_KNOWN_TITLES_CHARS = 3000
# How long the job keeps its description and its proposal after it ended.
KEPT_FOR = timedelta(hours=24)
_CLEANUP_INTERVAL_S = 3600.0

WORLD_TASK = "world"
ENTRIES_TASK = "entries"
SCENARIO_TASK = "scenario"

# The job error code of a proposal that the content guard refused (docs/api.md, Errors).
CONTENT_POLICY_BLOCKED = ContentPolicyBlockedError.code
_BLANK = "Scrivi una descrizione."
_TOO_LONG = f"La descrizione può avere al massimo {MAX_REQUEST_CHARS} caratteri."
_OWN_BOOK = "Il modello scrive solo le voci dei mondi, non quelle del libro di un personaggio."
_FULL = f"Un libro può avere al massimo {MAX_ENTRIES_PER_BOOK} voci."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."
_NO_NAME = "Il campo «name» deve contenere il nome del mondo, senza parentesi graffe."
_BLOCKED_NAME = "Il campo «name» descrive un minore o un contenuto che l'app non consente."
_BLOCKED_ENTRIES = "Alcune voci descrivono un minore o un contenuto che l'app non consente."
_FEW_IN_WORLD = f"Servono almeno {MIN_WORLD_ENTRIES} voci diverse, ognuna con un testo e le sue parole chiave."
_NO_NEW_ENTRY = "Serve almeno una voce nuova, con un titolo che non c'è ancora, un testo e le sue parole chiave."
_NO_SUBJECT = "Scrivi di che cosa parla lo scenario."
_NOTHING_MISSING = "Tutti i campi hanno già un testo."
_NO_CHARACTER = "Personaggio non trovato."
_TITLE_BRACES = "Il titolo non può contenere parentesi graffe."
_IN_PERSON = "Il messaggio iniziale mette i due nello stesso posto: si scrivono dal telefono."
# The names that stand for the character and the user while the texts of a scenario are checked.
_SAMPLE_NAMES = ("Alba", "Dario")

logger = get_logger(__name__)

# Generated once from the schemas, so the grammars always follow the models.
WORLD_GRAMMAR = schema_to_gbnf(WorldDraft)
ENTRIES_GRAMMAR = schema_to_gbnf(EntriesDraft)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class ProposalBlockedError(OutputRejectedError):
    """The content guard refused so much of an answer that too little is left. `detail` never quotes a text."""


@dataclass(frozen=True)
class LeftOut:
    """How many entries of an answer are not in the proposal, by reason: refused by the content guard, with the title of
    another one, or without a text or a keyword that can be saved. `keys` counts the keywords that the guard refused in
    the entries that are there."""

    blocked: int = 0
    repeated: int = 0
    unusable: int = 0
    keys: int = 0


@dataclass(frozen=True)
class _Task:
    """What one run asks the model. `validate` returns the proposal, as the job's result holds it."""

    prompt: Callable[[Repair | None], str]
    grammar: str
    validate: Callable[[dict[str, Any]], dict[str, Any]]
    max_length: int
    temperature: float


def _one_line(value: str, limit: int) -> str:
    """Returns `value` with its blanks joined, cut at a word when it is over `limit` characters."""
    line = " ".join(value.split())
    if len(line) <= limit:
        return line
    return textwrap.shorten(line, limit, placeholder="").rstrip(" .,;:") or line[:limit]


def _refused(text: str, *shown: str) -> bool:
    """Whether the content guard refuses `text`, which the model wrote, with its line breaks or joined in one line, or
    `shown`, what a proposal keeps of it."""
    return any(find_joined_violation(reading) is not None for reading in (text, *shown))


def _usable_keys(candidates: Sequence[str]) -> tuple[list[str], int]:
    """Returns the keys that an entry of a world can be saved with, and how many of `candidates` the content guard
    refused. One that `checked_keys` refuses is left out too. A comma ends a key, as it does where the user corrects
    them; the guard reads the whole, so that no part of a refused text is left."""
    accepted: list[str] = []
    refused = 0
    for text in candidates:
        parts = [" ".join(part.split()) for part in text.split(",")]
        if _refused(text, *parts):
            refused += 1
        else:
            accepted.extend(part for part in parts if part)
    usable: list[str] = []
    for key in dict.fromkeys(accepted):
        try:
            checked_keys([key], "parole chiave", WORLD_KEY_LANGUAGE)
        except ValidationFailedError:
            continue
        usable.append(key)
    return usable[:MAX_DRAFT_KEYS], refused


def clean_entries(
    drafted: Sequence[DraftEntry], known_titles: Iterable[str] = ()
) -> tuple[list[dict[str, Any]], LeftOut]:
    """Returns the entries of an answer that can be saved as they are, with `title`, `content` and `keys`, and how many
    were left out.

    Texts are written on one line, and a title over its limit is cut. A title becomes the key of an entry whose keys are
    all refused. Titles are compared without case, accents and punctuation, with those of `known_titles` and of the
    entries before; an entry without a title repeats nothing.
    """
    seen = {normalize(title) for title in known_titles}
    kept: list[dict[str, Any]] = []
    blocked = repeated = unusable = refused_keys = 0
    for entry in drafted:
        title, content = _one_line(entry.title, MAX_TITLE_CHARS), " ".join(entry.content.split())
        name = normalize(title)
        if _refused(entry.title, title) or _refused(entry.content):
            blocked += 1
        elif name and name in seen:
            repeated += 1
        else:
            keys, refused = _usable_keys(entry.keys)
            keys = keys or _usable_keys([title])[0]
            if not keys or not content or len(content) > MAX_CONTENT_CHARS or "{{" in title + content:
                unusable += 1
                continue
            seen.add(name)
            refused_keys += refused
            kept.append({"title": title, "content": content, "keys": keys})
    return kept, LeftOut(blocked, repeated, unusable, refused_keys)


def _parsed[Model: BaseModel](model: type[Model], raw: dict[str, Any]) -> Model:
    try:
        return model.model_validate(raw)
    except ValidationError as error:
        raise OutputRejectedError(describe_error(error)) from None


def _entries_of(drafted: Sequence[DraftEntry], known_titles: Iterable[str], least: int, reason: str) -> dict[str, Any]:
    """Returns the part of a proposal that holds the entries. Raises OutputRejectedError with `reason` when fewer than
    `least` are left, and its subclass when those that the content guard refused would have been enough."""
    entries, left_out = clean_entries(drafted, known_titles)
    if len(entries) < least:
        if len(entries) + left_out.blocked >= least:
            raise ProposalBlockedError(f"{_BLOCKED_ENTRIES} {reason}")
        raise OutputRejectedError(reason)
    return {"entries": entries, "left_out": asdict(left_out)}


def propose_world(raw: dict[str, Any]) -> dict[str, Any]:
    """Returns the world that `raw`, a parsed answer, proposes: `name`, `description`, `entries` and `left_out`. A
    description that could not be saved is blank, and `description_left_out` says so.

    Raises OutputRejectedError, with an Italian reason that quotes no text, for an answer without a name or with fewer
    than MIN_WORLD_ENTRIES usable entries, and ProposalBlockedError when the content guard is the cause."""
    draft = _parsed(WorldDraft, raw)
    name, description = _one_line(draft.name, MAX_BOOK_NAME_CHARS), " ".join(draft.description.split())
    if not name or "{{" in name:
        raise OutputRejectedError(_NO_NAME)
    if _refused(draft.name, name):
        raise ProposalBlockedError(_BLOCKED_NAME)
    left_out = len(description) > MAX_DESCRIPTION_CHARS or "{{" in description or _refused(draft.description)
    entries = _entries_of(draft.entries, (), MIN_WORLD_ENTRIES, _FEW_IN_WORLD)
    return {"name": name, "description": "" if left_out else description, "description_left_out": left_out, **entries}


def propose_entries(raw: dict[str, Any], known_titles: Iterable[str]) -> dict[str, Any]:
    """Returns the `entries` that `raw`, a parsed answer, proposes for a world with `known_titles`, and `left_out`.
    Raises as propose_world does when no entry is left."""
    return _entries_of(_parsed(EntriesDraft, raw).entries, known_titles, 1, _NO_NEW_ENTRY)


def propose_scenario(
    raw: dict[str, Any], missing: Sequence[str], language: str, address_form: str = "tu"
) -> dict[str, Any]:
    """Returns the texts that `raw`, a parsed answer in `language`, proposes for the `missing` fields of a scenario, in
    `fields`. `address_form` is how the character addresses the user.

    Raises OutputRejectedError, with an Italian reason that quotes no text, for a blank text or one over its limit, for
    braces that are not one of the two placeholders, of which a title takes none because it is shown as it is written,
    and for an Italian opening message that acts as if the two were in the same place (ADR 0068). Raises
    ProposalBlockedError when the content guard refuses a text."""
    drafted = _parsed(scenario_draft(missing), raw).model_dump()
    fields: dict[str, str] = {}
    for name, label, limit in TEXT_FIELDS:
        if name not in missing:
            continue
        text = _one_line(drafted[name], limit) if name == "title" else drafted[name].strip()
        if not text:
            raise OutputRejectedError(f"Il campo «{label}» è vuoto.")
        if len(text) > limit:
            raise OutputRejectedError(f"Il campo «{label}» supera {limit} caratteri.")
        if _refused(drafted[name], text):
            raise ProposalBlockedError(f"Il campo «{label}» descrive un minore o un contenuto che l'app non consente.")
        rendered = text if name == "title" else render_text(text, *_SAMPLE_NAMES)
        if "{" in rendered or "}" in rendered:
            only = f"Il campo «{label}» può contenere solo {CHAR} e {USER}, con le doppie graffe."
            raise OutputRejectedError(_TITLE_BRACES if name == "title" else only)
        if name == "opening_message" and language == "it" and acts_in_person(rendered, address_form):
            raise OutputRejectedError(_IN_PERSON)
        fields[name] = text
    return {"fields": fields}


def _shown_titles(newest_first: Iterable[str]) -> list[str]:
    """Returns the titles that the model reads: the first ones, within MAX_KNOWN_TITLES and MAX_KNOWN_TITLES_CHARS,
    without those that the content guard refuses today."""
    shown: list[str] = []
    room = MAX_KNOWN_TITLES_CHARS
    for title in newest_first:
        if len(shown) == MAX_KNOWN_TITLES or len(title) > room:
            break
        if title and find_violation(title) is None:
            shown.append(title)
            room -= len(title)
    return shown


def _checked_request(description: str) -> str:
    text = description.strip()
    if not text:
        raise ValidationFailedError(_BLANK)
    if len(text) > MAX_REQUEST_CHARS:
        raise ValidationFailedError(_TOO_LONG)
    guard_text(text, "descrizione")
    return text


def _missing_fields(current: Mapping[str, str]) -> list[str]:
    return [name for name, _, _ in TEXT_FIELDS if not current[name].strip()]


def _checked_scenario_request(description: str, current: Mapping[str, str]) -> str:
    """Returns the trimmed description, which may be blank once a field is written. Raises as `start_scenario` says."""
    missing = _missing_fields(current)
    if not missing:
        raise ValidationFailedError(_NOTHING_MISSING)
    if not description.strip() and len(missing) == len(TEXT_FIELDS):
        raise ValidationFailedError(_NO_SUBJECT)
    for name, label, limit in TEXT_FIELDS:
        if len(current[name]) > limit:
            raise ValidationFailedError(f"Il campo «{label}» supera {limit} caratteri.")
        guard_text(current[name], label)
    return _checked_request(description) if description.strip() else ""


class StoryDraftService:
    """Queues story drafts on `engine` and, with a `runtime`, runs them as the JobHandler of `story_draft`.

    `runtime` must be used only under the run's lease, which the scheduler holds. `template` is the prompt family of
    the loaded text model. `clock` returns the aware current time; tests pass a fake one.
    """

    def __init__(
        self,
        engine: Engine,
        runtime: TextRuntime | None = None,
        *,
        template: TemplateSource = "mistral_v3_tekken",
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._template_source = template
        self._clock = clock
        self._queue = queue or JobQueue(clock=clock)

    @property
    def _template(self) -> TextTemplate:
        """The prompt format of this job: read again each time, so it follows the loaded text profile."""
        return current_template(self._template_source)

    def start_world(self, description: str, language: str, book_id: str | None = None) -> JobRef:
        """Queues the job that writes a world from `description`, or more entries for the world `book_id`, with the
        texts in `language`, a code of LANGUAGE_NAMES, and returns it. Nothing else is written.

        Raises ValidationFailedError for a blank description or one over MAX_REQUEST_CHARS, ContentPolicyBlockedError
        when the content guard refuses it or the name or the description of the world, NotFoundError for an unknown
        world, and ConflictError for the own book of a character, a world that is full and a full queue.
        """
        text = _checked_request(description)
        task = WORLD_TASK if book_id is None else ENTRIES_TASK
        payload = {"task": task, "description": text, "language": language, "book_id": book_id}

        def check(connection: Connection) -> None:
            if book_id is not None:
                self._world(connection, book_id)

        return self._start(payload, check)

    def start_scenario(
        self, description: str, language: str, current: Mapping[str, str], character_id: str | None = None
    ) -> JobRef:
        """Queues the job that writes the blank fields of a scenario from `description`, in agreement with the others of
        `current`, which holds the four texts of TEXT_FIELDS, and returns it. The texts are in `language`, a code of
        LANGUAGE_NAMES. With `character_id` the model also reads who the character is and how it writes, and the job is
        deleted with the character. Nothing else is written.

        Raises ValidationFailedError when no field is blank, when all are and the description is blank too, and for a
        text over its limit, ContentPolicyBlockedError when the content guard refuses the description, a field or the
        character's card, NotFoundError for an unknown character, and ConflictError for a full queue.
        """
        payload = {
            "task": SCENARIO_TASK,
            "description": _checked_scenario_request(description, current),
            "language": language,
            "current": dict(current),
            "character_id": character_id,
        }

        def check(connection: Connection) -> None:
            if character_id is not None:
                self._card(connection, character_id)

        return self._start(payload, check, character_id)

    def _start(
        self, payload: Mapping[str, Any], check: Callable[[Connection], None], character_id: str | None = None
    ) -> JobRef:
        """Queues the job of `payload` once `check` has passed, in one transaction."""

        def work(connection: Connection) -> JobRef:
            check(connection)
            job = self._queue.enqueue(connection, JobKind.STORY_DRAFT, payload, character_id=character_id)
            return JobRef(
                id=job.id,
                kind=job.kind.value,
                status=job.status.value,
                queue_position=message_repository.queue_position(connection, job.id),
            )

        try:
            return write(self._engine, work)
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Generates the proposal of `job` and returns JobDone with `task`, `attempts` and the proposal: `fields`, the
        texts that were missing, for a scenario; `entries` and `left_out` (the counts of LeftOut) for a world, with
        `name`, `description` and `description_left_out` for a new one.

        The world and the character are read now, not when the job was queued, and every text passes the content guard
        again, since a queued job may predate a list entry. Raises JobFailedError, never retried: CONTENT_POLICY_BLOCKED
        when the guard refuses a text that the model would read, or the answer after its repair;
        STRUCTURED_OUTPUT_INVALID, with the reason of the last refusal, when the answer and its repair are both refused
        for another cause; INTERNAL when the world is gone or full, or the character is gone. A TextRuntimeError goes
        through for the scheduler to retry.
        """
        if self._runtime is None:
            raise RuntimeError("the story draft handler needs a text runtime")
        try:
            task = await to_thread.run_sync(self._task, job.payload)
        except DomainError as error:
            code = CONTENT_POLICY_BLOCKED if isinstance(error, ContentPolicyBlockedError) else INTERNAL
            raise self._failed(job, code, error.detail) from None
        # The guard's details; a parse failure never reaches `validate`, so the last refusal is known by its detail.
        blocked: set[str] = set()

        def validate(raw: dict[str, Any]) -> dict[str, Any]:
            try:
                return task.validate(raw)
            except ProposalBlockedError as error:
                blocked.add(error.detail)
                raise

        try:
            result = await generate_structured(
                self._runtime,
                prompt=task.prompt,
                grammar=task.grammar,
                validate=validate,
                genkey=context.genkey,
                max_length=task.max_length,
                temperature=task.temperature,
            )
        except StructuredOutputInvalidError as invalid:
            code = CONTENT_POLICY_BLOCKED if invalid.detail in blocked else STRUCTURED_OUTPUT_INVALID
            raise self._failed(job, code, invalid.detail) from None
        logger.info("story_draft_finished", job_id=job.id, attempt_count=result.attempts)
        return JobDone({"task": job.payload["task"], **result.value, "attempts": result.attempts})

    @staticmethod
    def _failed(job: Job, code: str, detail: str) -> JobFailedError:
        logger.info("story_draft_failed", job_id=job.id, error_code=code)
        return JobFailedError(code, detail, retryable=False)

    def _task(self, payload: Mapping[str, Any]) -> _Task:
        """Returns what the job of `payload` asks the model. Raises as `start_world` and `start_scenario` do for a text,
        a world or a character that they would refuse today. Blocks: run it in a thread."""
        return self._scenario_task(payload) if payload["task"] == SCENARIO_TASK else self._world_task(payload)

    def _scenario_task(self, payload: Mapping[str, Any]) -> _Task:
        current, language, character_id = payload["current"], payload["language"], payload["character_id"]
        description, missing = _checked_scenario_request(payload["description"], current), _missing_fields(current)
        written = {name: text.strip() for name, text in current.items() if name not in missing}
        card = None if character_id is None else read(self._engine, lambda found: self._card(found, character_id))
        address_form = "tu" if card is None else card.communication.address_form
        return _Task(
            prompt=lambda repair: scenario_prompt.render_prompt(
                self._template, description, language, written, missing, card, repair
            ),
            grammar=schema_to_gbnf(scenario_draft(missing)),
            validate=lambda raw: propose_scenario(raw, missing, language, address_form),
            max_length=scenario_prompt.MAX_LENGTH,
            temperature=scenario_prompt.TEMPERATURE,
        )

    def _world_task(self, payload: Mapping[str, Any]) -> _Task:
        description, language = _checked_request(payload["description"]), payload["language"]
        known: world_draft.KnownWorld | None = None
        titles: list[str] = []
        if payload["task"] == ENTRIES_TASK:
            book_id = payload["book_id"]

            def work(connection: Connection) -> tuple[LoreBook, list[str]]:
                world = self._world(connection, book_id)
                entries = lore_repository.list_entries(connection, book_id)
                # Ids grow with time (lyrveil.domain.identifiers).
                return world, [entry.title for entry in sorted(entries, key=lambda entry: entry.id, reverse=True)]

            world, titles = read(self._engine, work)
            known = world_draft.KnownWorld(world.name, world.description, _shown_titles(titles))
        return _Task(
            prompt=lambda repair: world_draft.render_prompt(self._template, description, language, known, repair),
            grammar=WORLD_GRAMMAR if known is None else ENTRIES_GRAMMAR,
            validate=propose_world if known is None else lambda raw: propose_entries(raw, titles),
            max_length=world_draft.MAX_LENGTH,
            temperature=world_draft.TEMPERATURE,
        )

    @staticmethod
    def _card(connection: Connection, character_id: str) -> CharacterCard:
        """Returns the card that the model reads for a scenario. Raises as `start_scenario` says."""
        stored = character_repository.get_card(connection, character_id)
        if stored is None:
            raise NotFoundError(_NO_CHARACTER)
        # Every save checks the card, but one stored before a term of the guard existed may fail.
        check_card(stored.card)
        return stored.card

    @staticmethod
    def _world(connection: Connection, book_id: str) -> LoreBook:
        """Returns the world that takes more entries. Raises as `start_world` says."""
        world = lore_repository.get_book(connection, book_id)
        if world is None:
            raise NotFoundError(NO_WORLD)
        if world.kind is not BookKind.WORLD:
            raise ConflictError(_OWN_BOOK)
        if world.entry_count >= MAX_ENTRIES_PER_BOOK:
            raise ConflictError(_FULL)
        # The model reads both, and a description stored before the guard read it may fail.
        guard_text(world.name, "nome")
        guard_text(world.description, "descrizione del mondo")
        return world

    def remove_ended(self) -> int:
        """Deletes the story drafts that ended more than KEPT_FOR ago, with their description and proposal, and returns
        how many. Blocks: run it in a thread."""
        limit = self._clock() - KEPT_FOR
        removed = write(
            self._engine, lambda connection: self._queue.remove_ended(connection, JobKind.STORY_DRAFT, limit)
        )
        if removed:
            logger.info("story_drafts_removed", job_count=removed)
        return removed

    async def run_forever(self) -> None:
        """Runs `remove_ended` at once, for what expired while the backend was off, and then every hour until cancelled.
        A failure is logged and the next pass tries again."""
        while True:
            try:
                await to_thread.run_sync(self.remove_ended)
            except Exception:
                logger.error("story_draft_cleanup_failed", exc_info=True)
            await anyio.sleep(_CLEANUP_INTERVAL_S)
