// Shapes of the Memory Studio routes of docs/api.md (Memory). The committed OpenAPI document does not hold these routes
// yet; once `backend/openapi.json` is regenerated, replace these interfaces with the generated types.

export const MEMORY_KINDS = [
  'user_fact',
  'user_preference',
  'character_fact',
  'narrative_event',
  'promise',
  'decision',
  'open_thread',
  'boundary',
  'identity_candidate',
] as const;
export type MemoryKind = (typeof MEMORY_KINDS)[number];

export const MEMORY_PROVENANCES = ['stated', 'inferred', 'fictional', 'user_confirmed'] as const;
export type MemoryProvenance = (typeof MEMORY_PROVENANCES)[number];

export const MEMORY_STATUSES = ['active', 'uncertain', 'superseded', 'contradicted', 'expired', 'invalidated'] as const;
export type MemoryStatus = (typeof MEMORY_STATUSES)[number];

/** The longest text of a memory (`ck_memories_content`). */
export const MAX_MEMORY_CHARS = 280;

/** A message that a memory, an episode or a change of the relationship rests on. */
export interface MemorySource {
  readonly message_id: string;
  readonly conversation_id: string;
  readonly seq: number;
  readonly author: string;
  /** The start of the text that was read. */
  readonly excerpt: string;
  /** False once the message was deleted or shows another variant. */
  readonly valid: boolean;
}

export interface ConflictPeer {
  readonly id: string;
  readonly content: string;
  readonly status: MemoryStatus;
  readonly provenance: MemoryProvenance;
  readonly confidence: number;
}

/** One row of `GET /memories`. */
export interface MemoryItem {
  readonly id: string;
  readonly character_id: string;
  readonly scope: 'conversation' | 'shared';
  readonly conversation_id: string | null;
  readonly kind: MemoryKind;
  readonly content: string;
  readonly subject_key: string | null;
  readonly value_text: string | null;
  readonly provenance: MemoryProvenance;
  readonly durability: 'lasting' | 'temporary';
  readonly status: MemoryStatus;
  readonly importance: number;
  readonly confidence: number;
  readonly locked: boolean;
  readonly needs_review: boolean;
  readonly expires_at: string | null;
  readonly conflict_group_id: string | null;
  readonly version: number;
  readonly updated_at: string;
  readonly source_count: number;
}

/** `GET /memories/{id}`: a memory with its sources and the other memories of its conflict group. */
export interface MemoryDetail extends MemoryItem {
  readonly sources: readonly MemorySource[];
  readonly conflict: readonly ConflictPeer[];
}

/**
 * One entry of `GET /memories/conflicts`: memories in use that contradict each other, oldest first, at least one of
 * them `uncertain`. An uncertain memory whose counterpart is gone or cannot be told is alone.
 */
export interface MemoryDoubt {
  readonly conversation_id: string | null;
  readonly memories: readonly MemoryDetail[];
}

/**
 * One field of the card that a proposal may change. The text the user confirms takes the place of the `current` one for
 * `replace` and `append`, and `append` only starts from it; `add` adds a trait and has no current text. The server
 * refuses a `locked` field.
 */
export interface ProposalField {
  readonly path: string;
  readonly mode: 'replace' | 'append' | 'add';
  readonly current: string | null;
  readonly locked: boolean;
}

/**
 * A memory that asks to change the character, with what the form starts from: the suggested field, null when the text
 * names none, its value, and the English tag that says the same in the photos.
 */
export interface Proposal {
  readonly memory: MemoryDetail;
  readonly field: string | null;
  readonly value: string;
  readonly photo_tag: string | null;
}

/** `GET /memories/proposals`: the proposals that wait for the user, newest first, and the fields they can change. */
export interface ProposalList {
  readonly items: readonly Proposal[];
  readonly fields: readonly ProposalField[];
}

/** The body of `POST /memories/{id}/apply-to-profile`. `current` is the text of the field on the page. */
export interface ProposalChange {
  readonly field: string;
  readonly value: string;
  readonly photo_tag: string | null;
  readonly current: string | null;
}

/** The version the card is at now; `changed` is false when it already said so. */
export interface AppliedProposal {
  readonly character_id: string;
  readonly version_no: number;
  readonly changed: boolean;
}

export interface MemoryPage {
  readonly items: readonly MemoryItem[];
  readonly next_cursor: string | null;
}

/** One entry of `GET /memories/{id}/revisions`: the memory as it was under `version`. */
export interface MemoryRevision {
  readonly version: number;
  readonly actor: 'user' | 'extraction' | 'consistency';
  readonly reason: string;
  readonly created_at: string;
  readonly content: string | null;
  readonly status: MemoryStatus | null;
  readonly provenance: MemoryProvenance | null;
  readonly confidence: number | null;
  readonly importance: number | null;
}

export interface EpisodeLink {
  readonly direction: 'from' | 'to';
  readonly relation: 'causes' | 'follows' | 'related';
  readonly episode_id: string;
  readonly title: string;
}

export interface Episode {
  readonly id: string;
  readonly conversation_id: string;
  readonly title: string;
  readonly description: string;
  readonly occurred_at: string;
  readonly participants: readonly string[];
  readonly importance: number;
  readonly sources: readonly MemorySource[];
  readonly links: readonly EpisodeLink[];
}

export interface SummaryContent {
  readonly events?: readonly string[];
  readonly decisions?: readonly string[];
  readonly relationship_changes?: readonly string[];
  readonly unresolved?: readonly string[];
  readonly key_facts?: readonly string[];
  readonly source_seqs?: readonly number[];
}

export interface Summary {
  readonly id: string;
  readonly level: number;
  readonly from_seq: number;
  readonly to_seq: number;
  readonly version: number;
  readonly status: 'active' | 'superseded' | 'invalidated';
  readonly text: string;
  readonly content: SummaryContent;
  readonly token_count: number;
  readonly created_at: string;
}

export const RELATIONSHIP_DIMENSIONS = ['familiarity', 'trust', 'confidence', 'tension'] as const;
export type RelationshipDimension = (typeof RELATIONSHIP_DIMENSIONS)[number];

export interface Relationship {
  /** False before any extraction run wrote the state of the conversation. */
  readonly written: boolean;
  /** The narrative when there is one, otherwise the four bands in words. */
  readonly description: string;
  readonly narrative: string;
  readonly expectations: string;
  readonly boundaries: string;
  readonly emotional_state: string | null;
  readonly current_topic: string | null;
  readonly open_threads: readonly string[];
  readonly goals: readonly string[];
  readonly narrative_changes: readonly string[];
  readonly recent_events: readonly { readonly id: string; readonly title: string; readonly occurred_at: string }[];
  readonly bands: Readonly<Record<RelationshipDimension, string>>;
  readonly values: Readonly<Record<RelationshipDimension, number>>;
}

export interface StateChange {
  readonly id: string;
  readonly event_kind: string;
  readonly dimension: RelationshipDimension | null;
  readonly delta: number | null;
  readonly value_before: string | null;
  readonly value_after: string | null;
  readonly reason: string;
  readonly status: 'applied' | 'invalidated';
  readonly created_at: string;
  readonly sources: readonly MemorySource[];
}

/** One row of `GET /conversations/{id}/diagnostics`: a reply that has a stored prompt assembly. */
export interface DiagnosticReply {
  readonly message_id: string;
  readonly seq: number;
  /** The start of the reply's text. */
  readonly excerpt: string;
  readonly token_total: number;
  readonly context_limit: number;
  readonly created_at: string;
}

/** The parts of a memory's retrieval score, each 0 to 1 before weighting. */
export const SCORE_PARTS = [
  'fts',
  'importance',
  'recency',
  'topic',
  'kind',
  'confidence',
  'status_factor',
  'locked_bonus',
  'previous_bonus',
] as const;
export type ScorePart = (typeof SCORE_PARTS)[number];

/** The blocks of a prompt, in the order of docs/memory-engine.md (Context composition). */
export const PROMPT_BLOCKS = [
  'global',
  'identity',
  'communication',
  'persona',
  'lore_constant',
  'scenario',
  'summary',
  'profile',
  'history',
  'state',
  'memories',
  'lore_activated',
  'anchor',
  'current',
] as const;
export type PromptBlock = (typeof PROMPT_BLOCKS)[number];

export const PROMPT_BUDGETS = [
  'context_limit',
  'reply_reserve',
  'safety_margin',
  'available',
  'memory_target',
  'summary_target',
] as const;
export type PromptBudget = (typeof PROMPT_BUDGETS)[number];

/**
 * A memory or episode that was in the prompt. `content` is its text now, null once it was deleted. `origin_title` is
 * the title of the other chat it was learned in, null for a memory of the reply's own chat. One whose `place` is
 * `profile` is a basic fact that every prompt of the chat holds: nothing scored it, so its `score` is null, its `parts`
 * are empty and its `label` is an empty text. `quoted` tells that the user's own words stood under it in the prompt.
 */
export interface DiagnosticMemory {
  readonly id: string;
  readonly type: 'memory' | 'episode';
  readonly kind: string;
  readonly status: string;
  /** The label the prompt put before it, such as `[sicuro]`. */
  readonly label: string;
  readonly place: 'recalled' | 'profile';
  readonly quoted: boolean;
  readonly score: number | null;
  readonly token_cost: number;
  readonly parts: Readonly<Partial<Record<ScorePart, number>>>;
  readonly content: string | null;
  readonly origin_title: string | null;
}

/**
 * A lore entry that was active for the reply. `status` tells whether it is in the prompt (`kept`) or a budget, its
 * block's maximum or a reduction left it out (`cut`); `block` is `lore_constant` (block 11) or `lore_activated`
 * (block 12). `title` and `book_name` are the current ones, null once the entry is deleted.
 */
export interface DiagnosticLore {
  readonly entry_id: string;
  readonly book_id: string;
  readonly content_hash: string;
  readonly matched_key: string | null;
  readonly block: 'lore_constant' | 'lore_activated';
  readonly status: 'kept' | 'cut';
  readonly title: string | null;
  readonly book_name: string | null;
}

export interface DiagnosticSummary {
  readonly id: string;
  readonly level: number;
  readonly from_seq: number;
  readonly to_seq: number;
  readonly version: number;
  readonly status: 'active' | 'superseded' | 'invalidated';
  readonly token_count: number;
}

/**
 * How a reply was made. `model` is the one the runtime had loaded, `sampler` the values that were sent. The times are in
 * milliseconds: from the request to the start of the run (`wait_ms`), to the first token (`prompt_ms`), from there to the
 * end (`writing_ms`), and the whole run with the generations that a check discarded (`total_ms`).
 */
export interface DiagnosticGeneration {
  readonly model: string;
  readonly template: string;
  readonly context_limit: number;
  readonly max_length: number;
  readonly sampler: Readonly<Record<string, number>>;
  readonly prompt_tokens: number;
  /** Null when the runtime did not count what it wrote. */
  readonly reply_tokens: number | null;
  readonly generations: number;
  readonly wait_ms: number;
  readonly prompt_ms: number;
  readonly writing_ms: number;
  readonly total_ms: number;
}

/** `GET /messages/{id}/diagnostics`: the stored prompt assembly of one reply. */
export interface Diagnostics {
  readonly message_id: string;
  readonly token_total: number;
  readonly context_limit: number;
  /** The tokens of each block. A reply stored before a block existed does not name it. */
  readonly blocks: Readonly<Partial<Record<PromptBlock, number>>>;
  readonly budgets: Readonly<Record<PromptBudget, number>>;
  readonly notes: readonly string[];
  readonly reductions: readonly string[];
  readonly gaps: readonly (readonly [number, number])[];
  readonly history_count: number;
  readonly current_truncated: boolean;
  readonly memories: readonly DiagnosticMemory[];
  readonly lore_refs: readonly DiagnosticLore[];
  readonly summaries: readonly DiagnosticSummary[];
  /** Null for a reply written before it was recorded. */
  readonly generation: DiagnosticGeneration | null;
  /** Null unless diagnostic mode was on when the reply was built. */
  readonly prompt_text: string | null;
}

/** What the user writes by hand. The server takes every kind but `identity_candidate`, which only comes from a chat. */
export interface NewMemory {
  readonly content: string;
  readonly kind: MemoryKind;
  readonly importance: number;
}

/** The fields a correction can change; absent fields stay as they are. */
export interface MemoryChange {
  readonly content?: string;
  readonly importance?: number;
}
