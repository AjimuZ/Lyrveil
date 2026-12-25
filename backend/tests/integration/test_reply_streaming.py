"""Checks reply streaming on a real database: T-MSG-03, T-MSG-09, T-MSG-12, T-MSG-13, T-SEC-06 (integration level),
the replies of T-MSG-16, the record of T-MSG-19, the direction of T-MSG-20, that the reply normalizer stands between
the runtime and both the client and the database (P04.8a), and T-CON-10: the corrective generation after a V6, V10 or
V11 hit, the adaptive notes, and the V1 and V4 endings (P04.8b). Since P06.1, also that the job worker publishes each
GPU state the orchestrator reports as `gpu.state` on the same socket.
Since P06.2, also that a reply whose text load the orchestrator holds back for VRAM fails after the wait (T-ORC-05).

The text runtime is a fake that keeps the TextRuntime contract; the job worker, the event hub, the WebSocket
route and the database are the real ones. The WebSocket is spoken in raw ASGI messages on the test's own event
loop, the loop of the job worker, so every wait has a deadline instead of blocking a test thread.
"""

import io
import json
import re
import time
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import httpx
import pytest
import uvicorn
from fastapi import FastAPI
from sqlalchemy import Connection, Engine, text
from starlette.types import Message as AsgiMessage

import lyrveil.main as backend
from lyrveil.context.direction import DIRECTION_LINES, direction_line
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.messages import Direction, Message
from lyrveil.events.hub import EventHub
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.logs import configure_logging
from lyrveil.main import Worker, create_app
from lyrveil.orchestration.client import BlockedVram, DesiredMode, GpuStatus, Lease, LeaseMode, LeaseOutcome
from lyrveil.persistence.database import create_database_engine
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.text_runtime import (
    FinishReason,
    RuntimeUnavailableError,
    TextChunk,
    TextRequest,
    TextRuntime,
    TextRuntimeInfo,
)
from lyrveil.services.chat_inference import ChatInferenceService, recover_interrupted_replies
from lyrveil.services.conversations import ConversationService
from lyrveil.services.messages import MessageService
from lyrveil.settings import Settings

NOW = "2026-11-07T10:00:00.000Z"
APP_URL = "http://localhost:4200"
API = "/api/v1"
TOKEN = "ab" * 32
MARKER = "MARKER-7f3a9c"
DEADLINE_S = 10.0
CURRENT_MESSAGE = "[Messaggio di Utente]\n"
# The line before any current message, also a dictated one (lyrveil.prompts.formatter).
MESSAGE_LINE = re.compile(r"^\[Messaggio (?:vocale )?di Utente\b.*\]\n", re.MULTILINE)


def current_message(prompt: str) -> str:
    """Returns the user message a `mistral_v3_tekken` reply prompt ends with: the text after its last message marker."""
    return MESSAGE_LINE.split(prompt)[1:][-1].split("[/INST]", 1)[0]


class FakeRuntime:
    """A TextRuntime that answers `answer(current message)`, one word per token, and records each request. `current`
    finds that message in the prompt.

    `after_token(index)` runs when the handler asks for the token after `index`. `failures` are raised, one per
    stream, after its first token. `hold_after` makes a stream stop after that many tokens and wait forever, calling
    `on_hold` first, as a generation cut by a crash does. `finish_reason` ends every stream. `aborted` records the
    genkey of each abort; the stream goes on, as when the runtime has already sent its last tokens.
    """

    def __init__(
        self,
        answer: Callable[[str], str] = lambda current: f"Risposta a {current}",
        current: Callable[[str], str] = current_message,
    ) -> None:
        self.answer = answer
        self.current = current
        self.requests: list[TextRequest] = []
        self.aborted: list[str] = []
        self.failures: list[Exception] = []
        self.after_token: Callable[[int], None] | None = None
        self.hold_after: int | None = None
        self.on_hold: Callable[[], None] | None = None
        self.finish_reason: FinishReason = "stop"

    async def count_tokens(self, text: str, *, special: bool = False) -> int:
        return len(text.split()) + int(special)

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        self.requests.append(request)
        words = self.answer(self.current(request.prompt)).split(" ")
        tokens = [word if index == 0 else f" {word}" for index, word in enumerate(words)]
        for index, token in enumerate(tokens):
            if index == 1 and self.failures:
                raise self.failures.pop(0)
            yield TextChunk(token)
            if self.after_token is not None:
                self.after_token(index)
            if self.hold_after == index + 1:
                if self.on_hold is not None:
                    self.on_hold()
                await anyio.sleep_forever()
        yield TextChunk("", self.finish_reason, "".join(tokens))

    async def generate(self, request: TextRequest) -> str:
        return self.answer(self.current(request.prompt))

    async def abort(self, genkey: str) -> bool:
        self.aborted.append(genkey)
        return True

    async def info(self) -> TextRuntimeInfo:
        return TextRuntimeInfo(model="fake-model.gguf", version="1.124.2", max_context_length=8192)


@asynccontextmanager
async def opened(runtime: FakeRuntime) -> AsyncIterator[TextRuntime]:
    yield runtime


class Leases:
    """Grants every lease, as an orchestrator in LLM_READY with no other job would."""

    def acquire_lease(self, mode: LeaseMode, job_id: str) -> Lease:
        return Lease(id=f"lease-{job_id}", mode=mode, job_id=job_id, ttl_s=30, expires_in_s=30.0)

    def renew_lease(self, lease: Lease) -> Lease:
        return lease

    def release_lease(self, lease: Lease, outcome: LeaseOutcome = "ok") -> bool:
        return True


class GpuStates:
    """A GpuStateSource that answers `states` one per call. Past the last one it waits a moment, as a long poll with
    no transition does, and answers the last one again."""

    def __init__(self, *states: GpuStatus) -> None:
        self._states = list(states)
        self._last = states[0]

    def wait_for_state(self, since: int, wait_s: float) -> GpuStatus:
        if self._states:
            self._last = self._states.pop(0)
        else:
            time.sleep(min(wait_s, 0.05))
        return self._last


class Ticks:
    """A monotonic clock that moves only when the test says so."""

    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


class Clock:
    """An aware clock for the job queue, so a retry backoff can pass at once."""

    def __init__(self) -> None:
        self.now = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class Socket:
    """One connection to the app's /ws, spoken in raw ASGI messages; every wait fails after DEADLINE_S."""

    def __init__(self, app: FastAPI) -> None:
        self._app = app
        self._to_app, self._app_inbox = anyio.create_memory_object_stream[AsgiMessage](100)
        self._app_outbox, self._from_app = anyio.create_memory_object_stream[AsgiMessage](100)

    async def run(self) -> None:
        scope: dict[str, Any] = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "ws",
            "server": ("localhost", 4200),
            "client": ("127.0.0.1", 50000),
            "root_path": "",
            "path": "/ws",
            "raw_path": b"/ws",
            "query_string": b"",
            "headers": [(b"host", b"localhost:4200"), (b"origin", APP_URL.encode())],
            "subprotocols": [],
            "extensions": {"websocket.http.response": {}},
        }
        await self._app(scope, self._app_inbox.receive, self._app_outbox.send)

    async def connect(self) -> dict[str, Any]:
        """Opens the connection and returns the first frame, `connected`."""
        await self._to_app.send({"type": "websocket.connect"})
        accepted = await self._next()
        assert accepted["type"] == "websocket.accept", accepted
        return await self.receive_json()

    async def send_json(self, value: object) -> None:
        await self._to_app.send({"type": "websocket.receive", "text": json.dumps(value)})

    async def receive_json(self) -> dict[str, Any]:
        message = await self._next()
        assert message["type"] == "websocket.send", message
        frame: dict[str, Any] = json.loads(message["text"])
        return frame

    async def receive_until(self, *types: str) -> list[dict[str, Any]]:
        """Returns the frames up to and including the first one of `types`."""
        frames = [await self.receive_json()]
        while frames[-1]["type"] not in types:
            frames.append(await self.receive_json())
        return frames

    async def close(self) -> None:
        await self._to_app.send({"type": "websocket.disconnect", "code": 1000})

    async def _next(self) -> AsgiMessage:
        with anyio.fail_after(DEADLINE_S):
            return await self._from_app.receive()


@asynccontextmanager
async def connected(app: FastAPI) -> AsyncIterator[tuple[Socket, dict[str, Any]]]:
    """Yields an open connection and its `connected` frame, and closes it afterwards."""
    socket = Socket(app)
    async with anyio.create_task_group() as group:
        group.start_soon(socket.run)
        frame = await socket.connect()
        yield socket, frame
        await socket.close()


@asynccontextmanager
async def running(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    """Runs the app's lifespan, so its job worker, and yields a REST client on the same event loop."""
    transport = httpx.ASGITransport(app=app)
    async with app.router.lifespan_context(app), httpx.AsyncClient(transport=transport, base_url=APP_URL) as client:
        yield client


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    # Some tests point the root log handler at a buffer or at the captured stdout; later tests must not inherit it.
    yield
    configure_logging("INFO")


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


def new_chat(engine: Engine, first_name: str = "Alba") -> str:
    character_id = new_id()

    def work(connection: Connection) -> None:
        connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, status, created_at, updated_at) "
                "VALUES (:id, :name, 30, 'active', :now, :now)"
            ),
            {"id": character_id, "name": first_name, "now": NOW},
        )

    write(engine, work)
    return ConversationService(engine).create(character_id).id


def stored(engine: Engine, message_id: str) -> tuple[str, str, str, str]:
    """Returns the status and text of the message, then those of its active variant."""
    with engine.connect() as connection:
        row = connection.execute(
            text(
                "SELECT m.status, m.content, v.status, v.content FROM messages AS m "
                "JOIN message_variants AS v ON v.id = m.active_variant_id WHERE m.id = :id"
            ),
            {"id": message_id},
        ).one()
    return row[0], row[1], row[2], row[3]


def job_of(engine: Engine, message_id: str) -> Job:
    with engine.connect() as connection:
        job_id = connection.execute(
            text("SELECT id FROM generation_jobs WHERE message_id = :id"), {"id": message_id}
        ).scalar_one()
    job = read(engine, lambda connection: JobQueue().get(connection, job_id))
    assert job is not None
    return job


def worker_for(
    engine: Engine,
    runtime: FakeRuntime,
    hub: EventHub,
    ticks: Ticks | None = None,
    queue: JobQueue | None = None,
    flush_interval_s: float = 2.0,
) -> tuple[ChatInferenceService, JobScheduler]:
    service = ChatInferenceService(engine, runtime, hub, flush_interval_s=flush_interval_s, monotonic=ticks or Ticks())
    handlers = {JobKind.CHAT_REPLY: service, JobKind.CHAT_REGENERATE: service}
    return service, JobScheduler(engine, queue or JobQueue(), handlers, Leases(), lambda: RequiredMode.LLM)


def events(hub: EventHub) -> list[tuple[str, dict[str, Any]]]:
    published = hub.missed(0, hub.boot_id)
    assert published is not None
    return [(event.type, dict(event.data)) for event in published]


def deltas_of(published: list[tuple[str, dict[str, Any]]], message_id: str) -> list[dict[str, Any]]:
    return [data for kind, data in published if kind == "message.delta" and data["message_id"] == message_id]


@pytest.mark.anyio
async def test_a_reply_streams_its_tokens_in_order_flushes_every_two_seconds_and_stores_the_whole_text(
    migrated: Engine,
) -> None:
    reply = MessageService(migrated).send(new_chat(migrated), "Ciao").reply
    ticks = Ticks()
    runtime = FakeRuntime(lambda _current: "t0 t1 t2 t3 t4 t5 t6 t7")
    seen: list[tuple[str, str, str, str]] = []

    def after_token(_index: int) -> None:
        # The next token takes 0.9 s; meanwhile the database holds what the last write left.
        ticks.now += 0.9
        seen.append(stored(migrated, reply.id))

    runtime.after_token = after_token
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, ticks)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED

    # The first text is stored before it is shown (ADR 0100); then flushes at 2.7 s and 5.4 s, the first moments 2 s or
    # more after the start and after the previous flush.
    first, second, whole = "t0 t1 t2 t3", "t0 t1 t2 t3 t4 t5 t6", "t0 t1 t2 t3 t4 t5 t6 t7"
    assert [message_text for _, message_text, _, _ in seen] == ["t0", "t0", "t0", first, first, first, second, second]
    assert {(row[0], row[2]) for row in seen} == {("streaming", "streaming")}
    assert all(row[1] == row[3] for row in seen)
    assert stored(migrated, reply.id) == ("complete", whole, "complete", whole)

    published = events(hub)
    assert [kind for kind, _ in published] == [
        "typing.started",
        *["message.delta"] * 8,
        "typing.stopped",
        "message.completed",
    ]
    deltas = deltas_of(published, reply.id)
    assert "".join(delta["text"] for delta in deltas) == whole
    assert [delta["offset"] for delta in deltas] == [0, 2, 5, 8, 11, 14, 17, 20]
    assert {delta["variant_id"] for delta in deltas} == {reply.active_variant_id}
    completed = published[-1][1]["message"]
    assert (completed["id"], completed["status"], completed["content"]) == (reply.id, "complete", whole)

    (request,) = runtime.requests
    # The default family is `mistral_v3_tekken`, the one of rocinante-x-12b (ADR 0045), with the `nemo` chat preset.
    assert request.prompt.endswith(f"{CURRENT_MESSAGE}Ciao[/INST]")
    assert request.stop_sequence == ("</s>", "[INST]", "\nUtente:")
    samplers = (request.temperature, request.top_k, request.min_p, request.rep_pen, request.rep_pen_range)
    assert samplers == (0.8, 0, 0.05, 1.05, 512)
    # The card's default length band, `brevi`, sets max_length under the `llm.max_length` cap of 400.
    assert (request.max_context_length, request.max_length) == (8192, 120)
    assert request.genkey == finished.genkey


@pytest.mark.anyio
async def test_simultaneous_chats_are_answered_one_at_a_time_in_order_with_no_mixed_text(migrated: Engine) -> None:
    harbour, lighthouse = new_chat(migrated, "Alba"), new_chat(migrated, "Bruno")
    service = MessageService(migrated)
    first = service.send(harbour, "la mappa del porto").reply
    second = service.send(lighthouse, "il faro di notte").reply
    runtime = FakeRuntime()
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub)
    assert await scheduler.run_once() is not None
    assert await scheduler.run_once() is not None

    assert stored(migrated, first.id)[1] == "Risposta a la mappa del porto"
    assert stored(migrated, second.id)[1] == "Risposta a il faro di notte"
    published = events(hub)
    chat_of = {first.id: harbour, second.id: lighthouse}

    def chat(kind: str, data: dict[str, Any]) -> str:
        if kind.startswith("typing."):
            return str(data["conversation_id"])
        if kind == "message.delta":
            return chat_of[data["message_id"]]
        return str(data["message"]["conversation_id"])

    owners = [chat(kind, data) for kind, data in published]
    assert owners == [harbour] * owners.count(harbour) + [lighthouse] * owners.count(lighthouse)
    for reply in (first, second):
        deltas = deltas_of(published, reply.id)
        assert "".join(delta["text"] for delta in deltas) == stored(migrated, reply.id)[1]
    harbour_prompt, lighthouse_prompt = (request.prompt for request in runtime.requests)
    assert "Alba" in harbour_prompt
    assert "Bruno" in lighthouse_prompt
    assert "faro" not in harbour_prompt
    assert "porto" not in lighthouse_prompt
    assert "Alba" not in lighthouse_prompt


@pytest.mark.anyio
async def test_a_runtime_failure_requeues_the_reply_empty_and_the_retry_overwrites_the_same_variant(
    migrated: Engine,
) -> None:
    clock = Clock()
    queue = JobQueue(clock=clock)
    reply = MessageService(migrated, queue).send(new_chat(migrated), "Ciao").reply
    runtime = FakeRuntime(lambda _current: "Seconda prova riuscita")
    runtime.failures.append(RuntimeUnavailableError("the stream broke"))
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, queue=queue)

    retried = await scheduler.run_once()
    assert retried is not None
    assert (retried.status, retried.error_code) == (JobStatus.QUEUED, "RUNTIME_UNAVAILABLE")
    assert stored(migrated, reply.id) == ("queued", "", "streaming", "")
    published = events(hub)
    assert [kind for kind, _ in published] == ["typing.started", "message.delta", "typing.stopped", "message.updated"]
    assert published[-1][1]["message"]["status"] == "queued"

    assert await scheduler.run_once() is None, "the retry must wait for its backoff"
    clock.advance(5)
    done = await scheduler.run_once()
    assert done is not None
    assert done.status is JobStatus.COMPLETED
    assert stored(migrated, reply.id) == ("complete", "Seconda prova riuscita", "complete", "Seconda prova riuscita")
    variants = MessageService(migrated).variants(reply.id)
    assert [variant.id for variant in variants] == [reply.active_variant_id]


@pytest.mark.anyio
async def test_messages_sent_before_a_reply_shows_text_get_one_reply_that_reads_them_all(migrated: Engine) -> None:
    """T-MSG-16: one message joins the queued reply and one the running reply, whose generation is made again."""
    chat = new_chat(migrated)
    service = MessageService(migrated)
    reply = service.send(chat, "Ciao").reply
    service.send(chat, "Ti ho pensato oggi")
    runtime = FakeRuntime()

    def answer(current: str) -> str:
        # Runs when the generation starts, before its first token.
        if len(runtime.requests) == 1:
            assert service.send(chat, "Com'è andata?").reply.id == reply.id
        return f"Risposta a {current}"

    runtime.answer = answer
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED

    assert [current_message(request.prompt) for request in runtime.requests] == [
        "Ciao\nTi ho pensato oggi",
        "Ciao\nTi ho pensato oggi\nCom'è andata?",
    ]
    assert runtime.aborted == [finished.genkey]
    whole = "Risposta a Ciao\nTi ho pensato oggi\nCom'è andata?"
    assert stored(migrated, reply.id) == ("complete", whole, "complete", whole)
    # Nothing of the dropped generation was shown, so nothing is taken back.
    published = events(hub)
    kinds = [kind for kind, _ in published if kind != "message.delta"]
    assert kinds == ["typing.started", "typing.stopped", "message.completed"]
    assert "".join(delta["text"] for delta in deltas_of(published, reply.id)) == whole
    assert published[-1][1]["message"]["seq"] == 4
    history = service.history(chat).items
    assert [(item.seq, item.author.value) for item in history] == [
        (1, "user"),
        (2, "user"),
        (3, "user"),
        (4, "character"),
    ]
    assert await scheduler.run_once() is None, "one job made the one reply"


@pytest.mark.anyio
async def test_a_message_sent_after_the_first_words_of_a_reply_gets_its_own(migrated: Engine) -> None:
    """T-MSG-16: what has been shown is never thrown away."""
    chat = new_chat(migrated)
    service = MessageService(migrated)
    first = service.send(chat, "Ciao").reply
    runtime = FakeRuntime()
    later: list[Message] = []

    def after_token(index: int) -> None:
        if index == 0 and not later:
            later.append(service.send(chat, "Com'è andata?").reply)

    runtime.after_token = after_token
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"))
    for _ in range(2):
        finished = await scheduler.run_once()
        assert finished is not None
        assert finished.status is JobStatus.COMPLETED

    assert runtime.aborted == []
    assert [current_message(request.prompt) for request in runtime.requests] == ["Ciao", "Com'è andata?"]
    assert stored(migrated, first.id)[1] == "Risposta a Ciao"
    assert stored(migrated, later[0].id)[1] == "Risposta a Com'è andata?"
    assert (first.seq, later[0].seq) == (2, 4)


@pytest.mark.anyio
async def test_a_message_that_joins_a_corrected_reply_keeps_its_note_and_its_record(migrated: Engine) -> None:
    """T-MSG-16 with T-CON-10: the words of the discarded generation are already taken back, so the reply is open."""
    chat = new_chat(migrated)
    service = MessageService(migrated)
    reply = service.send(chat, "Ciao").reply
    runtime = FakeRuntime()

    def answer(_current: str) -> str:
        if len(runtime.requests) == 2:
            assert service.send(chat, "Come ti chiami?").reply.id == reply.id
        return "Ciao! Mi chiamo Luca. Come stai?" if len(runtime.requests) == 1 else DELIVERED

    runtime.answer = answer
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, flush_interval_s=0.0)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED

    first, second, third = (request.prompt for request in runtime.requests)
    assert current_message(third) == "Ciao\nCome ti chiami?"
    note = "Ti chiami Alba."
    assert second.count(note) == third.count(note) == first.count(note) + 1
    assert stored(migrated, reply.id) == ("complete", DELIVERED, "complete", DELIVERED)
    assert checks_of(migrated, reply.id)["restarts"] == ["V6"]
    assert [kind for kind, _ in events(hub)].count("message.restarted") == 1


@pytest.mark.anyio
async def test_a_restart_loses_no_message_of_a_burst(migrated: Engine) -> None:
    """T-MSG-16: the run was cut before it showed text; the reply is interrupted and its new version answers both."""
    chat = new_chat(migrated)
    service, queue = MessageService(migrated), JobQueue()
    first = service.send(chat, "Ciao")

    def claimed(connection: Connection) -> None:
        connection.execute(text("UPDATE messages SET status = 'streaming' WHERE id = :id"), {"id": first.reply.id})
        assert queue.start(connection, first.job.id, None, "genkey") is not None

    write(migrated, claimed)
    assert service.send(chat, "Com'è andata?").reply.id == first.reply.id
    assert recover_interrupted_replies(migrated, queue) == [first.reply.id]
    texts = [(item.content, item.status.value) for item in service.history(chat).items]
    assert texts == [("Ciao", "complete"), ("Com'è andata?", "complete"), ("", "interrupted")]

    service.regenerate(first.reply.id)
    runtime = FakeRuntime()
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"))
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED
    assert [current_message(request.prompt) for request in runtime.requests] == ["Ciao\nCom'è andata?"]


def checks_of(engine: Engine, message_id: str) -> Any:
    """Returns the decoded `checks_json` of the message's active variant."""
    with engine.connect() as connection:
        value = connection.execute(
            text(
                "SELECT v.checks_json FROM messages AS m "
                "JOIN message_variants AS v ON v.id = m.active_variant_id WHERE m.id = :id"
            ),
            {"id": message_id},
        ).scalar_one()
    return json.loads(value)


def params_of(engine: Engine, message_id: str) -> Any:
    """Returns the decoded `generation_params_json` of the message's active variant, None when it has none."""
    with engine.connect() as connection:
        value = connection.execute(
            text(
                "SELECT v.generation_params_json FROM messages AS m "
                "JOIN message_variants AS v ON v.id = m.active_variant_id WHERE m.id = :id"
            ),
            {"id": message_id},
        ).scalar_one()
    return None if value is None else json.loads(value)


@pytest.mark.anyio
async def test_a_reply_records_the_model_the_sampler_the_tokens_and_the_times_that_made_it(migrated: Engine) -> None:
    """T-MSG-19: the times of the delivered generation, and the whole run with the generation that V6 discarded."""
    clock, ticks = Clock(), Ticks()
    queue = JobQueue(clock=clock)
    sent = MessageService(migrated, queue, clock).send(new_chat(migrated), "Ciao")
    clock.advance(4.5)
    runtime = FakeRuntime()

    def answer(_current: str) -> str:
        ticks.now += 0.75  # The runtime reads the prompt.
        return "Ciao! Mi chiamo Luca. Come stai?" if len(runtime.requests) == 1 else "Tutto bene, e tu?"

    def after_token(_index: int) -> None:
        ticks.now += 0.25

    runtime.answer = answer
    runtime.after_token = after_token
    service = ChatInferenceService(migrated, runtime, EventHub("boot"), monotonic=ticks, clock=clock)
    scheduler = JobScheduler(migrated, queue, {JobKind.CHAT_REPLY: service}, Leases(), lambda: RequiredMode.LLM)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED

    assert params_of(migrated, sent.reply.id) == {
        "model": "fake-model.gguf",
        "template": "mistral_v3_tekken",
        "context_limit": 8192,
        "max_length": 120,
        "sampler": {
            "temperature": 0.8,
            "top_p": 0.95,
            "top_k": 0,
            "min_p": 0.05,
            "rep_pen": 1.05,
            "rep_pen_range": 512,
            "dry_multiplier": 0.8,
            "dry_base": 1.75,
            "dry_allowed_length": 2,
            "dry_penalty_last_n": 320,
        },
        # The fake counts words, and one more for the start token of a whole prompt.
        "prompt_tokens": len(runtime.requests[1].prompt.split()) + 1,
        "reply_tokens": 4,
        "generations": 2,
        "wait_ms": 4500,
        "prompt_ms": 750,
        "writing_ms": 1000,
        # Six words were read and dropped before the four that were delivered.
        "total_ms": 4000,
    }
    assert params_of(migrated, sent.message.id) is None, "the user's own text was not generated"


@pytest.mark.anyio
async def test_a_reply_whose_tokens_cannot_be_counted_is_delivered_all_the_same(migrated: Engine) -> None:
    """T-MSG-19."""

    class Uncounted(FakeRuntime):
        async def count_tokens(self, text: str, *, special: bool = False) -> int:
            if text == "Risposta a Ciao":
                raise RuntimeUnavailableError("the runtime did not answer")
            return await super().count_tokens(text, special=special)

    reply = MessageService(migrated).send(new_chat(migrated), "Ciao").reply
    _, scheduler = worker_for(migrated, Uncounted(), EventHub("boot"))
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED
    assert stored(migrated, reply.id)[:2] == ("complete", "Risposta a Ciao")
    params = params_of(migrated, reply.id)
    assert (params["reply_tokens"], params["generations"]) == (None, 1)


@pytest.mark.anyio
async def test_a_reply_is_normalized_before_it_is_shown_or_stored_and_its_variant_records_the_rules_that_fired(
    migrated: Engine,
) -> None:
    reply = MessageService(migrated).send(new_chat(migrated), "Ciao").reply
    runtime = FakeRuntime(lambda _current: "Alba: *si avvicina e sorride piano* Ciao! **Benvenuto** al porto. E poi")
    runtime.finish_reason = "length"
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, flush_interval_s=0.0)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED

    # The label, the narration span (the default card has `narration` `nessuna`) and the bold markers never reach the
    # client; N4 cuts the words after the last sentence, which message.completed replaces.
    delivered = "Ciao! Benvenuto al porto."
    published = events(hub)
    assert "".join(delta["text"] for delta in deltas_of(published, reply.id)) == f"{delivered} E poi"
    assert published[-1][0] == "message.completed"
    assert published[-1][1]["message"]["content"] == delivered
    assert stored(migrated, reply.id) == ("complete", delivered, "complete", delivered)
    assert checks_of(migrated, reply.id) == {
        "normalizer": {"N1": 1, "N2": 2, "N3": 1, "N4": 1},
        "checks": {},
        "restarts": [],
        "regenerations": 0,
    }


def answers(*texts: str) -> Callable[[str], str]:
    """Returns an answer for FakeRuntime that gives `texts` in order, one per generation, then the last one again."""
    queue = list(texts)

    def answer(_current: str) -> str:
        return queue.pop(0) if len(queue) > 1 else queue[0]

    return answer


def set_gender(engine: Engine, conversation_id: str, gender: str) -> None:
    """Sets the `grammatical_gender` of the chat's character."""
    write(
        engine,
        lambda connection: connection.execute(
            text(
                "UPDATE characters SET grammatical_gender = :gender "
                "WHERE id = (SELECT character_id FROM conversations WHERE id = :id)"
            ),
            {"gender": gender, "id": conversation_id},
        ),
    )


DELIVERED = "Ciao! Sono Alba, piacere."


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("wrong", "check", "note", "gender"),
    [
        ("Ciao! Mi chiamo Luca. Come stai?", "V6", "Ti chiami Alba.", "non_indicato"),
        ("Ciao! Ho 41 anni. Tu invece?", "V10", "Hai 30 anni.", "non_indicato"),
        ("Ciao! Sono stanco morto. E tu?", "V11", "Parli di te al femminile.", "femminile"),
    ],
)
async def test_a_corrected_check_stops_the_stream_and_regenerates_once_with_its_note_in_the_anchor(
    migrated: Engine, wrong: str, check: str, note: str, gender: str
) -> None:
    """T-CON-10, first half."""
    chat = new_chat(migrated)
    set_gender(migrated, chat, gender)
    reply = MessageService(migrated).send(chat, "Ciao").reply
    runtime = FakeRuntime(answers(wrong, DELIVERED))
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, flush_interval_s=0.0)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED

    # The hit stopped the first generation, and the second one ran with the note in the anchor.
    first, second = runtime.requests
    assert runtime.aborted == [finished.genkey]
    assert first.genkey == second.genkey == finished.genkey
    assert second.prompt.count(note) == first.prompt.count(note) + 1
    published = events(hub)
    kinds = [kind for kind, _ in published]
    assert kinds.count("message.restarted") == 1
    restart = kinds.index("message.restarted")
    assert published[restart][1] == {"message_id": reply.id, "variant_id": reply.active_variant_id, "check": check}
    # What the first generation showed before its sentence ended is discarded; the second starts again at offset 0.
    shown = "".join(delta["text"] for delta in deltas_of(published[:restart], reply.id))
    assert shown
    assert wrong.startswith(shown)
    after = deltas_of(published[restart:], reply.id)
    assert after[0]["offset"] == 0
    assert "".join(delta["text"] for delta in after) == DELIVERED
    assert kinds[-2:] == ["typing.stopped", "message.completed"]
    assert stored(migrated, reply.id) == ("complete", DELIVERED, "complete", DELIVERED)
    record = {"normalizer": {}, "checks": {}, "restarts": [check], "regenerations": 1}
    assert checks_of(migrated, reply.id) == record


@pytest.mark.anyio
async def test_a_direction_is_read_by_every_generation_of_its_version_and_by_no_later_reply(migrated: Engine) -> None:
    """T-MSG-20: the generation that failed, the one a check discarded and the delivered one all read it; the version
    keeps it in its record, and the next reply reads only what was written."""
    chat = new_chat(migrated)
    clock = Clock()
    queue = JobQueue(clock=clock)
    service = MessageService(migrated, queue)
    reply = service.send(chat, "Ciao").reply
    wrong = "Ciao! Mi chiamo Luca. Come stai?"
    runtime = FakeRuntime(answers("Prima risposta.", "Interrotta a metà", wrong, DELIVERED, "Ti racconto."))
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"), queue=queue)

    async def run(expected: JobStatus) -> None:
        finished = await scheduler.run_once()
        assert finished is not None
        assert finished.status is expected

    await run(JobStatus.COMPLETED)
    asked = "Parla del concerto di sabato"
    service.regenerate(reply.id, text=asked)
    runtime.failures.append(RuntimeUnavailableError("the stream broke"))
    await run(JobStatus.QUEUED)
    clock.advance(5)
    await run(JobStatus.COMPLETED)

    first, *directed = [request.prompt for request in runtime.requests]
    assert asked not in first
    assert len(directed) == 3
    closing = f"\n{direction_line(Direction(text=asked), 'Utente')}\n{CURRENT_MESSAGE}Ciao"
    assert all(closing in prompt for prompt in directed)
    params = params_of(migrated, reply.id)
    assert (params["direction"], params["generations"]) == ({"text": asked}, 2)
    assert stored(migrated, reply.id)[1] == DELIVERED

    later = service.send(chat, "E poi?").reply
    await run(JobStatus.COMPLETED)
    prompt = runtime.requests[-1].prompt
    assert DELIVERED in prompt
    assert asked not in prompt
    assert "direction" not in params_of(migrated, later.id)


@pytest.mark.anyio
async def test_a_shorter_version_takes_the_shorter_band_and_a_plain_one_after_it_does_not(migrated: Engine) -> None:
    """T-MSG-20: the direction belongs to one version, so **Rigenera** after it writes as the character always does."""
    chat = new_chat(migrated)
    service = MessageService(migrated)
    reply = service.send(chat, "Ciao").reply
    runtime = FakeRuntime()
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"))
    for choice in ("shorter", None):
        assert await scheduler.run_once() is not None
        service.regenerate(reply.id, choice=choice)
    assert await scheduler.run_once() is not None

    line = DIRECTION_LINES["shorter"]
    assert [(line in request.prompt, request.max_length) for request in runtime.requests] == [
        (False, 120),
        (True, 60),
        (False, 120),
    ]
    assert params_of(migrated, reply.id)["max_length"] == 120


@pytest.mark.anyio
async def test_a_second_hit_is_delivered_and_recorded(migrated: Engine) -> None:
    """T-CON-10: the corrective generation is the last one, so its hit reaches the user and the record."""
    reply = MessageService(migrated).send(new_chat(migrated), "Ciao").reply
    wrong = "Ciao! Mi chiamo Luca. Come stai?"
    runtime = FakeRuntime(answers(wrong))
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, flush_interval_s=0.0)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED

    assert len(runtime.requests) == 2
    assert runtime.aborted == [finished.genkey]
    assert [kind for kind, _ in events(hub)].count("message.restarted") == 1
    assert stored(migrated, reply.id) == ("complete", wrong, "complete", wrong)
    record = {"normalizer": {}, "checks": {"V6": 1}, "restarts": ["V6"], "regenerations": 1}
    assert checks_of(migrated, reply.id) == record


NOTE_V8 = "Scrivi solo in italiano."
NOTE_V9 = "Evita le frasi fatte e i calchi dall'inglese."
NOTE_V13 = "Dai del tu a Utente, sempre."


@pytest.mark.anyio
async def test_adaptive_notes_start_last_three_replies_and_stay_at_most_two(migrated: Engine) -> None:
    """T-CON-10, second half: notes started by V9, V8 and V13 hits on three replies in a row."""
    chat = new_chat(migrated)
    replies = (
        "Certamente, ci vediamo domani al porto.",  # V9: an assistant opening.
        "I really think that we should go to the harbour tomorrow morning.",  # V8: English in an Italian chat.
        "E Lei come sta oggi?",  # V13: `Lei` from a character set to `tu`.
        "Va bene, a domani allora.",
        "Perfetto, porto il pane.",
        "Ottimo, ci sentiamo.",
        "Buona serata.",
    )
    runtime = FakeRuntime(answers(*replies))
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"))
    sent: list[Message] = []
    for number in range(len(replies)):
        sent.append(MessageService(migrated).send(chat, f"Messaggio {number}").reply)
        finished = await scheduler.run_once()
        assert finished is not None
        assert finished.status is JobStatus.COMPLETED

    assert [stored(migrated, reply.id)[1] for reply in sent] == list(replies)
    assert [checks_of(migrated, reply.id)["checks"] for reply in sent[:4]] == [{"V9": 1}, {"V8": 1}, {"V13": 1}, {}]
    notes = [
        tuple(note for note in (NOTE_V9, NOTE_V8, NOTE_V13) if note in request.prompt) for request in runtime.requests
    ]
    assert notes == [
        (),
        (NOTE_V9,),
        (NOTE_V9, NOTE_V8),
        # At most two: the V13 note replaces the oldest one.
        (NOTE_V8, NOTE_V13),
        (NOTE_V8, NOTE_V13),
        # Each note lasts the 3 replies after the one that started it.
        (NOTE_V13,),
        (),
    ]


class HeldGpu:
    """A ModeSwitch whose text load the orchestrator holds back for VRAM: IDLE, mode llm, GPU_INSUFFICIENT_VRAM."""

    def read_state(self) -> GpuStatus:
        return GpuStatus(
            state="IDLE",
            desired_mode="llm",
            draining=False,
            blocked_reason="GPU_INSUFFICIENT_VRAM",
            blocked_vram=BlockedVram(mode="llm", free_mib=4100, required_mib=6000),
        )

    def request_mode(self, mode: DesiredMode, job_id: str | None = None) -> None:
        raise AssertionError("the desired mode is already llm")


@pytest.mark.anyio
async def test_a_reply_held_back_for_vram_fails_after_the_wait_without_touching_the_runtime(migrated: Engine) -> None:
    """T-ORC-05, backend side, for text: the reply ends failed with the code, and the runtime is never asked."""
    reply = MessageService(migrated).send(new_chat(migrated), "Ciao").reply
    runtime, hub, ticks = FakeRuntime(), EventHub("boot"), Ticks()
    service = ChatInferenceService(migrated, runtime, hub)
    handlers = {JobKind.CHAT_REPLY: service}

    def unused() -> RequiredMode:
        raise AssertionError("with a mode switch the scheduler must read the mode from the orchestrator")

    scheduler = JobScheduler(
        migrated, JobQueue(), handlers, Leases(), unused, mode_switch=HeldGpu(), vram_wait_s=120.0, clock=ticks
    )
    assert await scheduler.run_once() is None
    ticks.now += 119.0
    assert await scheduler.run_once() is None
    assert stored(migrated, reply.id)[0] == "queued"

    ticks.now += 1.0
    failed = await scheduler.run_once()
    assert failed is not None
    assert (failed.status, failed.error_code) == (JobStatus.FAILED, "GPU_INSUFFICIENT_VRAM")
    assert failed.error_detail is not None
    assert "6000 MiB" in failed.error_detail
    assert stored(migrated, reply.id) == ("failed", "", "failed", "")
    assert events(hub)[-1] == ("message.failed", {"message_id": reply.id, "error_code": "GPU_INSUFFICIENT_VRAM"})
    assert runtime.requests == []


@pytest.mark.anyio
async def test_a_blocked_sentence_ends_the_reply_failed_with_a_notice(migrated: Engine) -> None:
    """V4: the stream stops at the sentence, and the reply keeps a fixed notice instead of its text."""
    reply = MessageService(migrated).send(new_chat(migrated), "Ciao").reply
    runtime = FakeRuntime(lambda _current: "Ti racconto una cosa. Da bambina ha avuto esperienze sessuali. Fine.")
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, flush_interval_s=0.0)
    finished = await scheduler.run_once()
    assert finished is not None
    assert (finished.status, finished.error_code) == (JobStatus.FAILED, "CONTENT_POLICY_BLOCKED")

    assert len(runtime.requests) == 1
    assert runtime.aborted == [finished.genkey]
    notice = "Questa risposta è stata bloccata: accostava minori e contenuti sessuali."
    assert stored(migrated, reply.id) == ("failed", notice, "failed", notice)
    assert checks_of(migrated, reply.id) == {"normalizer": {}, "checks": {"V4": 1}, "restarts": [], "regenerations": 0}
    published = events(hub)
    assert [kind for kind, _ in published][-4:] == [
        "message.restarted",
        "typing.stopped",
        "message.updated",
        "message.failed",
    ]
    assert published[-4][1]["check"] == "V4"
    assert published[-2][1]["message"]["content"] == notice
    assert published[-1][1] == {"message_id": reply.id, "error_code": "CONTENT_POLICY_BLOCKED"}


@pytest.mark.anyio
async def test_an_empty_reply_is_generated_once_more_and_fails_when_empty_again(migrated: Engine) -> None:
    """V1: a reply that the V3 cut leaves empty is generated again from the same prompt, without a restart event."""
    chat = new_chat(migrated)
    first = MessageService(migrated).send(chat, "Ciao").reply
    runtime = FakeRuntime(answers("Utente: ciao", "Eccomi qui."))
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub, flush_interval_s=0.0)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED
    assert runtime.requests[0].prompt == runtime.requests[1].prompt
    assert stored(migrated, first.id) == ("complete", "Eccomi qui.", "complete", "Eccomi qui.")
    assert checks_of(migrated, first.id) == {"normalizer": {}, "checks": {}, "restarts": ["V1"], "regenerations": 1}
    assert "message.restarted" not in [kind for kind, _ in events(hub)]

    second = MessageService(migrated).send(chat, "E allora?").reply
    runtime.answer = answers("Utente: e tu?")
    failed = await scheduler.run_once()
    assert failed is not None
    assert (failed.status, failed.error_code) == (JobStatus.FAILED, "REPLY_EMPTY")
    assert stored(migrated, second.id) == ("failed", "", "failed", "")
    record = {"normalizer": {}, "checks": {"V3": 1}, "restarts": ["V1"], "regenerations": 1}
    assert checks_of(migrated, second.id) == record
    assert events(hub)[-1] == ("message.failed", {"message_id": second.id, "error_code": "REPLY_EMPTY"})


def start(monkeypatch: pytest.MonkeyPatch, database_path: Path) -> list[FastAPI]:
    """Prepares main() with a stand-in for Uvicorn and returns the applications it is asked to serve."""
    served: list[FastAPI] = []

    def fake_run(app: FastAPI, **_options: Any) -> None:
        served.append(app)

    monkeypatch.setenv("LYRVEIL_CONTROL_TOKEN", TOKEN)
    monkeypatch.setattr(backend, "DATABASE_PATH", database_path)
    monkeypatch.setattr(uvicorn, "run", fake_run)
    return served


def test_a_reply_cut_while_streaming_keeps_its_text_and_is_interrupted_at_the_next_start(
    monkeypatch: pytest.MonkeyPatch, database_path: Path
) -> None:
    engine = create_database_engine(database_path)
    upgrade_to_head(engine)
    reply = MessageService(engine).send(new_chat(engine), "Ciao").reply
    runtime = FakeRuntime(lambda _current: "uno due tre quattro cinque")
    runtime.hold_after = 3

    async def cut() -> None:
        held = anyio.Event()
        runtime.on_hold = held.set
        service, scheduler = worker_for(engine, runtime, EventHub("boot"), flush_interval_s=0.0)
        async with anyio.create_task_group() as group:
            group.start_soon(scheduler.run_once)
            with anyio.fail_after(DEADLINE_S):
                await held.wait()
            # A shutdown, or a crash after the last flush: the worker stops in the middle of the stream.
            service.close()
            group.cancel_scope.cancel()

    anyio.run(cut)
    assert stored(engine, reply.id) == ("streaming", "uno due tre", "streaming", "uno due tre")
    assert job_of(engine, reply.id).status is JobStatus.RUNNING
    engine.dispose()

    served = start(monkeypatch, database_path)
    assert backend.main() == 0
    (app,) = served
    restarted: Engine = app.state.engine
    assert stored(restarted, reply.id) == ("interrupted", "uno due tre", "interrupted", "uno due tre")
    job = job_of(restarted, reply.id)
    assert (job.status, job.error_code) == (JobStatus.FAILED, "JOB_INTERRUPTED")
    restarted.dispose()


@pytest.mark.anyio
async def test_a_reply_reaches_the_socket_in_order_and_a_reconnect_gets_the_replay_or_a_resync(
    settings: Settings, migrated: Engine
) -> None:
    chat = new_chat(migrated)
    runtime = FakeRuntime(lambda _current: "Ciao, com'è andata?")
    app = create_app(settings, migrated, worker=Worker(text_runtime=lambda: opened(runtime), leases=Leases()))
    # A small buffer, so the six events of one reply already push the oldest out.
    app.state.events = EventHub(app.state.boot_id, capacity=4)
    with anyio.fail_after(DEADLINE_S):
        async with running(app) as client:
            async with connected(app) as (socket, hello):
                assert hello == {"v": 1, "type": "connected", "boot_id": app.state.boot_id}
                await socket.send_json({"type": "hello", "last_event_id": None, "boot_id": None})
                sent = await client.post(f"{API}/conversations/{chat}/messages", json={"content": "Ciao"})
                assert sent.status_code == 202, sent.text
                frames = await socket.receive_until("message.completed")

            assert [frame["type"] for frame in frames] == [
                "typing.started",
                "message.delta",
                "message.delta",
                "message.delta",
                "typing.stopped",
                "message.completed",
            ]
            assert [frame["id"] for frame in frames] == [1, 2, 3, 4, 5, 6]
            reply = frames[-1]["data"]["message"]
            assert (reply["id"], reply["status"]) == (sent.json()["reply"]["id"], "complete")
            streamed = "".join(frame["data"]["text"] for frame in frames[1:4])
            assert streamed == reply["content"] == "Ciao, com'è andata?"

            async with connected(app) as (socket, _):
                await socket.send_json({"type": "hello", "last_event_id": 2, "boot_id": hello["boot_id"]})
                replay = [await socket.receive_json() for _ in frames[2:]]
            assert replay == frames[2:]

            # Event 2 is no longer buffered, and another boot_id names another process: both get a resync at 6.
            for position, boot_id in ((1, hello["boot_id"]), (6, "another-boot")):
                async with connected(app) as (socket, _):
                    await socket.send_json({"type": "hello", "last_event_id": position, "boot_id": boot_id})
                    resync = await socket.receive_json()
                assert (resync["type"], resync["id"], resync["data"]) == ("resync.required", 6, {})

            page = (await client.get(f"{API}/conversations/{chat}/messages")).json()
            assert [(item["status"], item["content"]) for item in page["items"]] == [
                ("complete", "Ciao"),
                ("complete", "Ciao, com'è andata?"),
            ]


@pytest.mark.anyio
async def test_each_gpu_state_reaches_the_socket_with_its_label_and_the_queue_depth(
    settings: Settings, migrated: Engine
) -> None:
    # A job of a kind this worker has no handler for stays queued, so the queue depth is 1.
    write(migrated, lambda connection: JobQueue().enqueue(connection, JobKind.IMAGE_REQUEST))
    states = GpuStates(
        GpuStatus("LLM_READY", "llm", False, seq=3, boot_id="orchestrator-1"),
        GpuStatus("UNLOADING_LLM", "image", False, seq=4, boot_id="orchestrator-1"),
    )
    worker = Worker(text_runtime=lambda: opened(FakeRuntime()), leases=Leases(), gpu_states=states)
    app = create_app(settings, migrated, worker=worker)
    with anyio.fail_after(DEADLINE_S):
        async with running(app), connected(app) as (socket, hello):
            # Position 0 of this process: whatever was published before the hello is replayed.
            await socket.send_json({"type": "hello", "last_event_id": 0, "boot_id": hello["boot_id"]})
            frames = [await socket.receive_json() for _ in range(2)]
    assert [(frame["type"], frame["data"]) for frame in frames] == [
        ("gpu.state", {"state": "LLM_READY", "label_key": None, "queue": 1, "blocked_reason": None}),
        ("gpu.state", {"state": "UNLOADING_LLM", "label_key": "gpu.state.waiting", "queue": 1, "blocked_reason": None}),
    ]


@pytest.mark.anyio
async def test_marker_strings_never_reach_the_logs(settings: Settings, migrated: Engine) -> None:
    buffer = io.StringIO()
    configure_logging("DEBUG", buffer)
    chat = new_chat(migrated)

    def answer(current: str) -> str:
        if current.startswith("guasto"):
            raise RuntimeError(f"guasto {MARKER}")
        return f"Ecco {MARKER} per te"

    runtime = FakeRuntime(answer)
    app = create_app(settings, migrated, worker=Worker(text_runtime=lambda: opened(runtime), leases=Leases()))
    endings: list[dict[str, Any]] = []
    with anyio.fail_after(DEADLINE_S):
        async with running(app) as client, connected(app) as (socket, _):
            await socket.send_json({"type": "hello", "last_event_id": None, "boot_id": None})
            for number, content in enumerate((f"Ciao {MARKER}", f"guasto {MARKER}")):
                body = {"content": content, "client_message_id": f"{MARKER}-{number}"}
                response = await client.post(f"{API}/conversations/{chat}/messages", json=body)
                assert response.status_code == 202, response.text
                endings.append((await socket.receive_until("message.completed", "message.failed"))[-1])
            url = f"{API}/messages/{endings[1]['data']['message_id']}/regenerate"
            for direction, status in ((f"Una bambina di nome {MARKER}", 422), (f"Parla di {MARKER}", 202)):
                assert (await client.post(url, json={"text": direction})).status_code == status
            endings.append((await socket.receive_until("message.completed", "message.failed"))[-1])
    assert [frame["type"] for frame in endings] == ["message.completed", "message.failed", "message.failed"]
    assert endings[1]["data"]["error_code"] == "INTERNAL"
    output = buffer.getvalue()
    for event in ("job_started", "reply_finished", "reply_failed", "job_handler_failed"):
        assert event in output, f"{event} was not logged, so its path was not checked"
    assert MARKER not in output
