// Backup state of the Dati screen: the list of GET /backups, and a backup that is started and followed to its end.
import { DestroyRef, Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { BackupList } from './backups.model';

/** How often the list is read while a backup is being written: no event tells when it ends. */
export const BACKUP_POLL_MS = 2000;

/**
 * Holds what **Dati** shows; the screen provides it, so it stops with the screen. A backup can take longer than a
 * request may, so `POST /backups` only starts it, and the store reads the list every BACKUP_POLL_MS until `running`
 * is false. This also follows a backup that the daily rule or another tab started. A read that a newer read or an
 * accepted start overtook is dropped. A failed read keeps the last list and sets `error`; a refused start sets
 * `actionError`.
 */
@Injectable()
export class BackupsStore {
  private readonly api = inject(ApiClient);
  private timer: ReturnType<typeof setTimeout> | undefined;
  private destroyed = false;
  private latestRead = 0;
  /** True from an accepted start until its backup ends, so only the user's own backup is reported as made. */
  private asked = false;

  private readonly listState = signal<BackupList | null>(null);
  private readonly startingState = signal(false);
  private readonly madeState = signal(false);
  private readonly errorState = signal<ApiError | null>(null);
  private readonly actionErrorState = signal<ApiError | null>(null);

  /** The backups with their state, or null until the first answer. */
  readonly list = this.listState.asReadonly();
  readonly error = this.errorState.asReadonly();
  readonly actionError = this.actionErrorState.asReadonly();
  /** True while a backup is being started or written. */
  readonly busy = computed(() => this.startingState() || (this.listState()?.running ?? false));
  /** True once the backup the user asked for ended well, until the next one. */
  readonly made = this.madeState.asReadonly();

  constructor() {
    inject(DestroyRef).onDestroy(() => {
      this.destroyed = true;
      clearTimeout(this.timer);
    });
  }

  /** Reads the list, and keeps reading it while a backup is being written. Never rejects. */
  async load(): Promise<void> {
    clearTimeout(this.timer);
    const ticket = ++this.latestRead;
    try {
      const list = await firstValueFrom(this.api.get<BackupList>('/backups'));
      if (ticket === this.latestRead) {
        this.show(list);
        this.errorState.set(null);
      }
    } catch (failure) {
      if (ticket === this.latestRead) {
        this.errorState.set(toApiError(failure));
      }
    }
    if (ticket === this.latestRead) {
      this.follow();
    }
  }

  /**
   * Starts a backup, unless one is being written. When the server refuses because another one began meanwhile, the
   * refusal shows and the store follows that one.
   */
  async make(): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.madeState.set(false);
    this.actionErrorState.set(null);
    this.startingState.set(true);
    try {
      const started = await firstValueFrom(this.api.post<BackupList>('/backups'));
      // A read that is still on its way may be from before this backup, so it must not end it.
      this.latestRead += 1;
      this.asked = true;
      this.show(started);
      this.errorState.set(null);
      this.follow();
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      await this.load();
    } finally {
      this.startingState.set(false);
    }
  }

  private show(list: BackupList): void {
    this.listState.set(list);
    if (this.asked && !list.running) {
      this.asked = false;
      this.madeState.set(list.failure === null);
    }
  }

  /** Reads the list again in a while, when a backup is being written and the screen is still there. */
  private follow(): void {
    clearTimeout(this.timer);
    if (!this.destroyed && this.listState()?.running) {
      this.timer = setTimeout(() => void this.load(), BACKUP_POLL_MS);
    }
  }
}
