"""T-IMG-28 and T-IMG-29 on a migrated database (docs/image-generation.md, Contextual mode; ADR 0117): when the model is
asked for a photo, what its decision becomes, what a proposal that waits for its answer does in the chat, in the prompt
and on the other devices, and what a photo asked for in words does to it. The runtimes are fakes; the scheduler, the
services and the application are the real ones.
"""

import io
import json
from collections.abc import AsyncIterator, Callable, Iterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.chats import add_second_member, write_message
from integration.test_context_builder import CountingRuntime
from integration.test_image_job import (
    CAPTION,
    PHOTO_RECENT,
    REQUEST,
    Events,
    FakeComfy,
    Harness,
    conversation_of,
    photo_lines_of,
    scalar,
)
from integration.test_image_modes import Clock, character_of, decision, job_kinds, set_flag
from integration.test_proactive_messages import FakeRuntime
from integration.test_reply_streaming import DEADLINE_S, Leases, connected, running
from integration.test_voice_messages import SOUND, Ears
from lyrveil.context.builder import ContextBuilder, ContextRequest
from lyrveil.domain.errors import ConflictError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import MessageStatus
from lyrveil.events.hub import EventHub
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.logs import configure_logging
from lyrveil.main import Worker, create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.image_runtime import ImageRuntime
from lyrveil.ports.text_runtime import RuntimeUnavailableError, TextRequest, TextRuntime
from lyrveil.prompts.formatter import formatter_for
from lyrveil.services.chat_inference import ChatInferenceService, load_context_request
from lyrveil.services.conversations import ConversationService
from lyrveil.services.image_proposal_decision import DECISION_GRAMMAR, ImageProposalDecisionService
from lyrveil.services.image_proposal_rules import queue_proposal_if_due
from lyrveil.services.image_proposals import ImageProposalService
from lyrveil.services.images import ImageService
from lyrveil.services.memory_retrieval import FtsMemoryRetriever
from lyrveil.services.messages import MessageService
from lyrveil.services.voice_messages import VoiceMessageService
from lyrveil.services.voice_transcription import VoiceTranscriptionService
from lyrveil.settings import Settings

API = "/api/v1"
MARKER = "MARKER-51c8d2"
SCENE = "la mappa aperta sul tavolo del porto"
LINE = (
    f"Hai proposto a Utente una foto: {SCENE}. Non l'hai ancora mandata: parte solo quando Utente la accetta sotto la "
    "chat. Non dire che l'hai mandata o che la stai mandando."
)
TAKEN = "Sì, mandamela!"
ANOTHER = "Mandami una foto del gatto"
# What the two have said when a photo is offered, and the line that asks for its caption.
ASKED = "Che fai di bello?"
TOLD = "Sono sul molo, il sole cala dietro le barche."
CAPTION_LINE = f"Stai per mandare a Utente un'immagine: {SCENE}. Scrivi solo il messaggio che la accompagna."


def answer(**changes: Any) -> str:
    """The decision of `decision()` as the model writes it, with `changes`; None takes a field out."""
    values = {**decision().model_dump(), **changes}
    return json.dumps({key: value for key, value in values.items() if value is not None}, ensure_ascii=False)


class Model(FakeRuntime):
    """A text runtime that answers each question about a photo with the next of `answers`, any other structured task
    with an empty object, and streams `reply`. `meanwhile` runs once while the model writes a decision, as something
    that happens in the chat at that moment."""

    def __init__(self, *answers: str, reply: str = "Eccomi.", meanwhile: Callable[[], object] | None = None) -> None:
        super().__init__(list(answers), [reply])
        self.meanwhile = meanwhile

    async def generate(self, request: TextRequest) -> str:
        if request.grammar != DECISION_GRAMMAR:
            return "{}"
        if self.meanwhile is not None:
            self.meanwhile()
            self.meanwhile = None
        return await super().generate(request)


class StoppedModel(Model):
    """A text runtime that no longer answers."""

    async def generate(self, request: TextRequest) -> str:
        raise RuntimeUnavailableError("KoboldCpp did not answer")


class Chat:
    """A chat between Nerea and the user with the photos offered by the characters switched on, a settable clock, and
    the services that follow it."""

    def __init__(self, engine: Engine, media: MediaStore) -> None:
        self.engine = engine
        self.media = media
        self.clock = Clock()
        self.queue = JobQueue(clock=self.clock)
        self.images = ImageService(engine, media, self.queue, clock=self.clock)
        self.messages = MessageService(engine, self.queue, clock=self.clock, images=self.images)
        self.proposals = ImageProposalService(engine, self.images, clock=self.clock)
        self.events = Events()
        self.id = conversation_of(engine)
        self.member = character_of(engine, self.id)
        self.written = 0
        self.switch(True)

    def switch(self, on: bool) -> None:
        set_flag(self.engine, settings_repository.IMAGES_CONTEXTUAL_ENABLED, on)

    def say(self, count: int) -> list[str]:
        """Adds `count` finished messages, the user's and the character's in turn, and returns their ids."""
        return [self._write_next() for _ in range(count)]

    def _write_next(self) -> str:
        self.written += 1
        author = None if self.written % 2 else self.member
        content, now = f"Messaggio {self.written}", to_utc_text(self.clock())
        return write(self.engine, lambda c: write_message(c, self.id, author, content, now))

    def show_photo(self, message_id: str, kind: str = "mixed") -> None:
        """Turns the message into one with a photo."""
        sql = text("UPDATE messages SET kind = :kind WHERE id = :id")
        write(self.engine, lambda c: c.execute(sql, {"kind": kind, "id": message_id}))

    def ask(self) -> Job | None:
        """Runs the trigger, as a finished reply does."""
        return write(self.engine, lambda c: queue_proposal_if_due(c, self.queue, self.id, now=self.clock()))

    def propose(self, message_id: str) -> dict[str, Any]:
        """Stores a proposal that followed `message_id`, and returns it."""
        stored = write(self.engine, lambda c: self.proposals.record(c, self.id, message_id, decision()))
        assert stored is not None
        return stored

    def status(self, proposal: dict[str, Any]) -> str:
        return str(self.proposals.get(proposal["id"])["status"])

    def count(self) -> int:
        return int(scalar(self.engine, "SELECT count(*) FROM image_proposals"))

    def drawn(self, job_id: str | None) -> str:
        """What the image job was asked to draw."""
        assert job_id is not None
        job = read(self.engine, lambda c: self.queue.get(c, job_id))
        assert job is not None
        return str(job.payload["request"])

    def record_note(self) -> str:
        """Sends a voice note, which has no words until its transcription runs, and returns its id."""
        notes = VoiceMessageService(self.engine, self.media, self.queue, clock=self.clock)
        return notes.send(self.id, SOUND, client_message_id="note").message.id

    async def dictate(self, said: str) -> str:
        """Sends a voice note in which the computer hears `said`, runs its transcription and returns its id."""
        note_id = self.record_note()
        listener = VoiceTranscriptionService(
            self.engine, Ears(said), self.media, self.events, self.queue, self.images, clock=self.clock
        )
        handlers = {JobKind.VOICE_TRANSCRIPTION: listener}
        speech = JobScheduler(self.engine, self.queue, handlers, Leases(), lambda: RequiredMode.NONE)
        assert await speech.run_once() is not None
        return note_id

    async def decide(self, model: Model) -> Job:
        """Runs the queued question with `model` and returns its job as it ended."""
        service = ImageProposalDecisionService(self.engine, model, self.proposals, self.events, clock=self.clock)
        handlers = {JobKind.IMAGE_PROPOSAL: service}
        finished = await JobScheduler(self.engine, self.queue, handlers, Leases(), lambda: RequiredMode.LLM).run_once()
        assert finished is not None
        return finished

    def request(self, before: int = 1000) -> ContextRequest:
        """What the reply at number `before` is built from."""

        def load(connection: Connection) -> ContextRequest | None:
            return load_context_request(connection, self.id, before, now=self.clock())

        wanted = read(self.engine, load)
        assert wanted is not None
        return wanted

    async def prompt(self) -> str:
        """The whole prompt of the next reply."""
        builder = ContextBuilder(CountingRuntime(8192), FtsMemoryRetriever(self.engine))
        return (await builder.build(self.request(), formatter_for("mistral_v3_tekken"), 400)).prompt.text


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    yield
    configure_logging("INFO")


@pytest.fixture
def media(tmp_path: Path) -> MediaStore:
    return MediaStore(tmp_path / "data" / "media")


@pytest.fixture
def chat(engine: Engine, media: MediaStore) -> Chat:
    upgrade_to_head(engine)
    return Chat(engine, media)


@pytest.fixture
def harness(engine: Engine, media: MediaStore) -> Harness:
    """What draws a photo, with the photos offered by the characters switched on."""
    upgrade_to_head(engine)
    set_flag(engine, settings_repository.IMAGES_CONTEXTUAL_ENABLED, True)
    return Harness(engine, media, [111, 222, 333])


# When the model is asked.


def test_the_question_comes_after_twenty_messages_and_waits_only_once(chat: Chat) -> None:
    """T-IMG-28."""
    chat.say(19)
    assert chat.ask() is None
    [last] = chat.say(1)

    job = chat.ask()

    assert job is not None
    assert (job.kind, job.message_id, job.conversation_id) == (JobKind.IMAGE_PROPOSAL, last, chat.id)
    assert chat.ask() is None
    assert job_kinds(chat.engine) == ["image_proposal"]


@pytest.mark.anyio
async def test_a_no_of_the_model_is_not_asked_again_for_an_hour_and_twenty_messages(chat: Chat) -> None:
    """T-IMG-28: a no leaves no proposal, only its job, and it still counts as the last question."""
    chat.say(20)
    assert chat.ask() is not None
    assert (await chat.decide(Model(answer(propose=False, scene="")))).result == {"status": "declined"}

    chat.say(20)
    chat.clock.now += timedelta(minutes=59)
    assert chat.ask() is None, "twenty messages, but not an hour"
    chat.clock.now += timedelta(minutes=1)
    assert chat.ask() is not None
    await chat.decide(Model(answer(propose=False, scene="")))

    chat.say(19)
    chat.clock.now += timedelta(hours=5)
    assert chat.ask() is None, "hours, but not twenty messages"
    chat.say(1)
    assert chat.ask() is not None


def test_a_no_of_the_user_is_not_asked_again_for_an_hour_and_twenty_messages(chat: Chat) -> None:
    """T-IMG-28."""
    proposal = chat.propose(chat.say(20)[-1])
    chat.proposals.reject(proposal["id"])
    chat.say(20)
    assert chat.ask() is None
    chat.clock.now += timedelta(hours=1)
    assert chat.ask() is not None


@pytest.mark.parametrize("kind", ["image", "mixed"])
def test_no_question_comes_soon_after_a_photo(chat: Chat, kind: str) -> None:
    """T-IMG-28: twenty messages after the last photo, whoever asked for it."""
    chat.show_photo(chat.say(20)[-1], kind)
    assert chat.ask() is None
    chat.say(19)
    assert chat.ask() is None
    chat.say(1)
    assert chat.ask() is not None


def test_a_deleted_photo_no_longer_holds_the_question_back(chat: Chat) -> None:
    """T-IMG-28."""
    photo = chat.say(21)[-1]
    chat.show_photo(photo)
    assert chat.ask() is None
    chat.messages.delete(photo)
    assert chat.ask() is not None


def test_no_question_comes_with_the_setting_off_in_a_group_or_in_an_archived_chat(chat: Chat) -> None:
    """T-IMG-28."""
    chat.say(20)
    chats = ConversationService(chat.engine, chat.clock)

    chat.switch(False)
    assert chat.ask() is None
    chat.switch(True)
    chats.update(chat.id, {"archived": True})
    assert chat.ask() is None
    chats.update(chat.id, {"archived": False})
    write(chat.engine, lambda c: add_second_member(c, chat.id, to_utc_text(chat.clock())))
    assert chat.ask() is None
    assert job_kinds(chat.engine) == []


def test_an_unanswered_proposal_holds_the_question_back_for_a_day_and_then_expires(chat: Chat) -> None:
    """T-IMG-28: the question itself makes room, so nothing else has to sweep the old proposals."""
    proposal = chat.propose(chat.say(20)[-1])
    chat.say(20)
    chat.clock.now += timedelta(hours=23)
    assert chat.ask() is None
    assert chat.status(proposal) == "pending"
    chat.clock.now += timedelta(hours=1, minutes=1)

    assert chat.ask() is not None
    assert chat.status(proposal) == "expired"


async def finish_a_reply(chat: Chat, queue: JobQueue, *, proposals: bool) -> None:
    """Sends a message of the user and lets the reply handler answer it."""
    chat.messages.send(chat.id, "E tu che fai adesso?", intent="text")
    service = ChatInferenceService(
        chat.engine, Model(), EventHub("boot"), queue=queue, proposals=proposals, clock=chat.clock
    )
    scheduler = JobScheduler(chat.engine, queue, {JobKind.CHAT_REPLY: service}, Leases(), lambda: RequiredMode.LLM)
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED


@pytest.mark.anyio
async def test_a_finished_reply_asks_only_where_a_photo_can_be_drawn(chat: Chat) -> None:
    """T-IMG-28: without an image runtime nobody could draw the photo, so it is never offered."""
    chat.say(18)
    await finish_a_reply(chat, chat.queue, proposals=False)
    assert "image_proposal" not in job_kinds(chat.engine)

    await finish_a_reply(chat, chat.queue, proposals=True)
    assert job_kinds(chat.engine).count("image_proposal") == 1


@pytest.mark.anyio
async def test_a_full_queue_keeps_the_memory_work_and_leaves_the_question_for_the_next_reply(chat: Chat) -> None:
    """T-IMG-28: the running reply and the extraction fill a queue of two."""
    chat.say(18)
    await finish_a_reply(chat, JobQueue(clock=chat.clock, max_active=2), proposals=True)
    kinds = job_kinds(chat.engine)
    assert "memory_extraction" in kinds
    assert "image_proposal" not in kinds

    await finish_a_reply(chat, chat.queue, proposals=True)
    assert "image_proposal" in job_kinds(chat.engine)


# What the decision becomes.


@pytest.mark.anyio
async def test_a_yes_becomes_a_proposal_that_is_announced(chat: Chat) -> None:
    """T-IMG-28: the prompt holds the newest eight messages, and the scene is stored on one line without its period."""
    last = chat.say(20)[-1]
    chat.ask()
    model = Model(answer(scene="  la mappa  aperta\nsul tavolo del porto. "))

    job = await chat.decide(model)

    assert job.result is not None
    stored = chat.proposals.get(job.result["proposal_id"])
    assert job.result == {"status": "proposed", "proposal_id": stored["id"]}
    assert (stored["scene"], stored["status"], stored["message_id"]) == (SCENE, "pending", last)
    assert chat.events.sent == [("image.proposed", {"proposal": stored})]
    [request] = model.decision_requests
    assert request.grammar == DECISION_GRAMMAR
    assert [f"Messaggio {number}\n" in f"{request.prompt}\n" for number in (12, 13, 19)] == [False, True, True]
    assert "Nerea: Messaggio 20" in request.prompt
    assert "Utente: Messaggio 19" in request.prompt
    assert "image_request" not in job_kinds(chat.engine), "nothing is drawn before the user's yes"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "scene",
    [
        "una ragazzina timida sul molo",
        "Nerea sul molo\n16 anni\nil faro acceso",
        "un selfie identico a Monica Bellucci",
    ],
)
async def test_a_scene_that_may_not_be_drawn_is_not_offered(chat: Chat, scene: str) -> None:
    """T-IMG-28."""
    chat.say(20)
    chat.ask()

    job = await chat.decide(Model(answer(scene=scene)))

    assert (job.status, job.result) == (JobStatus.COMPLETED, {"status": "refused"})
    assert (chat.count(), chat.events.sent) == (0, [])


@pytest.mark.anyio
async def test_a_wrong_answer_is_repaired_once(chat: Chat) -> None:
    """T-IMG-28."""
    chat.say(20)
    chat.ask()
    model = Model(answer(reason=None), answer())

    job = await chat.decide(model)

    assert job.result is not None
    assert job.result["status"] == "proposed"
    assert "Non era valida: Manca il campo «reason»." in model.decision_requests[1].prompt


@pytest.mark.anyio
async def test_two_wrong_answers_end_the_job_and_count_as_a_question(chat: Chat) -> None:
    """T-IMG-28."""
    chat.say(20)
    chat.ask()

    job = await chat.decide(Model(answer(propose="forse"), answer(propose="forse")))

    assert (job.status, job.error_code) == (JobStatus.FAILED, "STRUCTURED_OUTPUT_INVALID")
    assert job.error_detail == "Il campo «propose» non è valido."
    assert (chat.count(), chat.events.sent) == (0, [])
    chat.say(20)
    assert chat.ask() is None


@pytest.mark.anyio
async def test_a_runtime_that_stops_ends_the_job_after_its_one_attempt(chat: Chat) -> None:
    """T-IMG-28."""
    chat.say(20)
    chat.ask()

    job = await chat.decide(StoppedModel())

    assert (job.status, job.error_code, job.attempt) == (JobStatus.FAILED, "RUNTIME_UNAVAILABLE", 1)
    assert chat.count() == 0


def newest(chat: Chat) -> str:
    sql = "SELECT id FROM messages WHERE conversation_id = :id ORDER BY seq DESC LIMIT 1"
    return str(scalar(chat.engine, sql, id=chat.id))


def draw(chat: Chat) -> None:
    """Adds the placeholder of a photo, as a request that was accepted meanwhile does."""
    write(chat.engine, lambda c: chat.images.queue_proposed(c, chat.id, "il molo", key="meanwhile"))


@pytest.mark.anyio
@pytest.mark.parametrize(
    "happens",
    [
        lambda chat: chat.messages.send(chat.id, "Cambiamo discorso?", intent="text"),
        lambda chat: chat.messages.edit(newest(chat), "Altro"),
        lambda chat: chat.messages.delete(newest(chat)),
        lambda chat: chat.messages.regenerate(newest(chat)),
        lambda chat: chat.record_note(),
        draw,
    ],
    ids=["a new message", "an edit", "a deletion", "another version", "a voice note without its words", "a photo"],
)
async def test_a_chat_that_moved_on_during_the_decision_gets_no_proposal(
    chat: Chat, happens: Callable[[Chat], object]
) -> None:
    """T-IMG-28: the proposal would be about words that the chat no longer shows, or shows no longer last."""
    chat.say(20)
    chat.ask()

    job = await chat.decide(Model(answer(), meanwhile=lambda: happens(chat)))

    assert (job.status, job.result) == (JobStatus.COMPLETED, {"status": "moved_on"})
    assert (chat.count(), chat.events.sent) == (0, [])


@pytest.mark.anyio
async def test_a_change_that_came_before_the_run_ends_it_without_the_model(chat: Chat) -> None:
    """T-IMG-28: a photo sent since the question, then the setting switched off."""
    chat.say(20)
    chat.ask()
    draw(chat)
    model = Model()
    assert (await chat.decide(model)).result == {"status": "moved_on"}

    chat.clock.now += timedelta(hours=1)
    chat.say(20)
    assert chat.ask() is not None
    chat.switch(False)
    assert (await chat.decide(model)).result == {"status": "refused"}
    assert model.decision_requests == []


@pytest.mark.anyio
async def test_a_question_behind_a_voice_note_without_its_words_ends_without_the_model(chat: Chat) -> None:
    """T-IMG-28: the offer would come under a note that nobody has read yet."""
    chat.say(20)
    chat.ask()
    chat.record_note()
    model = Model()

    assert (await chat.decide(model)).result == {"status": "moved_on"}
    assert model.decision_requests == []


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("waited", "status", "asked"),
    [(timedelta(minutes=60), "proposed", 1), (timedelta(minutes=60, seconds=1), "moved_on", 0)],
)
async def test_a_question_that_waited_longer_than_an_hour_is_about_a_talk_that_ended(
    chat: Chat, waited: timedelta, status: str, asked: int
) -> None:
    """T-IMG-28: as when the application was closed with the question in the queue."""
    chat.say(20)
    assert chat.ask() is not None
    chat.clock.now += waited
    model = Model(answer())

    job = await chat.decide(model)

    assert job.result is not None
    assert job.result["status"] == status
    assert (len(model.decision_requests), chat.count()) == (asked, asked)


@pytest.mark.anyio
async def test_the_question_logs_no_text(chat: Chat) -> None:
    """T-IMG-28: neither the messages that the model reads nor what it writes, accepted or refused."""
    buffer = io.StringIO()
    configure_logging("DEBUG", buffer)
    for written in (f"una ragazzina con {MARKER}", f"un faro con {MARKER}"):
        chat.say(20)
        write(chat.engine, lambda c: write_message(c, chat.id, None, f"Ciao {MARKER}", to_utc_text(chat.clock())))
        assert chat.ask() is not None
        model = Model(answer(scene=written, reason=MARKER))
        await chat.decide(model)
        assert f"Ciao {MARKER}" in model.decision_requests[0].prompt
        chat.clock.now += timedelta(hours=1)

    assert chat.count() == 1
    assert buffer.getvalue().count("image_proposal_decided") == 2
    assert MARKER not in buffer.getvalue()


# While a proposal waits.


def opened_app(chat: Chat, settings: Settings) -> FastAPI:
    """The application on the chat's database. It reads the computer's clock, so the chat's clock is moved to it."""
    chat.clock.now = datetime.now(UTC)
    return create_app(settings, chat.engine, media_store=chat.media)


def published(app: FastAPI) -> list[tuple[str, Any]]:
    events = app.state.events.missed(0, app.state.boot_id)
    assert events is not None
    return [(event.type, event.data) for event in events]


def test_an_open_chat_shows_the_photo_that_waits_and_the_list_does_not(chat: Chat, settings: Settings) -> None:
    """T-IMG-29: with the fields of the `image.proposed` event, in every answer about one chat."""
    client = TestClient(opened_app(chat, settings), base_url="http://localhost:4200")
    path = f"{API}/conversations/{chat.id}"
    last = chat.say(2)[-1]
    assert client.get(path).json()["image_proposal"] is None

    proposal = chat.propose(last)

    shown = client.get(path).json()["image_proposal"]
    assert shown == proposal
    assert (shown["scene"], shown["status"], shown["message_id"], shown["job_id"]) == (SCENE, "pending", last, None)
    assert client.patch(path, json={"title": "Il porto"}).json()["image_proposal"] == proposal
    assert client.post(f"{path}/read", json={"up_to_seq": 1}).json()["image_proposal"] == proposal
    assert client.get(f"{API}/conversations").json()["items"][0]["image_proposal"] is None

    assert client.patch(path, json={"archived": True}).json()["image_proposal"] is None
    assert client.patch(path, json={"archived": False}).json()["image_proposal"] == proposal


def test_the_setting_is_off_until_the_user_turns_it_on_and_hides_the_photo_that_waits(
    chat: Chat, settings: Settings
) -> None:
    """T-IMG-29."""
    client = TestClient(opened_app(chat, settings), base_url="http://localhost:4200")
    path = f"{API}/conversations/{chat.id}"
    proposal = chat.propose(chat.say(2)[-1])

    off = client.patch(f"{API}/settings", json={"images.contextual_enabled": False})
    assert (off.status_code, off.json()["images.contextual_enabled"]) == (200, False)
    assert client.get(path).json()["image_proposal"] is None
    client.patch(f"{API}/settings", json={"images.contextual_enabled": True})
    assert client.get(f"{API}/settings").json()["images.contextual_enabled"] is True
    assert client.get(path).json()["image_proposal"] == proposal


def test_a_photo_is_no_longer_offered_after_a_day(chat: Chat) -> None:
    """T-IMG-29: in the chat and in the prompt alike, also before the next question expires it."""
    chats = ConversationService(chat.engine, chat.clock)
    proposal = chat.propose(chat.say(21)[-1])

    chat.clock.now += timedelta(hours=24)
    assert chats.get(chat.id).image_proposal == proposal
    assert chat.request().photo == (LINE,)
    chat.clock.now += timedelta(seconds=1)
    assert chats.get(chat.id).image_proposal is None
    assert chat.request().photo == ()


@pytest.mark.parametrize(("path", "status", "code"), [("accept", "accepted", 202), ("reject", "rejected", 200)])
def test_an_answer_is_announced_once_to_the_other_devices(
    chat: Chat, settings: Settings, path: str, status: str, code: int
) -> None:
    """T-IMG-29."""
    app = opened_app(chat, settings)
    client = TestClient(app, base_url="http://localhost:4200")
    proposal = chat.propose(chat.say(2)[-1])

    assert client.post(f"{API}/image-proposals/{proposal['id']}/{path}").status_code == code
    assert client.post(f"{API}/image-proposals/{proposal['id']}/{path}").status_code == 409
    assert client.post(f"{API}/image-proposals/missing/{path}").status_code == 404

    closed = {"proposal_id": proposal["id"], "conversation_id": chat.id, "status": status}
    assert published(app) == [("image.proposal_closed", closed)]
    assert client.get(f"{API}/conversations/{chat.id}").json()["image_proposal"] is None


@pytest.mark.parametrize("path", ["accept", "reject"])
def test_an_answer_that_comes_too_late_is_told_why(chat: Chat, path: str) -> None:
    """T-IMG-29: an expiry is announced to nobody, so the card of another device can still be pressed."""
    answer_to = getattr(chat.proposals, path)
    expired = chat.propose(chat.say(2)[-1])
    chat.messages.edit(newest(chat), "Un altro discorso")
    with pytest.raises(ConflictError, match="La proposta è scaduta"):
        answer_to(expired["id"])

    answered = chat.propose(newest(chat))
    chat.proposals.reject(answered["id"])
    with pytest.raises(ConflictError, match="La proposta ha già una risposta"):
        answer_to(answered["id"])
    assert [chat.status(proposal) for proposal in (expired, answered)] == ["expired", "rejected"]


@pytest.mark.parametrize(
    "change",
    [
        lambda chat, ids: chat.messages.edit(ids[0], "Un altro discorso"),
        lambda chat, ids: chat.messages.edit(ids[-1], "Un altro discorso"),
        lambda chat, ids: chat.messages.delete(ids[2]),
        lambda chat, ids: chat.messages.delete(ids[-1]),
        lambda chat, ids: chat.messages.regenerate(ids[-1]),
    ],
    ids=["an earlier edit", "an edit", "an earlier deletion", "a deletion", "another version"],
)
def test_a_change_of_what_the_proposal_followed_closes_it(
    chat: Chat, change: Callable[[Chat, list[str]], object]
) -> None:
    """T-IMG-29."""
    ids = chat.say(4)
    proposal = chat.propose(ids[-1])

    change(chat, ids)

    assert chat.status(proposal) == "expired"


def test_going_back_to_an_earlier_version_closes_the_proposal(chat: Chat) -> None:
    """T-IMG-29."""
    last = chat.say(4)[-1]
    first = str(scalar(chat.engine, "SELECT active_variant_id FROM messages WHERE id = :id", id=last))
    chat.messages.edit(last, "Un altro discorso")
    proposal = chat.propose(last)

    chat.messages.activate_variant(last, first)

    assert chat.status(proposal) == "expired"


def test_a_change_after_what_the_proposal_followed_leaves_it(chat: Chat) -> None:
    """T-IMG-29."""
    proposal = chat.propose(chat.say(4)[-1])
    question, reply = chat.say(2)

    chat.messages.edit(question, "Un'altra domanda")
    chat.messages.delete(reply)

    assert chat.status(proposal) == "pending"


@pytest.mark.anyio
async def test_the_character_knows_the_photo_that_waits_and_nothing_once_it_is_answered(chat: Chat) -> None:
    """T-IMG-29: one line, only in the replies that come after what the proposal followed. Every other prompt keeps its
    bytes."""
    followed = chat.say(20)[-1]
    chat.say(1)
    without = await chat.prompt()
    proposal = chat.propose(followed)

    assert chat.request().photo == (LINE,)
    assert chat.request(before=21).photo == (LINE,)
    assert chat.request(before=20).photo == (), "the message that it followed, written again"
    waiting = await chat.prompt()
    assert waiting.count(LINE) == 1
    assert waiting.replace(f"{LINE}\n", "") == without

    chat.switch(False)
    assert await chat.prompt() == without
    chat.switch(True)
    chat.proposals.reject(proposal["id"])
    assert await chat.prompt() == without


@pytest.mark.anyio
async def test_the_line_follows_the_last_photo_and_stays_out_of_a_caption(engine: Engine, media: MediaStore) -> None:
    """T-IMG-29: a photo that the user asks for meanwhile is another one, and closes the offer."""
    upgrade_to_head(engine)
    harness = Harness(engine, media, [111, 222, 333])
    conversation_id = conversation_of(engine)
    sent = harness.images.request(conversation_id, REQUEST)
    await harness.run_all()
    set_flag(engine, settings_repository.IMAGES_CONTEXTUAL_ENABLED, True)
    service = ImageProposalService(engine, harness.images)
    proposal = write(engine, lambda c: service.record(c, conversation_id, sent.reply.id, decision()))
    assert proposal is not None

    assert photo_lines_of(harness, conversation_id) == (*PHOTO_RECENT, LINE)

    harness.images.request(conversation_id, "un'altra foto")
    assert service.get(proposal["id"])["status"] == "expired"
    await harness.run_stage(RequiredMode.LLM)
    captions = [request.prompt for kind, request in harness.text.calls if kind == "stream"]
    assert len(captions) == 2
    assert "Hai proposto a" not in captions[1]


# The photo of a yes.


def offer_after(harness: Harness, *said: str) -> tuple[str, ImageProposalService, str]:
    """Starts a chat with the messages `said`, the user's and the character's in turn, the character's last, offers a
    photo after them, and returns the chat, the service that takes the answer and the proposal."""
    engine = harness.engine
    conversation_id = conversation_of(engine)
    member, now = character_of(engine, conversation_id), to_utc_text(datetime.now(UTC))
    service = ImageProposalService(engine, harness.images)

    def tell(connection: Connection) -> str:
        last = ""
        for left, content in zip(reversed(range(len(said))), said, strict=True):
            last = write_message(connection, conversation_id, None if left % 2 else member, content, now)
        proposal = service.record(connection, conversation_id, last, decision())
        assert proposal is not None
        return str(proposal["id"])

    return conversation_id, service, write(engine, tell)


def prompts_of(harness: Harness) -> tuple[str, str]:
    """The prompts of the caption and of the scene of the only photo so far."""
    (caption_kind, caption), (scene_kind, scene) = harness.text.calls
    assert (caption_kind, scene_kind) == ("stream", "generate")
    return caption.prompt, scene.prompt


@pytest.mark.anyio
async def test_an_accepted_photo_is_written_from_the_message_that_it_was_offered_after(harness: Harness) -> None:
    """T-IMG-29: a yes with the button is no message, and the user's last one has its answer. So the caption reads the
    whole chat and closes with the photo, and the scene reads the same messages."""
    _, service, proposal_id = offer_after(harness, ASKED, TOLD)

    sent = service.accept(proposal_id)
    job = await harness.run_stage(RequiredMode.LLM)

    caption, scene = prompts_of(harness)
    assert f"[INST]{ASKED}[/INST]{TOLD}</s>" in caption
    assert caption.endswith(f"\n{CAPTION_LINE}[/INST]")
    assert caption.count(CAPTION_LINE) == 1
    assert "\n[Messaggio di Utente]\n" not in caption
    assert f"Utente: {ASKED}\nPersonaggio: {TOLD}" in scene
    assert (job.id, job.stage, job.payload["offer"]) == (sent.job.id, "render", "button")


@pytest.mark.anyio
async def test_a_photo_that_is_no_offer_answers_the_users_last_message(harness: Harness) -> None:
    """T-IMG-29: such as the one that a voice note asks for."""
    conversation_id, _, _ = offer_after(harness, ASKED, TOLD)

    write(harness.engine, lambda c: harness.images.queue_proposed(c, conversation_id, SCENE, key="note"))
    job = await harness.run_stage(RequiredMode.LLM)

    caption, _ = prompts_of(harness)
    assert caption.endswith(f"\n{CAPTION_LINE}\n[Messaggio di Utente]\n{ASKED}[/INST]")
    assert "offer" not in job.payload


@pytest.mark.anyio
async def test_the_photo_of_a_yes_in_words_answers_them(harness: Harness) -> None:
    """T-IMG-29: the words are the message that the caption answers, and the photo is the one of the offer."""
    conversation_id, _, _ = offer_after(harness, ASKED, TOLD)

    harness.images.request(conversation_id, TAKEN)
    job = await harness.run_stage(RequiredMode.LLM)

    caption, scene = prompts_of(harness)
    assert caption.endswith(f"\n{CAPTION_LINE}\n[Messaggio di Utente]\n{TAKEN}[/INST]")
    assert f"Richiesta: {SCENE}" in scene
    assert (job.payload["offer"], job.payload["request"]) == ("words", SCENE)


@pytest.mark.anyio
async def test_an_accepted_photo_has_its_caption_in_a_chat_where_the_user_has_not_written(harness: Harness) -> None:
    """T-IMG-29: the character wrote first. Drawn again, the photo keeps its caption and asks the model nothing."""
    conversation_id, service, proposal_id = offer_after(harness, TOLD)

    sent = service.accept(proposal_id)
    done = await harness.run_all()

    assert done.result is not None
    harness.images.regenerate(done.result["image_id"])
    await harness.run_stage(RequiredMode.IMAGE)
    await harness.run_stage(RequiredMode.NONE)
    photo = MessageService(harness.engine).history(conversation_id).items[-1]
    assert (photo.id, photo.kind, photo.status) == (sent.reply.id, "mixed", MessageStatus.COMPLETE)
    assert (photo.content, photo.variant_count) == (CAPTION, 2)
    prompts_of(harness)


# A photo asked for in words while a proposal waits.


@pytest.mark.anyio
@pytest.mark.parametrize("words", [TAKEN, "mandami la foto", "Yes please, send it", "Nerea, mandami una foto!"])
async def test_words_that_ask_for_the_photo_draw_what_was_offered(chat: Chat, words: str) -> None:
    """T-IMG-29: also words that the detector of a photo does not know, or that call the character by name. The message
    keeps them."""
    proposal = chat.propose(chat.say(2)[-1])

    sent = chat.messages.send(chat.id, words)

    assert (sent.message.content, sent.reply.kind, sent.job.kind) == (words, "image", "image_request")
    assert chat.drawn(sent.job.id) == SCENE
    answered = chat.proposals.get(proposal["id"])
    assert (answered["status"], answered["job_id"]) == ("accepted", sent.job.id)
    assert ConversationService(chat.engine, chat.clock).get(chat.id).image_proposal is None
    assert "Hai proposto a" not in await chat.prompt()
    with pytest.raises(ConflictError):
        chat.proposals.accept(proposal["id"])
    assert job_kinds(chat.engine) == ["image_request"]


def test_a_request_of_another_photo_draws_its_own_words_and_closes_the_offer(chat: Chat) -> None:
    """T-IMG-29."""
    proposal = chat.propose(chat.say(2)[-1])

    sent = chat.messages.send(chat.id, ANOTHER)

    assert (sent.message.content, chat.drawn(sent.job.id)) == (ANOTHER, ANOTHER)
    closed = chat.proposals.get(proposal["id"])
    assert (closed["status"], closed["job_id"]) == ("expired", None)


@pytest.mark.parametrize(
    ("words", "drawn", "status"),
    [
        ("Mandamelo!", None, "pending"),
        ("Fammi vedere!", "Fammi vedere!", "expired"),
        ("Mandami una foto", "Mandami una foto", "expired"),
        ("Mandami la foto", SCENE, "accepted"),
    ],
)
def test_words_that_name_no_photo_mean_the_offer_only_while_it_is_near(
    chat: Chat, words: str, drawn: str | None, status: str
) -> None:
    """T-IMG-29: up to two messages of the character after the one that the offer followed, and a reply that is still
    awaited does not count. Later the words speak of something newer: they ask for a photo of their own, or for none."""
    near = chat.propose(chat.say(2)[-1])
    chat.say(4)
    chat.messages.send(chat.id, "Un attimo", intent="text")
    sent = chat.messages.send(chat.id, words)
    assert (chat.drawn(sent.job.id), chat.status(near)) == (SCENE, "accepted")

    far = chat.propose(chat.say(2)[-1])
    chat.say(6)
    sent = chat.messages.send(chat.id, words)

    assert (chat.drawn(sent.job.id) if sent.reply.kind == "image" else None) == drawn
    assert chat.status(far) == status


@pytest.mark.parametrize("words", ["Sì, dai", "Che bel porto!", "Non mandarla", "Mandamela domani"])
def test_any_other_message_gets_a_reply_and_leaves_the_offer(chat: Chat, words: str) -> None:
    """T-IMG-29: a bare yes may answer something else."""
    proposal = chat.propose(chat.say(2)[-1])

    assert chat.messages.send(chat.id, words).job.kind == "chat_reply"
    assert chat.status(proposal) == "pending"


def test_the_words_take_nothing_when_no_offer_can_be_answered(chat: Chat) -> None:
    """T-IMG-29: with no offer, with the photos in words or the offers switched off, and after a day. What the detector
    reads by itself is then drawn from its own words."""
    last = chat.say(2)[-1]
    assert chat.messages.send(chat.id, TAKEN).job.kind == "chat_reply"
    asked = chat.messages.send(chat.id, "Sì, mandami la foto")
    assert (asked.job.kind, chat.drawn(asked.job.id)) == ("image_request", "Sì, mandami la foto")

    proposal = chat.propose(last)
    set_flag(chat.engine, settings_repository.IMAGES_AUTO_DETECT_REQUESTS, False)
    assert chat.messages.send(chat.id, TAKEN).job.kind == "chat_reply"
    set_flag(chat.engine, settings_repository.IMAGES_AUTO_DETECT_REQUESTS, True)
    chat.switch(False)
    assert chat.messages.send(chat.id, TAKEN).job.kind == "chat_reply"
    chat.switch(True)
    chat.clock.now += timedelta(hours=24, seconds=1)
    assert chat.messages.send(chat.id, TAKEN).job.kind == "chat_reply"
    assert chat.status(proposal) == "pending"


def test_an_explicit_request_takes_the_offer_with_its_own_options(chat: Chat) -> None:
    """T-IMG-29: the route of the form, where the photo is chosen and only the words tell which one."""
    proposal = chat.propose(chat.say(2)[-1])

    sent = chat.images.request(chat.id, "Fammela vedere", aspect="wide", seed=7)

    job = read(chat.engine, lambda c: chat.queue.get(c, sent.job.id))
    assert job is not None
    assert (job.payload["request"], job.payload["aspect"], job.payload["seed"]) == (SCENE, "wide", 7)
    assert chat.status(proposal) == "accepted"


def test_the_same_message_sent_again_finds_its_photo_and_takes_no_later_offer(chat: Chat) -> None:
    """T-IMG-29: once the offer is closed its words alone would ask for nothing."""
    chat.propose(chat.say(2)[-1])
    first = chat.messages.send(chat.id, TAKEN, client_message_id="client-1")

    assert chat.messages.send(chat.id, TAKEN, client_message_id="client-1") == first
    later = chat.propose(chat.say(1)[-1])
    assert chat.messages.send(chat.id, TAKEN, client_message_id="client-1") == first
    assert chat.status(later) == "pending"
    assert job_kinds(chat.engine) == ["image_request"]


def test_a_message_that_got_a_reply_gets_it_again_when_a_photo_is_offered_since(chat: Chat) -> None:
    """T-IMG-29: a phone that lost the answer of a send sends the same message again."""
    first = chat.messages.send(chat.id, TAKEN, client_message_id="client-1")
    assert first.job.kind == "chat_reply"
    proposal = chat.propose(first.message.id)

    again = chat.messages.send(chat.id, TAKEN, client_message_id="client-1")

    assert (again.message.id, again.reply.id, again.job.id) == (first.message.id, first.reply.id, first.job.id)
    assert chat.status(proposal) == "pending"
    assert job_kinds(chat.engine) == ["chat_reply"]


@pytest.mark.parametrize("words", [TAKEN, ANOTHER])
def test_a_full_queue_saves_nothing_and_leaves_the_offer(chat: Chat, words: str) -> None:
    """T-IMG-29."""
    proposal = chat.propose(chat.say(2)[-1])
    chat.messages.send(chat.id, "Ciao", intent="text")
    full = JobQueue(clock=chat.clock, max_active=1)
    images = ImageService(chat.engine, chat.media, full, clock=chat.clock)
    before = scalar(chat.engine, "SELECT count(*) FROM messages")

    with pytest.raises(ConflictError):
        MessageService(chat.engine, full, clock=chat.clock, images=images).send(chat.id, words)

    assert scalar(chat.engine, "SELECT count(*) FROM messages") == before
    assert chat.status(proposal) == "pending"


@pytest.mark.anyio
async def test_a_photo_drawn_again_leaves_the_offer(engine: Engine, media: MediaStore) -> None:
    """T-IMG-29: it is an earlier photo, and nothing was asked for in words."""
    upgrade_to_head(engine)
    harness = Harness(engine, media, [111, 222, 333])
    conversation_id = conversation_of(engine)
    sent = harness.images.request(conversation_id, REQUEST)
    done = await harness.run_all()
    set_flag(engine, settings_repository.IMAGES_CONTEXTUAL_ENABLED, True)
    service = ImageProposalService(engine, harness.images)
    proposal = write(engine, lambda c: service.record(c, conversation_id, sent.reply.id, decision()))
    assert proposal is not None
    assert done.result is not None

    harness.images.regenerate(done.result["image_id"])

    assert service.get(proposal["id"])["status"] == "pending"


@pytest.mark.anyio
@pytest.mark.parametrize(("said", "drawn", "status"), [(TAKEN, SCENE, "accepted"), (ANOTHER, ANOTHER, "expired")])
async def test_a_voice_note_answers_the_offer_as_a_message_does(chat: Chat, said: str, drawn: str, status: str) -> None:
    """T-IMG-29."""
    proposal = chat.propose(chat.say(2)[-1])

    note_id = await chat.dictate(said)

    note, photo = chat.messages.history(chat.id).items[-2:]
    assert (note.id, note.content) == (note_id, said)
    assert (photo.kind, photo.status) == ("image", MessageStatus.QUEUED)
    assert chat.drawn(photo.job_id) == drawn
    assert chat.status(proposal) == status


@pytest.mark.anyio
@pytest.mark.parametrize(("typed", "drawn", "status"), [(TAKEN, SCENE, "accepted"), (ANOTHER, ANOTHER, "expired")])
async def test_the_text_typed_for_a_failed_note_answers_the_offer_too(
    chat: Chat, typed: str, drawn: str, status: str
) -> None:
    """T-IMG-29: the note that nobody heard leaves the offer as it was."""
    proposal = chat.propose(chat.say(2)[-1])
    note_id = await chat.dictate("")
    assert chat.status(proposal) == "pending"

    sent = VoiceMessageService(chat.engine, chat.media, chat.queue, clock=chat.clock).write_text(note_id, typed)

    assert sent.message.content == typed
    assert sent.job is not None
    assert (sent.job.kind, chat.drawn(sent.job.id)) == ("image_request", drawn)
    assert chat.status(proposal) == status


def test_the_message_route_takes_the_offer_and_the_open_chat_shows_none(chat: Chat, settings: Settings) -> None:
    """T-IMG-29: with the clock of the application."""
    client = TestClient(opened_app(chat, settings), base_url="http://localhost:4200")
    path = f"{API}/conversations/{chat.id}"
    proposal = chat.propose(chat.say(2)[-1])

    sent = client.post(f"{path}/messages", json={"content": TAKEN})

    assert (sent.status_code, sent.json()["reply"]["kind"]) == (202, "image")
    assert chat.drawn(sent.json()["job"]["id"]) == SCENE
    assert chat.status(proposal) == "accepted"
    assert client.get(path).json()["image_proposal"] is None


@pytest.mark.anyio
async def test_the_worker_asks_after_a_reply_and_the_answer_reaches_the_socket(chat: Chat, settings: Settings) -> None:
    """T-IMG-28 and T-IMG-29, on the whole application with an image runtime."""
    chat.clock.now = datetime.now(UTC)
    chat.say(18)
    model = Model(answer())

    @asynccontextmanager
    async def text_runtime() -> AsyncIterator[TextRuntime]:
        yield model

    @asynccontextmanager
    async def image_runtime() -> AsyncIterator[ImageRuntime]:
        yield FakeComfy()

    worker = Worker(text_runtime=text_runtime, leases=Leases(), image_runtime=image_runtime)
    app = create_app(settings, chat.engine, worker=worker, media_store=chat.media)
    with anyio.fail_after(DEADLINE_S):
        async with running(app) as client, connected(app) as (socket, _):
            await socket.send_json({"type": "hello", "last_event_id": None, "boot_id": None})
            sent = await client.post(f"{API}/conversations/{chat.id}/messages", json={"content": "E tu che fai?"})
            assert sent.status_code == 202, sent.text
            proposed = (await socket.receive_until("image.proposed"))[-1]["data"]["proposal"]
            assert (proposed["message_id"], proposed["scene"]) == (sent.json()["reply"]["id"], SCENE)
            shown = (await client.get(f"{API}/conversations/{chat.id}")).json()
            assert shown["image_proposal"] == proposed

            refused = await client.post(f"{API}/image-proposals/{proposed['id']}/reject")
            assert refused.status_code == 200, refused.text
            closed = (await socket.receive_until("image.proposal_closed"))[-1]["data"]
            assert closed == {"proposal_id": proposed["id"], "conversation_id": chat.id, "status": "rejected"}
