import { TestBed } from '@angular/core/testing';

import {
  AUDIO_CONTEXT_FACTORY,
  IDLE_MS,
  LATE_MS,
  RETURN_MS,
  SOUNDS_STORAGE_KEY,
  SOUND_VOLUME_STORAGE_KEY,
  SoundEffects,
} from './sound-effects';
import { FakeAudioContext } from './sound-effects.testing';
import { REST_MS, VOLUME_LEVELS } from './sound-recipes';
import { setPageHidden } from './voice-recorder.testing';

describe('SoundEffects (T-SND-01)', () => {
  let audio: FakeAudioContext;
  let made: number;

  beforeEach(() => {
    vi.useFakeTimers();
    audio = new FakeAudioContext();
    made = 0;
  });

  afterEach(() => {
    setPageHidden(false);
    Reflect.deleteProperty(document, 'visibilityState');
    TestBed.resetTestingModule();
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  /** The service after the start of the app, in a browser that has audio unless `context` is null. */
  function started(context: AudioContext | null = audio.context): SoundEffects {
    TestBed.resetTestingModule();
    TestBed.configureTestingModule({
      providers: [
        {
          provide: AUDIO_CONTEXT_FACTORY,
          useValue: () => {
            made += 1;
            return context;
          },
        },
      ],
    });
    const effects = TestBed.inject(SoundEffects);
    effects.start();
    return effects;
  }

  const touch = (): boolean => document.body.dispatchEvent(new MouseEvent('click', { bubbles: true }));
  const settle = (ms = 0): Promise<unknown> => vi.advanceTimersByTimeAsync(ms);

  it('opens the sound at the first touch, plays a recipe and lets the device sleep', async () => {
    const effects = started();
    expect([made, effects.ready]).toEqual([0, false]);
    touch();
    await settle();
    expect([made, effects.ready, audio.heard]).toEqual([1, true, []]);

    effects.play('received');
    await settle();
    expect([made, audio.heard, audio.gains[0]?.value]).toEqual([1, ['received'], VOLUME_LEVELS.normal]);
    await settle(IDLE_MS - 1);
    expect(audio.state).toBe('running');
    await settle(1);
    expect(audio.state).toBe('suspended');

    effects.play('photo');
    await settle();
    expect([audio.state, audio.heard]).toEqual(['running', ['received', 'photo']]);
  });

  it('is silent before the first touch, and drops what the browser lets start late', async () => {
    const effects = started();
    effects.play('received');
    await settle();
    expect(made).toBe(0);

    audio.blocked = true;
    touch();
    effects.play('arrived');
    await settle(LATE_MS + 1);
    expect([made, effects.ready]).toEqual([1, false]);
    audio.allow();
    await settle();
    expect([effects.ready, audio.heard]).toEqual([true, []]);

    await settle(REST_MS.news);
    effects.play('arrived');
    await settle();
    expect(audio.heard).toEqual(['arrived']);
  });

  it('plays one sound for a burst of news, and never two at a time', async () => {
    const effects = started();
    touch();
    // Who asks is told whether it is heard.
    expect([effects.play('received'), effects.play('photo'), effects.play('received')]).toEqual([true, false, false]);
    await settle(REST_MS.news - 1);
    effects.play('arrived');
    await settle();
    expect(audio.heard).toEqual(['received']);
    await settle(1);
    effects.play('arrived');
    await settle();
    expect(audio.heard).toEqual(['received', 'arrived']);

    // A message that fails at once is heard after the sound of the send, not over it.
    const before = audio.tones.length;
    effects.play('sent');
    effects.play('alert');
    await settle();
    const [sent, alert] = [audio.tones.slice(before, before + 2), audio.tones.slice(before + 2)];
    expect(audio.heard.slice(-2)).toEqual(['sent', 'alert']);
    expect(Math.min(...alert.map((tone) => tone.start))).toBeGreaterThan(Math.max(...sent.map((tone) => tone.end)));
  });

  it('is silent while a voice message plays or the microphone is open, and gives way when one starts', async () => {
    const effects = started();
    let busy = true;
    effects.quietWhile(() => busy);
    touch();
    effects.play('alert');
    effects.sample();
    await settle();
    expect([made, audio.heard]).toEqual([0, []]);

    busy = false;
    touch();
    effects.play('received');
    await settle();
    effects.hush();
    expect([audio.heard, audio.gains[0]?.value]).toEqual([['received'], 0]);

    // One that starts while the browser opens the device wins too.
    effects.play('sent');
    busy = true;
    await settle();
    expect(audio.heard).toEqual(['received']);
  });

  it('plays only what arrives while the page is out of sight, and nothing that it finds when it is back', async () => {
    const effects = started();
    touch();
    setPageHidden(true);
    for (const name of ['received', 'sent', 'alert', 'arrived'] as const) {
      effects.play(name);
    }
    await settle(REST_MS.news);
    expect(audio.heard).toEqual(['arrived']);

    setPageHidden(false);
    effects.play('received');
    effects.play('alert');
    await settle(RETURN_MS - 1);
    effects.play('received');
    effects.play('alert');
    await settle(1);
    expect(audio.heard).toEqual(['arrived']);
    effects.play('received');
    effects.play('alert');
    await settle();
    expect(audio.heard).toEqual(['arrived', 'received', 'alert']);
  });

  it('plays what arrives when the page is hidden again right after it was shown', async () => {
    const effects = started();
    touch();
    setPageHidden(true);
    setPageHidden(false);
    expect(effects.play('arrived')).toBe(false);
    await settle(1000);
    setPageHidden(true);
    expect(effects.play('arrived')).toBe(true);
    await settle(REST_MS.news);
    expect(audio.heard).toEqual(['arrived']);
    // Each return begins its own silence.
    setPageHidden(false);
    expect(effects.play('received')).toBe(false);
  });

  it('plays the failure of a message sent right after the page is back, but still no news', async () => {
    const effects = started();
    touch();
    setPageHidden(true);
    setPageHidden(false);
    effects.play('alert');
    effects.play('sent');
    effects.play('received');
    effects.play('alert');
    await settle();
    expect(audio.heard).toEqual(['sent', 'alert']);
  });

  it('keeps the switch and the volume in this browser, and follows another tab of it', async () => {
    const effects = started();
    expect([effects.on(), effects.volume()]).toEqual([true, 'normal']);
    expect([effects.turn(false), effects.setVolume('high')]).toEqual([true, true]);
    touch();
    effects.play('received');
    await settle();
    expect([made, effects.ready]).toEqual([0, false]);

    const next = started();
    expect([next.on(), next.volume()]).toEqual([false, 'high']);
    localStorage.setItem(SOUNDS_STORAGE_KEY, 'on');
    localStorage.setItem(SOUND_VOLUME_STORAGE_KEY, 'loud');
    window.dispatchEvent(new StorageEvent('storage', { key: SOUNDS_STORAGE_KEY }));
    expect([next.on(), next.volume()]).toEqual([true, 'normal']);
  });

  it('obeys the switch until a reload when the browser refuses its storage, and says so', () => {
    const refuse = (): never => {
      throw new Error('blocked');
    };
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(refuse);
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(refuse);
    const effects = started();
    expect(effects.on()).toBe(true);
    expect([effects.turn(false), effects.on()]).toEqual([false, false]);
  });

  it('lets the user hear the volume, once for quick clicks', async () => {
    const effects = started();
    effects.setVolume('low');
    effects.sample();
    effects.sample();
    await settle();
    expect(audio.heard).toEqual(['sent', 'received']);
    effects.setVolume('high');
    expect(audio.gains[0]?.value).toBe(VOLUME_LEVELS.high);
  });

  it('does nothing where the browser has no audio', async () => {
    const effects = started(null);
    touch();
    effects.play('received');
    effects.hush();
    await settle();
    expect(effects.ready).toBe(false);
  });
});
