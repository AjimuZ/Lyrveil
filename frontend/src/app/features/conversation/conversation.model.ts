// Shapes of the message routes and message events. The committed OpenAPI document does not hold these routes yet;
// once `backend/openapi.json` is regenerated, replace these interfaces with the generated types.
import type { ApiError } from '../../core/api/api-error';
import type { VoiceTake } from '../../core/audio/wav-encoder';
import type { VoiceReplies } from '../settings/app-settings.model';

/** The lifecycle of a message. A reply is `queued`, then `streaming`, then ends `complete`, `failed` or `interrupted`. */
export type MessageStatus = 'queued' | 'streaming' | 'complete' | 'failed' | 'interrupted';

export type MessageAuthor = 'user' | 'character' | 'system';

/**
 * The sound of a voice message (docs/api.md, Voice messages): `recorded` by the user, with the transcript as the text of
 * the message, or `synthesized` from the text of a character. A recording plays in every status, which tells how its
 * transcript stands; a synthesized voice plays once it is `ready`.
 */
export interface Voice {
  readonly id: string;
  readonly source: 'recorded' | 'synthesized';
  readonly status: 'queued' | 'ready' | 'failed';
  readonly duration_ms: number | null;
  /** 64 peaks, 0 to 100, or none while there is no sound. */
  readonly waveform: readonly number[];
  /** The transcript lacks some of the recording. */
  readonly truncated: boolean;
  readonly error_code: string | null;
}

/** One message as REST and the `message.*` events carry it. `content` is the active variant's text. */
export interface Message {
  readonly id: string;
  readonly conversation_id: string;
  readonly seq: number;
  readonly author: MessageAuthor;
  /** The character that writes or wrote it; null (or absent) for the user and the system. */
  readonly character_id?: string | null;
  readonly kind: string;
  readonly status: MessageStatus;
  readonly read_state: string | null;
  readonly active_variant_id: string | null;
  readonly content: string;
  readonly variant_count: number;
  readonly edited_at: string | null;
  readonly created_at: string;
  /** The image of the active variant, once drawn; null or absent for a message with none. */
  readonly image_id?: string | null;
  /** The job that still produces the message, which `POST /jobs/{id}/cancel` stops; null or absent once it is final. */
  readonly job_id?: string | null;
  /** The sound of a voice message; null or absent for every other message. */
  readonly voice?: Voice | null;
}

/** `items` ascend by `seq`; `next_before_seq` is the `before_seq` of the next older page, null at the start. */
export interface MessagePage {
  readonly items: readonly Message[];
  readonly next_before_seq: number | null;
}

/** The answer of `GET /conversations/{id}/search`: the `seq` of every message that matches, ascending. */
export interface MessageSearch {
  readonly seqs: readonly number[];
}

/** The answer of `POST /conversations/{id}/messages`. */
export interface SendResult {
  readonly message: Message;
  readonly reply: Message;
  /** In a group, the replies after `reply`, in the order in which they are written; else empty (or absent). */
  readonly others?: readonly Message[];
}

/** The answer of the routes that take a voice message, or its text. A message that gets no reply yet has a null one. */
export interface NoteResult {
  readonly message: Message;
  readonly reply: Message | null;
  /** As in `SendResult`. */
  readonly others?: readonly Message[];
}

/**
 * A photo that the character offers (`image.proposed`, ADR 0117). While it is `pending` it waits for **Sì** or **No**;
 * nothing is drawn before a yes. `scene` is what the photo would show, in the language of the chat.
 */
export interface ImageProposal {
  readonly id: string;
  readonly conversation_id: string;
  /** The message after which it was offered. */
  readonly message_id: string;
  readonly scene: string;
  readonly reason: string;
  readonly status: 'pending' | 'accepted' | 'rejected' | 'expired';
  /** The job that draws the photo, once it is accepted. */
  readonly job_id: string | null;
  readonly created_at: string;
  readonly decided_at: string | null;
}

/** The answer of `POST /messages/{id}/voice`: the message, whose `voice` is being made or was there already. */
export interface SpokenResult {
  readonly message: Message;
}

/** The answer of `GET /voice`: the two settings, and whether each of the two models can work now (docs/api.md). */
export interface VoiceAbilities {
  readonly enabled: boolean;
  readonly replies: VoiceReplies;
  readonly transcription_ready: boolean;
  readonly speech_ready: boolean;
}

/** The languages of a chat that a character's voice can speak; in any other every reply stays written (ADR 0095). */
export const SPOKEN_LANGUAGES: ReadonlySet<string> = new Set(['it', 'en']);

/** Where the sound of a voice message is served from, by the id of its `voice`. */
export const voiceUrl = (voiceId: string): string => `/media/voice/${encodeURIComponent(voiceId)}`;

/** Where the thumbnail of a generated image is served from; the file is on disk, so it loads with ComfyUI off. */
export const imageThumbnailUrl = (imageId: string): string => `/media/images/${encodeURIComponent(imageId)}/thumbnail`;
export const imageOriginalUrl = (imageId: string): string => `/media/images/${encodeURIComponent(imageId)}/original`;

/** The ready directions for a new version of a reply (ADR 0101), as the API names them. */
export type DirectionChoice = 'shorter' | 'longer' | 'sweeter' | 'ironic' | 'new_topic';

/** The body of `POST /messages/{id}/regenerate`: a ready direction, or one in the user's own words. */
export type Direction = { readonly choice: DirectionChoice } | { readonly text: string };

/** The longest direction the server takes from the user. */
export const MAX_DIRECTION_CHARS = 200;

/** The answer of `POST /messages/{id}/regenerate`. */
export interface RegenerateResult {
  readonly message: Message;
  readonly variant_id: string;
}

export interface Variant {
  readonly id: string;
  readonly message_id: string;
  readonly variant_no: number;
  readonly content: string;
  readonly source: string;
  readonly status: MessageStatus;
  readonly created_at: string;
}

export interface VariantList {
  readonly items: readonly Variant[];
}

/** The answer of `POST /conversations/{id}/members/{characterId}/speak`: the reply that the character writes now. */
export interface TurnResult {
  readonly reply: Message;
}

/** The longest text the server accepts in one message. */
export const MAX_MESSAGE_CHARS = 8000;

/** How many messages of the characters of a group can follow one of the user; the server refuses to add another. */
export const MAX_ROUND_REPLIES = 12;

/** A message the user sent that the server has not confirmed yet, or whose send failed and can be retried. */
export interface PendingSend {
  readonly clientMessageId: string;
  /** The text, or '' for a recording. */
  readonly content: string;
  /** The recording that is sent, with the share of it that has left, 0 to 1. Absent for a text. */
  readonly voice?: { readonly take: VoiceTake; readonly sent: number };
  readonly state: 'sending' | 'failed';
  /** Why the last attempt failed; null while it is still sending. */
  readonly error: ApiError | null;
  readonly createdAt: string;
}
