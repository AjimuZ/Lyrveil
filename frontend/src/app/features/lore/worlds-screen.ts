// Screen 11 of docs/frontend.md: **Mondi**, the list of worlds with search, the archived tab, the form that creates one,
// by hand or from what the text model proposes, and the import of a lorebook file.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  OnInit,
  afterNextRender,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { StoriesSwitch } from '../../core/shell/stories-switch';
import { warnBeforeUnload } from '../../core/shell/unload-warning';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { HasUnsavedChanges } from '../characters/leave-guard';
import { EntryProposals, PROBLEM } from './entry-proposals';
import {
  BookField,
  BookStatus,
  LORE_LIMITS,
  LoreBook,
  ProposedEntry,
  StoryProposal,
  WorldImport,
  WorldProposal,
  bookFieldOf,
  entryRefusal,
  entryTexts,
  proposedEntries,
  proposedErrors,
} from './lore.model';
import { StoryWriter } from './story-writer';
import { WorldsStore } from './worlds-store';

interface Tab {
  readonly status: BookStatus;
  readonly label: TextKey;
}

/**
 * The worlds, as cards in a grid (ADR 0057). A card shows the name, **N voci** (the `entry_count` the list already
 * returns) and an excerpt of the description; it opens the world's editor, starts a chat that reads the world (**Inizia
 * conversazione**, a link to the new-chat picker with it chosen, for an active world), archives or restores it, and
 * deletes it after an inline confirmation. **Nuovo mondo** opens a form for the name and the description; the refusal of
 * the server is shown next to the field it names (the scan depth and the budget are set on the world's own page). A
 * created world opens its editor.
 *
 * The form can also ask the text model for a world (ADR 0118). Its proposal fills the name and the description, unless
 * the user wrote them, and lists the entries to correct; **Crea mondo** saves all of it together. While a proposal is on
 * show, leaving it asks first, because nothing of it is saved.
 *
 * **Importa mondo** makes a world from a picked `lorebook_v3` file and says how many entries came in and what the import
 * changed, with a link to the world; a refused file shows the server's reason. On phones `lyr-stories-switch` leads to
 * the scenarios, **Nuovo mondo** is a floating button, away while the form is open, and **Importa mondo** an icon button
 * of the app bar.
 */
@Component({
  selector: 'lyr-worlds-screen',
  imports: [TranslatePipe, RouterLink, StoriesSwitch, EntryProposals, StoryWriter, ObEmptyState, ObIcon, ObSkeleton],
  templateUrl: './worlds-screen.html',
  styleUrl: './worlds-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WorldsScreen implements OnInit, HasUnsavedChanges {
  protected readonly store = inject(WorldsStore);
  private readonly translator = inject(Translator);
  private readonly router = inject(Router);
  private readonly announcer = inject(Announcer);
  private readonly injector = inject(Injector);
  private readonly file = viewChild.required<ElementRef<HTMLInputElement>>('file');
  private readonly form = viewChild<ElementRef<HTMLElement>>('form');
  private readonly formTitle = viewChild<ElementRef<HTMLElement>>('formTitle');
  private readonly writer = viewChild(StoryWriter);

  protected readonly tabs: readonly Tab[] = [
    { status: 'active', label: 'worlds.tab.active' },
    { status: 'archived', label: 'worlds.tab.archived' },
  ];
  protected readonly limits = LORE_LIMITS;

  protected readonly creating = signal(false);
  /** The id of the world whose delete is waiting for a confirmation, or null. */
  protected readonly confirmingDelete = signal<string | null>(null);
  protected readonly busy = signal(false);
  protected readonly attempted = signal(false);
  protected readonly name = signal('');
  protected readonly description = signal('');
  /** What the user asked the text model. */
  protected readonly request = signal('');
  /** The world that the text model proposed, or null; `entries` are its entries as the user corrects them. */
  protected readonly proposal = signal<WorldProposal | null>(null);
  protected readonly entries = signal<readonly ProposedEntry[]>([]);
  /** Whether to say why the description is blank: the text model wrote one that cannot be saved. */
  protected readonly descriptionLeftOut = computed(
    () => this.proposal()?.description_left_out === true && this.description().trim() === '',
  );
  protected readonly importing = signal(false);
  protected readonly importError = signal<ApiError | null>(null);
  /** The world the last import made, with its report, until the user closes it or imports again. */
  protected readonly imported = signal<WorldImport | null>(null);

  protected readonly nameValid = computed(() => {
    const length = this.name().trim().length;
    return length >= 1 && length <= LORE_LIMITS.name;
  });
  protected readonly descriptionValid = computed(() => this.description().trim().length <= LORE_LIMITS.description);

  /** The field the server's last refusal named, or null when it named none (it is then shown above the form). */
  protected readonly serverField = computed<BookField | null>(() => bookFieldOf(this.store.actionError()?.detail ?? null));
  /** Whether the refusal has a place of its own: a field of the form or one of the proposed entries. */
  protected readonly placed = computed(
    () => this.serverField() !== null || entryRefusal(this.store.actionError()?.detail ?? null) !== null,
  );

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

  ngOnInit(): void {
    this.store.clearActionError();
    void this.store.showTab(this.store.tab());
  }

  protected newWorld(): void {
    // What is in an open form stays, above all a proposal.
    if (!this.creating()) {
      this.store.clearActionError();
      this.attempted.set(false);
      this.name.set('');
      this.description.set('');
      this.request.set('');
      this.creating.set(true);
    }
    this.afterRender(() => this.formTitle()?.nativeElement.focus());
  }

  protected cancel(): void {
    if (this.hasUnsavedChanges() && !window.confirm(this.translator.t('creator.leave'))) {
      return;
    }
    this.closeForm();
    this.store.clearActionError();
  }

  /** Puts a proposal in the form. A name and a description that the user wrote stay. */
  protected show(written: StoryProposal): void {
    if (written.task !== 'world') {
      return;
    }
    this.attempted.set(false);
    this.store.clearActionError();
    this.proposal.set(written);
    this.entries.set(proposedEntries(written.entries));
    if (this.name().trim() === '') {
      this.name.set(written.name);
    }
    if (this.description().trim() === '') {
      this.description.set(written.description);
    }
    this.announcer.announce(this.translator.plural('story.ready', written.entries.length));
    // The name comes first, so the check starts from the top of the form, unless the user is already writing in it.
    this.afterRender(() => {
      if (document.activeElement === null || document.activeElement === document.body) {
        this.formTitle()?.nativeElement.focus();
      }
    });
  }

  /** Drops the proposal, with the name and the description that came from it, and shows the question again. */
  protected discard(): void {
    const dropped = this.proposal();
    if (this.name() === dropped?.name) {
      this.name.set('');
    }
    if (this.description() === dropped?.description) {
      this.description.set('');
    }
    this.proposal.set(null);
    this.attempted.set(false);
    this.store.clearActionError();
    this.afterRender(() => this.writer()?.focusField());
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    this.attempted.set(true);
    const proposed = this.proposal() === null ? null : this.entries();
    const entriesValid = proposed?.every((entry) => Object.keys(proposedErrors(entry)).length === 0) ?? true;
    if (this.busy()) {
      return;
    }
    if (!this.nameValid() || !this.descriptionValid() || !entriesValid) {
      this.focusProblem();
      return;
    }
    this.busy.set(true);
    try {
      const created = await this.store.create({
        name: this.name().trim(),
        description: this.description().trim(),
        scan_depth: LORE_LIMITS.defaultScanDepth,
        token_budget: null,
        ...(proposed === null ? {} : { entries: proposed.map(entryTexts) }),
      });
      if (created === null) {
        this.focusProblem();
      } else {
        this.closeForm();
        await this.router.navigate(['/worlds', created.id]);
      }
    } finally {
      this.busy.set(false);
    }
  }

  /** **Importa mondo**: opens the file picker, unless an import is still running. */
  protected pickFile(): void {
    if (!this.importing()) {
      this.file().nativeElement.click();
    }
  }

  /** Imports the picked file and shows its report; a refusal stays on screen with its reason. */
  protected async picked(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    input.value = '';
    if (file === null || this.importing()) {
      return;
    }
    this.importing.set(true);
    this.importError.set(null);
    this.imported.set(null);
    try {
      const done = await this.store.importWorld(file);
      this.imported.set(done);
      this.announcer.announce(this.importedText(done));
    } catch (failure) {
      this.importError.set(toApiError(failure));
    } finally {
      this.importing.set(false);
    }
  }

  /** "Mondo «Aldara» importato con 3 voci.", and how many of them are disabled when some are. */
  protected importedText(done: WorldImport): string {
    const { entries, disabled } = done.report;
    const text = this.translator.t('worlds.import.done', {
      name: done.book.name,
      entries: this.translator.plural('worlds.entries', entries),
    });
    return disabled === 0 ? text : `${text} ${this.translator.plural('worlds.import.disabled', disabled)}`;
  }

  protected async toggleArchive(world: LoreBook): Promise<void> {
    this.confirmingDelete.set(null);
    await this.store.toggleArchive(world);
  }

  protected async confirmRemove(world: LoreBook): Promise<void> {
    this.confirmingDelete.set(null);
    await this.store.remove(world);
  }

  protected search(event: Event): void {
    this.store.search(this.valueOf(event));
  }

  /** "1 voce" or "N voci": how many entries the world holds. */
  protected entriesOf(world: LoreBook): string {
    return this.translator.plural('worlds.entries', world.entry_count);
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLTextAreaElement).value;
  }

  private closeForm(): void {
    this.creating.set(false);
    this.proposal.set(null);
  }

  /** Shows what kept the world from being created: with a proposal in the form it can be far above the button. */
  private focusProblem(): void {
    this.afterRender(() => this.form()?.nativeElement.querySelector<HTMLElement>(PROBLEM)?.focus());
  }

  private afterRender(work: () => void): void {
    afterNextRender(work, { injector: this.injector });
  }
}
