// Shapes of the routes of a character's voice (docs/api.md, The voice of a character). The committed OpenAPI document does
// not hold them yet; once it does, replace these interfaces with the generated types.
import type { TextKey } from '../../core/i18n/translator';

export type VoiceEnergy = 'calm' | 'steady' | 'lively';
export type VoiceWarmth = 'cool' | 'neutral' | 'warm';
export type VoiceTone = 'low' | 'medium' | 'bright';
export type VoiceAge = 'young' | 'adult' | 'mature';

/** What a voice and the card have in common: a quality of the voice, as `energy_calm`. */
export type VoiceReason =
  | `energy_${Exclude<VoiceEnergy, 'steady'>}`
  | `warmth_${Exclude<VoiceWarmth, 'neutral'>}`
  | `tone_${Exclude<VoiceTone, 'medium'>}`
  | `age_${VoiceAge}`;

/** One of the ten voices, as it is for one character. */
export interface OfferedVoice {
  /** `F1` to `F5`, `M1` to `M5`. */
  readonly voice: string;
  readonly gender: 'female' | 'male';
  readonly energy: VoiceEnergy;
  readonly warmth: VoiceWarmth;
  readonly tone: VoiceTone;
  readonly age: VoiceAge;
  readonly reasons: readonly VoiceReason[];
  /** The other characters that speak with it. */
  readonly used_by: readonly { readonly id: string; readonly name: string }[];
}

/** The answer of `GET` and `PUT /characters/{id}/voice`. */
export interface CharacterVoices {
  /** Null until the character has spoken or the user has chosen. */
  readonly current: { readonly voice: string; readonly speed: number; readonly chosen_by: 'rules' | 'user' } | null;
  readonly suggested: { readonly voice: string; readonly speed: number };
  /** All ten, the one that suits the character best first. */
  readonly voices: readonly OfferedVoice[];
}

/** The body of a choice and of a preview. Without `speed` the character keeps the one it has. */
export interface VoiceChoice {
  readonly voice: string;
  readonly speed?: number;
}

/** The words for how a voice sounds. The middle of a scale says little, so only the energy and the age name theirs. */
const QUALITY_TEXT: Readonly<Record<string, TextKey>> = {
  energy_calm: 'profile.voice.calm',
  energy_steady: 'profile.voice.steady',
  energy_lively: 'profile.voice.lively',
  warmth_warm: 'profile.voice.warm',
  warmth_cool: 'profile.voice.cool',
  tone_low: 'profile.voice.low',
  tone_bright: 'profile.voice.bright',
  age_young: 'profile.voice.young',
  age_adult: 'profile.voice.adult',
  age_mature: 'profile.voice.mature',
};

/** How `voice` sounds, as catalog texts: its energy, warmth, tone and age, in this order. */
export function qualitiesOf(voice: OfferedVoice): TextKey[] {
  return textsOf([`energy_${voice.energy}`, `warmth_${voice.warmth}`, `tone_${voice.tone}`, `age_${voice.age}`]);
}

/** The catalog texts of `qualities`. One without a text is left out. */
export function textsOf(qualities: readonly string[]): TextKey[] {
  return qualities.map((quality) => QUALITY_TEXT[quality]).filter((key) => key !== undefined);
}

/** The speeds that the user can choose. The rules can give one between them, which shows as the nearest. */
export const VOICE_SPEEDS = [
  { value: 0.9, label: 'profile.voice.slow' },
  { value: 1, label: 'profile.voice.normal' },
  { value: 1.1, label: 'profile.voice.fast' },
] as const satisfies readonly { readonly value: number; readonly label: TextKey }[];

/** The step of VOICE_SPEEDS nearest to `speed`. */
export function nearestSpeed(speed: number): number {
  const distance = (step: number): number => Math.abs(step - speed);
  return VOICE_SPEEDS.map((step) => step.value).reduce((best, step) => (distance(step) < distance(best) ? step : best));
}
