"""MemoryExtractionService: the `memory_extraction` job, which turns a window of messages into conversation memories and
episodes with their sources, and the triggers that queue it (docs/memory-engine.md, Extraction pipeline): after a
reply, and when a chat goes quiet (ADR 0096).

Every job is of one member of a chat (ADR 0090): the members of a group read the same messages, each with its own cursor
and runs, and store what each remembers. A member never reads a message from before it came or from after it left (ADR
0120). A run takes the window after the member's cursor, looks up the run of that
window under the current prompt and schema version, and stops there when it is already completed. Otherwise it generates
`ExtractionResult` under the grammar of its schema with the loaded text model, validates it and repairs it once
(lyrveil.prompts.structured). Then one transaction applies the consistency rules to each memory item
(MemoryConsistencyService) and writes the memories, their sources, revisions and index rows, the episodes, the
relationship events and state update through CharacterStateManager, the run and the new cursor. Invalid output, a
runtime failure or an interruption changes no memory, no state, no message and no cursor; the job retries with the
backoff of its kind.

An item with an unknown E/P label or a source outside the window is dropped and counted; a proposed `current_topic` has
no state event and is counted as deferred: `topic_of_the_moment` reads it from the run row, for the retrieval. No
message, prompt, memory, state text or model output is ever logged; `raw_output` stays in the run row.

The same service runs `memory_reevaluation` (docs/memory-engine.md, Invalidation after message changes): the window of
the range around a changed message, read again after the cursor has passed it. It never moves the cursor, brings
invalidated memories and episodes with the same fingerprint back (MemoryConsistencyService), and leaves out the state
changes that would count twice or undo a newer state. `queue_reevaluation` queues it.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any

from anyio import to_thread
from pydantic import ValidationError
from sqlalchemy import Connection, Engine

from lyrveil.catalog import TemplateSource, TextTemplate, current_template
from lyrveil.consistency.state import LARGE_MIN_EPISODE_IMPORTANCE, one_line
from lyrveil.domain.conversations import Conversation, ConversationStatus, Member, MemberKey
from lyrveil.domain.identifiers import from_utc_text, new_id, to_utc_text
from lyrveil.domain.memory_extraction import (
    SCHEMA_VERSION,
    TARGETED_RELATIONS,
    ExtractedEpisode,
    ExtractedMemory,
    ExtractionResult,
    RelationshipEvent,
    StateUpdate,
)
from lyrveil.events.hub import EventHub
from lyrveil.jobs.handlers import INTERNAL, JobDone, JobFailedError, JobOutcome, RunContext
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.jobs.scheduler import write
from lyrveil.logs import get_logger
from lyrveil.memory.companions import Reader, as_kept_by, concerns
from lyrveil.memory.text import fingerprint, match_query
from lyrveil.memory.window import (
    CONTEXT_MESSAGES,
    ExtractionSettings,
    Window,
    WindowMessage,
    is_due,
    is_idle_due,
    least_after_quiet,
    member_hash,
    select_window,
    significant_patterns,
)
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import memory_extraction as repository
from lyrveil.persistence import personas as persona_repository
from lyrveil.persistence import relationship as state_repository
from lyrveil.persistence.memory_index import index_episode
from lyrveil.ports.text_runtime import TextRuntime, TextRuntimeError
from lyrveil.prompts import extraction
from lyrveil.prompts.extraction import ExtractionPrompt, Group, Labeled, prompt_messages, template_version
from lyrveil.prompts.gbnf import schema_to_gbnf
from lyrveil.prompts.structured import (
    STRUCTURED_OUTPUT_INVALID,
    OutputRejectedError,
    StructuredOutputInvalidError,
    StructuredResult,
    generate_structured,
)
from lyrveil.services.character_state import CharacterStateManager, StateRun
from lyrveil.services.memory_consistency import Blocked, MemoryConsistencyService, RunScope

# Generated once from the schema, so the grammar always follows the model.
EXTRACTION_GRAMMAR = schema_to_gbnf(ExtractionResult)
# The existing memories and recent episodes a prompt shows as E1..En and P1..Pn.
MAX_EXISTING_MEMORIES = 12
MAX_RECENT_EPISODES = 5
# Distinct stems of the window that look up related memories, so a long window still gives a bounded query.
MAX_QUERY_TERMS = 64
# Messages read after the cursor to find a window or decide a trigger: the 12 of a window and room for passed-over ones.
SCAN_LIMIT = 200
MAX_PARTICIPANTS = 12
MAX_PARTICIPANT_CHARS = 80
# docs/memory-engine.md (Invalidation after message changes): a re-evaluation reads this many messages on each side of
# the changed one.
REEVALUATION_SPAN = 6
# The topic of a run is still the one of the moment while its window ends at most this many messages before the newest
# one, two windows of the default size; and the runs read to find one whose messages did not change.
TOPIC_SPAN = 20
TOPIC_RUNS = 3
EPISODE_LINK = "related"
_NOT_A_RESULT = "La risposta non è un risultato di estrazione valido."

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _describe(error: ValidationError) -> str:
    """Returns the Italian detail of the first problem pydantic found. It names the field, never the value, because it
    reaches the repair prompt and the job's `error_detail`."""
    first = error.errors()[0]
    path = ".".join(str(part) for part in first["loc"])
    if not path:
        return _NOT_A_RESULT
    if first["type"] == "missing":
        return f"Manca il campo «{path}»."
    if first["type"] == "extra_forbidden":
        return f"Il campo «{path}» non è previsto."
    return f"Il campo «{path}» non è valido."


def validate_result(raw: dict[str, Any]) -> ExtractionResult:
    """Returns the parsed output as an ExtractionResult. Raises OutputRejectedError with an Italian detail when it does
    not match the schema. References and sources are checked later, item by item: a bad one drops its item, not the
    whole output."""
    try:
        return ExtractionResult.model_validate(raw)
    except ValidationError as error:
        raise OutputRejectedError(_describe(error)) from None


def topic_of_the_moment(connection: Connection, member: MemberKey, last_seq: int) -> str | None:
    """Returns what the conversation is about around the message `last_seq`, on one line, or None: the `current_topic`
    that the member's last extraction run up to there proposed.

    The run row is its only store, so what makes a state change go away must make it go too: a run whose messages are no
    longer the ones it read, after an edit, a deletion or another variant, is passed over, and so is one whose window
    ends more than TOPIC_SPAN messages earlier.
    """
    for run in repository.run_topics(connection, member, last_seq - TOPIC_SPAN, last_seq, TOPIC_RUNS):
        found = repository.messages_after(
            connection, member.conversation_id, run.from_seq - 1, limit=SCAN_LIMIT, up_to_seq=run.to_seq
        )
        window = select_window(found, run.from_seq - 1)
        if window is not None and run.window_hash in (window.hash, member_hash(window.hash, member.character_id)):
            return one_line(run.topic)
    return None


def _run_key(conversation: Conversation, member: MemberKey, window: Window) -> str:
    """Returns the hash that makes the member's run of `window` unique in the chat
    (lyrveil.memory.window.member_hash)."""
    first = member.character_id == conversation.character_id
    return window.hash if first else member_hash(window.hash, member.character_id)


def queue_extraction_if_due(
    connection: Connection,
    queue: JobQueue,
    conversation_id: str,
    settings: ExtractionSettings,
    *,
    exclude_job_id: str | None = None,
) -> list[Job]:
    """Queues a `memory_extraction` job for each member of the conversation that is due (lyrveil.memory.window.is_due),
    in the caller's write transaction, and returns them; none is due most of the times. One that left is a member until
    it has read what was written while it was there.

    Never queues for a missing or deleted conversation, nor for a member while another extraction job of it is queued
    or running (`exclude_job_id` is the run that asks, which does not count). A full queue queues nothing and raises
    nothing: the next trigger tries again.
    """
    conversation = conversation_repository.get(connection, conversation_id)
    if conversation is None or conversation.status is ConversationStatus.DELETED:
        return []
    patterns = significant_patterns(conversation.effective_language)
    queued: list[Job | None] = []
    for member in conversation.reader_keys:
        if repository.has_active_extraction_job(connection, member, exclude_job_id):
            continue
        if is_due(repository.unread_messages(connection, member, SCAN_LIMIT), settings.every_messages, patterns):
            queued.append(_enqueue_extraction(connection, queue, member))
    return [job for job in queued if job is not None]


def _enqueue_extraction(connection: Connection, queue: JobQueue, member: MemberKey) -> Job | None:
    try:
        return queue.enqueue(
            connection,
            JobKind.MEMORY_EXTRACTION,
            {},
            conversation_id=member.conversation_id,
            character_id=member.character_id,
        )
    except QueueFullError:
        logger.info("memory_extraction_not_queued", conversation_id=member.conversation_id, state="queue_full")
        return None


def idle_flush_due(connection: Connection, settings: ExtractionSettings, now: datetime) -> MemberKey | None:
    """Returns the member that is to read the last messages of its chat now because the chat went quiet
    (docs/memory-engine.md, Triggers, Idle flush), or None. Only reads.

    The chat has had no new message for `idle_flush_minutes`, and the member has enough of them unread and none still
    being produced (lyrveil.memory.window.is_idle_due). With more than one, the chat that went quiet last goes first.
    The members that persistence.memory_extraction.quiet_members leaves out are never returned.
    """
    quiet_before = to_utc_text(now - timedelta(minutes=settings.idle_flush_minutes))
    quiet = repository.quiet_members(
        connection,
        quiet_before,
        least=least_after_quiet(left=False),
        least_when_left=least_after_quiet(left=True),
    )
    for member, left in quiet:
        if is_idle_due(repository.unread_messages(connection, member, SCAN_LIMIT), left=left):
            return member
    return None


def queue_idle_flush(
    connection: Connection, queue: JobQueue, settings: ExtractionSettings, now: datetime
) -> Job | None:
    """Queues a `memory_extraction` job for the member of idle_flush_due, in the caller's write transaction, and
    returns it; None when no chat is due or the queue is full (logged).

    One at a time: the caller asks again a minute later. The check and the job are in one transaction and the job is
    what makes the member not due, so two callers never queue the same messages twice.
    """
    member = idle_flush_due(connection, settings, now)
    return None if member is None else _enqueue_extraction(connection, queue, member)


def queue_reevaluation(connection: Connection, queue: JobQueue, conversation_id: str, seq: int) -> list[Job]:
    """Queues a `memory_reevaluation` job for the messages around `seq`, one for each member that was in the
    conversation when that one was written, in the caller's write transaction, and returns them (docs/memory-engine.md,
    Invalidation after message changes, step 6).

    The range runs from `seq - REEVALUATION_SPAN` to `seq + REEVALUATION_SPAN`, cut to the messages for which the
    member was there and that its extraction has passed (up to `last_extracted_seq`): later ones are read by the next
    extraction anyway. Queues nothing for a member whose extraction has not passed `seq` or that has a queued job of the
    same range, for a missing or deleted conversation, or when the queue is full (logged).
    """
    conversation = conversation_repository.get(connection, conversation_id)
    if conversation is None or conversation.status is ConversationStatus.DELETED:
        return []
    queued = [
        _enqueue_reevaluation(connection, queue, conversation_id, member, seq)
        for member in conversation.everyone
        # The cursor of a member that came later is past the older messages, which it never read.
        if member.was_there(seq, seq)
    ]
    return [job for job in queued if job is not None]


def _enqueue_reevaluation(
    connection: Connection, queue: JobQueue, conversation_id: str, member: Member, seq: int
) -> Job | None:
    cursor = repository.cursor(connection, MemberKey(conversation_id, member.character_id))
    if seq > cursor:
        return None
    kind = JobKind.MEMORY_REEVALUATION
    first, last = member.present_between(seq - REEVALUATION_SPAN, min(seq + REEVALUATION_SPAN, cursor))
    payload = {"from_seq": first, "to_seq": last}
    if queue.has_queued(connection, kind, conversation_id, payload, member.character_id):
        return None
    try:
        return queue.enqueue(
            connection, kind, payload, conversation_id=conversation_id, character_id=member.character_id
        )
    except QueueFullError:
        logger.info("memory_reevaluation_not_queued", conversation_id=conversation_id, state="queue_full")
        return None


def _completed_before(run: repository.Run, job: Job) -> bool:
    """Tells whether a completed run ended before `job` was queued, so before the message change that queued it: what
    that run stored may have been invalidated since. A run that ended later is this job's own earlier attempt or one
    that already read the change."""
    return run.finished_at is not None and from_utc_text(run.finished_at) < job.created_at


def _reevaluation_range(job: Job) -> tuple[int, int] | None:
    """Returns the range `(from_seq, to_seq)` a `memory_reevaluation` job names, or None for a `memory_extraction` job.
    Raises JobFailedError INTERNAL, not retryable, for a range that is not two integers with
    `1 <= from_seq <= to_seq`."""
    if job.kind is not JobKind.MEMORY_REEVALUATION:
        return None
    first, last = job.payload.get("from_seq"), job.payload.get("to_seq")
    if type(first) is not int or type(last) is not int or not 1 <= first <= last:
        raise JobFailedError(INTERNAL, None, retryable=False)
    return first, last


@dataclass(frozen=True)
class _Skipped:
    """A run that needs no generation. `reason` is `conversation_deleted`, `nothing_to_extract` or
    `already_extracted`."""

    reason: str
    run_id: str | None = None


@dataclass(frozen=True)
class _Prepared:
    """A started run: its window, what its prompt shows, and the labels the model may use. `reevaluation` is true for
    a `memory_reevaluation` run, whose window lies before the cursor and never moves it. `reader` is set in a group
    only, for what the member takes from the words of the others (lyrveil.memory.companions)."""

    run_id: str
    run_attempt: int
    conversation_id: str
    character_id: str
    language: str
    window: Window
    prompt: ExtractionPrompt
    memory_refs: Mapping[str, repository.ShownMemory]
    episode_refs: Mapping[str, repository.ShownEpisode]
    reevaluation: bool = False
    reader: Reader | None = None

    @property
    def member(self) -> MemberKey:
        return MemberKey(self.conversation_id, self.character_id)


@dataclass
class _Counts:
    """What a run did with the model's items; stored in the job's result and logged. `conflict_ids` are the new
    uncertain memories that fire `memory.conflict`. `state_events` counts the history rows of the state. The
    `*_reactivated` counts are invalidated rows the run brought back. For a re-evaluation, `state_skipped` counts the
    relationship events left out because an applied row already cites one of their messages, and
    `state_update_skipped` tells that the state update was left out because applied rows cite later messages. Only
    `top_episode_importance`, the highest importance of an episode the run stored or confirmed, stays out of the
    result: it decides whether a `large` relationship change is allowed."""

    memories_added: int = 0
    memories_confirmed: int = 0
    memories_superseded: int = 0
    memories_uncertain: int = 0
    memories_reactivated: int = 0
    episodes_added: int = 0
    episodes_confirmed: int = 0
    episodes_reactivated: int = 0
    sources_added: int = 0
    state_events: int = 0
    state_skipped: int = 0
    state_update_skipped: bool = False
    dropped_items: int = 0
    blocked_items: int = 0
    deferred_items: int = 0
    memory_ids: list[str] = field(default_factory=list)
    conflict_ids: list[str] = field(default_factory=list)
    top_episode_importance: int = 0


class MemoryExtractionService:
    """Runs one extraction per call, as the JobHandler of `memory_extraction` and `memory_reevaluation`
    (lyrveil.jobs.handlers).

    `runtime` must be used only under the run's lease, which the scheduler holds. `template` is the prompt family of
    the loaded text model; the prompt names the user after the conversation's own persona, read in the transaction that
    selects the window (ADR 0048). `settings` gives the trigger threshold that a
    finished run checks again for the messages after its window. `events`, when given, receives `memory.conflict` for
    each conflict a committed run stored. `clock` returns the aware current time; tests pass a fake one. `zone` is the
    deployment time zone, whose calendar days bound the daily relationship change; the composition root passes
    `LYRVEIL_TZ`.
    """

    def __init__(
        self,
        engine: Engine,
        runtime: TextRuntime | None = None,
        *,
        template: TemplateSource = "mistral_v3_tekken",
        settings: ExtractionSettings | None = None,
        queue: JobQueue | None = None,
        events: EventHub | None = None,
        clock: Callable[[], datetime] = _utc_now,
        zone: tzinfo = UTC,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._template_source = template
        self._settings = settings or ExtractionSettings()
        self._queue = queue or JobQueue(clock=clock)
        self._events = events
        self._consistency = MemoryConsistencyService()
        self._state = CharacterStateManager(zone)
        self._clock = clock

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Analyzes the next window of the job's member (the chat's first one when the job names none), or for
        `memory_reevaluation` the window of the range its payload names (`{"from_seq", "to_seq"}`), and returns JobDone
        with `status` and what it stored.

        Neither window ever holds a message from before the member came or from after it left.

        `status` is `completed` (with `run_id`, `run_attempt`, `from_seq`, `to_seq`, `attempts` and the counts of
        _Counts), `already_extracted` (the window's run was completed before: no generation, the cursor moves past
        it), `nothing_to_extract`, `conversation_deleted`, or `superseded` (the window's messages changed while the
        model ran: nothing is written and the trigger is checked again). A re-evaluation reads the readable messages of
        its range up to the cursor, never moves the cursor, and generates again for a window whose run was completed
        before the job was queued, since the change that queued it may have invalidated what that run stored. After a
        completed run, publishes `memory.conflict` with `memory_id` and `conversation_id` for each id of
        `conflict_ids`. Raises JobFailedError STRUCTURED_OUTPUT_INVALID, retryable, when the output and its repair are
        both refused; a TextRuntimeError goes through for the scheduler to retry. Either way the run is recorded
        `failed` and nothing else changes. Raises INTERNAL, not retryable, for a job without a conversation or a
        re-evaluation range that is not valid.
        """
        if self._runtime is None:
            raise RuntimeError("the extraction handler needs a text runtime")
        if job.conversation_id is None:
            raise JobFailedError(INTERNAL, None, retryable=False)
        named = _reevaluation_range(job)
        prepared = await to_thread.run_sync(self._prepare, job, job.conversation_id, named)
        if isinstance(prepared, _Skipped):
            logger.info(
                "memory_extraction_skipped", job_id=job.id, conversation_id=job.conversation_id, state=prepared.reason
            )
            return JobDone({"status": prepared.reason, "run_id": prepared.run_id})
        shown = prepared.prompt
        try:
            result = await generate_structured(
                self._runtime,
                prompt=lambda repair: extraction.render_prompt(self._template, shown, repair),
                grammar=EXTRACTION_GRAMMAR,
                validate=validate_result,
                genkey=context.genkey,
                max_length=extraction.MAX_LENGTH,
                temperature=extraction.TEMPERATURE,
            )
        except StructuredOutputInvalidError as invalid:
            await to_thread.run_sync(self._fail_run, prepared.run_id, STRUCTURED_OUTPUT_INVALID, invalid.output)
            logger.info(
                "memory_extraction_failed",
                job_id=job.id,
                conversation_id=prepared.conversation_id,
                error_code=STRUCTURED_OUTPUT_INVALID,
            )
            raise JobFailedError(STRUCTURED_OUTPUT_INVALID, invalid.detail, retryable=True) from None
        except TextRuntimeError as error:
            await to_thread.run_sync(self._fail_run, prepared.run_id, error.code, None)
            raise
        outcome = await to_thread.run_sync(self._commit, job, prepared, result)
        logger.info(
            "memory_extraction_finished",
            job_id=job.id,
            conversation_id=prepared.conversation_id,
            state=str(outcome["status"]),
            memory_count=int(outcome.get("memories_added", 0)),
            superseded_count=int(outcome.get("memories_superseded", 0)),
            conflict_count=len(outcome.get("conflict_ids", [])),
            dropped_count=int(outcome.get("dropped_items", 0)),
            blocked_count=int(outcome.get("blocked_items", 0)),
            deferred_count=int(outcome.get("deferred_items", 0)),
            state_count=int(outcome.get("state_events", 0)),
            attempt_count=result.attempts,
        )
        if self._events is not None:
            for memory_id in outcome.get("conflict_ids", []):
                self._events.publish(
                    "memory.conflict", {"memory_id": memory_id, "conversation_id": prepared.conversation_id}
                )
        return JobDone(outcome)

    @property
    def _template(self) -> TextTemplate:
        """The prompt format of this job: read again each time, so it follows the loaded text profile."""
        return current_template(self._template_source)

    def _prepare(self, job: Job, conversation_id: str, named: tuple[int, int] | None) -> _Prepared | _Skipped:
        """Selects the window and starts its run in one transaction, or tells why no generation is needed. Temporary
        memories past their expiry become `expired` first, so the prompt never shows them. A window whose run was
        completed moves the cursor past it here, and the trigger is checked for what follows. `named` is the range of a
        re-evaluation, None for an extraction; it is cut again to the messages that the member was there for, since
        the job can be older than the last change of who is in the group."""
        moment = self._clock()
        now = to_utc_text(moment)

        def work(connection: Connection) -> _Prepared | _Skipped:
            conversation = conversation_repository.get(connection, conversation_id)
            if conversation is None or conversation.status is ConversationStatus.DELETED:
                return _Skipped("conversation_deleted")
            reader = conversation.member(job.character_id or conversation.character_id)
            if reader is None:
                # It left without having been there for a message, after the job was queued.
                return _Skipped("nothing_to_extract")
            member = MemberKey(conversation_id, reader.character_id)
            self._consistency.expire(connection, member, moment)
            cursor = repository.cursor(connection, member)
            if named is None:
                window = select_window(repository.unread_messages(connection, member, SCAN_LIMIT), cursor)
            else:
                first, last = reader.present_between(named[0], min(named[1], cursor))
                found = (
                    repository.messages_after(connection, conversation_id, first - 1, limit=SCAN_LIMIT, up_to_seq=last)
                    if first <= last
                    else []
                )
                window = select_window(found, first - 1)
            if window is None:
                return _Skipped("nothing_to_extract")
            run_key, version = _run_key(conversation, member, window), template_version(conversation.is_group)
            run = repository.find_run(connection, conversation_id, run_key, version, SCHEMA_VERSION)
            if run is not None and run.status == "completed" and named is None:
                repository.advance_cursor(connection, member, window.to_seq)
                queue_extraction_if_due(connection, self._queue, conversation_id, self._settings, exclude_job_id=job.id)
                return _Skipped("already_extracted", run.id)
            if run is not None and run.status == "completed" and not _completed_before(run, job):
                return _Skipped("already_extracted", run.id)
            if run is None:
                run_id, run_attempt = new_id(), 1
                repository.insert_run(
                    connection,
                    run_id=run_id,
                    member=member,
                    window=window,
                    window_hash=run_key,
                    prompt_version=version,
                    schema_version=SCHEMA_VERSION,
                    now=now,
                )
            else:
                run_id, run_attempt = run.id, run.attempt + 1
                repository.restart_run(connection, run_id, window)
            character = conversation_repository.find_profile(connection, member.character_id)
            assert character is not None, "a conversation's character cannot be removed while the chat exists"
            language = conversation.effective_language
            existing = _existing(connection, member, window, language)
            state = self._state.current(connection, member)
            episodes = repository.recent_episodes(connection, member, MAX_RECENT_EPISODES)
            context = repository.context_before(
                connection, conversation_id, window.from_seq, CONTEXT_MESSAGES, after_seq=reader.joined_seq
            )
            memory_refs = {f"E{number}": memory for number, memory in enumerate(existing, 1)}
            episode_refs = {f"P{number}": episode for number, episode in enumerate(episodes, 1)}
            user_name = persona_repository.chat_persona(connection, conversation_id).name
            # Whoever was there for one of these messages: the group as it was, not as it is now.
            oldest = context[0].seq if context else window.from_seq
            there = [m for m in conversation.everyone if m.was_there(oldest, window.to_seq)]
            first_name, names = character.first_name, {m.character_id: m.first_name for m in there}
            others = [name for member_id, name in names.items() if member_id != member.character_id]
            prompt = ExtractionPrompt(
                user_name=user_name,
                character_name=character.full_name,
                language=language,
                existing=[
                    Labeled(ref, memory.content, uncertain=memory.status == "uncertain")
                    for ref, memory in memory_refs.items()
                ],
                episodes=[Labeled(ref, episode.title) for ref, episode in episode_refs.items()],
                context=prompt_messages(context, user_name, first_name, names),
                window=prompt_messages(window.messages, user_name, first_name, names),
                open_threads=() if state is None else state.open_threads,
                group=Group(first_name, others) if others else None,
            )
            return _Prepared(
                run_id=run_id,
                run_attempt=run_attempt,
                conversation_id=conversation_id,
                character_id=member.character_id,
                language=language,
                window=window,
                prompt=prompt,
                memory_refs=memory_refs,
                episode_refs=episode_refs,
                reevaluation=named is not None,
                reader=Reader(member.character_id, names, user_name) if others else None,
            )

        return write(self._engine, work)

    def _fail_run(self, run_id: str, error_code: str, raw_output: str | None) -> None:
        """Records the run `failed` with the error code and the refused output; nothing else is written."""
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> None:
            repository.finish_run(connection, run_id, "failed", raw_output=raw_output, error_code=error_code, now=now)

        write(self._engine, work)

    def _commit(self, job: Job, prepared: _Prepared, result: StructuredResult[ExtractionResult]) -> dict[str, Any]:
        """Writes the run's items, the completed run and the cursor in one transaction and returns the job result.

        The window is read again first: if the cursor moved or a message of the window changed while the model ran,
        the run becomes `superseded`, nothing else is written, and the trigger is checked again for the current
        messages. A re-evaluation checks its messages only, and leaves the cursor and the trigger alone.
        """
        moment = self._clock()
        now = to_utc_text(moment)
        window = prepared.window
        conversation_id = prepared.conversation_id
        base: dict[str, Any] = {
            "run_id": prepared.run_id,
            "run_attempt": prepared.run_attempt,
            "from_seq": window.from_seq,
            "to_seq": window.to_seq,
        }

        def work(connection: Connection) -> dict[str, Any]:
            moved = not prepared.reevaluation and repository.cursor(connection, prepared.member) != window.from_seq - 1
            again = repository.messages_after(
                connection, conversation_id, window.from_seq - 1, limit=SCAN_LIMIT, up_to_seq=window.to_seq
            )
            current = select_window(again, window.from_seq - 1)
            if moved or current is None or current.hash != window.hash:
                repository.finish_run(
                    connection, prepared.run_id, "superseded", raw_output=result.text, error_code=None, now=now
                )
                if not prepared.reevaluation:
                    queue_extraction_if_due(
                        connection, self._queue, conversation_id, self._settings, exclude_job_id=job.id
                    )
                return {"status": "superseded", **base}
            counts = self._apply(connection, prepared, result.value, moment)
            repository.finish_run(
                connection, prepared.run_id, "completed", raw_output=result.text, error_code=None, now=now
            )
            if not prepared.reevaluation:
                repository.advance_cursor(connection, prepared.member, window.to_seq)
                queue_extraction_if_due(connection, self._queue, conversation_id, self._settings, exclude_job_id=job.id)
            outcome: dict[str, Any] = {
                "status": "completed",
                **base,
                "attempts": result.attempts,
                "memories_added": counts.memories_added,
                "memories_confirmed": counts.memories_confirmed,
                "memories_superseded": counts.memories_superseded,
                "memories_uncertain": counts.memories_uncertain,
                "memories_reactivated": counts.memories_reactivated,
                "episodes_added": counts.episodes_added,
                "episodes_confirmed": counts.episodes_confirmed,
                "episodes_reactivated": counts.episodes_reactivated,
                "sources_added": counts.sources_added,
                "state_events": counts.state_events,
                "dropped_items": counts.dropped_items,
                "blocked_items": counts.blocked_items,
                "deferred_items": counts.deferred_items,
                "memory_ids": counts.memory_ids,
                "conflict_ids": counts.conflict_ids,
            }
            if prepared.reevaluation:
                outcome["state_skipped"] = counts.state_skipped
                outcome["state_update_skipped"] = counts.state_update_skipped
            return outcome

        return write(self._engine, work)

    def _apply(self, connection: Connection, prepared: _Prepared, result: ExtractionResult, now: datetime) -> _Counts:
        """Applies the items of `result` that the pipeline stores and counts the rest. Requires the caller's write
        transaction.

        A re-evaluation reads messages whose state may still stand, so it leaves out what would count twice or undo a
        newer state: a relationship event that cites a message an applied state row already cites, and the whole state
        update when applied rows cite a message after its window."""
        by_seq = {message.seq: message for message in prepared.window.messages}
        scope = RunScope(
            run_id=prepared.run_id,
            character_id=prepared.character_id,
            conversation_id=prepared.conversation_id,
            language=prepared.language,
            now=now,
            reevaluation=prepared.reevaluation,
        )
        counts = _Counts()
        for item in result.memories:
            self._apply_memory(connection, prepared, scope, item, by_seq, counts)
        for episode in result.episodes:
            _apply_episode(connection, prepared, episode, by_seq, now, counts)
        # The state goes last, because a `large` relationship change needs an important episode of this run.
        cited: frozenset[str] = frozenset()
        update = result.state
        if prepared.reevaluation:
            cited, newest = state_repository.cited_messages(connection, prepared.member)
            if newest is not None and newest > prepared.window.to_seq and update != StateUpdate():
                update = StateUpdate()
                counts.state_update_skipped = True
        events: list[tuple[RelationshipEvent, list[str]]] = []
        for event in result.relationship_events:
            sources = _sources(event.source_seqs, by_seq)
            if sources is None or not (prepared.reader is None or concerns(sources, prepared.reader)):
                counts.dropped_items += 1
            elif any(source.message_id in cited for source in sources):
                counts.state_skipped += 1
            else:
                events.append((event, [source.message_id for source in sources]))
        run = StateRun(
            run_id=prepared.run_id,
            conversation_id=prepared.conversation_id,
            character_id=prepared.character_id,
            language=prepared.language,
            window_message_ids=tuple(message.message_id for message in prepared.window.messages),
            large_allowed=counts.top_episode_importance >= LARGE_MIN_EPISODE_IMPORTANCE,
            now=now,
        )
        applied = self._state.apply_run(connection, run, events, update)
        counts.state_events += applied.rows_added
        counts.dropped_items += applied.dropped
        counts.deferred_items += applied.deferred
        return counts

    def _apply_memory(
        self,
        connection: Connection,
        prepared: _Prepared,
        scope: RunScope,
        item: ExtractedMemory,
        by_seq: Mapping[int, WindowMessage],
        counts: _Counts,
    ) -> None:
        """Drops an item with a source outside the window, an unknown label, a missing target or blank text, and in a
        group one that is not the member's to keep. Hands the others to MemoryConsistencyService, which decides what is
        stored."""
        sources = _sources(item.source_seqs, by_seq)
        if sources is not None and prepared.reader is not None:
            kept = as_kept_by(item, sources, prepared.reader)
            if kept is None:
                counts.dropped_items += 1
                return
            item = kept
        target = None if item.target_ref is None else prepared.memory_refs.get(item.target_ref)
        unknown_target = item.target_ref is not None and target is None
        missing_target = item.relation in TARGETED_RELATIONS and target is None
        if sources is None or unknown_target or missing_target or not item.content.strip():
            counts.dropped_items += 1
            return
        applied = self._consistency.apply(connection, scope, item, None if target is None else target.id, sources)
        if applied is None:
            counts.dropped_items += 1
            return
        if isinstance(applied, Blocked):
            counts.blocked_items += 1
            return
        counts.sources_added += applied.sources_added
        counts.memories_superseded += applied.superseded
        counts.memories_uncertain += applied.uncertain
        if not applied.added:
            counts.memories_confirmed += 1
            return
        if applied.reactivated:
            counts.memories_reactivated += 1
        else:
            counts.memories_added += 1
        counts.memory_ids.append(applied.memory_id)
        if applied.conflict:
            counts.conflict_ids.append(applied.memory_id)


def _existing(connection: Connection, member: MemberKey, window: Window, language: str) -> list[repository.ShownMemory]:
    """Returns the member's memories the prompt shows: those whose words the window shares, best match first, then the
    most recently changed ones, up to MAX_EXISTING_MEMORIES."""
    match = match_query(" ".join(m.content for m in window.messages), language, max_terms=MAX_QUERY_TERMS)
    shown: list[repository.ShownMemory] = []
    if match is not None:
        shown = repository.related_memories(connection, member, match, MAX_EXISTING_MEMORIES)
    if len(shown) < MAX_EXISTING_MEMORIES:
        known = {memory.id for memory in shown}
        recent = repository.recent_memories(connection, member, MAX_EXISTING_MEMORIES)
        shown += [memory for memory in recent if memory.id not in known][: MAX_EXISTING_MEMORIES - len(shown)]
    return shown


def _sources(seqs: Sequence[int], by_seq: Mapping[int, WindowMessage]) -> list[WindowMessage] | None:
    """Returns the window messages of `seqs`, each once and in seq order, or None when one is outside the window."""
    unique = sorted(set(seqs))
    if any(seq not in by_seq for seq in unique):
        return None
    return [by_seq[seq] for seq in unique]


def _apply_episode(
    connection: Connection,
    prepared: _Prepared,
    item: ExtractedEpisode,
    by_seq: Mapping[int, WindowMessage],
    now: datetime,
    counts: _Counts,
) -> None:
    sources = _sources(item.source_seqs, by_seq)
    linked = [prepared.episode_refs.get(ref) for ref in dict.fromkeys(item.linked_episode_refs)]
    title, description = item.title.strip(), item.description.strip()
    if sources is None or any(episode is None for episode in linked) or not title or not description:
        counts.dropped_items += 1
        return
    episode_print = fingerprint(f"{title} {description}", prepared.language)
    same = repository.find_episode_by_fingerprint(connection, prepared.member, episode_print)
    counts.top_episode_importance = max(counts.top_episode_importance, item.importance)
    if same is not None:
        counts.sources_added += repository.add_episode_sources(connection, same.id, sources)
        counts.episodes_confirmed += 1
        return
    revived = repository.invalidated_episode_by_fingerprint(connection, prepared.member, episode_print)
    if revived is not None:
        # Step 7 of the invalidation, for episodes: the same event read again brings its row back.
        repository.reactivate_episode(connection, revived, item.importance, to_utc_text(now))
        repository.drop_stale_episode_sources(connection, revived)
        counts.sources_added += repository.add_episode_sources(connection, revived, sources)
        for other in linked:
            if other is not None:
                repository.link_episodes(connection, revived, other.id, EPISODE_LINK)
        counts.episodes_reactivated += 1
        return
    participants = [name.strip()[:MAX_PARTICIPANT_CHARS] for name in item.participants if name.strip()]
    episode = repository.NewEpisode(
        id=new_id(),
        character_id=prepared.character_id,
        conversation_id=prepared.conversation_id,
        title=title,
        description=description,
        occurred_at=max(source.created_at for source in sources),
        participants=participants[:MAX_PARTICIPANTS],
        importance=item.importance,
        fingerprint=episode_print,
    )
    repository.insert_episode(connection, episode, to_utc_text(now))
    counts.sources_added += repository.add_episode_sources(connection, episode.id, sources)
    index_episode(connection, episode.id, title, description, prepared.language)
    for other in linked:
        if other is not None:
            repository.link_episodes(connection, episode.id, other.id, EPISODE_LINK)
    counts.episodes_added += 1
