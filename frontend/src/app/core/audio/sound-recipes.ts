// The sound effects as recipes: which notes each one has, how loud they may be and how often they are heard.

/**
 * The moments that have a sound. `sent`: something of the user leaves. `received`: a reply, or the offer of a photo, in
 * the chat on screen. `photo`: a photo there. `arrived`: a message in a chat that is not on screen. `alert`: something in
 * the chat on screen went wrong, or a recording ended by itself.
 */
export type SoundName = 'sent' | 'received' | 'arrived' | 'photo' | 'alert';

/** One note, as a small glass bell plays it: it rises at once and fades to nothing. */
export interface Note {
  /** When it starts and how long it rings, in seconds from the start of the sound. */
  readonly at: number;
  readonly seconds: number;
  /** In hertz. With `glideTo` the pitch moves there while the note rings. */
  readonly pitch: number;
  readonly glideTo?: number;
  /** From 0 to 1, of the volume that the user chose. */
  readonly level: number;
}

/**
 * The five sounds are one family: fourths, fifths and one major chord in the middle of what a phone can play, rising for
 * what comes and falling only for what goes wrong. None lasts 400 ms: it is over before anybody reads the first word.
 */
export const SOUND_RECIPES: Readonly<Record<SoundName, readonly Note[]>> = {
  sent: [{ at: 0, seconds: 0.14, pitch: 523.25, glideTo: 783.99, level: 0.5 }],
  received: [
    { at: 0, seconds: 0.18, pitch: 659.26, level: 0.6 },
    { at: 0.07, seconds: 0.28, pitch: 987.77, level: 0.85 },
  ],
  photo: [
    { at: 0, seconds: 0.16, pitch: 659.26, level: 0.5 },
    { at: 0.07, seconds: 0.18, pitch: 880, level: 0.65 },
    { at: 0.14, seconds: 0.25, pitch: 1108.73, level: 0.85 },
  ],
  arrived: [
    { at: 0, seconds: 0.2, pitch: 987.77, level: 0.75 },
    { at: 0.1, seconds: 0.28, pitch: 1318.51, level: 0.9 },
  ],
  alert: [
    { at: 0, seconds: 0.18, pitch: 493.88, level: 0.85 },
    { at: 0.12, seconds: 0.26, pitch: 369.99, level: 0.95 },
  ],
};

/** What a note is made of: a pure tone, and its octave, which is quieter and gone in half the time. */
export const PARTIALS: readonly { readonly ratio: number; readonly level: number; readonly ring: number }[] = [
  { ratio: 1, level: 0.85, ring: 1 },
  { ratio: 2, level: 0.15, ring: 0.5 },
];

/** How long a note takes to rise: less clicks, more sounds like a finger that slides. */
export const ATTACK_SECONDS = 0.008;
/** Where a note ends, as a share of its loudest: 60 dB under it, where nobody hears it stop. */
export const SILENCE = 0.001;

export type SoundVolume = 'low' | 'normal' | 'high';
export const SOUND_VOLUMES: readonly SoundVolume[] = ['low', 'normal', 'high'];
/** The loudest that a sound can be at each volume, where 1 is all that the device can give. */
export const VOLUME_LEVELS: Readonly<Record<SoundVolume, number>> = { low: 0.09, normal: 0.2, high: 0.4 };

/** Narrows a stored or chosen value to a volume. */
export function isSoundVolume(value: unknown): value is SoundVolume {
  return typeof value === 'string' && Object.hasOwn(VOLUME_LEVELS, value);
}

/** The sounds that rest together: `news` is everything that comes from a character. */
export type SoundGroup = 'sent' | 'news' | 'alert';
export const SOUND_GROUPS: Readonly<Record<SoundName, SoundGroup>> = {
  sent: 'sent',
  received: 'news',
  photo: 'news',
  arrived: 'news',
  alert: 'alert',
};
/** The rest after a sound, in milliseconds: until it is over, another one of its group is not played at all. */
export const REST_MS: Readonly<Record<SoundGroup, number>> = { sent: 300, news: 2000, alert: 2000 };

/** How long a sound rings, in seconds. */
export function soundSeconds(name: SoundName): number {
  return Math.max(...SOUND_RECIPES[name].map((note) => note.at + note.seconds));
}
