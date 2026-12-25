// Turns a recording or a chosen sound file into the one format the backend takes: WAV, 16-bit PCM, mono, 16 kHz.

/** The samples per second of every sound that is sent (docs/api.md, Voice messages). */
export const SAMPLE_RATE = 16_000;
/** The shortest and the longest sound the server takes, in seconds and in samples. */
export const MIN_SECONDS = 1;
export const MAX_SECONDS = 180;
const MIN_SAMPLES = MIN_SECONDS * SAMPLE_RATE;
const MAX_SAMPLES = MAX_SECONDS * SAMPLE_RATE;
/** How much longer than the limit a file may be and still be cut to it: encoders add a little silence at the end. */
const SLACK_SAMPLES = SAMPLE_RATE;

/** The largest file worth decoding: three minutes of uncompressed stereo at 48 kHz are 34.6 MB. */
export const MAX_FILE_BYTES = 35_000_000;

/** How many peaks draw the waveform of a note, and the lowest peak that fills its height: the server's own numbers. */
const WAVEFORM_PEAKS = 64;
const QUIET_PEAK = 1638;

const HEADER_BYTES = 44;
const BYTES_PER_SAMPLE = 2;

/** A sound ready to be heard and sent. `waveform` holds 64 peaks from 0 to 100, as the server computes them. */
export interface VoiceTake {
  readonly wav: Blob;
  readonly durationMs: number;
  readonly waveform: readonly number[];
}

/** Why a sound cannot become a take. */
export type SoundProblem = 'tooShort' | 'tooLong' | 'unreadable';

export class SoundError extends Error {
  constructor(readonly problem: SoundProblem) {
    super(`The sound cannot be used: ${problem}.`);
    this.name = 'SoundError';
  }
}

/** The part of a decoded `AudioBuffer` that the conversion reads. */
export type DecodedSound = Pick<AudioBuffer, 'sampleRate' | 'length' | 'numberOfChannels' | 'getChannelData'>;
export type SoundDecoder = (sound: Blob) => Promise<DecodedSound>;

/**
 * Decodes `sound` with the browser's own decoders and resamples it to `SAMPLE_RATE`: `decodeAudioData` gives the rate of
 * its context. An offline context needs no touch from the user and opens no audio device, so there is nothing to close.
 */
export const decodeSound: SoundDecoder = async (sound) =>
  new OfflineAudioContext(1, 1, SAMPLE_RATE).decodeAudioData(await sound.arrayBuffer());

/**
 * Makes a take of `sound`. What is longer than `MAX_SECONDS` is cut there when `beyond` is `cut`, for a recording that
 * the limit stopped, and refused when it is `refuse`, for a file whose end the user would miss. Rejects with a
 * `SoundError` and nothing else.
 */
export async function toTake(sound: Blob, beyond: 'cut' | 'refuse', decode: SoundDecoder = decodeSound): Promise<VoiceTake> {
  let decoded: DecodedSound;
  try {
    decoded = await decode(sound);
  } catch {
    throw new SoundError('unreadable');
  }
  if (decoded.sampleRate !== SAMPLE_RATE || decoded.numberOfChannels < 1) {
    throw new SoundError('unreadable');
  }
  if (decoded.length < MIN_SAMPLES) {
    throw new SoundError('tooShort');
  }
  if (beyond === 'refuse' && decoded.length > MAX_SAMPLES + SLACK_SAMPLES) {
    throw new SoundError('tooLong');
  }
  const channels = Array.from({ length: decoded.numberOfChannels }, (_, index) => decoded.getChannelData(index));
  const samples = toPcm16(channels, Math.min(decoded.length, MAX_SAMPLES));
  return {
    wav: new Blob([encodeWav(samples)], { type: 'audio/wav' }),
    durationMs: Math.floor((samples.length * 1000) / SAMPLE_RATE),
    waveform: waveformOf(samples),
  };
}

/** Mixes the first `count` samples of the channels into one, as 16-bit numbers. What is beyond full scale is cut to it. */
export function toPcm16(channels: readonly Float32Array[], count: number): Int16Array {
  const mixed = new Int16Array(count);
  for (let index = 0; index < count; index += 1) {
    let sum = 0;
    for (const channel of channels) {
      sum += channel[index] ?? 0;
    }
    const level = Math.max(-1, Math.min(1, sum / channels.length));
    mixed[index] = Math.round(level < 0 ? level * 0x8000 : level * 0x7fff);
  }
  return mixed;
}

/**
 * Returns a WAV file of mono `samples` at `SAMPLE_RATE`: the 44-byte header, then the samples. The sizes in the header
 * are the sizes of what follows, because the server refuses a file whose header says anything else.
 */
export function encodeWav(samples: Int16Array): ArrayBuffer {
  const dataBytes = samples.length * BYTES_PER_SAMPLE;
  const file = new ArrayBuffer(HEADER_BYTES + dataBytes);
  const view = new DataView(file);
  const ascii = (offset: number, text: string): void => {
    for (let index = 0; index < text.length; index += 1) {
      view.setUint8(offset + index, text.charCodeAt(index));
    }
  };
  ascii(0, 'RIFF');
  view.setUint32(4, HEADER_BYTES - 8 + dataBytes, true);
  ascii(8, 'WAVE');
  ascii(12, 'fmt ');
  view.setUint32(16, 16, true);
  view.setUint16(20, 1, true); // PCM
  view.setUint16(22, 1, true); // one channel
  view.setUint32(24, SAMPLE_RATE, true);
  view.setUint32(28, SAMPLE_RATE * BYTES_PER_SAMPLE, true);
  view.setUint16(32, BYTES_PER_SAMPLE, true);
  view.setUint16(34, BYTES_PER_SAMPLE * 8, true);
  ascii(36, 'data');
  view.setUint32(40, dataBytes, true);
  samples.forEach((sample, index) => view.setInt16(HEADER_BYTES + index * BYTES_PER_SAMPLE, sample, true));
  return file;
}

/** The loudest sample of each of 64 equal parts, 0 to 100, on a scale where a very quiet sound stays low. */
export function waveformOf(samples: Int16Array): readonly number[] {
  const peaks = Array.from({ length: WAVEFORM_PEAKS }, (_, part) => {
    let peak = 0;
    const end = Math.floor(((part + 1) * samples.length) / WAVEFORM_PEAKS);
    for (let index = Math.floor((part * samples.length) / WAVEFORM_PEAKS); index < end; index += 1) {
      peak = Math.max(peak, Math.abs(samples[index] ?? 0));
    }
    return peak;
  });
  const scale = Math.max(QUIET_PEAK, ...peaks);
  return peaks.map((peak) => Math.round((peak * 100) / scale));
}
