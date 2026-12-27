// lyr-ai-card-panel: the way to start a character from the Character Card of another application, at the opening
// question of the Creator (ADR 0119).
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  inject,
  input,
  output,
  viewChild,
} from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { AiCardStart } from './ai-card-start';
import { AiCardSection, MAX_AI_CARD_CHARS } from './ai-card.model';
import { LookReading } from './look-reading';

/**
 * Shows the card that the Creator's `AiCardStart` holds: the text that the model will read, open to corrections, what
 * was cut or left out of the file, what to change before a character can be written, and the picture that came with it.
 *
 * The picture is a choice, off until the user ticks it, and only once the server has looked at it or could not. The
 * look that was read in it on that occasion is offered too: `lookAsked` hands it over. A picture that cannot be used
 * says so.
 */
@Component({
  selector: 'lyr-ai-card-panel',
  imports: [ObIcon, TranslatePipe],
  templateUrl: './ai-card-panel.html',
  styleUrl: './ai-card-panel.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AiCardPanel {
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly title = viewChild<ElementRef<HTMLElement>>('title');
  private readonly chooseButton = viewChild.required<ElementRef<HTMLButtonElement>>('choose');

  /** True while a character is being written, when nothing here may change. */
  readonly disabled = input.required<boolean>();
  readonly lookAsked = output<LookReading>();

  protected readonly start = inject(AiCardStart);
  protected readonly limit = MAX_AI_CARD_CHARS;

  protected readonly chooseText = computed<TextKey>(() => {
    if (this.start.card() === null) {
      return 'aiCard.choose';
    }
    return this.start.file() === null ? 'aiCard.pickAgain' : 'aiCard.another';
  });
  /** What the server is doing, for the line that a screen reader follows. */
  protected readonly state = computed(() => {
    if (this.start.reading()) {
      return this.translator.t('aiCard.reading');
    }
    return this.start.picture()?.state === 'checking' ? this.translator.t('aiCard.picture.checking') : '';
  });
  protected readonly failure = computed(() => {
    const failure = this.start.failure();
    if (failure === null) {
      return '';
    }
    // The text of this refusal elsewhere is about a look; here it is the name of the card.
    const key = failure.code === 'REAL_PERSON_REFUSED' ? 'aiCard.realPerson' : failure.textKey;
    return failure.detail ?? this.translator.t(key);
  });
  protected readonly warnings = computed(() =>
    (this.start.card()?.warnings ?? []).map(({ section, reason }) =>
      this.translator.t(`aiCard.warning.${reason}`, { section: this.nameOf(section) }),
    ),
  );
  protected readonly shortened = computed(() =>
    (this.start.card()?.shortened ?? []).map((section) => this.nameOf(section)).join(', '),
  );
  protected readonly leftOut = computed(() => {
    const left = this.start.card()?.left_out;
    const parts = [
      left?.instructions === true && this.translator.t('aiCard.leftOut.instructions'),
      left?.notes === true && this.translator.t('aiCard.leftOut.notes'),
      (left?.greetings ?? 0) > 0 && this.translator.plural('aiCard.leftOut.greetings', left?.greetings ?? 0),
    ];
    return parts.filter(Boolean).join(', ');
  });
  /** What is said of the lore of the card, which is offered once the character is written; empty without lore. */
  protected readonly lore = computed(() => {
    const entries = this.start.card()?.lore_entries ?? 0;
    return entries === 0 ? '' : this.translator.plural('aiCard.lore', entries);
  });
  /** Whether a reload took away something that only the file has. */
  protected readonly fileGone = computed(() => {
    const card = this.start.card();
    return this.start.file() === null && (card?.picture_state === 'ready' || this.lore() !== '');
  });

  /** Moves the focus to the title of the card that has just been read, once it is on the page. */
  focusCard(): void {
    afterNextRender(() => this.title()?.nativeElement.focus(), { injector: this.injector });
  }

  protected async pick(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    // The same file can be picked again after a refusal.
    input.value = '';
    if (file !== null && (await this.start.read(file))) {
      this.focusCard();
    }
  }

  protected write(event: Event): void {
    this.start.setText((event.target as HTMLTextAreaElement).value);
  }

  protected tickPicture(event: Event): void {
    this.start.usePicture((event.target as HTMLInputElement).checked);
  }

  protected remove(): void {
    this.start.remove();
    // The button that was pressed goes away with the card.
    this.chooseButton().nativeElement.focus();
  }

  private nameOf(section: AiCardSection): string {
    return this.translator.t(`aiCard.section.${section}`);
  }
}
