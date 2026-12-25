"""SpokenMessageService: asks for the sound of a character's message (ADR 0095).

The text comes first and never waits for the sound. A clip starts `queued`, with the words to say and the voice of the
character, and lyrveil.services.voice_synthesis makes its sound. One version of a message has at most one clip, and what
was asked for stays as it is: a later change of voice is heard only in the messages spoken from then on, or in one that
the user asks for again.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from sqlalchemy import Connection, Engine

from lyrveil.domain.conversations import Conversation, ConversationStatus
from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import Author, JobRef, Message, MessageStatus
from lyrveil.domain.voice import VoiceStatus
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import JobQueue, QueueFullError
from lyrveil.jobs.scheduler import write
from lyrveil.media.store import MediaStore
from lyrveil.memory.text import language_code
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.voice import NewSpeech
from lyrveil.ports.speech_runtime import SpeechLanguage
from lyrveil.services.app_settings import VOICE_ENABLED_DEFAULT
from lyrveil.services.character_voices import voice_to_speak_with
from lyrveil.services.shown_jobs import job_ref
from lyrveil.services.voice_clips import remove_files
from lyrveil.voice.catalog import VoiceModel
from lyrveil.voice.spoken_text import spoken_text

_NO_MESSAGE = "Messaggio non trovato."
_ARCHIVED = "La conversazione è archiviata."
_OFF = "I messaggi vocali sono disattivati nelle impostazioni."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."
_NOT_A_TEXT = "Solo i messaggi scritti dal personaggio si possono ascoltare."
_NOT_FINISHED = "Il messaggio non è finito."
_NO_LANGUAGE = "La voce parla solo italiano e inglese."
_NOT_SAYABLE = "Questo messaggio non si può leggere a voce: non ha parole, è troppo lungo o usa un altro alfabeto."


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class SpokenMessage:
    """A message with its sound as it is now, and the job that makes it, None once it is there."""

    message: Message
    job: JobRef | None


def spoken_language(conversation: Conversation) -> SpeechLanguage | None:
    """Returns the language in which the chat can be spoken, or None when the voice model does not know it."""
    code = language_code(conversation.effective_language)
    return cast(SpeechLanguage, code) if code in ("it", "en") else None


class SpokenMessageService:
    """Queues the sounds of the messages of `engine` on `queue`. `model` is the voice model that will speak, and
    `media` holds the sounds that a new one replaces. `clock` returns the aware current time."""

    def __init__(
        self,
        engine: Engine,
        media: MediaStore,
        model: VoiceModel,
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._media = media
        self._model = model
        self._clock = clock
        self._queue = queue or JobQueue(clock=clock)

    def speak(self, message_id: str, *, replace: bool = False) -> SpokenMessage:
        """Queues the sound of the version shown of a character's message, with the voice the character has now, and
        returns the message. One that has its sound, or waits for it, is returned as it is; with `replace` a sound that
        is there is made again and the old file is removed. A sound that failed is always made again.

        Raises NotFoundError for a missing or deleted message; ConflictError for a message of the user, a photo, a
        message that is not finished, an archived chat, a full queue and while voice messages are off; and
        ValidationFailedError for a chat in another language and for a text that cannot be said. Nothing changes then.
        """
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> tuple[SpokenMessage, str | None]:
            message, conversation = _finished_text(connection, message_id)
            assert message.active_variant_id is not None
            language = spoken_language(conversation)
            if language is None:
                raise ValidationFailedError(_NO_LANGUAGE)
            words = spoken_text(message.content, language)
            if words is None:
                raise ValidationFailedError(_NOT_SAYABLE)
            clip = voice_repository.speech_of(connection, message.active_variant_id)
            if clip is not None:
                waits = clip.status is VoiceStatus.QUEUED
                if waits or (clip.status is VoiceStatus.READY and not replace):
                    job = job_ref(connection, clip.job_id) if waits and clip.job_id is not None else None
                    return SpokenMessage(message, job), None
                voice_repository.delete_clip(connection, clip.id, now)
            queued = self._queue_sound(connection, message, words, language, now)
            return queued, None if clip is None else clip.file_path

        try:
            spoken, replaced = write(self._engine, work)
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None
        if replaced is not None:
            remove_files(self._media, [replaced])
        return spoken

    def _queue_sound(
        self,
        connection: Connection,
        message: Message,
        words: str,
        language: SpeechLanguage,
        now: str,
    ) -> SpokenMessage:
        """Adds the clip of the version shown and its job, in the voice of the character that wrote the message, which
        gets one here when it never spoke."""
        assert message.active_variant_id is not None
        assert message.character_id is not None, "a message of a character names it"
        voice = voice_to_speak_with(connection, message.character_id, self._model, now)
        clip = NewSpeech(
            id=new_id(),
            message_id=message.id,
            variant_id=message.active_variant_id,
            conversation_id=message.conversation_id,
            character_id=message.character_id,
            spoken_text=words,
            language=language,
            voice=voice.voice,
            engine=self._model.id,
            model_sha256=self._model.sha256,
            speed=voice.speed,
            steps=voice.steps,
            seed=voice.seed,
        )
        voice_repository.insert_speech(connection, clip, now)
        job = self._queue.enqueue(
            connection,
            JobKind.VOICE_SYNTHESIS,
            {"message_id": message.id, "clip_id": clip.id},
            conversation_id=message.conversation_id,
            character_id=message.character_id,
            message_id=message.id,
        )
        voice_repository.set_job(connection, clip.id, job.id)
        shown = repository.get_message(connection, message.id)
        assert shown is not None
        return SpokenMessage(shown, job_ref(connection, job.id))


def _finished_text(connection: Connection, message_id: str) -> tuple[Message, Conversation]:
    """Returns a finished text of the character with its chat, while voice messages are on. Raises as `speak`."""
    message = repository.get_message(connection, message_id)
    conversation = None if message is None else conversation_repository.get(connection, message.conversation_id)
    if (
        message is None
        or message.deleted_at is not None
        or conversation is None
        or conversation.status is ConversationStatus.DELETED
    ):
        raise NotFoundError(_NO_MESSAGE)
    if conversation.status is not ConversationStatus.ACTIVE:
        raise ConflictError(_ARCHIVED)
    if message.author is not Author.CHARACTER or message.kind != "text":
        raise ConflictError(_NOT_A_TEXT)
    if message.status not in (MessageStatus.COMPLETE, MessageStatus.INTERRUPTED):
        raise ConflictError(_NOT_FINISHED)
    if not settings_repository.get_flag(connection, settings_repository.VOICE_ENABLED, VOICE_ENABLED_DEFAULT):
        raise ConflictError(_OFF)
    return message, conversation
