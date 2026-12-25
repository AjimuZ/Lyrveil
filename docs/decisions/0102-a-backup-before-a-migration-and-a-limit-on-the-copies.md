# ADR 0102: A backup before a migration, and a limit on the copies in Windows

Status: accepted (2026-12-24). Amends: the export of [ADR 0029](0029-windows-operation-with-docker-volumes.md), which
kept every copy. Follows [ADR 0089](0089-backups-from-the-data-page.md).

## Context
- The operations document said that the backend makes a backup before migrations. No code did it. A start migrated the
  database at once, and the way back was the last daily backup, up to a day old.
- `start.cmd` and `stop.cmd` copy each backup of the volume to a Windows folder. Nothing removed the old copies, except
  after a definitive deletion. A backup holds every photo, so a daily one fills the disk in some months.
- Docker starts the backend again when it stops with an error. A backup for each try would push the older ones out of
  the newest 7 in a few minutes.

## Decision
- **No migration without a backup.** When the database is at an older revision, the start writes a backup before it
  migrates. A new, empty or current database gets none. If the backup cannot be written, the backend stops with status
  69 and says what to do, and the database stays as it was. A database at a revision that the application does not know
  stops the start too, with the advice to update.
- **One backup for the same data.** Before it writes, the start compares the data with the newest backup, by the size
  and SHA-256 of each file. When they are the same and that backup passes its check, it keeps it. So a migration that
  fails at each start leaves one backup.
- **An ordinary backup.** `BackupService` writes it, behind the lock of ADR 0089. It counts as the backup of the day and
  among the newest 7, and the usual commands copy and restore it.
- **`start.cmd` waits.** The backend logs `migration_backup_started`. While the last run has that event and has not
  given up, start waits again, six times 120 s in all. The health check of the backend counts failures only after 15
  minutes, so Docker does not call it unhealthy during the copy.
- **The Windows folder keeps the newest 14.** `LYRVEIL_BACKUP_KEEP` in `.env` changes the number; 0 keeps every copy.
  - Only files named `lyrveil-<UTC time>.tar` count and are deleted. Each one is named in the output.
  - Old copies go only after a new one came. While backups fail, the folder keeps what it has.
  - Nothing is deleted unless one of the copies that stay passes `restore-check`.
  - A backup of the volume that is older than the ones that stay is not copied, or each start would copy it and delete
    it again.

## Alternatives
- A copy of the database file alone. Rejected: a second format, which `restore` does not read.
- Pre-migration backups with a count of their own. Rejected: another rule to know. In the Windows folder one stays for
  two weeks of daily backups.
- A migration that goes on with a warning when there is no space. Rejected: nobody reads the warning before the data
  has changed.
- A limit by age or by size. Rejected: after a month without Lyrveil an age limit would delete everything old at the
  first start, and a size limit does not say how many days it covers.
- The limit in the script instead of the backend's command. Rejected: only the backend can tell a backup that can be
  restored.

## Consequences
- The first start after an update that changes the database takes longer, some minutes with many photos, and needs free
  space for one more backup.
- A folder with more than 14 copies loses the older ones at the first new backup. To keep them, set the number before
  the update, or move them to another folder.
- With `LYRVEIL_LOG_LEVEL` above `INFO` the event is not logged. Start then waits only 120 s and fails, while the
  backend goes on. The next start finds it ready.
- A backend that runs and never answers is reported after 120 s instead of one minute.
- Tests: T-DCK-15. They passed on 2026-12-25, but the `docker` part has not run.
