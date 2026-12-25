"""T-VOC-06 on a migrated database: the worker of the speech jobs beside the one that follows the GPU. A transcription
runs while a reply or a background generation is held in its fake handler, the reply of the same chat waits for it, and
a stop reaches it while it runs (ADR 0094)."""

from collections.abc import Iterator
from contextlib import contextmanager

import anyio
import pytest
from sqlalchemy import Connection, Engine

from integration.test_conversation_purge import seed_character
from integration.test_image_mode_switch import Clock, Gpu
from integration.test_job_cancellation import Background, Done, QueueClock
from integration.test_reply_streaming import FakeRuntime, Leases
from lyrveil.domain.errors import ConflictError
from lyrveil.jobs.handlers import JobHandler, StopReason
from lyrveil.jobs.policy import POLICIES, JobKind, JobStatus, Lane, RequiredMode, policy_for
from lyrveil.jobs.queue import JOB_CANCELLED, Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.persistence.messages import queue_position
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.job_control import JobControlService

ONE, TWO = "one-chat", "two-chat"
MAIN_KINDS = tuple(kind for kind in JobKind if policy_for(kind).lane is Lane.MAIN)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def chats(engine: Engine) -> Engine:
    """A migrated database with two chats."""
    upgrade_to_head(engine)

    def seed(connection: Connection) -> None:
        for character in ("one", "two"):
            seed_character(connection, character)

    write(engine, seed)
    return engine


@pytest.fixture
def clock() -> QueueClock:
    return QueueClock()


@pytest.fixture
def queue(clock: QueueClock) -> JobQueue:
    return JobQueue(clock=clock)


def enqueue(engine: Engine, queue: JobQueue, kind: JobKind, chat: str) -> Job:
    return write(engine, lambda connection: queue.enqueue(connection, kind, conversation_id=chat))


def eligible(engine: Engine, queue: JobQueue) -> list[str]:
    modes = {RequiredMode.LLM, RequiredMode.NONE}
    return [job.id for job in read(engine, lambda connection: queue.eligible(connection, modes, MAIN_KINDS))]


def status(engine: Engine, queue: JobQueue, job: Job) -> JobStatus:
    found = read(engine, lambda connection: queue.get(connection, job.id))
    assert found is not None
    return found.status


def speech_worker(engine: Engine, queue: JobQueue, handler: JobHandler) -> JobScheduler:
    return JobScheduler(engine, queue, {JobKind.VOICE_TRANSCRIPTION: handler}, Leases(), lambda: RequiredMode.NONE)


@contextmanager
def within(seconds: float = 5) -> Iterator[None]:
    with anyio.fail_after(seconds):
        yield


def test_only_the_speech_kinds_have_the_speech_worker_and_can_be_stopped_without_a_gpu() -> None:
    spoken = {JobKind.VOICE_TRANSCRIPTION, JobKind.VOICE_SYNTHESIS}
    assert {kind for kind in POLICIES if policy_for(kind).lane is Lane.SPEECH} == spoken
    assert all(policy_for(kind).stoppable("run") for kind in spoken)
    assert not policy_for(JobKind.MAINTENANCE).stoppable("run")
    image = policy_for(JobKind.IMAGE_REQUEST)
    assert [image.stoppable(stage) for stage in image.stages] == [True, True, False]


def test_a_reply_waits_for_every_transcription_of_its_own_chat(chats: Engine, queue: JobQueue) -> None:
    reply = enqueue(chats, queue, JobKind.CHAT_REPLY, ONE)
    other = enqueue(chats, queue, JobKind.CHAT_REPLY, TWO)
    again = enqueue(chats, queue, JobKind.CHAT_REGENERATE, ONE)
    assert eligible(chats, queue) == [reply.id, other.id, again.id]

    notes = [enqueue(chats, queue, JobKind.VOICE_TRANSCRIPTION, ONE) for _ in range(2)]
    # A new version of an older reply reads nothing that is said now, so it does not wait.
    assert eligible(chats, queue) == [other.id, again.id]
    assert read(chats, queue.reply_waits)
    assert read(chats, lambda connection: queue.transcribing(connection, ONE))
    assert not read(chats, lambda connection: queue.transcribing(connection, TWO))

    def run(connection: Connection) -> None:
        assert queue.start(connection, notes[0].id, None, "g") is not None

    write(chats, run)
    assert eligible(chats, queue) == [other.id, again.id]
    write(chats, lambda connection: queue.complete(connection, notes[0].id))
    assert eligible(chats, queue) == [other.id, again.id]
    # Whatever ends a transcription frees the reply: here the user stops the second one.
    write(chats, lambda connection: queue.cancel_queued(connection, notes[1].id))
    assert eligible(chats, queue) == [reply.id, other.id, again.id]
    assert not read(chats, queue.reply_waits)


def test_the_two_workers_count_their_places_apart(chats: Engine, queue: JobQueue) -> None:
    first = enqueue(chats, queue, JobKind.VOICE_TRANSCRIPTION, ONE)
    second = enqueue(chats, queue, JobKind.VOICE_TRANSCRIPTION, TWO)
    reply = enqueue(chats, queue, JobKind.CHAT_REPLY, ONE)
    places = read(chats, lambda connection: [queue_position(connection, job.id) for job in (first, second, reply)])
    assert sorted(places[:2]) == [1, 2]
    assert places[2] == 1


@pytest.mark.anyio
async def test_a_transcription_runs_beside_a_reply_and_its_end_wakes_the_other_worker(
    chats: Engine, queue: JobQueue
) -> None:
    held, notes = Background(), Done()
    main = JobScheduler(
        chats, queue, {JobKind.CHAT_REPLY: held}, Leases(), lambda: RequiredMode.LLM, text_runtime=FakeRuntime()
    )
    woken = anyio.Event()
    speech = JobScheduler(
        chats,
        queue,
        {JobKind.VOICE_TRANSCRIPTION: notes},
        Leases(),
        lambda: RequiredMode.NONE,
        after_run=woken.set,
    )
    running = enqueue(chats, queue, JobKind.CHAT_REPLY, TWO)
    with within():
        async with anyio.create_task_group() as group:
            group.start_soon(main.run_once)
            await held.started.wait()
            note = enqueue(chats, queue, JobKind.VOICE_TRANSCRIPTION, ONE)
            group.start_soon(speech.run_forever)
            await woken.wait()
            assert notes.ran == [note.id]
            assert status(chats, queue, note) is JobStatus.COMPLETED
            assert status(chats, queue, running) is JobStatus.RUNNING
            assert held.stops == []
            group.cancel_scope.cancel()


@pytest.mark.anyio
async def test_a_transcription_never_stops_background_work_and_the_reply_that_waited_for_it_does(
    chats: Engine, queue: JobQueue, clock: QueueClock
) -> None:
    background, replies = Background(), Done()
    handlers: dict[JobKind, JobHandler] = {JobKind.MEMORY_EXTRACTION: background, JobKind.CHAT_REPLY: replies}
    runtime = FakeRuntime()
    main = JobScheduler(chats, queue, handlers, Leases(), lambda: RequiredMode.LLM, text_runtime=runtime)
    enqueue(chats, queue, JobKind.MEMORY_EXTRACTION, TWO)
    with within():
        async with anyio.create_task_group() as group:
            group.start_soon(main.run_once)
            await background.started.wait()
            clock.advance(1.0)
            note = enqueue(chats, queue, JobKind.VOICE_TRANSCRIPTION, ONE)
            reply = enqueue(chats, queue, JobKind.CHAT_REPLY, ONE)
            main.notify()
            await anyio.sleep(0.05)
            assert background.stops == []

            assert await speech_worker(chats, queue, Done()).run_once() is not None
            assert status(chats, queue, note) is JobStatus.COMPLETED
            main.notify()
    assert background.stops == [StopReason.PREEMPTED]
    assert runtime.aborted == background.genkeys
    assert await main.run_once() is not None
    assert replies.ran == [reply.id]


@pytest.mark.anyio
async def test_no_background_work_starts_while_a_reply_waits_for_a_note(chats: Engine, queue: JobQueue) -> None:
    gpu, done, clock = Gpu(), Done(), Clock()
    handlers: dict[JobKind, JobHandler] = {JobKind.MEMORY_EXTRACTION: done, JobKind.CHAT_REPLY: done}
    main = JobScheduler(chats, queue, handlers, gpu, lambda: RequiredMode.NONE, mode_switch=gpu, clock=clock)
    extraction = enqueue(chats, queue, JobKind.MEMORY_EXTRACTION, TWO)
    enqueue(chats, queue, JobKind.VOICE_TRANSCRIPTION, ONE)
    reply = enqueue(chats, queue, JobKind.CHAT_REPLY, ONE)
    # A long note: the user waits for a reply all this time, so the user is not idle.
    for _ in range(4):
        clock.now += 60.0
        assert await main.run_once() is None
    assert await speech_worker(chats, queue, Done()).run_once() is not None
    assert await main.run_once() is not None
    assert done.ran == [reply.id]
    assert await main.run_once() is None
    clock.now += 60.0
    assert await main.run_once() is not None
    assert done.ran == [reply.id, extraction.id]


@pytest.mark.anyio
async def test_the_user_can_stop_a_transcription_that_runs(chats: Engine, queue: JobQueue) -> None:
    held = Background()
    speech = speech_worker(chats, queue, held)
    note = enqueue(chats, queue, JobKind.VOICE_TRANSCRIPTION, ONE)
    ended: list[Job | None] = []

    async def run() -> None:
        ended.append(await speech.run_once())

    with within():
        async with anyio.create_task_group() as group:
            group.start_soon(run)
            await held.started.wait()
            requested = JobControlService(chats, queue=queue).cancel(note.id)
            assert (requested.job.status, requested.events) == (JobStatus.RUNNING, ())
            speech.notify()
    assert held.stops == [StopReason.CANCELLED]
    [job] = ended
    assert job is not None
    assert (job.status, job.error_code) == (JobStatus.CANCELLED, JOB_CANCELLED)


def test_a_running_maintenance_job_is_still_not_stopped(chats: Engine, queue: JobQueue) -> None:
    job = write(chats, lambda connection: queue.enqueue(connection, JobKind.MAINTENANCE))
    write(chats, lambda connection: queue.start(connection, job.id, None, "g"))
    with pytest.raises(ConflictError):
        JobControlService(chats, queue=queue).cancel(job.id)
