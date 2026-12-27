// The part of a world's editor that asks the text model for more entries, and saves the ones the user keeps.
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
  signal,
  viewChild,
} from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { warnBeforeUnload } from '../../core/shell/unload-warning';
import { ObIcon } from '../../shared/ui/icon';
import { BookEditorStore } from './book-editor-store';
import { EntryProposals, PROBLEM } from './entry-proposals';
import {
  EntriesProposal,
  LoreEntry,
  ProposedEntry,
  StoryProposal,
  entryRefusal,
  entryTexts,
  proposedEntries,
  proposedErrors,
} from './lore.model';
import { StoryWriter } from './story-writer';

/**
 * **Aggiungi voci da una descrizione** (ADR 0118): the question, then the entries that the model proposed, corrected in
 * place and saved together with **Salva N voci**, all or none. It works on the book of the `BookEditorStore` of the
 * editor around it, and `saved` carries the new entries. The store has read the book again by then.
 */
@Component({
  selector: 'lyr-more-entries',
  imports: [TranslatePipe, EntryProposals, ObIcon, StoryWriter],
  templateUrl: './more-entries.html',
  styleUrl: './more-entries.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class MoreEntries {
  protected readonly store = inject(BookEditorStore);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);
  private readonly injector = inject(Injector);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly summary = viewChild.required<ElementRef<HTMLElement>>('summary');
  private readonly writer = viewChild(StoryWriter);
  private readonly proposals = viewChild(EntryProposals);

  readonly bookId = input.required<string>();
  readonly saved = output<readonly LoreEntry[]>();

  /** What the user asked the text model. */
  protected readonly request = signal('');
  protected readonly proposal = signal<EntriesProposal | null>(null);
  /** The entries of the proposal as the user corrects them. */
  protected readonly entries = signal<readonly ProposedEntry[]>([]);
  protected readonly attempted = signal(false);
  protected readonly saving = signal(false);
  /** "3 voci aggiunte.", until the next proposal; empty before the first save. */
  protected readonly savedText = signal('');

  protected readonly saveText = computed(() => this.translator.plural('story.save', this.entries().length));
  /** Whether the refusal of the server is shown on one of the entries. */
  protected readonly placed = computed(() => entryRefusal(this.store.proposalError()?.detail ?? null) !== null);

  constructor() {
    warnBeforeUnload(
      computed(() => this.hasUnsavedChanges()),
      this.injector,
    );
  }

  /** Whether a proposal of the text model would be lost. */
  hasUnsavedChanges(): boolean {
    return this.proposal() !== null;
  }

  /** Forgets the proposal without a question. */
  drop(): void {
    this.proposal.set(null);
    this.attempted.set(false);
    this.store.clearProposalError();
  }

  protected show(written: StoryProposal): void {
    if (written.task !== 'entries') {
      return;
    }
    this.savedText.set('');
    this.entries.set(proposedEntries(written.entries));
    this.proposal.set(written);
    this.afterRender(() => this.proposals()?.tell());
  }

  /** Drops the proposal and shows the question again, with its text. */
  protected discard(): void {
    this.drop();
    this.afterRender(() => this.writer()?.focusField());
  }

  protected async save(): Promise<void> {
    if (this.saving()) {
      return;
    }
    this.attempted.set(true);
    const entries = this.entries();
    if (entries.some((entry) => Object.keys(proposedErrors(entry)).length > 0)) {
      this.focusProblem();
      return;
    }
    this.saving.set(true);
    try {
      const saved = await this.store.saveEntries(entries.map(entryTexts));
      if (saved === null) {
        this.focusProblem();
        return;
      }
      this.drop();
      this.request.set('');
      this.savedText.set(this.translator.plural('story.saved', saved.length));
      this.announcer.announce(this.savedText());
      this.saved.emit(saved);
      // The button that was pressed went away with the proposal.
      this.afterRender(() => this.summary().nativeElement.focus());
    } finally {
      this.saving.set(false);
    }
  }

  /** Moves the focus to what kept the entries from being saved: nothing holds it since the save disabled the button. */
  private focusProblem(): void {
    this.afterRender(() => this.host.nativeElement.querySelector<HTMLElement>(PROBLEM)?.focus());
  }

  private afterRender(work: () => void): void {
    afterNextRender(work, { injector: this.injector });
  }
}
