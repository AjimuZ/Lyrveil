"""T-VOC-05 on a migrated database: a recording becomes text and then gets its reply, once. Also what a failure, a stop,
a deletion, a repeated upload and a restart leave of the note, its sound and the reply that waits for it (ADR 0094).

The real services run behind the two real schedulers, one pass at a time, with a fake speech runtime that hears what the
test says and the fake text runtime of test_reply_streaming.py.
"""

from collections.abc import Callable, Sequence
from pathlib import Path

import anyio
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_job_cancellation import QueueClock
from integration.test_reply_streaming import (
    API,
    APP_URL,
    DEADLINE_S,
    FakeRuntime,
    Leases,
    connected,
    current_message,
    events,
    new_chat,
    opened,
    running,
)
from integration.test_voice_abilities import opened_speech
from integration.test_voice_storage import files
from lyrveil.api.voice import MAX_UPLOAD_BODY_BYTES
from lyrveil.domain.errors import (
    ConflictError,
    ContentPolicyBlockedError,
    NotFoundError,
    RealPersonRefusedError,
    ValidationFailedError,
)
from lyrveil.domain.messages import Message, MessageStatus
from lyrveil.domain.voice import AUDIO_UNREADABLE, TRANSCRIPT_EMPTY, WAVEFORM_BARS, VoiceStatus
from lyrveil.events.hub import EventHub
from lyrveil.jobs.handlers import INTERNAL
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import JOB_CANCELLED, JOB_INTERRUPTED, Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, recover_interrupted_jobs, write
from lyrveil.main import Worker, create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.speech_runtime import (
    SpeakRequest,
    SpeechFailedError,
    SpeechLanguage,
    SpeechModelMissingError,
    SpeechRefusedError,
    SpeechState,
    SpeechTimeoutError,
    SpeechUnavailableError,
    Transcript,
)
from lyrveil.services.app_settings import AppSettingsService
from lyrveil.services.chat_inference import ChatInferenceService
from lyrveil.services.conversations import ConversationService
from lyrveil.services.images import ImageService
from lyrveil.services.job_control import JobControlService
from lyrveil.services.messages import MessageService
from lyrveil.services.voice_messages import SentNote, VoiceMessageService
from lyrveil.services.voice_notes import recover_notes
from lyrveil.services.voice_transcription import VoiceTranscriptionService
from lyrveil.settings import Settings
from unit.test_recordings import recording

SOUND = recording()
PHOTO = "Mandami una foto"
REFUSED_PHOTO = "Mandami una foto con una bambina al parco"
PHOTO_OF_SOMEBODY = "Mandami una foto dove sei la sosia di Anna Rossi"


class Ears:
    """A SpeechRuntime that hears `says`, one for each call: a text, a whole Transcript, or an error to raise. With
    `hold`, a call sets `listening` and never ends by itself."""

    def __init__(self, *says: str | Transcript | Exception) -> None:
        self.says = list(says)
        self.heard: list[tuple[bytes, SpeechLanguage]] = []
        self.hold = False
        self.listening = anyio.Event()

    async def state(self) -> SpeechState:
        return SpeechState(transcription="ready", speech="missing")

    async def transcribe(self, recording: bytes, language: SpeechLanguage) -> Transcript:
        self.heard.append((recording, language))
        if self.hold:
            self.listening.set()
            await anyio.sleep_forever()
        said = self.says.pop(0)
        if isinstance(said, Exception):
            raise said
        return said if isinstance(said, Transcript) else Transcript(text=said, speech_ms=900, truncated=False)

    async def speak(self, request: SpeakRequest) -> bytes:
        raise NotImplementedError


class Chat:
    """One chat with the services that change it and the two workers of `main`, run one job at a time."""

    def __init__(self, engine: Engine, media: MediaStore, ears: Ears, *, max_active: int = 200) -> None:
        self.engine = engine
        self.media = media
        self.ears = ears
        self.runtime = FakeRuntime()
        self.hub = EventHub("boot")
        self.clock = QueueClock()
        self.queue = JobQueue(clock=self.clock, max_active=max_active)
        self.id = new_chat(engine)
        self.images = ImageService(engine, media, self.queue, clock=self.clock)
        self.notes = VoiceMessageService(engine, media, self.queue, clock=self.clock)
        self.messages = MessageService(engine, self.queue, clock=self.clock, images=self.images, media=media)
        replies = ChatInferenceService(engine, self.runtime, self.hub, queue=self.queue)
        self.main = JobScheduler(engine, self.queue, {JobKind.CHAT_REPLY: replies}, Leases(), lambda: RequiredMode.LLM)
        listener = VoiceTranscriptionService(engine, ears, media, self.hub, self.queue, self.images, clock=self.clock)
        self.speech = JobScheduler(
            engine, self.queue, {JobKind.VOICE_TRANSCRIPTION: listener}, Leases(), lambda: RequiredMode.NONE
        )

    def note(self, name: str = "a") -> SentNote:
        self.clock.advance(1)
        return self.notes.send(self.id, SOUND, client_message_id=name)

    def write(self, content: str) -> Message:
        self.clock.advance(1)
        return self.messages.send(self.id, content).reply

    def shown(self) -> list[Message]:
        return self.messages.history(self.id).items

    def message(self, message_id: str) -> Message:
        [found] = [message for message in self.shown() if message.id == message_id]
        return found

    def job(self, job_id: str) -> Job:
        found = read(self.engine, lambda connection: self.queue.get(connection, job_id))
        assert found is not None
        return found

    def jobs(self, kind: JobKind) -> list[JobStatus]:
        with self.engine.connect() as connection:
            rows = connection.execute(
                text("SELECT status FROM generation_jobs WHERE kind = :kind ORDER BY created_at, id"),
                {"kind": kind.value},
            )
            return [JobStatus(row[0]) for row in rows]

    def published(self) -> list[tuple[str, str]]:
        """Returns the type of each event about a message, with the id of the message."""
        named: list[tuple[str, str]] = []
        for kind, data in events(self.hub):
            message_id = data["message"]["id"] if "message" in data else data.get("message_id")
            if message_id is not None and kind != "message.delta":
                named.append((kind, message_id))
        return named


MakeChat = Callable[..., Chat]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def media(tmp_path: Path) -> MediaStore:
    return MediaStore(tmp_path / "media")


@pytest.fixture
def chat_with(engine: Engine, media: MediaStore) -> MakeChat:
    upgrade_to_head(engine)

    def make(*says: str | Transcript | Exception, max_active: int = 200) -> Chat:
        return Chat(engine, media, Ears(*says), max_active=max_active)

    return make


def reply_id(sent: SentNote) -> str:
    assert sent.reply is not None
    return sent.reply.id


def job_id(sent: SentNote) -> str:
    assert sent.job is not None
    return sent.job.id


def texts(messages: Sequence[Message]) -> list[tuple[str, str, str]]:
    return [(message.author.value, message.status.value, message.content) for message in messages]


@pytest.mark.anyio
async def test_a_note_is_saved_first_then_transcribed_then_answered(chat_with: MakeChat, media: MediaStore) -> None:
    chat = chat_with("  Ciao, come stai?\n")
    sent = chat.note()
    note, voice = sent.message, sent.message.voice
    assert voice is not None
    assert (note.kind, note.status, note.content) == ("text", MessageStatus.QUEUED, "")
    assert (voice.status, voice.duration_ms, len(voice.waveform)) == (VoiceStatus.QUEUED, 1000, WAVEFORM_BARS)
    assert sent.reply is not None
    assert (sent.reply.status, sent.reply.seq) == (MessageStatus.QUEUED, note.seq + 1)
    assert sent.job is not None
    assert (sent.job.kind, sent.job.status, sent.job.queue_position) == ("voice_transcription", "queued", 1)
    assert note.job_id == sent.job.id
    assert files(media) == [voice.id]

    # The reply never starts before its transcript.
    assert await chat.main.run_once() is None
    assert await chat.speech.run_once() is not None
    assert chat.ears.heard == [(SOUND, "it")]
    heard = chat.message(note.id)
    assert (heard.status, heard.content, heard.job_id) == (MessageStatus.COMPLETE, "Ciao, come stai?", None)
    assert heard.voice is not None
    assert (heard.voice.status, heard.voice.truncated, heard.voice.error_code) == (VoiceStatus.READY, False, None)

    assert await chat.main.run_once() is not None
    assert texts(chat.shown()) == [
        ("user", "complete", "Ciao, come stai?"),
        ("character", "complete", "Risposta a Ciao, come stai?"),
    ]
    [request] = chat.runtime.requests
    assert "\n[Messaggio vocale di Utente, trascritto in automatico: " in request.prompt
    assert chat.published() == [("message.updated", note.id), ("message.completed", sent.reply.id)]
    # Nothing is left to do: neither job runs again.
    assert await chat.speech.run_once() is None
    assert await chat.main.run_once() is None


@pytest.mark.anyio
async def test_a_burst_of_notes_and_messages_gets_one_reply_in_the_order_of_the_chat(chat_with: MakeChat) -> None:
    chat = chat_with("Uno", "Tre")
    first = chat.note("a")
    joined = chat.write("Due")
    last = chat.note("b")
    assert joined.id == reply_id(first) == reply_id(last)
    assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is None
    assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is not None
    assert [entry[2] for entry in texts(chat.shown())] == ["Uno", "Due", "Tre", "Risposta a (vocale) Uno\nDue\nTre"]
    # The character knows which words a model wrote.
    [request] = chat.runtime.requests
    assert "\n[Messaggio di Utente. Dopo (vocale) la trascrizione è automatica: " in request.prompt
    assert current_message(request.prompt) == "(vocale) Uno\nDue\n(vocale) Tre"


@pytest.mark.anyio
async def test_a_note_that_joins_a_reply_already_begun_gets_its_job_back(chat_with: MakeChat) -> None:
    chat = chat_with("Anche questo")
    reply = chat.write("Ciao")
    stream = chat.runtime.stream
    sent: list[SentNote] = []

    def late(request: object) -> object:
        # The prompt was read and nothing is shown yet: the note comes now.
        if not sent:
            sent.append(chat.note())
        return stream(request)  # type: ignore[arg-type]

    chat.runtime.stream = late  # type: ignore[method-assign, assignment]
    assert await chat.main.run_once() is not None
    waiting = chat.message(reply.id)
    assert (waiting.status, waiting.content) == (MessageStatus.QUEUED, "")
    assert waiting.job_id is not None
    # Giving the job back costs no attempt.
    assert (chat.job(waiting.job_id).status, chat.job(waiting.job_id).attempt) == (JobStatus.QUEUED, 0)
    assert await chat.main.run_once() is None
    assert reply_id(sent[0]) == reply.id

    assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is not None
    assert [entry[2] for entry in texts(chat.shown())] == ["Ciao", "Anche questo", "Risposta a Ciao\nAnche questo"]
    assert current_message(chat.runtime.requests[-1].prompt) == "Ciao\n(vocale) Anche questo"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("said", "code"),
    [
        ("  \n", TRANSCRIPT_EMPTY),
        (" ...\n", TRANSCRIPT_EMPTY),
        (SpeechModelMissingError(), "SPEECH_MODEL_MISSING"),
        (SpeechTimeoutError(), "SPEECH_TIMEOUT"),
        (SpeechRefusedError(), "SPEECH_FAILED"),
        (RuntimeError("a defect"), INTERNAL),
        (REFUSED_PHOTO, ContentPolicyBlockedError.code),
        (PHOTO_OF_SOMEBODY, RealPersonRefusedError.code),
    ],
)
async def test_a_note_without_a_transcript_keeps_its_sound_and_loses_its_reply(
    chat_with: MakeChat, media: MediaStore, said: str | Exception, code: str
) -> None:
    chat = chat_with(said)
    sent = chat.note()
    ended = await chat.speech.run_once()
    assert ended is not None
    assert (ended.status, ended.error_code) == (JobStatus.FAILED, code)
    [note] = chat.shown()
    assert (note.id, note.status, note.content, note.job_id) == (sent.message.id, MessageStatus.FAILED, "", None)
    assert note.voice is not None
    assert (note.voice.status, note.voice.error_code) == (VoiceStatus.FAILED, code)
    assert files(media) == [note.voice.id]
    assert chat.published() == [("message.updated", note.id), ("message.deleted", reply_id(sent))]
    assert chat.jobs(JobKind.CHAT_REPLY) == [JobStatus.CANCELLED]
    assert await chat.speech.run_once() is None
    assert await chat.main.run_once() is None


@pytest.mark.anyio
async def test_a_damaged_or_missing_sound_is_never_transcribed(chat_with: MakeChat, media: MediaStore) -> None:
    chat = chat_with()
    for name, spoil in (("a", lambda path: media.save(path, SOUND[:-1])), ("b", media.delete)):
        sent = chat.note(name)
        [(path, _)] = [entry for entry in media.named_files("voice") if entry[1] == _clip_id(sent)]
        spoil(path)
        assert await chat.speech.run_once() is not None
        note = chat.message(sent.message.id)
        assert note.voice is not None
        assert note.voice.error_code == AUDIO_UNREADABLE
    assert chat.ears.heard == []


def _clip_id(sent: SentNote) -> str:
    assert sent.message.voice is not None
    return sent.message.voice.id


@pytest.mark.anyio
@pytest.mark.parametrize("error", [SpeechUnavailableError(), SpeechFailedError()])
async def test_a_service_that_was_not_there_gets_one_more_try(chat_with: MakeChat, error: Exception) -> None:
    chat = chat_with(error, "Ciao", error, error)
    sent = chat.note()
    again = await chat.speech.run_once()
    assert again is not None
    assert again.status is JobStatus.QUEUED
    assert chat.message(sent.message.id).status is MessageStatus.QUEUED
    assert chat.published() == []
    assert await chat.speech.run_once() is None
    # The reply waits all this time.
    assert await chat.main.run_once() is None
    chat.clock.advance(3)
    assert await chat.speech.run_once() is not None
    assert chat.message(sent.message.id).content == "Ciao"
    assert await chat.main.run_once() is not None

    lost = chat.note("b")
    for _ in range(2):
        assert await chat.speech.run_once() is not None
        chat.clock.advance(3)
    assert await chat.speech.run_once() is None
    assert chat.message(lost.message.id).status is MessageStatus.FAILED


@pytest.mark.anyio
async def test_a_failed_note_leaves_the_reply_to_the_rest_of_the_burst(chat_with: MakeChat) -> None:
    chat = chat_with("", "Tre")
    first = chat.note("a")
    chat.write("Due")
    chat.note("b")
    for _ in range(2):
        assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is not None
    assert texts(chat.shown()) == [
        ("user", "failed", ""),
        ("user", "complete", "Due"),
        ("user", "complete", "Tre"),
        ("character", "complete", "Risposta a Due\nTre"),
    ]
    assert ("message.deleted", reply_id(first)) not in chat.published()
    # The answer to the others is not the answer to the note that failed.
    again = chat.note("a")
    assert (again.message.id, again.reply, again.job) == (first.message.id, None, None)


@pytest.mark.anyio
async def test_the_failure_of_a_later_note_does_not_answer_an_older_message_again(chat_with: MakeChat) -> None:
    chat = chat_with("")
    chat.write("Ciao")
    assert await chat.main.run_once() is not None
    chat.note()
    assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is None
    assert [entry[:2] for entry in texts(chat.shown())] == [
        ("user", "complete"),
        ("character", "complete"),
        ("user", "failed"),
    ]


@pytest.mark.anyio
async def test_a_queued_note_can_be_stopped_or_deleted(chat_with: MakeChat, media: MediaStore) -> None:
    chat = chat_with()
    stopped = chat.note("a")
    result = JobControlService(chat.engine, media, queue=chat.queue).cancel(job_id(stopped))
    assert result.job.status is JobStatus.CANCELLED
    assert [kind for kind, _ in result.events] == ["message.updated", "message.deleted"]
    note = chat.message(stopped.message.id)
    assert note.voice is not None
    assert (note.status, note.voice.error_code) == (MessageStatus.FAILED, JOB_CANCELLED)

    deleted = chat.note("b")
    assert chat.messages.delete(deleted.message.id) == [("message.deleted", {"message_id": reply_id(deleted)})]
    assert [message.id for message in chat.shown()] == [stopped.message.id]
    assert files(media) == [_clip_id(stopped)]
    assert chat.jobs(JobKind.VOICE_TRANSCRIPTION) == [JobStatus.CANCELLED] * 2
    assert chat.jobs(JobKind.CHAT_REPLY) == [JobStatus.CANCELLED] * 2


@pytest.mark.anyio
@pytest.mark.parametrize("deleted", [False, True])
async def test_a_running_transcription_ends_when_its_note_is_stopped_or_deleted(
    chat_with: MakeChat, media: MediaStore, monkeypatch: pytest.MonkeyPatch, deleted: bool
) -> None:
    chat = chat_with()
    chat.ears.hold = True
    sent = chat.note()
    end = chat.queue.end_cancelled
    waiting: list[bool] = []

    def end_cancelled(connection: Connection, ended: str) -> Job:
        waiting.append(bool(voice_repository.waiting_recordings(connection)))
        return end(connection, ended)

    monkeypatch.setattr(chat.queue, "end_cancelled", end_cancelled)
    with anyio.fail_after(DEADLINE_S):
        async with anyio.create_task_group() as group:
            group.start_soon(chat.speech.run_once)
            await chat.ears.listening.wait()
            if deleted:
                assert [kind for kind, _ in chat.messages.delete(sent.message.id)] == ["message.deleted"]
            else:
                JobControlService(chat.engine, media, queue=chat.queue).cancel(job_id(sent))
            chat.speech.notify()
    assert chat.job(job_id(sent)).status is JobStatus.CANCELLED
    # The note failed before its job ended, so no reply could start in between, and it is told once.
    assert waiting == [False]
    assert chat.published() == (
        [] if deleted else [("message.updated", sent.message.id), ("message.deleted", reply_id(sent))]
    )
    assert [message.id for message in chat.shown()] == ([] if deleted else [sent.message.id])
    assert files(media) == ([] if deleted else [_clip_id(sent)])
    assert chat.jobs(JobKind.CHAT_REPLY) == [JobStatus.CANCELLED]
    assert await chat.main.run_once() is None


@pytest.mark.anyio
async def test_the_reply_can_be_stopped_and_the_note_still_gets_its_text(chat_with: MakeChat) -> None:
    chat = chat_with(PHOTO)
    sent = chat.note()
    assert sent.reply is not None
    assert sent.reply.job_id is not None
    JobControlService(chat.engine, chat.media, queue=chat.queue).cancel(sent.reply.job_id)
    assert await chat.speech.run_once() is not None
    # Nor does it draw the photo: the user stopped the answer.
    assert texts(chat.shown()) == [("user", "complete", PHOTO)]
    assert chat.jobs(JobKind.IMAGE_REQUEST) == []


@pytest.mark.anyio
async def test_the_same_upload_is_saved_transcribed_and_answered_once(chat_with: MakeChat, media: MediaStore) -> None:
    chat = chat_with("Ciao")
    first, again = chat.note("same"), chat.note("same")
    assert (again.message, again.reply) == (first.message, first.reply)
    assert job_id(again) == job_id(first)
    assert files(media) == [_clip_id(first)]
    assert await chat.speech.run_once() is not None
    replying = chat.note("same")
    assert replying.message.content == "Ciao"
    assert replying.job is not None
    assert replying.job.kind == "chat_reply"
    assert await chat.main.run_once() is not None
    done = chat.note("same")
    assert done.job is None
    assert done.reply is not None
    assert done.reply.status is MessageStatus.COMPLETE
    assert len(chat.shown()) == 2
    assert files(media) == [_clip_id(first)]
    assert await chat.speech.run_once() is None

    chat.messages.delete(first.message.id)
    with pytest.raises(NotFoundError):
        chat.note("same")
    assert files(media) == []


def test_an_id_names_a_note_or_a_written_message_never_both(chat_with: MakeChat, media: MediaStore) -> None:
    chat = chat_with()
    chat.messages.send(chat.id, "Ciao", client_message_id="text")
    with pytest.raises(ConflictError):
        chat.note("text")
    chat.note("voice")
    with pytest.raises(ConflictError):
        chat.messages.send(chat.id, "Ciao", client_message_id="voice")
    with pytest.raises(ConflictError):
        chat.images.request(chat.id, PHOTO, client_message_id="voice")
    assert len(files(media)) == 1


def test_a_refused_note_leaves_nothing(chat_with: MakeChat, media: MediaStore) -> None:
    chat = chat_with(max_active=2)
    settings = AppSettingsService(chat.engine)
    settings.set_voice_enabled(False)
    with pytest.raises(ConflictError):
        chat.note()
    settings.set_voice_enabled(True)
    chat.write("Ciao")
    # One place is left, and a note that joins a reply needs only one; a second note finds the queue full.
    chat.note("a")
    with pytest.raises(ConflictError):
        chat.note("b")
    assert [message.author.value for message in chat.shown()] == ["user", "user", "character"]
    conversations = ConversationService(chat.engine)
    conversations.update(chat.id, {"archived": True})
    with pytest.raises(ConflictError):
        chat.note("c")
    with pytest.raises(NotFoundError):
        chat.notes.send("00000000-0000-0000-0000-000000000000", SOUND, client_message_id="d")
    assert len(files(media)) == 1


@pytest.mark.anyio
async def test_a_restart_repeats_a_cut_transcription_once_and_then_gives_up(chat_with: MakeChat) -> None:
    chat = chat_with("Ciao")
    sent = chat.note()

    def cut(connection: Connection) -> None:
        assert chat.queue.start(connection, job_id(sent), None, "g") is not None

    def restart() -> int:
        recover_interrupted_jobs(chat.engine, chat.queue)
        return recover_notes(chat.engine, chat.queue)

    write(chat.engine, cut)
    assert restart() == 0
    assert chat.message(sent.message.id).status is MessageStatus.QUEUED
    write(chat.engine, cut)
    assert restart() == 1
    [note] = chat.shown()
    assert note.voice is not None
    assert (note.status, note.voice.error_code) == (MessageStatus.FAILED, JOB_INTERRUPTED)
    assert chat.jobs(JobKind.CHAT_REPLY) == [JobStatus.CANCELLED]
    assert restart() == 0
    assert await chat.speech.run_once() is None


@pytest.mark.anyio
async def test_a_restart_between_the_transcript_and_the_end_of_its_job_transcribes_nothing_again(
    chat_with: MakeChat,
) -> None:
    chat = chat_with("Ciao")
    sent = chat.note()
    assert await chat.speech.run_once() is not None

    def unfinished(connection: Connection) -> None:
        connection.execute(
            text("UPDATE generation_jobs SET status = 'running', finished_at = NULL WHERE id = :id"),
            {"id": job_id(sent)},
        )

    write(chat.engine, unfinished)
    recover_interrupted_jobs(chat.engine, chat.queue)
    assert recover_notes(chat.engine, chat.queue) == 0
    assert await chat.main.run_once() is None
    ended = await chat.speech.run_once()
    assert ended is not None
    assert ended.result == {"skipped": True}
    assert len(chat.ears.heard) == 1
    assert await chat.main.run_once() is not None
    assert [entry[2] for entry in texts(chat.shown())] == ["Ciao", "Risposta a Ciao"]


@pytest.mark.anyio
async def test_a_photo_asked_by_voice_is_drawn_in_place_of_the_written_reply(chat_with: MakeChat) -> None:
    chat = chat_with(PHOTO)
    sent = chat.note()
    assert await chat.speech.run_once() is not None
    note, photo = chat.shown()
    assert (note.content, note.status) == (PHOTO, MessageStatus.COMPLETE)
    assert (photo.kind, photo.status) == ("image", MessageStatus.QUEUED)
    assert chat.published() == [
        ("message.updated", note.id),
        ("message.deleted", reply_id(sent)),
        ("message.updated", photo.id),
    ]
    assert photo.job_id is not None
    assert chat.job(photo.job_id).payload["request"] == PHOTO
    # Sending the upload again answers the photo, and draws no other.
    again = chat.note()
    assert (reply_id(again), job_id(again)) == (photo.id, photo.job_id)
    assert chat.jobs(JobKind.IMAGE_REQUEST) == [JobStatus.QUEUED]
    assert await chat.main.run_once() is None


@pytest.mark.anyio
async def test_a_photo_answers_its_note_also_when_the_next_one_has_no_words(chat_with: MakeChat) -> None:
    chat = chat_with(PHOTO, "")
    chat.note("a")
    chat.note("b")
    for _ in range(2):
        assert await chat.speech.run_once() is not None
    asked, silent, photo = chat.shown()
    assert (asked.status, silent.status, photo.kind) == (MessageStatus.COMPLETE, MessageStatus.FAILED, "image")
    # No written reply answers the request a second time.
    assert await chat.main.run_once() is None


@pytest.mark.anyio
async def test_a_photo_is_a_text_when_the_detector_is_off(chat_with: MakeChat) -> None:
    chat = chat_with(PHOTO)
    AppSettingsService(chat.engine).set_photo_requests(False)
    chat.note()
    assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is not None
    assert texts(chat.shown())[1] == ("character", "complete", f"Risposta a {PHOTO}")


@pytest.mark.anyio
async def test_the_language_of_the_chat_and_a_cut_transcript_are_passed_on(chat_with: MakeChat) -> None:
    chat = chat_with(Transcript(text="Hello", speech_ms=900, truncated=True), "a" * 8001)
    ConversationService(chat.engine).update(chat.id, {"language": "en-US"})
    cut = chat.note("a")
    long = chat.note("b")
    for _ in range(2):
        assert await chat.speech.run_once() is not None
    assert [language for _, language in chat.ears.heard] == ["en", "en"]
    for sent, length in ((cut, 5), (long, 8000)):
        note = chat.message(sent.message.id)
        assert note.voice is not None
        assert (len(note.content), note.voice.truncated) == (length, True)


@pytest.mark.anyio
async def test_a_failed_note_is_sent_again_at_the_end_of_the_chat(chat_with: MakeChat, media: MediaStore) -> None:
    chat = chat_with("", "Ora si sente")
    failed = chat.note()
    assert await chat.speech.run_once() is not None
    chat.write("Ciao")
    assert await chat.main.run_once() is not None

    chat.clock.advance(60)
    again = chat.notes.transcribe_again(failed.message.id)
    # A second tap makes no second job.
    assert chat.notes.transcribe_again(failed.message.id) == again
    note = again.message
    assert note.id == failed.message.id
    assert (note.status, note.seq) == (MessageStatus.QUEUED, 5)
    assert note.created_at > failed.message.created_at
    assert note.voice is not None
    assert (note.voice.status, note.voice.error_code) == (VoiceStatus.QUEUED, None)
    assert reply_id(again) != reply_id(failed)
    with pytest.raises(ConflictError):
        chat.notes.write_text(note.id, "Scritto")

    assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is not None
    assert [entry[2] for entry in texts(chat.shown())] == [
        "Ciao",
        "Risposta a Ciao",
        "Ora si sente",
        "Risposta a Ora si sente",
    ]
    assert files(media) == [_clip_id(failed)]
    assert chat.message(note.id).edited_at is None
    for call in (chat.notes.transcribe_again, lambda message_id: chat.notes.write_text(message_id, "Scritto")):
        with pytest.raises(ConflictError):
            call(note.id)


@pytest.mark.anyio
async def test_a_note_sent_again_joins_the_reply_that_still_waits(chat_with: MakeChat) -> None:
    chat = chat_with("", "Uno")
    failed = chat.note()
    reply = chat.write("Due")
    assert await chat.speech.run_once() is not None
    assert reply_id(chat.notes.transcribe_again(failed.message.id)) == reply.id
    assert await chat.main.run_once() is None
    assert await chat.speech.run_once() is not None
    assert await chat.main.run_once() is not None
    assert [entry[2] for entry in texts(chat.shown())] == ["Due", "Uno", "Risposta a Due\nUno"]
    assert chat.jobs(JobKind.CHAT_REPLY) == [JobStatus.COMPLETED]


@pytest.mark.anyio
async def test_the_user_can_type_what_a_failed_note_said(chat_with: MakeChat) -> None:
    chat = chat_with(SpeechModelMissingError())
    failed = chat.note()
    assert await chat.speech.run_once() is not None
    # An edit asks for no reply, so it does not take the text of a note that was never answered.
    with pytest.raises(ConflictError):
        chat.messages.edit(failed.message.id, "Ciao")
    with pytest.raises(ValidationFailedError):
        chat.notes.write_text(failed.message.id, "  ")
    # Typing needs no voice model, so it works with voice messages off.
    AppSettingsService(chat.engine).set_voice_enabled(False)
    with pytest.raises(ConflictError):
        chat.notes.transcribe_again(failed.message.id)
    typed = chat.notes.write_text(failed.message.id, "Ciao")
    assert (typed.message.status, typed.message.content) == (MessageStatus.COMPLETE, "Ciao")
    assert typed.message.edited_at is not None
    assert typed.message.voice is not None
    assert typed.message.voice.status is VoiceStatus.READY
    assert typed.job is not None
    assert typed.job.kind == "chat_reply"
    assert await chat.speech.run_once() is None
    assert await chat.main.run_once() is not None
    assert [entry[2] for entry in texts(chat.shown())] == ["Ciao", "Risposta a Ciao"]


@pytest.mark.anyio
async def test_a_typed_text_that_asks_for_a_photo_draws_it(chat_with: MakeChat) -> None:
    chat = chat_with("")
    failed = chat.note()
    assert await chat.speech.run_once() is not None
    with pytest.raises(ContentPolicyBlockedError):
        chat.notes.write_text(failed.message.id, REFUSED_PHOTO)
    with pytest.raises(RealPersonRefusedError):
        chat.notes.write_text(failed.message.id, PHOTO_OF_SOMEBODY)
    assert chat.message(failed.message.id).status is MessageStatus.FAILED
    typed = chat.notes.write_text(failed.message.id, PHOTO)
    assert typed.reply is not None
    assert (typed.reply.kind, typed.reply.seq) == ("image", typed.message.seq + 1)
    assert typed.job is not None
    assert typed.job.kind == "image_request"
    assert chat.jobs(JobKind.CHAT_REPLY) == [JobStatus.CANCELLED]


def test_only_a_note_has_a_transcript_to_repeat(chat_with: MakeChat) -> None:
    chat = chat_with()
    written = chat.messages.send(chat.id, "Ciao").message
    with pytest.raises(ConflictError):
        chat.notes.transcribe_again(written.id)
    with pytest.raises(NotFoundError):
        chat.notes.transcribe_again("00000000-0000-0000-0000-000000000000")
    note = chat.note()
    chat.messages.delete(note.message.id)
    with pytest.raises(NotFoundError):
        chat.notes.write_text(note.message.id, "Ciao")


def _client(settings: Settings, chat: Chat) -> TestClient:
    return TestClient(create_app(settings, chat.engine, media_store=chat.media), base_url=APP_URL)


def test_the_upload_route_answers_the_note_its_reply_and_the_job(settings: Settings, chat_with: MakeChat) -> None:
    chat = chat_with()
    client = _client(settings, chat)
    sent = client.post(
        f"{API}/conversations/{chat.id}/voice-messages",
        files={"audio": ("vocale.wav", SOUND, "audio/wav")},
        data={"client_message_id": "a"},
    )
    assert sent.status_code == 202
    body = sent.json()
    assert (body["message"]["status"], body["message"]["voice"]["status"]) == ("queued", "queued")
    assert body["reply"]["author"] == "character"
    assert body["job"] == {
        "id": body["message"]["job_id"],
        "kind": "voice_transcription",
        "status": "queued",
        "queue_position": 1,
    }
    # The user hears the note while it waits, and can take it back.
    sound = client.get(f"/media/voice/{body['message']['voice']['id']}")
    assert (sound.status_code, sound.content) == (200, SOUND)
    assert client.delete(f"{API}/messages/{body['message']['id']}").status_code == 204
    assert client.get(f"{API}/conversations/{chat.id}/messages").json()["items"] == []


@pytest.mark.parametrize(
    ("sound", "media_type", "data", "status", "code"),
    [
        (SOUND, "audio/webm", {"client_message_id": "a"}, 415, "UNSUPPORTED_MEDIA"),
        (b"RIFF", "audio/wav", {"client_message_id": "a"}, 415, "UNSUPPORTED_MEDIA"),
        (SOUND[:-2], "audio/wav", {"client_message_id": "a"}, 422, "VALIDATION_ERROR"),
        (SOUND, "audio/wav", {}, 422, "VALIDATION_ERROR"),
        (SOUND, "audio/wav", {"client_message_id": "a" * 101}, 422, "VALIDATION_ERROR"),
        (SOUND, "audio/wav", {"client_message_id": "a", "other": "b"}, 422, "VALIDATION_ERROR"),
        (bytes(MAX_UPLOAD_BODY_BYTES), "audio/wav", {"client_message_id": "a"}, 413, "PAYLOAD_TOO_LARGE"),
    ],
)
def test_the_upload_route_refuses_what_is_not_a_note(
    settings: Settings,
    chat_with: MakeChat,
    media: MediaStore,
    sound: bytes,
    media_type: str,
    data: dict[str, str],
    status: int,
    code: str,
) -> None:
    chat = chat_with()
    refused = _client(settings, chat).post(
        f"{API}/conversations/{chat.id}/voice-messages", files={"audio": ("a.wav", sound, media_type)}, data=data
    )
    assert (refused.status_code, refused.json()["code"]) == (status, code)
    assert chat.shown() == []
    assert files(media) == []


def test_a_body_that_is_no_form_is_refused(settings: Settings, chat_with: MakeChat) -> None:
    chat = chat_with()
    client = _client(settings, chat)
    route = f"{API}/conversations/{chat.id}/voice-messages"
    assert client.post(route, content=SOUND, headers={"Content-Type": "audio/wav"}).status_code == 422
    broken = {"Content-Type": "multipart/form-data; boundary=x"}
    assert client.post(route, content=b"no parts", headers=broken).status_code == 422


@pytest.mark.anyio
async def test_the_transcript_route_repeats_or_takes_the_text(settings: Settings, chat_with: MakeChat) -> None:
    chat = chat_with("")
    note_id = chat.note().message.id
    assert await chat.speech.run_once() is not None
    app = create_app(settings, chat.engine, media_store=chat.media)
    async with running(app) as client:
        route = f"{API}/messages/{note_id}/transcript"
        assert (await client.post(route, json={"text": "Ciao"})).status_code == 422
        assert (await client.post(route, json={"content": " "})).status_code == 422
        again = await client.post(route, json={})
        assert again.status_code == 202
        assert again.json()["message"]["status"] == "queued"
        assert again.json()["job"]["kind"] == "voice_transcription"
        cancelled = await client.post(f"{API}/jobs/{again.json()['job']['id']}/cancel")
        assert cancelled.json()["status"] == "cancelled"
        typed = (await client.post(route, json={"content": "Ciao"})).json()
        assert (typed["message"]["content"], typed["message"]["voice"]["status"]) == ("Ciao", "ready")
        assert typed["job"]["kind"] == "chat_reply"


@pytest.mark.anyio
async def test_the_chat_list_and_the_downloaded_chat_show_a_note_with_and_without_its_transcript(
    settings: Settings, chat_with: MakeChat
) -> None:
    chat = chat_with("Arrivo", "")
    client = _client(settings, chat)

    def preview() -> str:
        """The text of the last message in the list, which is the user's voice note each time."""
        [listed] = client.get(f"{API}/conversations").json()["items"]
        shown = dict(listed["last_message"])
        said: str = shown.pop("text")
        assert shown == {"author": "user", "kind": "text", "voice": True, "character_id": None}
        return said

    chat.note("a")
    assert preview() == ""
    assert await chat.speech.run_once() is not None
    assert preview() == "Arrivo"
    lost = chat.note("b").message
    assert await chat.speech.run_once() is not None
    assert chat.message(lost.id).status is MessageStatus.FAILED
    assert preview() == ""

    blocks = client.get(f"{API}/conversations/{chat.id}/export").text.split("\n\n")
    assert blocks[blocks.index("*Messaggio vocale, 0:01*") + 1] == "Arrivo"
    assert "*Messaggio vocale, 0:01, senza trascrizione*" in blocks

    # The character answers the first note and never read the second one.
    assert await chat.main.run_once() is not None
    assert [message.read_state for message in chat.shown()] == ["read", "sent", None]


@pytest.mark.anyio
async def test_the_application_answers_a_note_by_itself(settings: Settings, chat_with: MakeChat) -> None:
    """The two workers of `main` together: the upload wakes the one of the speech, whose end wakes the other."""
    chat = chat_with("Ciao")
    worker = Worker(
        text_runtime=lambda: opened(chat.runtime), leases=Leases(), speech_runtime=lambda: opened_speech(chat.ears)
    )
    app = create_app(settings, chat.engine, worker=worker, media_store=chat.media)
    async with running(app) as client, connected(app) as (socket, _):
        await socket.send_json({"type": "hello", "last_event_id": None, "boot_id": None})
        sent = await client.post(
            f"{API}/conversations/{chat.id}/voice-messages",
            files={"audio": ("vocale.wav", SOUND, "audio/wav")},
            data={"client_message_id": "a"},
        )
        assert sent.status_code == 202
        frames = await socket.receive_until("message.completed")
        kinds = [frame["type"] for frame in frames]
        assert kinds.index("message.updated") < kinds.index("typing.started")
        assert frames[-1]["data"]["message"]["id"] == sent.json()["reply"]["id"]
        assert frames[-1]["data"]["message"]["content"] == "Risposta a Ciao"
