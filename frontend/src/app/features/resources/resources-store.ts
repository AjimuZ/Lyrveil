// AI resources state: the snapshot of GET /system/resources, kept live by the event WebSocket and a slow poll while
// anything on screen holds it.
import { Injectable, computed, inject, signal } from '@angular/core';
import { Subscription, firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { EventsSocket } from '../../core/realtime/events-socket';
import { LiveGpu, Resources } from './resources.model';

/** How often the snapshot is read while it is held: the card's memory has no event, so it needs a poll. */
export const RESOURCES_POLL_MS = 3000;
/** How long a burst of `gpu.state` events rests before the snapshot is read again. */
export const RESOURCES_EVENT_DELAY_MS = 250;

/**
 * Holds what the AI resources screen, the settings hub and the shell's status block show. It is reference-counted:
 * each view calls `acquire` when it appears and `release` when it goes. The first holder starts the following: a read
 * of the snapshot, `gpu.state` (the state and queue show at once, and a read follows after a short rest), a read after
 * a resync and every RESOURCES_POLL_MS. Releasing the last holder ends all of it, so one view closing never stops the
 * updates another view still shows. A read that a newer one overtook is dropped. A failed read keeps the previous
 * values and sets `error`, which the next good read clears.
 */
@Injectable({ providedIn: 'root' })
export class ResourcesStore {
  private readonly api = inject(ApiClient);
  private readonly socket = inject(EventsSocket);
  private latestRead = 0;
  private holders = 0;
  private subscriptions: Subscription[] = [];
  private pollTimer: ReturnType<typeof setInterval> | undefined;
  private eventTimer: ReturnType<typeof setTimeout> | undefined;

  private readonly snapshotState = signal<Resources | null>(null);
  private readonly liveState = signal<LiveGpu | null>(null);
  private readonly loadingState = signal(true);
  private readonly errorState = signal<ApiError | null>(null);

  readonly snapshot = this.snapshotState.asReadonly();
  /** The latest `gpu.state` event, or null when a read has arrived since. */
  readonly live = this.liveState.asReadonly();
  /** True until the first answer arrives. */
  readonly loading = this.loadingState.asReadonly();
  readonly error = this.errorState.asReadonly();
  /** The GPU state to show: the newest `gpu.state` event until a read replaces it, then the read's; null if unknown. */
  readonly gpuState = computed(() => this.liveState()?.state ?? this.snapshotState()?.gpu?.state ?? null);

  /** Adds a holder. The first one starts following; the others share it. */
  acquire(): void {
    this.holders += 1;
    if (this.holders === 1) {
      this.start();
    }
  }

  /**
   * Removes a holder. The last one stops the poll and the subscriptions; the last values stay for the next first paint.
   * A release without a matching `acquire` does nothing.
   */
  release(): void {
    if (this.holders === 0) {
      return;
    }
    this.holders -= 1;
    if (this.holders === 0) {
      this.stop();
    }
  }

  private start(): void {
    this.stop();
    this.loadingState.set(true);
    this.socket.connect();
    void this.refresh();
    this.subscriptions = [
      this.socket.on('gpu.state').subscribe((event) => {
        const state = event.data['state'];
        const labelKey = event.data['label_key'];
        const queue = event.data['queue'];
        const blocked = event.data['blocked_reason'];
        if (typeof state === 'string') {
          this.liveState.set({
            state,
            labelKey: typeof labelKey === 'string' ? labelKey : null,
            queue: typeof queue === 'number' ? queue : null,
            blockedReason: typeof blocked === 'string' ? blocked : null,
          });
          this.readSoon();
        }
      }),
      this.socket.resync$.subscribe(() => void this.refresh()),
    ];
    this.pollTimer = setInterval(() => void this.refresh(), RESOURCES_POLL_MS);
  }

  private stop(): void {
    for (const subscription of this.subscriptions) {
      subscription.unsubscribe();
    }
    this.subscriptions = [];
    clearInterval(this.pollTimer);
    clearTimeout(this.eventTimer);
  }

  /** Reads the snapshot now. */
  async refresh(): Promise<void> {
    const ticket = ++this.latestRead;
    try {
      const snapshot = await firstValueFrom(this.api.get<Resources>('/system/resources'));
      if (ticket === this.latestRead) {
        this.snapshotState.set(snapshot);
        this.liveState.set(null);
        this.errorState.set(null);
      }
    } catch (failure) {
      if (ticket === this.latestRead) {
        this.errorState.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.latestRead) {
        this.loadingState.set(false);
      }
    }
  }

  private readSoon(): void {
    clearTimeout(this.eventTimer);
    this.eventTimer = setTimeout(() => void this.refresh(), RESOURCES_EVENT_DELAY_MS);
  }
}
