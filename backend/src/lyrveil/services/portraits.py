"""PortraitService: the portrait of a character that is not saved yet, from the card in the form to the avatar of the
character (ADR 0109).

A portrait is an `image_request` job without a character. Its payload holds what the drawing needs of the card, the look
and the age, and its picture stays staged beside the job: it is in no gallery, export or backup, and the event stream
never announces it. ImageGenerationService draws it. Saving the character with it makes it the primary avatar, with the
same row a generated avatar has. A portrait that nobody saves is removed with its job, when the user discards it or
KEPT_FOR after it ended. No look or prompt is ever logged.
"""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

import anyio
from anyio import to_thread
from sqlalchemy import Connection, Engine

from lyrveil.domain.card import VisualProfile
from lyrveil.domain.card_tags import (
    DraftedLook,
    fields_to_translate,
    record_of_edited_draft,
    record_of_present_tags,
    with_drafted_tags,
)
from lyrveil.domain.characters import CharacterSummary
from lyrveil.domain.errors import ConflictError, NotFoundError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import JobRef
from lyrveil.images.portrait import PORTRAIT_ASPECT
from lyrveil.images.settings import ImageSettings
from lyrveil.jobs.policy import JobKind, JobStatus
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.media.images import thumbnail
from lyrveil.media.store import MediaStore
from lyrveil.persistence import assets as asset_repository
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import images as image_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence import portraits as repository
from lyrveil.services.card_rules import validate_card
from lyrveil.services.image_generation import (
    PORTRAIT_PURPOSE,
    STAGE_RENDER,
    image_location,
    is_portrait,
    random_seed,
    staged_image,
    store_image,
)
from lyrveil.services.images import DEFAULT_SCENES

# How long a portrait waits for its card to be saved, from the moment it ended.
KEPT_FOR = timedelta(hours=24)
_CLEANUP_INTERVAL_S = 3600.0
_NO_PORTRAIT = "Il ritratto non esiste più."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def portrait_look(job: Job) -> DraftedLook | None:
    """Returns the look that the portrait `job` draws, with the tags it wrote, or None when `job` is no unsaved
    portrait. A drawing that failed still has the tags of its translation."""
    if not is_portrait(job):
        return None
    visual, record = VisualProfile.model_validate(job.payload["visual"]), job.payload["tag_record"]
    return DraftedLook(
        visual,
        record_of_present_tags(visual) if record is None else record,
        before=VisualProfile.model_validate(job.payload["form_visual"]),
    )


class PortraitService:
    """Queues, reads, keeps and removes the portraits of `engine`, whose pictures are staged in `media`.

    `clock` returns the aware current time and `seed_source` a new seed; tests pass fakes.
    """

    def __init__(
        self,
        engine: Engine,
        media: MediaStore,
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
        seed_source: Callable[[], int] = random_seed,
    ) -> None:
        self._engine = engine
        self._media = media
        self._clock = clock
        self._queue = queue or JobQueue(clock=clock)
        self._seed_source = seed_source

    def start(self, raw_card: Mapping[str, Any], drafted: DraftedLook | None = None) -> JobRef:
        """Queues the drawing of `raw_card`, a card that is not saved, with a new seed, and returns its job. `drafted`
        is the look of the draft or of the earlier portrait that the card was edited from. The job starts with a
        translation when a text of the look waits for English tags, and otherwise goes straight to the drawing.

        Raises ValidationFailedError and ContentPolicyBlockedError for a card that no save would accept (validate_card),
        and ConflictError when the queue is full. Nothing is queued in any of these cases.
        """
        card = validate_card(raw_card)
        look = card.visual if drafted is None else with_drafted_tags(drafted, card.visual)
        record = None if drafted is None else record_of_edited_draft(drafted, look)
        payload: dict[str, Any] = {
            "purpose": PORTRAIT_PURPOSE,
            "request": DEFAULT_SCENES["avatar"],
            "aspect": PORTRAIT_ASPECT,
            "seed": self._seed_source(),
            "age": card.identity.age,
            "visual": look.model_dump(mode="json"),
            "tag_record": None if record is None else dict(record),
            "form_visual": card.visual.model_dump(mode="json"),
        }
        stage = None if fields_to_translate(look, record) else STAGE_RENDER

        def work(connection: Connection) -> JobRef:
            job = self._queue.enqueue(connection, JobKind.IMAGE_REQUEST, payload, stage=stage)
            return JobRef(
                id=job.id,
                kind=job.kind.value,
                status=job.status.value,
                queue_position=message_repository.queue_position(connection, job.id),
            )

        try:
            return write(self._engine, work)
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None

    def picture(self, job_id: str, *, small: bool = False) -> bytes:
        """Returns the PNG of a portrait that is drawn and not saved, or its WebP thumbnail when `small`. Raises
        NotFoundError for any other id."""
        job = read(self._engine, lambda connection: self._queue.get(connection, job_id))
        drawn = job is not None and is_portrait(job) and job.status is JobStatus.COMPLETED
        data = self._media.read_staged(job_id) if drawn else None
        if data is None:
            raise NotFoundError(_NO_PORTRAIT)
        return thumbnail(data) if small else data

    def keep(self, job_id: str, character_id: str) -> CharacterSummary | None:
        """Makes the portrait the avatar of `character_id`, a character just created from its card, and returns the
        character with it. The avatar is an image of the character like any other, with its seed, prompts and model.

        Returns None when the portrait is gone or cannot be stored: the character is saved either way, so a failure is
        logged and never raised. The row and the job change in one transaction, and a crash before its commit leaves the
        character without a picture and the portrait as it was.
        """
        try:
            return self._keep(job_id, character_id)
        except Exception:
            logger.error("portrait_not_kept", job_id=job_id, character_id=character_id, exc_info=True)
            return None

    def _keep(self, job_id: str, character_id: str) -> CharacterSummary | None:
        job = read(self._engine, lambda connection: self._queue.get(connection, job_id))
        if job is None or not is_portrait(job) or job.status is not JobStatus.COMPLETED:
            return None
        # Decoding takes most of the time, so it stays out of the transaction.
        encoded = staged_image(self._media, job)
        settings = ImageSettings(**job.payload["image_settings"])

        def work(connection: Connection) -> CharacterSummary | None:
            if not repository.give_to_character(connection, job_id, character_id):
                return None
            image = store_image(
                self._media,
                job,
                encoded,
                settings,
                character_id=character_id,
                purpose="avatar",
                moment=_ended(job),
            )
            image_repository.insert(connection, image)
            row = image_repository.find_by_job(connection, job_id)
            assert row is not None
            asset_repository.link_generated(connection, row)
            return character_repository.get(connection, character_id)

        character = write(self._engine, work)
        if character is not None:
            self._media.discard_staged(job_id)
            logger.info("portrait_kept", job_id=job_id, character_id=character_id)
        return character

    def discard(self, job_id: str) -> None:
        """Removes a portrait that is not saved, with its picture and its job. One that is being drawn is cancelled
        instead: the caller wakes the worker, which stops it, and `remove_expired` removes it later. Raises
        NotFoundError when no unsaved portrait has that id."""

        def work(connection: Connection) -> None:
            job = self._queue.get(connection, job_id)
            if job is None or not is_portrait(job):
                raise NotFoundError(_NO_PORTRAIT)
            if job.status is JobStatus.RUNNING:
                self._queue.request_cancel(connection, job_id)
            else:
                self._remove(connection, job)

        write(self._engine, work)

    def remove_expired(self) -> int:
        """Removes the portraits that ended more than KEPT_FOR ago and that no character took, and returns how many.
        Blocks: run it in a thread."""
        limit = to_utc_text(self._clock() - KEPT_FOR)

        def work(connection: Connection) -> int:
            expired = [self._queue.get(connection, job_id) for job_id in repository.ended_before(connection, limit)]
            for job in expired:
                assert job is not None
                self._remove(connection, job)
            return len(expired)

        removed = write(self._engine, work)
        if removed:
            logger.info("portraits_expired", portrait_count=removed)
        return removed

    async def run_forever(self) -> None:
        """Runs `remove_expired` at once, for what expired while the backend was off, and then every hour until
        cancelled. A failure is logged and the next pass tries again."""
        while True:
            try:
                await to_thread.run_sync(self.remove_expired)
            except Exception:
                logger.error("portrait_cleanup_failed", exc_info=True)
            await anyio.sleep(_CLEANUP_INTERVAL_S)

    def _remove(self, connection: Connection, job: Job) -> None:
        """Removes the files of an unsaved portrait and then its job, in the caller's write transaction: `keep` cannot
        run meanwhile, and a crash leaves a job whose files a later pass finds gone. A `keep` that was cut may have left
        files at the place of an avatar, so those go too."""
        self._media.discard_staged(job.id)
        if job.status is JobStatus.COMPLETED:
            _, file_path, thumb_path = image_location(job, _ended(job))
            self._media.delete(file_path)
            self._media.delete(thumb_path)
        repository.remove(connection, job.id)


def _ended(job: Job) -> datetime:
    """The time a portrait ended, which dates its picture: storing it twice writes the same files."""
    assert job.finished_at is not None, "a completed job has its end"
    return job.finished_at
