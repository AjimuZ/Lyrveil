// The /backups document of docs/api.md (Jobs, scheduling, notifications, settings, data). Kept by hand until the
// OpenAPI document includes the data routes.

/** One backup of the data volume. `stale` is true when something was deleted for good after it was written. */
export interface StoredBackup {
  readonly name: string;
  readonly created_at: string;
  readonly bytes: number;
  readonly stale: boolean;
}

/** `GET` and `POST /backups`: the backups newest first, whether one is being written, and why the last one failed. */
export interface BackupList {
  readonly items: readonly StoredBackup[];
  readonly running: boolean;
  readonly failure: 'disk_full' | 'failed' | null;
}
