// The characters list of docs/frontend.md (Personaggi): a grid of character cards with search, the active and archived
// lists, and the ways to add a character (the Creator and the import of a character file).
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  OnDestroy,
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
import { focusMainHeading } from '../../core/shell/focus';
import { NARROW_QUERY, matchesMedia, watchMedia } from '../../core/shell/viewport';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { Character } from '../chats/chats.model';
import { importCharacterFile } from './character-import';
import { CharactersStore } from './characters-store';
import { CharacterToDelete, DeleteCharacterDialog } from './delete-character-dialog';

type CharacterStatus = Character['status'];

/** How long the search waits after the last key before it announces the number of matches. */
const ANNOUNCE_DELAY_MS = 400;

/** The text a search looks in: lower case without accents, so "arte" finds "Studentessa d'Arte" and "e" finds "è". */
export function foldForSearch(text: string): string {
  return text.normalize('NFD').replace(/\p{Mn}/gu, '').toLocaleLowerCase('it').trim();
}

/**
 * Whether `character` matches the folded `query`: its full name, its age as the card shows it (`ageText`, the catalog's
 * `characters.age`, such as "29 anni") or its job contains it.
 */
export function matchesCharacter(character: Character, query: string, ageText: string): boolean {
  if (query === '') {
    return true;
  }
  const haystack = `${character.full_name} ${ageText} ${character.occupation ?? ''}`;
  return foldForSearch(haystack).includes(query);
}

/**
 * The **Personaggi** screen (`/characters`, ADR 0057; the prototype's partials/characters.html, adapted). It lists the
 * characters of `GET /characters` as cards: the primary avatar or the initial on a band of the avatar's own colors, the
 * name (a link to the profile that covers the card), the age and the job when the card has one, and **Chatta**.
 * **Chatta** opens the character's newest active chat, or starts one when there is none, so a click never piles up
 * empty chats. Every card, active or archived, has **Elimina ‹nome›**, an `x` icon button always shown in the top right
 * corner of its band and stacked above the profile link; it opens the one confirmation (`lyr-delete-character-dialog`),
 * and once the character is deleted for good its card leaves the grid. **Attivi** and **Archiviati** switch the list;
 * an archived character has no **Chatta**, as on its profile. The search filters the loaded cards by name, age and job,
 * ignoring case and accents, and announces the number of matches; Esc clears it. **Nuovo personaggio** opens the
 * Creator and **Importa un personaggio** sends the picked `.lyrveil-character.json` file or `.lyrveil.png` picture to
 * the same import as the Creator's (`importCharacterFile`), which opens the new character in the Creator.
 * While there is no active character, **Aggiungi i personaggi dimostrativi** adds the three of `POST /characters/demo`.
 * On phones the header is the sticky app bar with an icon button for the import, and a floating button with the same
 * name replaces **Nuovo personaggio**, so exactly one of each is shown.
 */
@Component({
  selector: 'lyr-characters-screen',
  imports: [RouterLink, TranslatePipe, DeleteCharacterDialog, ObAvatar, ObEmptyState, ObIcon, ObSkeleton],
  templateUrl: './characters-screen.html',
  styleUrl: './characters-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CharactersScreen implements OnInit, OnDestroy {
  private readonly store = inject(CharactersStore);
  private readonly router = inject(Router);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);
  private readonly file = viewChild.required<ElementRef<HTMLInputElement>>('file');
  private readonly deleteDialog = viewChild.required(DeleteCharacterDialog);
  private latestRead = 0;
  private announceTimer: ReturnType<typeof setTimeout> | undefined;

  protected readonly tabs: readonly { readonly status: CharacterStatus; readonly label: TextKey }[] = [
    { status: 'active', label: 'characters.tab.active' },
    { status: 'archived', label: 'characters.tab.archived' },
  ];

  protected readonly tab = signal<CharacterStatus>('active');
  protected readonly items = signal<readonly Character[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<ApiError | null>(null);
  protected readonly query = signal('');
  /** The character whose **Chatta** is running; the other buttons wait for it. */
  protected readonly opening = signal<string | null>(null);
  protected readonly actionError = signal<ApiError | null>(null);
  protected readonly importing = signal(false);
  protected readonly importError = signal<ApiError | null>(null);
  protected readonly addingDemo = signal(false);
  /** True once the server had no demo character to add and the list stayed empty: all of them are archived. */
  protected readonly demoArchived = signal(false);

  private readonly narrow = signal(matchesMedia(NARROW_QUERY));
  protected readonly avatarSize = computed(() => (this.narrow() ? 72 : 88));
  protected readonly searching = computed(() => foldForSearch(this.query()) !== '');
  protected readonly shown = computed(() => {
    const query = foldForSearch(this.query());
    return this.items().filter((character) => matchesCharacter(character, query, this.ageText(character)));
  });
  protected readonly emptyText = computed<TextKey>(() => {
    if (this.searching()) {
      return 'characters.empty.search';
    }
    return this.tab() === 'archived' ? 'characters.empty.archived' : 'characters.empty.active';
  });

  constructor() {
    inject(DestroyRef).onDestroy(watchMedia(NARROW_QUERY, (matches) => this.narrow.set(matches)));
  }

  ngOnInit(): void {
    void this.load();
  }

  ngOnDestroy(): void {
    clearTimeout(this.announceTimer);
  }

  /** Reads the list of the current tab. An answer for a tab that is no longer shown is dropped. */
  protected async load(): Promise<void> {
    const read = ++this.latestRead;
    const status = this.tab();
    this.loading.set(true);
    this.error.set(null);
    try {
      const items = await this.store.list(status);
      if (read === this.latestRead) {
        this.items.set(items);
      }
    } catch (failure) {
      if (read === this.latestRead) {
        this.items.set([]);
        this.error.set(toApiError(failure));
      }
    } finally {
      if (read === this.latestRead) {
        this.loading.set(false);
      }
    }
  }

  protected showTab(status: CharacterStatus): void {
    if (status === this.tab()) {
      return;
    }
    this.tab.set(status);
    this.actionError.set(null);
    this.demoArchived.set(false);
    void this.load();
  }

  protected search(event: Event): void {
    this.query.set((event.target as HTMLInputElement).value);
    this.scheduleAnnouncement();
  }

  /** Esc in a search that holds text clears it, and the shell does not see the key. */
  protected clearSearch(event: Event): void {
    const field = event.target as HTMLInputElement;
    if (field.value === '') {
      return;
    }
    event.preventDefault();
    field.value = '';
    this.query.set('');
    clearTimeout(this.announceTimer);
  }

  protected ageText(character: Character): string {
    return this.translator.t('characters.age', { age: character.age });
  }

  /**
   * **Chatta**: opens the character's newest active chat (the first in the chat list's order), or starts one with the
   * character's language when it has none. A refusal shows the server's reason above the cards.
   */
  protected async chat(character: Character): Promise<void> {
    if (this.opening() !== null) {
      return;
    }
    this.opening.set(character.id);
    this.actionError.set(null);
    try {
      const existing = await this.store.conversations(character.id);
      const conversation = existing[0] ?? (await this.store.startChat(character.id));
      await this.router.navigate(['/chats', conversation.id]);
    } catch (failure) {
      this.actionError.set(toApiError(failure));
    } finally {
      this.opening.set(null);
    }
  }

  /**
   * **Aggiungi i personaggi dimostrativi**: adds them and reads the list again. The button leaves with the empty list,
   * so the focus goes to the heading and the result is announced. A refusal shows the server's reason above the list.
   */
  protected async addDemo(): Promise<void> {
    if (this.addingDemo()) {
      return;
    }
    this.addingDemo.set(true);
    this.actionError.set(null);
    try {
      const added = await this.store.addDemo();
      await this.load();
      if (this.error() === null) {
        // None added can also mean that another tab was faster: then the list is no longer empty.
        const archived = added === 0 && this.items().length === 0;
        this.demoArchived.set(archived);
        this.announcer.announce(this.translator.t(archived ? 'characters.demo.archived' : 'characters.demo.added'));
      }
      focusMainHeading();
    } catch (failure) {
      this.actionError.set(toApiError(failure));
    } finally {
      this.addingDemo.set(false);
    }
  }

  /** **Elimina ‹nome›**: asks once before the character is deleted for good. */
  protected askDelete(character: Character): void {
    this.deleteDialog().open(character);
  }

  /** The confirmation deleted a character (the dialog announced it): its card leaves the grid. */
  protected characterDeleted(character: CharacterToDelete): void {
    this.items.update((items) => items.filter((item) => item.id !== character.id));
  }

  /** **Importa un personaggio**: opens the file picker, unless an import is still running. */
  protected pickFile(): void {
    if (!this.importing()) {
      this.file().nativeElement.click();
    }
  }

  /** Imports the picked file and opens the new character; a refusal stays on screen with its reason. */
  protected async picked(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    input.value = '';
    if (file === null || this.importing()) {
      return;
    }
    this.importing.set(true);
    this.importError.set(null);
    try {
      const commands = await importCharacterFile(this.store, file);
      await this.router.navigate([...commands]);
    } catch (failure) {
      this.importError.set(toApiError(failure));
    } finally {
      this.importing.set(false);
    }
  }

  private scheduleAnnouncement(): void {
    clearTimeout(this.announceTimer);
    if (!this.searching()) {
      return;
    }
    this.announceTimer = setTimeout(() => {
      const count = this.shown().length;
      this.announcer.announce(
        count === 0 ? this.translator.t('characters.empty.search') : this.translator.plural('characters.count', count),
      );
    }, ANNOUNCE_DELAY_MS);
  }
}
