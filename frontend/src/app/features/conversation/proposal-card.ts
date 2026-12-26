// lyr-proposal-card: the photo that the character offers, with the two answers.
import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';

/**
 * The offer that waits at the end of the chat (ADR 0117): who offers, what the photo would show, **Sì** and **No**. It is
 * not a message: it has no time, no tools and no place in the list. The scene is written by the model, so it is bound as
 * text, never as markup (T-SEC-03).
 *
 * `answered` gives the choice, and the parent sends it. While `answering` the buttons are only `aria-disabled`, so the
 * focus stays on the one that was pressed, and they give nothing.
 */
@Component({
  selector: 'lyr-proposal-card',
  imports: [TranslatePipe],
  template: `
    <div
      class="card"
      role="group"
      aria-labelledby="photo-proposal-title"
      aria-describedby="photo-proposal-scene"
      data-testid="photo-proposal"
    >
      <p class="title" id="photo-proposal-title">{{ 'conv.proposal.title' | t: { name: name() } }}</p>
      <p class="scene" id="photo-proposal-scene">{{ scene() }}</p>
      <div class="buttons">
        <button
          type="button"
          class="ob-btn ob-btn--primary"
          [attr.aria-disabled]="answering() ? 'true' : null"
          (click)="answer(true)"
        >
          {{ 'conv.proposal.yes' | t }}
        </button>
        <button
          type="button"
          class="ob-btn ob-btn--secondary"
          [attr.aria-disabled]="answering() ? 'true' : null"
          (click)="answer(false)"
        >
          {{ 'conv.proposal.no' | t }}
        </button>
      </div>
    </div>
  `,
  styleUrl: './proposal-card.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ProposalCard {
  /** The name of the character. */
  readonly name = input.required<string>();
  readonly scene = input.required<string>();
  readonly answering = input(false);
  /** True for **Sì**, false for **No**. */
  readonly answered = output<boolean>();

  protected answer(yes: boolean): void {
    if (!this.answering()) {
      this.answered.emit(yes);
    }
  }
}
