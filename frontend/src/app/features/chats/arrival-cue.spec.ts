import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router } from '@angular/router';

import { SoundEffects } from '../../core/audio/sound-effects';
import { SoundName } from '../../core/audio/sound-recipes';
import { setPageHidden } from '../../core/audio/voice-recorder.testing';
import { ARRIVAL_HOLD_MS, ArrivalCue, ROUND_MS } from './arrival-cue';
import { UnreadRead, UnreadTotal } from './unread-total';

type CountedChat = UnreadRead['chats'][number];

describe('ArrivalCue (T-SND-03)', () => {
  const lastRead = signal<UnreadRead | null>(null);
  const router = { url: '/chats' };
  /** `ready` and `drops` are what `SoundEffects` says before a sound and what it does with it. */
  const sounds = {
    ready: true,
    drops: false,
    start: vi.fn(),
    play: (name: SoundName): boolean => {
      if (!sounds.drops) {
        heard.push(name);
      }
      return !sounds.drops;
    },
  };
  let heard: SoundName[];

  beforeEach(() => {
    vi.useFakeTimers();
    lastRead.set(null);
    router.url = '/chats';
    sounds.ready = true;
    sounds.drops = false;
    sounds.start.mockClear();
    TestBed.configureTestingModule({
      providers: [
        { provide: UnreadTotal, useValue: { lastRead } },
        { provide: Router, useValue: router },
        { provide: SoundEffects, useValue: sounds },
      ],
    });
    TestBed.inject(ArrivalCue).start();
    TestBed.tick();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
    setPageHidden(false);
    Reflect.deleteProperty(document, 'visibilityState');
    Reflect.deleteProperty(navigator, 'locks');
    vi.unstubAllGlobals();
    vi.useRealTimers();
  });

  const ago = (ms: number): string => new Date(Date.now() - ms).toISOString();

  /**
   * The server counts these unread replies, by chat; returns what was heard for it. A chat is an hour old and its last
   * message came now, unless `facts` says otherwise.
   */
  async function read(
    unread: Readonly<Record<string, number>>,
    facts: Readonly<Record<string, Partial<CountedChat>>> = {},
  ): Promise<SoundName[]> {
    heard = [];
    const chats = Object.entries(unread).map(([id, count]) => ({
      id,
      unread_count: count,
      created_at: ago(3_600_000),
      last_message_at: ago(0),
      ...facts[id],
    }));
    // The answer comes a moment after the question.
    lastRead.set({ at: Date.now() - 1, chats });
    TestBed.tick();
    await vi.advanceTimersByTimeAsync(0);
    return heard;
  }

  it('starts the effects, and hears a count that grows but never the first one', async () => {
    expect(sounds.start).toHaveBeenCalledOnce();
    expect(await read({ c1: 2, c2: 0 })).toEqual([]);
    expect(await read({ c1: 2, c2: 0 })).toEqual([]);
    expect(await read({ c1: 3, c2: 0 })).toEqual(['arrived']);
    // A chat that began on another device.
    expect(await read({ c1: 3, c2: 0, c3: 1 })).toEqual(['arrived']);
    expect(await read({ c1: 0, c2: 0, c3: 1 })).toEqual([]);
  });

  it('leaves the open chat to its own sounds, also on its details page', async () => {
    await read({});
    router.url = '/chats/c1/details';
    expect(await read({ c1: 1 })).toEqual([]);
    expect(await read({ c1: 2, c2: 1 })).toEqual(['arrived']);
  });

  it('hears a round of replies once, and the chat again when it was read or was silent for a while', async () => {
    await read({});
    expect(await read({ c1: 1 })).toEqual(['arrived']);
    await vi.advanceTimersByTimeAsync(ROUND_MS - 1);
    expect(await read({ c1: 2 })).toEqual([]);
    await vi.advanceTimersByTimeAsync(ROUND_MS - 1);
    expect(await read({ c1: 3 })).toEqual([]);
    expect(await read({ c1: 0 })).toEqual([]);
    expect(await read({ c1: 1 })).toEqual(['arrived']);
    await vi.advanceTimersByTimeAsync(ROUND_MS);
    expect(await read({ c1: 2 })).toEqual(['arrived']);
  });

  it('is silent for a chat that comes back from the archive as it had left', async () => {
    await read({ c1: 1 });
    expect(await read({})).toEqual([]);
    expect(await read({ c1: 1 })).toEqual([]);
    expect(await read({ c1: 2 })).toEqual(['arrived']);
  });

  it('is silent for a chat that was in the archive before the page was loaded, until something comes in it', async () => {
    await read({ c1: 0 });
    const old = { c2: { last_message_at: ago(60_000) } };
    expect(await read({ c1: 0, c2: 2 }, old)).toEqual([]);
    expect(await read({ c1: 0, c2: 2 }, old)).toEqual([]);
    expect(await read({ c1: 0, c2: 3 })).toEqual(['arrived']);
    // It comes back, and a message with it.
    expect(await read({ c1: 0, c2: 3, c3: 4 })).toEqual(['arrived']);
  });

  it('takes the opening message of a new chat for no news, and hears the one after it', async () => {
    await read({ c1: 0 });
    const opened = { created_at: ago(0), last_message_at: ago(0) };
    expect(await read({ c1: 0, c2: 1 }, { c2: opened })).toEqual([]);
    expect(await read({ c1: 0, c2: 2 }, { c2: { created_at: opened.created_at } })).toEqual(['arrived']);
    // The same when the first count comes after the message that follows the opening one.
    expect(await read({ c1: 0, c2: 2, c3: 2 }, { c3: { created_at: ago(1) } })).toEqual(['arrived']);
  });

  it('hears the next reply of a round when the first one was not heard', async () => {
    await read({});
    sounds.drops = true;
    expect(await read({ c1: 1 })).toEqual([]);
    sounds.drops = false;
    expect(await read({ c1: 2 })).toEqual(['arrived']);
    expect(await read({ c1: 3 })).toEqual([]);

    // A phone that is taken out of the pocket in the middle of a round.
    vi.stubGlobal('matchMedia', () => ({ matches: true }));
    setPageHidden(true);
    expect(await read({ c1: 3, c2: 1 })).toEqual([]);
    setPageHidden(false);
    expect(await read({ c1: 3, c2: 2 })).toEqual(['arrived']);
  });

  it('plays for every chat in a hidden page of a computer, and never in one of a phone', async () => {
    await read({});
    router.url = '/chats/c1';
    setPageHidden(true);
    expect(await read({ c1: 1 })).toEqual(['arrived']);
    vi.stubGlobal('matchMedia', () => ({ matches: true }));
    expect(await read({ c1: 1, c2: 1 })).toEqual([]);
  });

  it('is heard in one page of the browser, and a page that cannot play leaves it to the others', async () => {
    let held = false;
    const locks = {
      request: async (_name: string, _options: LockOptions, run: (lock: object | null) => Promise<void>): Promise<void> => {
        if (held) {
          return run(null);
        }
        held = true;
        await run({});
        held = false;
      },
    };
    Object.defineProperty(navigator, 'locks', { value: locks, configurable: true });
    await read({});
    sounds.ready = false;
    expect([await read({ c1: 1 }), held]).toEqual([[], false]);
    sounds.ready = true;
    expect([await read({ c1: 1, c2: 1 }), held]).toEqual([['arrived'], true]);
    // The lock stands for another page that has just played.
    expect(await read({ c1: 1, c2: 1, c3: 1 })).toEqual([]);
    await vi.advanceTimersByTimeAsync(ARRIVAL_HOLD_MS);
    expect(await read({ c1: 1, c2: 1, c3: 1, c4: 1 })).toEqual(['arrived']);
  });
});
