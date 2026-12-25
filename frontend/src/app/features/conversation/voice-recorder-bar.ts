// lyr-voice-recorder-bar: the recording in the place of the composer, while it is made and while it waits to be sent.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  untracked,
  viewChild,
} from '@angular/core';

import { soundTime } from '../../core/audio/sound-time';
import { METER_LEVELS } from '../../core/audio/voice-recorder';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { ObIcon } from '../../shared/ui/icon';
import { BARS_HEIGHT, BAR_STEP, barsPath } from './voice-bars';
import { VoiceInput, VoiceInputMode } from './voice-input';
import { VoiceNote } from './voice-note';

/**
 * Draws what `VoiceInput` does. One tap started the recording and the hands are free: the bin, **Ferma** and **Invia**
 * are buttons, and no gesture is needed (ADR 0113). The focus follows the control that matters next: **Annulla** while
 * the browser asks, **Ferma** while it records, **Invia** once the recording can be heard. It stays where it is when the
 * bar appears with a recording that was already waiting.
 *
 * Esc withdraws the question for the microphone and stops a recording, which stays. It never throws one away.
 */
@Component({
  selector: 'lyr-voice-recorder-bar',
  imports: [TranslatePipe, ObIcon, VoiceNote],
  templateUrl: './voice-recorder-bar.html',
  // The band, its field and the round button are the composer's.
  styleUrls: ['./conversation-composer.scss', './voice-recorder-bar.scss'],
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class VoiceRecorderBar {
  protected readonly voice = inject(VoiceInput);
  private readonly injector = inject(Injector);
  private readonly discardButton = viewChild.required<ElementRef<HTMLButtonElement>>('discard');
  private readonly stopButton = viewChild<ElementRef<HTMLButtonElement>>('stop');
  private readonly sendButton = viewChild<ElementRef<HTMLButtonElement>>('send');

  protected readonly meterBox = `0 0 ${METER_LEVELS * BAR_STEP} ${BARS_HEIGHT}`;
  protected readonly time = computed(() => soundTime(this.voice.elapsedMs()));
  /** The levels enter from the right. Before there are enough of them the others are silence. */
  protected readonly meter = computed(() => {
    const levels = this.voice.levels();
    return barsPath([...Array<number>(METER_LEVELS - levels.length).fill(0), ...levels]);
  });

  constructor() {
    let before: VoiceInputMode = 'none';
    effect(() => {
      const mode = this.voice.mode();
      untracked(() => {
        if (mode === 'asking' || mode === 'recording' || (mode === 'preview' && before !== 'none')) {
          afterNextRender(() => this.focus(), { injector: this.injector });
        }
        before = mode;
      });
    });
  }

  /** Puts the focus on the control that matters now. */
  focus(): void {
    const button = this.voice.mode() === 'preview' ? this.sendButton() : this.stopButton();
    (button ?? this.discardButton()).nativeElement.focus();
  }

  protected escape(event: Event): void {
    const mode = this.voice.mode();
    if (mode === 'asking') {
      event.preventDefault();
      this.voice.discard();
    } else if (mode === 'recording') {
      event.preventDefault();
      this.voice.stop();
    }
  }

  /** Enter held down presses each button that takes the focus, and would send a recording that nobody heard. */
  protected held(event: Event): void {
    if ((event as KeyboardEvent).repeat) {
      event.preventDefault();
    }
  }
}
