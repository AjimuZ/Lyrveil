// lyr-ai-card-outcome: what the user has to know of a character that was written from the card of another application, and
// what to keep of that card, above the form of the character (ADR 0119).
import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { PlaceholderNames, namesTheUser, withNames } from '../../core/text/placeholders';
import { PersonasStore } from '../personas/personas-store';
import { AiCardStart } from './ai-card-start';
import { keepsTheName, offersLore } from './ai-card.model';
import { DraftOpening } from './card.model';

/**
 * Speaks of the `origin` that the Creator's `AiCardStart` holds, and shows nothing without one: that the model read
 * only the beginning of a long card, and why the picture or the lore of the card are not for this character. It asks
 * whether the scenario that the model wrote and the lore of the card are saved with the character. All of it follows
 * `firstName`, the name in the form, which the user can change until the save.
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
  private readonly personas = inject(PersonasStore);
  protected readonly start = inject(AiCardStart);

  readonly firstName = input.required<string>();

  /** The name of the persona that a new chat takes; null until it is read, which happens once a text needs it. */
  private readonly userName = signal<string | null>(null);
  private asked = false;

  /** The scenario on offer, with the names that a chat will put into it. */
  protected readonly opening = computed<DraftOpening | null>(() => {
    const opening = this.start.origin()?.opening ?? null;
    if (opening === null) {
      return null;
    }
    const names: PlaceholderNames = {
      char: this.firstName().trim() || '…',
      user: this.userName() ?? this.translator.t('conv.you'),
    };
    return {
      ...opening,
      title: withNames(opening.title, names),
      description: withNames(opening.description, names),
      opening_message: withNames(opening.opening_message, names),
    };
  });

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
    const sameName = keepsTheName(origin, this.firstName());
    if (!sameName && (origin.pictureLeft === 'otherName' || lore)) {
      const said = [this.translator.t('aiCard.done.otherName', { name: origin.name })];
      if (origin.pictureLeft === 'otherName') {
        said.push(this.translator.t('aiCard.done.otherName.picture'));
      }
      if (lore) {
        said.push(this.translator.t('aiCard.done.otherName.lore'));
      }
      notices.push(said.join(' '));
    }
    if (origin.pictureLeft === 'gone') {
      notices.push(this.translator.t('aiCard.done.pictureGone'));
    }
    if (sameName && lore && origin.file === null) {
      notices.push(this.translator.t('aiCard.done.loreGone'));
    }
    return notices;
  });
  /** The words of the lore on offer; null when there is none to add. */
  protected readonly lore = computed(() => {
    const origin = this.start.origin();
    return origin !== null && offersLore(origin, this.firstName())
      ? this.translator.plural('aiCard.lore.add', origin.loreEntries)
      : null;
  });

  constructor() {
    // External sync: the server knows the name of the user.
    effect(() => {
      const { description = '', opening_message = '' } = this.start.origin()?.opening ?? {};
      if (!this.asked && namesTheUser([description, opening_message])) {
        this.asked = true;
        void this.personas.listActive().then(
          // The list starts with the default persona. Without an answer the word for the user stays.
          (found) => this.userName.set(found[0]?.name ?? null),
          () => undefined,
        );
      }
    });
  }

  protected tickOpening(event: Event): void {
    this.start.saveOpening((event.target as HTMLInputElement).checked);
  }

  protected tickLore(event: Event): void {
    this.start.addLore((event.target as HTMLInputElement).checked);
  }
}
