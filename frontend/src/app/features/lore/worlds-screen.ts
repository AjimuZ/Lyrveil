// Screen 11 of docs/frontend.md: **Mondi**, the list of worlds with search, the archived tab, the form that creates one
// and the import of a lorebook file.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  OnInit,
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
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { BookField, BookStatus, LORE_LIMITS, LoreBook, WorldImport, bookFieldOf } from './lore.model';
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
 * created world opens its editor. **Importa mondo** makes a world from a picked `lorebook_v3` file and says how many
 * entries came in and what the import changed, with a link to the world; a refused file shows the server's reason. On
 * phones `lyr-stories-switch` leads to the scenarios, **Nuovo mondo** is a floating button and **Importa mondo** an icon
 * button of the app bar.
 */
@Component({
  selector: 'lyr-worlds-screen',
  imports: [TranslatePipe, RouterLink, StoriesSwitch, ObEmptyState, ObIcon, ObSkeleton],
  templateUrl: './worlds-screen.html',
  styleUrl: './worlds-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class WorldsScreen implements OnInit {
  protected readonly store = inject(WorldsStore);
  private readonly translator = inject(Translator);
  private readonly router = inject(Router);
  private readonly announcer = inject(Announcer);
  private readonly file = viewChild.required<ElementRef<HTMLInputElement>>('file');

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

  ngOnInit(): void {
    this.store.clearActionError();
    void this.store.showTab(this.store.tab());
  }

  protected newWorld(): void {
    this.store.clearActionError();
    this.attempted.set(false);
    this.name.set('');
    this.description.set('');
    this.creating.set(true);
  }

  protected cancel(): void {
    this.creating.set(false);
    this.store.clearActionError();
  }

  protected async submit(event: Event): Promise<void> {
    event.preventDefault();
    this.attempted.set(true);
    if (!this.nameValid() || !this.descriptionValid() || this.busy()) {
      return;
    }
    this.busy.set(true);
    try {
      const created = await this.store.create({
        name: this.name().trim(),
        description: this.description().trim(),
        scan_depth: LORE_LIMITS.defaultScanDepth,
        token_budget: null,
      });
      if (created !== null) {
        this.creating.set(false);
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
}
