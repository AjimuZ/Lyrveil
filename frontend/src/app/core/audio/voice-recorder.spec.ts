import { Provider } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { SECURE_PAGE } from '../lan/secure-page';
import { SoundEffects } from './sound-effects';
import {
  LAST_CHUNK_MS,
  METER_LEVELS,
  MUTE_GRACE_MS,
  RECORDING_HOST,
  RecordingHost,
  RecordingResult,
  TICK_MS,
  VoiceRecorder,
} from './voice-recorder';
import { FakeMicrophone, setPageHidden } from './voice-recorder.testing';
import { MAX_SECONDS } from './wav-encoder';

describe('VoiceRecorder (T-VOC-12)', () => {
  let microphone: FakeMicrophone;

  function setup(host?: RecordingHost, secure = true, ...providers: Provider[]): VoiceRecorder {
    microphone = new FakeMicrophone();
    TestBed.configureTestingModule({
      providers: [
        { provide: RECORDING_HOST, useValue: host ?? microphone.host },
        { provide: SECURE_PAGE, useValue: secure },
        ...providers,
      ],
    });
    return TestBed.inject(VoiceRecorder);
  }

  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    setPageHidden(false);
    Reflect.deleteProperty(document, 'visibilityState');
    vi.useRealTimers();
    // Whatever happened, the microphone, the audio context and the lock of the screen are given back.
    expect(microphone.open).toBe(0);
  });

  /** Lets the promises settle. */
  const settle = (): Promise<unknown> => vi.advanceTimersByTimeAsync(0);
  const heard = (result: RecordingResult): Promise<string> =>
    result.kind === 'recorded' ? result.sound.text() : Promise.resolve(result.kind);

  /** Starts a recording with some words in it. */
  async function start(recorder: VoiceRecorder): Promise<Promise<RecordingResult>[]> {
    const result = recorder.record();
    microphone.allow();
    await settle();
    expect(recorder.phase()).toBe('recording');
    expect(microphone.microphones.size).toBe(1);
    microphone.speak('ciao');
    // In a list, so that the caller does not wait for the end by awaiting this function.
    return [result];
  }

  it('keeps the sound effects away from the question for the microphone to the end of the recording (T-SND-01)', async () => {
    let quiet = (): boolean => false;
    const hush = vi.fn();
    const effects = { quietWhile: (test: () => boolean) => void (quiet = test), hush };
    const recorder = setup(undefined, true, { provide: SoundEffects, useValue: effects });
    expect(quiet()).toBe(false);
    const result = recorder.record();
    expect([quiet(), hush.mock.calls.length]).toEqual([true, 1]);
    microphone.allow();
    await settle();
    microphone.speak('ciao');
    expect(quiet()).toBe(true);
    recorder.stop();
    // The microphone is closed already, although the sound is not ready.
    expect(quiet()).toBe(false);
    await result;
  });

  it('asks, records until it is stopped and gives everything back before the sound is ready', async () => {
    const recorder = setup();
    const result = recorder.record();
    expect(recorder.phase()).toBe('asking');
    microphone.loudness = 32;
    microphone.allow();
    await settle();
    expect([recorder.phase(), microphone.open]).toEqual(['recording', 3]);
    microphone.speak('ciao');
    await vi.advanceTimersByTimeAsync(TICK_MS * (METER_LEVELS + 8));
    expect(recorder.elapsedMs()).toBe(TICK_MS * (METER_LEVELS + 8));
    expect(recorder.levels()).toEqual(Array(METER_LEVELS).fill(50));

    recorder.stop();
    expect([recorder.phase(), microphone.open]).toEqual(['idle', 0]);
    const recorded = await result;
    expect(recorded).toMatchObject({ kind: 'recorded', ended: 'user' });
    expect(await heard(recorded)).toBe('ciao end');
    // A second press has nothing to stop.
    recorder.stop();
    expect(recorder.phase()).toBe('idle');
  });

  it('gives back a microphone that is allowed after the user has cancelled', async () => {
    const recorder = setup();
    const first = recorder.record();
    recorder.cancel();
    expect(recorder.phase()).toBe('idle');
    const second = recorder.record();
    microphone.allow();
    expect(await first).toEqual({ kind: 'cancelled' });
    expect([recorder.phase(), microphone.open]).toEqual(['asking', 0]);
    microphone.refuse('NotAllowedError');
    expect(await second).toEqual({ kind: 'refused', problem: 'denied' });
    expect(recorder.phase()).toBe('idle');
  });

  it('drops a recording that is cancelled', async () => {
    const recorder = setup();
    const [result] = await start(recorder);
    recorder.cancel();
    expect([recorder.phase(), microphone.open]).toEqual(['idle', 0]);
    expect(await result).toEqual({ kind: 'cancelled' });
  });

  it.each([
    ['the page is hidden', () => setPageHidden(true)],
    ['the device goes away', () => microphone.tell('ended')],
    ['the recorder fails', () => microphone.break()],
  ])('keeps what was said when %s', async (_, happens) => {
    const recorder = setup();
    const [result] = await start(recorder);
    happens();
    expect([recorder.phase(), microphone.open]).toEqual(['idle', 0]);
    const recorded = (await result) as RecordingResult;
    expect(recorded).toMatchObject({ kind: 'recorded', ended: 'interrupted' });
    expect(await heard(recorded)).toBe('ciao end');
  });

  it('ends when a call silences the microphone, and not for a moment of silence', async () => {
    const recorder = setup();
    const [result] = await start(recorder);
    microphone.tell('mute');
    await vi.advanceTimersByTimeAsync(MUTE_GRACE_MS - 1);
    microphone.tell('unmute');
    await vi.advanceTimersByTimeAsync(MUTE_GRACE_MS);
    expect(recorder.phase()).toBe('recording');
    microphone.tell('mute');
    await vi.advanceTimersByTimeAsync(MUTE_GRACE_MS);
    expect(await result).toMatchObject({ kind: 'recorded', ended: 'interrupted' });
  });

  it('ends at the limit and keeps what was said', async () => {
    const recorder = setup();
    const [result] = await start(recorder);
    await vi.advanceTimersByTimeAsync(MAX_SECONDS * 1000);
    expect(recorder.elapsedMs()).toBe(MAX_SECONDS * 1000);
    expect(await result).toMatchObject({ kind: 'recorded', ended: 'limit' });
  });

  it('uses what it has when the browser never tells the end, and says that a recording without a sound failed', async () => {
    const recorder = setup();
    microphone.tellsTheEnd = false;
    const [result] = await start(recorder);
    recorder.stop();
    await vi.advanceTimersByTimeAsync(LAST_CHUNK_MS);
    expect(await heard((await result) as RecordingResult)).toBe('ciao');

    const empty = recorder.record();
    microphone.allow();
    await settle();
    recorder.stop();
    await vi.advanceTimersByTimeAsync(LAST_CHUNK_MS);
    expect(await empty).toEqual({ kind: 'refused', problem: 'failed' });
  });

  it('does not record in a page that was left while the microphone was opening', async () => {
    const recorder = setup();
    const result = recorder.record();
    setPageHidden(true);
    microphone.allow();
    await settle();
    expect([recorder.phase(), microphone.open]).toEqual(['idle', 0]);
    expect(await result).toMatchObject({ ended: 'interrupted' });
  });

  it('says why there is no recording', async () => {
    const recorder = setup();
    const refusal = async (name: string, permission: PermissionState | null = 'prompt'): Promise<unknown> => {
      microphone.permission = permission;
      const result = recorder.record();
      microphone.refuse(name);
      const refused = await result;
      expect(recorder.phase()).toBe('idle');
      return refused.kind === 'refused' ? refused.problem : refused;
    };
    expect(await refusal('NotAllowedError')).toBe('denied');
    expect(await refusal('NotAllowedError', null)).toBe('denied');
    expect(await refusal('NotAllowedError', 'denied')).toBe('blocked');
    expect(await refusal('NotAllowedError', 'granted')).toBe('system');
    expect(await refusal('NotFoundError')).toBe('missing');
    expect(await refusal('NotReadableError')).toBe('busy');
    expect(await refusal('SecurityError')).toBe('failed');
  });

  it('asks for nothing where the browser can give nothing', async () => {
    const plain = setup(undefined, false);
    expect(await plain.record()).toEqual({ kind: 'refused', problem: 'insecure' });
    expect([plain.phase(), microphone.asked]).toEqual(['idle', 0]);
    TestBed.resetTestingModule();
    const old = setup({ navigator: {} });
    expect(await old.record()).toEqual({ kind: 'refused', problem: 'unsupported' });
  });

  it('records without a meter and without a lock where the browser has none', async () => {
    const full = new FakeMicrophone();
    const { mediaDevices } = full.host.navigator;
    const { MediaRecorder } = full.host;
    if (mediaDevices === undefined || MediaRecorder === undefined) {
      throw new Error('the fake has both');
    }
    const recorder = setup({ navigator: { mediaDevices }, MediaRecorder });
    const result = recorder.record();
    full.allow();
    await settle();
    full.speak('ciao');
    await vi.advanceTimersByTimeAsync(TICK_MS);
    expect(recorder.levels()).toEqual([]);
    recorder.stop();
    expect(full.open).toBe(0);
    expect(await heard(await result)).toBe('ciao end');
  });
});
