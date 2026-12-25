import { DecodedSound, SAMPLE_RATE, SoundError, encodeWav, toPcm16, toTake, waveformOf } from './wav-encoder';

const text = (file: ArrayBuffer, offset: number): string => String.fromCharCode(...new Uint8Array(file, offset, 4));

/** What a browser gives back for a sound of `length` samples, every one at `level`. */
function decoded(length: number, level = 0.5, sampleRate = SAMPLE_RATE): DecodedSound {
  return {
    sampleRate,
    length,
    numberOfChannels: 1,
    getChannelData: () => new Float32Array(length).fill(level),
  };
}

const take = (sound: DecodedSound, beyond: 'cut' | 'refuse' = 'cut') =>
  toTake(new Blob(['x']), beyond, () => Promise.resolve(sound));

describe('the WAV encoder', () => {
  it('writes the header the server reads, with the sizes of what follows it', () => {
    const file = encodeWav(Int16Array.from([1, -2, 32767, -32768]));
    const view = new DataView(file);
    expect(file.byteLength).toBe(52);
    expect([text(file, 0), text(file, 8), text(file, 12), text(file, 36)]).toEqual(['RIFF', 'WAVE', 'fmt ', 'data']);
    expect([view.getUint32(4, true), view.getUint32(16, true), view.getUint32(40, true)]).toEqual([44, 16, 8]);
    // PCM, one channel, 16 kHz, 32,000 bytes a second, 2 bytes a sample, 16 bits.
    expect([20, 22].map((offset) => view.getUint16(offset, true))).toEqual([1, 1]);
    expect([24, 28].map((offset) => view.getUint32(offset, true))).toEqual([16000, 32000]);
    expect([32, 34].map((offset) => view.getUint16(offset, true))).toEqual([2, 16]);
    expect([44, 46, 48, 50].map((offset) => view.getInt16(offset, true))).toEqual([1, -2, 32767, -32768]);
  });

  it('mixes the channels into one and cuts what is beyond full scale instead of wrapping it', () => {
    const left = Float32Array.from([1, 0.5, 1.5, -2, 0]);
    const right = Float32Array.from([-1, 0.5, 1.5, -2, 0]);
    expect([...toPcm16([left, right], 5)]).toEqual([0, 16384, 32767, -32768, 0]);
    expect([...toPcm16([left], 2)]).toEqual([32767, 16384]);
  });

  it('draws the waveform as the server does: 64 peaks on the loudest one, with a quiet sound left low', () => {
    const samples = new Int16Array(6400);
    samples[0] = -32768;
    samples[6399] = 16384;
    const peaks = waveformOf(samples);
    expect(peaks).toHaveLength(64);
    expect([peaks[0], peaks[1], peaks[63]]).toEqual([100, 0, 50]);
    expect(Math.max(...waveformOf(new Int16Array(6400).fill(164)))).toBe(10);
  });

  it('makes a take of what the browser decodes, with its length', async () => {
    const made = await take(decoded(SAMPLE_RATE * 2.5));
    expect([made.durationMs, made.wav.type, made.wav.size]).toEqual([2500, 'audio/wav', 44 + 80_000]);
    expect(new Set(made.waveform)).toEqual(new Set([100]));
  });

  it('cuts a recording at three minutes and refuses a file that is longer', async () => {
    const long = decoded(SAMPLE_RATE * 200);
    const cut = await take(long);
    expect([cut.durationMs, cut.wav.size]).toEqual([180_000, 44 + 5_760_000]);
    await expect(take(long, 'refuse')).rejects.toMatchObject({ problem: 'tooLong' });
    // The silence that an encoder adds at the end does not refuse a file of three minutes.
    expect((await take(decoded(SAMPLE_RATE * 180 + 2000), 'refuse')).durationMs).toBe(180_000);
  });

  it('says why a sound cannot be used', async () => {
    await expect(take(decoded(SAMPLE_RATE - 1))).rejects.toMatchObject({ problem: 'tooShort' });
    await expect(take(decoded(48_000, 0.5, 48_000))).rejects.toMatchObject({ problem: 'unreadable' });
    await expect(toTake(new Blob(['x']), 'cut', () => Promise.reject(new Error('codec')))).rejects.toBeInstanceOf(SoundError);
  });
});
