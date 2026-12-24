"""Tests the backup before a migration on temporary data folders: when it is made, when it is used again, and the
refusals that keep a start from migrating (T-DCK-15, ADR 0102)."""

import errno
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import Engine

from lyrveil.persistence.database import create_database_engine
from lyrveil.services import backups as backups_module
from lyrveil.services.backup_archive import DATABASE_PATH, BackupError, Manifest, check_backup
from lyrveil.services.backups import BackupService
from lyrveil.services.migration_backup import MigrationRefusedError, back_up_before_migration
from unit.test_daily_backup import NOW, execute, make_database

OLDER = "0001"


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def engine(data_root: Path) -> Iterator[Engine]:
    """Yields the engine of a database that does not exist yet; make_database fills it."""
    created = create_database_engine(data_root / DATABASE_PATH)
    yield created
    created.dispose()


@pytest.fixture
def service(data_root: Path) -> BackupService:
    moments = iter(NOW + timedelta(minutes=minute) for minute in range(10))
    return BackupService(data_root, clock=lambda: next(moments))


def older_database(data_root: Path, revision: str = OLDER) -> None:
    make_database(data_root / DATABASE_PATH)
    execute(data_root / DATABASE_PATH, "UPDATE alembic_version SET version_num = ?", (revision,))


def test_a_new_database_and_one_that_is_up_to_date_get_no_backup(
    data_root: Path, engine: Engine, service: BackupService
) -> None:
    assert back_up_before_migration(engine, service) is None, "an empty file, as on the first start"
    make_database(data_root / DATABASE_PATH)
    assert back_up_before_migration(engine, service) is None
    assert not service.folder.exists()


def test_a_start_that_fails_again_and_again_keeps_one_backup(
    data_root: Path, engine: Engine, service: BackupService
) -> None:
    older_database(data_root)
    service.folder.mkdir()
    cut = service.folder / ".lyrveil-20261106T120000Z.tar.part"
    cut.write_bytes(b"what a killed start left")
    path = back_up_before_migration(engine, service)
    assert path is not None
    assert check_backup(path).schema_revision == OLDER
    assert not cut.exists()
    # The migration failed and Docker started the backend again: the data is the same, so is its backup.
    assert back_up_before_migration(engine, service) == path
    assert [item.name for item in service.folder.iterdir()] == [path.name]


@pytest.mark.parametrize(
    ("cause", "advice"),
    [
        (OSError(errno.ENOSPC, "No space left on device"), "There is no space left: free some on the Windows drive"),
        (None, "Solve the cause (docs/operations.md, Troubleshooting)"),
    ],
)
def test_no_backup_means_no_migration_and_the_message_says_what_to_do(
    data_root: Path,
    engine: Engine,
    service: BackupService,
    monkeypatch: pytest.MonkeyPatch,
    cause: OSError | None,
    advice: str,
) -> None:
    def fail(_root: Path, _now: object, *, reuse: bool) -> tuple[Path, Manifest]:
        raise BackupError("The backup could not be written.") from cause

    monkeypatch.setattr(backups_module, "create_backup", fail)
    older_database(data_root)
    with pytest.raises(MigrationRefusedError) as raised:
        back_up_before_migration(engine, service)
    message = str(raised.value)
    assert "Nothing was changed." in message
    assert advice in message
    assert message.endswith("then run start.cmd again. Cause: The backup could not be written.")


def test_a_database_of_a_newer_version_is_refused_without_a_backup(
    data_root: Path, engine: Engine, service: BackupService
) -> None:
    older_database(data_root, "9999")
    with pytest.raises(MigrationRefusedError, match="comes from a newer version of Lyrveil"):
        back_up_before_migration(engine, service)
    assert not service.folder.exists()
