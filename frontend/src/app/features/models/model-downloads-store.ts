// The download of models from the app: the open one, what can be downloaded, and the commands (ADR 0107).
import { Injectable, computed, inject, signal } from '@angular/core';
import { Observable, Subscription, firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { EventsSocket } from '../../core/realtime/events-socket';
import { DOWNLOAD_STATES, DownloadOverview, DownloadableProfile, ModelDownload, isEnded } from './model-downloads.model';

const PATH = '/settings/models/download';

/**
 * Holds what every view of a model download shows: **Modelli AI**, the line of the shell and the cards that offer a
 * download. It is reference-counted like `ResourcesStore`: each view calls `acquire` when it appears and `release` when
 * it goes. While somebody holds it, the store follows the `model.download` event and reads the overview again after a
 * resync. Each `acquire` reads it as well, because a PowerShell command changes the files without an event.
 *
 * The event carries the download alone. When it ends, changes its models or finishes one of them, the profiles have a
 * new state too, so the store reads the overview again. An event that arrives while a request is under way is kept over
 * the download in the answer: a change of state is always told by an event, so the last event is never wrong for long.
 *
 * The commands run one at a time and answer whether the server accepted them. A refusal sets `actionError` and is
 * followed by a read, because a download can be open although its start was not confirmed (503).
 */
@Injectable({ providedIn: 'root' })
export class ModelDownloadsStore {
  private readonly api = inject(ApiClient);
  private readonly socket = inject(EventsSocket);
  private holders = 0;
  private subscriptions: Subscription[] = [];
  private latestRead = 0;
  private reading = false;
  /** How many events arrived, so that an answer knows whether one overtook it. */
  private events = 0;

  private readonly toldState = signal<ModelDownload | null>(null);
  private readonly profilesState = signal<readonly DownloadableProfile[] | null>(null);
  private readonly availableState = signal<number | null>(null);
  private readonly errorState = signal<ApiError | null>(null);
  private readonly actionErrorState = signal<ApiError | null>(null);
  private readonly busyState = signal(false);

  /** The last download told: the open one, or the one that ended last while the store followed it. */
  readonly told = this.toldState.asReadonly();
  /** The open download, also a paused or a failed one, or null. */
  readonly open = computed(() => {
    const told = this.toldState();
    return told === null || isEnded(told) ? null : told;
  });
  /** Every catalog profile, or null until the first answer. */
  readonly profiles = this.profilesState.asReadonly();
  /** The models that a chat needs and that are not there, in the order of the catalog. Empty until the first answer. */
  readonly missing = computed(() =>
    (this.profilesState() ?? []).filter((one) => one.needed && one.runs_here && one.state !== 'verified'),
  );
  /** The ids of the missing models of the voice messages. A change of it can change what the voice can do. */
  readonly missingSpeech = computed(() =>
    (this.profilesState() ?? [])
      .filter((one) => one.kind === 'speech' && one.state !== 'verified')
      .map((one) => one.id)
      .join(' '),
  );
  /** The bytes a download may use, or null when they are not known. */
  readonly available = this.availableState.asReadonly();
  /** The failure of the last read, or null. The values before it stay. */
  readonly error = this.errorState.asReadonly();
  /** The failure of the last command, or null. */
  readonly actionError = this.actionErrorState.asReadonly();
  /** A command is on its way to the server. */
  readonly busy = this.busyState.asReadonly();

  /** Adds a holder. The first one starts following the events. Reads the overview, unless a read is under way. */
  acquire(): void {
    this.holders += 1;
    if (this.holders === 1) {
      this.socket.connect();
      this.subscriptions = [
        this.socket.on('model.download').subscribe((event) => this.receive(event.data['download'])),
        this.socket.resync$.subscribe(() => void this.refresh()),
      ];
    }
    if (!this.reading) {
      void this.refresh();
    }
  }

  /** Removes a holder. The last one stops the following; the values stay for the next first paint. */
  release(): void {
    if (this.holders === 0) {
      return;
    }
    this.holders -= 1;
    if (this.holders === 0) {
      for (const subscription of this.subscriptions) {
        subscription.unsubscribe();
      }
      this.subscriptions = [];
    }
  }

  /** The catalog profile with this identifier, or undefined for a custom one and until the first answer. */
  profile(id: string): DownloadableProfile | undefined {
    return this.profilesState()?.find((profile) => profile.id === id);
  }

  /** Reads the overview now. An answer that a newer read or a command overtook is dropped. */
  async refresh(): Promise<void> {
    const ticket = ++this.latestRead;
    const events = this.events;
    this.reading = true;
    try {
      const overview = await firstValueFrom(this.api.get<DownloadOverview>(PATH));
      if (ticket === this.latestRead) {
        this.apply(overview, events);
      }
    } catch (failure) {
      if (ticket === this.latestRead) {
        this.errorState.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.latestRead) {
        this.reading = false;
      }
    }
  }

  /** Downloads the profiles one after the other. The caller showed their licenses and the user accepted them. */
  start(ids: readonly string[]): Promise<boolean> {
    return this.command(() => this.api.post<DownloadOverview>(PATH, { profiles: ids, accept_licenses: true }));
  }

  pause(): Promise<boolean> {
    return this.command(() => this.api.post<DownloadOverview>(`${PATH}/pause`));
  }

  /** Goes on after a pause, an interruption or a failure. */
  resume(): Promise<boolean> {
    return this.command(() => this.api.post<DownloadOverview>(`${PATH}/resume`));
  }

  /** Closes the download. The server deletes the unfinished files and keeps the finished models. */
  cancel(): Promise<boolean> {
    return this.command(() => this.api.delete<DownloadOverview>(PATH));
  }

  clearActionError(): void {
    this.actionErrorState.set(null);
  }

  private async command(request: () => Observable<DownloadOverview>): Promise<boolean> {
    if (this.busyState()) {
      return false;
    }
    this.busyState.set(true);
    this.actionErrorState.set(null);
    const events = this.events;
    try {
      this.apply(await firstValueFrom(request()), events);
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      void this.refresh();
      return false;
    } finally {
      this.busyState.set(false);
    }
    if (this.reading) {
      // That read may have seen the state before the command.
      void this.refresh();
    }
    return true;
  }

  private apply(overview: DownloadOverview, events: number): void {
    this.profilesState.set(overview.profiles);
    this.availableState.set(overview.available_bytes);
    this.errorState.set(null);
    if (events !== this.events) {
      return;
    }
    // Without an open download, one that ended stays told: only the event says how it ended.
    this.toldState.update((told) => overview.download ?? (told !== null && isEnded(told) ? told : null));
  }

  private receive(data: unknown): void {
    const download = data === null ? null : readDownload(data);
    if (download === undefined) {
      return;
    }
    this.events += 1;
    const before = milestone(this.toldState());
    this.toldState.set(download);
    if (milestone(download) !== before) {
      void this.refresh();
    }
  }
}

/** Returns the download of an event, or undefined for something that is not one. */
function readDownload(data: unknown): ModelDownload | undefined {
  const download = data as Partial<ModelDownload> | undefined;
  const known = DOWNLOAD_STATES.some((state) => state === download?.state) && Array.isArray(download?.profiles);
  return known ? (download as ModelDownload) : undefined;
}

/** What changes the profiles of the overview: which models the download has, which of them are there, and its end. */
function milestone(download: ModelDownload | null): string {
  if (download === null) {
    return '';
  }
  const models = download.profiles.map((item) => `${item.id}:${item.state === 'ready'}`).join(' ');
  return `${isEnded(download) ? download.state : 'open'} ${models}`;
}
