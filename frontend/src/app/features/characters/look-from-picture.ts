// lyr-look-from-picture: the button that fills the look of a character from a picture (ADR 0116). The user picks a
// picture, the server reads words in it, and the screen around decides what to do with them.
import { DOCUMENT } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  computed,
  inject,
  input,
  output,
  signal,
  viewChild,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { MAX_UPLOAD_BYTES, UPLOAD_TYPES } from './asset.model';
import { CharactersStore } from './characters-store';
import { LookReading, emptyReason } from './look-reading';

/** Why a picture gave nothing. */
interface Problem {
  readonly text: string;
  /** Whether the model that reads pictures is not there, so that the reason has the way to its download. */
  readonly modelMissing: boolean;
}

/** What the component is doing, or what it asks for before it goes on. */
type Doing = Extract<TextKey, 'look.reading' | 'look.asking' | 'look.ready'>;

/**
 * Asks for a picture and tells what it shows: `lookRead` has the reading, which this component neither keeps nor puts
 * anywhere. `outcome` is what the screen has to say about it, and stands under the button for as long as it is true,
 * above whatever the screen puts inside this element.
 *
 * One picture is read at a time. Another one, **Annulla** and leaving the screen end the request that is on its way, so
 * the last picture wins. A picture that fills nothing says why and emits nothing.
 *
 * The model and its service are optional. Whether a picture can be read is asked when the component appears. After an
 * answer that says no, a press asks again: it says what is missing, with the way to **Modelli AI** when that is the
 * model, or lets the user choose a picture. While nothing is known the picture goes to the server, whose answer tells.
 */
@Component({
  selector: 'lyr-look-from-picture',
  imports: [ObIcon, RouterLink, TranslatePipe],
  templateUrl: './look-from-picture.html',
  styleUrl: './look-from-picture.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class LookFromPicture {
  private readonly store = inject(CharactersStore);
  private readonly translator = inject(Translator);
  private readonly document = inject(DOCUMENT);
  private readonly button = viewChild.required<ElementRef<HTMLButtonElement>>('button');
  private readonly cancelButton = viewChild<ElementRef<HTMLButtonElement>>('cancelButton');

  /** What the screen did with the last reading, in the words of the interface, or an empty text. */
  readonly outcome = input.required<string>();
  readonly disabled = input.required<boolean>();
  /** The user picked another picture, so what was said of the one before is over. */
  readonly picked = output();
  readonly lookRead = output<LookReading>();

  private readonly doing = signal<Doing | null>(null);
  /** True while the server looks at a picture. */
  readonly reading = computed(() => this.doing() === 'look.reading');
  /** What stands under the button. */
  protected readonly state = computed(() => {
    const doing = this.doing();
    return doing === null ? this.outcome() : this.translator.t(doing);
  });
  /** The object URL of the picture that is being read, or that `outcome` is about. */
  protected readonly preview = signal<string | null>(null);
  protected readonly problem = signal<Problem | null>(null);
  protected readonly accept = UPLOAD_TYPES.join(',');
  /** False when the last answer of the server was that no picture can be read. */
  private canRead = true;
  private request: Subscription | undefined;

  constructor() {
    this.store
      .lookState()
      .pipe(takeUntilDestroyed())
      .subscribe({
        next: (state) => (this.canRead = state === 'ready'),
        // The server says it again when a picture arrives.
        error: () => undefined,
      });
    inject(DestroyRef).onDestroy(() => this.stop());
  }

  focusButton(): void {
    this.button().nativeElement.focus();
  }

  /** The user pressed the button. The focus stays on it, also while the server is asked. */
  protected open(file: HTMLInputElement): void {
    if (this.canRead) {
      if (this.doing() === 'look.ready') {
        this.doing.set(null);
      }
      file.click();
    } else if (this.doing() !== 'look.asking') {
      this.ask(file);
    }
  }

  protected pick(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    // The same picture can be picked again after a refusal.
    input.value = '';
    if (file !== null) {
      this.read(file);
    }
  }

  protected cancel(): void {
    this.stop();
    this.focusButton();
  }

  /** Asks again whether a picture can be read, then opens `file` or says why not. */
  private ask(file: HTMLInputElement): void {
    this.stop();
    this.problem.set(null);
    this.doing.set('look.asking');
    this.request = this.store.lookState().subscribe({
      next: (state) => {
        if (state === 'ready') {
          this.openLate(file);
        } else {
          this.refuse(new ApiError(state === 'missing' ? 'LOOK_MODEL_MISSING' : 'LOOK_UNAVAILABLE', 503));
        }
      },
      error: (failure: unknown) => this.refuse(toApiError(failure)),
    });
  }

  /**
   * Opens `file` for a press that waited for an answer. A browser opens a dialog only for a short time after the press,
   * and an old one does not tell whether it still does: then the user is asked to press again.
   */
  private openLate(file: HTMLInputElement): void {
    this.canRead = true;
    const activation = navigator.userActivation as UserActivation | undefined;
    const opens = activation?.isActive === true && !this.disabled();
    this.doing.set(opens ? null : 'look.ready');
    if (opens) {
      file.click();
    }
  }

  private read(picture: File): void {
    this.stop();
    this.problem.set(null);
    this.picked.emit();
    if (!UPLOAD_TYPES.includes(picture.type)) {
      this.refuse(new ApiError('UNSUPPORTED_MEDIA', 415));
      return;
    }
    if (picture.size > MAX_UPLOAD_BYTES) {
      this.refuse(new ApiError('PAYLOAD_TOO_LARGE', 413));
      return;
    }
    this.preview.set(URL.createObjectURL(picture));
    this.doing.set('look.reading');
    this.request = this.store.readLook(picture, this.translator.language()).subscribe({
      next: (reading) => this.take(reading),
      error: (failure: unknown) => this.refuse(toApiError(failure)),
    });
  }

  private take(reading: LookReading): void {
    this.leaveCancel();
    this.canRead = true;
    const reason = emptyReason(reading);
    if (reason === null) {
      this.doing.set(null);
      this.lookRead.emit(reading);
    } else {
      this.stop();
      this.problem.set({ text: this.translator.t(reason), modelMissing: false });
    }
  }

  private refuse(error: ApiError): void {
    this.leaveCancel();
    this.stop();
    const modelMissing = error.code === 'LOOK_MODEL_MISSING';
    if (modelMissing || error.code === 'LOOK_UNAVAILABLE') {
      this.canRead = false;
    }
    this.problem.set({ text: error.detail ?? this.translator.t(error.textKey), modelMissing });
  }

  /** Moves the focus from **Annulla**, which goes away with the reading that ends, to the button beside it. */
  private leaveCancel(): void {
    const cancel = this.cancelButton()?.nativeElement;
    if (cancel !== undefined && cancel === this.document.activeElement) {
      this.focusButton();
    }
  }

  /** Ends the request that is on its way, if any, and lets go of the picture. */
  private stop(): void {
    this.request?.unsubscribe();
    this.doing.set(null);
    const preview = this.preview();
    if (preview !== null) {
      URL.revokeObjectURL(preview);
      this.preview.set(null);
    }
  }
}
