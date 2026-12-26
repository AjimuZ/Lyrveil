// Shapes of the `/settings/models/download` routes and of the `model.download` event (docs/api.md), and the few questions
// that every view of a download asks. The committed OpenAPI document does not hold these routes yet.

/** Why a download is where it is. `completed` and `cancelled` come only with the event: the download is then over. */
export const DOWNLOAD_STATES = [
  'starting',
  'downloading',
  'checking',
  'paused',
  'interrupted',
  'failed',
  'cancelling',
  'completed',
  'cancelled',
] as const;
export type DownloadState = (typeof DOWNLOAD_STATES)[number];

/** One model of a download. Models are fetched one after the other, in the order of the list. */
export interface DownloadItem {
  readonly id: string;
  readonly display_name: string;
  readonly state: 'waiting' | 'downloading' | 'checking' | 'ready' | 'failed';
  readonly done_bytes: number;
  readonly total_bytes: number;
}

/** The one download that can be open at a time. The speed and the time left are null while they are not known. */
export interface ModelDownload {
  readonly state: DownloadState;
  readonly profiles: readonly DownloadItem[];
  readonly done_bytes: number;
  readonly total_bytes: number;
  readonly bytes_per_second: number | null;
  readonly seconds_left: number | null;
  /** `detail` is the server's own words, in Italian, ready to show. */
  readonly error: { readonly code: string; readonly detail: string } | null;
}

/** A catalog profile as a download sees it. `present_bytes` counts also what an unfinished download left. */
export interface DownloadableProfile {
  readonly id: string;
  /** The speech models and the vision model, which reads a character's look in a picture, are optional. */
  readonly kind: 'text' | 'image' | 'speech' | 'vision';
  /** What a speech model is for: it writes down a voice note, or reads a text aloud. Null for the other kinds. */
  readonly task: 'transcription' | 'speech' | null;
  readonly display_name: string;
  readonly state: 'verified' | 'size_mismatch' | 'missing';
  readonly bytes: number;
  readonly present_bytes: number;
  readonly license: string;
  readonly license_url: string;
  /** The day on which this license of this profile was accepted, or null. */
  readonly license_accepted_on: string | null;
  /** Whether the catalog recommends it for this computer. */
  readonly default: boolean;
  /** Whether this computer has the memory it needs. */
  readonly runs_here: boolean;
  /** Whether a new chat uses it: it is the chosen text model or the chosen image model. */
  readonly needed: boolean;
}

/** What `GET /settings/models/download` and each of its commands answer. */
export interface DownloadOverview {
  readonly download: ModelDownload | null;
  /** The bytes a download may use, or null when they could not be read. */
  readonly available_bytes: number | null;
  readonly profiles: readonly DownloadableProfile[];
}

/** Whether the download is over, so another one can start. */
export function isEnded(download: ModelDownload): boolean {
  return download.state === 'completed' || download.state === 'cancelled';
}

/** Whether something happens without the user: the download starts, fetches or checks. */
export function isWorking(download: ModelDownload): boolean {
  return download.state === 'starting' || download.state === 'downloading' || download.state === 'checking';
}

/** The whole percent of the bytes that are there. Rounded down, so 100 means that nothing is missing. */
export function percentOf(part: { readonly done_bytes: number; readonly total_bytes: number }): number {
  return part.total_bytes > 0 ? Math.floor((Math.min(part.done_bytes, part.total_bytes) / part.total_bytes) * 100) : 0;
}

/** The bytes that a download of the profile still has to fetch. */
export function missingBytes(profile: DownloadableProfile): number {
  return Math.max(0, profile.bytes - profile.present_bytes);
}
