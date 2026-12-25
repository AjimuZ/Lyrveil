// lyr-voice-note: the sound of a message, with its play button, its waveform to jump in, its time and its speed.
import { ChangeDetectionStrategy, Component, computed, inject, input } from '@angular/core';

import { soundTime } from '../../core/audio/sound-time';
import { VoicePlayer } from '../../core/audio/voice-player';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { VoiceView } from './voice-message';

/** How many bars draw the 64 peaks: each bar is the louder of two. */
const BARS = 32;
/** The width and the height of the drawing, in its own units, and half the height of a bar of silence. */
const BAR_STEP = 2;
const MIDDLE = 50;
const QUIET = 3;
/** How far an arrow key and a page key move, in milliseconds. */
const STEP_MS = 1000;
const PAGE_MS = 5000;
const KEY_STEPS: Readonly<Record<string, number>> = {
  ArrowRight: STEP_MS,
  ArrowUp: STEP_MS,
  ArrowLeft: -STEP_MS,
  ArrowDown: -STEP_MS,
  PageUp: PAGE_MS,
  PageDown: -PAGE_MS,
};

/** The bars from `first` to `last`, not included, as the path of an SVG 64 units wide and 100 high. */
function barsPath(waveform: readonly number[], first: number, last: number): string {
  let path = '';
  for (let bar = first; bar < last; bar += 1) {
    const peak = Math.max(waveform[bar * 2] ?? 0, waveform[bar * 2 + 1] ?? 0);
    const half = Math.max(QUIET, Math.round((peak / 100) * (MIDDLE - QUIET)));
    path += `M${bar * BAR_STEP + 1} ${MIDDLE - half}V${MIDDLE + half}`;
  }
  return path;
}

/**
 * The sound of one message, or of a recording that is not sent yet. It draws what the shared `VoicePlayer` does with it
 * and never starts by itself. The transcript is not here: the bubble always shows it below.
 *
 * The waveform is only a drawing. Over it lies a range named **Posizione**, which says "0:05 di 0:18": arrow keys move a
 * second, page keys five. A tap or a finger that slides sideways moves it too, because Safari on an iPhone moves a range
 * only by its thumb; a finger that slides up or down still scrolls the chat. The played bars differ in color and end at
 * the line of the thumb.
 *
 * The height is the same in every state, so a long chat does not move when a voice is ready or cannot be played. While
 * the voice is being made (`sound` is null) nothing can be pressed.
 */
@Component({
  selector: 'lyr-voice-note',
  imports: [TranslatePipe, ObIcon],
  host: { role: 'group', '[attr.aria-label]': 'label()' },
  templateUrl: './voice-note.html',
  styleUrl: './voice-note.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class VoiceNote {
  readonly note = input.required<VoiceView>();

  protected readonly player = inject(VoicePlayer);
  private readonly translator = inject(Translator);

  private readonly current = computed(() => this.player.current() === this.note().id);
  protected readonly running = computed(
    () => this.current() && (this.player.state() === 'playing' || this.player.state() === 'loading'),
  );
  protected readonly failed = computed(() => this.current() && this.player.state() === 'failed');
  /** Never beyond the end, which the browser can report some milliseconds later than the server counted. */
  protected readonly position = computed(() =>
    this.current() ? Math.min(this.player.positionMs(), this.note().durationMs) : 0,
  );

  private readonly length = computed(() => soundTime(this.note().durationMs));
  protected readonly time = computed(() =>
    this.running() || this.position() > 0 ? `${soundTime(this.position())} / ${this.length()}` : this.length(),
  );
  protected readonly label = computed(() =>
    this.note().sound === null
      ? this.translator.t('conv.voice.message')
      : this.translator.t('conv.voice.named', { duration: this.length() }),
  );
  protected readonly positionText = computed(() =>
    this.translator.t('conv.voice.time', { position: soundTime(this.position()), duration: this.length() }),
  );
  protected readonly rate = computed(() => new Intl.NumberFormat(this.translator.locale()).format(this.player.rate()));

  private readonly playedBars = computed(() => {
    const { durationMs } = this.note();
    return durationMs > 0 ? Math.round((this.position() / durationMs) * BARS) : 0;
  });
  protected readonly played = computed(() => barsPath(this.note().waveform, 0, this.playedBars()));
  protected readonly rest = computed(() => barsPath(this.note().waveform, this.playedBars(), BARS));

  protected toggle(): void {
    const { id, sound } = this.note();
    if (sound !== null) {
      this.player.toggle({ id, sound });
    }
  }

  /** The range was moved: by the mouse, or by a screen reader's own gesture. */
  protected moved(event: Event): void {
    this.seek(Number((event.target as HTMLInputElement).value));
  }

  protected keyed(event: KeyboardEvent): void {
    const step = KEY_STEPS[event.key];
    if (step !== undefined) {
      event.preventDefault();
      this.seek(this.position() + step);
    }
  }

  /** A finger or a pen that slides along the waveform. The mouse has the range's own drag. */
  protected slid(event: PointerEvent): void {
    if (event.pointerType !== 'mouse' && event.buttons === 1) {
      this.seekTo(event);
    }
  }

  /** Moves to where the pointer is on the waveform. */
  protected seekTo(event: MouseEvent): void {
    const { left, width } = (event.target as HTMLElement).getBoundingClientRect();
    if (width > 0) {
      this.seek(((event.clientX - left) / width) * this.note().durationMs);
    }
  }

  private seek(positionMs: number): void {
    const { id, sound, durationMs } = this.note();
    if (sound !== null) {
      this.player.seek({ id, sound }, Math.round(Math.min(durationMs, Math.max(0, positionMs))));
    }
  }
}
