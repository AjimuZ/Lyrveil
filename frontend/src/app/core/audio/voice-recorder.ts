// The one recorder of voice notes: it asks for the microphone, records it, and gives it back on every path.
import { DOCUMENT } from '@angular/common';
import { DestroyRef, Injectable, InjectionToken, inject, signal } from '@angular/core';

import { SECURE_PAGE } from '../lan/secure-page';
import { setAudioSession } from './audio-session';
import { errorName } from './dom-error';
import { SoundEffects } from './sound-effects';
import { MAX_SECONDS } from './wav-encoder';

/** What the recorder uses of the browser. A part can be missing, and tests replace them all. */
export interface RecordingHost {
  readonly navigator: {
    readonly mediaDevices?: Pick<MediaDevices, 'getUserMedia'>;
    readonly permissions?: Pick<Permissions, 'query'>;
    readonly wakeLock?: Pick<WakeLock, 'request'>;
  };
  readonly MediaRecorder?: typeof MediaRecorder;
  readonly AudioContext?: typeof AudioContext;
}

export const RECORDING_HOST = new InjectionToken<RecordingHost>('RECORDING_HOST', {
  providedIn: 'root',
  factory: () => inject(DOCUMENT).defaultView ?? { navigator: {} },
});

/**
 * Why there is no recording. `insecure`: the page is not in HTTPS. `unsupported`: the browser cannot record. `denied`:
 * the user said no, and the browser asks again. `blocked`: the browser refuses without asking. `system`: the browser may,
 * and the device refuses it. `missing`: there is no microphone. `busy`: it does not answer. `failed`: anything else.
 */
export type MicrophoneProblem = 'insecure' | 'unsupported' | 'denied' | 'blocked' | 'system' | 'missing' | 'busy' | 'failed';

/** What ended a recording that is kept: the user, the limit of `MAX_SECONDS`, or a call, a locked screen, a lost device. */
export type RecordingEnd = 'user' | 'limit' | 'interrupted';

export type RecordingResult =
  | { readonly kind: 'recorded'; readonly sound: Blob; readonly ended: RecordingEnd }
  | { readonly kind: 'refused'; readonly problem: MicrophoneProblem }
  | { readonly kind: 'cancelled' };

/** `asking` until the browser gives the microphone or refuses it. */
export type RecorderPhase = 'idle' | 'asking' | 'recording';

/** How many levels the meter keeps, and how often it reads one and the time goes on. */
export const METER_LEVELS = 32;
export const TICK_MS = 100;
/** The browser hands over the sound this often, so that a recording cut off without a word still has all but its end. */
const CHUNK_MS = 1000;
/** How long the end of a recording is waited for before what is already here is used. */
export const LAST_CHUNK_MS = 3000;
/** A phone call silences the microphone. A shorter silence is a headset that changes over, and is let through. */
export const MUTE_GRACE_MS = 1000;

/** The peak is read from about 85 ms of sound at 48 kHz, so that little is missed between two ticks. */
const METER_SAMPLES = 4096;

const CONSTRAINTS: MediaStreamConstraints = {
  audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true },
};

const PROBLEMS: Readonly<Record<string, MicrophoneProblem>> = {
  NotFoundError: 'missing',
  OverconstrainedError: 'missing',
  NotReadableError: 'busy',
  AbortError: 'busy',
};

const CANCELLED: RecordingResult = { kind: 'cancelled' };

function release(stream: MediaStream): void {
  for (const track of stream.getTracks()) {
    track.stop();
  }
}

/**
 * Records one note at a time. `record` settles once, when the recording has ended for any reason, and never rejects.
 *
 * The microphone is given back as soon as the recording ends, before its sound is ready, and also when the browser
 * grants it after `cancel`. What was recorded is kept when the page is hidden (a locked screen, another app or tab), when
 * a call takes the microphone, when the device goes away and at the limit: only `cancel` drops it. The page never records
 * while it is out of sight, and plays no sound effect while it asks for the microphone or records (`SoundEffects`).
 */
@Injectable({ providedIn: 'root' })
export class VoiceRecorder {
  private readonly host = inject(RECORDING_HOST);
  private readonly document = inject(DOCUMENT);
  private readonly securePage = inject(SECURE_PAGE);
  private readonly effects = inject(SoundEffects);

  /** Counts the calls of `record` and `cancel`: the microphone granted to an earlier call goes back at once. */
  private request = 0;
  /** Ends the recording under way, or drops it with null. Null while nothing records. */
  private end: ((reason: RecordingEnd | null) => void) | null = null;

  private readonly phaseState = signal<RecorderPhase>('idle');
  private readonly elapsedState = signal(0);
  private readonly levelsState = signal<readonly number[]>([]);

  readonly phase = this.phaseState.asReadonly();
  readonly elapsedMs = this.elapsedState.asReadonly();
  /** How loud the last moments were, 0 to 100, the newest last; empty when the browser cannot tell. */
  readonly levels = this.levelsState.asReadonly();

  constructor() {
    inject(DestroyRef).onDestroy(() => this.cancel());
    this.effects.quietWhile(() => this.phaseState() !== 'idle');
  }

  /** Asks for the microphone and records until `stop`. Call it from a tap or a key: an iPhone asks again only then. */
  async record(): Promise<RecordingResult> {
    this.cancel();
    const request = this.request;
    const { mediaDevices } = this.host.navigator;
    const Recorder = this.host.MediaRecorder;
    if (!this.securePage) {
      return { kind: 'refused', problem: 'insecure' };
    }
    if (mediaDevices === undefined || Recorder === undefined) {
      return { kind: 'refused', problem: 'unsupported' };
    }
    this.phaseState.set('asking');
    this.effects.hush();
    setAudioSession('auto', this.document.defaultView?.navigator);
    let stream: MediaStream;
    try {
      stream = await mediaDevices.getUserMedia(CONSTRAINTS);
    } catch (failure) {
      const problem = await this.problemOf(failure);
      if (request !== this.request) {
        return CANCELLED;
      }
      this.phaseState.set('idle');
      return { kind: 'refused', problem };
    }
    if (request !== this.request) {
      release(stream);
      return CANCELLED;
    }
    return this.capture(stream, Recorder);
  }

  /** Ends the recording and keeps it. Does nothing while nothing records. */
  stop(): void {
    this.end?.('user');
  }

  /** Drops the recording, or the request for the microphone. */
  cancel(): void {
    this.request += 1;
    this.end?.(null);
    this.phaseState.set('idle');
  }

  private capture(stream: MediaStream, Recorder: typeof MediaRecorder): Promise<RecordingResult> {
    return new Promise((resolve) => {
      const chunks: Blob[] = [];
      const cleanups: (() => void)[] = [() => release(stream)];
      let recorder: MediaRecorder | null = null;
      let reason: RecordingEnd = 'user';
      let waiting: ReturnType<typeof setTimeout> | undefined;

      const listen = (target: EventTarget, type: string, listener: () => void): void => {
        target.addEventListener(type, listener);
        cleanups.push(() => target.removeEventListener(type, listener));
      };
      const deliver = (): void => {
        clearTimeout(waiting);
        const sound = new Blob(chunks, { type: recorder?.mimeType ?? '' });
        resolve(sound.size === 0 ? { kind: 'refused', problem: 'failed' } : { kind: 'recorded', sound, ended: reason });
      };
      const end = (why: RecordingEnd | null): void => {
        if (this.end !== end) {
          return;
        }
        this.end = null;
        this.phaseState.set('idle');
        try {
          recorder?.stop();
        } catch {
          // It had stopped by itself.
        }
        for (const cleanup of cleanups) {
          cleanup();
        }
        if (why === null) {
          resolve(CANCELLED);
          return;
        }
        reason = why;
        waiting = setTimeout(deliver, LAST_CHUNK_MS);
      };
      const interrupted = (): void => end('interrupted');
      const whenHidden = (): void => {
        if (this.document.visibilityState === 'hidden') {
          interrupted();
        }
      };

      this.end = end;
      this.elapsedState.set(0);
      this.levelsState.set([]);
      this.phaseState.set('recording');
      try {
        recorder = new Recorder(stream);
        recorder.addEventListener('dataavailable', (event) => chunks.push(event.data));
        // The last sound comes before this event. It also comes by itself, when the device goes away.
        recorder.addEventListener('stop', () => {
          interrupted();
          deliver();
        });
        recorder.addEventListener('error', interrupted);
        recorder.start(CHUNK_MS);
      } catch {
        end('interrupted');
        deliver();
        return;
      }
      for (const track of stream.getTracks()) {
        let silent: ReturnType<typeof setTimeout> | undefined;
        cleanups.push(() => clearTimeout(silent));
        listen(track, 'ended', interrupted);
        listen(track, 'mute', () => (silent = setTimeout(interrupted, MUTE_GRACE_MS)));
        listen(track, 'unmute', () => clearTimeout(silent));
      }
      cleanups.push(this.keepAwake(), this.count(stream, () => end('limit')));
      listen(this.document, 'visibilitychange', whenHidden);
      // The page can have been left while the microphone was opening.
      whenHidden();
    });
  }

  /** Tells the time and the level until the returned function is called, and calls `full` at the limit. */
  private count(stream: MediaStream, full: () => void): () => void {
    const startedAt = Date.now();
    const meter = this.meter(stream);
    const timer = setInterval(() => {
      const elapsed = Math.min(Date.now() - startedAt, MAX_SECONDS * 1000);
      this.elapsedState.set(elapsed);
      if (meter !== null) {
        this.levelsState.update((levels) => [...levels.slice(1 - METER_LEVELS), meter.level()]);
      }
      if (elapsed === MAX_SECONDS * 1000) {
        full();
      }
    }, TICK_MS);
    return () => {
      clearInterval(timer);
      meter?.close();
    };
  }

  /** Listens to how loud the microphone is. It is only a drawing: without it the recording is the same. */
  private meter(stream: MediaStream): { level(): number; close(): void } | null {
    const Context = this.host.AudioContext;
    if (Context === undefined) {
      return null;
    }
    let context: AudioContext | null = null;
    const close = (): void => void context?.close().catch(() => undefined);
    try {
      context = new Context();
      const analyser = context.createAnalyser();
      analyser.fftSize = METER_SAMPLES;
      context.createMediaStreamSource(stream).connect(analyser);
      // It starts suspended when the browser took a while to give the microphone.
      context.resume().catch(() => undefined);
      const samples = new Uint8Array(METER_SAMPLES);
      return {
        level: () => {
          analyser.getByteTimeDomainData(samples);
          // The square root lifts a quiet voice, which would hardly show.
          return Math.round(100 * Math.sqrt(samples.reduce((peak, sample) => Math.max(peak, Math.abs(sample - 128)), 0) / 128));
        },
        close,
      };
    } catch {
      close();
      return null;
    }
  }

  /** Keeps the screen on, because a phone that locks itself ends the recording. Returns what lets it go. */
  private keepAwake(): () => void {
    let over = false;
    let lock: WakeLockSentinel | null = null;
    const letGo = (held: WakeLockSentinel | null): void => void held?.release().catch(() => undefined);
    this.host.navigator.wakeLock?.request('screen').then(
      (granted) => {
        lock = granted;
        if (over) {
          letGo(granted);
        }
      },
      () => undefined,
    );
    return () => {
      over = true;
      letGo(lock);
    };
  }

  private async problemOf(failure: unknown): Promise<MicrophoneProblem> {
    const name = errorName(failure);
    if (name !== 'NotAllowedError') {
      return PROBLEMS[name] ?? 'failed';
    }
    try {
      const { state } = (await this.host.navigator.permissions?.query({ name: 'microphone' as PermissionName })) ?? {};
      return state === 'denied' ? 'blocked' : state === 'granted' ? 'system' : 'denied';
    } catch {
      // This browser does not say what it has remembered.
      return 'denied';
    }
  }
}
