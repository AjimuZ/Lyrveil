// lyr-ai-card-outcome: what the user has to know of a character that was written from the card of another application, and
// what to keep of that card, above the form of the character (ADR 0119).
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { AiCardStart } from './ai-card-start';
import { offersLore } from './ai-card.model';

/**
 * Speaks of the `origin` that the Creator's `AiCardStart` holds, and shows nothing without one: that the model read
 * only the beginning of a long card, and why the picture or the lore of the card are not for this character. It asks
 * whether the scenario that the model wrote and the lore of the card are saved with the character.
 */
@Component({
  selector: 'lyr-ai-card-outcome',
  imports: [TranslatePipe],
  templateUrl: './ai-card-outcome.html',
  styleUrl: './ai-card-outcome.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class AiCardOutcome {
  private readonly translator = inject(Translator);
  protected readonly start = inject(AiCardStart);

  /** What the user has to know, one sentence or more for each thing. */
  protected readonly notices = computed<readonly string[]>(() => {
    const origin = this.start.origin();
    if (origin === null) {
      return [];
    }
    const notices: string[] = [];
    if (origin.shortened) {
      notices.push(this.translator.t('aiCard.done.shortened'));
    }
    const lore = origin.loreEntries > 0;
    if (!origin.sameName && (origin.pictureLeft !== null || lore)) {
      const said = [this.translator.t('aiCard.done.otherName', { name: origin.name })];
      if (origin.pictureLeft !== null) {
        said.push(this.translator.t('aiCard.done.otherName.picture'));
      }
      if (lore) {
        said.push(this.translator.t('aiCard.done.otherName.lore'));
      }
      notices.push(said.join(' '));
    } else if (origin.pictureLeft === 'gone') {
      notices.push(this.translator.t('aiCard.done.pictureGone'));
    }
    if (origin.sameName && lore && origin.file === null) {
      notices.push(this.translator.t('aiCard.done.loreGone'));
    }
    return notices;
  });
  /** The words of the lore on offer; null when there is none to add. */
  protected readonly lore = computed(() => {
    const origin = this.start.origin();
    return origin !== null && offersLore(origin) ? this.translator.plural('aiCard.lore.add', origin.loreEntries) : null;
  });

  protected tickOpening(event: Event): void {
    this.start.saveOpening((event.target as HTMLInputElement).checked);
  }

  protected tickLore(event: Event): void {
    this.start.addLore((event.target as HTMLInputElement).checked);
  }
}
