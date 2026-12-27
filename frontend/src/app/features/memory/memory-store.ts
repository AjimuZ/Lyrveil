// Memory Studio state: the memories of one character with their filters, the actions on a memory, the contradictions to
// settle, the proposals for the card, and the events, relationship and summaries of the chosen conversation.
import { Injectable, computed, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiClient, ApiQuery } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { Conversation, ConversationList } from '../chats/chats.model';
import { AppSettings } from '../settings/app-settings.model';
import {
  AppliedProposal,
  DiagnosticReply,
  Diagnostics,
  Episode,
  MemoryChange,
  MemoryDetail,
  MemoryDoubt,
  MemoryItem,
  MemoryKind,
  MemoryPage,
  MemoryProvenance,
  MemoryRevision,
  MemoryStatus,
  NewMemory,
  ProposalChange,
  ProposalList,
  Relationship,
  StateChange,
  Summary,
} from './memory.model';

/** How long typing in the search box rests before the lists are requested again. */
export const MEMORY_SEARCH_DELAY_MS = 250;

/** `in_use` is what prompts use (active and uncertain); `all` asks for every status. */
export type StatusFilter = 'in_use' | 'all' | MemoryStatus;
export type LockFilter = 'all' | 'locked' | 'unlocked';

export interface MemoryFilters {
  readonly status: StatusFilter;
  readonly kind: MemoryKind | 'all';
  readonly provenance: MemoryProvenance | 'all';
  readonly lock: LockFilter;
}

export const DEFAULT_FILTERS: MemoryFilters = { status: 'in_use', kind: 'all', provenance: 'all', lock: 'all' };

/** The history and sources of one memory that the user opened. */
export interface OpenedMemory {
  readonly detail: MemoryDetail;
  readonly revisions: readonly MemoryRevision[];
}

/** One loadable part of the screen: its rows, whether the first answer is awaited, and the last failure. */
interface Part<T> {
  readonly data: T;
  readonly loading: boolean;
  readonly error: ApiError | null;
}

function part<T>(data: T, loading = false): Part<T> {
  return { data, loading, error: null };
}

const NO_PROPOSALS: ProposalList = { items: [], fields: [] };

/**
 * Holds what the Memory Studio shows. Reads are `Readonly` signals; every action calls the REST API and then reads
 * the list again, because the server is the source of truth (docs/frontend.md, State). A read that a newer one
 * overtook is dropped. A failed read keeps the previous rows and sets the part's `error`; a failed action sets
 * `actionError` and changes nothing on the server.
 */
@Injectable({ providedIn: 'root' })
export class MemoryStudioStore {
  private readonly api = inject(ApiClient);
  private tickets = {
    memories: 0,
    conflicts: 0,
    proposals: 0,
    episodes: 0,
    relationship: 0,
    summaries: 0,
    replies: 0,
    diagnostics: 0,
  };
  private searchTimer: ReturnType<typeof setTimeout> | undefined;

  private readonly characterState = signal<string | null>(null);
  private readonly conversationState = signal<string | null>(null);
  private readonly conversationsState = signal<readonly Conversation[]>([]);
  private readonly onlyState = signal<string | null>(null);
  private readonly filtersState = signal<MemoryFilters>(DEFAULT_FILTERS);
  private readonly queryState = signal('');
  private readonly cursorState = signal<string | null>(null);
  private readonly memoriesState = signal<Part<readonly MemoryItem[]>>(part([], true));
  private readonly conflictsState = signal<Part<readonly MemoryDoubt[]>>(part([], true));
  private readonly proposalsState = signal<Part<ProposalList>>(part(NO_PROPOSALS, true));
  private readonly episodesState = signal<Part<readonly Episode[]>>(part([], true));
  private readonly relationshipState = signal<Part<Relationship | null>>(part(null, true));
  private readonly historyState = signal<readonly StateChange[]>([]);
  private readonly summariesState = signal<Part<readonly Summary[]>>(part([], true));
  private readonly openedState = signal<Readonly<Record<string, OpenedMemory>>>({});
  private readonly actionErrorState = signal<ApiError | null>(null);
  private readonly diagnosticModeState = signal(false);
  private readonly repliesState = signal<Part<readonly DiagnosticReply[]>>(part([]));
  private readonly replyState = signal<string | null>(null);
  private readonly diagnosticsState = signal<Part<Diagnostics | null>>(part(null));

  /** The character being shown, or null before `open`. */
  readonly characterId = this.characterState.asReadonly();
  /** The chosen conversation, or null for all of the character's. */
  readonly conversationId = this.conversationState.asReadonly();
  readonly conversations = this.conversationsState.asReadonly();
  /** The one memory the list is limited to, whatever the filters say, or null. */
  readonly only = this.onlyState.asReadonly();
  readonly filters = this.filtersState.asReadonly();
  readonly query = this.queryState.asReadonly();
  /** True while a next page of memories exists. */
  readonly hasMore = computed(() => this.cursorState() !== null);
  readonly memories = this.memoriesState.asReadonly();
  /** The contradictions the user can settle, of the character or of the chosen conversation. */
  readonly conflicts = this.conflictsState.asReadonly();
  /** The proposals for the card that wait for the user, of the character or of the chosen conversation. */
  readonly proposals = this.proposalsState.asReadonly();
  readonly episodes = this.episodesState.asReadonly();
  readonly relationship = this.relationshipState.asReadonly();
  readonly history = this.historyState.asReadonly();
  readonly summaries = this.summariesState.asReadonly();
  /** The memories whose sources and history are open, by id. */
  readonly opened = this.openedState.asReadonly();
  readonly actionError = this.actionErrorState.asReadonly();
  /** True while `app.diagnostic_mode` is on; the Diagnostica tab is drawn only then. Off until the setting is read. */
  readonly diagnosticMode = this.diagnosticModeState.asReadonly();
  /** The chosen conversation's replies that have a stored prompt assembly, newest first. */
  readonly replies = this.repliesState.asReadonly();
  /** The reply whose assembly is shown, or null. */
  readonly reply = this.replyState.asReadonly();
  readonly diagnostics = this.diagnosticsState.asReadonly();

  /**
   * Starts the screen for a character: forgets the previous character's rows, reads the character's active
   * conversations and the first page of memories. `conversationId` (from the link of a chat) chooses a conversation.
   * `memoryId` (from **Perché questa risposta**) limits the list to that memory, also one no prompt uses any more, until
   * a filter, a search, a new memory, another conversation or `showAll` ends it.
   */
  async open(characterId: string, conversationId: string | null, memoryId: string | null = null): Promise<void> {
    clearTimeout(this.searchTimer);
    this.characterState.set(characterId);
    this.conversationState.set(conversationId);
    this.onlyState.set(memoryId);
    this.filtersState.set(DEFAULT_FILTERS);
    this.queryState.set('');
    this.openedState.set({});
    this.actionErrorState.set(null);
    this.memoriesState.set(part([], true));
    this.resetTabs();
    void this.loadConversations(characterId);
    void this.loadDiagnosticMode(characterId);
    await this.reloadMemories();
  }

  /** Chooses a conversation (null: all) and reads again what depends on it. */
  async selectConversation(conversationId: string | null): Promise<void> {
    this.conversationState.set(conversationId);
    this.onlyState.set(null);
    this.actionErrorState.set(null);
    this.resetTabs();
    await this.reloadMemories();
  }

  /**
   * Reads the replies of the chosen conversation that have a stored prompt assembly. Does nothing without a
   * conversation. A refusal (the mode was turned off meanwhile) is kept as the part's `error`.
   */
  async loadReplies(): Promise<void> {
    const conversationId = this.conversationState();
    if (conversationId === null) {
      return;
    }
    const ticket = ++this.tickets.replies;
    this.repliesState.update((current) => ({ ...current, loading: true }));
    try {
      const list = await firstValueFrom(
        this.api.get<{ items: readonly DiagnosticReply[] }>(`/conversations/${conversationId}/diagnostics`),
      );
      if (ticket === this.tickets.replies) {
        this.repliesState.set(part(list.items));
      }
    } catch (failure) {
      if (ticket === this.tickets.replies) {
        this.repliesState.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  /** Chooses the reply to inspect (null: none) and reads its stored assembly. */
  async selectReply(messageId: string | null): Promise<void> {
    this.replyState.set(messageId);
    const ticket = ++this.tickets.diagnostics;
    if (messageId === null) {
      this.diagnosticsState.set(part(null));
      return;
    }
    this.diagnosticsState.set(part(null, true));
    try {
      const assembly = await firstValueFrom(this.api.get<Diagnostics>(`/messages/${messageId}/diagnostics`));
      if (ticket === this.tickets.diagnostics) {
        this.diagnosticsState.set(part(assembly));
      }
    } catch (failure) {
      if (ticket === this.tickets.diagnostics) {
        this.diagnosticsState.set({ data: null, loading: false, error: toApiError(failure) });
      }
    }
  }

  async setFilters(filters: Partial<MemoryFilters>): Promise<void> {
    this.filtersState.update((current) => ({ ...current, ...filters }));
    await this.showAll();
  }

  /** Lists the memories the filters allow again, after `open` limited the list to one. */
  async showAll(): Promise<void> {
    this.onlyState.set(null);
    await this.reloadMemories();
  }

  /** Records the search text and reads the memories and episodes once typing has rested. */
  search(text: string): void {
    this.queryState.set(text);
    this.onlyState.set(null);
    clearTimeout(this.searchTimer);
    this.searchTimer = setTimeout(() => {
      void this.reloadMemories();
      void this.loadEpisodes();
    }, MEMORY_SEARCH_DELAY_MS);
  }

  async reloadMemories(): Promise<void> {
    const characterId = this.characterState();
    if (characterId === null) {
      return;
    }
    const ticket = ++this.tickets.memories;
    this.memoriesState.update((current) => ({ ...current, loading: true }));
    try {
      const only = this.onlyState();
      const page =
        only === null
          ? await firstValueFrom(this.api.get<MemoryPage>('/memories', this.memoryQuery(characterId, null)))
          : await this.pageOf(only);
      if (ticket === this.tickets.memories) {
        this.memoriesState.set(part(page.items));
        this.cursorState.set(page.next_cursor);
      }
    } catch (failure) {
      if (ticket === this.tickets.memories) {
        this.memoriesState.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  /** Appends the next page of memories, if there is one. */
  async loadMore(): Promise<void> {
    const characterId = this.characterState();
    const cursor = this.cursorState();
    if (characterId === null || cursor === null) {
      return;
    }
    const ticket = ++this.tickets.memories;
    try {
      const page = await firstValueFrom(this.api.get<MemoryPage>('/memories', this.memoryQuery(characterId, cursor)));
      if (ticket === this.tickets.memories) {
        this.memoriesState.update((current) => part([...current.data, ...page.items]));
        this.cursorState.set(page.next_cursor);
      }
    } catch (failure) {
      if (ticket === this.tickets.memories) {
        this.memoriesState.update((current) => ({ ...current, error: toApiError(failure) }));
      }
    }
  }

  async loadConflicts(): Promise<void> {
    const characterId = this.characterState();
    if (characterId === null) {
      return;
    }
    const ticket = ++this.tickets.conflicts;
    try {
      const list = await firstValueFrom(
        this.api.get<{ items: readonly MemoryDoubt[] }>('/memories/conflicts', {
          character_id: characterId,
          conversation_id: this.conversationState(),
        }),
      );
      if (ticket === this.tickets.conflicts) {
        this.conflictsState.set(part(list.items));
      }
    } catch (failure) {
      if (ticket === this.tickets.conflicts) {
        this.conflictsState.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  async loadProposals(): Promise<void> {
    const characterId = this.characterState();
    if (characterId === null) {
      return;
    }
    const ticket = ++this.tickets.proposals;
    try {
      const list = await firstValueFrom(
        this.api.get<ProposalList>('/memories/proposals', {
          character_id: characterId,
          conversation_id: this.conversationState(),
        }),
      );
      if (ticket === this.tickets.proposals) {
        this.proposalsState.set(part(list));
      }
    } catch (failure) {
      if (ticket === this.tickets.proposals) {
        this.proposalsState.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  async loadEpisodes(): Promise<void> {
    const characterId = this.characterState();
    if (characterId === null) {
      return;
    }
    const ticket = ++this.tickets.episodes;
    try {
      const list = await firstValueFrom(
        this.api.get<{ items: readonly Episode[] }>('/episodes', {
          character_id: characterId,
          conversation_id: this.conversationState(),
          q: this.queryState().trim() || null,
        }),
      );
      if (ticket === this.tickets.episodes) {
        this.episodesState.set(part(list.items));
      }
    } catch (failure) {
      if (ticket === this.tickets.episodes) {
        this.episodesState.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  /**
   * Reads the relationship state of the character in the chosen conversation, and its change log; does nothing without
   * one. In a group each character has its own.
   */
  async loadRelationship(): Promise<void> {
    const conversationId = this.conversationState();
    const member = { character_id: this.characterState() };
    if (conversationId === null) {
      return;
    }
    const ticket = ++this.tickets.relationship;
    try {
      const [state, history] = await Promise.all([
        firstValueFrom(this.api.get<Relationship>(`/conversations/${conversationId}/relationship`, member)),
        firstValueFrom(
          this.api.get<{ items: readonly StateChange[] }>(`/conversations/${conversationId}/relationship/history`, member),
        ),
      ]);
      if (ticket === this.tickets.relationship) {
        this.relationshipState.set(part(state));
        this.historyState.set(history.items);
      }
    } catch (failure) {
      if (ticket === this.tickets.relationship) {
        this.relationshipState.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  /** Reads the summary checkpoints of the chosen conversation; does nothing without one. */
  async loadSummaries(): Promise<void> {
    const conversationId = this.conversationState();
    if (conversationId === null) {
      return;
    }
    const ticket = ++this.tickets.summaries;
    try {
      const list = await firstValueFrom(
        this.api.get<{ items: readonly Summary[] }>(`/conversations/${conversationId}/summaries`),
      );
      if (ticket === this.tickets.summaries) {
        this.summariesState.set(part(list.items));
      }
    } catch (failure) {
      if (ticket === this.tickets.summaries) {
        this.summariesState.update((current) => ({ ...current, loading: false, error: toApiError(failure) }));
      }
    }
  }

  /** Opens the sources, conflict group and history of a memory. */
  async openDetails(id: string): Promise<void> {
    this.actionErrorState.set(null);
    try {
      const [detail, revisions] = await Promise.all([
        firstValueFrom(this.api.get<MemoryDetail>(`/memories/${id}`)),
        firstValueFrom(this.api.get<{ items: readonly MemoryRevision[] }>(`/memories/${id}/revisions`)),
      ]);
      this.openedState.update((current) => ({ ...current, [id]: { detail, revisions: revisions.items } }));
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
    }
  }

  closeDetails(id: string): void {
    this.openedState.update((current) => Object.fromEntries(Object.entries(current).filter(([key]) => key !== id)));
  }

  /**
   * Adds a memory the user wrote to the chosen conversation, for this character alone in a group, then reads the
   * memories again, all of them: a list limited to one memory would hide the new one. Returns whether the server
   * accepted it; its reason is in `actionError`. Without a chosen conversation it asks nothing and returns false.
   */
  async create(memory: NewMemory): Promise<boolean> {
    const conversationId = this.conversationState();
    if (conversationId === null) {
      return false;
    }
    this.actionErrorState.set(null);
    try {
      const place = { conversation_id: conversationId, character_id: this.characterState() };
      await firstValueFrom(this.api.post<MemoryDetail>('/memories', { ...place, ...memory }));
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      return false;
    }
    await this.showAll();
    return true;
  }

  /** Corrects the text or the importance. Returns whether the server accepted it; its reason is in `actionError`. */
  async edit(memory: MemoryItem, change: MemoryChange): Promise<boolean> {
    return this.act(memory.id, () => firstValueFrom(this.api.patch<MemoryDetail>(`/memories/${memory.id}`, change)));
  }

  async setLocked(memory: MemoryItem, locked: boolean): Promise<boolean> {
    const action = locked ? 'lock' : 'unlock';
    return this.act(memory.id, () => firstValueFrom(this.api.post<MemoryDetail>(`/memories/${memory.id}/${action}`)));
  }

  async confirm(memory: MemoryItem): Promise<boolean> {
    return this.act(memory.id, () => firstValueFrom(this.api.post<MemoryDetail>(`/memories/${memory.id}/confirm`)));
  }

  /**
   * Settles a contradiction: the memories whose ids are in `keep` are true, its other ones are not. Then reads the
   * contradictions and the memories again. The server refuses the choice when the contradiction no longer holds exactly
   * the memories the user saw; the contradictions are read again then too, so that the user can look and choose again.
   */
  async resolve(doubt: MemoryDoubt, keep: readonly string[]): Promise<boolean> {
    const ids = doubt.memories.map((memory) => memory.id);
    const refute = ids.filter((id) => !keep.includes(id));
    this.actionErrorState.set(null);
    try {
      await firstValueFrom(this.api.post<null>(`/memories/${String(ids[0])}/resolve`, { keep, refute }));
    } catch (failure) {
      const error = toApiError(failure);
      this.actionErrorState.set(error);
      if (error.code === 'NOT_FOUND' || error.code === 'CONFLICT') {
        await this.loadConflicts();
      }
      return false;
    }
    ids.forEach((id) => this.closeDetails(id));
    await Promise.all([this.loadConflicts(), this.reloadMemories()]);
    return true;
  }

  /**
   * Writes what the user confirmed in one field of the card, which closes the proposal, then reads the proposals and
   * the memories again. Returns the card's version, or null when the server refused; its reason is in `actionError`.
   * When the proposal is closed or the card changed meanwhile, the proposals are read again with the card as it is.
   */
  async applyProposal(memory: MemoryItem, change: ProposalChange): Promise<AppliedProposal | null> {
    this.actionErrorState.set(null);
    let applied: AppliedProposal;
    try {
      applied = await firstValueFrom(
        this.api.post<AppliedProposal>(`/memories/${memory.id}/apply-to-profile`, change),
      );
    } catch (failure) {
      const error = toApiError(failure);
      this.actionErrorState.set(error);
      if (error.code === 'NOT_FOUND' || error.code === 'CONFLICT') {
        await this.loadProposals();
      }
      return null;
    }
    this.closeDetails(memory.id);
    await Promise.all([this.loadProposals(), this.reloadMemories()]);
    return applied;
  }

  /** Refuses a proposal, which deletes its memory, then reads the proposals again unless the server refused. */
  async ignoreProposal(memory: MemoryItem): Promise<boolean> {
    const removed = await this.remove(memory);
    if (removed || this.actionErrorState()?.code === 'NOT_FOUND') {
      await this.loadProposals();
    }
    return removed;
  }

  /** Deletes the memory; the server keeps only hashes, so the same message cannot bring it back. */
  async remove(memory: MemoryItem): Promise<boolean> {
    this.actionErrorState.set(null);
    try {
      await firstValueFrom(this.api.delete<null>(`/memories/${memory.id}`));
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      return false;
    }
    this.closeDetails(memory.id);
    // Nothing is left of a list limited to the memory just deleted.
    await (this.onlyState() === memory.id ? this.showAll() : this.reloadMemories());
    return true;
  }

  clearActionError(): void {
    this.actionErrorState.set(null);
  }

  /** Reads one memory as a page of its own. */
  private async pageOf(id: string): Promise<MemoryPage> {
    const memory = await firstValueFrom(this.api.get<MemoryDetail>(`/memories/${encodeURIComponent(id)}`));
    return { items: [{ ...memory, source_count: memory.sources.length }], next_cursor: null };
  }

  private memoryQuery(characterId: string, cursor: string | null): ApiQuery {
    const filters = this.filtersState();
    const statuses: readonly string[] =
      filters.status === 'all' ? [] : filters.status === 'in_use' ? ['active', 'uncertain'] : [filters.status];
    return {
      character_id: characterId,
      conversation_id: this.conversationState(),
      kind: filters.kind === 'all' ? null : filters.kind,
      provenance: filters.provenance === 'all' ? null : filters.provenance,
      status: statuses,
      locked: filters.lock === 'all' ? null : filters.lock === 'locked',
      q: this.queryState().trim() || null,
      cursor,
    };
  }

  /** Forgets the rows of every tab but the memories, and drops the reads of them that have not answered yet. */
  private resetTabs(): void {
    this.tickets.conflicts++;
    this.tickets.proposals++;
    this.tickets.episodes++;
    this.tickets.relationship++;
    this.tickets.summaries++;
    this.tickets.replies++;
    this.tickets.diagnostics++;
    this.conflictsState.set(part([], true));
    this.proposalsState.set(part(NO_PROPOSALS, true));
    this.episodesState.set(part([], true));
    this.relationshipState.set(part(null, true));
    this.historyState.set([]);
    this.summariesState.set(part([], true));
    this.repliesState.set(part([]));
    this.replyState.set(null);
    this.diagnosticsState.set(part(null));
  }

  /** Reads `app.diagnostic_mode`. A failed read leaves the mode off, which is also its documented default. */
  private async loadDiagnosticMode(characterId: string): Promise<void> {
    let on: boolean;
    try {
      on = (await firstValueFrom(this.api.get<AppSettings>('/settings')))['app.diagnostic_mode'];
    } catch {
      on = false;
    }
    if (this.characterState() === characterId) {
      this.diagnosticModeState.set(on);
    }
  }

  /** Reads the chats of the character, also the groups that it has left: it still has its memories of them. */
  private async loadConversations(characterId: string): Promise<void> {
    try {
      const query = { character_id: characterId, include_past: true };
      const list = await firstValueFrom(this.api.get<ConversationList>('/conversations', query));
      if (this.characterState() === characterId) {
        this.conversationsState.set(list.items);
      }
    } catch {
      if (this.characterState() === characterId) {
        this.conversationsState.set([]);
      }
    }
  }

  /** Runs a change of one memory, then reads the list again and refreshes the memory if it is open. */
  private async act(id: string, work: () => Promise<unknown>): Promise<boolean> {
    this.actionErrorState.set(null);
    try {
      await work();
    } catch (failure) {
      this.actionErrorState.set(toApiError(failure));
      return false;
    }
    await this.reloadMemories();
    if (id in this.openedState()) {
      await this.openDetails(id);
    }
    return true;
  }
}
