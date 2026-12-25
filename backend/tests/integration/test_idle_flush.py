"""T-MEM-28, on a migrated database with a fake clock: the last messages of a chat that went quiet are read once.

Checks when the pass of SchedulerService.flush_idle_chat queues a `memory_extraction` job (the quiet minutes, the least
unread messages, with proactive messages off), what holds it back (a reply still waiting, an image, a text model that
is not loaded, a deleted chat), that it takes one chat a pass and never the same messages twice, and that the job reads
them.
"""

import json
from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime, timedelta

import anyio
import pytest
from sqlalchemy import Connection, Engine, text

from integration.chats import writer
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import Author, MessageStatus, VariantSource, VariantStatus, content_hash
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.memory.window import ExtractionSettings
from lyrveil.orchestration.client import Lease, LeaseMode, LeaseOutcome
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.text_runtime import TextChunk, TextRequest, TextRuntimeInfo
from lyrveil.scheduling.service import SchedulerService
from lyrveil.services.conversations import ConversationService
from lyrveil.services.memory_extraction import MemoryExtractionService

START = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)
QUIET = timedelta(minutes=15)
NOTHING_FOUND = json.dumps(
    {
        "schema_version": 1,
        "memories": [],
        "episodes": [],
        "relationship_events": [],
        "state": {
            "emotional_state": None,
            "current_topic": None,
            "open_threads_add": [],
            "open_threads_close": [],
            "goals": [],
            "narrative_change": None,
        },
    }
)


class Clock:
    def __init__(self) -> None:
        self.now = START

    def __call__(self) -> datetime:
        return self.now


class Runtime:
    """A TextRuntime whose `generate` always answers an extraction that found nothing, and counts its calls."""

    def __init__(self) -> None:
        self.calls = 0

    async def count_tokens(self, text: str, *, special: bool = False) -> int:
        return len(text.split()) + int(special)

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        yield TextChunk("", "stop", "")

    async def generate(self, request: TextRequest) -> str:
        self.calls += 1
        return NOTHING_FOUND

    async def abort(self, genkey: str) -> bool:
        return True

    async def info(self) -> TextRuntimeInfo:
        return TextRuntimeInfo(model="fake-model.gguf", version="1.124.2", max_context_length=8192)


class Leases:
    def acquire_lease(self, mode: LeaseMode, job_id: str) -> Lease:
        return Lease(id=f"lease-{job_id}", mode=mode, job_id=job_id, ttl_s=30, expires_in_s=30.0)

    def renew_lease(self, lease: Lease) -> Lease:
        return lease

    def release_lease(self, lease: Lease, outcome: LeaseOutcome = "ok") -> bool:
        return True


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.fixture
def clock() -> Clock:
    return Clock()


def start_chat(engine: Engine, messages: int, clock: Clock) -> str:
    """Creates a character and a chat with that many finished messages, the last one written now."""
    character_id = new_id()
    now = to_utc_text(clock.now)
    write(
        engine,
        lambda connection: connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, status, created_at, updated_at) "
                "VALUES (:id, 'Dario', 34, 'active', :now, :now)"
            ),
            {"id": character_id, "now": now},
        ),
    )
    conversation_id = ConversationService(engine).create(character_id).id
    for number in range(messages):
        author = Author.USER if number % 2 == 0 else Author.CHARACTER
        add_message(engine, conversation_id, clock, author, f"Messaggio numero {number}.")
    return conversation_id


def add_message(
    engine: Engine,
    conversation_id: str,
    clock: Clock,
    author: Author,
    content: str,
    status: MessageStatus = MessageStatus.COMPLETE,
) -> None:
    now = to_utc_text(clock.now)

    def work(connection: Connection) -> None:
        message_id, variant_id = new_id(), new_id()
        message_repository.insert_message(
            connection,
            message_id=message_id,
            conversation_id=conversation_id,
            seq=message_repository.take_seq(connection, conversation_id, now),
            client_message_id=None,
            author=author,
            character_id=writer(connection, conversation_id, author),
            status=status,
            read_state="sent" if author is Author.USER else None,
            content=content,
            now=now,
        )
        if status is not MessageStatus.COMPLETE:
            return
        message_repository.insert_variant(
            connection,
            variant_id=variant_id,
            message_id=message_id,
            content=content,
            content_hash=content_hash(content),
            source=VariantSource.USER if author is Author.USER else VariantSource.GENERATED,
            status=VariantStatus.COMPLETE,
            now=now,
        )
        message_repository.update_message(connection, message_id, active_variant_id=variant_id)

    write(engine, work)


def passes(
    engine: Engine,
    clock: Clock,
    *,
    text_ready: Callable[[], bool] = lambda: True,
    settings: ExtractionSettings | None = None,
) -> SchedulerService:
    return SchedulerService(
        engine, UTC, queue=JobQueue(clock=clock), extraction=settings, text_ready=text_ready, clock=clock
    )


def extractions(engine: Engine) -> list[tuple[str, str]]:
    """The conversation and the status of each extraction job, oldest first."""
    return read(
        engine,
        lambda connection: [
            (str(row[0]), str(row[1]))
            for row in connection.execute(
                text(
                    "SELECT conversation_id, status FROM generation_jobs WHERE kind = 'memory_extraction' "
                    "ORDER BY created_at, id"
                )
            )
        ],
    )


def enqueue(engine: Engine, queue: JobQueue, kind: JobKind, conversation_id: str) -> Job:
    return write(engine, lambda connection: queue.enqueue(connection, kind, {}, conversation_id=conversation_id))


def end_job(engine: Engine, job_id: str, status: JobStatus) -> None:
    write(
        engine,
        lambda connection: connection.execute(
            text("UPDATE generation_jobs SET status = :status WHERE id = :id"), {"status": status.value, "id": job_id}
        ),
    )


def test_a_chat_is_read_after_fifteen_quiet_minutes_and_only_once(migrated: Engine, clock: Clock) -> None:
    """The global proactive switch is off here, as it is by default: the flush does not depend on it."""
    chat = start_chat(migrated, 4, clock)
    flush = passes(migrated, clock)

    clock.now = START + QUIET - timedelta(seconds=1)
    assert not flush.flush_idle_chat(), "the chat is not quiet yet"
    clock.now = START + QUIET
    assert flush.flush_idle_chat()
    assert extractions(migrated) == [(chat, "queued")]

    clock.now += timedelta(minutes=1)
    assert not flush.flush_idle_chat(), "its job already waits"
    assert not passes(migrated, clock).flush_idle_chat(), "nor does a second scheduler queue it again"
    assert len(extractions(migrated)) == 1


def test_three_unread_messages_wait_and_the_quiet_time_is_a_setting(migrated: Engine, clock: Clock) -> None:
    chat = start_chat(migrated, 3, clock)
    clock.now = START + timedelta(days=1)
    assert not passes(migrated, clock).flush_idle_chat(), "three messages are not worth a run"

    add_message(migrated, chat, clock, Author.CHARACTER, "Quarto messaggio.")
    clock.now += QUIET
    assert not passes(migrated, clock, settings=ExtractionSettings(idle_flush_minutes=30)).flush_idle_chat()
    assert passes(migrated, clock).flush_idle_chat()


@pytest.mark.parametrize("waiting", [MessageStatus.QUEUED, MessageStatus.STREAMING])
def test_a_reply_still_waiting_holds_the_chat_back(migrated: Engine, clock: Clock, waiting: MessageStatus) -> None:
    chat = start_chat(migrated, 5, clock)
    add_message(migrated, chat, clock, Author.CHARACTER, "", waiting)
    clock.now = START + timedelta(hours=1)
    assert not passes(migrated, clock).flush_idle_chat()

    write(
        migrated,
        lambda connection: connection.execute(
            text("UPDATE messages SET status = 'failed' WHERE conversation_id = :id AND status = :status"),
            {"id": chat, "status": waiting.value},
        ),
    )
    assert passes(migrated, clock).flush_idle_chat(), "the five messages before a failed reply are read"


def test_nothing_is_queued_while_an_image_waits_or_the_text_model_is_not_loaded(migrated: Engine, clock: Clock) -> None:
    """A text job waiting during the drawings would make the scheduler load the models once more, and one that waits
    for a model nobody uses may fail before it runs. The chat stays due and a later pass takes it."""
    chat = start_chat(migrated, 6, clock)
    clock.now = START + QUIET
    asked: list[bool] = []

    def not_ready() -> bool:
        asked.append(True)
        return False

    image = enqueue(migrated, JobQueue(clock=clock), JobKind.IMAGE_REQUEST, start_chat(migrated, 0, clock))
    assert not passes(migrated, clock, text_ready=not_ready).flush_idle_chat()
    assert asked == [], "the orchestrator is asked only when a chat is due"

    end_job(migrated, image.id, JobStatus.COMPLETED)
    assert not passes(migrated, clock, text_ready=not_ready).flush_idle_chat()
    assert asked == [True]
    assert extractions(migrated) == []

    assert passes(migrated, clock).flush_idle_chat()
    assert extractions(migrated) == [(chat, "queued")]


@pytest.mark.parametrize("ended", [JobStatus.FAILED, JobStatus.CANCELLED])
def test_an_extraction_that_ended_badly_is_not_repeated_until_somebody_writes(
    migrated: Engine, clock: Clock, ended: JobStatus
) -> None:
    chat = start_chat(migrated, 4, clock)
    clock.now = START + QUIET
    assert passes(migrated, clock).flush_idle_chat()
    job_id = read(migrated, lambda c: str(c.execute(text("SELECT id FROM generation_jobs")).scalar_one()))
    end_job(migrated, job_id, ended)

    clock.now += timedelta(hours=2)
    assert not passes(migrated, clock).flush_idle_chat(), "the same silence gets one job"

    add_message(migrated, chat, clock, Author.USER, "Ci sei ancora?")
    clock.now += QUIET
    assert passes(migrated, clock).flush_idle_chat(), "a new silence gets another"


def test_an_archived_chat_is_read_and_a_deleted_one_is_not(migrated: Engine, clock: Clock) -> None:
    archived, deleted = start_chat(migrated, 4, clock), start_chat(migrated, 4, clock)

    def work(connection: Connection) -> None:
        for conversation_id, status in ((archived, "archived"), (deleted, "deleted")):
            connection.execute(
                text("UPDATE conversations SET status = :status WHERE id = :id"),
                {"status": status, "id": conversation_id},
            )

    write(migrated, work)
    clock.now = START + QUIET
    flush = passes(migrated, clock)
    assert flush.flush_idle_chat()
    assert not flush.flush_idle_chat()
    assert extractions(migrated) == [(archived, "queued")]


def test_each_pass_takes_one_chat_the_one_that_went_quiet_last(migrated: Engine, clock: Clock) -> None:
    older = start_chat(migrated, 4, clock)
    clock.now += timedelta(minutes=5)
    newer = start_chat(migrated, 4, clock)
    clock.now += timedelta(hours=1)
    flush = passes(migrated, clock)

    assert flush.flush_idle_chat()
    assert extractions(migrated) == [(newer, "queued")]
    clock.now += timedelta(minutes=1)
    assert flush.flush_idle_chat()
    assert extractions(migrated) == [(newer, "queued"), (older, "queued")]


@pytest.mark.anyio
async def test_the_loop_queues_the_job_and_the_job_reads_the_last_messages(migrated: Engine, clock: Clock) -> None:
    chat = start_chat(migrated, 7, clock)
    clock.now = START + QUIET
    scheduler = SchedulerService(migrated, UTC, queue=JobQueue(clock=clock), clock=clock, interval_s=0.01)
    async with anyio.create_task_group() as group:
        group.start_soon(scheduler.run_forever)
        with anyio.fail_after(5):
            while not extractions(migrated):
                await anyio.sleep(0.01)
        group.cancel_scope.cancel()

    runtime, queue = Runtime(), JobQueue(clock=clock)
    handler = MemoryExtractionService(migrated, runtime, queue=queue, clock=clock)
    worker = JobScheduler(migrated, queue, {JobKind.MEMORY_EXTRACTION: handler}, Leases(), lambda: RequiredMode.LLM)
    finished = await worker.run_once()

    assert finished is not None
    assert finished.status is JobStatus.COMPLETED
    assert runtime.calls == 1
    cursor = read(
        migrated,
        lambda connection: connection.execute(
            text("SELECT last_extracted_seq FROM conversation_members WHERE conversation_id = :id"), {"id": chat}
        ).scalar_one(),
    )
    assert cursor == 7
    clock.now += timedelta(hours=1)
    assert not passes(migrated, clock).flush_idle_chat(), "nothing is left to read"
