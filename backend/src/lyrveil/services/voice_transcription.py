"""VoiceTranscriptionService: the handler of `voice_transcription`, which writes the text of a voice note (ADR 0094).

It runs in the lane of the speech, beside the GPU work and without a lease. With its text a note is a message like the
others, and the reply that waited for it becomes eligible as soon as the job ends. A note that cannot get a text ends
`failed` and keeps its sound. No recording and no transcript is ever logged.
"""

import hashlib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

import anyio
from anyio import to_thread
from sqlalchemy import Connection, Engine

from lyrveil.domain.conversations import ConversationStatus
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import MAX_MESSAGE_CHARS, Message, message_document
from lyrveil.domain.voice import AUDIO_UNREADABLE, TRANSCRIPT_EMPTY
from lyrveil.jobs.handlers import INTERNAL, JobDone, JobFailedError, JobOutcome, RunContext, StopReason
from lyrveil.jobs.queue import JOB_CANCELLED, Job, JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.media.store import MediaPathError, MediaStore
from lyrveil.memory.text import language_code
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence.voice import StoredClip
from lyrveil.ports.events import MESSAGE_UPDATED, Announcement, EventPublisher
from lyrveil.ports.speech_runtime import (
    SpeechFailedError,
    SpeechLanguage,
    SpeechRefusedError,
    SpeechRuntime,
    SpeechRuntimeError,
    SpeechUnavailableError,
)
from lyrveil.services.images import ImageService, asks_for_photo, check_photo_request
from lyrveil.services.rounds import photo_key, who_sends_photo_of
from lyrveil.services.voice_notes import (
    drop_replies,
    fail_note,
    note_cancelled,
    waiting_for,
    waiting_replies,
    write_transcript,
)

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class _Heard:
    """What a note becomes: its text, whether the text lacks some of the recording, and whether it asks for a photo."""

    text: str
    truncated: bool
    photo: bool


def worth_a_retry(error: SpeechRuntimeError) -> bool:
    """Tells whether the same call can end better in some seconds: the service was not there, or its engine failed. A
    missing model, a refused recording and a run that took all its time would only fail again."""
    if isinstance(error, SpeechRefusedError):
        return False
    return isinstance(error, SpeechUnavailableError | SpeechFailedError)


class VoiceTranscriptionService:
    """Runs one transcription per call, as the JobHandler of `voice_transcription` (lyrveil.jobs.handlers).

    `runtime` listens, `media` holds the recordings and `images` queues the photo that a note asks for. `events`
    receives each event after the change it announces was committed. The state a run leaves:

    - transcribed: the note `complete` with its text, its clip `ready`, then `message.updated`. When the text asks for
      a photo (asks_for_photo), as a written message would, the photo's placeholder comes after what is in the chat,
      and the reply that waited for this note alone goes. In a group whose members the text names, the replies of the
      others go in the same way (ADR 0090);
    - failed with a retry coming: the note as it was, still `queued`;
    - failed for good, or stopped by the user: the note and its clip `failed` with the code, the sound kept, and the
      replies as in lyrveil.services.voice_notes.drop_replies;
    - cut by a shutdown: nothing. The next start queues the job again, or fails the note (recover_notes).
    """

    def __init__(
        self,
        engine: Engine,
        runtime: SpeechRuntime,
        media: MediaStore,
        events: EventPublisher,
        queue: JobQueue,
        images: ImageService,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._media = media
        self._events = events
        self._queue = queue
        self._images = images
        self._clock = clock

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Writes the transcript of the job's note and returns JobDone. A note that waits for this job no more, because
        an earlier run wrote its text, or it was deleted or sent again, is done at once with `skipped`.

        Raises JobFailedError after storing the failure, or before a retry, when it stores nothing."""
        try:
            opened = await to_thread.run_sync(self._open, job)
            if opened is None:
                return JobDone({"skipped": True})
            clip, language = opened
            heard = await self._listen(job, clip, language)
        except anyio.get_cancelled_exc_class():
            if context.stop.reason is StopReason.CANCELLED:
                # Before the job ends: a reply that started in between would answer an older message a second time.
                await self._fail(job, JOB_CANCELLED)
            raise
        except JobFailedError as error:
            if not error.retryable:
                await self._fail(job, error.code)
            raise
        except Exception:
            await self._fail(job, INTERNAL)
            raise
        # The text is there, so a stop that comes now is too late, as for a finished reply (ADR 0091).
        with anyio.CancelScope(shield=True):
            events = await to_thread.run_sync(self._store, job, heard)
            self._publish(events)
        if not events:
            return JobDone({"skipped": True})
        logger.info(
            "voice_transcribed",
            job_id=job.id,
            conversation_id=clip.conversation_id,
            transcript_chars=len(heard.text),
            truncated_count=int(heard.truncated),
        )
        return JobDone({"message_id": clip.message_id})

    async def cancelled(self, job: Job) -> None:
        """Ends the note of a job that ended `cancelled` with nothing stored (CancellingHandler): a run that failed with
        a retry coming just as the user stopped it, or a job that a restart left with a stop pending."""

        def work(connection: Connection) -> list[Announcement]:
            return note_cancelled(connection, self._queue, job, self._clock())

        self._publish(await to_thread.run_sync(write, self._engine, work))

    def _open(self, job: Job) -> tuple[StoredClip, SpeechLanguage] | None:
        """Returns the recording that waits for `job` with the language of its chat, or None when none does."""

        def load(connection: Connection) -> tuple[StoredClip, SpeechLanguage] | None:
            clip = waiting_for(connection, job)
            if clip is None:
                return None
            conversation = conversation_repository.get(connection, clip.conversation_id)
            assert conversation is not None, "a note's conversation cannot be removed while the note exists"
            # The model of ADR 0092 is asked for one of the two languages of the application.
            return clip, "en" if language_code(conversation.effective_language) == "en" else "it"

        return read(self._engine, load)

    async def _listen(self, job: Job, clip: StoredClip, language: SpeechLanguage) -> _Heard:
        """Returns what the recording says. Raises JobFailedError, retryable while another run can help."""
        recording = await to_thread.run_sync(self._recording, clip)
        if recording is None:
            raise JobFailedError(AUDIO_UNREADABLE, retryable=False)
        try:
            transcript = await self._runtime.transcribe(recording, language)
        except SpeechRuntimeError as error:
            again = worth_a_retry(error) and job.attempt < job.max_attempts
            raise JobFailedError(error.code, retryable=again) from error
        text = transcript.text.strip()
        # A model writes a lone "." or "..." for a noise, which is no message to answer.
        if not any(character.isalnum() for character in text):
            raise JobFailedError(TRANSCRIPT_EMPTY, retryable=False)
        cut = text[:MAX_MESSAGE_CHARS].rstrip()
        photo = await to_thread.run_sync(asks_for_photo, self._engine, clip.conversation_id, cut, self._clock())
        if photo:
            try:
                check_photo_request(cut)
            except ContentPolicyBlockedError as error:
                raise JobFailedError(error.code, retryable=False) from None
        return _Heard(cut, truncated=transcript.truncated or len(cut) < len(text), photo=photo)

    def _recording(self, clip: StoredClip) -> bytes | None:
        """Returns the sound as it was sent, or None when its file is gone, damaged or outside the media root."""
        if clip.file_path is None:
            return None
        try:
            data = self._media.read(clip.file_path)
        except (MediaPathError, OSError):
            logger.warning("voice_file_unreadable", exc_info=True)
            return None
        return data if hashlib.sha256(data).hexdigest() == clip.sha256 else None

    def _store(self, job: Job, heard: _Heard) -> list[Announcement]:
        """Writes the text and the photo it asks for, and removes the replies it does not ask for, in one transaction.
        A note that was deleted meanwhile changes nothing."""

        def work(connection: Connection) -> list[Announcement]:
            clip = waiting_for(connection, job)
            if clip is None:
                return []
            now = to_utc_text(self._clock())
            note = write_transcript(connection, clip, heard.text, now, truncated=heard.truncated)
            events: list[Announcement] = [(MESSAGE_UPDATED, {"message": message_document(note)})]
            if heard.photo:
                events += self._photo(connection, note, now)
            return events + drop_replies(connection, self._queue, note, now)

        return write(self._engine, work)

    def _photo(self, connection: Connection, note: Message, now: str) -> list[Announcement]:
        """Queues the photo that `note` asks for in place of its written replies; in a group one member sends it
        (who_sends_photo_of), and a photo that the character offers is answered as by a written message
        (ImageService.queue_dictated). Nothing is drawn when the user stopped the replies or archived the chat, and with
        a full queue the written ones answer instead."""
        conversation = conversation_repository.get(connection, note.conversation_id)
        if (
            conversation is None
            or conversation.status is not ConversationStatus.ACTIVE
            or not self._queue.has_room(connection)
        ):
            return []
        sender = who_sends_photo_of(conversation, note.content, waiting_replies(connection, note))
        if sender is None:
            return []
        sent = self._images.queue_dictated(
            connection, conversation, note.content, key=photo_key(note.id), sender=sender
        )
        # The replies go once the photo is there: its job says that this note, now and later, calls nobody.
        events = drop_replies(connection, self._queue, note, now)
        return [*events, (MESSAGE_UPDATED, {"message": message_document(sent.reply)})]

    async def _fail(self, job: Job, code: str) -> None:
        """Stores that the note has no transcript, also while the run is being stopped, and announces it."""

        def work(connection: Connection) -> list[Announcement]:
            clip = waiting_for(connection, job)
            if clip is None:
                return []
            return fail_note(connection, self._queue, clip, code, to_utc_text(self._clock()))

        with anyio.CancelScope(shield=True):
            self._publish(await to_thread.run_sync(write, self._engine, work))

    def _publish(self, events: list[Announcement]) -> None:
        for event_type, data in events:
            self._events.publish(event_type, data)
