// Screen 5 of docs/frontend.md: the Memory Studio. It draws the Ricordi, Conflitti, Eventi, Rapporto, Riassunti and
// Proposte tabs, and Diagnostica only while diagnostic mode is on.
import { NgTemplateOutlet } from '@angular/common';
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { ApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { ObIcon } from '../../shared/ui/icon';
import { Conversation, memberOf } from '../chats/chats.model';
import {
  DiagnosticGeneration,
  DiagnosticLore,
  EpisodeLink,
  MAX_MEMORY_CHARS,
  MEMORY_KINDS,
  MEMORY_PROVENANCES,
  MemoryDoubt,
  MemoryItem,
  MemoryKind,
  MemoryProvenance,
  MemoryRevision,
  MemoryStatus,
  PROMPT_BLOCKS,
  PROMPT_BUDGETS,
  PromptBlock,
  PromptBudget,
  Proposal,
  ProposalChange,
  RELATIONSHIP_DIMENSIONS,
  RelationshipDimension,
  SCORE_PARTS,
  ScorePart,
  SummaryContent,
} from './memory.model';
import { LockFilter, MemoryFilters, MemoryStudioStore, StatusFilter } from './memory-store';
import { ProposalForm } from './proposal-form';

type TabId = 'memories' | 'conflicts' | 'events' | 'relationship' | 'summaries' | 'proposals' | 'diagnostics';

interface Tab {
  readonly id: TabId;
  readonly label: TextKey;
}

const TABS: readonly Tab[] = [
  { id: 'memories', label: 'memory.tab.memories' },
  { id: 'conflicts', label: 'memory.tab.conflicts' },
  { id: 'events', label: 'memory.tab.events' },
  { id: 'relationship', label: 'memory.tab.relationship' },
  { id: 'summaries', label: 'memory.tab.summaries' },
  { id: 'proposals', label: 'memory.tab.proposals' },
];

/** What `editing` holds while the user writes a new memory, and the end of the ids of its fields; no memory has it. */
const NEW_MEMORY = 'new';

/** Drawn after the others, and only while diagnostic mode is on. */
const DIAGNOSTICS_TAB: Tab = { id: 'diagnostics', label: 'memory.tab.diagnostics' };

const BLOCK_LABEL: Readonly<Record<PromptBlock, TextKey>> = {
  global: 'memory.diag.block.global',
  identity: 'memory.diag.block.identity',
  communication: 'memory.diag.block.communication',
  persona: 'memory.diag.block.persona',
  lore_constant: 'memory.diag.block.lore_constant',
  scenario: 'memory.diag.block.scenario',
  summary: 'memory.diag.block.summary',
  profile: 'memory.diag.block.profile',
  history: 'memory.diag.block.history',
  state: 'memory.diag.block.state',
  memories: 'memory.diag.block.memories',
  lore_activated: 'memory.diag.block.lore_activated',
  anchor: 'memory.diag.block.anchor',
  current: 'memory.diag.block.current',
};

const LORE_STATUS_LABEL: Readonly<Record<DiagnosticLore['status'], TextKey>> = {
  kept: 'memory.diag.lore.kept',
  cut: 'memory.diag.lore.cut',
};

const LORE_BLOCK_LABEL: Readonly<Record<DiagnosticLore['block'], TextKey>> = {
  lore_constant: 'memory.diag.lore.block.constant',
  lore_activated: 'memory.diag.lore.block.activated',
};

const BUDGET_LABEL:Readonly<Record<PromptBudget, TextKey>> = {
  context_limit: 'memory.diag.budget.context_limit',
  reply_reserve: 'memory.diag.budget.reply_reserve',
  safety_margin: 'memory.diag.budget.safety_margin',
  available: 'memory.diag.budget.available',
  memory_target: 'memory.diag.budget.memory_target',
  summary_target: 'memory.diag.budget.summary_target',
};

const PART_LABEL: Readonly<Record<ScorePart, TextKey>> = {
  fts: 'memory.diag.part.fts',
  importance: 'memory.diag.part.importance',
  recency: 'memory.diag.part.recency',
  topic: 'memory.diag.part.topic',
  kind: 'memory.diag.part.kind',
  confidence: 'memory.diag.part.confidence',
  status_factor: 'memory.diag.part.status_factor',
  locked_bonus: 'memory.diag.part.locked_bonus',
  previous_bonus: 'memory.diag.part.previous_bonus',
};

const REDUCTION_LABEL: Readonly<Record<string, TextKey>> = {
  quotes: 'memory.diag.reduction.quotes',
  examples: 'memory.diag.reduction.examples',
  summaries: 'memory.diag.reduction.summaries',
  lore_activated: 'memory.diag.reduction.lore_activated',
  memories: 'memory.diag.reduction.memories',
  history: 'memory.diag.reduction.history',
  identity: 'memory.diag.reduction.identity',
  persona: 'memory.diag.reduction.persona',
  profile: 'memory.diag.reduction.profile',
  lore_constant: 'memory.diag.reduction.lore_constant',
  state: 'memory.diag.reduction.state',
  history_below_floor: 'memory.diag.reduction.history_below_floor',
};

const STATUS_LABEL: Readonly<Record<MemoryStatus, TextKey>> = {
  active: 'memory.status.active',
  uncertain: 'memory.status.uncertain',
  superseded: 'memory.status.superseded',
  contradicted: 'memory.status.contradicted',
  expired: 'memory.status.expired',
  invalidated: 'memory.status.invalidated',
};

const KIND_LABEL: Readonly<Record<MemoryKind, TextKey>> = {
  user_fact: 'memory.kind.user_fact',
  user_preference: 'memory.kind.user_preference',
  character_fact: 'memory.kind.character_fact',
  narrative_event: 'memory.kind.narrative_event',
  promise: 'memory.kind.promise',
  decision: 'memory.kind.decision',
  open_thread: 'memory.kind.open_thread',
  boundary: 'memory.kind.boundary',
  identity_candidate: 'memory.kind.identity_candidate',
};

const PROVENANCE_LABEL: Readonly<Record<MemoryProvenance, TextKey>> = {
  stated: 'memory.provenance.stated',
  inferred: 'memory.provenance.inferred',
  fictional: 'memory.provenance.fictional',
  user_confirmed: 'memory.provenance.user_confirmed',
};

const REASON_LABEL: Readonly<Record<string, TextKey>> = {
  edit: 'memory.reason.edit',
  importance: 'memory.reason.importance',
  confirm: 'memory.reason.confirm',
  update: 'memory.reason.update',
  correction: 'memory.reason.correction',
  contradiction: 'memory.reason.contradiction',
  subject_change: 'memory.reason.subject_change',
  subject_conflict: 'memory.reason.subject_conflict',
  inference_conflict: 'memory.reason.inference_conflict',
  expired: 'memory.reason.expired',
  repeated: 'memory.reason.repeated',
  superseded: 'memory.reason.superseded',
  source_changed: 'memory.reason.source_changed',
  invalidated: 'memory.reason.invalidated',
  replacement_invalidated: 'memory.reason.replacement_invalidated',
  conflict_cleared: 'memory.reason.conflict_cleared',
  reevaluation: 'memory.reason.reevaluation',
  resolve_kept: 'memory.reason.resolve_kept',
  resolve_refuted: 'memory.reason.resolve_refuted',
  applied_to_profile: 'memory.reason.applied_to_profile',
};

const ACTOR_LABEL: Readonly<Record<MemoryRevision['actor'], TextKey>> = {
  user: 'memory.actor.user',
  extraction: 'memory.actor.extraction',
  consistency: 'memory.actor.consistency',
};

const CHANGE_LABEL: Readonly<Record<string, TextKey>> = {
  relationship_change: 'memory.change.relationship_change',
  emotion_change: 'memory.change.emotion_change',
  thread_opened: 'memory.change.thread_opened',
  thread_closed: 'memory.change.thread_closed',
  goal_change: 'memory.change.goal_change',
  narrative_change: 'memory.change.narrative_change',
  user_correction: 'memory.change.user_correction',
};

const DIMENSION_LABEL: Readonly<Record<RelationshipDimension, TextKey>> = {
  familiarity: 'memory.dimension.familiarity',
  trust: 'memory.dimension.trust',
  confidence: 'memory.dimension.confidence',
  tension: 'memory.dimension.tension',
};

const SUMMARY_LISTS = [
  { name: 'events', label: 'memory.summary.events' },
  { name: 'decisions', label: 'memory.summary.decisions' },
  { name: 'relationship_changes', label: 'memory.summary.relationship_changes' },
  { name: 'unresolved', label: 'memory.summary.unresolved' },
  { name: 'key_facts', label: 'memory.summary.key_facts' },
] as const satisfies readonly { name: keyof SummaryContent; label: TextKey }[];

const STATUS_FILTERS: readonly { value: StatusFilter; label: TextKey }[] = [
  { value: 'in_use', label: 'memory.status.inUse' },
  { value: 'all', label: 'memory.status.all' },
  ...(['active', 'uncertain', 'superseded', 'contradicted', 'expired', 'invalidated'] as const).map((value) => ({
    value,
    label: STATUS_LABEL[value],
  })),
];

const LOCK_FILTERS: readonly { value: LockFilter; label: TextKey }[] = [
  { value: 'all', label: 'memory.lock.all' },
  { value: 'locked', label: 'memory.lock.locked' },
  { value: 'unlocked', label: 'memory.lock.unlocked' },
];

/**
 * The Memory Studio of one character (`/characters/:id/memory`, optionally `?conversation=<chat id>`, `?tab=` and
 * `?memory=<memory id>`, which shows only that memory until the user asks for all of them).
 * **Ricordi** lists the memories with search and filters; each card shows its text, origin, importance, confidence and
 * state, and can be edited, locked, confirmed or deleted, and opened to show its source messages, the memory it
 * contradicts and its history. With a conversation chosen, the user can also write a memory of it by hand. A memory in
 * an unresolved contradiction is labeled "Incerto" with a note, and leads to **Conflitti**, where the memories that
 * contradict each other stand together with their sources and the user says which are true. **Eventi**, **Rapporto** and **Riassunti** show the episodes, the relationship (in words first, numbers only
 * in an advanced section) and the summary checkpoints, each with the messages it rests on. **Proposte** lists the
 * memories that ask to change the character, each with the form that applies it to one field of the card and a button
 * that ignores it. **Diagnostica** exists only while diagnostic mode is on: for a chosen reply it shows the stored
 * prompt assembly (budgets, tokens per block, the memories with their score parts, the summaries and the full prompt
 * when it was kept). Rapporto, Riassunti and Diagnostica need one chosen conversation. The server is the source of
 * truth: every action goes through the store, which reads again.
 */
@Component({
  selector: 'lyr-memory-studio',
  imports: [NgTemplateOutlet, RouterLink, TranslatePipe, ObIcon, ProposalForm],
  templateUrl: './memory-studio-screen.html',
  styleUrl: './memory-studio-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class MemoryStudioScreen {
  protected readonly store = inject(MemoryStudioStore);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);
  private readonly injector = inject(Injector);
  private readonly destroyRef = inject(DestroyRef);

  /** The character, from the route. */
  readonly id = input.required<string>();
  /** The conversation to start with, from the `conversation` query parameter. */
  readonly conversation = input<string | undefined>();
  /**
   * The tab to start on, from the `tab` query parameter (the details' **Vedi tutti** links): `memories`, `conflicts`,
   * `events`, `relationship`, `summaries` or `proposals`. Any other value, Diagnostica included, starts on Ricordi.
   */
  readonly tab = input<string | undefined>();
  /** The one memory to show in Ricordi, from the `memory` query parameter (**Perché questa risposta** in a chat). */
  readonly memory = input<string | undefined>();

  protected readonly tabs = computed(() => (this.store.diagnosticMode() ? [...TABS, DIAGNOSTICS_TAB] : TABS));
  protected readonly blocks = PROMPT_BLOCKS;
  protected readonly budgets = PROMPT_BUDGETS;
  protected readonly scoreParts = SCORE_PARTS;
  protected readonly statusFilters = STATUS_FILTERS;
  protected readonly lockFilters = LOCK_FILTERS;
  protected readonly kinds = MEMORY_KINDS.map((value) => ({ value, label: KIND_LABEL[value] }));
  /** The kinds a user can write: a proposal for the profile only comes from a chat. */
  protected readonly manualKinds = this.kinds.filter((option) => option.value !== 'identity_candidate');
  protected readonly provenances = MEMORY_PROVENANCES.map((value) => ({ value, label: PROVENANCE_LABEL[value] }));
  protected readonly dimensions = RELATIONSHIP_DIMENSIONS;
  protected readonly summaryLists = SUMMARY_LISTS;
  protected readonly maxChars = MAX_MEMORY_CHARS;
  protected readonly importances = [1, 2, 3, 4, 5] as const;

  protected readonly activeTab = signal<TabId>('memories');
  /** The memory being edited, NEW_MEMORY for the one being written, or null; the draft below is of that one. */
  protected readonly editing = signal<string | null>(null);
  protected readonly newMemory = NEW_MEMORY;
  protected readonly draftContent = signal('');
  /** Only a new memory has a kind to choose. */
  protected readonly draftKind = signal<MemoryKind>('user_fact');
  protected readonly draftImportance = signal(3);
  protected readonly attempted = signal(false);
  /** Whether Ricordi says that the new memory was added: until another form, a deletion, or another tab or chat. */
  protected readonly added = signal(false);
  /** The memory whose delete waits for a confirmation, or null. */
  protected readonly confirmingDelete = signal<string | null>(null);
  /**
   * The memories ticked as true in each contradiction, by `doubtKey`: when other memories join a contradiction the
   * user is choosing in, its ticks are gone and the user looks again.
   */
  private readonly ticked = signal<Readonly<Record<string, readonly string[]>>>({});
  /** The `doubtKey` of the contradiction whose "Nessuno è vero" or "Non è vero" waits for a confirmation, or null. */
  protected readonly confirmingFalse = signal<string | null>(null);
  /** The memory of the proposal whose "Ignora" waits for a confirmation, or null. */
  protected readonly confirmingIgnore = signal<string | null>(null);
  /** The memory of the proposal the user acted on last, or null: a refusal of the server shows in its card. */
  private readonly actedOn = signal<string | null>(null);
  /** What the last applied or ignored proposal did, for the top of the tab; empty when there is nothing to say. */
  protected readonly proposalNotice = signal('');
  protected readonly busy = signal(false);

  constructor() {
    effect(() => {
      const character = this.id();
      const conversation = this.conversation() ?? null;
      const tab = TABS.find((candidate) => candidate.id === this.tab())?.id ?? 'memories';
      const memory = this.memory() ?? null;
      untracked(() => void this.start(character, conversation, tab, memory));
    });
  }

  protected async showTab(tab: TabId): Promise<void> {
    this.store.clearActionError();
    this.added.set(false);
    this.proposalNotice.set('');
    this.confirmingIgnore.set(null);
    this.activeTab.set(tab);
    await this.loadTab();
  }

  /** The title of `chat` in the choice at the top. A group that the character has left has a title without its name. */
  protected chatTitle(chat: Conversation): string {
    const gone = typeof memberOf(chat, this.id())?.left_seq === 'number';
    return gone ? this.translator.t('memory.conversation.left', { title: chat.title }) : chat.title;
  }

  protected async chooseConversation(event: Event): Promise<void> {
    const value = this.valueOf(event);
    this.added.set(false);
    this.proposalNotice.set('');
    await this.store.selectConversation(value === '' ? null : value);
    await this.loadTab();
  }

  /** **Mostra tutti i ricordi**: ends the list of one memory. The button goes with it, so the focus moves to the filters. */
  protected async showAll(): Promise<void> {
    const all = this.store.showAll();
    afterNextRender(() => document.getElementById('memory-status')?.focus(), { injector: this.injector });
    await all;
  }

  protected search(event: Event): void {
    this.store.search(this.valueOf(event));
  }

  protected async filterStatus(event: Event): Promise<void> {
    await this.store.setFilters({ status: this.valueOf(event) as StatusFilter });
  }

  protected async filterKind(event: Event): Promise<void> {
    await this.store.setFilters({ kind: this.valueOf(event) as MemoryFilters['kind'] });
  }

  protected async filterProvenance(event: Event): Promise<void> {
    await this.store.setFilters({ provenance: this.valueOf(event) as MemoryFilters['provenance'] });
  }

  protected async filterLock(event: Event): Promise<void> {
    await this.store.setFilters({ lock: this.valueOf(event) as LockFilter });
  }

  protected startEdit(memory: MemoryItem): void {
    this.startDraft(memory.id, memory.content, memory.importance);
  }

  /** Opens the form of a new memory, in the place of an edit that was open, with the focus on its text. */
  protected startAdd(): void {
    this.startDraft(NEW_MEMORY, '', 3);
    this.draftKind.set('user_fact');
    this.focusMemories(`memory-text-${NEW_MEMORY}`);
  }

  protected cancelEdit(): void {
    this.editing.set(null);
    this.store.clearActionError();
  }

  /** Closes the form of a new memory. The focus goes back to its button, or to the title while the button is off. */
  protected cancelAdd(): void {
    this.cancelEdit();
    this.focusMemories(this.store.conversationId() === null ? 'memories-title' : 'memory-add');
  }

  protected chooseKind(event: Event): void {
    this.draftKind.set(this.valueOf(event) as MemoryKind);
  }

  /**
   * Adds the memory the user wrote to the chosen conversation. The pressed button is disabled meanwhile, so the focus
   * moves: to the button that opens the form once the memory is saved, to the text when it is not valid or the server
   * refused it.
   */
  protected async saveNew(event: Event): Promise<void> {
    event.preventDefault();
    this.attempted.set(true);
    if (this.busy() || this.store.conversationId() === null) {
      return;
    }
    const memory = {
      content: this.draftContent().trim(),
      kind: this.draftKind(),
      importance: this.draftImportance(),
    };
    if (!this.draftValid() || !(await this.run(() => this.store.create(memory)))) {
      this.focusMemories(`memory-text-${NEW_MEMORY}`);
      return;
    }
    this.editing.set(null);
    this.added.set(true);
    this.announcer.announce(this.translator.t('memory.add.saved'));
    this.focusMemories('memory-add');
  }

  protected draftValid(): boolean {
    const length = this.draftContent().trim().length;
    return length >= 1 && length <= MAX_MEMORY_CHARS;
  }

  protected async saveEdit(memory: MemoryItem, event: Event): Promise<void> {
    event.preventDefault();
    this.attempted.set(true);
    if (!this.draftValid() || this.busy()) {
      return;
    }
    const saved = await this.run(() =>
      this.store.edit(memory, { content: this.draftContent().trim(), importance: this.draftImportance() }),
    );
    if (saved) {
      this.editing.set(null);
    }
  }

  protected async toggleLock(memory: MemoryItem): Promise<void> {
    await this.run(() => this.store.setLocked(memory, !memory.locked));
  }

  protected async confirm(memory: MemoryItem): Promise<void> {
    await this.run(() => this.store.confirm(memory));
  }

  protected async confirmRemove(memory: MemoryItem): Promise<void> {
    this.confirmingDelete.set(null);
    this.added.set(false);
    await this.run(() => this.store.remove(memory));
  }

  protected async toggleDetails(memory: MemoryItem): Promise<void> {
    if (memory.id in this.store.opened()) {
      this.store.closeDetails(memory.id);
    } else {
      await this.store.openDetails(memory.id);
    }
  }

  /**
   * Whether a memory can still be confirmed: active and not yet confirmed. An uncertain one is settled in Conflitti, and
   * a proposal for the profile in Proposte.
   */
  protected canConfirm(memory: MemoryItem): boolean {
    return memory.provenance !== 'user_confirmed' && memory.status === 'active' && memory.kind !== 'identity_candidate';
  }

  /** Whether the memory is in the Conflitti tab: every uncertain one is, except a proposal for the profile. */
  protected isInDoubt(memory: MemoryItem): boolean {
    return memory.status === 'uncertain' && memory.kind !== 'identity_candidate';
  }

  /** Whether the memory is in the Proposte tab: a proposal for the profile that waits for the user. */
  protected isOpenProposal(memory: MemoryItem): boolean {
    return memory.kind === 'identity_candidate' && (memory.status === 'active' || memory.status === 'uncertain');
  }

  /** Shows the Conflitti tab with the focus on the memory, among the ones it contradicts. */
  protected async openConflict(memory: MemoryItem): Promise<void> {
    await this.showTab('conflicts');
    this.focusConflict(memory.id);
  }

  /** Shows the Proposte tab with the focus on the memory's card. */
  protected async openProposal(memory: MemoryItem): Promise<void> {
    await this.showTab('proposals');
    this.focusProposal(memory.id);
  }

  /** The refusal to show in the card of a proposal, or at the top of the tab for null, when its card is gone. */
  protected proposalFailure(memoryId: string | null): ApiError | null {
    const acted = this.actedOn();
    const shown = this.store.proposals().data.items.some((item) => item.memory.id === acted);
    return (shown ? acted : null) === memoryId ? this.store.actionError() : null;
  }

  /**
   * Applies a proposal to the card. As in `settle`, the pressed button is disabled meanwhile, so the focus moves: to the
   * tab's title once the proposal is closed, to its card when the server refused.
   */
  protected async applyProposal(proposal: Proposal, change: ProposalChange): Promise<void> {
    const { memory } = proposal;
    this.startProposal(memory.id);
    const applied = await this.run(() => this.store.applyProposal(memory, change));
    if (applied !== null) {
      this.reportProposal(
        applied.changed
          ? this.translator.t('memory.proposals.saved', { version: applied.version_no })
          : this.translator.t('memory.proposals.same'),
      );
    }
    this.focusProposal(applied === null ? memory.id : null);
  }

  /** Refuses a proposal, which is deleted. The focus moves as in `applyProposal`. */
  protected async ignoreProposal(proposal: Proposal): Promise<void> {
    const { memory } = proposal;
    this.startProposal(memory.id);
    const ignored = await this.run(() => this.store.ignoreProposal(memory));
    if (ignored) {
      this.reportProposal(this.translator.t('memory.proposals.ignored'));
    }
    this.focusProposal(ignored ? null : memory.id);
  }

  /** What tells a contradiction from another, and from itself with other memories. */
  protected doubtKey(doubt: MemoryDoubt): string {
    return doubt.memories.map((memory) => memory.id).join(' ');
  }

  /** The ids of the contradiction's memories that the user ticked as true. */
  protected tickedIn(doubt: MemoryDoubt): readonly string[] {
    return this.ticked()[this.doubtKey(doubt)] ?? [];
  }

  protected tick(doubt: MemoryDoubt, memory: MemoryItem, event: Event): void {
    const others = this.tickedIn(doubt).filter((id) => id !== memory.id);
    const ids = (event.target as HTMLInputElement).checked ? [...others, memory.id] : others;
    this.ticked.update((ticked) => ({ ...ticked, [this.doubtKey(doubt)]: ids }));
  }

  /**
   * Settles a contradiction: its memories in `keep` are true, the others, or all of them, are not. The pressed button is
   * disabled meanwhile and can go with its card, so the focus moves in both cases: to the tab's title once the choice is
   * saved, to the contradiction as it is now when the server refused it.
   */
  protected async settle(doubt: MemoryDoubt, keep: readonly string[]): Promise<void> {
    this.confirmingFalse.set(null);
    const saved = await this.run(() => this.store.resolve(doubt, keep));
    if (saved) {
      this.announcer.announce(this.translator.t('memory.conflicts.saved'));
    }
    this.focusConflict(saved ? null : (doubt.memories[0]?.id ?? null));
  }

  protected statusLabel(status: MemoryStatus): TextKey {
    return STATUS_LABEL[status];
  }

  /** Whether the memory is a proposal that the user applied to the profile, the only way one gets `superseded`. */
  protected isApplied(memory: MemoryItem): boolean {
    return memory.kind === 'identity_candidate' && memory.status === 'superseded';
  }

  protected stateLabel(memory: MemoryItem): TextKey {
    return this.isApplied(memory) ? 'memory.reason.applied_to_profile' : STATUS_LABEL[memory.status];
  }

  protected kindLabel(kind: MemoryKind): TextKey {
    return KIND_LABEL[kind];
  }

  /** The label of a kind the server named as plain text, or null for one this screen does not know. */
  protected kindName(kind: string): TextKey | null {
    return (KIND_LABEL as Readonly<Record<string, TextKey>>)[kind] ?? null;
  }

  protected provenanceLabel(provenance: MemoryProvenance): TextKey {
    return PROVENANCE_LABEL[provenance];
  }

  protected sourcesText(count: number): string {
    return this.translator.plural('memory.sources.count', count);
  }

  protected reasonLabel(reason: string): TextKey | null {
    return REASON_LABEL[reason] ?? null;
  }

  protected actorLabel(actor: MemoryRevision['actor']): TextKey {
    return ACTOR_LABEL[actor];
  }

  protected changeLabel(kind: string): TextKey | null {
    return CHANGE_LABEL[kind] ?? null;
  }

  protected dimensionLabel(dimension: RelationshipDimension | null): TextKey | null {
    return dimension === null ? null : DIMENSION_LABEL[dimension];
  }

  protected dimensionName(dimension: RelationshipDimension): TextKey {
    return DIMENSION_LABEL[dimension];
  }

  /** The catalog key and placeholders of the sentence for a link between two episodes. */
  protected linkLabel(link: EpisodeLink): TextKey {
    if (link.relation === 'related') {
      return 'memory.link.related';
    }
    return `memory.link.${link.relation}.${link.direction}`;
  }

  protected blockLabel(block: PromptBlock): TextKey {
    return BLOCK_LABEL[block];
  }

  protected loreStatusName(status: DiagnosticLore['status']): TextKey {
    return LORE_STATUS_LABEL[status];
  }

  protected loreBlockName(block: DiagnosticLore['block']): TextKey {
    return LORE_BLOCK_LABEL[block];
  }

  protected budgetLabel(budget: PromptBudget): TextKey {
    return BUDGET_LABEL[budget];
  }

  protected partLabel(part: ScorePart): TextKey {
    return PART_LABEL[part];
  }

  protected reductionLabel(name: string): TextKey | null {
    return REDUCTION_LABEL[name] ?? null;
  }

  /**
   * The rows that tell how a reply was made, in the order they are drawn. What the runtime did not count, and the speed
   * that needs it, are left out.
   */
  protected generationRows(made: DiagnosticGeneration): readonly { label: TextKey; value: string }[] {
    const sampler = Object.entries(made.sampler).map(([name, value]) => `${name} ${this.number(value)}`);
    const rows: { label: TextKey; value: string }[] = [
      { label: 'memory.diag.generation.model', value: made.model },
      { label: 'memory.diag.generation.template', value: made.template },
      { label: 'memory.diag.generation.sampler', value: sampler.join(' · ') },
    ];
    if (made.reply_tokens !== null) {
      rows.push({ label: 'memory.diag.generation.tokens', value: this.number(made.reply_tokens) });
      if (made.writing_ms > 0) {
        const speed = (made.reply_tokens * 1000) / made.writing_ms;
        rows.push({ label: 'memory.diag.generation.speed', value: this.number(speed) });
      }
    }
    rows.push(
      { label: 'memory.diag.generation.attempts', value: this.number(made.generations) },
      { label: 'memory.diag.generation.wait', value: this.seconds(made.wait_ms) },
      { label: 'memory.diag.generation.prompt', value: this.seconds(made.prompt_ms) },
      { label: 'memory.diag.generation.writing', value: this.seconds(made.writing_ms) },
      { label: 'memory.diag.generation.total', value: this.seconds(made.total_ms) },
    );
    return rows;
  }

  /** The message ranges as "3–7, 9–12". */
  protected ranges(gaps: readonly (readonly [number, number])[]): string {
    return gaps.map(([from, to]) => `${from}–${to}`).join(', ');
  }

  protected decimals(value: number): string {
    return value.toFixed(2);
  }

  /** The number in the language of the interface, with two decimals at most. */
  private number(value: number): string {
    return new Intl.NumberFormat(this.translator.locale(), { maximumFractionDigits: 2 }).format(value);
  }

  /** A time in seconds with one decimal, such as "1,2 s". */
  private seconds(milliseconds: number): string {
    const format = { style: 'unit', unit: 'second', minimumFractionDigits: 1, maximumFractionDigits: 1 } as const;
    return new Intl.NumberFormat(this.translator.locale(), format).format(milliseconds / 1000);
  }

  protected async chooseReply(event: Event): Promise<void> {
    const value = this.valueOf(event);
    await this.store.selectReply(value === '' ? null : value);
  }

  protected percent(confidence: number | null): number {
    return Math.round((confidence ?? 0) * 100);
  }

  protected list(content: SummaryContent, name: keyof SummaryContent): readonly (string | number)[] {
    return content[name] ?? [];
  }

  protected failureText(failure: ApiError): string {
    return failure.detail ?? this.translator.t(failure.textKey);
  }

  protected when(iso: string): string {
    const date = new Date(iso);
    return Number.isNaN(date.getTime())
      ? iso
      : new Intl.DateTimeFormat(this.translator.locale(), { dateStyle: 'medium', timeStyle: 'short' }).format(date);
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement).value;
  }

  private async start(character: string, conversation: string | null, tab: TabId, memory: string | null): Promise<void> {
    this.activeTab.set(tab);
    this.editing.set(null);
    this.added.set(false);
    this.confirmingDelete.set(null);
    this.ticked.set({});
    this.confirmingFalse.set(null);
    this.confirmingIgnore.set(null);
    this.proposalNotice.set('');
    await this.store.open(character, conversation, memory);
    await this.loadTab();
  }

  private async loadTab(): Promise<void> {
    switch (this.activeTab()) {
      case 'conflicts':
        await this.store.loadConflicts();
        break;
      case 'events':
        await this.store.loadEpisodes();
        break;
      case 'relationship':
        await this.store.loadRelationship();
        break;
      case 'summaries':
        await this.store.loadSummaries();
        break;
      case 'proposals':
        await this.store.loadProposals();
        break;
      case 'diagnostics':
        await this.store.loadReplies();
        break;
      case 'memories':
        break;
    }
  }

  private startDraft(id: string, content: string, importance: number): void {
    this.store.clearActionError();
    this.added.set(false);
    this.attempted.set(false);
    this.draftContent.set(content);
    this.draftImportance.set(importance);
    this.editing.set(id);
  }

  private startProposal(memoryId: string): void {
    this.confirmingIgnore.set(null);
    this.proposalNotice.set('');
    this.actedOn.set(memoryId);
  }

  private reportProposal(text: string): void {
    this.proposalNotice.set(text);
    this.announcer.announce(text);
  }

  /** Moves the focus to an element of the Ricordi tab, or to the tab's title when the page does not show it. */
  private focusMemories(id: string): void {
    this.focusOn(id, 'memories-title');
  }

  /** Moves the focus to a memory of the Conflitti tab, or to the tab's title for null or a memory it does not show. */
  private focusConflict(memoryId: string | null): void {
    this.focusOn(`conflict-${String(memoryId)}`, 'conflicts-title');
  }

  /** Moves the focus to a card of the Proposte tab, or to the tab's title for null or a memory it does not show. */
  private focusProposal(memoryId: string | null): void {
    this.focusOn(`proposal-${String(memoryId)}`, 'proposals-title');
  }

  /**
   * Moves the focus to the element `id`, or to `titleId` when the page does not show it. Does nothing when the user left
   * the screen while the server answered: Angular refuses a render callback there.
   */
  private focusOn(id: string, titleId: string): void {
    if (this.destroyRef.destroyed) {
      return;
    }
    afterNextRender(() => (document.getElementById(id) ?? document.getElementById(titleId))?.focus(), {
      injector: this.injector,
    });
  }

  private async run<T>(work: () => Promise<T>): Promise<T> {
    this.busy.set(true);
    try {
      return await work();
    } finally {
      this.busy.set(false);
    }
  }
}
