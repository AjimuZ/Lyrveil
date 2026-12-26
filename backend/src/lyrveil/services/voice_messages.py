"""VoiceMessageService: takes the voice notes that the user sends (ADR 0094).

A note is saved before anything listens to it: its sound first, then in one transaction the message without a text, its
reply and the two jobs. It enters the chat as a written message does (lyrveil.services.rounds.take_place), and its
reply waits for the transcript that VoiceTranscriptionService writes.

A note that got no transcript is sent again, transcribed once more or with a text that the user types. It then takes a
new place at the end of the chat: replies, memories and summaries have already passed the old one.
"""

import hashlib
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import Connection, Engine

from lyrveil.domain.conversations import Conversation, ConversationStatus
from lyrveil.domain.errors import ConflictError, NotFoundError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import Author, JobRef, Message, MessageStatus, VariantSource, VariantStatus
from lyrveil.domain.voice import VoiceStatus
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.media.store import MediaStore
from lyrveil.media.wav import Recording, read_recording
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.voice import NewRecording, StoredClip
from lyrveil.services.app_settings import VOICE_ENABLED_DEFAULT
from lyrveil.services.images import ImageService, asks_for_photo, check_photo_request
from lyrveil.services.messages import check_text
from lyrveil.services.rounds import Place, add_replies, insert_with_variant, take_place, who_sends_photo
from lyrveil.services.shown_jobs import job_ref
from lyrveil.services.voice_clips import clip_path, remove_files
from lyrveil.services.voice_notes import write_transcript

_NO_CHAT = "Conversazione non trovata."
_ARCHIVED = "La conversazione è archiviata."
_OFF = "I messaggi vocali sono disattivati nelle impostazioni."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."
_ALREADY_SENT = "Questo messaggio è già stato inviato come testo."
_DELETED = "Il vocale è stato eliminato."
_NO_MESSAGE = "Messaggio non trovato."
_NOT_A_NOTE = "Questo messaggio non è un vocale."
_HAS_TEXT = "Il vocale ha già il suo testo. Per correggerlo, modifica il messaggio."
_BUSY = "Il vocale è ancora in trascrizione."


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class SentNote:
    """A voice note with what answers it: `reply` is the message that will, or did, and `job` the job that works on them
    now, the transcription first. Both are None once there is nothing to wait for. `others` holds the replies of a group
    that follow `reply`, each with its own job (ADR 0090)."""

    message: Message
    reply: Message | None
    job: JobRef | None
    others: tuple[Message, ...] = ()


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
        self._images = ImageService(engine, media, self._queue, clock)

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
            sent = self._write(save)
            kept = sent.message.voice is not None and sent.message.voice.id == clip_id
            return sent
        finally:
            if not kept:
                remove_files(self._media, [sound.path])

    def transcribe_again(self, message_id: str) -> SentNote:
        """Queues one more transcription of a note that got no text, at the end of the chat, with the replies that wait
        for it. A note that is being transcribed is returned as it is, so a repeated request makes one job.

        Raises NotFoundError for a missing or deleted message, and ConflictError for a message that is not a voice note
        or has its text, an archived chat, a full queue and while voice messages are off; nothing changes then.
        """
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> SentNote:
            note, clip = _note_without_text(connection, message_id)
            conversation = _open_chat(connection, note.conversation_id)
            if note.job_id is not None:
                return _answered(connection, note)
            place = take_place(connection, conversation, "", now)
            repository.update_variant(connection, clip.variant_id, status=VariantStatus.STREAMING.value)
            moved = MessageStatus.QUEUED.value
            repository.update_message(connection, note.id, seq=place.seq, created_at=now, status=moved)
            voice_repository.set_state(connection, clip.id, VoiceStatus.QUEUED, now)
            self._queue_transcription(connection, conversation, note.id, clip.id)
            return self._answer(connection, note.id, place, conversation.id, now)

        return self._write(work)

    def write_text(self, message_id: str, content: str) -> SentNote:
        """Gives `content`, which the user typed, to a note that got no transcript, sends it at the end of the chat and
        queues its answer: a photo when the text asks for one (asks_for_photo), a reply otherwise. A photo that the
        character offers is answered as by a written message (ImageService.queue_dictated). The message counts as
        edited: its text is not what the computer heard.

        Raises the errors of lyrveil.services.messages.check_text, ContentPolicyBlockedError for a request of a photo
        that the safeguards refuse, NotFoundError and ConflictError as `transcribe_again`, and ConflictError while the
        note is being transcribed. In all these cases nothing changes. It works also while voice messages are off.
        """
        check_text(content)
        failed, _ = read(self._engine, lambda connection: _note_without_text(connection, message_id))
        moment = self._clock()
        photo = asks_for_photo(self._engine, failed.conversation_id, content, moment)
        if photo:
            check_photo_request(content)
        now = to_utc_text(moment)

        def work(connection: Connection) -> SentNote:
            note, clip = _note_without_text(connection, message_id)
            conversation = _open_chat(connection, note.conversation_id, needs_voice=False)
            if note.job_id is not None:
                raise ConflictError(_BUSY)
            sender = who_sends_photo(connection, conversation, content) if photo else None
            if sender is not None:
                # As for a written request: a photo never joins the reply that waits.
                place = Place(repository.take_seq(connection, conversation.id, now), (), ())
            else:
                place = take_place(connection, conversation, content, now)
            repository.update_message(connection, note.id, seq=place.seq, created_at=now, edited_at=now)
            write_transcript(connection, clip, content, now)
            if sender is not None:
                key = photo_key(note.id)
                sent = self._images.queue_dictated(connection, conversation, content, key=key, sender=sender)
                return _sent(connection, note.id, [sent.reply])
            return self._answer(connection, note.id, place, conversation.id, now)

        return self._write(work)

    def _write(self, work: Callable[[Connection], SentNote]) -> SentNote:
        """Runs `work` in one write transaction, undone when the queue is full, which raises ConflictError."""
        try:
            return write(self._engine, work)
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None

    def _save(
        self, connection: Connection, conversation: Conversation, sound: _Sound, client_message_id: str, now: str
    ) -> SentNote:
        """Adds the note, its clip, its replies and their jobs."""
        # Nobody knows yet whom the note calls, so in a group it calls everybody. Its transcript lets the others go.
        place = take_place(connection, conversation, "", now)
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
            seq=place.seq,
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
        return self._answer(connection, note.id, place, conversation.id, now)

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

    def _answer(self, connection: Connection, note_id: str, place: Place, conversation_id: str, now: str) -> SentNote:
        """Adds the replies that the note at `place` needs, queues their jobs and returns the note with them."""
        replies = add_replies(connection, conversation_id, place, now)
        for reply in replies:
            self._queue_reply(connection, note_id, reply)
        return _sent(connection, note_id, replies)

    def _queue_reply(self, connection: Connection, note_id: str, reply: Message) -> Job:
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
            conversation_id=reply.conversation_id,
            character_id=reply.character_id,
            message_id=reply.id,
            idempotency_key=f"chat_reply:{reply.id}",
        )


def photo_key(note_id: str) -> str:
    """Returns the idempotency key of the photo that the note asked for, which also finds that photo again."""
    return f"image_request:{note_id}"


def _open_chat(connection: Connection, conversation_id: str, *, needs_voice: bool = True) -> Conversation:
    """Returns the conversation, which takes a voice note now. Raises NotFoundError for a missing or deleted one, and
    ConflictError for an archived one and, with `needs_voice`, while voice messages are off."""
    conversation = conversation_repository.get(connection, conversation_id)
    if conversation is None or conversation.status is ConversationStatus.DELETED:
        raise NotFoundError(_NO_CHAT)
    if conversation.status is not ConversationStatus.ACTIVE:
        raise ConflictError(_ARCHIVED)
    enabled = settings_repository.get_flag(connection, settings_repository.VOICE_ENABLED, VOICE_ENABLED_DEFAULT)
    if needs_voice and not enabled:
        raise ConflictError(_OFF)
    return conversation


def _note_without_text(connection: Connection, message_id: str) -> tuple[Message, StoredClip]:
    """Returns the voice note with its recording. Raises NotFoundError for a missing or deleted message, and
    ConflictError for one that is not a voice note, or whose text is there."""
    note = repository.get_message(connection, message_id)
    if note is None or note.deleted_at is not None:
        raise NotFoundError(_NO_MESSAGE)
    clip = voice_repository.recording_of(connection, message_id)
    if clip is None:
        raise ConflictError(_NOT_A_NOTE)
    if clip.status is VoiceStatus.READY:
        raise ConflictError(_HAS_TEXT)
    return note, clip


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
    return _answered(connection, note)


def _answered(connection: Connection, note: Message) -> SentNote:
    """Returns the note as it is now, with what answers it: its photo, or its replies. Nothing answers a failed note:
    the message after it is about something else."""
    if note.status is MessageStatus.FAILED:
        return _sent(connection, note.id, [])
    photo = repository.message_of_job(connection, photo_key(note.id))
    answers = repository.replies_to(connection, note.conversation_id, note.seq) if photo is None else [photo]
    return _sent(connection, note.id, [answer for answer in answers if answer.deleted_at is None])


def _sent(connection: Connection, note_id: str, answers: Sequence[Message]) -> SentNote:
    """Returns the note and the `answers` as they are now, after the jobs of this send were queued."""
    note, *replies = [_reload(connection, message_id) for message_id in (note_id, *(answer.id for answer in answers))]
    reply = replies[0] if replies else None
    job_id = note.job_id or (None if reply is None else reply.job_id)
    job = None if job_id is None else job_ref(connection, job_id)
    return SentNote(message=note, reply=reply, job=job, others=tuple(replies[1:]))


def _reload(connection: Connection, message_id: str) -> Message:
    message = repository.get_message(connection, message_id)
    assert message is not None
    return message
