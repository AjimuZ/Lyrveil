"""Tests the backup, export-backups, restore-check and restore commands of lyrveil.cli, and the archive functions of
lyrveil.services.backup_archive behind them, on temporary data folders."""

import io
import json
import os
import shutil
import sqlite3
import tarfile
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest

from lyrveil.cli import run
from lyrveil.persistence.migrations import head_revision
from lyrveil.services.backup_archive import (
    DATABASE_PATH,
    MANIFEST_NAME,
    BackupError,
    check_backup,
    create_backup,
    export_backups,
    remove_erased_copies,
    remove_old_copies,
    restore_backup,
    valid_member_path,
    write_erasure_mark,
)

NOW = datetime(2026, 11, 7, 12, 30, 5, tzinfo=UTC)
LATER = datetime(2026, 11, 7, 13, 0, 0, tzinfo=UTC)


def make_database(path: Path, revision: str, value: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.execute("CREATE TABLE alembic_version (version_num TEXT NOT NULL)")
        connection.execute("INSERT INTO alembic_version VALUES (?)", (revision,))
        connection.execute("CREATE TABLE marker (value TEXT)")
        connection.execute("INSERT INTO marker VALUES (?)", (value,))
        connection.commit()


def read_marker(path: Path) -> str:
    with closing(sqlite3.connect(path)) as connection:
        return str(connection.execute("SELECT value FROM marker").fetchone()[0])


@pytest.fixture
def data_root(tmp_path: Path) -> Path:
    root = tmp_path / "data"
    make_database(root / DATABASE_PATH, head_revision(), "backed up")
    (root / "media" / "images").mkdir(parents=True)
    (root / "media" / "images" / "a.webp").write_bytes(b"image a")
    (root / "media" / ".staging").mkdir()
    (root / "media" / ".staging" / "unfinished.webp").write_bytes(b"partial")
    (root / "runtime").mkdir()
    (root / "runtime" / "llm-launch.env").write_text("MODEL_FILE=x.gguf\n", encoding="utf-8")
    return root


def rewrite(source: Path, target: Path, change: dict[str, bytes | None]) -> None:
    # Copies the archive at source to target, replacing the content of the members named in change, or dropping them
    # when the value is None, and keeping each header's size in step with its content.
    with tarfile.open(source) as reader, tarfile.open(target, "w") as writer:
        for member in reader.getmembers():
            extracted = reader.extractfile(member)
            assert extracted is not None
            data = extracted.read()
            if member.name in change:
                replacement = change[member.name]
                if replacement is None:
                    continue
                data = replacement
            member.size = len(data)
            writer.addfile(member, io.BytesIO(data))


def test_a_backup_holds_the_database_media_and_launch_files_with_a_manifest(data_root: Path) -> None:
    path, manifest = create_backup(data_root, NOW)
    assert path == data_root / "backups" / "lyrveil-20261107T123005Z.tar"
    assert [item.path for item in manifest.files] == [DATABASE_PATH, "media/images/a.webp", "runtime/llm-launch.env"]
    assert manifest.schema_revision == head_revision()
    with tarfile.open(path) as archive:
        assert archive.getnames()[0] == MANIFEST_NAME
        document = json.loads(archive.extractfile(MANIFEST_NAME).read())  # type: ignore[union-attr]
    assert document["format"] == "lyrveil-backup"
    assert document["created_at"] == "2026-11-07T12:30:05Z"
    assert sorted(item.name for item in (data_root / "backups").iterdir()) == [path.name]


def test_a_backup_leaves_out_the_https_certificate_and_a_restore_keeps_it(data_root: Path) -> None:
    # ADR 0093: a backup may be kept anywhere, so it must not carry the server's key.
    folder = data_root / "lan-tls"
    folder.mkdir()
    (folder / "server.key").write_bytes(b"private key")
    path, manifest = create_backup(data_root, NOW)
    assert not [item.path for item in manifest.files if "lan-tls" in item.path]
    with tarfile.open(path) as archive:
        assert not [name for name in archive.getnames() if "lan-tls" in name or name.endswith(".key")]
    restore_backup(path, data_root, LATER)
    assert (folder / "server.key").read_bytes() == b"private key"


def test_the_database_copy_is_a_complete_single_file(data_root: Path, tmp_path: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    with tarfile.open(path) as archive:
        archive.extract(DATABASE_PATH, tmp_path / "out", filter="data")
    copy = tmp_path / "out" / DATABASE_PATH
    assert read_marker(copy) == "backed up"
    with closing(sqlite3.connect(copy)) as connection:
        assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "delete"


def test_a_backup_needs_the_database(tmp_path: Path) -> None:
    with pytest.raises(BackupError, match="does not exist yet"):
        create_backup(tmp_path, NOW)


def test_a_backup_check_passes_and_changes_nothing(data_root: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    before = path.read_bytes()
    assert run(["restore-check", str(path)], data_root) == 0
    assert path.read_bytes() == before


def test_a_changed_file_fails_the_check(data_root: Path, tmp_path: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    tampered = tmp_path / "tampered.tar"
    rewrite(path, tampered, {"media/images/a.webp": b"image b"})
    with pytest.raises(BackupError, match="SHA-256 differs"):
        check_backup(tampered)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({MANIFEST_NAME: None}, "no valid manifest.json"),
        ({"runtime/llm-launch.env": None}, "lacks runtime/llm-launch.env"),
        ({MANIFEST_NAME: b"not json"}, "not valid JSON"),
    ],
)
def test_a_damaged_backup_fails_the_check(
    data_root: Path, tmp_path: Path, change: dict[str, bytes | None], message: str
) -> None:
    path, _manifest = create_backup(data_root, NOW)
    damaged = tmp_path / "damaged.tar"
    rewrite(path, damaged, change)
    with pytest.raises(BackupError, match=message):
        check_backup(damaged)


def test_an_entry_the_manifest_does_not_list_fails_the_check(data_root: Path, tmp_path: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    extended = tmp_path / "extended.tar"
    rewrite(path, extended, {})
    with tarfile.open(extended, "a") as archive:
        info = tarfile.TarInfo("../outside.txt")
        info.size = 1
        archive.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(BackupError, match="1 entries that the manifest does not list"):
        check_backup(extended)


def test_a_truncated_file_and_a_non_tar_fail_the_check(data_root: Path, tmp_path: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    truncated = tmp_path / "truncated.tar"
    truncated.write_bytes(path.read_bytes()[: path.stat().st_size // 2])
    with pytest.raises(BackupError):
        check_backup(truncated)
    other = tmp_path / "other.tar"
    other.write_text("not a backup", encoding="utf-8")
    with pytest.raises(BackupError, match="not a readable tar file"):
        check_backup(other)


def test_a_schema_the_app_does_not_know_is_refused(data_root: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    with pytest.raises(BackupError, match="comes from a newer version"):
        check_backup(path, known=frozenset({"0000"}))


@pytest.mark.parametrize(
    ("path", "valid"),
    [
        (DATABASE_PATH, True),
        ("media/images/a.webp", True),
        ("runtime/llm-launch.env", True),
        ("db/other.sqlite3", False),
        ("backups/lyrveil.tar", False),
        ("media/../db/lyrveil.sqlite3", False),
        ("/media/a.webp", False),
        ("media", False),
        ("media\\a.webp", False),
        ("media/a\nb", False),
    ],
)
def test_member_paths(path: str, valid: bool) -> None:
    assert valid_member_path(path) is valid


def test_export_copies_only_the_missing_backups(data_root: Path, tmp_path: Path) -> None:
    first, _manifest = create_backup(data_root, NOW)
    second, _manifest = create_backup(data_root, LATER)
    target = tmp_path / "windows"
    target.mkdir()
    (target / first.name).write_bytes(b"kept as it is")
    (target / "notes.txt").write_text("not a backup", encoding="utf-8")
    copied, present = export_backups(data_root / "backups", target)
    assert (copied, present) == ([second.name], 1)
    assert (target / second.name).read_bytes() == second.read_bytes()
    assert (target / first.name).read_bytes() == b"kept as it is"
    assert sorted(path.name for path in target.iterdir()) == sorted([first.name, second.name, "notes.txt"])


def test_export_needs_the_folder(data_root: Path, tmp_path: Path) -> None:
    assert run(["export-backups", str(tmp_path / "absent")], data_root) == 1


def test_restore_replaces_the_data_and_keeps_the_previous_data(data_root: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    database = data_root / DATABASE_PATH
    database.unlink()
    make_database(database, head_revision(), "after the backup")
    (data_root / "media" / "images" / "new.webp").write_bytes(b"new image")

    previous, manifest = restore_backup(path, data_root, LATER)

    assert previous == data_root / "pre-restore-20261107T130000Z"
    assert read_marker(database) == "backed up"
    assert sorted(p.name for p in (data_root / "media" / "images").iterdir()) == ["a.webp"]
    assert not (data_root / "media" / ".staging").exists()
    assert (data_root / "runtime" / "llm-launch.env").read_text(encoding="utf-8") == "MODEL_FILE=x.gguf\n"
    assert read_marker(previous / DATABASE_PATH) == "after the backup"
    assert (previous / "media" / "images" / "new.webp").read_bytes() == b"new image"
    assert (data_root / "backups" / path.name).is_file()
    assert sorted(p.name for p in data_root.iterdir()) == ["backups", "db", "media", previous.name, "runtime"]
    assert len(manifest.files) == 3


def test_a_refused_restore_changes_nothing(data_root: Path, tmp_path: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    tampered = tmp_path / "tampered.tar"
    rewrite(path, tampered, {"runtime/llm-launch.env": b"MODEL_FILE=y.gguf\n"})
    before = sorted(p.relative_to(data_root).as_posix() for p in data_root.rglob("*"))
    assert run(["restore", str(tampered)], data_root, clock=lambda: LATER) == 1
    assert sorted(p.relative_to(data_root).as_posix() for p in data_root.rglob("*")) == before


def test_a_failed_swap_puts_the_previous_data_back(data_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path, _manifest = create_backup(data_root, NOW)
    (data_root / "media" / "images" / "new.webp").write_bytes(b"new image")
    real_rename = os.rename

    def failing_rename(source: Path, target: Path) -> None:
        # The extracted runtime folder cannot be moved into place, after db and media have been.
        if Path(source).name == "runtime" and Path(source).parent.name.startswith(".restore-"):
            raise OSError("simulated failure")
        real_rename(source, target)

    monkeypatch.setattr(os, "rename", failing_rename)
    with pytest.raises(BackupError, match="previous data was put back"):
        restore_backup(path, data_root, LATER)
    assert (data_root / "media" / "images" / "new.webp").read_bytes() == b"new image"
    assert sorted(p.name for p in data_root.iterdir()) == ["backups", "db", "media", "runtime"]


def test_export_removes_the_copies_written_before_a_definitive_deletion(data_root: Path, tmp_path: Path) -> None:
    """ADR 0063: the Windows folder drops the copies older than the erasure mark once it holds a newer backup."""
    first, _manifest = create_backup(data_root, NOW)
    target = tmp_path / "windows"
    target.mkdir()
    assert run(["export-backups", str(target)], data_root) == 0
    write_erasure_mark(data_root / "backups", LATER)
    assert remove_erased_copies(data_root / "backups", target) == [], "no newer backup yet: the old copy stays"
    assert (target / first.name).is_file()
    second, _manifest = create_backup(data_root, LATER + (LATER - NOW))
    assert run(["export-backups", str(target)], data_root) == 0
    assert sorted(path.name for path in target.iterdir()) == [second.name]


def old_copies(source: Path, target: Path, days: int) -> list[str]:
    """Fills target with copies of the backup at source, one for each of the first `days` days of November 2026, and
    returns their names, oldest first."""
    target.mkdir()
    names = [f"lyrveil-202611{day:02}T080000Z.tar" for day in range(1, days + 1)]
    for name in names:
        shutil.copyfile(source, target / name)
    return names


def test_export_keeps_the_newest_copies_and_names_the_ones_it_removes(
    data_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """T-DCK-15, ADR 0102: only Lyrveil's own files count, and only after a new copy came."""
    path, _manifest = create_backup(data_root, NOW)
    target = tmp_path / "windows"
    names = old_copies(path, target, 4)
    others = ["lyrveil-20261101T080000Z - Copy.tar", "lyrveil-20261101T080000Z.tar.part", "notes.txt"]
    for other in others:
        (target / other).write_text("not a backup of Lyrveil", encoding="utf-8")
    assert run(["export-backups", str(target), "--keep", "3"], data_root) == 0
    assert sorted(item.name for item in target.iterdir()) == sorted([*names[2:], path.name, *others])
    removed = [line for line in capsys.readouterr().out.splitlines() if line.startswith("Removed")]
    assert removed == [
        f"Removed {name}: the backup folder keeps the newest 3 (LYRVEIL_BACKUP_KEEP)" for name in names[:2]
    ]
    # The next start brings no new backup: nothing is removed, even with a lower limit.
    assert run(["export-backups", str(target), "--keep", "1"], data_root) == 0
    assert len(list(target.iterdir())) == 3 + len(others)


def test_a_copy_only_export_deletes_nothing(data_root: Path, tmp_path: Path) -> None:
    """T-DCK-15: `restore` stops Lyrveil first, and that stop copies a new backup into the folder. The backup to restore
    can be the oldest one there, or one from before a definitive deletion."""
    path, _manifest = create_backup(data_root, NOW)
    write_erasure_mark(data_root / "backups", NOW - (LATER - NOW))
    target = tmp_path / "windows"
    names = old_copies(path, target, 3)
    assert run(["export-backups", str(target), "--keep", "2", "--copy-only"], data_root) == 0
    assert sorted(item.name for item in target.iterdir()) == [*names, path.name]


def test_export_leaves_out_the_backups_it_would_remove_again(
    data_root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The volume keeps 7 backups. With a lower limit, each start would copy the older ones and remove them again."""
    path, _manifest = create_backup(data_root, NOW)
    for day in range(1, 4):
        shutil.copyfile(path, path.with_name(f"lyrveil-202611{day:02}T080000Z.tar"))
    target = tmp_path / "windows"
    target.mkdir()
    kept = ["lyrveil-20261103T080000Z.tar", path.name]
    for copied in (kept, []):
        assert run(["export-backups", str(target), "--keep", "2"], data_root) == 0
        assert sorted(item.name for item in target.iterdir()) == kept
        lines = capsys.readouterr().out.splitlines()
        assert [line for line in lines if line.startswith("Copied")] == [f"Copied {name}" for name in copied]
        assert not any(line.startswith("Removed") for line in lines)


def test_export_keeps_every_copy_without_a_limit(data_root: Path, tmp_path: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    target = tmp_path / "windows"
    names = old_copies(path, target, 20)
    assert run(["export-backups", str(target), "--keep", "0"], data_root) == 0
    assert sorted(item.name for item in target.iterdir()) == sorted([*names, path.name])
    assert run(["export-backups", str(target), "--keep", "-1"], data_root) == 1
    with pytest.raises(ValueError, match="at least 1"):
        list(remove_old_copies(target, 0))


def test_no_old_copy_goes_unless_one_that_stays_can_be_restored(data_root: Path, tmp_path: Path) -> None:
    path, _manifest = create_backup(data_root, NOW)
    target = tmp_path / "windows"
    names = old_copies(path, target, 5)
    (target / names[4]).write_bytes(b"damaged")
    (target / names[3]).write_bytes(b"damaged")
    with pytest.raises(BackupError, match="none of the newest 2 passes restore-check"):
        list(remove_old_copies(target, 2))
    assert sorted(item.name for item in target.iterdir()) == names
    assert list(remove_old_copies(target, 3)) == names[:2]
    check_backup(target / names[2])


def test_a_copy_that_cannot_be_removed_is_a_warning(
    data_root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path, _manifest = create_backup(data_root, NOW)
    target = tmp_path / "windows"
    names = old_copies(path, target, 3)
    unlink = Path.unlink

    def locked(self: Path, missing_ok: bool = False) -> None:
        if self.name == names[1]:
            raise PermissionError("in use by another program")
        unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", locked)
    assert run(["export-backups", str(target), "--keep", "1"], data_root) == 0, "the new backup was copied"
    out = capsys.readouterr().out
    assert f"Removed {names[0]}: " in out
    assert f"WARNING  {names[1]} could not be deleted: in use by another program" in out
    assert sorted(item.name for item in target.iterdir()) == [names[1], names[2], path.name]
