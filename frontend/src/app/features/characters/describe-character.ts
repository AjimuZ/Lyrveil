// The question that opens the making of a character: a description in the user's own words, or the card of another
// application, the look read in a picture, and the style of the pictures.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  computed,
  inject,
  input,
  model,
  output,
  viewChild,
} from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { RenderStyle } from '../chats/chats.model';
import { AiCardPanel } from './ai-card-panel';
import { AiCardStart } from './ai-card-start';
import { QueuedJob } from './card.model';
import { LookFromPicture } from './look-from-picture';
import { LookReading, lookWords } from './look-reading';
import { StyleChoice } from './style-choice';

/** Descriptions to start from: the words on the chip and the text it writes. */
const EXAMPLES: readonly { readonly label: TextKey; readonly text: TextKey }[] = [
  { label: 'describe.example.photographer', text: 'describe.example.photographer.text' },
  { label: 'describe.example.cook', text: 'describe.example.cook.text' },
  { label: 'describe.example.astronomer', text: 'describe.example.astronomer.text' },
];

/**
 * Asks for the description and says what happens next. The Creator owns the text, the look, the style and the job: this
 * only shows them and tells what the user asked. The examples go away once the user has written something of their own,
 * so that a tap never replaces it.
 *
 * With a card of another application (`AiCardPanel`, ADR 0119) the character is written from the text of the card. The
 * description then says only what the user wants different, and can stay empty.
 *
 * A look read in a picture is shown in words, to keep or to take off. The last one read counts, and a picture that
 * gives nothing leaves it. It is for the card that a description gives: one that is already written stays as it is, and
 * the words say so. The buttons that leave the question wait while a picture or a card is being read.
 */
@Component({
  selector: 'lyr-describe-character',
  imports: [AiCardPanel, LookFromPicture, StyleChoice, TranslatePipe],
  templateUrl: './describe-character.html',
  styleUrl: './describe-character.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DescribeCharacter {
  private readonly translator = inject(Translator);
  private readonly field = viewChild.required<ElementRef<HTMLTextAreaElement>>('field');
  private readonly aiCardPanel = viewChild.required(AiCardPanel);
  protected readonly aiCard = inject(AiCardStart);

  readonly description = model.required<string>();
  readonly renderStyle = model.required<RenderStyle>();
  /** The look read in a picture, which goes over the card that comes; null without one. */
  readonly pictureLook = model.required<LookReading | null>();
  /** The longest description that leaves room for the words of the look, which the server counts too. */
  readonly limit = input.required<number>();
  /** True while the card is being written. */
  readonly waiting = input.required<boolean>();
  /** The job that writes the card as last read, null before the server has queued it. */
  readonly job = input.required<QueuedJob | null>();
  /** The Italian reason why the last card was not written, or an empty text. */
  readonly failure = input.required<string>();
  /** True when the form behind this question already holds a card. */
  readonly hasCard = input.required<boolean>();

  readonly createAsked = output();
  readonly cancelAsked = output();
  readonly formAsked = output();

  protected readonly examples = EXAMPLES;
  private readonly undescribed = computed(() => this.description().trim() === '');
  /** True while there is nothing to write a character from. */
  protected readonly blank = computed(() => this.undescribed() && (this.aiCard.card()?.text ?? '').trim() === '');
  protected readonly showsExamples = computed(
    () =>
      !this.waiting() &&
      this.aiCard.card() === null &&
      (this.undescribed() || this.examples.some(({ text }) => this.translator.t(text) === this.description())),
  );

  protected readonly kept = computed(() => {
    const look = this.pictureLook();
    const lead = this.hasCard() ? 'look.keptNext' : 'look.kept';
    return look === null ? '' : this.translator.t(lead, { words: lookWords(look) });
  });

  /** Moves the focus to the description. */
  focusField(): void {
    this.field().nativeElement.focus();
  }

  /** Moves the focus to the card of another application that has just been read. */
  focusCard(): void {
    this.aiCardPanel().focusCard();
  }

  protected write(event: Event): void {
    this.description.set((event.target as HTMLTextAreaElement).value);
  }

  protected use(example: TextKey): void {
    this.description.set(this.translator.t(example));
  }

  protected removeLook(picture: LookFromPicture): void {
    this.pictureLook.set(null);
    // The button that was pressed goes away with the look.
    picture.focusButton();
  }
}
