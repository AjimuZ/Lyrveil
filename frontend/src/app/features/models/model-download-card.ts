// lyr-model-download-card: the open model download, how far it is, and its **Pausa**, **Riprendi** and **Annulla**.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  signal,
  untracked,
  viewChild,
} from '@angular/core';

import { sizeText } from '../../core/i18n/size-text';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { focusMainHeading } from '../../core/shell/focus';
import { ObIcon } from '../../shared/ui/icon';
import { itemText } from './model-download-text';
import { ModelDownloadsStore } from './model-downloads-store';
import { ModelDownload, isWorking, percentOf } from './model-downloads.model';

const MEGABYTE = 1024 ** 2;
const MINUTE_S = 60;
const HOUR_S = 3600;

/**
 * Nothing while no download is open. Otherwise its state in words, the bar with its percent, the bytes, the speed and
 * the time left while they are known, the state of each model when there are more, and the reason of a failure.
 *
 * One button keeps its place and changes its word: **Pausa** while the download works, **Riprendi** after a pause or an
 * interruption, **Riprova** after a failure. **Annulla** asks once, because the unfinished files are deleted; the focus
 * goes to **Continua** and comes back. While the download is being cancelled both buttons stay and do nothing. When the
 * card goes with the focus inside, the focus goes to the heading of the page. The host holds `ModelDownloadsStore`.
 */
@Component({
  selector: 'lyr-model-download-card',
  imports: [TranslatePipe, ObIcon],
  templateUrl: './model-download-card.html',
  styleUrl: './model-download-card.scss',
  // The fill of the bar, a percentage the stylesheet hands to `.ob-bar`.
  host: { '[style.--downloaded]': 'filled()' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ModelDownloadCard {
  protected readonly store = inject(ModelDownloadsStore);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly title = viewChild<ElementRef<HTMLElement>>('title');
  private readonly keep = viewChild<ElementRef<HTMLElement>>('keep');
  private readonly ask = viewChild<ElementRef<HTMLElement>>('ask');

  protected readonly itemText = itemText;
  protected readonly percentOf = percentOf;
  /** **Annulla** was pressed and waits for the answer. */
  protected readonly confirming = signal(false);

  protected readonly percent = computed(() => {
    const download = this.store.open();
    return download === null ? 0 : percentOf(download);
  });
  protected readonly filled = computed(() => `${this.percent()}%`);
  /** Whether the buttons wait: a command is under way, or the download is being cancelled. */
  protected readonly locked = computed(() => this.store.busy() || this.store.open()?.state === 'cancelling');
  protected readonly speed = computed(() => {
    const speed = this.store.open()?.bytes_per_second ?? null;
    return speed === null
      ? null
      : new Intl.NumberFormat(this.translator.locale(), {
          style: 'unit',
          unit: 'megabyte-per-second',
          maximumFractionDigits: 1,
        }).format(speed / MEGABYTE);
  });
  protected readonly timeLeft = computed(() => {
    const seconds = this.store.open()?.seconds_left ?? null;
    if (seconds === null) {
      return null;
    }
    if (seconds < MINUTE_S) {
      return this.translator.t('models.download.lastMinute');
    }
    // Minutes under an hour, then hours and halves: the speed changes, so more digits would promise too much.
    const minutes = Math.ceil(seconds / MINUTE_S);
    const [value, unit] = minutes < 60 ? [minutes, 'minute'] : [Math.round((seconds / HOUR_S) * 2) / 2, 'hour'];
    const format = new Intl.NumberFormat(this.translator.locale(), { style: 'unit', unit, unitDisplay: 'long' });
    return this.translator.t('models.download.timeLeft', { time: format.format(value) });
  });

  constructor() {
    // External sync: the question must not outlive its download, nor the keyboard focus vanish with the card. The effect
    // runs before the template of the card changes, so the button that has the focus is still there.
    effect(() => {
      const state = this.store.open()?.state;
      untracked(() => {
        if (state === undefined || state === 'cancelling') {
          this.confirming.set(false);
        }
        if (state === undefined && this.host.contains(document.activeElement)) {
          afterNextRender(() => focusMainHeading(), { injector: this.injector });
        }
      });
    });
  }

  /** Moves the focus to the title of the card, for a host whose button started the download and is gone. */
  focus(): void {
    this.title()?.nativeElement.focus();
  }

  protected stateText(download: ModelDownload): TextKey {
    switch (download.state) {
      case 'starting':
        return 'models.download.starting';
      case 'checking':
        return 'models.download.checking';
      case 'paused':
        return 'models.download.paused';
      case 'interrupted':
        return 'models.download.interrupted';
      case 'failed':
        return 'models.download.failed';
      case 'cancelling':
        return 'models.download.cancelling';
      default:
        return 'models.download.downloading';
    }
  }

  protected toggleText(download: ModelDownload): TextKey {
    if (download.state === 'failed') {
      return 'models.download.retry';
    }
    return isWorking(download) || download.state === 'cancelling' ? 'models.download.pause' : 'models.download.resume';
  }

  protected size(bytes: number): string {
    return sizeText(bytes, this.translator.locale());
  }

  protected toggle(): void {
    const download = this.store.open();
    if (download === null || this.locked()) {
      return;
    }
    void (isWorking(download) ? this.store.pause() : this.store.resume());
  }

  protected askCancel(): void {
    if (this.locked()) {
      return;
    }
    this.confirming.set(true);
    afterNextRender(() => this.keep()?.nativeElement.focus(), { injector: this.injector });
  }

  protected keepGoing(): void {
    this.confirming.set(false);
    afterNextRender(() => this.ask()?.nativeElement.focus(), { injector: this.injector });
  }

  /** Cancels the download. The question is gone afterwards, so the focus goes to the title of the card. */
  protected async cancel(): Promise<void> {
    if (this.store.busy()) {
      return;
    }
    await this.store.cancel();
    this.confirming.set(false);
    this.focus();
  }
}
