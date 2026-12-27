// Shapes of the lore routes and the pure rules the editors share: the limits, the key lists and the field a refusal names.
// The committed OpenAPI document does not hold these routes yet; once `backend/openapi.json` is regenerated, replace the
// interfaces with the generated types.
import type { TextKey } from '../../core/i18n/translator';

export type BookStatus = 'active' | 'archived';
export type BookKind = 'world' | 'character';

/** A world or a character's own book as `GET /lore/books/{id}` answers (docs/api.md, Lore). */
export interface LoreBook {
  readonly id: string;
  readonly kind: BookKind;
  /** The owner of an own book; null for a world. */
  readonly character_id: string | null;
  readonly name: string;
  readonly description: string;
  readonly scan_depth: number;
  /** Null means the block's default budget. */
  readonly token_budget: number | null;
  readonly status: BookStatus;
  readonly entry_count: number;
  readonly created_at: string;
  readonly updated_at: string;
}

export interface LoreBookList {
  readonly items: readonly LoreBook[];
}

/** One finding of an import: the entry's 0-based place in the file, its title ('' for none), why, and the keys it names. */
export interface WorldImportItem {
  readonly index: number;
  readonly title: string;
  readonly reason: string;
  readonly keys: readonly string[];
  /** The server's Italian sentence for `reason`. */
  readonly detail: string;
}

/** The answer of `POST /lore/worlds/import`: the new world, and how many entries came in, disabled ones included. */
export interface WorldImport {
  readonly book: LoreBook;
  readonly report: {
    readonly entries: number;
    readonly disabled: number;
    readonly items: readonly WorldImportItem[];
  };
}

/** The body of `POST /lore/worlds` and `PUT /lore/books/{id}`; a PUT replaces every field. */
export interface BookFields {
  readonly name: string;
  readonly description: string;
  readonly scan_depth: number;
  readonly token_budget: number | null;
}

/** One entry. `never_inserted` is true when its line is over its block's maximum, so no prompt ever reads it. */
export interface LoreEntry {
  readonly id: string;
  readonly book_id: string;
  readonly title: string;
  readonly content: string;
  readonly keys: readonly string[];
  readonly secondary_keys: readonly string[];
  readonly exclude_keys: readonly string[];
  readonly case_sensitive: boolean;
  readonly constant: boolean;
  readonly enabled: boolean;
  readonly priority: number;
  readonly insertion_order: number;
  readonly note: string;
  readonly never_inserted: boolean;
  readonly created_at: string;
  readonly updated_at: string;
}

export interface LoreEntryList {
  readonly items: readonly LoreEntry[];
}

/** The body of `POST /lore/books/{id}/entries` and `PUT /lore/entries/{id}`; a PUT replaces every field. */
export interface EntryFields {
  readonly title: string;
  readonly content: string;
  readonly keys: readonly string[];
  readonly secondary_keys: readonly string[];
  readonly exclude_keys: readonly string[];
  readonly case_sensitive: boolean;
  readonly constant: boolean;
  readonly enabled: boolean;
  readonly priority: number;
  readonly insertion_order: number;
  readonly note: string;
}

/** The texts of an entry as the text model proposes them. A route that saves them gives the rest its default. */
export interface EntryTexts {
  readonly title: string;
  readonly content: string;
  readonly keys: readonly string[];
}

/** The body of `POST /lore/worlds`: a world, with the entries it starts with when the text model proposed them. */
export interface WorldFields extends BookFields {
  readonly entries?: readonly EntryTexts[];
}

/** The `result` of a completed `story_draft` job: new entries for a world, here, or one of the two below. It is not saved. */
export interface EntriesProposal {
  readonly task: 'entries';
  readonly entries: readonly EntryTexts[];
  /**
   * How many entries the server left out: refused by the content policy, repeated, or without a text or a keyword. `keys`
   * counts the keywords that the content policy refused in the entries that are there.
   */
  readonly left_out: {
    readonly blocked: number;
    readonly repeated: number;
    readonly unusable: number;
    readonly keys: number;
  };
}

export interface WorldProposal extends Omit<EntriesProposal, 'task'> {
  readonly task: 'world';
  readonly name: string;
  readonly description: string;
  /** Whether the model wrote a description that cannot be saved; `description` is blank then. */
  readonly description_left_out: boolean;
}

/** The texts of a scenario that were blank when the job was asked for, by the names of `POST /scenarios`. */
export interface ScenarioProposal {
  readonly task: 'scenario';
  readonly fields: Partial<Readonly<Record<'title' | 'description' | 'setting' | 'opening_message', string>>>;
}

export type StoryProposal = EntriesProposal | WorldProposal | ScenarioProposal;

/** A proposed entry while the user corrects it: the keys are the text of one field, and `id` tells the cards apart. */
export interface ProposedEntry {
  readonly id: number;
  readonly title: string;
  readonly content: string;
  readonly keys: string;
}

/** What a world can be linked to. */
export type LinkKind = 'character' | 'scenario' | 'conversation';

export const LINK_KINDS: readonly LinkKind[] = ['character', 'scenario', 'conversation'];

/** One link as `GET /lore/books/{id}/links` answers: exactly one of the three ids is set. */
export interface LoreLink {
  readonly id: string;
  readonly book_id: string;
  readonly character_id: string | null;
  readonly scenario_id: string | null;
  readonly conversation_id: string | null;
  readonly created_at: string;
}

export interface LoreLinkList {
  readonly items: readonly LoreLink[];
}

/** One link as `GET /lore/links` answers for a target: with the name and status of the linked world. */
export interface TargetLink extends LoreLink {
  readonly book_name: string;
  readonly book_status: BookStatus;
}

export interface TargetLinkList {
  readonly items: readonly TargetLink[];
}

/**
 * Why a chat reads a book: the world is linked to the chat (`conversation`) or to one of its characters (`character`),
 * or it is the character's own book (`own`). `link_id` is null for an own book, the character for a link of the chat.
 */
export interface ChatBookReason {
  readonly kind: 'conversation' | 'character' | 'own';
  readonly link_id: string | null;
  readonly character_id: string | null;
  readonly character_name: string | null;
}

/** One book as `GET /conversations/{id}/lore` answers. `read` is false for an archived world. */
export interface ChatBook {
  readonly book_id: string;
  readonly kind: BookKind;
  readonly name: string;
  readonly status: BookStatus;
  readonly entry_count: number;
  readonly read: boolean;
  readonly reasons: readonly ChatBookReason[];
}

export interface ChatBookList {
  readonly items: readonly ChatBook[];
}

/** Returns the kind and id a link points at, or null for a row that names no target. */
export function targetOf(link: LoreLink): { readonly kind: LinkKind; readonly id: string } | null {
  if (link.character_id !== null) {
    return { kind: 'character', id: link.character_id };
  }
  if (link.scenario_id !== null) {
    return { kind: 'scenario', id: link.scenario_id };
  }
  if (link.conversation_id !== null) {
    return { kind: 'conversation', id: link.conversation_id };
  }
  return null;
}

/** The query or body that names one target: `{ character_id: id }`, `{ scenario_id: id }` or `{ conversation_id: id }`. */
export function targetParams(kind: LinkKind, id: string): Record<string, string> {
  return { [`${kind}_id`]: id };
}

/** Why an entry is active or not, as `POST /lore/books/{id}/match` answers (backend `MatchReason`). */
export type MatchReason =
  | 'matched'
  | 'constant'
  | 'disabled'
  | 'no_keys'
  | 'no_key_matched'
  | 'secondary_not_matched'
  | 'excluded';

/** One entry's outcome in the keyword test. The three keys are the texts as typed in the entry. */
export interface EntryMatch {
  readonly entry_id: string;
  readonly title: string;
  readonly active: boolean;
  readonly reason: MatchReason;
  readonly matched_key: string | null;
  readonly matched_secondary_key: string | null;
  readonly excluded_key: string | null;
}

export interface EntryMatchList {
  readonly items: readonly EntryMatch[];
}

/** The longest text `POST /lore/books/{id}/match` accepts. */
export const MAX_MATCH_TEXT_CHARS = 20_000;

/**
 * Returns the catalog key of the sentence that says why an entry is active or not. A match that also needed a
 * secondary key has its own sentence, which names both.
 */
export function matchReasonKey(match: EntryMatch):
  | 'lore.test.reason.matched'
  | 'lore.test.reason.matchedSecondary'
  | 'lore.test.reason.constant'
  | 'lore.test.reason.disabled'
  | 'lore.test.reason.noKeys'
  | 'lore.test.reason.noKeyMatched'
  | 'lore.test.reason.secondaryNotMatched'
  | 'lore.test.reason.excluded' {
  switch (match.reason) {
    case 'matched':
      return match.matched_secondary_key === null ? 'lore.test.reason.matched' : 'lore.test.reason.matchedSecondary';
    case 'constant':
      return 'lore.test.reason.constant';
    case 'disabled':
      return 'lore.test.reason.disabled';
    case 'no_keys':
      return 'lore.test.reason.noKeys';
    case 'no_key_matched':
      return 'lore.test.reason.noKeyMatched';
    case 'secondary_not_matched':
      return 'lore.test.reason.secondaryNotMatched';
    case 'excluded':
      return 'lore.test.reason.excluded';
  }
}

/**
 * The values that fill the sentence of `matchReasonKey`: `key` is the exclude key for an excluded entry and the primary
 * key that matched otherwise, and `secondary` is the secondary key that matched. Each is '' when it does not apply.
 */
export function matchReasonParams(match: EntryMatch): { readonly key: string; readonly secondary: string } {
  return {
    key: match.excluded_key ?? match.matched_key ?? '',
    secondary: match.matched_secondary_key ?? '',
  };
}

/** The limits the server enforces (backend `lyrveil.domain.lore`). */
export const LORE_LIMITS = {
  name: 120,
  description: 2000,
  minScanDepth: 1,
  maxScanDepth: 20,
  defaultScanDepth: 4,
  minBudget: 50,
  maxBudget: 900,
  title: 80,
  content: 8000,
  keysPerList: 16,
  keyChars: 60,
  entriesPerSave: 50,
  note: 500,
  orderMagnitude: 1_000_000,
  defaultPriority: 0,
  defaultInsertionOrder: 100,
} as const;

/** Fields of the book form a refusal can name. */
export type BookField = 'name' | 'description' | 'scan_depth' | 'token_budget';

/** Fields of the entry form a refusal can name. */
export type EntryField =
  | 'title'
  | 'content'
  | 'keys'
  | 'secondary_keys'
  | 'exclude_keys'
  | 'priority'
  | 'insertion_order'
  | 'note'
  | 'case_sensitive'
  | 'constant'
  | 'enabled';

/** The labels the server's Italian details put between «», and the field each one names. */
const BOOK_LABELS: readonly (readonly [string, BookField])[] = [
  ['nome', 'name'],
  ['descrizione', 'description'],
  ['messaggi da leggere', 'scan_depth'],
  ['budget di token', 'token_budget'],
];

const ENTRY_LABELS: readonly (readonly [string, EntryField])[] = [
  ['titolo', 'title'],
  ['contenuto', 'content'],
  ['parole chiave', 'keys'],
  ['parole chiave secondarie', 'secondary_keys'],
  ['parole chiave da escludere', 'exclude_keys'],
  ['priorità', 'priority'],
  ['ordine', 'insertion_order'],
  ['nota', 'note'],
  ['maiuscole e minuscole', 'case_sensitive'],
  ['sempre attiva', 'constant'],
  ['attiva', 'enabled'],
];

/** The number that the server puts before the refusal of one of several entries. */
const ENTRY_NUMBER = /^Voce (\d+): (.*)$/s;

const NO_STEM = /^La parola chiave «(.+)» non ha parole utili/;

function labelled<F extends string>(detail: string, labels: readonly (readonly [string, F])[]): F | null {
  return labels.find(([label]) => detail.includes(`«${label}»`))?.[1] ?? null;
}

/**
 * Returns the field of the book form that a refusal's Italian `detail` names, or null when it names none. The server
 * words each refusal as «nome», «descrizione», «messaggi da leggere» or «budget di token» (lore_rules.py), so the form
 * can show the text next to the field. The empty-name refusal is the one worded without a label
 * (`Il nome non può essere vuoto.`), so it is matched by its text. The refusal of an entry saved with the world names no
 * field of it.
 */
export function bookFieldOf(detail: string | null): BookField | null {
  if (detail === null || entryRefusal(detail) !== null) {
    return null;
  }
  if (detail.startsWith('Il nome non può essere vuoto')) {
    return 'name';
  }
  return labelled(detail, BOOK_LABELS);
}

/**
 * Returns the field of the entry form that a refusal's Italian `detail` names, or null. A key with no useful word is
 * worded without a label (`La parola chiave «lui» non ha parole utili…`), so it is placed in the first list of `keys`
 * that holds it.
 */
export function entryFieldOf(
  detail: string | null,
  lists: Readonly<Record<'keys' | 'secondary_keys' | 'exclude_keys', readonly string[]>>,
): EntryField | null {
  if (detail === null) {
    return null;
  }
  const named = labelled(detail, ENTRY_LABELS);
  if (named !== null) {
    return named;
  }
  const key = NO_STEM.exec(detail)?.[1];
  if (key === undefined) {
    return null;
  }
  for (const list of ['keys', 'secondary_keys', 'exclude_keys'] as const) {
    if (lists[list].includes(key)) {
      return list;
    }
  }
  return null;
}

/** Returns the 0-based place and the detail of the entry that a refusal of several names (`Voce 2: …`), or null. */
export function entryRefusal(detail: string | null): { readonly index: number; readonly detail: string } | null {
  const [, number, rest] = ENTRY_NUMBER.exec(detail ?? '') ?? [];
  return number === undefined || rest === undefined ? null : { index: Number(number) - 1, detail: rest };
}

/** Returns why the server would refuse the title or the content of an entry, by field. */
export function entryTextErrors(title: string, content: string): Partial<Record<'title' | 'content', TextKey>> {
  const found: Partial<Record<'title' | 'content', TextKey>> = {};
  if (title.trim().length > LORE_LIMITS.title) {
    found.title = 'lore.error.title';
  }
  const length = content.trim().length;
  if (length === 0) {
    found.content = 'lore.error.contentEmpty';
  } else if (length > LORE_LIMITS.content) {
    found.content = 'lore.error.contentLong';
  }
  return found;
}

/** Returns why the server would refuse a typed list of keys, or null. A key with no useful word only it can tell. */
export function keysError(text: string): TextKey | null {
  const keys = parseKeys(text);
  if (keys.length > LORE_LIMITS.keysPerList) {
    return 'lore.error.keysCount';
  }
  return keys.some((key) => key.length > LORE_LIMITS.keyChars) ? 'lore.error.keyLength' : null;
}

/** Returns the entries of a proposal for the user to correct. */
export function proposedEntries(entries: readonly EntryTexts[]): ProposedEntry[] {
  return entries.map((entry, id) => ({ id, title: entry.title, content: entry.content, keys: formatKeys(entry.keys) }));
}

/** Returns what the user made of a proposed entry, as the server saves it. */
export function entryTexts(entry: ProposedEntry): EntryTexts {
  return { title: entry.title.trim(), content: entry.content.trim(), keys: parseKeys(entry.keys) };
}

/** Returns why a proposed entry cannot be saved as it is, by field; empty when it can. */
export function proposedErrors(entry: ProposedEntry): Partial<Record<keyof EntryTexts, TextKey>> {
  const keys = keysError(entry.keys);
  return { ...entryTextErrors(entry.title, entry.content), ...(keys === null ? {} : { keys }) };
}

/** Splits a typed list on commas into trimmed keys, without blanks or repeats, as the server stores them. */
export function parseKeys(text: string): string[] {
  return [...new Set(text.split(',').map((item) => item.trim()).filter((item) => item !== ''))];
}

/** Joins keys for the text box, the inverse of `parseKeys`. */
export function formatKeys(keys: readonly string[]): string {
  return keys.join(', ');
}

/** Whether `text` is a whole number (a leading minus allowed) with a magnitude the server accepts. */
export function isOrderNumber(text: string): boolean {
  const value = text.trim();
  return /^-?\d+$/.test(value) && Math.abs(Number(value)) <= LORE_LIMITS.orderMagnitude;
}
