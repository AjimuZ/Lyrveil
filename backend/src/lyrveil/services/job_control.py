"""JobControlService: the user's cancellation of a job (docs/gpu-orchestration.md, Cancellation).

A queued job is cancelled at once, in the same transaction as the removal of its placeholder. A running job in a stage
that keeps a model at work gets a cancellation request: the scheduler stops it, aborts the runtime's work and ends it
`cancelled` (lyrveil.jobs.scheduler). Any other running stage, such as an image's `persist`, is about to
finish and is not cancelled. No message text is ever logged.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo

from sqlalchemy import Connection, Engine

from lyrveil.domain.errors import ConflictError, NotFoundError
from lyrveil.jobs.policy import JobKind, JobStatus, policy_for
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import write
from lyrveil.logs import get_logger
from lyrveil.media.store import MediaStore
from lyrveil.ports.events import Announcement
from lyrveil.services.invalidation import InvalidationService
from lyrveil.services.shown_jobs import remove_placeholder
from lyrveil.services.voice_notes import note_cancelled
from lyrveil.services.voice_synthesis import sound_cancelled

_NO_JOB = "Operazione non trovata."
_ENDED = "L'operazione è già terminata."
_FINISHING = "L'operazione sta finendo e non si può più annullare."

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class Cancellation:
    """The result of a cancellation: the job after it (`cancelled`, or still `running` with `cancel_requested_at`
    set), and the events to publish now that it is committed, in order."""

    job: Job
    events: tuple[Announcement, ...] = ()


class JobControlService:
    """Cancels jobs of `engine`. `media` holds the staged file of an image, removed with its cancelled job. `clock`
    returns the aware current time and `zone` is the deployment time zone, which the invalidation of a restored
    regeneration needs."""

    def __init__(
        self,
        engine: Engine,
        media: MediaStore | None = None,
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
        zone: tzinfo = UTC,
    ) -> None:
        self._engine = engine
        self._media = media
        self._clock = clock
        self._queue = queue or JobQueue(clock=clock)
        self._invalidation = InvalidationService(self._queue, zone)

    def cancel(self, job_id: str) -> Cancellation:
        """Cancels the job, in one transaction, and returns what changed.

        A queued job ends `cancelled` at once with JOB_CANCELLED and its placeholder is removed (remove_placeholder);
        an image's staged file is deleted after the commit. A voice note whose transcription is stopped stays, `failed`
        with its sound (lyrveil.services.voice_notes), and so does the text of a message whose sound is stopped
        (lyrveil.services.voice_synthesis). A running job whose stage keeps a model at work
        (KindPolicy.stoppable) keeps running with its cancellation recorded: its worker, which the caller must wake,
        stops it. A repeated request for it changes nothing. Raises NotFoundError for an unknown job, and ConflictError
        for a job that already ended or runs a stage without a model, which finishes on its own in a moment.
        """
        moment = self._clock()

        def work(connection: Connection) -> Cancellation:
            job = self._queue.get(connection, job_id)
            if job is None:
                raise NotFoundError(_NO_JOB)
            if job.status is JobStatus.QUEUED:
                cancelled = self._queue.cancel_queued(connection, job_id)
                assert cancelled is not None
                if cancelled.kind is JobKind.VOICE_TRANSCRIPTION:
                    return Cancellation(cancelled, tuple(note_cancelled(connection, self._queue, cancelled, moment)))
                if cancelled.kind is JobKind.VOICE_SYNTHESIS:
                    return Cancellation(cancelled, tuple(sound_cancelled(connection, cancelled, moment)))
                removed = remove_placeholder(connection, cancelled, moment, self._invalidation)
                return Cancellation(cancelled, tuple(removed))
            if job.status is JobStatus.RUNNING:
                if not policy_for(job.kind).stoppable(job.stage):
                    raise ConflictError(_FINISHING)
                requested = self._queue.request_cancel(connection, job_id)
                assert requested is not None
                return Cancellation(requested)
            raise ConflictError(_ENDED)

        result = write(self._engine, work)
        cancelled_image = result.job.status is JobStatus.CANCELLED and result.job.kind is JobKind.IMAGE_REQUEST
        if cancelled_image and self._media is not None:
            try:
                self._media.discard_staged(result.job.id)
            except OSError:
                # Only wasted space: no stage reads the file of a cancelled job.
                logger.warning("job_staged_file_not_removed", job_id=result.job.id)
        logger.info("job_cancel_requested", job_id=result.job.id, state=result.job.status.value)
        return result
