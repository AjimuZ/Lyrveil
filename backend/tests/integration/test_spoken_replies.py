"""T-VOC-10 on a migrated database, the reply that is a voice message from the start (ADR 0095): when a character
answers by voice, what the chat is told while it records, and that the text arrives whatever happens to the sound. Also
what a correction, a failure, a stop, a restart and a message that joins do to it, and that a written reply stays as it
was.

The real services run behind the two real schedulers, one pass at a time, with the fake text runtime of
test_reply_streaming.py and a fake speech runtime that can be away.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import anyio
import pytest
from sqlalchemy import Engine, text

from integration.test_character_voices import MODEL
from integration.test_job_cancellation import run_and_cancel
from integration.test_reply_streaming import (
    API,
    DEADLINE_S,
    DELIVERED,
    Leases,
    answers,
    checks_of,
    connected,
    events,
    opened,
    params_of,
    running,
    stored,
)
from integration.test_spoken_messages import SpokenChat, Voices
from integration.test_voice_abilities import opened_speech
from integration.test_voice_messages import reply_id
from lyrveil.context.blocks import SPOKEN_TEXT
from lyrveil.context.chat_words import SPOKEN_PHONE_LINE
from lyrveil.context.direction import direction_line
from lyrveil.domain.conversations import Activity
from lyrveil.domain.messages import Direction, Message, MessageStatus
from lyrveil.domain.voice import ChatVoiceReplies, VoiceReplies, VoiceStatus
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import JOB_CANCELLED, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, recover_interrupted_jobs, write
from lyrveil.main import Worker, create_app
from lyrveil.media.store import MediaStore
from lyrveil.orchestration.client import Lease, LeaseLostError
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.speech_runtime import SpeechModelMissingError, SpeechState, SpeechUnavailableError
from lyrveil.ports.text_runtime import RuntimeUnavailableError
from lyrveil.services.app_settings import AppSettingsService
from lyrveil.services.chat_inference import ChatInferenceService, recover_interrupted_replies
from lyrveil.services.conversations import ConversationService
from lyrveil.services.spoken_replies import SpokenReplies
from lyrveil.settings import Settings
from lyrveil.voice import policy

READY = SpeechState(transcription="ready", speech="ready")
NO_VOICE = SpeechState(transcription="ready", speech="missing")
SAID = "Bene, grazie. Ci vediamo alle 18:30?"


class Speaker(Voices):
    """Voices whose service can be away: `answer` is the state it gives, an error to raise, or None for a service that
    never answers. `states` counts how often it was asked."""

    def __init__(self, *says: str) -> None:
        super().__init__(*says)
        self.answer: SpeechState | Exception | None = READY
        self.states = 0

    async def state(self) -> SpeechState:
        self.states += 1
        if isinstance(self.answer, SpeechState):
            return self.answer
        if self.answer is not None:
            raise self.answer
        await anyio.sleep_forever()
        raise AssertionError("a wait without an end came to one")


class Talk(SpokenChat):
    """A SpokenChat whose character can answer by voice, as in `main`."""

    def __init__(
        self,
        engine: Engine,
        media: MediaStore,
        speaker: Speaker,
        *,
        flush_interval_s: float = 2.0,
        max_active: int = 200,
    ) -> None:
        super().__init__(engine, media, speaker, max_active=max_active)
        self.speaker = speaker
        self.flush_interval_s = flush_interval_s
        self.chats = ConversationService(engine)
        self.settings = AppSettingsService(engine)
        self.spoken = SpokenReplies(engine, speaker, self.sounds, state_timeout_s=0.05)
        self.replies, self.main = self.worker()

    def worker(self, leases: Leases | None = None) -> tuple[ChatInferenceService, JobScheduler]:
        """Returns the worker of the replies, as a start makes it."""
        replies = ChatInferenceService(
            self.engine,
            self.runtime,
            self.hub,
            queue=self.queue,
            spoken=self.spoken,
            flush_interval_s=self.flush_interval_s,
        )
        scheduler = JobScheduler(
            self.engine,
            self.queue,
            {JobKind.CHAT_REPLY: replies, JobKind.CHAT_REGENERATE: replies},
            leases or Leases(),
            lambda: RequiredMode.LLM,
            text_runtime=self.runtime,
            heartbeat_interval_s=0.01,
        )
        return replies, scheduler

    async def asked_by_voice(self, name: str = "a") -> Message:
        """Sends a note, has it transcribed and returns the reply that waits."""
        sent = self.note(name)
        assert await self.speech.run_once() is not None
        return self.message(reply_id(sent))

    async def reply(self, message_id: str) -> Message:
        """Runs the worker of the replies once and returns the message."""
        assert await self.main.run_once() is not None
        return self.message(message_id)

    def told(self, since: int = 0) -> list[tuple[str, dict[str, Any]]]:
        return events(self.hub)[since:]

    def recording(self) -> tuple[Activity | None, bool]:
        """Returns what the chat list says of the character."""
        conversation = self.chats.get(self.id)
        return conversation.activity, conversation.recording


MakeTalk = Callable[..., Talk]


def kinds(told: list[tuple[str, dict[str, Any]]]) -> list[str]:
    return [kind for kind, _ in told]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def media(tmp_path: Path) -> MediaStore:
    return MediaStore(tmp_path / "media")


@pytest.fixture
def talk_with(engine: Engine, media: MediaStore) -> MakeTalk:
    upgrade_to_head(engine)

    def make(*says: str, flush_interval_s: float = 2.0, max_active: int = 200) -> Talk:
        return Talk(engine, media, Speaker(*says), flush_interval_s=flush_interval_s, max_active=max_active)

    return make


@pytest.fixture
def drawn(monkeypatch: pytest.MonkeyPatch) -> None:
    """Makes `sometimes` choose the voice for every reply."""
    monkeypatch.setattr(policy, "_drawn", lambda _message_id: True)


@pytest.mark.anyio
async def test_a_voice_note_is_answered_by_a_voice_message(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao, come stai?")
    chat.runtime.answer = lambda _current: SAID
    waiting = await chat.asked_by_voice()
    assert chat.recording() == (Activity.QUEUED, False)
    since = len(chat.told())
    while_recording: set[tuple[str, Activity | None, bool]] = set()
    chat.runtime.after_token = lambda _index: while_recording.add((chat.message(waiting.id).content, *chat.recording()))

    reply = await chat.reply(waiting.id)
    # No word is shown or stored before the text is whole.
    assert while_recording == {("", Activity.TYPING, True)}
    told = chat.told(since)
    assert kinds(told) == ["typing.started", "typing.stopped", "message.completed"]
    assert told[0][1] == {**told[1][1], "recording": True}
    completed = told[2][1]["message"]
    assert (completed["status"], completed["content"], completed["voice"]["status"]) == ("complete", SAID, "queued")
    assert (reply.status, reply.content) == (MessageStatus.COMPLETE, SAID)
    assert chat.recording() == (None, False)
    assert params_of(chat.engine, reply.id)["voice"] is True
    [request] = chat.runtime.requests
    assert SPOKEN_PHONE_LINE.format(user="Utente") in request.prompt
    assert SPOKEN_TEXT in request.prompt

    assert await chat.speech.run_once() is not None
    kind, data = chat.told()[-1]
    assert (kind, data["message"]["id"], data["message"]["voice"]["status"]) == ("message.updated", reply.id, "ready")
    assert chat.message(reply.id).content == SAID
    [asked] = chat.voices.asked
    assert (asked.text, asked.language) == ("Bene, grazie. Ci vediamo alle diciotto e trenta?", "it")
    assert await chat.speech.run_once() is None


@pytest.mark.anyio
async def test_a_written_message_gets_a_written_reply_as_before(talk_with: MakeTalk) -> None:
    chat = talk_with()
    reply = await chat.reply(chat.write("Ciao").id)
    told = chat.told()
    assert kinds(told) == ["typing.started", *["message.delta"] * 3, "typing.stopped", "message.completed"]
    assert told[0][1] == told[-2][1]
    assert set(told[0][1]) == {"conversation_id", "character_id"}
    assert (reply.content, reply.voice) == ("Risposta a Ciao", None)
    assert "voice" not in params_of(chat.engine, reply.id)
    [request] = chat.runtime.requests
    assert SPOKEN_TEXT not in request.prompt
    # The speech service is asked only for a reply that the chat wants spoken.
    assert chat.speaker.states == 0


@pytest.mark.anyio
@pytest.mark.usefixtures("drawn")
@pytest.mark.parametrize(
    ("setting", "habit", "to_a_note", "spoken"),
    [
        ("mirror", "default", True, True),
        ("mirror", "default", False, False),
        ("never", "default", True, False),
        ("sometimes", "default", False, True),
        ("never", "mirror", True, True),
        ("mirror", "never", True, False),
        ("mirror", "sometimes", False, True),
        ("sometimes", "mirror", False, False),
    ],
)
async def test_the_setting_and_the_chat_say_when_the_character_answers_by_voice(
    talk_with: MakeTalk, setting: VoiceReplies, habit: ChatVoiceReplies, to_a_note: bool, spoken: bool
) -> None:
    chat = talk_with("Ciao")
    chat.settings.set_voice_replies(setting)
    chat.chats.update(chat.id, {"voice_replies": habit})
    waiting = await chat.asked_by_voice() if to_a_note else chat.write("Ciao")
    reply = await chat.reply(waiting.id)
    assert (reply.status, reply.voice is not None) == (MessageStatus.COMPLETE, spoken)
    assert ("message.delta" in kinds(chat.told())) is not spoken
    assert chat.speaker.states == int(spoken)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("setting", "messages", "spoken"),
    [
        ("mirror", ["Mandami un vocale"], True),
        ("mirror", ["Send me a voice note"], True),
        ("never", ["Mandami un vocale"], False),
        ("mirror", ["Non mandarmi vocali"], False),
        # Several messages in a row have one reply (ADR 0100): any of them can ask.
        ("mirror", ["Mandami un vocale", "Dai, per favore"], True),
    ],
)
async def test_a_voice_message_asked_for_in_words_is_the_answer(
    talk_with: MakeTalk, setting: VoiceReplies, messages: list[str], spoken: bool
) -> None:
    chat = talk_with()
    chat.settings.set_voice_replies(setting)
    waiting = [chat.write(message) for message in messages]
    assert len({reply.id for reply in waiting}) == 1
    reply = await chat.reply(waiting[0].id)
    assert (reply.status, reply.voice is not None) == (MessageStatus.COMPLETE, spoken)
    # The request is that of its own reply only: the next message is answered in writing.
    assert (await chat.reply(chat.write("Grazie").id)).voice is None


@pytest.mark.anyio
@pytest.mark.usefixtures("drawn")
async def test_no_photo_no_spontaneous_message_and_no_other_language_is_spoken(talk_with: MakeTalk) -> None:
    chat = talk_with()
    chat.settings.set_voice_replies("sometimes")
    reply = await chat.reply(chat.write("Ciao").id)
    assert reply.voice is not None

    # The same message, had the character sent it on its own.
    write(
        chat.engine,
        lambda connection: connection.execute(
            text("UPDATE messages SET scheduled_event_id = 'event' WHERE id = :id"), {"id": reply.id}
        ),
    )
    chat.clock.advance(1)
    chat.messages.regenerate(reply.id)
    assert (await chat.reply(reply.id)).voice is None

    chat.chats.update(chat.id, {"language": "fr"})
    assert (await chat.reply(chat.write("Salut").id)).voice is None
    chat.chats.update(chat.id, {"language": None})
    chat.settings.set_voice_enabled(False)
    assert (await chat.reply(chat.write("Ciao").id)).voice is None
    chat.settings.set_voice_enabled(True)
    assert (await chat.reply(chat.write("Ciao").id)).voice is not None
    photo = chat.images.request(chat.id, "Mandami una foto").reply
    assert await chat.spoken.wanted(photo.id) is False


@pytest.mark.anyio
@pytest.mark.parametrize("answer", [NO_VOICE, SpeechUnavailableError(), None])
async def test_without_the_voice_the_reply_is_written_piece_by_piece(
    talk_with: MakeTalk, answer: SpeechState | Exception | None
) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()
    chat.speaker.answer = answer
    since = len(chat.told())
    with anyio.fail_after(DEADLINE_S):
        reply = await chat.reply(waiting.id)
    assert (reply.status, reply.content, reply.voice) == (MessageStatus.COMPLETE, "Risposta a Ciao", None)
    told = chat.told(since)
    assert kinds(told) == ["typing.started", *["message.delta"] * 3, "typing.stopped", "message.completed"]
    assert "recording" not in told[0][1]
    assert SPOKEN_TEXT not in chat.runtime.requests[0].prompt
    assert chat.jobs(JobKind.VOICE_SYNTHESIS) == []


@pytest.mark.anyio
async def test_a_sound_that_fails_leaves_the_whole_text(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    chat.voices.sounds.append(SpeechModelMissingError())
    reply = await chat.reply((await chat.asked_by_voice()).id)
    assert await chat.speech.run_once() is not None
    shown = chat.message(reply.id)
    assert (shown.status, shown.content) == (MessageStatus.COMPLETE, "Risposta a Ciao")
    assert shown.voice is not None
    assert (shown.voice.status, shown.voice.error_code) == (VoiceStatus.FAILED, "SPEECH_MODEL_MISSING")
    chat.sounds.speak(reply.id)
    assert await chat.speech.run_once() is not None
    assert chat.voice(reply.id).status is VoiceStatus.READY


@pytest.mark.anyio
@pytest.mark.parametrize("said", [" ".join(["parola"] * 200), "Привет, как дела?"])
async def test_a_text_that_cannot_be_said_stays_written(talk_with: MakeTalk, said: str) -> None:
    chat = talk_with("Ciao")
    chat.runtime.answer = lambda _current: said
    waiting = await chat.asked_by_voice()
    since = len(chat.told())
    reply = await chat.reply(waiting.id)
    assert (reply.status, reply.content, reply.voice) == (MessageStatus.COMPLETE, said, None)
    assert kinds(chat.told(since)) == ["typing.started", "typing.stopped", "message.completed"]
    assert chat.jobs(JobKind.VOICE_SYNTHESIS) == []


def _fill_the_queue(chat: Talk) -> None:
    while read(chat.engine, chat.queue.has_room):
        write(chat.engine, lambda connection: chat.queue.enqueue(connection, JobKind.MAINTENANCE))


def _turn_voice_off(chat: Talk) -> None:
    chat.settings.set_voice_enabled(False)


def _break_the_sounds(chat: Talk) -> None:
    def broken(message_id: str) -> Message | None:
        raise RuntimeError(f"a defect at {message_id}")

    chat.spoken.give_sound = broken  # type: ignore[method-assign]


@pytest.mark.anyio
@pytest.mark.parametrize("change", [_fill_the_queue, _turn_voice_off, _break_the_sounds])
async def test_a_sound_that_cannot_be_queued_leaves_the_whole_text(
    talk_with: MakeTalk, change: Callable[[Talk], None]
) -> None:
    chat = talk_with("Ciao", max_active=10)
    waiting = await chat.asked_by_voice()

    def after_token(index: int) -> None:
        if index == 0:
            change(chat)

    chat.runtime.after_token = after_token
    finished = await chat.main.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED
    reply = chat.message(waiting.id)
    assert (reply.status, reply.content, reply.voice) == (MessageStatus.COMPLETE, "Risposta a Ciao", None)
    assert kinds(chat.told())[-2:] == ["typing.stopped", "message.completed"]


@pytest.mark.anyio
async def test_a_defect_in_the_choice_leaves_a_written_reply(
    talk_with: MakeTalk, monkeypatch: pytest.MonkeyPatch
) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()

    async def broken(_message_id: str) -> bool:
        raise RuntimeError("a defect")

    monkeypatch.setattr(chat.spoken, "wanted", broken)
    reply = await chat.reply(waiting.id)
    assert (reply.status, reply.content, reply.voice) == (MessageStatus.COMPLETE, "Risposta a Ciao", None)


@pytest.mark.anyio
async def test_a_corrected_voice_message_shows_only_the_text_that_is_kept(talk_with: MakeTalk) -> None:
    """V6: the character says another name. Nothing was shown, so there is nothing to take back."""
    chat = talk_with("Ciao")
    chat.runtime.answer = answers("Ciao! Mi chiamo Luca. Come stai?", DELIVERED)
    waiting = await chat.asked_by_voice()
    since = len(chat.told())
    reply = await chat.reply(waiting.id)
    assert (reply.content, reply.voice is not None) == (DELIVERED, True)
    told = chat.told(since)
    assert kinds(told) == ["typing.started", "typing.stopped", "message.completed"]
    assert "Luca" not in json.dumps([data for _, data in told])
    first, second = (request.prompt for request in chat.runtime.requests)
    assert first.count(SPOKEN_TEXT) == second.count(SPOKEN_TEXT) == 1
    assert second.count("Ti chiami Alba.") == first.count("Ti chiami Alba.") + 1
    assert checks_of(chat.engine, reply.id)["restarts"] == ["V6"]


@pytest.mark.anyio
@pytest.mark.parametrize("silent", ["😊", "*sorride e annuisce piano*"])
async def test_a_voice_message_that_says_nothing_becomes_a_written_reply(talk_with: MakeTalk, silent: str) -> None:
    """V1: the first generation has only what no voice can say, so the second one is written, with its emoji."""
    chat = talk_with("Ciao")
    chat.runtime.answer = answers(silent, "Un bacio 😘")
    waiting = await chat.asked_by_voice()
    since = len(chat.told())
    reply = await chat.reply(waiting.id)
    assert (reply.status, reply.content, reply.voice) == (MessageStatus.COMPLETE, "Un bacio 😘", None)
    told = chat.told(since)
    assert kinds(told)[:3] == ["typing.started", "typing.started", "message.delta"]
    assert ["recording" in data for _, data in told[:2]] == [True, False]
    assert kinds(told)[-2:] == ["typing.stopped", "message.completed"]
    assert [SPOKEN_TEXT in request.prompt for request in chat.runtime.requests] == [True, False]
    assert "voice" not in params_of(chat.engine, reply.id)
    assert checks_of(chat.engine, reply.id)["restarts"] == ["V1"]


@pytest.mark.anyio
async def test_a_blocked_voice_message_shows_and_says_no_word(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    chat.runtime.answer = lambda _current: "Ti racconto una cosa. Da bambina ha avuto esperienze sessuali. Fine."
    waiting = await chat.asked_by_voice()
    since = len(chat.told())
    reply = await chat.reply(waiting.id)
    assert (reply.status, reply.voice) == (MessageStatus.FAILED, None)
    told = chat.told(since)
    assert kinds(told) == [
        "typing.started",
        "message.restarted",
        "typing.stopped",
        "message.updated",
        "message.failed",
    ]
    assert "racconto" not in json.dumps([data for _, data in told])
    assert chat.jobs(JobKind.VOICE_SYNTHESIS) == []


@pytest.mark.anyio
async def test_a_failed_run_shows_no_word_and_the_next_one_chooses_again(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()
    since = len(chat.told())
    chat.runtime.failures.append(RuntimeUnavailableError("the stream broke"))
    failed = await chat.reply(waiting.id)
    assert (failed.status, failed.content) == (MessageStatus.QUEUED, "")
    assert kinds(chat.told(since)) == ["typing.started", "typing.stopped", "message.updated"]
    assert chat.recording() == (Activity.QUEUED, False)

    # The speech service went away in the meantime: the reply does not wait for it.
    chat.speaker.answer = SpeechUnavailableError()
    chat.clock.advance(5)
    since = len(chat.told())
    reply = await chat.reply(waiting.id)
    assert (reply.status, reply.content, reply.voice) == (MessageStatus.COMPLETE, "Risposta a Ciao", None)
    told = chat.told(since)
    assert "recording" not in told[0][1]
    assert kinds(told).count("message.delta") == 3
    assert "voice" not in params_of(chat.engine, reply.id)


@pytest.mark.anyio
async def test_a_voice_message_that_fails_for_good_has_no_half_text(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()
    for _ in range(2):
        chat.runtime.failures.append(RuntimeUnavailableError("the stream broke"))
        reply = await chat.reply(waiting.id)
        chat.clock.advance(5)
    assert (reply.status, reply.content, reply.voice) == (MessageStatus.FAILED, "", None)
    assert "message.delta" not in kinds(chat.told())
    assert chat.told()[-1] == ("message.failed", {"message_id": reply.id, "error_code": "RUNTIME_UNAVAILABLE"})


class LosingLeases(Leases):
    """Grants every lease, and says at the first heartbeat after `lose` that it is gone."""

    def __init__(self) -> None:
        self.lost = False

    def lose(self) -> None:
        self.lost = True

    def renew_lease(self, lease: Lease) -> Lease:
        if self.lost:
            raise LeaseLostError(lease.id)
        return lease


@pytest.mark.anyio
async def test_a_run_that_loses_the_gpu_shows_no_word_and_records_again(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()
    since = len(chat.told())
    leases = LosingLeases()
    chat.runtime.hold_after = 2
    chat.runtime.on_hold = leases.lose
    _, losing = chat.worker(leases)
    with anyio.fail_after(DEADLINE_S):
        ended = await losing.run_once()
    assert ended is not None
    assert (ended.status, ended.error_code) == (JobStatus.QUEUED, "LEASE_LOST")
    assert stored(chat.engine, waiting.id) == ("queued", "", "streaming", "")
    assert kinds(chat.told(since)) == ["typing.started", "typing.stopped", "message.updated"]

    chat.runtime.hold_after = None
    chat.clock.advance(5)
    reply = await chat.reply(waiting.id)
    assert (reply.content, reply.voice is not None) == ("Risposta a Ciao", True)


@pytest.mark.anyio
async def test_a_stop_while_it_records_leaves_neither_text_nor_sound(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()
    assert waiting.job_id is not None
    since = len(chat.told())
    recording = anyio.Event()
    chat.runtime.hold_after = 2
    chat.runtime.on_hold = recording.set
    ended = await run_and_cancel(chat.main, recording, chat.control, waiting.job_id)
    assert (ended.status, ended.error_code) == (JobStatus.CANCELLED, JOB_CANCELLED)
    assert chat.runtime.aborted == [ended.genkey]
    assert stored(chat.engine, waiting.id) == ("interrupted", "", "interrupted", "")
    assert kinds(chat.told(since)) == ["typing.started", "typing.stopped", "message.completed"]
    assert chat.message(waiting.id).voice is None
    assert chat.jobs(JobKind.VOICE_SYNTHESIS) == []


async def cut(chat: Talk) -> None:
    """Runs the reply that waits until it is half written, and stops the backend there."""
    held = anyio.Event()
    chat.runtime.hold_after = 2
    chat.runtime.on_hold = held.set
    replies, scheduler = chat.worker()
    async with anyio.create_task_group() as group:
        group.start_soon(scheduler.run_once)
        with anyio.fail_after(DEADLINE_S):
            await held.wait()
        replies.close()
        group.cancel_scope.cancel()
    chat.runtime.hold_after = None


def restarted(chat: Talk) -> list[str]:
    """Runs the recovery of a start and returns the replies it marked `interrupted`."""
    queue = JobQueue(clock=chat.clock)
    marked = recover_interrupted_replies(chat.engine, queue)
    recover_interrupted_jobs(chat.engine, queue)
    return marked


@pytest.mark.anyio
async def test_a_restart_while_it_records_begins_the_voice_message_again(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()
    await cut(chat)
    # The mark in the version tells the next start that nothing was shown.
    assert stored(chat.engine, waiting.id) == ("streaming", "", "streaming", "")
    assert chat.recording() == (Activity.TYPING, True)
    assert restarted(chat) == []
    assert stored(chat.engine, waiting.id) == ("queued", "", "streaming", "")
    assert chat.recording() == (Activity.QUEUED, False)
    reply = await chat.reply(waiting.id)
    assert (reply.status, reply.content) == (MessageStatus.COMPLETE, "Risposta a Ciao")

    # Between the text and the sound: the job of the sound goes on.
    assert chat.voice(reply.id).status is VoiceStatus.QUEUED
    assert chat.restart() == 0
    assert await chat.speech.run_once() is not None
    assert chat.voice(reply.id).status is VoiceStatus.READY


@pytest.mark.anyio
async def test_a_voice_message_cut_twice_is_interrupted(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    waiting = await chat.asked_by_voice()
    await cut(chat)
    assert restarted(chat) == []
    await cut(chat)
    assert restarted(chat) == [waiting.id]
    assert stored(chat.engine, waiting.id) == ("interrupted", "", "interrupted", "")
    assert chat.jobs(JobKind.CHAT_REPLY) == [JobStatus.FAILED]


@pytest.mark.anyio
@pytest.mark.parametrize("note_last", [True, False])
async def test_in_a_burst_the_newest_message_decides(talk_with: MakeTalk, note_last: bool) -> None:
    chat = talk_with("Dal vivo")
    chat.runtime.answer = lambda _current: "Va bene"
    if note_last:
        waiting = chat.write("Uno")
        assert (await chat.asked_by_voice()).id == waiting.id
    else:
        waiting = await chat.asked_by_voice()
        assert chat.write("Due").id == waiting.id
    reply = await chat.reply(waiting.id)
    assert (reply.content, reply.voice is not None) == ("Va bene", note_last)


@pytest.mark.anyio
async def test_a_message_that_joins_while_it_records_is_answered_too_and_chooses_again(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao", flush_interval_s=0.0)
    chat.runtime.answer = lambda _current: "Va bene, ti scrivo qui"
    waiting = await chat.asked_by_voice()
    since = len(chat.told())

    def after_token(index: int) -> None:
        if len(chat.runtime.requests) == 1 and index == 1:
            assert chat.write("Anzi, scrivimi").id == waiting.id

    chat.runtime.after_token = after_token
    reply = await chat.reply(waiting.id)
    assert (reply.content, reply.voice) == ("Va bene, ti scrivo qui", None)
    told = chat.told(since)
    assert kinds(told)[:3] == ["typing.started", "typing.started", "message.delta"]
    assert ["recording" in data for _, data in told[:2]] == [True, False]
    assert kinds(told)[-2:] == ["typing.stopped", "message.completed"]
    # The run did not write the first one to its end.
    assert len(chat.runtime.aborted) == 1
    first, second = (request.prompt for request in chat.runtime.requests)
    assert ("scrivimi" in first, "scrivimi" in second) == (False, True)


@pytest.mark.anyio
async def test_a_message_that_joins_at_the_last_word_is_not_lost(talk_with: MakeTalk) -> None:
    """Between two looks of the run: the text is stored only when it answers every message."""
    chat = talk_with("Ciao")
    chat.runtime.answer = lambda _current: "Va bene"
    waiting = await chat.asked_by_voice()

    def after_token(index: int) -> None:
        if len(chat.runtime.requests) == 1 and index == 1:
            assert chat.write("Ci sei?").id == waiting.id

    chat.runtime.after_token = after_token
    reply = await chat.reply(waiting.id)
    assert reply.content == "Va bene"
    assert ["Ci sei?" in request.prompt for request in chat.runtime.requests] == [False, True]


@pytest.mark.anyio
async def test_a_note_that_joins_a_written_reply_makes_it_a_voice_message(talk_with: MakeTalk) -> None:
    chat = talk_with("Anche questo")
    waiting = chat.write("Ciao")
    stream = chat.runtime.stream
    sent: list[str] = []

    def late(request: Any) -> Any:
        # The prompt was read and nothing is shown yet: the note comes now.
        if not sent:
            sent.append(reply_id(chat.note()))
        return stream(request)

    chat.runtime.stream = late  # type: ignore[method-assign]
    assert (await chat.reply(waiting.id)).status is MessageStatus.QUEUED
    assert sent == [waiting.id]
    assert await chat.main.run_once() is None
    assert await chat.speech.run_once() is not None
    chat.runtime.answer = lambda _current: "Va bene"
    reply = await chat.reply(waiting.id)
    assert (reply.content, reply.voice is not None) == ("Va bene", True)
    assert "message.delta" not in kinds(chat.told())


@pytest.mark.anyio
async def test_a_new_version_is_spoken_again_and_keeps_its_direction(talk_with: MakeTalk) -> None:
    chat = talk_with("Ciao")
    first = await chat.reply((await chat.asked_by_voice()).id)
    assert await chat.speech.run_once() is not None
    chat.clock.advance(1)
    chat.runtime.answer = lambda _current: "Il mare è calmo"
    chat.messages.regenerate(first.id, text="Parla del mare")
    second = await chat.reply(first.id)
    assert (second.content, second.voice is not None) == ("Il mare è calmo", True)
    params = params_of(chat.engine, first.id)
    assert (params["direction"], params["voice"]) == ({"text": "Parla del mare"}, True)
    line = direction_line(Direction(text="Parla del mare"), "Utente", spoken=True)
    assert line in chat.runtime.requests[-1].prompt
    assert await chat.speech.run_once() is not None
    assert [asked.text for asked in chat.voices.asked] == ["Risposta a Ciao.", "Il mare è calmo."]
    assert chat.voices.asked[0].voice == chat.voices.asked[1].voice

    # Without a direction, and with the voice switched off for the chat, the next version is written.
    chat.clock.advance(1)
    chat.chats.update(chat.id, {"voice_replies": "never"})
    chat.messages.regenerate(first.id)
    third = await chat.reply(first.id)
    assert third.voice is None
    assert params_of(chat.engine, first.id).keys().isdisjoint({"direction", "voice"})


@pytest.mark.anyio
async def test_an_english_chat_is_answered_with_an_english_voice(talk_with: MakeTalk) -> None:
    chat = talk_with("Hello")
    chat.chats.update(chat.id, {"language": "en"})
    chat.runtime.answer = lambda _current: "See you at 6!"
    reply = await chat.reply((await chat.asked_by_voice()).id)
    assert reply.voice is not None
    assert await chat.speech.run_once() is not None
    [asked] = chat.voices.asked
    assert (asked.text, asked.language) == ("See you at 6!", "en")


@pytest.mark.anyio
@pytest.mark.usefixtures("drawn")
async def test_the_application_answers_by_voice_by_itself(settings: Settings, talk_with: MakeTalk) -> None:
    """Both workers run: the sound follows the text without a request, and the socket tells each step."""
    chat = talk_with()
    worker = Worker(
        text_runtime=lambda: opened(chat.runtime), leases=Leases(), speech_runtime=lambda: opened_speech(chat.speaker)
    )
    app = create_app(settings, chat.engine, worker=worker, media_store=chat.media, voice_model=MODEL)
    route = f"{API}/conversations/{chat.id}"
    async with running(app) as client, connected(app) as (socket, _):
        await socket.send_json({"type": "hello", "last_event_id": None, "boot_id": None})
        assert (await client.patch(route, json={"voice_replies": "sometimes"})).status_code == 200
        assert (await client.get(route)).json()["recording"] is False
        sent = await client.post(f"{route}/messages", json={"content": "Ciao", "client_message_id": "a"})
        assert sent.status_code == 202, sent.text
        frames = await socket.receive_until("message.completed")
        assert "message.delta" not in [frame["type"] for frame in frames]
        [started] = [frame for frame in frames if frame["type"] == "typing.started"]
        assert started["data"]["recording"] is True
        completed = frames[-1]["data"]["message"]
        assert (completed["content"], completed["voice"]["status"]) == ("Risposta a Ciao", "queued")
        updated = (await socket.receive_until("message.updated"))[-1]["data"]["message"]
        assert (updated["id"], updated["voice"]["status"]) == (completed["id"], "ready")
