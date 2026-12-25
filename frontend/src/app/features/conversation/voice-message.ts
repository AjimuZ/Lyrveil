// What a message with a sound means for the chat: what its bubble plays, and why a recording has no text.
import type { TextKey } from '../../core/i18n/translator';
import type { VoiceTake } from '../../core/audio/wav-encoder';
import { Message, voiceUrl } from './conversation.model';

/** A sound as `lyr-voice-note` draws it. */
export interface VoiceView {
  /** Names the sound for the player. */
  readonly id: string;
  /** Its address, or the recording itself before it is sent. Null while the voice is being made. */
  readonly sound: string | Blob | null;
  readonly durationMs: number;
  /** 64 peaks, 0 to 100, or none. */
  readonly waveform: readonly number[];
  /** A generated voice says so in its bubble. */
  readonly synthesized: boolean;
}

/** Whether the user recorded the message: its text is a transcript, which can be missing. */
export function isRecording(message: Message): boolean {
  return message.voice?.source === 'recorded';
}

/**
 * Whether a recording has no text and waits for the user: its transcription failed, or it is still queued with no job
 * left to finish it. The server takes both again, transcribed once more or typed.
 */
export function lacksTranscript(message: Message): boolean {
  return (
    isRecording(message) &&
    (message.status === 'failed' || (message.status === 'queued' && typeof message.job_id !== 'string'))
  );
}

/** Why a recording has no text, by the `error_code` of its voice (docs/api.md, Voice messages). */
const REASONS: Readonly<Record<string, TextKey>> = {
  TRANSCRIPT_EMPTY: 'conv.voice.noText.empty',
  SPEECH_UNAVAILABLE: 'conv.voice.noText.unavailable',
  SPEECH_MODEL_MISSING: 'conv.voice.noText.noModel',
  SPEECH_TIMEOUT: 'conv.voice.noText.timeout',
  AUDIO_UNREADABLE: 'conv.voice.noText.unreadable',
  CONTENT_POLICY_BLOCKED: 'conv.voice.noText.blocked',
  REAL_PERSON_REFUSED: 'conv.voice.noText.realPerson',
  JOB_CANCELLED: 'conv.voice.noText.stopped',
  JOB_INTERRUPTED: 'conv.voice.noText.interrupted',
};
/** The reasons that a second transcription of the same sound meets again: only typing the text helps. */
const FINAL: ReadonlySet<string> = new Set(['AUDIO_UNREADABLE', 'CONTENT_POLICY_BLOCKED', 'REAL_PERSON_REFUSED']);

/** The sentence that says why `message` has no text. Only for a message that `lacksTranscript`. */
export function noTranscriptReason(message: Message): TextKey {
  if (message.status === 'queued') {
    return 'conv.voice.noText.interrupted';
  }
  return REASONS[message.voice?.error_code ?? ''] ?? 'conv.voice.noText.failed';
}

/** Whether transcribing the same sound again can give a text. */
export function canTranscribeAgain(message: Message): boolean {
  return lacksTranscript(message) && !FINAL.has(message.voice?.error_code ?? '');
}

/** The view of each message, made once: while a reply streams the rows are made again at every frame. */
const views = new WeakMap<Message, VoiceView>();

/** A recording that the server has not, as the bubble and the preview play it: from the memory of this page. */
export function takeView(id: string, take: VoiceTake): VoiceView {
  return { id, sound: take.wav, durationMs: take.durationMs, waveform: take.waveform, synthesized: false };
}

/** What the bubble of `message` plays, or null: no sound, or a voice that could not be made. */
export function voiceView(message: Message): VoiceView | null {
  const { voice } = message;
  if (voice === null || voice === undefined) {
    return null;
  }
  const synthesized = voice.source === 'synthesized';
  if (synthesized && voice.status === 'failed') {
    return null;
  }
  const known = views.get(message);
  if (known !== undefined) {
    return known;
  }
  const view: VoiceView = {
    id: voice.id,
    sound: synthesized && voice.status === 'queued' ? null : voiceUrl(voice.id),
    durationMs: voice.duration_ms ?? 0,
    waveform: voice.waveform,
    synthesized,
  };
  views.set(message, view);
  return view;
}
