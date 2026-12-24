"""Tests BackupService on temporary data folders: the list with its stale backups, one backup at a time for the user and
the daily backup, and the reason of a failure."""

import errno
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event

import pytest

from lyrveil.services import backups
from lyrveil.services.backup_archive import (
    DATABASE_PATH,
    BackupError,
    Manifest,
    check_backup,
    create_backup,
    write_erasure_mark,
)
from lyrveil.services.backups import BackupFailure, BackupOverview, BackupRunningError, BackupService
from lyrveil.services.daily_backup import DailyBackup
from unit.test_daily_backup import NOW, ROME, make_database, put_backup


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    root = tmp_path / "data"
    make_database(root / DATABASE_PATH)
    return root


def ended(service: BackupService) -> BackupOverview:
    """Returns the overview once the requested backup ended, or fails after 10 s."""
    deadline = time.monotonic() + 10
    while (overview := service.overview()).running:
        assert time.monotonic() < deadline, "the backup never ended"
        time.sleep(0.01)
    return overview


def test_the_backups_are_listed_newest_first_and_a_deletion_makes_the_older_ones_stale(data_root: Path) -> None:
    service = BackupService(data_root)
    assert service.overview() == BackupOverview(backups=(), running=False, failure=None)
    for stamp in ("20261105T120000Z", "20261107T080000Z", "20261106T120000Z"):
        put_backup(data_root, stamp)
    (data_root / "backups" / ".lyrveil-20261107T120000Z.tar.part").write_bytes(b"partial")
    write_erasure_mark(data_root / "backups", datetime(2026, 11, 6, 12, 0, tzinfo=UTC))
    listed = service.overview().backups
    assert [(item.name, item.stale) for item in listed] == [
        ("lyrveil-20261107T080000Z.tar", False),
        ("lyrveil-20261106T120000Z.tar", True),
        ("lyrveil-20261105T120000Z.tar", True),
    ]
    assert listed[0].created_at == datetime(2026, 11, 7, 8, 0, tzinfo=UTC)
    assert listed[0].size == len(b"an older backup")


def test_a_requested_backup_can_be_restored_and_removes_the_stale_ones(data_root: Path) -> None:
    put_backup(data_root, "20261105T120000Z")
    write_erasure_mark(data_root / "backups", datetime(2026, 11, 6, tzinfo=UTC))
    service = BackupService(data_root, clock=lambda: NOW)
    service.request()
    overview = ended(service)
    assert overview.failure is None
    assert [(item.name, item.stale) for item in overview.backups] == [("lyrveil-20261107T120000Z.tar", False)]
    check_backup(service.folder / overview.backups[0].name)


def test_only_one_backup_is_written_at_a_time(data_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    started, go = Event(), Event()

    def slow(root: Path, now: datetime) -> tuple[Path, Manifest]:
        started.set()
        assert go.wait(10)
        return create_backup(root, now)

    monkeypatch.setattr(backups, "create_backup", slow)
    service = BackupService(data_root, clock=lambda: NOW)
    daily = DailyBackup(service, ROME, clock=lambda: NOW)
    try:
        assert daily.run_once() is None, "not idle yet: no baseline"
        service.request()
        assert started.wait(10)
        assert service.overview().running
        with pytest.raises(BackupRunningError):
            service.request()
        with pytest.raises(BackupRunningError):
            service.write(NOW + timedelta(seconds=1))
        assert daily.run_once() is None, "the daily backup leaves the place to the one being written"
        assert daily.due(NOW), "and does not count it as its own failure"
        go.set()
        assert len(ended(service).backups) == 1
        assert not daily.due(NOW), "the user's backup is today's"
    finally:
        go.set()
        daily.close()


def test_a_failure_tells_its_reason_until_the_next_backup(data_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def failing(cause: OSError | None) -> None:
        def fail(_root: Path, _now: datetime) -> tuple[Path, Manifest]:
            raise BackupError("The backup could not be written.") from cause

        monkeypatch.setattr(backups, "create_backup", fail)

    service = BackupService(data_root, clock=lambda: NOW)
    failing(OSError(errno.ENOSPC, "No space left on device"))
    service.request()
    assert ended(service).failure is BackupFailure.DISK_FULL
    failing(None)
    with pytest.raises(BackupError):
        service.write(NOW)
    assert service.overview().failure is BackupFailure.FAILED
    monkeypatch.setattr(backups, "create_backup", create_backup)
    service.write(NOW)
    assert service.overview().failure is None
