// Worlds list state: the worlds of a tab and a search, and the actions that create, import, archive and delete one.
import { Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { BookStatus, LoreBook, LoreBookList, WorldFields, WorldImport } from './lore.model';
import { LostSave } from './lost-save';

/** How long typing in a search box rests before the list is requested again. */
export const LORE_SEARCH_DELAY_MS = 250;

/**
 * Holds what **Mondi** shows. Reads are `Readonly` signals; every action calls the REST API and then reloads the list,
 * because the server is the source of truth (docs/frontend.md, State). A reload that a newer one overtook is dropped. A
 * failed reload keeps the previous rows and sets `error`; a failed action sets `actionError` and changes nothing.
 */
@Injectable({ providedIn: 'root' })
export class WorldsStore {
  private readonly api = inject(ApiClient);
  private latestReload = 0;
  private searchTimer: ReturnType<typeof setTimeout> | undefined;
  private readonly creations = new LostSave<LoreBook>();

  private readonly itemsState = signal<readonly LoreBook[]>([]);
  private readonly loadingState = signal(true);
  private readonly errorState = signal<ApiError | null>(null);
  private readonly actionErrorState = signal<ApiError | null>(null);
  private readonly maybeCreatedState = signal<LoreBook | null>(null);
  private readonly tabState = signal<BookStatus>('active');
  private readonly queryState = signal('');

  readonly items = this.itemsState.asReadonly();
  /** True until the first answer of the current tab and search arrives. */
  readonly loading = this.loadingState.asReadonly();
  readonly error = this.errorState.asReadonly();
  /** The failure of the last action, or null. */
  readonly actionError = this.actionErrorState.asReadonly();
  /** The world that a `create` without an answer may have made, or null. */
  readonly maybeCreated = this.maybeCreatedState.asReadonly();
  readonly tab = this.tabState.asReadonly();
  readonly query = this.queryState.asReadonly();

  /** Requests the worlds of the current tab and search, by name. */
  async reload(): Promise<void> {
    const ticket = ++this.latestReload;
    try {
      const list = await firstValueFrom(
        this.api.get<LoreBookList>('/lore/worlds', { status: this.tabState(), q: this.queryState().trim() || null }),
      );
      if (ticket === this.latestReload) {
        this.itemsState.set(list.items);
        this.errorState.set(null);
      }
    } catch (failure) {
      if (ticket === this.latestReload) {
        this.errorState.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.latestReload) {
        this.loadingState.set(false);
      }
    }
  }

  async showTab(tab: BookStatus): Promise<void> {
    this.tabState.set(tab);
    this.loadingState.set(true);
    await this.reload();
  }

  /** Records the search text and reloads once typing has rested for LORE_SEARCH_DELAY_MS. */
  search(text: string): void {
    this.queryState.set(text);
    clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(() => void this.reload(), LORE_SEARCH_DELAY_MS);
  }

  /**
   * Creates a world, with its first entries when there are some, and reloads the list. Returns it, or null after setting
   * `actionError`, whose `detail` has the server's reason and names the field or the entry, or `maybeCreated`.
   */
  async create(fields: WorldFields): Promise<LoreBook | null> {
    this.actionErrorState.set(null);
    this.maybeCreatedState.set(null);
    const known = new Set(this.itemsState().map((world) => world.id));
    const entries = fields.entries?.length ?? 0;
    try {
      const outcome = await this.creations.send(
        () => firstValueFrom(this.api.post<LoreBook>('/lore/worlds', fields)),
        async () => {
          const query = { status: 'active', q: fields.name };
          const { items } = await firstValueFrom(this.api.get<LoreBookList>('/lore/worlds', query));
          const isIt = (world: LoreBook): boolean => world.name === fields.name && world.entry_count === entries;
          return items.find((world) => isIt(world) && !known.has(world.id)) ?? null;
        },
      );
      await this.reload();
      if ('found' in outcome) {
        this.maybeCreatedState.set(outcome.found);
        return null;
      }
      return outcome.saved;
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      return null;
    }
  }

  /**
   * Makes a new active world from a `lorebook_v3` file and reloads the list. Rejects with an `ApiError` for a file the
   * server refuses, and leaves `actionError` alone, because the form of a new world may be showing one of its own.
   */
  async importWorld(file: File): Promise<WorldImport> {
    const body = new FormData();
    body.append('file', file, file.name);
    const imported = await firstValueFrom(this.api.post<WorldImport>('/lore/worlds/import', body));
    await this.reload();
    return imported;
  }

  /** Archives an active world or brings an archived one back. */
  toggleArchive(world: LoreBook): Promise<boolean> {
    const action = world.status === 'archived' ? 'unarchive' : 'archive';
    return this.act(() => firstValueFrom(this.api.post<LoreBook>(`/lore/books/${world.id}/${action}`)));
  }

  /** Deletes a world with its entries and links. */
  remove(world: LoreBook): Promise<boolean> {
    return this.act(() => firstValueFrom(this.api.delete<null>(`/lore/books/${world.id}`)));
  }

  /** Forgets how the last action ended. */
  clearActionError(): void {
    this.actionErrorState.set(null);
    this.maybeCreatedState.set(null);
    this.creations.forget();
  }

  private async act(work: () => Promise<unknown>): Promise<boolean> {
    this.actionErrorState.set(null);
    try {
      await work();
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      return false;
    }
    await this.reload();
    return true;
  }
}
