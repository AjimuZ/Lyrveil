# ADR 0089: Backups from the Dati page

Status: accepted (2026-12-24). Follows [ADR 0063](0063-definitive-deletion-and-debug-mode.md), which says when a backup
is stale.

## Context
- **Impostazioni > Dati** was a placeholder. The user could not see whether the daily backup works, nor make one before
  a change, without opening PowerShell.
- A backup is every chat, memory and photo in one file that is not encrypted.
- Its archive is hashed, copied and read again, so it can take minutes with many photos. The frontend's proxy ends a
  request after 60 seconds.
- The archive code was in `cli.py`, which the services already imported.

## Decision
- **Two routes.** `GET /backups` lists the backups of the volume with name, time, size and whether each is stale, and
  tells whether one is being written and why the last one failed. `POST /backups` starts one and answers `202` at once.
  The page reads the list every two seconds until it ends.
- **One at a time.** `BackupService` holds one lock. The daily backup and the page both write through it. A second
  request answers `409 CONFLICT`, and the daily backup leaves the place to the one being written. A backup of the page
  counts as the backup of the day.
- **Stale is shown as it is.** A backup written at or before the last definitive deletion is marked, also when no newer
  one exists. The next backup removes it, as before.
- **No restore, download or deletion from the browser.** The page says where the files are and shows the restore
  command as text.
- **The archive is a service.** `services/backup_archive.py` holds the format and its functions, moved from `cli.py`
  without a change. The command line and `BackupService` use it.

## Alternatives
- An answer only when the backup is written. Rejected: the proxy would cut it, and the page would report a failure for a
  backup that succeeds.
- A `maintenance` job in the queue. Rejected: the queue runs one job at a time, so replies would wait for the archive,
  and the copied database would hold its own running job, which a restore would then start again.
- A download. Rejected: a paired phone could take every chat away in one file. The Windows folder has the same copy.
- A lock on a file, shared with `scripts\lyrveil.cmd backup`. Not needed: that command writes another file name, and
  each archive is checked before it gets its name.

## Consequences
- A backup just made reaches the Windows folder at the next start or stop, or with the backup command. Until then it is
  only in the Docker volume, and the page says so.
- The page cannot tell the real Windows folder: the backend does not read `LYRVEIL_BACKUP_DIR`. It shows the usual one.
- The reason of a failure is kept in memory and is gone after a restart. Only a backup that the stop cut is still
  reported as failed: the next start finds what it left. Without this the page, which was following that backup, would
  read a list where nothing runs and nothing failed, and say that it was made.
- An application that stops waits for a backup being written, within the time Docker gives it. A backup cut there
  leaves entries that the next start removes, as before.
- Tests: the service, the routes, the store and the screen. They were written and have not run.
