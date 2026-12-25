"""T-VOC-10 on a migrated database, the sound of a message that the user asks for: it is made after the text, in the
voice of the character, and it can be made again. Also what a failure, a stop, a deletion, another version and a restart
leave of the sound, its file and the text, which never changes (ADR 0095).

The real services run behind the two real schedulers, one pass at a time, with a fake speech runtime that gives the
sounds the test says and the fake text runtime of test_reply_streaming.py.
"""

from collections.abc import Callable
from pathlib import Path

import anyio
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_character_voices import MODEL
from integration.test_reply_streaming import API, APP_URL, DEADLINE_S, Leases, connected, opened, running
from integration.test_voice_abilities import opened_speech
from integration.test_voice_messages import Chat, Ears
from integration.test_voice_storage import files
from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.messages import Message, MessageStatus
from lyrveil.domain.voice import WAVEFORM_BARS, Voice, VoiceSource, VoiceStatus
from lyrveil.jobs.handlers import INTERNAL
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import JOB_CANCELLED, JOB_INTERRUPTED
from lyrveil.jobs.scheduler import JobScheduler, read, recover_interrupted_jobs, write
from lyrveil.main import Worker, create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.speech_runtime import (
    SpeakRequest,
    SpeechFailedError,
    SpeechModelMissingError,
    SpeechState,
    SpeechTimeoutError,
    SpeechUnavailableError,
    SpeechVoice,
)
from lyrveil.services.app_settings import AppSettingsService
from lyrveil.services.character_voices import CharacterVoiceService
from lyrveil.services.chat_inference import ChatInferenceService
from lyrveil.services.conversations import ConversationService
from lyrveil.services.job_control import JobControlService
from lyrveil.services.spoken_messages import SpokenMessage, SpokenMessageService
from lyrveil.services.voice_synthesis import VoiceSynthesisService, recover_sounds
from lyrveil.services.voice_transcription import VoiceTranscriptionService
from lyrveil.settings import Settings
from unit.test_recordings import recording

SPOKEN = recording(rate=44_100, seconds=2)


class Voices(Ears):
    """Ears that speak too. Each call of `speak` gives the next of `sounds`, a sound or an error to raise, and SPOKEN
    once there are no more. `while_speaking` runs before the answer. With `hold_speech` a call sets `speaking` and never
    ends by itself."""

    def __init__(self, *says: str) -> None:
        super().__init__(*says)
        self.sounds: list[bytes | Exception] = []
        self.asked: list[SpeakRequest] = []
        self.while_speaking: Callable[[], None] | None = None
        self.hold_speech = False
        self.speaking = anyio.Event()

    async def state(self) -> SpeechState:
        return SpeechState(transcription="ready", speech="ready")

    async def speak(self, request: SpeakRequest) -> bytes:
        self.asked.append(request)
        if self.while_speaking is not None:
            self.while_speaking()
        if self.hold_speech:
            self.speaking.set()
            await anyio.sleep_forever()
        sound = self.sounds.pop(0) if self.sounds else SPOKEN
        if isinstance(sound, Exception):
            raise sound
        return sound


class SpokenChat(Chat):
    """A Chat whose second worker makes the sounds too, as in `main`."""

    def __init__(self, engine: Engine, media: MediaStore, voices: Voices, *, max_active: int = 200) -> None:
        super().__init__(engine, media, voices, max_active=max_active)
        self.voices = voices
        self.sounds = SpokenMessageService(engine, media, MODEL, self.queue, clock=self.clock)
        self.control = JobControlService(engine, media, queue=self.queue, clock=self.clock)
        replies = ChatInferenceService(engine, self.runtime, self.hub, queue=self.queue)
        self.main = JobScheduler(
            engine,
            self.queue,
            {JobKind.CHAT_REPLY: replies, JobKind.CHAT_REGENERATE: replies},
            Leases(),
            lambda: RequiredMode.LLM,
        )
        listener = VoiceTranscriptionService(engine, voices, media, self.hub, self.queue, self.images, clock=self.clock)
        speaker = VoiceSynthesisService(engine, voices, media, self.hub, clock=self.clock)
        self.speech = JobScheduler(
            engine,
            self.queue,
            {JobKind.VOICE_TRANSCRIPTION: listener, JobKind.VOICE_SYNTHESIS: speaker},
            Leases(),
            lambda: RequiredMode.NONE,
        )

    async def answered(self, said: str) -> Message:
        """Returns the written reply to `said`."""
        reply = self.write(said)
        assert await self.main.run_once() is not None
        return self.message(reply.id)

    def voice(self, message_id: str) -> Voice:
        found = self.message(message_id).voice
        assert found is not None
        return found

    def restart(self) -> int:
        """Runs the recovery of a start and returns how many sounds were lost."""
        recover_interrupted_jobs(self.engine, self.queue)
        return recover_sounds(self.engine, self.queue)


MakeSpokenChat = Callable[..., SpokenChat]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def media(tmp_path: Path) -> MediaStore:
    return MediaStore(tmp_path / "media")


@pytest.fixture
def chat_with(engine: Engine, media: MediaStore) -> MakeSpokenChat:
    upgrade_to_head(engine)

    def make(*says: str, max_active: int = 200) -> SpokenChat:
        return SpokenChat(engine, media, Voices(*says), max_active=max_active)

    return make


def sound_job(spoken: SpokenMessage) -> str:
    assert spoken.job is not None
    return spoken.job.id


@pytest.mark.anyio
async def test_a_message_gets_its_sound_after_its_text(chat_with: MakeSpokenChat, media: MediaStore) -> None:
    chat = chat_with()
    reply = await chat.answered("Ci vediamo alle 18:30?")
    assert reply.voice is None
    spoken = chat.sounds.speak(reply.id)
    waiting = spoken.message
    # The text was there before and stays as it is. The job of the sound is not one that produces the message.
    assert (waiting.status, waiting.content, waiting.job_id) == (MessageStatus.COMPLETE, reply.content, None)
    assert waiting.voice is not None
    assert waiting.voice == Voice(
        id=waiting.voice.id,
        source=VoiceSource.SYNTHESIZED,
        status=VoiceStatus.QUEUED,
        duration_ms=None,
        waveform=(),
        truncated=False,
        error_code=None,
    )
    assert spoken.job is not None
    assert (spoken.job.kind, spoken.job.status, spoken.job.queue_position) == ("voice_synthesis", "queued", 1)
    # Asking twice makes one sound.
    assert chat.sounds.speak(reply.id) == chat.sounds.speak(reply.id, replace=True) == spoken

    before = len(chat.published())
    assert await chat.speech.run_once() is not None
    voice = chat.voice(reply.id)
    assert (voice.id, voice.status, voice.duration_ms) == (waiting.voice.id, VoiceStatus.READY, 2000)
    assert len(voice.waveform) == WAVEFORM_BARS
    assert files(media) == [voice.id]
    assert chat.published()[before:] == [("message.updated", reply.id)]
    [asked] = chat.voices.asked
    assert (asked.text, asked.language) == ("Risposta a Ci vediamo alle diciotto e trenta?", "it")
    assert chat.message(reply.id).content == "Risposta a Ci vediamo alle 18:30?"

    again = chat.sounds.speak(reply.id)
    assert (again.message.voice, again.job) == (voice, None)
    assert await chat.speech.run_once() is None


@pytest.mark.anyio
async def test_every_message_has_the_voice_of_the_character_until_the_user_changes_it(
    chat_with: MakeSpokenChat, media: MediaStore
) -> None:
    chat = chat_with()
    replies = [await chat.answered(said) for said in ("Uno", "Due", "Tre")]
    for reply in replies[:2]:
        chat.sounds.speak(reply.id)
        assert await chat.speech.run_once() is not None
    first, second = chat.voices.asked
    assert (first.voice, first.speed, first.steps, first.seed) == (
        second.voice,
        second.speed,
        second.steps,
        second.seed,
    )

    character = ConversationService(chat.engine).get(chat.id).character_id
    voices = CharacterVoiceService(chat.engine)
    current = voices.view(character).current
    assert current is not None
    assert (current.voice, current.speed) == (first.voice, first.speed)
    other: SpeechVoice = "M2" if first.voice != "M2" else "M3"
    voices.choose(character, other, 1.2, MODEL)
    chat.sounds.speak(replies[2].id)
    assert await chat.speech.run_once() is not None
    assert (chat.voices.asked[-1].voice, chat.voices.asked[-1].speed) == (other, 1.2)
    # A sound that is there stays, until the user asks for it again.
    old = chat.voice(replies[0].id)
    assert chat.sounds.speak(replies[0].id).message.voice == old
    assert sorted(files(media)) == sorted(chat.voice(reply.id).id for reply in replies)
    again = chat.sounds.speak(replies[0].id, replace=True)
    assert again.message.voice is not None
    assert (again.message.voice.id != old.id, again.message.voice.status) == (True, VoiceStatus.QUEUED)
    assert old.id not in files(media)
    assert await chat.speech.run_once() is not None
    assert (chat.voices.asked[-1].text, chat.voices.asked[-1].voice) == ("Risposta a Uno.", other)
    assert sorted(files(media)) == sorted(chat.voice(reply.id).id for reply in replies)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("sound", "code"),
    [
        (SpeechModelMissingError(), "SPEECH_MODEL_MISSING"),
        (SpeechTimeoutError(), "SPEECH_TIMEOUT"),
        (RuntimeError("a defect"), INTERNAL),
        (b"no sound", "SPEECH_FAILED"),
        (SPOKEN[:-2], "SPEECH_FAILED"),
    ],
)
async def test_a_sound_that_fails_leaves_the_text_and_can_be_asked_for_again(
    chat_with: MakeSpokenChat, media: MediaStore, sound: bytes | Exception, code: str
) -> None:
    chat = chat_with()
    chat.voices.sounds.append(sound)
    reply = await chat.answered("Ciao")
    first = chat.sounds.speak(reply.id)
    ended = await chat.speech.run_once()
    assert ended is not None
    assert (ended.status, ended.error_code) == (JobStatus.FAILED, code)
    failed = chat.message(reply.id)
    assert (failed.status, failed.content) == (MessageStatus.COMPLETE, "Risposta a Ciao")
    assert failed.voice is not None
    assert (failed.voice.status, failed.voice.error_code) == (VoiceStatus.FAILED, code)
    assert chat.published()[-1] == ("message.updated", reply.id)
    assert files(media) == []

    again = chat.sounds.speak(reply.id)
    assert sound_job(again) != sound_job(first)
    assert await chat.speech.run_once() is not None
    assert chat.voice(reply.id).status is VoiceStatus.READY
    assert files(media) == [chat.voice(reply.id).id]


@pytest.mark.anyio
@pytest.mark.parametrize("error", [SpeechUnavailableError(), SpeechFailedError()])
async def test_a_service_that_was_not_there_gets_one_more_try(chat_with: MakeSpokenChat, error: Exception) -> None:
    chat = chat_with()
    chat.voices.sounds = [error, SPOKEN, error, error]
    first, second = await chat.answered("Uno"), await chat.answered("Due")
    chat.sounds.speak(first.id)
    before = len(chat.published())
    again = await chat.speech.run_once()
    assert again is not None
    assert again.status is JobStatus.QUEUED
    assert chat.voice(first.id).status is VoiceStatus.QUEUED
    assert len(chat.published()) == before
    assert await chat.speech.run_once() is None
    chat.clock.advance(3)
    assert await chat.speech.run_once() is not None
    assert chat.voice(first.id).status is VoiceStatus.READY

    chat.sounds.speak(second.id)
    for _ in range(2):
        assert await chat.speech.run_once() is not None
        chat.clock.advance(3)
    assert await chat.speech.run_once() is None
    assert chat.voice(second.id).status is VoiceStatus.FAILED


@pytest.mark.anyio
@pytest.mark.parametrize("runs", [False, True])
async def test_a_stop_ends_only_the_sound(chat_with: MakeSpokenChat, media: MediaStore, runs: bool) -> None:
    chat = chat_with()
    reply = await chat.answered("Ciao")
    job = sound_job(chat.sounds.speak(reply.id))
    before = len(chat.published())
    if runs:
        chat.voices.hold_speech = True
        with anyio.fail_after(DEADLINE_S):
            async with anyio.create_task_group() as group:
                group.start_soon(chat.speech.run_once)
                await chat.voices.speaking.wait()
                assert chat.control.cancel(job).events == ()
                chat.speech.notify()
        assert chat.published()[before:] == [("message.updated", reply.id)]
    else:
        assert [kind for kind, _ in chat.control.cancel(job).events] == ["message.updated"]
    assert chat.job(job).status is JobStatus.CANCELLED
    stopped = chat.message(reply.id)
    assert (stopped.status, stopped.content) == (MessageStatus.COMPLETE, "Risposta a Ciao")
    assert stopped.voice is not None
    assert (stopped.voice.status, stopped.voice.error_code) == (VoiceStatus.FAILED, JOB_CANCELLED)
    assert files(media) == []


@pytest.mark.anyio
@pytest.mark.parametrize("while_it_speaks", [False, True])
async def test_a_deleted_message_gets_no_sound(
    chat_with: MakeSpokenChat, media: MediaStore, while_it_speaks: bool
) -> None:
    chat = chat_with()
    reply = await chat.answered("Ciao")
    chat.sounds.speak(reply.id)
    before = len(chat.published())

    def delete() -> None:
        chat.messages.delete(reply.id)

    if while_it_speaks:
        chat.voices.while_speaking = delete
    else:
        delete()
    ended = await chat.speech.run_once()
    assert ended is not None
    assert (ended.status, ended.result) == (JobStatus.COMPLETED, {"skipped": True})
    assert len(chat.voices.asked) == int(while_it_speaks)
    assert files(media) == []
    assert len(chat.published()) == before
    with pytest.raises(NotFoundError):
        chat.sounds.speak(reply.id)


@pytest.mark.anyio
async def test_deleting_a_spoken_message_removes_the_sound_of_every_version(
    chat_with: MakeSpokenChat, media: MediaStore
) -> None:
    chat = chat_with()
    reply = await chat.answered("Ciao")
    chat.sounds.speak(reply.id)
    assert await chat.speech.run_once() is not None
    chat.messages.edit(reply.id, "Ciao anche a te")
    chat.sounds.speak(reply.id)
    assert await chat.speech.run_once() is not None
    assert len(files(media)) == 2
    chat.messages.delete(reply.id)
    assert files(media) == []


@pytest.mark.anyio
async def test_each_version_has_its_own_sound(chat_with: MakeSpokenChat, media: MediaStore) -> None:
    chat = chat_with()
    reply = await chat.answered("Ciao")
    first_version = reply.active_variant_id
    assert first_version is not None
    chat.sounds.speak(reply.id)
    assert await chat.speech.run_once() is not None
    first = chat.voice(reply.id)

    chat.clock.advance(1)
    chat.runtime.answer = lambda current: "Un altro testo"
    chat.messages.regenerate(reply.id)
    with pytest.raises(ConflictError):
        chat.sounds.speak(reply.id)
    assert await chat.main.run_once() is not None
    again = chat.message(reply.id)
    assert (again.content, again.voice) == ("Un altro testo", None)

    # The sound of the version that is not shown is made too, and the chat is told of it when it shows that version.
    chat.sounds.speak(reply.id)
    assert chat.messages.activate_variant(reply.id, first_version).voice == first
    before = len(chat.published())
    assert await chat.speech.run_once() is not None
    assert len(chat.published()) == before
    assert chat.voice(reply.id) == first
    assert again.active_variant_id is not None
    second = chat.messages.activate_variant(reply.id, again.active_variant_id).voice
    assert second is not None
    assert (second.status, second.id != first.id) == (VoiceStatus.READY, True)
    # A text that the user corrected was never said.
    assert chat.messages.edit(reply.id, "Un testo corretto").voice is None
    assert len(files(media)) == 2


@pytest.mark.anyio
async def test_a_restart_goes_on_with_the_sounds_that_have_a_job(chat_with: MakeSpokenChat, media: MediaStore) -> None:
    chat = chat_with()
    reply = await chat.answered("Ciao")
    job = sound_job(chat.sounds.speak(reply.id))
    assert chat.restart() == 0

    def cut(connection: Connection) -> None:
        assert chat.queue.start(connection, job, None, "g") is not None

    write(chat.engine, cut)
    assert chat.restart() == 0
    assert chat.voice(reply.id).status is VoiceStatus.QUEUED
    write(chat.engine, cut)
    # Cut twice: the job gives up, and nothing waits for a sound that will never come.
    assert chat.restart() == 1
    voice = chat.voice(reply.id)
    assert (voice.status, voice.error_code) == (VoiceStatus.FAILED, JOB_INTERRUPTED)
    assert chat.message(reply.id).content == "Risposta a Ciao"
    assert chat.restart() == 0

    # Between the sound and the end of its job.
    last = sound_job(chat.sounds.speak(reply.id))
    assert await chat.speech.run_once() is not None
    write(
        chat.engine,
        lambda connection: connection.execute(
            text("UPDATE generation_jobs SET status = 'running', finished_at = NULL WHERE id = :id"), {"id": last}
        ),
    )
    assert chat.restart() == 0
    ended = await chat.speech.run_once()
    assert ended is not None
    assert ended.result == {"skipped": True}
    assert chat.voice(reply.id).status is VoiceStatus.READY
    assert files(media) == [chat.voice(reply.id).id]


@pytest.mark.anyio
async def test_a_voice_note_is_heard_before_a_sound_is_made(chat_with: MakeSpokenChat) -> None:
    chat = chat_with("E tu?")
    reply = await chat.answered("Ciao")
    chat.sounds.speak(reply.id)
    chat.note()
    assert await chat.speech.run_once() is not None
    assert (len(chat.voices.heard), chat.voices.asked) == (1, [])
    # Nor does the reply to the note wait for the sound.
    assert await chat.main.run_once() is not None
    assert chat.shown()[-1].content == "Risposta a E tu?"
    assert await chat.speech.run_once() is not None
    assert len(chat.voices.asked) == 1


@pytest.mark.anyio
async def test_what_cannot_be_spoken_is_refused_and_leaves_nothing(chat_with: MakeSpokenChat) -> None:
    chat = chat_with(max_active=40)
    said = chat.messages.send(chat.id, "Ciao")
    chats = ConversationService(chat.engine)
    settings = AppSettingsService(chat.engine)
    for message_id in (said.message.id, said.reply.id):
        # One of the user, and one that is not written yet.
        with pytest.raises(ConflictError):
            chat.sounds.speak(message_id)
    assert await chat.main.run_once() is not None
    settings.set_voice_enabled(False)
    with pytest.raises(ConflictError):
        chat.sounds.speak(said.reply.id)
    settings.set_voice_enabled(True)
    chats.update(chat.id, {"archived": True})
    with pytest.raises(ConflictError):
        chat.sounds.speak(said.reply.id)
    chats.update(chat.id, {"archived": False, "language": "fr"})
    with pytest.raises(ValidationFailedError):
        chat.sounds.speak(said.reply.id)
    chats.update(chat.id, {"language": None})
    for unsayable in ("😊 ❤️", "*sorride*", "Привет, come stai?", "parola " * 200):
        chat.messages.edit(said.reply.id, unsayable)
        with pytest.raises(ValidationFailedError):
            chat.sounds.speak(said.reply.id)
    with pytest.raises(NotFoundError):
        chat.sounds.speak("00000000-0000-0000-0000-000000000000")
    photo = chat.images.request(chat.id, "Mandami una foto").reply
    with pytest.raises(ConflictError):
        chat.sounds.speak(photo.id)

    chat.messages.edit(said.reply.id, "Si può dire")
    while read(chat.engine, chat.queue.has_room):
        write(chat.engine, lambda connection: chat.queue.enqueue(connection, JobKind.MAINTENANCE))
    with pytest.raises(ConflictError):
        chat.sounds.speak(said.reply.id)
    with chat.engine.connect() as connection:
        for table in ("voice_clips", "character_voices"):
            assert connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0
    assert chat.jobs(JobKind.VOICE_SYNTHESIS) == []


@pytest.mark.anyio
async def test_an_english_chat_is_spoken_in_english(chat_with: MakeSpokenChat) -> None:
    chat = chat_with()
    ConversationService(chat.engine).update(chat.id, {"language": "en-GB"})
    chat.runtime.answer = lambda current: "See you at 6 & bring $5 😊"
    reply = await chat.answered("Hello")
    chat.sounds.speak(reply.id)
    assert await chat.speech.run_once() is not None
    [asked] = chat.voices.asked
    assert (asked.text, asked.language) == ("See you at 6 and bring 5 dollars.", "en")


@pytest.mark.anyio
async def test_the_route_answers_the_message_and_its_job(settings: Settings, chat_with: MakeSpokenChat) -> None:
    chat = chat_with()
    reply = await chat.answered("Ciao")
    client = TestClient(create_app(settings, chat.engine, media_store=chat.media, voice_model=MODEL), base_url=APP_URL)
    route = f"{API}/messages/{reply.id}/voice"
    assert client.post(route, json={"voice": "M1"}).status_code == 422
    sent = client.post(route, json={})
    assert sent.status_code == 202, sent.text
    body = sent.json()
    clip_id = body["message"]["voice"]["id"]
    assert body["message"]["voice"] == {
        "id": clip_id,
        "source": "synthesized",
        "status": "queued",
        "duration_ms": None,
        "waveform": [],
        "truncated": False,
        "error_code": None,
    }
    assert (body["job"]["kind"], body["job"]["status"]) == ("voice_synthesis", "queued")
    assert client.get(f"/media/voice/{clip_id}").status_code == 404

    assert await chat.speech.run_once() is not None
    played = client.get(f"/media/voice/{clip_id}")
    assert (played.status_code, played.content, played.headers["content-type"]) == (200, SPOKEN, "audio/wav")
    assert client.post(route, json={}).json()["job"] is None
    [listed] = client.get(f"{API}/conversations").json()["items"]
    assert listed["last_message"]["voice"] is True
    blocks = client.get(f"{API}/conversations/{chat.id}/export").text.split("\n\n")
    assert blocks[blocks.index("*Messaggio vocale, 0:02*") + 1] == "Risposta a Ciao"
    missing = client.post(f"{API}/messages/00000000-0000-0000-0000-000000000000/voice", json={})
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")


@pytest.mark.anyio
async def test_the_application_makes_the_sound_by_itself(settings: Settings, chat_with: MakeSpokenChat) -> None:
    """The route wakes the worker of the speech, and the socket tells when the sound is there."""
    chat = chat_with()
    reply = await chat.answered("Ciao")
    worker = Worker(
        text_runtime=lambda: opened(chat.runtime), leases=Leases(), speech_runtime=lambda: opened_speech(chat.voices)
    )
    app = create_app(settings, chat.engine, worker=worker, media_store=chat.media, voice_model=MODEL)
    async with running(app) as client, connected(app) as (socket, _):
        await socket.send_json({"type": "hello", "last_event_id": None, "boot_id": None})
        assert (await client.post(f"{API}/messages/{reply.id}/voice", json={})).status_code == 202
        [*_, last] = await socket.receive_until("message.updated")
        assert last["data"]["message"]["id"] == reply.id
        assert last["data"]["message"]["voice"]["status"] == "ready"
