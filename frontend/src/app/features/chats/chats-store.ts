// Conversation list state: the list for a tab, a search and a world, the actions on a row, and the characters a chat
// starts from.
import { Injectable, inject, signal } from '@angular/core';
import { Observable, Subject, Subscription, firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { DataEventType, EventsSocket } from '../../core/realtime/events-socket';
import { clearDraft } from '../conversation/draft-storage';
import { clearDismissedLanguage } from '../conversation/language-notice-storage';
import { LoreLinks } from '../lore/lore-links';
import { LoreBook } from '../lore/lore.model';
import {
  Character,
  CharacterList,
  Conversation,
  ConversationList,
  ConversationStatus,
  NewCharacter,
  NewChat,
} from './chats.model';
import { UnreadTotal } from './unread-total';
import { WorldFilter, loadWorldFilter, saveWorldFilter } from './world-filter-storage';

/** How long typing in the search box rests before the list is requested again. */
export const SEARCH_DELAY_MS = 250;

/** How long the live list waits after an event before it asks again, so a burst of events costs one request. */
export const LIVE_DELAY_MS = 300;

/** The events that change a row: its title, its members, its preview, unread count or what the character is doing. */
const ROW_EVENTS: readonly DataEventType[] = [
  'message.created',
  'message.updated',
  'message.completed',
  'message.failed',
  'message.deleted',
  'typing.started',
  'typing.stopped',
  'image.completed',
  'conversation.updated',
];

/**
 * Holds what the conversation list shows. Reads are `Readonly` signals; every method is an intent that calls the
 * REST API and then reloads the list, because the server is the source of truth (docs/frontend.md, State).
 *
 * A reload that is overtaken by a newer one is dropped, so a slow answer never replaces a fresher list. A failed
 * reload keeps the previous rows and sets `error`; a failed row action sets `actionError` and changes nothing, except
 * `remove`, which rejects, so the confirmation that asked for it can show the reason.
 *
 * While `follow` is active the rows stay live: a message or typing event, or a resync, reloads the list after
 * LIVE_DELAY_MS, which updates previews, unread counts and the typing, drawing and queue hints.
 *
 * `world` filters the list by one active world and is kept until the browser tab closes. The worlds to choose from are
 * read by `loadWorlds`, and again after a `lore.updated` event or a resync; a chosen world that was archived or deleted
 * stops filtering, so the list never stays short for a reason that nobody can see or undo.
 */
@Injectable({ providedIn: 'root' })
export class ChatsStore {
  private readonly api = inject(ApiClient);
  private readonly socket = inject(EventsSocket);
  private readonly unreadTotal = inject(UnreadTotal);
  private readonly loreLinks = inject(LoreLinks);
  private latestReload = 0;
  private latestWorlds = 0;
  private searchTimer: ReturnType<typeof setTimeout> | undefined;
  private liveTimer: ReturnType<typeof setTimeout> | undefined;
  private worldsTimer: ReturnType<typeof setTimeout> | undefined;
  private followers: Subscription[] = [];

  private readonly itemsState = signal<readonly Conversation[]>([]);
  private readonly loadingState = signal(true);
  private readonly errorState = signal<ApiError | null>(null);
  private readonly actionErrorState = signal<ApiError | null>(null);
  private readonly tabState = signal<ConversationStatus>('active');
  private readonly queryState = signal('');
  private readonly worldsState = signal<readonly LoreBook[]>([]);
  private readonly worldState = signal<WorldFilter | null>(loadWorldFilter());
  private readonly removedSubject = new Subject<string>();

  readonly items = this.itemsState.asReadonly();
  /** True until the first answer of the current tab and world arrives. */
  readonly loading = this.loadingState.asReadonly();
  /** The failure of the last reload, or null. */
  readonly error = this.errorState.asReadonly();
  /** The failure of the last row action or creation, or null. */
  readonly actionError = this.actionErrorState.asReadonly();
  readonly tab = this.tabState.asReadonly();
  readonly query = this.queryState.asReadonly();
  /** The active worlds, by name. Empty until `loadWorlds` has read them. */
  readonly worlds = this.worldsState.asReadonly();
  /** The world whose chats are listed, or null for every chat. */
  readonly world = this.worldState.asReadonly();
  /** The id of each chat deleted here, once the server has done it: whoever keeps something for the chat drops it. */
  readonly removed: Observable<string> = this.removedSubject.asObservable();

  /** Requests the list for the current tab, search and world. */
  async reload(): Promise<void> {
    await this.read();
  }

  /** `reload` that returns the rows of its own answer, also when a newer reload overtook it, or null for a failure. */
  private async read(): Promise<readonly Conversation[] | null> {
    // What the events said before this request is in its answer, also after a change made here.
    clearTimeout(this.liveTimer);
    this.liveTimer = undefined;
    const ticket = ++this.latestReload;
    try {
      const list = await firstValueFrom(
        this.api.get<ConversationList>('/conversations', {
          status: this.tabState(),
          q: this.queryState().trim() || null,
          world_id: this.worldState()?.id ?? null,
        }),
      );
      if (ticket === this.latestReload) {
        this.itemsState.set(list.items);
        this.errorState.set(null);
      }
      return list.items;
    } catch (failure) {
      if (ticket === this.latestReload) {
        this.errorState.set(toApiError(failure));
      }
      return null;
    } finally {
      if (ticket === this.latestReload) {
        this.loadingState.set(false);
      }
    }
  }

  /** Connects the event socket and keeps the rows live until `unfollow`. Does nothing while already following. */
  follow(): void {
    if (this.followers.length > 0) {
      return;
    }
    this.socket.connect();
    this.followers = [
      ...ROW_EVENTS.map((type) => this.socket.on(type).subscribe(() => this.reloadSoon())),
      this.socket.on('lore.updated').subscribe(() => this.worldsChanged()),
      this.socket.resync$.subscribe(() => {
        this.reloadSoon();
        this.worldsChanged();
      }),
    ];
  }

  /** Stops following events. The rows on hand stay. */
  unfollow(): void {
    for (const follower of this.followers) {
      follower.unsubscribe();
    }
    this.followers = [];
    clearTimeout(this.liveTimer);
    this.liveTimer = undefined;
    clearTimeout(this.worldsTimer);
    this.worldsTimer = undefined;
  }

  /**
   * A row changed outside the event stream (the conversation beside the list marked its chat read): reloads after
   * LIVE_DELAY_MS while following, else does nothing, so a store under test sends no request nobody asked for.
   */
  changed(): void {
    if (this.followers.length > 0) {
      this.reloadSoon();
    }
  }

  private reloadSoon(): void {
    if (this.liveTimer !== undefined) {
      return;
    }
    this.liveTimer = setTimeout(() => {
      this.liveTimer = undefined;
      void this.reload();
    }, LIVE_DELAY_MS);
  }

  /** A world or a link changed: reads the worlds again, and with a filter on the rows too, once for a burst. */
  private worldsChanged(): void {
    if (this.worldState() !== null) {
      this.reloadSoon();
    }
    if (this.worldsTimer !== undefined) {
      return;
    }
    this.worldsTimer = setTimeout(() => {
      this.worldsTimer = undefined;
      void this.loadWorlds();
    }, LIVE_DELAY_MS);
  }

  /** Switches between the active and the archived chats and reloads. */
  async showTab(tab: ConversationStatus): Promise<void> {
    this.tabState.set(tab);
    this.loadingState.set(true);
    await this.reload();
  }

  /**
   * Reads the active worlds. The chosen one takes its new name when it was renamed, and stops filtering when it is not
   * among them any more. A failure changes nothing: the list works without the worlds.
   */
  async loadWorlds(): Promise<void> {
    const ticket = ++this.latestWorlds;
    let worlds: readonly LoreBook[];
    try {
      worlds = await this.loreLinks.activeWorlds();
    } catch {
      return;
    }
    if (ticket !== this.latestWorlds) {
      return;
    }
    this.worldsState.set(worlds);
    const chosen = this.worldState();
    if (chosen === null) {
      return;
    }
    const found = worlds.find((world) => world.id === chosen.id);
    if (found === undefined) {
      await this.showWorld(null);
    } else if (found.name !== chosen.name) {
      this.keepWorld(found);
    }
  }

  /** Lists only the chats that read the world `id`, one of `worlds`, or every chat for null, and reloads. */
  async showWorld(id: string | null): Promise<void> {
    const world = this.worldsState().find((candidate) => candidate.id === id) ?? null;
    if (id !== null && world === null) {
      return;
    }
    this.keepWorld(world);
    this.loadingState.set(true);
    await this.reload();
  }

  private keepWorld(world: WorldFilter | null): void {
    const kept = world === null ? null : { id: world.id, name: world.name };
    this.worldState.set(kept);
    saveWorldFilter(kept);
  }

  /** Records the search text and reloads once typing has rested for SEARCH_DELAY_MS. */
  search(text: string): void {
    this.queryState.set(text);
    clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(() => void this.reload(), SEARCH_DELAY_MS);
  }

  async togglePin(conversation: Conversation): Promise<boolean> {
    return this.act(() => this.patch(conversation, { pinned: !conversation.pinned }));
  }

  /** Archives an active chat or brings an archived one back. */
  async toggleArchive(conversation: Conversation): Promise<boolean> {
    return this.act(() => this.patch(conversation, { archived: conversation.status !== 'archived' }));
  }

  /**
   * Deletes the chat for good (`DELETE /conversations/{id}`); nothing can restore it. With `deleteImages` the server
   * also removes the chat's pictures from the gallery and the disk. On success the row leaves the list at once, the
   * unsent text and the dismissed language kept for the chat in this browser are forgotten, `removed` tells the others,
   * the navigation's unread total is read again and so is the list. Rejects with an ApiError and changes nothing on
   * failure, for example a 409 while a reply or a picture of the chat is being made.
   */
  async remove(conversation: Conversation, deleteImages: boolean): Promise<void> {
    await firstValueFrom(this.api.delete<null>(`/conversations/${conversation.id}`, { delete_images: deleteImages }));
    this.itemsState.update((items) => items.filter((item) => item.id !== conversation.id));
    clearDraft(conversation.id);
    clearDismissedLanguage(conversation.id);
    this.removedSubject.next(conversation.id);
    this.unreadTotal.changed();
    await this.reload();
  }

  /** Returns the active characters, newest first. Rejects with an ApiError. */
  async listCharacters(): Promise<readonly Character[]> {
    const list = await firstValueFrom(this.api.get<CharacterList>('/characters'));
    return list.items;
  }

  /** Creates a character from the minimal form. Rejects with an ApiError, whose `detail` explains a refusal. */
  async createCharacter(values: NewCharacter): Promise<Character> {
    return firstValueFrom(this.api.post<Character>('/characters', values));
  }

  /**
   * Starts a chat, switches to the active tab, and drops a world filter that would hide the new chat, so the new row is
   * visible. The navigation's unread total is read again. A character may have any number of chats. Rejects with an
   * ApiError, and then no chat was made.
   */
  async startChat(chat: NewChat): Promise<Conversation> {
    const [characterId, ...otherIds] = chat.characterIds;
    const created = await firstValueFrom(
      this.api.post<Conversation>('/conversations', {
        character_id: characterId,
        other_character_ids: otherIds,
        language: chat.language ?? null,
        scenario_id: chat.scenarioId ?? null,
        world_ids: chat.worldIds ?? [],
        persona_id: chat.personaId ?? null,
        persona_note: chat.personaNote?.trim() || null,
        shares_memory: chat.sharesMemory ?? false,
      }),
    );
    // Its opening message is unread. Counted at once, it is no news later on (`ArrivalCue`).
    this.unreadTotal.changed();
    this.queryState.set('');
    await this.showStarted(created.id);
    return created;
  }

  /**
   * A chat was started from a character, not here: the navigation's unread total is read again, as after `startChat`.
   * The list is read when it is shown, so it is asked now only while a world filters it and may hide the new chat.
   */
  async startedElsewhere(id: string): Promise<void> {
    this.unreadTotal.changed();
    if (this.worldState() !== null) {
      await this.showStarted(id);
    }
  }

  /**
   * Shows the active tab and drops the world filter when the chat `id` is not among the rows it leaves. A list that
   * could not be read says nothing about the chat, and a filter that the user changed meanwhile is a new choice: both
   * stay as they are.
   */
  private async showStarted(id: string): Promise<void> {
    const world = this.worldState();
    this.tabState.set('active');
    this.loadingState.set(true);
    const rows = await this.read();
    if (world !== null && this.worldState()?.id === world.id && rows !== null && !rows.some((row) => row.id === id)) {
      await this.showWorld(null);
    }
  }

  private patch(conversation: Conversation, changes: Record<string, boolean>): Promise<Conversation> {
    return firstValueFrom(this.api.patch<Conversation>(`/conversations/${conversation.id}`, changes));
  }

  private async act(work: () => Promise<unknown>): Promise<boolean> {
    this.actionErrorState.set(null);
    try {
      await work();
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      return false;
    }
    // Archiving a chat or bringing it back moves its unread replies in or out of the navigation's total.
    this.unreadTotal.changed();
    await this.reload();
    return true;
  }
}
