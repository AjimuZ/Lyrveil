// The recording of the open chat, from the first tap to the sound that is sent or thrown away.
import { DestroyRef, Injectable, InjectionToken, Injector, computed, effect, inject, signal, untracked } from '@angular/core';

import { SoundEffects } from '../../core/audio/sound-effects';
import { soundTime } from '../../core/audio/sound-time';
import { VoicePlayer } from '../../core/audio/voice-player';
import { MicrophoneProblem, RecordingEnd, VoiceRecorder } from '../../core/audio/voice-recorder';
import {
  MAX_FILE_BYTES,
  MAX_SECONDS,
  SoundDecoder,
  SoundError,
  SoundProblem,
  VoiceTake,
  decodeSound,
  toTake,
} from '../../core/audio/wav-encoder';
import { TextKey, Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { warnBeforeUnload } from '../../core/shell/unload-warning';
import { takeView } from './voice-message';
import { VoiceOutbox } from './voice-outbox';

/** Decodes what the browser recorded. Replaced in tests, where nothing can. */
export const SOUND_DECODER = new InjectionToken<SoundDecoder>('SOUND_DECODER', {
  providedIn: 'root',
  factory: () => decodeSound,
});

/** How long before the limit the user is told. */
export const WARNING_SECONDS = 15;

/** `preparing` while the sound becomes a WAV, and `preview` while one waits in the chat to be heard and sent. */
export type VoiceInputMode = 'none' | 'asking' | 'recording' | 'preparing' | 'preview';

const ENDED_TEXT = {
  limit: 'conv.voice.limit',
  interrupted: 'conv.voice.interrupted',
} as const satisfies Record<Exclude<RecordingEnd, 'user'>, TextKey>;

/** A recording under way. It belongs to the chat where it began, wherever the user is when it ends. */
interface Work {
  readonly chat: string;
  /** It is sent as soon as it is ready, and not shown first. */
  sends: boolean;
  dropped: boolean;
}

/** Why there is no recording, for the dialog that helps, and why the file chosen in its place could not be used. */
export interface MicrophoneHelp {
  readonly chat: string;
  readonly problem: MicrophoneProblem;
  readonly file: SoundProblem | null;
}

/**
 * What the recorder bar shows and does for the chat that `follow` names. The conversation screen provides it.
 *
 * A recording ends as `stop` ends it when the user goes to another chat, page or screen, and waits in its chat
 * (`VoiceOutbox`). So nothing that was said is lost, and the microphone is never open for a chat that is not there.
 * Only `discard` throws a recording away. `notice` says why one ended by itself or was too short, and is announced once;
 * the first of the two has a sound as well, because who speaks does not look at the screen.
 * `help` says why there is none, and `choose` takes a sound file in its place.
 */
@Injectable()
export class VoiceInput {
  private readonly recorder = inject(VoiceRecorder);
  private readonly outbox = inject(VoiceOutbox);
  private readonly player = inject(VoicePlayer);
  private readonly decode = inject(SOUND_DECODER);
  private readonly announcer = inject(Announcer);
  private readonly translator = inject(Translator);
  private readonly sounds = inject(SoundEffects);

  private readonly chat = signal('');
  private readonly work = signal<Work | null>(null);
  private readonly noticeState = signal<{ readonly chat: string; readonly text: TextKey } | null>(null);
  private readonly helpState = signal<MicrophoneHelp | null>(null);
  private readonly draft = computed(() => this.outbox.drafts().get(this.chat()) ?? null);

  readonly mode = computed<VoiceInputMode>(() => {
    if (this.work()?.chat === this.chat()) {
      const phase = this.recorder.phase();
      return phase === 'idle' ? 'preparing' : phase;
    }
    return this.draft() === null ? 'none' : 'preview';
  });
  /** The recording that waits in the chat, as the player shows it. */
  readonly preview = computed(() => {
    const draft = this.draft();
    return draft === null ? null : takeView(`preview-${this.chat()}`, draft);
  });
  readonly notice = computed(() => {
    const notice = this.noticeState();
    return notice?.chat === this.chat() ? notice.text : null;
  });
  readonly help = computed(() => {
    const help = this.helpState();
    return help?.chat === this.chat() ? help : null;
  });
  readonly elapsedMs = this.recorder.elapsedMs;
  readonly levels = this.recorder.levels;
  /** The limit is near. */
  readonly ending = computed(
    () => this.mode() === 'recording' && this.recorder.elapsedMs() >= (MAX_SECONDS - WARNING_SECONDS) * 1000,
  );

  constructor() {
    inject(DestroyRef).onDestroy(() => this.leave());
    warnBeforeUnload(
      computed(() => this.work() !== null && this.recorder.phase() !== 'asking'),
      inject(Injector),
    );
    effect(() => {
      if (this.ending()) {
        untracked(() => this.announcer.announce(this.translator.t('conv.voice.ending', { seconds: WARNING_SECONDS })));
      }
    });
    // A note that starts would be recorded too, and an iPhone that plays takes the microphone away.
    effect(() => {
      if (this.player.state() === 'loading') {
        untracked(() => this.stop());
      }
    });
  }

  /** Shows the recording of `chat`. One under way in another chat ends and waits there. */
  follow(chat: string): void {
    if (this.work()?.chat !== chat) {
      this.leave();
    }
    this.chat.set(chat);
  }

  /** The bar goes out of sight: the recording ends and is kept, and a question for the microphone is withdrawn. */
  leave(): void {
    const work = this.work();
    if (work === null) {
      return;
    }
    if (this.recorder.phase() === 'asking') {
      this.drop(work);
    } else {
      this.recorder.stop();
    }
  }

  /** Starts to record. Call it from a tap or a key, or an iPhone does not ask for the microphone. */
  async record(): Promise<void> {
    if (this.mode() !== 'none') {
      return;
    }
    const work = this.begin();
    const result = await this.recorder.record();
    if (result.kind === 'recorded') {
      await this.prepare(work, result.sound, result.ended);
    } else if (result.kind === 'refused' && !work.dropped) {
      this.helpState.set({ chat: work.chat, problem: result.problem, file: null });
    }
    this.finish(work);
  }

  /** Takes a sound file while `help` is open. It waits to be heard; one that cannot be used opens the help again. */
  async choose(file: Blob): Promise<void> {
    const help = this.help();
    if (help === null || this.mode() !== 'none') {
      return;
    }
    const work = this.begin();
    try {
      if (file.size > MAX_FILE_BYTES) {
        throw new SoundError('tooLong');
      }
      const take = await toTake(file, 'refuse', this.decode);
      if (!work.dropped) {
        this.keep(work, take);
      }
    } catch (failure) {
      if (!work.dropped) {
        this.helpState.set({ ...help, file: failure instanceof SoundError ? failure.problem : 'unreadable' });
      }
    }
    this.finish(work);
  }

  /** Ends the recording, which can then be heard. */
  stop(): void {
    if (this.mode() === 'recording') {
      this.recorder.stop();
    }
  }

  /** Sends the recording: the one that waits, or the one under way as soon as it has ended. */
  send(): void {
    const work = this.work();
    if (this.mode() === 'recording' && work !== null) {
      work.sends = true;
      this.recorder.stop();
      return;
    }
    const draft = this.draft();
    if (this.mode() === 'preview' && draft !== null) {
      this.dismiss();
      // It leaves with a sound, and none is heard while a note plays.
      this.player.stop(this.preview()?.id);
      this.outbox.drop(this.chat());
      this.outbox.send(this.chat(), draft);
    }
  }

  /** Throws the recording away, or withdraws the question for the microphone. */
  discard(): void {
    const mode = this.mode();
    const work = this.work();
    if (mode === 'none') {
      return;
    }
    this.dismiss();
    if (mode === 'preview' || work === null) {
      this.outbox.drop(this.chat());
    } else {
      this.drop(work);
    }
    if (mode !== 'asking') {
      this.announcer.announce(this.translator.t('conv.voice.discarded'));
    }
  }

  /** Takes the notice and the help away: the user has read them and goes on. */
  dismiss(): void {
    this.noticeState.set(null);
    this.helpState.set(null);
  }

  private begin(): Work {
    const work: Work = { chat: this.chat(), sends: false, dropped: false };
    this.dismiss();
    this.player.stop();
    this.work.set(work);
    return work;
  }

  private async prepare(work: Work, sound: Blob, ended: RecordingEnd): Promise<void> {
    let take: VoiceTake;
    try {
      take = await toTake(sound, 'cut', this.decode);
    } catch (failure) {
      if (work.dropped) {
        return;
      }
      if (failure instanceof SoundError && failure.problem === 'tooShort') {
        this.tell(work.chat, 'conv.voice.no.tooShort');
      } else {
        this.helpState.set({ chat: work.chat, problem: 'failed', file: null });
      }
      return;
    }
    if (work.dropped) {
      return;
    }
    if (work.sends) {
      this.outbox.send(work.chat, take);
      return;
    }
    if (ended === 'user') {
      this.keep(work, take);
    } else {
      this.outbox.keep(work.chat, take);
      this.tell(work.chat, ENDED_TEXT[ended]);
      this.sounds.play('alert');
    }
  }

  /** Leaves `take` in its chat, and says that it is there. */
  private keep(work: Work, take: VoiceTake): void {
    this.outbox.keep(work.chat, take);
    if (work.chat === this.chat()) {
      this.announcer.announce(this.translator.t('conv.voice.ready', { duration: soundTime(take.durationMs) }));
    }
  }

  /** Ends `work` now: the browser may never answer the question for the microphone. */
  private drop(work: Work): void {
    work.dropped = true;
    this.finish(work);
    this.recorder.cancel();
  }

  private finish(work: Work): void {
    this.work.update((current) => (current === work ? null : current));
  }

  private tell(chat: string, text: TextKey): void {
    this.noticeState.set({ chat, text });
    if (chat === this.chat()) {
      this.announcer.announce(this.translator.t(text));
    }
  }
}
