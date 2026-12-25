"""VoiceSynthesisService: the handler of `voice_synthesis`, which gives a character's message its sound (ADR 0095).

It runs in the lane of the speech, after every transcription that waits. The text of the message is already stored and
shown, and nothing here changes it: a sound that cannot be made only leaves its clip `failed`, with the reason. No text
to speak and no sound is ever logged.
"""

import hashlib
from collections.abc import Callable
from datetime import UTC, datetime

import anyio
from anyio import to_thread
from sqlalchemy import Connection, Engine

from lyrveil.domain.errors import UnsupportedMediaError, ValidationFailedError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import message_document
from lyrveil.domain.voice import VoiceSource, VoiceStatus
from lyrveil.jobs.handlers import INTERNAL, JobDone, JobFailedError, JobOutcome, RunContext, StopReason
from lyrveil.jobs.queue import JOB_CANCELLED, JOB_INTERRUPTED, Job, JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.media.store import MediaStore
from lyrveil.media.wav import read_speech
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence import voice as repository
from lyrveil.persistence.voice import Sound, StoredClip
from lyrveil.ports.events import MESSAGE_UPDATED, Announcement, EventPublisher
from lyrveil.ports.speech_runtime import SpeakRequest, SpeechFailedError, SpeechRuntime, SpeechRuntimeError
from lyrveil.services.voice_clips import clip_path, remove_files
from lyrveil.services.voice_transcription import worth_a_retry

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class VoiceSynthesisService:
    """Runs one synthesis per call, as the JobHandler of `voice_synthesis` (lyrveil.jobs.handlers).

    `runtime` speaks and `media` keeps the sounds. `events` receives each event after the change it announces was
    committed. The state a run leaves:

    - spoken: the file saved, then its clip `ready`, then `message.updated`;
    - failed with a retry coming: the clip as it was, still `queued`;
    - failed for good, or stopped by the user: the clip `failed` with the code, then `message.updated`;
    - cut by a shutdown: nothing. The next start queues the job again, or fails the clip (recover_sounds).
    """

    def __init__(
        self,
        engine: Engine,
        runtime: SpeechRuntime,
        media: MediaStore,
        events: EventPublisher,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._media = media
        self._events = events
        self._clock = clock

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Makes the sound of the job's clip and returns JobDone. A clip that waits for this job no more, because its
        message was deleted or it was asked for again, is done at once with `skipped`.

        Raises JobFailedError after storing the failure, or before a retry, when it stores nothing."""
        try:
            opened = await to_thread.run_sync(self._open, job)
            if opened is None:
                return JobDone({"skipped": True})
            clip, request = opened
            data = await self._speak(job, request)
            # The sound is there, so a stop that comes now is too late, as for a finished reply (ADR 0091).
            with anyio.CancelScope(shield=True):
                sound = await to_thread.run_sync(self._save, clip, data)
                events = await to_thread.run_sync(self._store, job, sound)
        except anyio.get_cancelled_exc_class():
            if context.stop.reason is StopReason.CANCELLED:
                await self._fail(job, JOB_CANCELLED)
            raise
        except JobFailedError as error:
            if not error.retryable:
                await self._fail(job, error.code)
            raise
        except Exception:
            await self._fail(job, INTERNAL)
            raise
        if events is None:
            return JobDone({"skipped": True})
        self._publish(events)
        logger.info(
            "voice_synthesized",
            job_id=job.id,
            conversation_id=clip.conversation_id,
            spoken_chars=len(request.text),
            sound_ms=sound.duration_ms,
        )
        return JobDone({"message_id": clip.message_id})

    async def cancelled(self, job: Job) -> None:
        """Ends the clip of a job that ended `cancelled` with nothing stored (CancellingHandler): a run that failed with
        a retry coming just as the user stopped it, or a job that a restart left with a stop pending."""
        await self._fail(job, JOB_CANCELLED)

    def _open(self, job: Job) -> tuple[StoredClip, SpeakRequest] | None:
        """Returns the clip that waits for `job` with what the speech service is asked, or None when none does."""

        def load(connection: Connection) -> tuple[StoredClip, SpeakRequest] | None:
            clip = _waiting_for(connection, job)
            return None if clip is None else (clip, repository.speech_request(connection, clip.id))

        return read(self._engine, load)

    async def _speak(self, job: Job, request: SpeakRequest) -> bytes:
        """Returns the sound. Raises JobFailedError, retryable while another run can help."""
        try:
            return await self._runtime.speak(request)
        except SpeechRuntimeError as error:
            again = worth_a_retry(error) and job.attempt < job.max_attempts
            raise JobFailedError(error.code, retryable=again) from error

    def _save(self, clip: StoredClip, data: bytes) -> Sound:
        """Writes the file of the clip, before its row names it. Raises JobFailedError for bytes that are no sound."""
        try:
            read_back = read_speech(data)
        except (UnsupportedMediaError, ValidationFailedError) as error:
            raise JobFailedError(SpeechFailedError.code, retryable=False) from error
        path = clip_path(clip.id, self._clock())
        self._media.save(path, data)
        return Sound(
            file_path=path,
            byte_size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            duration_ms=read_back.duration_ms,
            waveform=read_back.waveform,
        )

    def _store(self, job: Job, sound: Sound) -> list[Announcement] | None:
        """Gives the clip its file and returns the events, or removes the file and returns None when the clip waits for
        it no more."""

        def work(connection: Connection) -> list[Announcement] | None:
            clip = _waiting_for(connection, job)
            if clip is None:
                return None
            repository.set_sound(connection, clip.id, sound, to_utc_text(self._clock()))
            return _shown(connection, clip)

        events: list[Announcement] | None = None
        try:
            events = write(self._engine, work)
            return events
        finally:
            if events is None:
                remove_files(self._media, [sound.file_path])

    async def _fail(self, job: Job, code: str) -> None:
        """Stores that the message has no sound, also while the run is being stopped, and announces it."""

        def work(connection: Connection) -> list[Announcement]:
            return _failed(connection, _waiting_for(connection, job), code, to_utc_text(self._clock()))

        with anyio.CancelScope(shield=True):
            self._publish(await to_thread.run_sync(write, self._engine, work))

    def _publish(self, events: list[Announcement]) -> None:
        for event_type, data in events:
            self._events.publish(event_type, data)


def sound_cancelled(connection: Connection, job: Job, now: datetime) -> list[Announcement]:
    """Ends the clip of a `voice_synthesis` job that the user stopped before it ran, in the caller's write transaction,
    and returns the events to publish after the commit. The message keeps its text."""
    return _failed(connection, _waiting_for(connection, job), JOB_CANCELLED, to_utc_text(now))


def recover_sounds(engine: Engine, queue: JobQueue) -> int:
    """Startup step 5 of docs/backend.md, the sounds: a clip that waits for a sound no job will make is marked `failed`
    with JOB_INTERRUPTED, so the chat offers to ask for it again. Returns how many there were. Must run after
    recover_interrupted_jobs, which queues again the jobs a restart cut, and before any worker."""

    def work(connection: Connection) -> int:
        now = to_utc_text(queue.now())
        lost = repository.lost_speech(connection)
        for clip in lost:
            repository.set_state(connection, clip.id, VoiceStatus.FAILED, now, error_code=JOB_INTERRUPTED)
        return len(lost)

    count = write(engine, work)
    if count:
        logger.info("voice_sounds_recovered", message_count=count)
    return count


def _waiting_for(connection: Connection, job: Job) -> StoredClip | None:
    """Returns the clip that waits for the sound of `job`, or None when it does not any more: its message was deleted,
    it has its sound, or it was replaced."""
    named = job.payload.get("clip_id")
    clip = repository.get(connection, named) if isinstance(named, str) else None
    if clip is None or clip.source is not VoiceSource.SYNTHESIZED:
        return None
    return clip if clip.status is VoiceStatus.QUEUED and clip.job_id == job.id else None


def _failed(connection: Connection, clip: StoredClip | None, code: str, now: str) -> list[Announcement]:
    if clip is None:
        return []
    repository.set_state(connection, clip.id, VoiceStatus.FAILED, now, error_code=code)
    return _shown(connection, clip)


def _shown(connection: Connection, clip: StoredClip) -> list[Announcement]:
    """Returns the event that shows the clip as it is now, none while the chat shows another version of the message."""
    message = message_repository.get_message(connection, clip.message_id)
    if message is None or message.deleted_at is not None or message.active_variant_id != clip.variant_id:
        return []
    return [(MESSAGE_UPDATED, {"message": message_document(message)})]
