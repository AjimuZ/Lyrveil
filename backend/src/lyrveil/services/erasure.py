"""Erasure: what a definitive deletion does after its commit, so that nothing it deleted stays on the PC (ADR 0063).

A purge of a conversation or of a character deletes its rows in one transaction; SQLite then zeroes the freed pages,
because every connection sets `secure_delete` (lyrveil.persistence.database). After the commit, `finish`:

1. removes the image, asset and voice files whose rows the purge deleted;
2. rewrites the full-text indexes (FTS5 keeps the words of a deleted row in its index until a merge) and truncates the
   write-ahead log, whose frames still hold the pages as they were before the purge;
3. writes the erasure mark in the volume's backup folder (write_erasure_mark), so the daily backup writes
   a new backup at the next idle moment and then deletes the older ones, and start.cmd and stop.cmd delete the copies
   in the Windows backup folder written before the deletion.

The purge has committed by then, so `finish` never raises: what fails is logged, never with a path or a text.
"""

from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from lyrveil.jobs.scheduler import write
from lyrveil.logs import get_logger
from lyrveil.media.store import MediaPathError, MediaStore
from lyrveil.persistence.erasure import checkpoint, optimize_search
from lyrveil.services.backup_archive import write_erasure_mark

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


class Erasure:
    """Finishes the definitive deletions on `engine`: the files of `media`, the database and the erasure mark in
    `backups`, the volume's backup folder. Without `media` no file is removed and without `backups` no mark is written;
    tests leave them out."""

    def __init__(
        self,
        engine: Engine,
        media: MediaStore | None,
        backups: Path | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._media = media
        self._backups = backups
        self._clock = clock

    def check(self, paths: Sequence[str]) -> None:
        """Raises MediaPathError when a path the purge will remove leaves the media root. Call it inside the purge's
        transaction, so such a path rolls the purge back."""
        if self._media is not None:
            for path in paths:
                self._media.resolve(path)

    def finish(self, paths: Sequence[str]) -> None:
        """Removes the files at `paths`, scrubs the database and writes the erasure mark. Call it after the purge has
        committed. A file that is already gone is no error; every failure is logged and the next steps still run."""
        failed = 0
        if self._media is not None:
            for path in paths:
                try:
                    self._media.delete(path)
                except (MediaPathError, OSError):
                    failed += 1
        if failed:
            logger.warning("erasure_files_not_removed", file_count=failed)
        try:
            write(self._engine, optimize_search)
            if not checkpoint(self._engine):
                logger.warning("erasure_checkpoint_busy")
        except SQLAlchemyError:
            logger.warning("erasure_scrub_failed", exc_info=True)
        if self._backups is not None:
            try:
                write_erasure_mark(self._backups, self._clock())
            except OSError:
                logger.warning("erasure_mark_not_written", exc_info=True)
        logger.info("erasure_finished", file_count=len(paths) - failed)
