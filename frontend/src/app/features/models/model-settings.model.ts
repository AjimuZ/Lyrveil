// Shapes of the model settings routes. The committed OpenAPI document does not hold these routes yet; once
// `backend/openapi.json` is regenerated, replace these interfaces with the generated types.
import { RenderStyle } from '../chats/chats.model';

export type ModelKind = 'text' | 'image';
/** The places a profile can be in use: the text model, and the image model of each style (ADR 0104). */
export type ProfileSlot = 'text' | RenderStyle;
export type Tier = 'target' | 'reduced';
/** The local state of a profile's file: present with the expected size, present with another size, or absent. */
export type FileState = 'verified' | 'size_mismatch' | 'missing';
/**
 * The quality presets of an image: the larger one, or a smaller and faster one (docs/image-generation.md, Quality
 * presets).
 */
export const IMAGE_QUALITIES = ['alta', 'rapida'] as const;
export type ImageQuality = (typeof IMAGE_QUALITIES)[number];
/** The prompt families a custom text file can use (docs/models.md, Custom profiles). */
export const CUSTOM_TEMPLATES = ['gemma4', 'mistral_v3_tekken', 'chatml'] as const;
export type CustomTemplate = (typeof CUSTOM_TEMPLATES)[number];

/**
 * One profile of `GET /settings/models`. `selectable` says whether it runs on this machine with its file in place;
 * `template` and `quality_evidence` are present on text profiles only, `style` on image profiles only, `sha256` on custom
 * ones only. `download_command` is null once the file is verified and for custom files; the screen offers the download
 * itself (ADR 0107).
 */
export interface ModelProfile {
  readonly id: string;
  readonly display_name: string;
  /** Null for an image profile with several files, whose sizes `bytes` adds up. */
  readonly file: string | null;
  readonly bytes: number;
  readonly license: string | null;
  readonly license_url: string | null;
  readonly min_tier: Tier;
  readonly custom: boolean;
  readonly state: FileState;
  readonly selectable: boolean;
  readonly download_command: string | null;
  readonly sha256?: string;
  readonly template?: string | null;
  readonly quality_evidence?: string | null;
  readonly style?: RenderStyle;
}

/** A file in a model folder that no profile names yet: it can be registered as a custom profile. */
export interface LocalFile {
  readonly kind: ModelKind;
  readonly file: string;
  readonly bytes: number;
}

/** A file to register, as `POST /settings/models/custom` takes it: a text file with its prompt family, a checkpoint with
 * the style it draws. */
export type CustomFile =
  | { readonly kind: 'text'; readonly file: string; readonly template: CustomTemplate }
  | { readonly kind: 'image'; readonly file: string; readonly style: RenderStyle };

export interface ModelSettings {
  readonly tier: Tier;
  /** The profiles in use; `image` draws the anime characters and `realistic_image` the realistic ones. */
  readonly active: { readonly text: string; readonly image: string; readonly realistic_image: string };
  /** The quality of an image whose request names none. */
  readonly image_quality: ImageQuality;
  readonly text: readonly ModelProfile[];
  readonly image: readonly ModelProfile[];
  readonly local_files: readonly LocalFile[];
  /** The launch file's KEY=VALUE pairs, or null when it is missing. */
  readonly launch: Readonly<Record<string, string>> | null;
}

/** A job as `POST /settings/models/apply` and `/custom` answer it. */
export interface QueuedJob {
  readonly id: string;
  readonly kind: string;
  readonly status: string;
  readonly queue_position: number;
}

/** A job as `GET /jobs/{id}` answers it, without the fields the screen does not read. */
export interface JobState {
  readonly id: string;
  readonly status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  readonly error_code: string | null;
  readonly error_detail: string | null;
}
