"""The backup archive of the data volume: writing, checking, listing, pruning, exporting and restoring one.

docs/operations.md (Backup and restore). A backup is `lyrveil-<UTC time>.tar`: `manifest.json` first, then
`db/lyrveil.sqlite3`, copied with the SQLite backup API, and every file of `media/` (except `media/.staging`) and
`runtime/`. The manifest records the format, the creation time, the app version, the database's Alembic revision and the
size and SHA-256 of each file.

The commands of lyrveil.cli run these functions in one-off containers; the running backend calls them only through
BackupService (lyrveil.services.backups), whose lock keeps one at a time, except write_erasure_mark
(lyrveil.services.erasure). A backup holds private data and is not encrypted, so nothing here logs a name or a content.
"""

import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tarfile
from collections.abc import Iterator, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import IO, Any

from lyrveil import __version__
from lyrveil.persistence.migrations import known_revisions

BACKUP_FOLDER = "backups"
DATABASE_PATH = "db/lyrveil.sqlite3"
# The top-level folders of the data volume that a backup holds and a restore replaces (docs/operations.md, Data
# layout). backups/ stays, so a restore never removes the backups kept in the volume.
CONTENT_FOLDERS = ("db", "media", "runtime")
COPIED_FOLDERS = ("media", "runtime")
# Unfinished files of the media store, which the backend deletes at startup (docs/backend.md, Startup sequence).
SKIPPED_FOLDER = "media/.staging"
MANIFEST_NAME = "manifest.json"
MANIFEST_FORMAT = "lyrveil-backup"
MANIFEST_VERSION = 1
MAX_MANIFEST_BYTES = 64 << 20
BACKUP_NAME = re.compile(r"^lyrveil-\d{8}T\d{6}Z\.tar$")
# ADR 0063: the file in backups/ that holds the UTC time (utc_stamp) of the latest definitive deletion. A backup written
# at or before it may still hold what was deleted, so it goes as soon as a newer backup exists (remove_erased).
ERASURE_MARK = "erased-at"
_STAMP = re.compile(r"^\d{8}T\d{6}Z$")
# docs/operations.md (Data layout): the data volume keeps the newest 7 backups. The Windows folder has a limit of its
# own, LYRVEIL_BACKUP_KEEP, which the scripts read (ADR 0102).
KEEP_BACKUPS = 7
CHUNK_BYTES = 1 << 20
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


class BackupError(Exception):
    """A backup that is refused or fails. Messages name files of the backup, never their content."""


@dataclass(frozen=True)
class ManifestFile:
    """One file of a backup: its path inside the archive and the data volume, its size and its SHA-256."""

    path: str
    size: int
    sha256: str


@dataclass(frozen=True)
class Manifest:
    """The content of `manifest.json`. `schema_revision` is the Alembic revision of the database in the backup."""

    created_at: str
    app_version: str
    schema_revision: str
    files: tuple[ManifestFile, ...]

    def to_json(self) -> bytes:
        """Returns the manifest as UTF-8 JSON, the form `parse_manifest` reads back."""
        document = {
            "format": MANIFEST_FORMAT,
            "format_version": MANIFEST_VERSION,
            "created_at": self.created_at,
            "app_version": self.app_version,
            "schema_revision": self.schema_revision,
            "files": [{"path": item.path, "bytes": item.size, "sha256": item.sha256} for item in self.files],
        }
        return (json.dumps(document, indent=2) + "\n").encode("utf-8")


def utc_stamp(moment: datetime) -> str:
    """Returns moment in UTC as `YYYYMMDDTHHMMSSZ`, the time in backup and pre-restore names."""
    return moment.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def valid_member_path(path: str) -> bool:
    """True when path may name a file of a backup: relative, with `/` separators, no empty, `.` or `..` segment and
    no control character, under db, media or runtime, and exactly `db/lyrveil.sqlite3` under db."""
    parts = path.split("/")
    return (
        len(parts) >= 2
        and "\\" not in path
        and all(part not in ("", ".", "..") and part.isprintable() for part in parts)
        and parts[0] in CONTENT_FOLDERS
        and (parts[0] != "db" or path == DATABASE_PATH)
    )


def _hash_stream(reader: IO[bytes], writer: IO[bytes] | None = None) -> tuple[int, str]:
    # Returns the number of bytes read and their SHA-256, copying them to writer when one is given.
    digest = hashlib.sha256()
    size = 0
    while chunk := reader.read(CHUNK_BYTES):
        digest.update(chunk)
        size += len(chunk)
        if writer is not None:
            writer.write(chunk)
    return size, digest.hexdigest()


def _hash_file(path: Path) -> tuple[int, str]:
    with path.open("rb") as reader:
        return _hash_stream(reader)


def _text(document: dict[str, Any], name: str) -> str:
    value = document.get(name)
    if not isinstance(value, str) or not value:
        raise BackupError(f"The manifest has no valid {name}.")
    return value


def parse_manifest(data: bytes) -> Manifest:
    """Returns the manifest in data. Raises BackupError when it is not the JSON of format `lyrveil-backup` version 1,
    lacks a field, lists an invalid or repeated path, a negative size or a malformed hash, or omits the database."""
    try:
        document = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as error:
        raise BackupError(f"The manifest is not valid JSON: {error}") from error
    if not isinstance(document, dict):
        raise BackupError("The manifest is not a JSON object.")
    if document.get("format") != MANIFEST_FORMAT or document.get("format_version") != MANIFEST_VERSION:
        raise BackupError(f"The manifest is not of format {MANIFEST_FORMAT} version {MANIFEST_VERSION}.")
    entries = document.get("files")
    if not isinstance(entries, list):
        raise BackupError("The manifest has no list of files.")
    files: list[ManifestFile] = []
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise BackupError("The manifest lists a file that is not an object.")
        path, size, digest = entry.get("path"), entry.get("bytes"), entry.get("sha256")
        if not isinstance(path, str) or not valid_member_path(path) or path in seen:
            raise BackupError("The manifest lists an invalid or repeated path.")
        if not isinstance(size, int) or isinstance(size, bool) or size < 0:
            raise BackupError(f"The manifest gives {path} an invalid size.")
        if not isinstance(digest, str) or not _SHA256.match(digest):
            raise BackupError(f"The manifest gives {path} an invalid SHA-256.")
        seen.add(path)
        files.append(ManifestFile(path=path, size=size, sha256=digest))
    if DATABASE_PATH not in seen:
        raise BackupError(f"The manifest does not list {DATABASE_PATH}.")
    return Manifest(
        created_at=_text(document, "created_at"),
        app_version=_text(document, "app_version"),
        schema_revision=_text(document, "schema_revision"),
        files=tuple(files),
    )


def _open_archive(path: Path) -> tarfile.TarFile:
    if not path.is_file():
        raise BackupError(f"{path.name} is not a file.")
    try:
        # "r:" accepts an uncompressed tar only, the one format backups are written in.
        return tarfile.open(path, "r:")
    except (tarfile.TarError, OSError) as error:
        raise BackupError(f"{path.name} is not a readable tar file: {error}") from error


def _member_reader(archive: tarfile.TarFile, member: tarfile.TarInfo) -> IO[bytes]:
    reader = archive.extractfile(member)
    if reader is None:
        raise BackupError(f"{member.name} is not a regular file.")
    return reader


def _read_manifest(path: Path) -> Manifest:
    # Returns the manifest, the first member of every backup, without reading the files it lists. Raises BackupError.
    with _open_archive(path) as archive:
        try:
            member = archive.next()
            if member is None or member.name != MANIFEST_NAME or not member.isreg() or member.size > MAX_MANIFEST_BYTES:
                raise BackupError(f"{path.name} has no valid {MANIFEST_NAME}.")
            return parse_manifest(_member_reader(archive, member).read())
        except (tarfile.TarError, OSError) as error:
            raise BackupError(f"{path.name} is damaged: {error}") from error


def check_backup(path: Path, known: frozenset[str] | None = None) -> Manifest:
    """Returns the manifest of the backup at path when the backup can be restored, and changes nothing.

    Requires `manifest.json`, regular files only, exactly the files the manifest lists with its sizes and SHA-256
    hashes, and a schema revision among `known` (by default every revision of the installed migrations), since a
    database at another revision comes from a newer app. Raises BackupError naming the first problem found.
    """
    known_set = known_revisions() if known is None else known
    with _open_archive(path) as archive:
        try:
            members = archive.getmembers()
        except (tarfile.TarError, OSError) as error:
            raise BackupError(f"{path.name} is damaged: {error}") from error
        by_name: dict[str, tarfile.TarInfo] = {}
        for member in members:
            if member.name in by_name:
                raise BackupError(f"{path.name} holds {member.name} twice.")
            by_name[member.name] = member
        manifest_member = by_name.pop(MANIFEST_NAME, None)
        if manifest_member is None or not manifest_member.isreg() or manifest_member.size > MAX_MANIFEST_BYTES:
            raise BackupError(f"{path.name} has no valid {MANIFEST_NAME}.")
        try:
            manifest = parse_manifest(_member_reader(archive, manifest_member).read())
            listed = {item.path for item in manifest.files}
            extra = set(by_name) - listed
            if extra:
                raise BackupError(f"{path.name} holds {len(extra)} entries that the manifest does not list.")
            for item in manifest.files:
                stored = by_name.get(item.path)
                if stored is None or not stored.isreg():
                    raise BackupError(f"{path.name} lacks {item.path}, which the manifest lists.")
                if stored.size != item.size:
                    raise BackupError(f"{item.path}: {stored.size} bytes in the archive, {item.size} in the manifest.")
                if _hash_stream(_member_reader(archive, stored))[1] != item.sha256:
                    raise BackupError(f"{item.path}: its SHA-256 differs from the manifest.")
        except (tarfile.TarError, OSError) as error:
            raise BackupError(f"{path.name} is damaged: {error}") from error
    if manifest.schema_revision not in known_set:
        raise BackupError(
            f"The database schema of {path.name} is at revision {manifest.schema_revision}, which the installed app"
            " does not know, so the backup comes from a newer version. Update Lyrveil (git pull, then"
            " setup.cmd -Rebuild), then restore again."
        )
    return manifest


def _database_revision(connection: sqlite3.Connection) -> str | None:
    try:
        rows = connection.execute("SELECT version_num FROM alembic_version").fetchall()
    except sqlite3.DatabaseError:
        return None
    return str(rows[0][0]) if len(rows) == 1 else None


def snapshot_database(source: Path, target: Path) -> str:
    """Copies the database at source to target with the SQLite backup API and returns its Alembic revision.

    The copy is consistent while the backend writes, because the backup API copies a single snapshot, and it is a
    single file in rollback-journal mode. Raises BackupError when source is not a database with exactly one revision.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        # mode=rw never creates an empty database where the real one is missing.
        with (
            closing(sqlite3.connect(f"{source.as_uri()}?mode=rw", uri=True, timeout=30)) as reader,
            closing(sqlite3.connect(target)) as writer,
        ):
            reader.backup(writer)
            writer.execute("PRAGMA journal_mode = DELETE")
            revision = _database_revision(writer)
    except sqlite3.Error as error:
        raise BackupError(f"The database could not be copied: {error}") from error
    if revision is None:
        raise BackupError(
            "The database has no schema revision. Start Lyrveil once, so it migrates, then back up again."
        )
    return revision


def _content_files(data_root: Path) -> list[str]:
    # The regular files of COPIED_FOLDERS as paths relative to data_root, sorted, without symbolic links or staging.
    found: list[str] = []
    for folder in COPIED_FOLDERS:
        for directory, subfolders, names in os.walk(data_root / folder, followlinks=False):
            current = Path(directory)
            subfolders[:] = sorted(
                name for name in subfolders if (current / name).relative_to(data_root).as_posix() != SKIPPED_FOLDER
            )
            for name in sorted(names):
                path = current / name
                if path.is_symlink() or not path.is_file():
                    continue
                relative = path.relative_to(data_root).as_posix()
                if not valid_member_path(relative):
                    raise BackupError(f"A file under {folder}/ has a name that a restore cannot accept.")
                found.append(relative)
    return found


def _add_file(archive: tarfile.TarFile, name: str, source: Path) -> None:
    info = archive.gettarinfo(str(source), arcname=name)
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    info.mode = 0o644
    with source.open("rb") as reader:
        archive.addfile(info, reader)


def _same_backup(folder: Path, files: tuple[ManifestFile, ...]) -> tuple[Path, Manifest] | None:
    # Returns the newest backup of folder when it holds exactly files and passes check_backup.
    names = backup_names(folder)
    if not names:
        return None
    path = folder / names[-1]
    try:
        return (path, check_backup(path)) if _read_manifest(path).files == files else None
    except BackupError:
        return None


def create_backup(data_root: Path, now: datetime, *, reuse: bool = False) -> tuple[Path, Manifest]:
    """Writes `backups/lyrveil-<UTC time of now>.tar` under data_root and returns its path and manifest.

    The archive is written under a temporary name and checked with check_backup before it takes its final name, so a
    backup that exists can be restored. With reuse, the newest backup is returned instead, and nothing is written, when
    it holds the same files as the data has now and still passes check_backup. Raises BackupError when the database
    does not exist yet, when a backup of the same second exists, or when the copy or its check fails; nothing is left
    behind then.
    """
    database = data_root / DATABASE_PATH
    if not database.is_file():
        raise BackupError(f"{DATABASE_PATH} does not exist yet. Start Lyrveil once, then back up.")
    folder = data_root / BACKUP_FOLDER
    folder.mkdir(exist_ok=True)
    name = f"lyrveil-{utc_stamp(now)}.tar"
    final = folder / name
    staging = folder / f".{name}.staging"
    part = folder / f".{name}.part"
    try:
        shutil.rmtree(staging, ignore_errors=True)
        revision = snapshot_database(database, staging / DATABASE_PATH)
        sources = {DATABASE_PATH: staging / DATABASE_PATH}
        sources.update({relative: data_root / relative for relative in _content_files(data_root)})
        files: list[ManifestFile] = []
        for relative, source in sources.items():
            size, digest = _hash_file(source)
            files.append(ManifestFile(path=relative, size=size, sha256=digest))
        if reuse and (same := _same_backup(folder, tuple(files))) is not None:
            return same
        if final.exists():
            raise BackupError(f"{BACKUP_FOLDER}/{name} exists already. Run the backup again in a second.")
        manifest = Manifest(
            created_at=now.astimezone(UTC).isoformat(timespec="seconds").replace("+00:00", "Z"),
            app_version=__version__,
            schema_revision=revision,
            files=tuple(files),
        )
        _write_archive(part, manifest, sources)
        # A file that changed between its hash and its copy makes this check fail, so no inconsistent backup remains.
        check_backup(part)
        os.replace(part, final)
    except OSError as error:
        raise BackupError(f"The backup could not be written: {error}") from error
    finally:
        shutil.rmtree(staging, ignore_errors=True)
        part.unlink(missing_ok=True)
    return final, manifest


def _write_archive(part: Path, manifest: Manifest, sources: dict[str, Path]) -> None:
    data = manifest.to_json()
    with tarfile.open(part, "x", format=tarfile.PAX_FORMAT) as archive:
        info = tarfile.TarInfo(MANIFEST_NAME)
        info.size = len(data)
        info.mode = 0o644
        info.mtime = int(datetime.now(UTC).timestamp())
        archive.addfile(info, io.BytesIO(data))
        for item in manifest.files:
            _add_file(archive, item.path, sources[item.path])


def backup_names(folder: Path) -> list[str]:
    """Returns the names of the backups in folder, `lyrveil-<UTC time>.tar` files only, oldest first."""
    if not folder.is_dir():
        return []
    return sorted(path.name for path in folder.iterdir() if BACKUP_NAME.match(path.name) and path.is_file())


def backup_stamp(name: str) -> str:
    """Returns the UTC time of the backup called name as utc_stamp writes it; name must match BACKUP_NAME."""
    return name[len("lyrveil-") : -len(".tar")]


def backup_time(name: str) -> datetime:
    """Returns the UTC time at which the backup called name was written; name must match BACKUP_NAME."""
    return datetime.strptime(backup_stamp(name), "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def write_erasure_mark(folder: Path, now: datetime) -> None:
    """Records in folder that a definitive deletion committed at now (ADR 0063): every backup written at or before it
    becomes stale. Creates folder when missing and replaces the mark in one rename. Raises OSError."""
    folder.mkdir(parents=True, exist_ok=True)
    part = folder / f"{ERASURE_MARK}.part"
    part.write_text(utc_stamp(now) + "\n", encoding="ascii")
    os.replace(part, folder / ERASURE_MARK)


def erasure_mark(folder: Path) -> str | None:
    """Returns the time of the latest definitive deletion recorded in folder, or None when there is no readable mark."""
    try:
        value = (folder / ERASURE_MARK).read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return value if _STAMP.match(value) else None


def stale_backups(names: Sequence[str], mark: str | None) -> list[str]:
    """Returns the names, among the backup names, written at or before the erasure mark, and none when no backup is
    newer than the mark: the newest backup is never left without a successor."""
    if mark is None or not any(backup_stamp(name) > mark for name in names):
        return []
    return [name for name in names if backup_stamp(name) <= mark]


def remove_erased(folder: Path, mark: str | None) -> list[str]:
    """Deletes the backups of folder that stale_backups names for mark and returns their names, oldest first. Raises
    BackupError when a file cannot be deleted; the deletions done before stay."""
    removed = stale_backups(backup_names(folder), mark)
    for name in removed:
        try:
            (folder / name).unlink()
        except OSError as error:
            raise BackupError(f"{name} could not be deleted: {error}") from error
    return removed


def prune_backups(folder: Path, keep: int = KEEP_BACKUPS) -> list[str]:
    """Deletes the oldest backups of folder until at most `keep` remain, then the backups the erasure mark of folder
    makes stale (remove_erased), and returns the deleted names, oldest first.

    Only `lyrveil-<UTC time>.tar` files count and are deleted; the names sort by time, so the newest stay. Requires
    keep >= 1. Raises BackupError when a file cannot be deleted; the deletions done before stay.
    """
    if keep < 1:
        raise ValueError("keep must be at least 1")
    names = backup_names(folder)
    surplus = names[: max(0, len(names) - keep)]
    for name in surplus:
        try:
            (folder / name).unlink()
        except OSError as error:
            raise BackupError(f"{BACKUP_FOLDER}/{name} could not be deleted: {error}") from error
    return sorted([*surplus, *remove_erased(folder, erasure_mark(folder))])


def export_backups(source: Path, target: Path, keep: int = 0) -> tuple[list[str], int]:
    """Copies every backup of source whose name target lacks, and returns the copied names and how many were present.

    With keep, a backup that is not among the newest `keep` of both folders is left out: remove_old_copies would delete
    its copy, and the next export would make it again.

    Each copy is written as `<name>.part` and renamed once complete with the right size, so target only ever holds
    whole backups, and nothing in target is overwritten. Raises BackupError when target is not a folder or a copy fails;
    the copies finished before the failure stay. The only deletions are those of remove_erased_copies and
    remove_old_copies, which the caller runs after the copy.
    """
    if not target.is_dir():
        raise BackupError(f"The backup folder {target} is not a folder.")
    names = backup_names(source)
    if keep:
        newest = sorted({*names, *backup_names(target)})[-keep:]
        names = [name for name in names if name in newest]
    copied: list[str] = []
    present = 0
    for name in names:
        if (target / name).exists():
            present += 1
            continue
        part = target / f"{name}.part"
        try:
            shutil.copyfile(source / name, part)
            if part.stat().st_size != (source / name).stat().st_size:
                raise BackupError(f"{name} was not copied completely.")
            os.replace(part, target / name)
        except OSError as error:
            raise BackupError(f"{name} could not be copied to the backup folder: {error}") from error
        finally:
            part.unlink(missing_ok=True)
        copied.append(name)
    return copied, present


def remove_erased_copies(source: Path, target: Path) -> list[str]:
    """Deletes from the Windows backup folder target the copies that the erasure mark of the volume's backup folder
    source makes stale (ADR 0063), once target holds a newer backup, and returns their names. Without a mark in source,
    nothing is deleted. Raises BackupError when a copy cannot be deleted."""
    return remove_erased(target, erasure_mark(source))


def _can_be_restored(path: Path) -> bool:
    try:
        check_backup(path)
    except BackupError:
        return False
    return True


def remove_old_copies(target: Path, keep: int) -> Iterator[str]:
    """Deletes from the Windows backup folder target all but the newest `keep` copies, oldest first, and yields the name
    of each one after its file is gone (ADR 0102).

    Only `lyrveil-<UTC time>.tar` files count and are deleted. Nothing is deleted unless one of the copies that stay
    passes check_backup, so the newest copy that can be restored always stays. Requires keep >= 1. Raises BackupError
    when no copy passes or a file cannot be deleted; the deletions done before stay.
    """
    if keep < 1:
        raise ValueError("keep must be at least 1")
    names = backup_names(target)
    if len(names) <= keep:
        return
    if not any(_can_be_restored(target / name) for name in reversed(names[-keep:])):
        raise BackupError(f"No old copy was removed: none of the newest {keep} passes restore-check.")
    for name in names[:-keep]:
        try:
            (target / name).unlink()
        except OSError as error:
            raise BackupError(f"{name} could not be deleted: {error}") from error
        yield name


def _extract(path: Path, manifest: Manifest, staging: Path) -> None:
    # Writes each file of the manifest under staging, checking its size and SHA-256 again while it is written, since
    # the file may have changed since check_backup read it.
    with _open_archive(path) as archive:
        for item in manifest.files:
            try:
                member = archive.getmember(item.path)
            except KeyError:
                raise BackupError(f"{path.name} lacks {item.path}, which the manifest lists.") from None
            target = staging / item.path
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as writer:
                size, digest = _hash_stream(_member_reader(archive, member), writer)
            if size != item.size or digest != item.sha256:
                raise BackupError(f"{item.path}: the extracted file differs from the manifest.")


def _swap(data_root: Path, staging: Path, previous: Path) -> None:
    # Moves the current content folders into previous, then the extracted ones into place. On a failure, every move
    # done so far is undone in reverse order, so the data volume holds the old content again.
    done: list[tuple[Path, Path]] = []
    try:
        for folder in CONTENT_FOLDERS:
            current = data_root / folder
            if current.exists() or current.is_symlink():
                os.rename(current, previous / folder)
                done.append((current, previous / folder))
        for folder in CONTENT_FOLDERS:
            if (staging / folder).exists():
                os.rename(staging / folder, data_root / folder)
                done.append((staging / folder, data_root / folder))
    except OSError as error:
        for origin, destination in reversed(done):
            os.rename(destination, origin)
        raise BackupError(f"The data could not be replaced, so the previous data was put back: {error}") from error


def restore_backup(path: Path, data_root: Path, now: datetime) -> tuple[Path, Manifest]:
    """Replaces db, media and runtime under data_root with the content of the backup at path, and returns the folder
    `pre-restore-<UTC time>` that now holds the previous ones, and the manifest.

    Requires that the backend is stopped. The backup is checked first, then extracted to a staging folder in the data
    volume with its hashes checked again, and only then swapped in with renames, so a failure at any step leaves the
    previous data in place. Nothing is deleted: backups/ and other folders stay as they are. Raises BackupError.
    """
    manifest = check_backup(path)
    stamp = utc_stamp(now)
    staging = data_root / f".restore-{stamp}"
    previous = data_root / f"pre-restore-{stamp}"
    if staging.exists() or previous.exists():
        raise BackupError(f"{previous.name} exists already. Run the restore again in a second.")
    needed = sum(item.size for item in manifest.files)
    free = shutil.disk_usage(data_root).free
    if needed > free:
        raise BackupError(f"The backup needs {needed} bytes, and the data volume has {free} bytes free.")
    try:
        staging.mkdir()
        _extract(path, manifest, staging)
        previous.mkdir()
        _swap(data_root, staging, previous)
    except (BackupError, OSError) as error:
        if previous.is_dir() and not any(previous.iterdir()):
            previous.rmdir()
        if isinstance(error, BackupError):
            raise
        raise BackupError(f"The backup could not be extracted: {error}") from error
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return previous, manifest
