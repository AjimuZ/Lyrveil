// The form of one proposal in the Proposte tab: the field of the card, the new text and the photo tag.
import { ChangeDetectionStrategy, Component, computed, inject, input, linkedSignal, output, signal } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { fieldLabelKey } from '../characters/version-diff';
import { Proposal, ProposalChange, ProposalField } from './memory.model';

/** Returns `text` with `added` after it as a sentence of its own. */
function appended(text: string, added: string): string {
  if (text === '') {
    return added;
  }
  const sentence = added.charAt(0).toLocaleUpperCase() + added.slice(1);
  return `${text}${/[.!?…]$/.test(text) ? '' : '.'} ${sentence}`;
}

/**
 * What the user reviews before a proposal reaches the card (ADR 0081). The field starts from the suggested one, or from
 * none when the memory names none, and the text from the suggested value; choosing another field fills the text again,
 * after the text the card has when the field is a description. A new `proposal` or `fields` with the same content keeps
 * what the user typed; a card that changed meanwhile fills the text again. The photo tag belongs to the suggested field
 * and is off the form with any other. Nothing is checked here but an empty field or text and a locked field: the server
 * has the rules of the card. Applying is the parent's work, so the parent passes `busy` while a request runs.
 */
@Component({
  selector: 'lyr-proposal-form',
  imports: [TranslatePipe, ObIcon],
  templateUrl: './proposal-form.html',
  styleUrl: './proposal-form.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ProposalForm {
  private readonly translator = inject(Translator);

  readonly proposal = input.required<Proposal>();
  /** The card fields a proposal may change, with their text on the card. */
  readonly fields = input.required<readonly ProposalField[]>();
  readonly busy = input(false);
  /** What the user confirmed. */
  readonly applied = output<ProposalChange>();

  private readonly suggested = computed(() => this.proposal().field);
  /** The path of the chosen field, or null for none. */
  protected readonly chosen = linkedSignal(() => this.suggested());
  protected readonly field = computed(() => this.fields().find((field) => field.path === this.chosen()) ?? null);
  private readonly startText = computed(() => this.startTextOf(this.field()));
  protected readonly text = linkedSignal(() => this.startText());
  /** The tag the photos can get too, or null when the proposal has none or the user chose another field. */
  protected readonly photoTag = computed(() =>
    this.chosen() === this.suggested() ? this.proposal().photo_tag : null,
  );
  protected readonly inPhotos = signal(true);
  protected readonly ready = computed(() => {
    const field = this.field();
    return field !== null && !field.locked && this.text().trim() !== '';
  });

  protected label(field: ProposalField): string {
    const key = fieldLabelKey(field.path);
    const name = key === null ? field.path : this.translator.t(key);
    return field.locked ? this.translator.t('memory.proposals.lockedField', { field: name }) : name;
  }

  protected choose(event: Event): void {
    const path = this.valueOf(event);
    this.chosen.set(path === '' ? null : path);
    this.text.set(this.startText());
  }

  protected togglePhotos(event: Event): void {
    this.inPhotos.set((event.target as HTMLInputElement).checked);
  }

  protected submit(event: Event): void {
    event.preventDefault();
    const field = this.field();
    if (field === null || !this.ready() || this.busy()) {
      return;
    }
    this.applied.emit({
      field: field.path,
      value: this.text().trim(),
      photo_tag: this.inPhotos() ? this.photoTag() : null,
      current: field.current,
    });
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement).value;
  }

  private startTextOf(field: ProposalField | null): string {
    if (field === null) {
      return '';
    }
    const { memory, value } = this.proposal();
    const other = field.mode === 'replace' ? (memory.value_text ?? memory.content) : memory.content;
    const text = field.path === this.suggested() ? value : other;
    return field.mode === 'append' ? appended(field.current ?? '', text) : text;
  }
}
