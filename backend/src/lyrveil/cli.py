"""Maintenance commands of the backend image: backups of the data volume, and the drain before a shutdown.

The Windows scripts run the backup commands in one-off containers with no network (docs/operations.md, Backup and
restore):

    backup                  writes a consistent backup of the data volume to /data/backups, keeping the newest 7
    export-backups FOLDER [--keep N] [--copy-only]
                            copies every backup of /data/backups that FOLDER lacks, by name; with N above 0, only those
                            among the newest N, and after it copied one it deletes the older copies of FOLDER; with
                            --copy-only it deletes nothing from FOLDER, which may hold the backup to restore next
    restore-check FILE      verifies a backup's manifest, sizes, SHA-256 hashes and schema revision; changes nothing
    restore FILE            checks FILE, then replaces db, media and runtime of /data with its content

`stop.cmd` runs the drain commands inside the running backend container (docs/gpu-orchestration.md, Safe shutdown):

    drain [--timeout S]     pauses the job queue and waits up to S seconds (60) for the running job to end
    drain-gpu [--timeout S] asks the orchestrator to drain, and waits up to S seconds (90) for IDLE
    resume                  resumes the queue and the orchestrator after a drain that no stop followed

The archive itself is lyrveil.services.backup_archive, which the backend's daily backup and the **Dati** page also use.

Exit status 0 on success and 1 on any failure or refusal, with a FAILURE line on standard error. `restore` requires
the backend to be stopped, because it moves the database files that a running backend keeps open. A drain that runs
out of time also exits 1: `stop.cmd` reports it as a warning and stops the services all the same.
"""

import argparse
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import NoReturn

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from lyrveil.jobs.drain import drain_queue, resume_queue
from lyrveil.jobs.queue import JobQueue
from lyrveil.orchestration.client import OrchestratorClient, OrchestratorUnavailableError
from lyrveil.orchestration.drain import drain_gpu
from lyrveil.persistence.database import create_database_engine
from lyrveil.services.backup_archive import (
    BACKUP_FOLDER,
    DATABASE_PATH,
    KEEP_BACKUPS,
    BackupError,
    check_backup,
    create_backup,
    export_backups,
    prune_backups,
    remove_erased_copies,
    remove_old_copies,
    restore_backup,
)
from lyrveil.settings import SettingsError, load_settings

EXIT_OK = 0
EXIT_FAILURE = 1

DATA_ROOT = Path("/data")
# docs/gpu-orchestration.md (Safe shutdown): a running reply gets 60 s to finish. The GPU drain covers the stop grace
# of the image runtime (30 s) and the release verification (60 s at most).
QUEUE_DRAIN_TIMEOUT_S = 60
GPU_DRAIN_TIMEOUT_S = 90


class CliError(Exception):
    """A refusal or failure of a command, printed as one FAILURE line, as a BackupError is."""


def _out(message: str) -> None:
    print(message, flush=True)


def _size_text(size: int) -> str:
    return f"{size / 1e6:.1f} MB"


def command_backup(_args: argparse.Namespace, data_root: Path, now: datetime) -> int:
    path, manifest = create_backup(data_root, now)
    total = sum(item.size for item in manifest.files)
    _out(
        f"Backup written: {BACKUP_FOLDER}/{path.name}, {len(manifest.files)} files, {_size_text(total)}, schema"
        f" revision {manifest.schema_revision}"
    )
    for name in prune_backups(data_root / BACKUP_FOLDER):
        _out(f"Removed {BACKUP_FOLDER}/{name}: the data volume keeps the newest {KEEP_BACKUPS} backups")
    return EXIT_OK


def command_export(args: argparse.Namespace, data_root: Path, _now: datetime) -> int:
    copied, present = export_backups(data_root / BACKUP_FOLDER, Path(args.folder), args.keep)
    for name in copied:
        _out(f"Copied {name}")
    _out(f"Backups copied to the backup folder: {len(copied)}; already there: {present}")
    if args.copy_only:
        return EXIT_OK
    for name in remove_erased_copies(data_root / BACKUP_FOLDER, Path(args.folder)):
        _out(f"Removed {name}: it was written before a definitive deletion")
    # ADR 0102: old copies go only when a new one came, so while backups fail the folder keeps what it has. The copy is
    # done by now, so a problem here is a warning.
    if args.keep and copied:
        try:
            for name in remove_old_copies(Path(args.folder), args.keep):
                _out(f"Removed {name}: the backup folder keeps the newest {args.keep} (LYRVEIL_BACKUP_KEEP)")
        except BackupError as error:
            _out(f"WARNING  {error}")
    return EXIT_OK


def command_restore_check(args: argparse.Namespace, _data_root: Path, _now: datetime) -> int:
    path = Path(args.file)
    manifest = check_backup(path)
    _out(
        f"PASS     {path.name}: {len(manifest.files)} files match the manifest; created {manifest.created_at} by"
        f" version {manifest.app_version}, schema revision {manifest.schema_revision}"
    )
    return EXIT_OK


def command_restore(args: argparse.Namespace, data_root: Path, now: datetime) -> int:
    path = Path(args.file)
    previous, manifest = restore_backup(path, data_root, now)
    _out(f"Restored {len(manifest.files)} files from {path.name}. The previous data is in {previous.name}/.")
    return EXIT_OK


def _engine(data_root: Path) -> Engine:
    """Returns the engine of the data volume's database. Raises CliError when the database does not exist, so a drain
    never creates an empty one."""
    database = data_root / DATABASE_PATH
    if not database.is_file():
        raise CliError(f"{DATABASE_PATH} does not exist, so no job can run.")
    return create_database_engine(database)


def _orchestrator() -> OrchestratorClient:
    """Returns the control API client with the token of the backend's environment. Raises CliError, naming the
    variable and never its value, when the settings are invalid."""
    try:
        return OrchestratorClient(load_settings().control_token)
    except SettingsError as error:
        raise CliError(str(error)) from error


def _whole_number(value: str) -> int:
    number = int(value)
    if number < 0:
        raise ValueError("a number of seconds or of copies cannot be negative")
    return number


def command_drain(args: argparse.Namespace, data_root: Path, _now: datetime) -> int:
    engine = _engine(data_root)
    try:
        result = drain_queue(engine, JobQueue(), args.timeout)
    except SQLAlchemyError as error:
        raise CliError(f"The job queue could not be paused: {type(error).__name__}") from error
    finally:
        engine.dispose()
    if not result.drained:
        raise CliError(
            f"Queue drain: {result.running} job(s) still running after {args.timeout} s. The queue stays paused, and"
            " the next start recovers them."
        )
    _out(f"PASS     Queue drain: the job queue is paused and no job is running (waited {result.waited_s:.0f} s)")
    return EXIT_OK


def command_drain_gpu(args: argparse.Namespace, _data_root: Path, _now: datetime) -> int:
    try:
        status = drain_gpu(_orchestrator(), args.timeout)
    except OrchestratorUnavailableError as error:
        raise CliError("Runtime release: the orchestrator did not answer, so it holds no runtime now.") from error
    if status.state == "ERROR":
        raise CliError("Runtime release: the orchestrator is in ERROR; docker compose stop stops the runtimes.")
    if status.state != "IDLE":
        raise CliError(f"Runtime release: the GPU is still {status.state} after {args.timeout} s.")
    _out("PASS     Runtime release: the runtime is stopped and the release of the GPU memory is verified")
    return EXIT_OK


def command_resume(_args: argparse.Namespace, data_root: Path, _now: datetime) -> int:
    engine = _engine(data_root)
    try:
        resume_queue(engine, JobQueue())
    except SQLAlchemyError as error:
        raise CliError(f"The job queue could not be resumed: {type(error).__name__}") from error
    finally:
        engine.dispose()
    _out("PASS     Queue: the job queue is resumed")
    try:
        _orchestrator().resume()
    except (CliError, OrchestratorUnavailableError):
        # The drain lives in the orchestrator's memory, so its next start leaves it in any case.
        _out("WARNING  GPU: the orchestrator did not answer; it leaves the drain when it starts again")
        return EXIT_OK
    _out("PASS     GPU: the orchestrator left the drain")
    return EXIT_OK


class _Parser(argparse.ArgumentParser):
    # argparse exits with 2 on a usage error, which docs/operations.md reserves for a failed preflight.
    def error(self, message: str) -> NoReturn:
        raise CliError(f"{self.prog}: {message}")


Handler = Callable[[argparse.Namespace, Path, datetime], int]


def _parser() -> _Parser:
    parser = _Parser(prog="lyrveil.cli", description="Maintenance commands of the Lyrveil backend.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("backup").set_defaults(handler=command_backup)
    export = commands.add_parser("export-backups")
    export.add_argument("folder")
    export.add_argument("--keep", type=_whole_number, default=0, metavar="N")
    export.add_argument("--copy-only", action="store_true")
    export.set_defaults(handler=command_export)
    for name, handler in (("restore-check", command_restore_check), ("restore", command_restore)):
        command = commands.add_parser(name)
        command.add_argument("file")
        command.set_defaults(handler=handler)
    drains: tuple[tuple[str, Handler, int], ...] = (
        ("drain", command_drain, QUEUE_DRAIN_TIMEOUT_S),
        ("drain-gpu", command_drain_gpu, GPU_DRAIN_TIMEOUT_S),
    )
    for name, drain_handler, default in drains:
        command = commands.add_parser(name)
        command.add_argument("--timeout", type=_whole_number, default=default, metavar="SECONDS")
        command.set_defaults(handler=drain_handler)
    commands.add_parser("resume").set_defaults(handler=command_resume)
    return parser


def run(argv: Sequence[str], data_root: Path = DATA_ROOT, clock: Callable[[], datetime] | None = None) -> int:
    """Runs the command in argv on data_root and returns its exit status. A CliError or a BackupError is printed as
    a FAILURE line."""
    try:
        args = _parser().parse_args(list(argv))
        handler: Handler = args.handler
        return handler(args, data_root, (clock or _utc_now)())
    except (CliError, BackupError) as error:
        print(f"FAILURE  {error}", file=sys.stderr, flush=True)
        return EXIT_FAILURE


def _utc_now() -> datetime:
    return datetime.now(UTC)


def main() -> int:
    """Runs the command of the process arguments on /data."""
    return run(sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
