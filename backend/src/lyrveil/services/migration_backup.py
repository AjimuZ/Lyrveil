"""The backup that a start makes before it migrates the database: without a backup there is no migration.

docs/operations.md (Backup and restore) and ADR 0102. `main` calls it before upgrade_to_head, when nothing else uses the
data yet.
"""

from pathlib import Path

from sqlalchemy import Engine

from lyrveil.logs import get_logger
from lyrveil.persistence.migrations import known_revisions, migration_state
from lyrveil.services.backup_archive import BackupError
from lyrveil.services.backups import BackupFailure, BackupService, failure_reason

_NEWER_DATABASE = (
    "The database comes from a newer version of Lyrveil, which this one cannot read. Nothing was changed. Update"
    " Lyrveil (git pull, then setup.cmd -Rebuild), then run start.cmd again."
)
_NO_BACKUP = (
    "This version must change the database, and the backup before the change could not be made. Nothing was changed."
    " {advice}, then run start.cmd again. Cause: {cause}"
)
_FREE_SPACE = "There is no space left: free some on the Windows drive that holds Docker's data"
_SOLVE_CAUSE = "Solve the cause (docs/operations.md, Troubleshooting)"

logger = get_logger(__name__)


class MigrationRefusedError(Exception):
    """The database must not be migrated now. The message tells the person who runs start.cmd why and what to do. Like
    the one of a BackupError, it can name a file of the data volume, never its content."""


def back_up_before_migration(engine: Engine, backups: BackupService) -> Path | None:
    """Makes sure that a backup holds the data as it is now when the database waits for a migration, and returns its
    path. Returns None when the database is new, empty or up to date.

    Raises MigrationRefusedError, with the data unchanged, when the backup cannot be made and when the database is at a
    revision that this version does not know. What a start cut during its backup left behind is deleted first, so it
    does not take the space of the next one.
    """
    state = migration_state(engine)
    if state.current is None or state.up_to_date:
        return None
    if state.current not in known_revisions():
        raise MigrationRefusedError(_NEWER_DATABASE)
    # start.cmd waits longer when it finds this event in the log of a start that goes on (Lifecycle.psm1).
    logger.info("migration_backup_started")
    try:
        backups.clear_unfinished()
        return backups.keep_current()
    except (BackupError, OSError) as error:
        advice = _FREE_SPACE if failure_reason(error) is BackupFailure.DISK_FULL else _SOLVE_CAUSE
        raise MigrationRefusedError(_NO_BACKUP.format(advice=advice, cause=error)) from error
