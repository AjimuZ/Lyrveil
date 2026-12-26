import { Provider } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { SoundEffects } from './sound-effects';
import { AUDIO_ELEMENT_FACTORY, VOICE_RATE_STORAGE_KEY, VoicePlayer } from './voice-player';
import { FakeAudio, fakeObjectUrls } from './voice-player.testing';

const first = { id: 'n1', sound: '/media/voice/a1' };
const second = { id: 'n2', sound: '/media/voice/a2' };
const settled = (): Promise<void> => new Promise((resolve) => setTimeout(resolve));

describe('VoicePlayer', () => {
  let audio: FakeAudio;
  let made: number;
  let urls: Set<string>;

  function player(...providers: Provider[]): VoicePlayer {
    TestBed.configureTestingModule({
      providers: [
        {
          provide: AUDIO_ELEMENT_FACTORY,
          useValue: () => {
            made += 1;
            return audio.element;
          },
        },
        ...providers,
      ],
    });
    return TestBed.inject(VoicePlayer);
  }

  beforeEach(() => {
    localStorage.removeItem(VOICE_RATE_STORAGE_KEY);
    audio = new FakeAudio();
    made = 0;
    urls = fakeObjectUrls();
  });

  afterEach(() => localStorage.removeItem(VOICE_RATE_STORAGE_KEY));

  it('fetches nothing before the first tap, then plays, pauses and goes on from the same place', () => {
    const voice = player();
    expect([made, voice.state(), voice.current()]).toEqual([0, 'idle', null]);

    voice.toggle(first);
    expect([audio.preload, voice.state(), voice.current()]).toEqual(['none', 'loading', 'n1']);
    audio.start();
    expect(voice.state()).toBe('playing');
    audio.currentTime = 3.2;
    expect(voice.positionMs()).toBe(3200);

    voice.toggle(first);
    expect([voice.state(), audio.paused, voice.positionMs()]).toEqual(['paused', true, 3200]);
    voice.toggle(first);
    audio.start();
    expect([voice.state(), voice.positionMs(), audio.sources]).toEqual(['playing', 3200, ['/media/voice/a1']]);
  });

  it('is readied by a tap for a sound that comes later, and leaves a note that is there alone', () => {
    const voice = player();
    const load = vi.spyOn(audio, 'load');
    voice.prepare();
    expect([made, load.mock.calls.length, voice.state(), audio.src]).toEqual([1, 1, 'idle', '']);
    voice.toggle(first);
    audio.start();
    load.mockClear();
    voice.prepare();
    expect([load.mock.calls.length, voice.state()]).toEqual([0, 'playing']);
  });

  it('never plays two notes together: the second one takes the only element', () => {
    const voice = player();
    voice.toggle(first);
    audio.start();
    audio.currentTime = 5;
    voice.toggle(second);
    expect([made, audio.src, voice.current(), voice.positionMs()]).toEqual([1, '/media/voice/a2', 'n2', 0]);
    // What the element still had to say about the first sound changes nothing of the second.
    audio.dispatchEvent(new Event('pause'));
    audio.dispatchEvent(new Event('ended'));
    expect(voice.state()).toBe('loading');
    audio.start();
    expect(voice.state()).toBe('playing');
  });

  it('goes back to the start of a note that ends, ready to play again', () => {
    const voice = player();
    voice.toggle(first);
    audio.start();
    audio.currentTime = 18;
    audio.end();
    expect([voice.state(), voice.positionMs(), voice.current()]).toEqual(['paused', 0, 'n1']);
    voice.toggle(first);
    expect(audio.sources).toHaveLength(1);
  });

  it('a second tap before the sound arrives stops the wait, and a late start does not bring it back', async () => {
    const voice = player();
    voice.toggle(first);
    voice.toggle(first);
    await settled();
    audio.dispatchEvent(new Event('playing'));
    expect([voice.state(), audio.paused]).toEqual(['paused', true]);
  });

  it('starts from the place chosen before the length was known', () => {
    const voice = player();
    voice.seek(first, 7000);
    expect([voice.state(), voice.positionMs(), voice.current()]).toEqual(['paused', 7000, 'n1']);
    voice.toggle(first);
    audio.dispatchEvent(new Event('timeupdate'));
    expect(voice.positionMs()).toBe(7000);
    audio.start();
    expect([audio.currentTime, voice.positionMs()]).toEqual([7, 7000]);
    voice.seek(first, -50);
    expect([audio.currentTime, voice.positionMs()]).toEqual([0, 0]);
  });

  it('says that a sound cannot be had, and the next tap asks for it again from the same place', async () => {
    const voice = player();
    voice.toggle(first);
    audio.start();
    audio.currentTime = 4;
    audio.break();
    expect([voice.state(), voice.positionMs()]).toEqual(['failed', 4000]);
    voice.toggle(first);
    expect([voice.state(), audio.sources.length]).toEqual(['loading', 2]);
    audio.break();
    await settled();
    expect(voice.state()).toBe('failed');
  });

  it('waits, without an error, when the browser wants a touch first', async () => {
    const voice = player();
    voice.toggle(first);
    audio.settle('NotAllowedError');
    await settled();
    expect(voice.state()).toBe('paused');
  });

  it('keeps the speed for every note and for the next start', () => {
    localStorage.setItem(VOICE_RATE_STORAGE_KEY, '7');
    const voice = player();
    expect(voice.rate()).toBe(1);
    voice.cycleRate();
    voice.toggle(first);
    expect([voice.rate(), audio.playbackRate, localStorage.getItem(VOICE_RATE_STORAGE_KEY)]).toEqual([1.5, 1.5, '1.5']);
    voice.cycleRate();
    expect(audio.playbackRate).toBe(2);
    voice.toggle(second);
    expect(audio.playbackRate).toBe(2);
    voice.cycleRate();
    expect([voice.rate(), audio.playbackRate]).toEqual([1, 1]);
  });

  it('plays a sound that has its own speed as it is, and the next note at the chosen one', () => {
    const voice = player();
    voice.cycleRate();
    voice.toggle({ id: 'sample', sound: '/sample.wav', ownSpeed: true });
    expect([voice.rate(), audio.playbackRate]).toEqual([1.5, 1]);
    voice.toggle(first);
    expect(audio.playbackRate).toBe(1.5);
  });

  it('keeps the sound effects away from the tap to the end of a note, but not while it is paused (T-SND-01)', () => {
    let quiet = (): boolean => false;
    const hush = vi.fn();
    const effects = { quietWhile: (test: () => boolean) => void (quiet = test), hush };
    const voice = player({ provide: SoundEffects, useValue: effects });
    expect(quiet()).toBe(false);
    voice.toggle(first);
    expect([quiet(), hush.mock.calls.length]).toEqual([true, 1]);
    audio.start();
    expect(quiet()).toBe(true);
    voice.toggle(first);
    expect(quiet()).toBe(false);
    voice.toggle(first);
    audio.start();
    audio.end();
    expect([quiet(), hush.mock.calls.length]).toEqual([false, 2]);
  });

  it('frees the memory of a recording when another note plays and when it stops', () => {
    const voice = player();
    const sound = new Blob(['x'], { type: 'audio/wav' });
    voice.toggle({ id: 'draft', sound });
    expect([...urls]).toEqual([audio.src]);
    voice.toggle(first);
    expect(urls.size).toBe(0);

    voice.toggle({ id: 'draft', sound });
    voice.stop('n1');
    expect([urls.size, voice.current()]).toEqual([1, 'draft']);
    voice.stop('draft');
    expect([urls.size, voice.current(), voice.state(), audio.src, audio.paused]).toEqual([0, null, 'idle', '', true]);
  });
});
