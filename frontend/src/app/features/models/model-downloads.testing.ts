// Builders for the specs of a model download: the answers of `/settings/models/download` and the event frames.
import { SocketLike } from '../../core/realtime/events-socket';
import { DownloadItem, DownloadOverview, DownloadableProfile, ModelDownload } from './model-downloads.model';

export const GIGABYTE = 1024 ** 3;

/** A catalog profile that is not there yet, with the terms of a permissive license. */
export function downloadable(id: string, overrides: Partial<DownloadableProfile> = {}): DownloadableProfile {
  return {
    id,
    kind: 'text',
    task: null,
    display_name: `Profilo ${id}`,
    state: 'missing',
    bytes: 4 * GIGABYTE,
    present_bytes: 0,
    license: 'Apache-2.0',
    license_url: `https://example.test/${id}`,
    license_accepted_on: null,
    default: false,
    runs_here: true,
    needed: false,
    ...overrides,
  };
}

export function item(id: string, overrides: Partial<DownloadItem> = {}): DownloadItem {
  return {
    id,
    display_name: `Profilo ${id}`,
    state: 'downloading',
    done_bytes: GIGABYTE,
    total_bytes: 4 * GIGABYTE,
    ...overrides,
  };
}

/** A download of one model, a quarter of the way. */
export function download(overrides: Partial<ModelDownload> = {}): ModelDownload {
  return {
    state: 'downloading',
    profiles: [item('piccolo')],
    done_bytes: GIGABYTE,
    total_bytes: 4 * GIGABYTE,
    bytes_per_second: null,
    seconds_left: null,
    error: null,
    ...overrides,
  };
}

export function overview(overrides: Partial<DownloadOverview> = {}): DownloadOverview {
  return { download: null, available_bytes: 100 * GIGABYTE, profiles: [downloadable('piccolo')], ...overrides };
}

/** The event socket of a spec: it sends nothing and hands the frames of `tell` to the client. */
export class TestSocket implements SocketLike {
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;
  private id = 0;

  send(): void {
    // The server side is not simulated.
  }

  close(): void {
    // Nothing to release.
  }

  /** Delivers a `model.download` event. */
  tell(told: ModelDownload | null): void {
    this.receive({ v: 1, id: ++this.id, type: 'model.download', ts: '2026-11-07T10:00:00Z', data: { download: told } });
  }

  /** Delivers `resync.required`, as after a gap in the events. */
  resync(): void {
    this.receive({ v: 1, id: ++this.id, type: 'resync.required' });
  }

  receive(frame: object): void {
    this.onmessage?.({ data: JSON.stringify(frame) } as MessageEvent);
  }
}
