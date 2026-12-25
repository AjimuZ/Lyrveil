// A scripted audio element for the specs: jsdom has the element but plays nothing.

/** Behaves as a browser's `<audio>` for what the player uses. The test says when sound starts, moves, ends or fails. */
export class FakeAudio extends EventTarget {
  preload = '';
  readyState = 0;
  paused = true;
  ended = false;
  error: MediaError | null = null;
  playbackRate = 1;
  defaultPlaybackRate = 1;
  /** Every address the element was given, in order. */
  readonly sources: string[] = [];
  private position = 0;
  private address: string | null = null;
  private pending: { resolve: () => void; reject: (failure: Error) => void } | null = null;

  /** The fake as the player's element. */
  get element(): HTMLAudioElement {
    return this as unknown as HTMLAudioElement;
  }

  get src(): string {
    return this.address ?? '';
  }

  set src(address: string) {
    this.address = address;
    this.sources.push(address);
    this.load();
  }

  get currentTime(): number {
    return this.position;
  }

  set currentTime(seconds: number) {
    this.position = seconds;
    this.ended = false;
    this.dispatchEvent(new Event('timeupdate'));
  }

  removeAttribute(name: string): void {
    if (name === 'src') {
      this.address = null;
    }
  }

  load(): void {
    this.settle('AbortError');
    this.readyState = 0;
    this.position = 0;
    this.ended = false;
    this.error = null;
    this.paused = true;
    this.playbackRate = this.defaultPlaybackRate;
  }

  play(): Promise<void> {
    this.paused = false;
    return new Promise((resolve, reject) => (this.pending = { resolve, reject }));
  }

  pause(): void {
    if (!this.paused) {
      this.paused = true;
      this.settle('AbortError');
      this.dispatchEvent(new Event('pause'));
    }
  }

  /** The length is known and the first sound is heard. */
  start(): void {
    this.readyState = 4;
    this.dispatchEvent(new Event('loadedmetadata'));
    this.dispatchEvent(new Event('playing'));
    this.pending?.resolve();
    this.pending = null;
  }

  end(): void {
    this.paused = true;
    this.ended = true;
    this.dispatchEvent(new Event('pause'));
    this.dispatchEvent(new Event('ended'));
  }

  /** The browser cannot fetch or play the address. */
  break(): void {
    this.error = { code: 4, message: '' } as MediaError;
    this.dispatchEvent(new Event('error'));
    this.settle('NotSupportedError');
  }

  /** `play` is refused with the name of a DOM error, or does nothing when no request waits. */
  settle(name: string): void {
    this.pending?.reject(new DOMException('refused', name));
    this.pending = null;
  }
}

/**
 * Puts scripted object URLs in place of those of jsdom, which wants its own kind of Blob. Returns the addresses still in
 * use. They are defined, not assigned: another spec of the same run may have left properties that cannot be assigned.
 */
export function fakeObjectUrls(): Set<string> {
  const open = new Set<string>();
  let made = 0;
  const create = (): string => {
    made += 1;
    open.add(`blob:test/${made}`);
    return `blob:test/${made}`;
  };
  const revoke = (address: string): void => void open.delete(address);
  Object.defineProperty(URL, 'createObjectURL', { configurable: true, writable: true, value: create });
  Object.defineProperty(URL, 'revokeObjectURL', { configurable: true, writable: true, value: revoke });
  return open;
}
