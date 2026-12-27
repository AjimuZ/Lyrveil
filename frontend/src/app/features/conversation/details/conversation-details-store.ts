// The state of a conversation's details (ADR 0057, P13.9): whether and how they are shown, which section is chosen,
// and the data the sections draw, read from the routes that already exist.
import { Location } from '@angular/common';
import { DestroyRef, Injectable, WritableSignal, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { firstValueFrom } from 'rxjs';

import { ApiClient, ApiQuery } from '../../../core/api/api-client';
import { ApiError, toApiError } from '../../../core/api/api-error';
import { DOCK_QUERY, NARROW_QUERY, matchesMedia, watchMedia } from '../../../core/shell/viewport';
import { AssetList } from '../../characters/asset.model';
import { StoredCharacter } from '../../characters/card.model';
import { GalleryImage, GalleryPage } from '../../gallery/gallery.model';
import { MemoryItem, MemoryPage, Relationship, StateChange } from '../../memory/memory.model';
import { loadPanelCollapsed, savePanelCollapsed } from '../context-panel-storage';

/** The tabs of the details, in their order. */
export const DETAILS_SECTIONS = ['profile', 'memory', 'relationship', 'chat'] as const;
export type DetailsSection = (typeof DETAILS_SECTIONS)[number];

/**
 * How the details are drawn: `docked` beside the chat from 1440 px (`DOCK_QUERY`), `drawer` from 640 to 1439 px, and
 * `page` below 640 px, where they fill the screen at `/chats/:id/details`.
 */
export type DetailsMode = 'docked' | 'drawer' | 'page';

/** How many memories the Memoria tab lists, and how many images the Profilo tab shows. */
export const DETAILS_MEMORIES = 8;
export const DETAILS_IMAGES = 4;

/** One part of the details read from the server: its data, whether the first answer is awaited, the last failure. */
export interface DetailsPart<T> {
  readonly data: T;
  readonly loading: boolean;
  readonly error: ApiError | null;
}

function part<T>(data: T, loading = false): DetailsPart<T> {
  return { data, loading, error: null };
}

/** The relationship of the chat with its change log, read together. */
export interface RelationshipPart {
  readonly state: Relationship;
  readonly changes: readonly StateChange[];
}

/** Whether `value` names a section, for a value that comes from a tab list. */
export function isDetailsSection(value: string): value is DetailsSection {
  return (DETAILS_SECTIONS as readonly string[]).includes(value);
}

/**
 * Provided by the conversation screen, so it lives as long as the screen. The screen reports the open chat (`follow`)
 * and each router URL (`followUrl`); the header's **Dettagli** calls `toggle`, the details call `close`.
 *
 * Shown or not, per form: the docked column is open unless the user collapsed it, a choice remembered per browser
 * (`context-panel-storage.ts`); the drawer is open only on request and closes when the width changes form; the page
 * is open while the URL is `/chats/:id/details`. Opening the page pushes that URL. Closing it goes back in history
 * when the page was entered from the chat (`Location.back()`), so Back never finds a second copy of the chat; a page
 * loaded directly is replaced by the chat instead. When `/chats/:id/details` is reached on a wider screen, or the
 * window widens while the page is open, the details open docked or in the drawer and the URL returns to the chat the
 * same way.
 *
 * Data: `load` reads the character (`GET /characters/{id}`), its primary avatar for the picture at the top
 * (`/characters/{id}/assets`), the chat's relationship and its change log, its newest memories in use and its newest
 * images. Each part keeps its own failure, and a read that a newer one overtook is dropped. Nothing is cached across
 * openings: the details read again each time they are drawn. In a group every part is about one character, the first
 * until `choose` names another, except the images, which are those of the chat.
 */
@Injectable()
export class ConversationDetailsStore {
  private readonly api = inject(ApiClient);
  private readonly router = inject(Router);
  private readonly location = inject(Location);
  private ticket = 0;

  private readonly conversationState = signal<string | null>(null);
  private readonly characterIdState = signal<string | null>(null);
  /** The character of a group that the user chose. */
  private readonly chosenState = signal<string | null>(null);
  private readonly dockState = signal(matchesMedia(DOCK_QUERY));
  private readonly narrowState = signal(matchesMedia(NARROW_QUERY));
  private readonly collapsedState = signal(loadPanelCollapsed());
  private readonly pageState = signal(false);
  private readonly sectionState = signal<DetailsSection>('profile');
  /** The last URL the screen reported: the chat it named and whether it was the details page. */
  private lastUrl: { readonly id: string; readonly details: boolean } | null = null;
  /** The page was entered from the chat in this screen, so closing it goes back in history. */
  private enteredFromChat = false;

  private readonly characterPart = signal<DetailsPart<StoredCharacter | null>>(part(null, true));
  private readonly heroState = signal<string | null>(null);
  private readonly relationshipPart = signal<DetailsPart<RelationshipPart | null>>(part(null, true));
  private readonly memoriesPart = signal<DetailsPart<readonly MemoryItem[]>>(part([], true));
  private readonly imagesPart = signal<DetailsPart<readonly GalleryImage[]>>(part([], true));

  /** The drawer is open. Writable, so `ob-dialog` can report a close by Esc or the backdrop (`[(open)]`). */
  readonly drawerOpen = signal(false);

  readonly mode = computed<DetailsMode>(() => (this.narrowState() ? 'page' : this.dockState() ? 'docked' : 'drawer'));
  /** Whether the details are drawn in the current form: what **Dettagli** reports as `aria-expanded`. */
  readonly shown = computed(() => {
    switch (this.mode()) {
      case 'docked':
        return !this.collapsedState();
      case 'drawer':
        return this.drawerOpen();
      case 'page':
        return this.pageState();
    }
  });
  /** The URL is the details page and the screen is narrow: the chat is hidden and the details fill the screen. */
  readonly page = computed(() => this.mode() === 'page' && this.pageState());
  readonly section = this.sectionState.asReadonly();
  /** The character that the details are about; null before the chat has loaded. */
  readonly characterId = computed(() => {
    const first = this.characterIdState();
    return first === null ? null : (this.chosenState() ?? first);
  });
  /** The chat and its character once both are known, as one key: what `load` reads for. Null before. */
  readonly subject = computed(() => {
    const conversation = this.conversationState();
    const character = this.characterId();
    return conversation === null || character === null ? null : `${conversation}:${character}`;
  });

  readonly character = this.characterPart.asReadonly();
  /** The original of the character's primary avatar, the picture at the top; null without one. */
  readonly hero = this.heroState.asReadonly();
  readonly relationship = this.relationshipPart.asReadonly();
  readonly memories = this.memoriesPart.asReadonly();
  readonly images = this.imagesPart.asReadonly();

  constructor() {
    const destroy = inject(DestroyRef);
    // A drawer does not survive a change of form; a page left open on a wider window opens the details there.
    destroy.onDestroy(
      watchMedia(DOCK_QUERY, (matches) => {
        this.dockState.set(matches);
        this.drawerOpen.set(false);
      }),
    );
    destroy.onDestroy(
      watchMedia(NARROW_QUERY, (matches) => {
        this.narrowState.set(matches);
        this.drawerOpen.set(false);
        if (!matches && this.pageState()) {
          this.reveal();
          this.leavePage();
        }
      }),
    );
  }

  /**
   * The screen opened a chat: a new chat starts on the first section and character, with nothing read yet. `present` holds
   * the characters that are in a group: a chosen one that is no longer among them gives its place to the first.
   */
  follow(conversationId: string, characterId: string | null, present: readonly string[] = []): void {
    const chosen = this.chosenState();
    if (conversationId !== this.conversationState()) {
      this.sectionState.set('profile');
      this.drawerOpen.set(false);
      this.chosenState.set(null);
      this.forget();
    } else if (chosen !== null && characterId !== null && !present.includes(chosen)) {
      this.chosenState.set(null);
      this.forget();
    }
    this.conversationState.set(conversationId);
    this.characterIdState.set(characterId);
  }

  /** Shows another character of a group, on the section that is open. */
  choose(characterId: string): void {
    if (characterId !== this.characterId()) {
      this.chosenState.set(characterId);
      this.forget();
    }
  }

  /** Drops what was read, and the answers on their way: they are about another chat or character. */
  private forget(): void {
    this.ticket++;
    this.characterPart.set(part(null, true));
    this.heroState.set(null);
    this.relationshipPart.set(part(null, true));
    this.memoriesPart.set(part([], true));
    this.imagesPart.set(part([], true));
  }

  /**
   * The router moved to the chat `id` (`details`: its details page). The page counts as entered from the chat when
   * the previous URL was that same chat. Outside the phone layout the details URL opens the details in their form and
   * gives the URL back to the chat.
   */
  followUrl(id: string, details: boolean): void {
    const previous = this.lastUrl;
    if (previous !== null && previous.id === id && previous.details === details) {
      return;
    }
    this.lastUrl = { id, details };
    if (!details) {
      this.pageState.set(false);
      this.enteredFromChat = false;
      return;
    }
    const sameChat = previous !== null && previous.id === id;
    if (!sameChat) {
      this.enteredFromChat = false;
    } else if (!previous.details) {
      this.enteredFromChat = true;
    }
    this.pageState.set(true);
    if (this.mode() !== 'page') {
      this.reveal();
      this.leavePage();
    }
  }

  /** Chooses a section; a value that names none is ignored. */
  select(section: string): void {
    if (isDetailsSection(section)) {
      this.sectionState.set(section);
    }
  }

  /** **Dettagli**: collapses or restores the docked column, opens the drawer, or opens the page. */
  toggle(): void {
    if (this.mode() === 'docked' && !this.collapsedState()) {
      this.setCollapsed(true);
    } else {
      this.open();
    }
  }

  /** Shows the details, on `section` when one is given. */
  open(section?: DetailsSection): void {
    if (section !== undefined) {
      this.sectionState.set(section);
    }
    const id = this.conversationState();
    if (this.mode() === 'page') {
      if (id !== null && !this.pageState()) {
        void this.router.navigate(['/chats', id, 'details']);
      }
    } else {
      this.reveal();
    }
  }

  /** Hides the details: collapses the column, closes the drawer, or leaves the page for the chat. */
  close(): void {
    switch (this.mode()) {
      case 'docked':
        this.setCollapsed(true);
        break;
      case 'drawer':
        this.drawerOpen.set(false);
        break;
      case 'page':
        if (this.pageState()) {
          this.leavePage();
        }
        break;
    }
  }

  /** Reads every part of the details for the open chat. Does nothing before `follow`. */
  async load(): Promise<void> {
    const conversationId = this.conversationState();
    const characterId = this.characterId();
    if (conversationId === null || characterId === null) {
      return;
    }
    const ticket = ++this.ticket;
    const character = encodeURIComponent(characterId);
    const chat = encodeURIComponent(conversationId);
    const member = { character_id: characterId };
    await Promise.all([
      this.read(ticket, this.characterPart, () => this.get<StoredCharacter>(`/characters/${character}`)),
      this.readHero(ticket, character),
      this.read(ticket, this.relationshipPart, async () => {
        const [state, history] = await Promise.all([
          this.get<Relationship>(`/conversations/${chat}/relationship`, member),
          this.get<{ items: readonly StateChange[] }>(`/conversations/${chat}/relationship/history`, member),
        ]);
        return { state, changes: history.items };
      }),
      this.read(ticket, this.memoriesPart, async () => {
        const page = await this.get<MemoryPage>('/memories', {
          ...member,
          conversation_id: conversationId,
          status: ['active', 'uncertain'],
          limit: DETAILS_MEMORIES,
        });
        return page.items;
      }),
      this.read(ticket, this.imagesPart, async () => {
        const page = await this.get<GalleryPage>('/images', { conversation_id: conversationId, limit: DETAILS_IMAGES });
        return page.items;
      }),
    ]);
  }

  private get<T>(path: string, query?: ApiQuery): Promise<T> {
    return firstValueFrom(this.api.get<T>(path, query));
  }

  /** Runs one read into `target`: a failure keeps the previous data with the error, an overtaken answer is dropped. */
  private async read<T>(ticket: number, target: WritableSignal<DetailsPart<T>>, work: () => Promise<T>): Promise<void> {
    target.update((current) => ({ ...current, loading: true, error: null }));
    try {
      const data = await work();
      if (ticket === this.ticket) {
        target.set(part(data));
      }
    } catch (failure) {
      if (ticket === this.ticket) {
        target.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  /** The picture at the top is a nicety: without an avatar, or when the read fails, the top is plain. */
  private async readHero(ticket: number, character: string): Promise<void> {
    try {
      const list = await this.get<AssetList>(`/characters/${character}/assets`, { kind: 'avatar' });
      if (ticket === this.ticket) {
        this.heroState.set(list.items.find((asset) => asset.is_primary)?.url ?? null);
      }
    } catch {
      if (ticket === this.ticket) {
        this.heroState.set(null);
      }
    }
  }

  /** Shows the details in the docked or drawer form. */
  private reveal(): void {
    if (this.mode() === 'docked') {
      this.setCollapsed(false);
    } else if (this.mode() === 'drawer') {
      this.drawerOpen.set(true);
    }
  }

  private setCollapsed(collapsed: boolean): void {
    this.collapsedState.set(collapsed);
    savePanelCollapsed(collapsed);
  }

  /** Leaves `/chats/:id/details` for the chat without leaving a second copy of the chat in history. */
  private leavePage(): void {
    const id = this.conversationState() ?? this.lastUrl?.id;
    if (this.enteredFromChat) {
      this.enteredFromChat = false;
      this.location.back();
    } else if (id !== undefined && id !== null) {
      void this.router.navigate(['/chats', id], { replaceUrl: true });
    }
  }
}
