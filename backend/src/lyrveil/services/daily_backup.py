"""DailyBackup: writes one backup of the data volume a day at the backend's first idle moment, and keeps the newest 7.
After a definitive deletion (ADR 0063) it writes one more at the next idle moment and removes the older ones, which may
still hold what was deleted.

docs/operations.md (Backup and restore). BackupService writes the archive, the one of `lyrveil.cli backup`, so a daily
backup passes `restore-check` like any other. The database is copied with the SQLite backup API, which takes a single
consistent snapshot while the backend writes; a media file that changes during the copy fails the archive's own
check, and the backup is tried again at the next idle moment.
"""

import sqlite3
from collections.abc import Callable
from contextlib import suppress
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path

import anyio
from anyio import to_thread

from lyrveil.jobs.policy import JobStatus
from lyrveil.logs import get_logger
from lyrveil.services.backup_archive import (
    BACKUP_NAME,
    DATABASE_PATH,
    BackupError,
    backup_names,
    backup_stamp,
    backup_time,
    erasure_mark,
)
from lyrveil.services.backups import BackupRunningError, BackupService

# How often the backend looks for an idle moment. The database must also have had no committed write since the
# previous look, so idle means at least one interval without any write and without a running job.
CHECK_INTERVAL_S = 60.0
# After a failed backup, such as a full volume, the next attempt waits this long instead of one interval.
RETRY_AFTER_FAILURE = timedelta(hours=1)

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def backup_day(name: str, zone: tzinfo) -> date | None:
    """Returns the day, in zone, on which the backup called name was written, or None when name is not a backup."""
    if not BACKUP_NAME.match(name):
        return None
    return backup_time(name).astimezone(zone).date()


class DailyBackup:
    """Has `backups` write one backup per calendar day of `zone`, at the first idle moment.

    A day counts as done when backups/ holds a backup written on it, also one of `scripts\\lyrveil.cmd backup` or of
    the **Dati** page. Idle means: the database exists, no generation job is `running`, and `PRAGMA data_version` of a
    read-only connection is unchanged since the previous look, so no connection committed a write in between. The first
    look only records the baseline. Never raises from run_forever; failures are logged and retried after
    RETRY_AFTER_FAILURE.
    """

    def __init__(
        self,
        backups: BackupService,
        zone: tzinfo,
        *,
        clock: Callable[[], datetime] = _utc_now,
        check_interval_s: float = CHECK_INTERVAL_S,
    ) -> None:
        self._backups = backups
        self._zone = zone
        self._clock = clock
        self._check_interval_s = check_interval_s
        self._connection: sqlite3.Connection | None = None
        self._last_version: int | None = None
        self._retry_at: datetime | None = None

    @property
    def folder(self) -> Path:
        """The folder of the volume's backups, `backups/` under the data root."""
        return self._backups.folder

    def due(self, now: datetime) -> bool:
        """True when no failure asks to wait and either no backup in backups/ was written on the day of now in the
        zone, or the newest backup was written at or before the erasure mark (ADR 0063): a definitive deletion asks
        for a new backup at the next idle moment, after which prune_backups removes the stale ones."""
        if self._retry_at is not None and now < self._retry_at:
            return False
        names = backup_names(self.folder)
        mark = erasure_mark(self.folder)
        if mark is not None and names and backup_stamp(names[-1]) <= mark:
            return True
        today = now.astimezone(self._zone).date()
        return all(backup_day(name, self._zone) != today for name in names)

    def idle(self) -> bool:
        """True when the database had no committed write since the previous call and no job is running.

        The first call, and any call after the database could not be read, returns False and records the baseline.
        """
        version = self._probe()
        previous, self._last_version = self._last_version, version
        return version is not None and previous == version

    def _probe(self) -> int | None:
        # Returns the data_version, or None when the database is missing, unreadable or has a running job. The
        # connection is kept, because data_version only compares commits seen by the same connection.
        database = self._backups.data_root / DATABASE_PATH
        if not database.is_file():
            self.close()
            return None
        try:
            if self._connection is None:
                # mode=ro never creates a database and never writes; check_same_thread=False because each look runs
                # in a worker thread, one at a time.
                self._connection = sqlite3.connect(
                    f"{database.as_uri()}?mode=ro", uri=True, timeout=5, check_same_thread=False
                )
            version = int(self._connection.execute("PRAGMA data_version").fetchone()[0])
            running = self._connection.execute(
                "SELECT 1 FROM generation_jobs WHERE status = ? LIMIT 1", (JobStatus.RUNNING.value,)
            ).fetchone()
        except sqlite3.Error:
            logger.warning("daily_backup_probe_failed", exc_info=True)
            self.close()
            return None
        return None if running is not None else version

    def run_once(self) -> Path | None:
        """Writes today's backup when one is due and the backend is idle, prunes the volume, and returns the new
        backup's path; returns None when nothing was written, also because the user's own backup is being written now.
        Blocks; run it in a worker thread. Raises BackupError or OSError when the backup or the pruning fails; then no
        attempt is due before RETRY_AFTER_FAILURE has passed."""
        now = self._clock()
        if not self.due(now):
            return None
        if not self.idle():
            return None
        try:
            path = self._backups.write(now)
        except BackupRunningError:
            return None
        except (BackupError, OSError):
            self._retry_at = now + RETRY_AFTER_FAILURE
            raise
        self._retry_at = None
        return path

    def close(self) -> None:
        """Closes the probe connection; the next look opens a new one and records a new baseline."""
        if self._connection is not None:
            with suppress(sqlite3.Error):
                self._connection.close()
        self._connection = None
        self._last_version = None

    async def run_forever(self) -> None:
        """Looks for an idle moment every check interval until cancelled. A backup that is being written when the
        application stops is finished first, because the worker thread is not abandoned."""
        try:
            try:
                await to_thread.run_sync(self._backups.clear_unfinished)
            except OSError:
                logger.warning("daily_backup_cleanup_failed", exc_info=True)
            while True:
                await anyio.sleep(self._check_interval_s)
                try:
                    await to_thread.run_sync(self.run_once)
                except Exception:
                    logger.error("daily_backup_failed", exc_info=True)
        finally:
            self.close()
