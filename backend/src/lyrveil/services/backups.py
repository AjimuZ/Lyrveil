"""BackupService: the backups of the running backend. It lists them, writes one at a time and keeps the newest 7.

docs/operations.md (Backup and restore) and ADR 0089. The backup before a migration (ADR 0102), the daily backup and the
**Dati** page all write through one BackupService, so its lock lets only one of them work at a time.
`scripts\\lyrveil.cmd backup` runs in a container of its own, outside this lock: its archive has another name, so the
two never write the same file. Restoring stays a command of the scripts, because it stops the services. No name, path
or content is ever logged.
"""

import errno
import shutil
import sqlite3
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from threading import Lock, Thread

from lyrveil.domain.errors import ConflictError
from lyrveil.logs import get_logger
from lyrveil.services.backup_archive import (
    BACKUP_FOLDER,
    KEEP_BACKUPS,
    backup_names,
    backup_stamp,
    backup_time,
    create_backup,
    erasure_mark,
    prune_backups,
    utc_stamp,
)

_RUNNING = "È già in corso un backup. Aspetta che finisca."
# What a backup killed mid-write leaves in backups/: `.lyrveil-<time>.tar.part` and `.lyrveil-<time>.tar.staging`.
_UNFINISHED_PREFIX = ".lyrveil-"

logger = get_logger(__name__)


class BackupRunningError(ConflictError):
    """Another backup of this backend is being written (409 `CONFLICT`)."""


class BackupFailure(StrEnum):
    """Why the last backup failed: no space left in the volume, or any other reason, which the log tells."""

    DISK_FULL = "disk_full"
    FAILED = "failed"


@dataclass(frozen=True)
class StoredBackup:
    """One backup of the volume: its file name, the UTC time it was written and its size in bytes. `stale` is true when
    a definitive deletion followed it (ADR 0063), so it may still hold what was deleted; the next backup removes it."""

    name: str
    created_at: datetime
    size: int
    stale: bool


@dataclass(frozen=True)
class BackupOverview:
    """The backups, newest first, whether one is being written now, and why the last one failed: None when it did not
    and while one is running. Of the time before its start a backend knows only a backup that the stop cut."""

    backups: tuple[StoredBackup, ...]
    running: bool
    failure: BackupFailure | None


def _utc_now() -> datetime:
    return datetime.now(UTC)


def failure_reason(error: BaseException) -> BackupFailure:
    """Returns why the backup that raised error failed."""
    # create_backup wraps the error of a copy, so the reason may be the cause of the error. SQLite, which copies the
    # database, reports a full disk with a code of its own.
    causes = (error, error.__cause__)
    full = any(
        (isinstance(cause, OSError) and cause.errno == errno.ENOSPC)
        or (isinstance(cause, sqlite3.Error) and getattr(cause, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL)
        for cause in causes
    )
    return BackupFailure.DISK_FULL if full else BackupFailure.FAILED


class BackupService:
    """The backups of `data_root`, in its folder `backups/`, of which the newest `keep` stay.

    write, keep_current and clear_unfinished block and belong in a worker thread, or before the application runs;
    request and overview return at once.
    """

    def __init__(self, data_root: Path, *, clock: Callable[[], datetime] = _utc_now, keep: int = KEEP_BACKUPS) -> None:
        self.data_root = data_root
        self.folder = data_root / BACKUP_FOLDER
        self._clock = clock
        self._keep = keep
        self._lock = Lock()
        # A backup that a stop cut could not report it, so the next start does.
        self._failure = BackupFailure.FAILED if self._last_was_cut() else None

    def _unfinished(self) -> list[Path]:
        if not self.folder.is_dir():
            return []
        return [entry for entry in self.folder.iterdir() if entry.name.startswith(_UNFINISHED_PREFIX)]

    def _last_was_cut(self) -> bool:
        # The name of a backup without the leading dot and the last suffix sorts by its time. A backup cut between its
        # rename and its cleanup has the name of the newest one: it was made.
        try:
            newest = max(backup_names(self.folder), default="")
            return any(entry.name[1:].rpartition(".")[0] > newest for entry in self._unfinished())
        except OSError:
            return False

    def _take_turn(self) -> None:
        # Takes the lock, which the caller gives back, or raises BackupRunningError at once.
        if not self._lock.acquire(blocking=False):
            raise BackupRunningError(_RUNNING)

    def overview(self) -> BackupOverview:
        """Returns the backups with their state. A backup that is deleted meanwhile is left out."""
        # Read first: a backup that ends right after this is then still reported as running, never as missing.
        running = self._lock.locked()
        mark = erasure_mark(self.folder)
        backups: list[StoredBackup] = []
        for name in reversed(backup_names(self.folder)):
            with suppress(FileNotFoundError):
                size = (self.folder / name).stat().st_size
                stale = mark is not None and backup_stamp(name) <= mark
                backups.append(StoredBackup(name=name, created_at=backup_time(name), size=size, stale=stale))
        return BackupOverview(backups=tuple(backups), running=running, failure=None if running else self._failure)

    def write(self, now: datetime) -> Path:
        """Writes the backup of `now`, prunes the volume and returns the new path. Raises BackupRunningError when
        another one is being written, and BackupError or OSError when the backup or the pruning fails."""
        self._take_turn()
        try:
            return self._write(now)
        finally:
            self._lock.release()

    def keep_current(self) -> Path:
        """Returns a backup of the data as it is now: the newest one when it holds the same files, and otherwise a new
        one, written as `write` does. So a start that fails again and again adds one backup, and does not push out the
        older ones. Raises as `write` does."""
        self._take_turn()
        try:
            return self._write(self._clock(), reuse=True)
        finally:
            self._lock.release()

    def request(self) -> None:
        """Starts a backup in a thread of its own and returns at once, because one can take longer than a request may.
        `overview` tells when it ended and why it failed. Raises BackupRunningError when another one is being written.

        The thread is not a daemon, so an application that stops lets it finish, as the daily backup does.
        """
        self._take_turn()
        try:
            Thread(target=self._write_requested, name="requested-backup").start()
        except RuntimeError:
            self._lock.release()
            raise

    def _write_requested(self) -> None:
        # Runs with the lock that `request` took and gives it back last, so no reader sees the end without the reason.
        try:
            self._write(self._clock())
        except Exception:
            logger.error("requested_backup_failed", exc_info=True)
        finally:
            self._lock.release()

    def _write(self, now: datetime, *, reuse: bool = False) -> Path:
        # The caller holds the lock.
        self._failure = None
        try:
            path, manifest = create_backup(self.data_root, now, reuse=reuse)
            pruned = prune_backups(self.folder, self._keep)
        except Exception as error:
            self._failure = failure_reason(error)
            raise
        logger.info(
            "backup_written" if backup_stamp(path.name) == utc_stamp(now) else "backup_reused",
            file_count=len(manifest.files),
            backup_bytes=path.stat().st_size,
            pruned_count=len(pruned),
        )
        return path

    def clear_unfinished(self) -> int:
        """Deletes what a backup cut by a stop left in backups/ and returns how many entries it removed. Call it once
        at startup; it waits for a backup that is being written, whose files look the same. An entry that cannot be
        deleted is skipped."""
        with self._lock:
            removed = 0
            for entry in self._unfinished():
                with suppress(OSError):
                    if entry.is_dir() and not entry.is_symlink():
                        shutil.rmtree(entry)
                    else:
                        entry.unlink()
                    removed += 1
            return removed
