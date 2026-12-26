// The one player of voice notes: whatever plays goes through it, so two sounds are never heard together.
import { DOCUMENT } from '@angular/common';
import { DestroyRef, Injectable, InjectionToken, inject, signal } from '@angular/core';

import { setAudioSession } from './audio-session';
import { errorName } from './dom-error';
import { SoundEffects } from './sound-effects';

/** Creates the audio element, on the first note that plays. Replaced in tests, where no sound exists. */
export const AUDIO_ELEMENT_FACTORY = new InjectionToken<() => HTMLAudioElement>('AUDIO_ELEMENT_FACTORY', {
  providedIn: 'root',
  factory: () => {
    const document = inject(DOCUMENT);
    return () => document.createElement('audio');
  },
});

/** A sound to play: `id` names it for `current`, `sound` is its address or, before it is sent, the recording itself. */
export interface VoiceSource {
  readonly id: string;
  readonly sound: string | Blob;
  /** It plays at its own speed, whatever the user chose for the notes: a voice to judge must sound as it is. */
  readonly ownSpeed?: boolean;
}

/** `loading` until the first sound is heard. `failed` when the browser cannot get or play it; playing tries again. */
export type PlayerState = 'idle' | 'loading' | 'playing' | 'paused' | 'failed';

/** The speeds of a note, in the order in which the control goes through them. */
export const VOICE_RATES = [1, 1.5, 2] as const;

/** The refusals of `play` that are no failure of the sound: the browser wants a touch first, or it paused by itself. */
const WAITS: ReadonlySet<string> = new Set(['NotAllowedError', 'AbortError']);

/** The browser storage key of the speed. Like the text size, it belongs to the browser and not to a chat. */
export const VOICE_RATE_STORAGE_KEY = 'lyrveil.voice-rate';

/**
 * Plays one voice note at a time, and only when `toggle` is called: nothing starts by itself. It is one element for the
 * whole app because a long chat takes a row out of the page while its note plays, and because an iPhone lets an element
 * that a touch has started once play again (`prepare` is that touch, for a sound that is still being made).
 *
 * It makes and revokes the object URL of a recording that has no address yet. The screen that shows the notes calls
 * `stop` when the playing one leaves it. No sound effect is heard over a note (`SoundEffects`).
 */
@Injectable({ providedIn: 'root' })
export class VoicePlayer {
  private readonly createElement = inject(AUDIO_ELEMENT_FACTORY);
  private readonly document = inject(DOCUMENT);
  private readonly effects = inject(SoundEffects);

  private element: HTMLAudioElement | null = null;
  private objectUrl: string | null = null;
  /** Where to start, in milliseconds, once the length is known; null when there is nothing to wait for. */
  private startAt: number | null = null;
  /** The sound that is loaded has `ownSpeed`. */
  private ownSpeed = false;
  /** Counts the requests to play, so that the answer to an earlier one changes nothing. */
  private request = 0;

  private readonly currentState = signal<string | null>(null);
  private readonly playState = signal<PlayerState>('idle');
  private readonly positionState = signal(0);
  private readonly rateState = signal<number>(this.storedRate());

  /** The id of the note that plays, is paused or has failed; null when there is none. */
  readonly current = this.currentState.asReadonly();
  readonly state = this.playState.asReadonly();
  readonly positionMs = this.positionState.asReadonly();
  readonly rate = this.rateState.asReadonly();

  constructor() {
    inject(DestroyRef).onDestroy(() => this.stop());
    this.effects.quietWhile(() => this.playState() === 'loading' || this.playState() === 'playing');
  }

  /**
   * Readies the player, from a tap or a key, for a sound that `toggle` will start later without one. Does nothing while
   * a note is there.
   */
  prepare(): void {
    if (this.currentState() === null) {
      this.ensureElement().load();
    }
  }

  /** Plays `source` from where it was, or pauses it. Another note that plays stops. Call it from a tap or a key. */
  toggle(source: VoiceSource): void {
    const state = this.playState();
    if (this.currentState() === source.id && (state === 'playing' || state === 'loading')) {
      this.request += 1;
      this.playState.set('paused');
      this.element?.pause();
      return;
    }
    if (this.currentState() !== source.id || state === 'failed') {
      this.load(source, this.currentState() === source.id ? this.positionState() : 0);
    }
    void this.play();
  }

  /** Moves `source` to `positionMs`. A note that is not the current one becomes it, paused there. */
  seek(source: VoiceSource, positionMs: number): void {
    const position = Math.max(0, positionMs);
    if (this.currentState() !== source.id || this.playState() === 'failed') {
      this.load(source, position);
      return;
    }
    this.positionState.set(position);
    this.moveTo(position);
  }

  /** Goes to the next speed, and from the last one to the first. The browser remembers it. */
  cycleRate(): void {
    const next = VOICE_RATES[(VOICE_RATES.findIndex((rate) => rate === this.rateState()) + 1) % VOICE_RATES.length] ?? 1;
    this.rateState.set(next);
    this.applyRate();
    try {
      this.document.defaultView?.localStorage.setItem(VOICE_RATE_STORAGE_KEY, String(next));
    } catch {
      // A browser that keeps nothing plays at this speed until the page is loaded again.
    }
  }

  /** Stops and lets go of the sound. With `id`, only when that note is the current one. */
  stop(id?: string): void {
    if (this.currentState() === null || (id !== undefined && id !== this.currentState())) {
      return;
    }
    this.release();
    this.currentState.set(null);
    this.playState.set('idle');
    this.positionState.set(0);
  }

  private load(source: VoiceSource, positionMs: number): void {
    this.release();
    this.ownSpeed = source.ownSpeed === true;
    const audio = this.ensureElement();
    if (typeof source.sound === 'string') {
      audio.src = source.sound;
    } else {
      this.objectUrl = URL.createObjectURL(source.sound);
      audio.src = this.objectUrl;
    }
    // A new source goes back to the default speed, so both are set.
    this.applyRate();
    this.startAt = positionMs > 0 ? positionMs : null;
    this.currentState.set(source.id);
    this.playState.set('paused');
    this.positionState.set(positionMs);
  }

  private async play(): Promise<void> {
    const request = ++this.request;
    this.playState.set('loading');
    this.effects.hush();
    setAudioSession('playback', this.document.defaultView?.navigator);
    try {
      await this.ensureElement().play();
    } catch (failure) {
      if (request === this.request && this.playState() === 'loading') {
        this.playState.set(WAITS.has(errorName(failure)) ? 'paused' : 'failed');
      }
    }
  }

  private moveTo(positionMs: number): void {
    const audio = this.ensureElement();
    if (audio.readyState < 1) {
      // Safari forgets a position that is set before the length is known.
      this.startAt = positionMs;
      return;
    }
    this.startAt = null;
    audio.currentTime = positionMs / 1000;
  }

  private applyRate(): void {
    if (this.element !== null) {
      const rate = this.ownSpeed ? 1 : this.rateState();
      this.element.defaultPlaybackRate = rate;
      this.element.playbackRate = rate;
    }
  }

  /** Lets go of the sound that is loaded: the element forgets its address, and the memory of a recording is freed. */
  private release(): void {
    this.request += 1;
    this.startAt = null;
    if (this.element !== null) {
      this.element.pause();
      this.element.removeAttribute('src');
      this.element.load();
    }
    if (this.objectUrl !== null) {
      URL.revokeObjectURL(this.objectUrl);
      this.objectUrl = null;
    }
  }

  private ensureElement(): HTMLAudioElement {
    if (this.element !== null) {
      return this.element;
    }
    const audio = this.createElement();
    // Nothing is fetched until the user plays it.
    audio.preload = 'none';
    audio.addEventListener('loadedmetadata', () => {
      if (this.startAt !== null) {
        this.moveTo(this.startAt);
      }
    });
    // An event can come late, for the sound that was there before or after a second tap, so each one is checked against
    // what the element says now.
    audio.addEventListener('playing', () =>
      this.whenCurrent(() => {
        if (!audio.paused) {
          this.playState.set('playing');
        }
      }),
    );
    audio.addEventListener('pause', () => {
      if (audio.paused && this.playState() === 'playing') {
        this.playState.set('paused');
      }
    });
    audio.addEventListener('timeupdate', () =>
      this.whenCurrent(() => {
        if (this.startAt === null) {
          this.positionState.set(audio.currentTime * 1000);
        }
      }),
    );
    audio.addEventListener('ended', () =>
      this.whenCurrent(() => {
        if (audio.ended) {
          audio.currentTime = 0;
          this.positionState.set(0);
          this.playState.set('paused');
        }
      }),
    );
    audio.addEventListener('error', () =>
      this.whenCurrent(() => {
        if (audio.error !== null) {
          this.playState.set('failed');
        }
      }),
    );
    this.element = audio;
    return audio;
  }

  private whenCurrent(change: () => void): void {
    if (this.currentState() !== null) {
      change();
    }
  }

  private storedRate(): number {
    try {
      const stored = Number(this.document.defaultView?.localStorage.getItem(VOICE_RATE_STORAGE_KEY));
      return VOICE_RATES.find((rate) => rate === stored) ?? 1;
    } catch {
      return 1;
    }
  }
}
