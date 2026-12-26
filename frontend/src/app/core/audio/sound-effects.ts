// The sound effects of the app: the browser makes them from recipes, and the user can switch them off.
import { DOCUMENT } from '@angular/common';
import { DestroyRef, Injectable, InjectionToken, inject, signal, untracked } from '@angular/core';

import { setAudioSession } from './audio-session';
import {
  ATTACK_SECONDS,
  Note,
  PARTIALS,
  REST_MS,
  SILENCE,
  SOUND_GROUPS,
  SOUND_RECIPES,
  SoundGroup,
  SoundName,
  SoundVolume,
  VOLUME_LEVELS,
  isSoundVolume,
  soundSeconds,
} from './sound-recipes';

/** Makes the audio context of the effects, or null where the browser has none. Replaced in tests, where none exists. */
export const AUDIO_CONTEXT_FACTORY = new InjectionToken<() => AudioContext | null>('AUDIO_CONTEXT_FACTORY', {
  providedIn: 'root',
  factory: () => {
    const view = inject(DOCUMENT).defaultView as { readonly AudioContext?: typeof AudioContext } | null;
    return () => (view?.AudioContext === undefined ? null : new view.AudioContext());
  },
});

/** The browser storage keys. Like the size of the messages, both belong to the browser: a phone and a PC need not agree. */
export const SOUNDS_STORAGE_KEY = 'lyrveil.sounds';
export const SOUND_VOLUME_STORAGE_KEY = 'lyrveil.sound-volume';

/** A sound that the browser lets start later than this says nothing true any more, and is dropped. */
export const LATE_MS = 500;
/** How long the audio device stays open after the last sound. */
export const IDLE_MS = 3000;
/** For this long after the page is shown again no news and no failure is heard: what it finds came while nobody looked. */
export const RETURN_MS = 5000;
/** The silence between two sounds that follow each other, and between the two of the sample, in seconds. */
const GAP_SECONDS = 0.05;
const SAMPLE_GAP_SECONDS = 0.45;
/** How long the sample is given before it can be asked for again. */
const SAMPLE_MS = 1000;
/** A sound starts this much after it is asked for, so that its first note is not cut while the audio device opens. */
const LEAD_SECONDS = 0.02;
/** How fast `hush` takes a sound away, in seconds: at once to the ear, and without a click. */
const HUSH_SECONDS = 0.005;
/** What the browser takes for a touch of the page. The listeners run before the button that was pressed does its work. */
const TOUCHES = ['click', 'keydown'] as const;

/**
 * Plays one short sound for each moment of `SoundName`, or nothing. It never plays:
 * - while the user keeps the effects off (**Impostazioni**, of this browser);
 * - while a `quietWhile` test says so: a voice message plays, or the microphone is open;
 * - during the rest that follows another sound of the same group (`REST_MS`), so ten replies in a row are one sound;
 * - in a page out of sight, but for `arrived`;
 * - for what the page finds when it is shown again: no news for a moment, and no failure until the user sends something.
 *   The moment is over when the page is hidden again;
 * - before the first touch of the page, when no browser allows it, and late, when the browser took its time.
 *
 * Two sounds are never heard together: the second one waits for the end of the first. A sound never says something that
 * the screen does not. The audio context is made at the first touch and sleeps `IDLE_MS` after the last sound, so an open
 * page keeps no audio device busy.
 */
@Injectable({ providedIn: 'root' })
export class SoundEffects {
  private readonly document = inject(DOCUMENT);
  private readonly createContext = inject(AUDIO_CONTEXT_FACTORY);

  /** The one context, with the volume that every sound goes through. Null until the first touch. */
  private output: { readonly context: AudioContext; readonly volume: GainNode } | null = null;
  /** The browser has let the context run the last time. If not, the next touch asks again. */
  private allowed = false;
  private sleeping: ReturnType<typeof setTimeout> | undefined;
  /** When each group may be heard again. */
  private readonly restsUntil: Record<SoundGroup, number> = { sent: 0, news: 0, alert: 0 };
  /** Until when each group tells what the page found when it was shown again. */
  private readonly foundUntil: Record<SoundGroup, number> = { sent: 0, news: 0, alert: 0 };
  private sampleUntil = 0;
  /** When the last sound ends, in the time of the context. */
  private endsAt = 0;
  private readonly quiet: (() => boolean)[] = [];

  private readonly onState = signal(this.storedOn());
  private readonly volumeState = signal(this.storedVolume());

  /** Whether this browser plays the effects. */
  readonly on = this.onState.asReadonly();
  readonly volume = this.volumeState.asReadonly();
  /** Whether a sound asked for now would be heard: the effects are on, and the browser has let them play. */
  get ready(): boolean {
    return this.allowed && untracked(() => this.audible());
  }

  constructor() {
    inject(DestroyRef).onDestroy(() => this.end());
  }

  /** Waits for the first touch, and follows the page and the other tabs of this browser. Called once for each page. */
  start(): void {
    this.document.defaultView?.addEventListener('storage', this.changedElsewhere);
    this.document.addEventListener('visibilitychange', this.pageTurned);
    for (const type of TOUCHES) {
      this.document.addEventListener(type, this.touched, { capture: true });
    }
  }

  /** Switches the effects of this browser. Returns false when it refuses to keep the choice: it lasts until a reload. */
  turn(on: boolean): boolean {
    this.onState.set(on);
    if (!on) {
      this.hush();
    }
    return this.keep(SOUNDS_STORAGE_KEY, on ? 'on' : 'off');
  }

  /** Changes the volume at once, also of a sound that rings. Returns false as `turn` does. */
  setVolume(volume: SoundVolume): boolean {
    this.volumeState.set(volume);
    this.applyVolume();
    return this.keep(SOUND_VOLUME_STORAGE_KEY, volume);
  }

  /** Keeps every sound away while `test` says true. For the services that play or record; it holds for good. */
  quietWhile(test: () => boolean): void {
    this.quiet.push(test);
  }

  /** Ends what rings now. */
  hush(): void {
    if (this.output !== null) {
      const { context, volume } = this.output;
      volume.gain.setTargetAtTime(0, context.currentTime, HUSH_SECONDS);
    }
  }

  /**
   * Plays `name`, or nothing (see the class). Returns whether the user hears it, as far as that is known now: the browser
   * can still be too late with it. It reads no signal of the caller's, so an effect can call it.
   */
  play(name: SoundName): boolean {
    return untracked(() => {
      const now = Date.now();
      const group = SOUND_GROUPS[name];
      if (name === 'sent') {
        // What fails from now on can be what the user has just sent.
        this.foundUntil.alert = 0;
      }
      const unseen = this.document.visibilityState === 'hidden' && name !== 'arrived';
      const rests = now < Math.max(this.restsUntil[group], this.foundUntil[group]);
      if (this.output === null || unseen || rests || !this.audible()) {
        return false;
      }
      this.restsUntil[group] = now + REST_MS[group];
      void this.sound([name]);
      return true;
    });
  }

  /** Lets the user hear the volume, from a tap: a message that goes and one that comes. A second tap at once does nothing. */
  sample(): void {
    const now = Date.now();
    if (now >= this.sampleUntil && this.audible()) {
      this.sampleUntil = now + SAMPLE_MS;
      void this.sound(['sent', 'received'], SAMPLE_GAP_SECONDS);
    }
  }

  /** Whether a sound may be heard now, as far as the user and the voice messages are concerned. */
  private audible(): boolean {
    return this.onState() && !this.quiet.some((test) => test());
  }

  /** Plays `names` one after the other with `gap` seconds between them, after what rings now. */
  private async sound(names: readonly SoundName[], gap = GAP_SECONDS): Promise<void> {
    const asked = Date.now();
    const context = await this.wake();
    // The browser can answer at the next touch, minutes later, and a voice message can have started meanwhile.
    if (context === null || Date.now() - asked > LATE_MS || !this.audible()) {
      return;
    }
    this.applyVolume();
    let start = Math.max(context.currentTime + LEAD_SECONDS, this.endsAt + GAP_SECONDS);
    for (const name of names) {
      for (const note of SOUND_RECIPES[name]) {
        this.ring(note, start + note.at);
      }
      this.endsAt = start + soundSeconds(name);
      start = this.endsAt + gap;
    }
  }

  /** Opens the audio device and lets it close IDLE_MS later. Resolves to null when the browser has none or refuses. */
  private async wake(): Promise<AudioContext | null> {
    this.allowed = false;
    clearTimeout(this.sleeping);
    try {
      this.output ??= this.open();
      if (this.output === null) {
        return null;
      }
      const { context } = this.output;
      // On an iPhone: with the silent switch on nothing is heard, and the music of another app goes on.
      setAudioSession('ambient', this.document.defaultView?.navigator);
      // Also when it runs: it can be about to sleep.
      await context.resume();
      this.allowed = true;
      clearTimeout(this.sleeping);
      this.sleeping = setTimeout(() => void context.suspend().catch(() => undefined), IDLE_MS);
      return context;
    } catch {
      return null;
    }
  }

  private open(): { context: AudioContext; volume: GainNode } | null {
    const context = this.createContext();
    if (context === null) {
      return null;
    }
    const volume = context.createGain();
    volume.connect(context.destination);
    return { context, volume };
  }

  private applyVolume(): void {
    if (this.output !== null) {
      const { context, volume } = this.output;
      volume.gain.cancelScheduledValues(context.currentTime);
      volume.gain.setValueAtTime(VOLUME_LEVELS[this.volumeState()], context.currentTime);
    }
  }

  /** Schedules `note` at `start`, in the time of the context. Its oscillators go away by themselves when they end. */
  private ring(note: Note, start: number): void {
    if (this.output === null) {
      return;
    }
    const { context, volume } = this.output;
    for (const partial of PARTIALS) {
      const end = start + note.seconds * partial.ring;
      const loudest = note.level * partial.level;
      const tone = context.createOscillator();
      tone.type = 'sine';
      tone.frequency.setValueAtTime(note.pitch * partial.ratio, start);
      if (note.glideTo !== undefined) {
        tone.frequency.exponentialRampToValueAtTime(note.glideTo * partial.ratio, end);
      }
      const loudness = context.createGain();
      loudness.gain.setValueAtTime(0, start);
      loudness.gain.linearRampToValueAtTime(loudest, start + ATTACK_SECONDS);
      loudness.gain.exponentialRampToValueAtTime(loudest * SILENCE, end);
      tone.connect(loudness).connect(volume);
      tone.start(start);
      tone.stop(end);
    }
  }

  /** The first touch of the page opens the sound for all that comes later without one, which Safari asks for. */
  private readonly touched = (): void => {
    if (!this.allowed && this.audible()) {
      void this.wake();
    }
  };

  private readonly pageTurned = (): void => {
    // A page that goes out of sight again finds nothing: what arrives from now on arrives there.
    const until = this.document.visibilityState === 'hidden' ? 0 : Date.now() + RETURN_MS;
    this.foundUntil.news = until;
    this.foundUntil.alert = until;
  };

  /** Another tab of this browser changed the settings: they hold here too. A null key is a storage that was emptied. */
  private readonly changedElsewhere = (event: StorageEvent): void => {
    if (event.key === null || event.key === SOUNDS_STORAGE_KEY || event.key === SOUND_VOLUME_STORAGE_KEY) {
      this.onState.set(this.storedOn());
      this.volumeState.set(this.storedVolume());
      if (!this.onState()) {
        this.hush();
      }
    }
  };

  private storedOn(): boolean {
    return this.stored(SOUNDS_STORAGE_KEY) !== 'off';
  }

  private storedVolume(): SoundVolume {
    const volume = this.stored(SOUND_VOLUME_STORAGE_KEY);
    return isSoundVolume(volume) ? volume : 'normal';
  }

  /** What this browser keeps under `key`; null when it keeps nothing there, and when it refuses to say. */
  private stored(key: string): string | null {
    try {
      return this.document.defaultView?.localStorage.getItem(key) ?? null;
    } catch {
      return null;
    }
  }

  private keep(key: string, value: string): boolean {
    try {
      const storage = this.document.defaultView?.localStorage;
      storage?.setItem(key, value);
      return storage !== undefined;
    } catch {
      return false;
    }
  }

  private end(): void {
    clearTimeout(this.sleeping);
    this.document.defaultView?.removeEventListener('storage', this.changedElsewhere);
    this.document.removeEventListener('visibilitychange', this.pageTurned);
    for (const type of TOUCHES) {
      this.document.removeEventListener(type, this.touched, { capture: true });
    }
    void this.output?.context.close().catch(() => undefined);
    this.output = null;
  }
}
