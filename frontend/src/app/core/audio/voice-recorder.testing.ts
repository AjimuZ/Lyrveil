// A scripted microphone for the specs: jsdom has no devices, no MediaRecorder and no audio context.
import type { RecordingHost } from './voice-recorder';

class FakeTrack extends EventTarget {
  constructor(private readonly on: Set<unknown>) {
    super();
    on.add(this);
  }

  stop(): void {
    this.on.delete(this);
  }
}

/**
 * Stands for the devices of a browser. The test answers each request with `allow` or `refuse`, and then speaks, calls
 * or unplugs. `microphones`, `contexts` and `locks` hold what is open now: a test ends with all three empty.
 */
export class FakeMicrophone {
  readonly microphones = new Set<unknown>();
  readonly contexts = new Set<unknown>();
  readonly locks = new Set<unknown>();
  /** What the browser remembers about the permission; null when it does not say. */
  permission: PermissionState | null = 'prompt';
  /** Whether the recorder tells that it has ended, as it does except on a phone that freezes the page. */
  tellsTheEnd = true;
  /** How far from silence the sound is, 0 to 127. */
  loudness = 0;
  private track: FakeTrack | null = null;
  private recorder: (EventTarget & { mimeType: string }) | null = null;
  private readonly answers: { resolve: (stream: MediaStream) => void; reject: (failure: Error) => void }[] = [];

  /** What `RECORDING_HOST` gives in a test. */
  readonly host: RecordingHost;

  constructor() {
    // eslint-disable-next-line @typescript-eslint/no-this-alias -- the fake classes below are made by the recorder.
    const fake = this;
    class Recorder extends EventTarget {
      state = 'inactive';
      readonly mimeType = 'audio/webm';

      start(): void {
        this.state = 'recording';
        fake.recorder = this;
      }

      stop(): void {
        if (this.state === 'inactive') {
          throw new DOMException('inactive', 'InvalidStateError');
        }
        this.state = 'inactive';
        if (fake.tellsTheEnd) {
          queueMicrotask(() => {
            fake.speak(' end', this);
            this.dispatchEvent(new Event('stop'));
          });
        }
      }
    }
    class Context {
      constructor() {
        fake.contexts.add(this);
      }

      createAnalyser(): object {
        return { getByteTimeDomainData: (samples: Uint8Array) => samples.fill(128 + fake.loudness) };
      }

      createMediaStreamSource(): object {
        return { connect: () => undefined };
      }

      resume(): Promise<void> {
        return Promise.resolve();
      }

      close(): Promise<void> {
        fake.contexts.delete(this);
        return Promise.resolve();
      }
    }
    this.host = {
      navigator: {
        mediaDevices: {
          getUserMedia: () => new Promise((resolve, reject) => this.answers.push({ resolve, reject })),
        },
        permissions: {
          query: () =>
            this.permission === null
              ? Promise.reject(new TypeError('unknown name'))
              : Promise.resolve({ state: this.permission } as PermissionStatus),
        },
        wakeLock: {
          request: () => {
            const lock = { release: () => Promise.resolve(void this.locks.delete(lock)) };
            this.locks.add(lock);
            return Promise.resolve(lock as unknown as WakeLockSentinel);
          },
        },
      },
      MediaRecorder: Recorder as unknown as typeof MediaRecorder,
      AudioContext: Context as unknown as typeof AudioContext,
    };
  }

  /** How many requests wait for an answer. */
  get asked(): number {
    return this.answers.length;
  }

  /** What is still open: microphones, audio contexts and locks of the screen. */
  get open(): number {
    return this.microphones.size + this.contexts.size + this.locks.size;
  }

  /** The user allows the microphone, for the oldest request. */
  allow(): void {
    const track = new FakeTrack(this.microphones);
    this.track = track;
    this.answers.shift()?.resolve({ getTracks: () => [track] } as unknown as MediaStream);
  }

  /** The browser refuses the oldest request with the name of a DOM error. */
  refuse(name: string): void {
    this.answers.shift()?.reject(new DOMException('refused', name));
  }

  /** The recorder hands over a part of the sound. */
  speak(words: string, recorder: EventTarget | null = this.recorder): void {
    recorder?.dispatchEvent(Object.assign(new Event('dataavailable'), { data: new Blob([words]) }));
  }

  /** The browser tells something about the microphone: `mute`, `unmute` or `ended`. */
  tell(type: 'mute' | 'unmute' | 'ended'): void {
    this.track?.dispatchEvent(new Event(type));
  }

  /** The recorder fails. */
  break(): void {
    this.recorder?.dispatchEvent(new Event('error'));
  }
}

/** Hides the page or shows it again, as a locked phone or another tab does. */
export function setPageHidden(hidden: boolean): void {
  Object.defineProperty(document, 'visibilityState', { configurable: true, value: hidden ? 'hidden' : 'visible' });
  document.dispatchEvent(new Event('visibilitychange'));
}
