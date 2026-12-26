// A scripted audio context for the specs: jsdom has none. It writes down the notes instead of playing them.
import { PARTIALS, SOUND_RECIPES, SoundName } from './sound-recipes';

/** One tone of a note, as it was scheduled. Times are in seconds, in the time of the context. */
export interface FakeTone {
  pitch: number;
  start: number;
  end: number;
}

/** Remembers the last value that was asked for, whatever the way to reach it. */
class FakeParam {
  value = 1;

  setValueAtTime(value: number): this {
    this.value = value;
    return this;
  }

  linearRampToValueAtTime(value: number): this {
    return this.setValueAtTime(value);
  }

  exponentialRampToValueAtTime(value: number): this {
    return this.setValueAtTime(value);
  }

  setTargetAtTime(value: number): this {
    return this.setValueAtTime(value);
  }

  cancelScheduledValues(): this {
    return this;
  }
}

/** Behaves as an `AudioContext` for what the effects use. Its time is the clock's, so the fake timers move it. */
export class FakeAudioContext {
  state: AudioContextState = 'suspended';
  readonly destination = {};
  readonly tones: FakeTone[] = [];
  /** Every gain that was made; the first is the volume of all the sounds. */
  readonly gains: FakeParam[] = [];
  /** While true `resume` waits, as in a page that nobody has touched. */
  blocked = false;
  private readonly madeAt = Date.now();
  private waiting: (() => void)[] = [];

  /** The fake as the context of the effects. */
  get context(): AudioContext {
    return this as unknown as AudioContext;
  }

  get currentTime(): number {
    return (Date.now() - this.madeAt) / 1000;
  }

  /** The sounds that were scheduled, in order, told by their notes. */
  get heard(): SoundName[] {
    const pitches = this.tones.filter((_, index) => index % PARTIALS.length === 0).map((tone) => tone.pitch);
    const names = Object.keys(SOUND_RECIPES) as SoundName[];
    const heard: SoundName[] = [];
    while (pitches.length > 0) {
      const name = names.find((candidate) => SOUND_RECIPES[candidate].every((note, index) => note.pitch === pitches[index]));
      if (name === undefined) {
        throw new Error(`no sound starts with ${String(pitches[0])} Hz`);
      }
      heard.push(name);
      pitches.splice(0, SOUND_RECIPES[name].length);
    }
    return heard;
  }

  /** Lets the context run, as a touch of the page does, and answers every `resume` that waits. */
  allow(): void {
    this.blocked = false;
    this.state = 'running';
    for (const answer of this.waiting.splice(0)) {
      answer();
    }
  }

  resume(): Promise<void> {
    if (this.blocked) {
      return new Promise((resolve) => this.waiting.push(resolve));
    }
    this.state = 'running';
    return Promise.resolve();
  }

  suspend(): Promise<void> {
    this.state = 'suspended';
    return Promise.resolve();
  }

  close(): Promise<void> {
    this.state = 'closed';
    return Promise.resolve();
  }

  createGain(): { gain: FakeParam; connect: (target: unknown) => unknown } {
    const gain = new FakeParam();
    this.gains.push(gain);
    return { gain, connect: (target) => target };
  }

  createOscillator(): object {
    const tone: FakeTone = { pitch: 0, start: 0, end: 0 };
    this.tones.push(tone);
    return {
      type: 'sine',
      frequency: {
        setValueAtTime: (pitch: number) => void (tone.pitch = pitch),
        exponentialRampToValueAtTime: () => undefined,
      },
      connect: (target: unknown) => target,
      start: (at: number) => void (tone.start = at),
      stop: (at: number) => void (tone.end = at),
    };
  }
}
