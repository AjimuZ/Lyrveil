// The question that opens the making of a character: a description in the user's own words and the style of the pictures.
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
import { QueuedJob } from './card.model';
import { StyleChoice } from './style-choice';

/** Descriptions to start from: the words on the chip and the text it writes. */
const EXAMPLES: readonly { readonly label: TextKey; readonly text: TextKey }[] = [
  { label: 'describe.example.photographer', text: 'describe.example.photographer.text' },
  { label: 'describe.example.cook', text: 'describe.example.cook.text' },
  { label: 'describe.example.astronomer', text: 'describe.example.astronomer.text' },
];

/**
 * Asks for the description and says what happens next. The Creator owns the text, the style and the job: this only shows
 * them and tells what the user asked. The examples go away once the user has written something of their own, so that a
 * tap never replaces it.
 */
@Component({
  selector: 'lyr-describe-character',
  imports: [StyleChoice, TranslatePipe],
  templateUrl: './describe-character.html',
  styleUrl: './describe-character.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DescribeCharacter {
  private readonly translator = inject(Translator);
  private readonly field = viewChild.required<ElementRef<HTMLTextAreaElement>>('field');

  readonly description = model.required<string>();
  readonly renderStyle = model.required<RenderStyle>();
  /** The longest description the server accepts. */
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
  protected readonly blank = computed(() => this.description().trim() === '');
  protected readonly showsExamples = computed(
    () =>
      !this.waiting() &&
      (this.blank() || this.examples.some(({ text }) => this.translator.t(text) === this.description())),
  );

  /** Moves the focus to the description. */
  focusField(): void {
    this.field().nativeElement.focus();
  }

  protected write(event: Event): void {
    this.description.set((event.target as HTMLTextAreaElement).value);
  }

  protected use(example: TextKey): void {
    this.description.set(this.translator.t(example));
  }
}
