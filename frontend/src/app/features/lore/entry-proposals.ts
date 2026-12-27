// The entries that the text model proposed, as cards that the user corrects before anything is saved.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  inject,
  input,
  linkedSignal,
  model,
  output,
  untracked,
  viewChild,
} from '@angular/core';

import { ApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import {
  EntriesProposal,
  EntryTexts,
  LORE_LIMITS,
  ProposedEntry,
  entryFieldOf,
  entryRefusal,
  parseKeys,
  proposedErrors,
} from './lore.model';

/** Finds what kept a form with proposed entries from being saved: a field, or a refusal that names none. */
export const PROBLEM = '[aria-invalid="true"], [data-refused]';

type Field = keyof EntryTexts;

/** What is wrong with one card: next to its fields, or above them when the refusal names none of them. */
type CardErrors = Partial<Record<Field | 'card', string>>;

/**
 * Shows the proposed entries, each with **Titolo**, **Contenuto**, **Parole chiave** and **Togli**, and lets the user add
 * one. Saving is the parent's work: it puts its button in the content of this element, says with `attempted` that a save
 * was tried and with `busy` that one runs, when nothing here can be changed, and passes the refusal of the server, which
 * names an entry by its number. The refusal stays on that entry when others are removed, and at the field that it names
 * while the user corrects it. After a save that did not go through the parent moves the focus to the first `PROBLEM`.
 */
@Component({
  selector: 'lyr-entry-proposals',
  imports: [TranslatePipe],
  templateUrl: './entry-proposals.html',
  styleUrl: './entry-proposals.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class EntryProposals {
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);
  private readonly injector = inject(Injector);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly title = viewChild.required<ElementRef<HTMLElement>>('title');
  /** The id of the entry that the user added last. Ids go down from 0, away from those of a proposal, and never again. */
  private lastAdded = 0;

  readonly entries = model.required<readonly ProposedEntry[]>();
  readonly leftOut = input.required<EntriesProposal['left_out']>();
  readonly attempted = input.required<boolean>();
  readonly busy = input.required<boolean>();
  /** The refusal of the last save, or null. */
  readonly error = input.required<ApiError | null>();
  readonly discarded = output();

  protected readonly limits = LORE_LIMITS;
  protected readonly summary = computed(() => {
    const count = this.entries().length;
    return count === 0 ? this.translator.t('story.none') : this.translator.plural('story.ready', count);
  });
  /** What the server left out of the proposal, one line for the entries and one for the keywords. */
  protected readonly missing = computed(() => {
    const { blocked, repeated, unusable, keys } = this.leftOut();
    const entries = blocked + repeated + unusable;
    return [
      ...(entries > 0 ? [this.translator.plural('story.leftOut', entries)] : []),
      ...(keys > 0 ? [this.translator.plural('story.leftOutKeys', keys)] : []),
    ];
  });

  /** The entry that the server refused and the place of the reason in its card, both found when the refusal arrives. */
  private readonly refused = linkedSignal<{ id: number; place: keyof CardErrors; detail: string } | null>(() => {
    const refusal = entryRefusal(this.error()?.detail ?? null);
    const entry = refusal === null ? undefined : untracked(this.entries)[refusal.index];
    if (refusal === null || entry === undefined) {
      return null;
    }
    const lists = { keys: parseKeys(entry.keys), secondary_keys: [], exclude_keys: [] };
    const named = entryFieldOf(refusal.detail, lists);
    const place = named === 'title' || named === 'content' || named === 'keys' ? named : 'card';
    return { id: entry.id, place, detail: refusal.detail };
  });

  /** What is wrong with each entry, in their order. */
  protected readonly errors = computed(() => this.entries().map((entry) => this.errorsOf(entry)));

  /** Says how many entries there are: the focus moves to that line, or it is read out while the user is elsewhere. */
  tell(): void {
    if (document.activeElement === null || document.activeElement === document.body) {
      this.title().nativeElement.focus();
    } else {
      this.announcer.announce(this.summary());
    }
  }

  protected change(id: number, changed: Partial<Record<Field, string>>): void {
    this.entries.update((entries) => entries.map((entry) => (entry.id === id ? { ...entry, ...changed } : entry)));
  }

  protected add(): void {
    const id = --this.lastAdded;
    this.entries.update((entries) => [...entries, { id, title: '', content: '', keys: '' }]);
    this.focusAfterRender(() => this.host.nativeElement.querySelector<HTMLElement>(`#proposal-${id}-title`));
  }

  /** Removes the entry at `index`. The focus goes to **Togli** of the one that takes its place, or to the line above. */
  protected remove(index: number): void {
    this.entries.update((entries) => entries.filter((_, at) => at !== index));
    this.focusAfterRender(() => {
      const buttons = this.host.nativeElement.querySelectorAll<HTMLElement>('[data-remove]');
      return buttons[Math.min(index, buttons.length - 1)] ?? this.title().nativeElement;
    });
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLTextAreaElement).value;
  }

  private errorsOf(entry: ProposedEntry): CardErrors {
    const shown: CardErrors = {};
    if (this.attempted()) {
      for (const [field, key] of Object.entries(proposedErrors(entry)) as [Field, TextKey][]) {
        shown[field] = this.translator.t(key);
      }
    }
    const refused = this.refused();
    if (refused?.id === entry.id) {
      shown[refused.place] ??= refused.detail;
    }
    return shown;
  }

  private focusAfterRender(find: () => HTMLElement | null): void {
    afterNextRender(() => find()?.focus(), { injector: this.injector });
  }
}
