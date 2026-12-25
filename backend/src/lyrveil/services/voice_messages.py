"""VoiceMessageService: takes the voice notes that the user sends (ADR 0094).

A note is saved before anything listens to it: its sound first, then in one transaction the message without a text, its
reply and the two jobs. It enters the chat as a written message does (lyrveil.services.messages.take_place), and its
reply waits for the transcript that VoiceTranscriptionService writes.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine

from lyrveil.domain.conversations import Conversation, ConversationStatus
from lyrveil.domain.errors import ConflictError, NotFoundError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import Author, JobRef, Message, MessageStatus, VariantSource, VariantStatus
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.media.store import MediaStore
from lyrveil.media.wav import Recording, read_recording
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.voice import NewRecording
from lyrveil.services.app_settings import VOICE_ENABLED_DEFAULT
from lyrveil.services.messages import insert_reply, insert_with_variant, take_place
from lyrveil.services.voice_clips import clip_path, remove_files

_NO_CHAT = "Conversazione non trovata."
_ARCHIVED = "La conversazione è archiviata."
_OFF = "I messaggi vocali sono disattivati nelle impostazioni."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."
_ALREADY_SENT = "Questo messaggio è già stato inviato come testo."
_DELETED = "Il vocale è stato eliminato."


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class SentNote:
    """A voice note with what answers it: `reply` is the message that will, or did, and `job` the job that works on them
    now, the transcription first. Both are None once there is nothing to wait for."""

    message: Message
    reply: Message | None
    job: JobRef | None


@dataclass(frozen=True)
class _Sound:
    """A recording that is already in the media store, not yet named by a row."""

    clip_id: str
    path: str
    data: bytes
    recording: Recording


class VoiceMessageService:
    """Writes the voice notes of `engine`, whose sounds live in `media`, and queues their jobs on `queue`. `clock`
    returns the aware current time; tests pass a fake one."""

    def __init__(
        self,
        engine: Engine,
        media: MediaStore,
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._media = media
        self._clock = clock
        self._queue = queue or JobQueue(clock=clock)

    def send(self, conversation_id: str, data: bytes, *, client_message_id: str) -> SentNote:
        """Saves the WAV `data` as a voice note of the user and queues its transcription and its reply. Blocks.

        Sending the same `client_message_id` to the conversation again returns the note as it is now and writes nothing.
        Raises NotFoundError for a missing or deleted conversation and for the id of a note that was deleted since,
        ConflictError for an archived one, while voice messages are off, when the queue is full and for the id of a
        written message, and the errors of lyrveil.media.wav.read_recording. In all these cases nothing is saved.
        """

        def check(connection: Connection) -> SentNote | None:
            earlier = _earlier(connection, conversation_id, client_message_id)
            if earlier is None:
                _open_chat(connection, conversation_id)
            return earlier

        earlier = read(self._engine, check)
        if earlier is not None:
            return earlier
        recording = read_recording(data)
        moment = self._clock()
        clip_id = new_id()
        sound = _Sound(clip_id, clip_path(clip_id, moment), data, recording)

        def save(connection: Connection) -> SentNote:
            # Asked again under the write lock: the same upload can arrive twice at once.
            stored = _earlier(connection, conversation_id, client_message_id)
            if stored is not None:
                return stored
            conversation = _open_chat(connection, conversation_id)
            return self._save(connection, conversation, sound, client_message_id, to_utc_text(moment))

        self._media.save(sound.path, data)
        kept = False
        try:
            sent = write(self._engine, save)
            kept = sent.message.voice is not None and sent.message.voice.id == clip_id
            return sent
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None
        finally:
            if not kept:
                remove_files(self._media, [sound.path])

    def _save(
        self, connection: Connection, conversation: Conversation, sound: _Sound, client_message_id: str, now: str
    ) -> SentNote:
        """Adds the note, its clip, its reply and their jobs."""
        seq, joined = take_place(connection, conversation.id, now)
        note = insert_with_variant(
            connection,
            conversation.id,
            Author.USER,
            MessageStatus.QUEUED,
            "",
            VariantSource.USER,
            VariantStatus.STREAMING,
            now,
            client_message_id=client_message_id,
            seq=seq,
        )
        assert note.active_variant_id is not None
        clip = NewRecording(
            id=sound.clip_id,
            message_id=note.id,
            variant_id=note.active_variant_id,
            conversation_id=conversation.id,
            character_id=conversation.character_id,
            file_path=sound.path,
            byte_size=len(sound.data),
            sha256=hashlib.sha256(sound.data).hexdigest(),
            duration_ms=sound.recording.duration_ms,
            waveform=sound.recording.waveform,
        )
        voice_repository.insert_recording(connection, clip, now)
        self._queue_transcription(connection, conversation, note.id, sound.clip_id)
        reply = joined or insert_reply(connection, conversation.id, now)
        self._queue_reply(connection, conversation, note.id, reply)
        return _sent(connection, note.id, reply.id)

    def _queue_transcription(
        self, connection: Connection, conversation: Conversation, note_id: str, clip_id: str
    ) -> None:
        job = self._queue.enqueue(
            connection,
            JobKind.VOICE_TRANSCRIPTION,
            {"message_id": note_id, "clip_id": clip_id},
            conversation_id=conversation.id,
            character_id=conversation.character_id,
            message_id=note_id,
        )
        voice_repository.set_job(connection, clip_id, job.id)

    def _queue_reply(self, connection: Connection, conversation: Conversation, note_id: str, reply: Message) -> Job:
        """Queues the job of `reply`, or returns the one it has when the note joined a reply (ADR 0100)."""
        assert reply.active_variant_id is not None
        return self._queue.enqueue(
            connection,
            JobKind.CHAT_REPLY,
            {
                "user_message_id": note_id,
                "reply_message_id": reply.id,
                "variant_id": reply.active_variant_id,
                "intent": "auto",
            },
            conversation_id=conversation.id,
            character_id=conversation.character_id,
            message_id=reply.id,
            idempotency_key=f"chat_reply:{reply.id}",
        )


def photo_key(note_id: str) -> str:
    """Returns the idempotency key of the photo that the note asked for, which also finds that photo again."""
    return f"image_request:{note_id}"


def _open_chat(connection: Connection, conversation_id: str) -> Conversation:
    """Returns the conversation, which takes a voice note now. Raises NotFoundError for a missing or deleted one, and
    ConflictError for an archived one and while voice messages are off."""
    conversation = conversation_repository.get(connection, conversation_id)
    if conversation is None or conversation.status is ConversationStatus.DELETED:
        raise NotFoundError(_NO_CHAT)
    if conversation.status is not ConversationStatus.ACTIVE:
        raise ConflictError(_ARCHIVED)
    if not settings_repository.get_flag(connection, settings_repository.VOICE_ENABLED, VOICE_ENABLED_DEFAULT):
        raise ConflictError(_OFF)
    return conversation


def _earlier(connection: Connection, conversation_id: str, client_message_id: str) -> SentNote | None:
    """Returns the note that an earlier send of `client_message_id` saved, as it is now, or None. Raises ConflictError
    when that send was a written message, and NotFoundError when the note was deleted since."""
    note = repository.find_by_client_id(connection, conversation_id, client_message_id)
    if note is None:
        return None
    if not voice_repository.is_note(connection, note.id):
        raise ConflictError(_ALREADY_SENT)
    if note.deleted_at is not None:
        raise NotFoundError(_DELETED)
    answer = repository.message_of_job(connection, photo_key(note.id))
    if answer is None:
        answer = repository.next_character_message(connection, conversation_id, note.seq)
    return _sent(connection, note.id, None if answer is None or answer.deleted_at is not None else answer.id)


def _sent(connection: Connection, note_id: str, reply_id: str | None) -> SentNote:
    note = repository.get_message(connection, note_id)
    assert note is not None
    reply = None if reply_id is None else repository.get_message(connection, reply_id)
    job_id = note.job_id or (None if reply is None else reply.job_id)
    return SentNote(message=note, reply=reply, job=None if job_id is None else _job_ref(connection, job_id))


def _job_ref(connection: Connection, job_id: str) -> JobRef | None:
    job = JobQueue().get(connection, job_id)
    if job is None:
        return None
    position = repository.queue_position(connection, job_id)
    return JobRef(id=job.id, kind=job.kind.value, status=job.status.value, queue_position=position)
