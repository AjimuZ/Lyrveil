// Shapes of the character card as the REST API reads and writes it (docs/character-system.md, Card schema), and the
// tag vocabulary of `GET /characters/vocabulary`. The committed OpenAPI document does not hold these routes yet; once
// `backend/openapi.json` is regenerated, replace these interfaces with the generated types.
import { fold } from '../../core/text/fold';
import { GrammaticalGender, RenderStyle } from '../chats/chats.model';

export const TRAIT_CATEGORIES = [
  'main_trait',
  'value',
  'motivation',
  'preference',
  'flaw',
  'fear',
  'habit',
  'humor',
  'temperament',
  'relational_style',
] as const;
export type TraitCategory = (typeof TRAIT_CATEGORIES)[number];

export const FORMALITIES = ['molto_informale', 'informale', 'neutra', 'formale'] as const;
export const MESSAGE_LENGTHS = ['brevissimi', 'brevi', 'medi', 'lunghi'] as const;
export const FREQUENCIES = ['raramente', 'a_volte', 'spesso'] as const;
export const EXPRESSIVENESS = ['contenuta', 'media', 'vivace'] as const;
export const ADDRESS_FORMS = ['tu', 'lei'] as const;
export const NARRATIONS = ['nessuna', 'leggera', 'libera'] as const;
export const EMOJI_USES = ['mai', 'raramente', 'a_volte', 'spesso'] as const;
export const SUBJECT_TAGS = ['1girl', '1boy', '1other'] as const;
export const SEED_POLICIES = ['random', 'fixed', 'base_offset'] as const;
export const LOCKABLE_FIELDS = [
  'hair',
  'eyes',
  'face',
  'body',
  'distinctive_marks',
  'accessories',
  'art_style',
  'clothing',
] as const;
export type LockableField = (typeof LOCKABLE_FIELDS)[number];

/** The vocabulary categories the card validates; each is one identity slot. */
export type SlotCategory =
  | 'hair_color'
  | 'hair_length'
  | 'eye_color'
  | 'skin'
  | 'hairstyle'
  | 'face'
  | 'body'
  | 'marks'
  | 'accessories'
  | 'style';

export interface Trait {
  readonly category: TraitCategory;
  readonly description: string;
  readonly locked: boolean;
}

export interface ExampleExchange {
  readonly user: string | null;
  readonly character: string;
}

export interface Outfit {
  readonly key: string;
  readonly label: string;
  readonly description: string;
  readonly tags_en: readonly string[];
}

export interface CharacterCard {
  readonly identity: {
    readonly first_name: string;
    readonly last_name: string | null;
    readonly age: number;
    readonly grammatical_gender: GrammaticalGender;
    readonly narrative_identity: string;
    readonly biography: string;
    readonly occupation: string;
    readonly interests: readonly string[];
    readonly background: string;
    readonly setting: string;
    readonly primary_language: string;
  };
  readonly traits: readonly Trait[];
  readonly communication: {
    readonly formality: string;
    readonly message_length: string;
    readonly question_frequency: string;
    readonly punctuation: string;
    readonly colloquial_style: string;
    readonly expressiveness: string;
    readonly initiative_frequency: string;
    readonly address_form: string;
    readonly narration: string;
    readonly emoji: string;
    readonly examples: readonly ExampleExchange[];
    readonly recurring_expressions: readonly string[];
    readonly avoid: readonly string[];
  };
  readonly visual: {
    readonly render_style: RenderStyle;
    readonly face: string;
    readonly hair: string;
    readonly eyes: string;
    readonly body: string;
    readonly clothing: string;
    readonly accessories: string;
    readonly distinctive_marks: string;
    readonly art_style: string;
    readonly subject_tag: string;
    readonly identity_en: {
      readonly hair_color: string | null;
      readonly hair_length: string | null;
      readonly eye_color: string | null;
      readonly skin: string | null;
      readonly hairstyle: readonly string[];
      readonly face: readonly string[];
      readonly body: readonly string[];
      readonly marks: readonly string[];
      readonly accessories: readonly string[];
      readonly style: readonly string[];
      readonly extra: readonly string[];
    };
    readonly usual_outfit_en: readonly string[];
    readonly outfits: readonly Outfit[];
    readonly persistent_negative_en: string;
    readonly locked_fields: readonly LockableField[];
    readonly seed_policy: string;
    readonly base_seed: number | null;
  };
}

/** `GET /characters/{id}`: the summary fields and the whole card. */
export interface StoredCharacter {
  readonly id: string;
  readonly full_name: string;
  readonly status: 'active' | 'archived';
  readonly is_demo: boolean;
  readonly current_version_no: number;
  readonly created_at: string;
  readonly updated_at: string;
  readonly card: CharacterCard;
}

/**
 * One row of `GET /characters/{id}/versions`; `actor` is `user`, `import`, `restore`, `duplicate` or `proposal`. A
 * version that only added the English tags of the look is a `proposal` whose summary says so (ADR 0110).
 */
export interface VersionSummary {
  readonly version_no: number;
  readonly change_summary: string;
  readonly actor: string;
  readonly created_at: string;
}

export interface VersionList {
  readonly items: readonly VersionSummary[];
}

/** One field that differs between two versions; `field` is a dotted path such as `visual.identity_en.hair_color`. */
export interface FieldChange {
  readonly field: string;
  readonly before: unknown;
  readonly after: unknown;
}

/** `GET /characters/{id}/versions/{a}/diff/{b}`. */
export interface VersionDiff {
  readonly from_version_no: number;
  readonly to_version_no: number;
  readonly changes: readonly FieldChange[];
}

/** A queued job as the routes that start one answer it; `queue_position` 1 means it runs next. */
export interface QueuedJob {
  readonly id: string;
  readonly kind: string;
  readonly status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled';
  readonly queue_position: number;
}

/**
 * The `result` of a completed `character_draft` job: a whole card to review, not a saved character. A job of
 * `POST /characters/drafts/tags` answers the same shape, with the card it was given and the tags it added.
 */
export interface DraftResult {
  readonly card: CharacterCard;
  /** Dotted paths of the fields the model filled in, the same paths as a version diff. */
  readonly proposed_fields: readonly string[];
  readonly character_id: string | null;
  readonly attempts: number;
  /** Null, or `STRUCTURED_OUTPUT_INVALID` when the model could not write the English tags: they are missing then. */
  readonly tags_error: string | null;
  /**
   * Only in a draft from the card of another application (ADR 0119): true when the loaded model had no room for its
   * whole text.
   */
  readonly card_shortened?: boolean;
  /** Only there too: how the chat can begin, or null when the model wrote nothing that can be used. */
  readonly opening?: DraftOpening | null;
}

/** How a chat with a new character can begin: the texts of a scenario, which the user keeps or not. */
export interface DraftOpening {
  readonly title: string;
  readonly description: string;
  readonly setting: string;
  readonly opening_message: string;
}

/** `GET /jobs/{id}`; `error_detail` is an Italian reason that never holds private text. */
export interface JobDetail<Result = unknown> extends QueuedJob {
  readonly stage: string;
  readonly attempt: number;
  readonly max_attempts: number;
  readonly error_code: string | null;
  readonly error_detail: string | null;
  readonly result: Result | null;
}

/** One tag of the vocabulary file with the Italian words that map to it. */
export interface VocabularyEntry {
  readonly tag: string;
  readonly category: string;
  readonly aliases_it: readonly string[];
}

export interface VocabularyList {
  readonly items: readonly VocabularyEntry[];
}

/** The tags of the vocabulary indexed by category, with membership and Italian search. Immutable once built. */
export class Vocabulary {
  private readonly byCategory: ReadonlyMap<string, readonly VocabularyEntry[]>;

  constructor(entries: readonly VocabularyEntry[]) {
    const grouped = new Map<string, VocabularyEntry[]>();
    for (const entry of entries) {
      grouped.set(entry.category, [...(grouped.get(entry.category) ?? []), entry]);
    }
    this.byCategory = grouped;
  }

  entries(category: SlotCategory): readonly VocabularyEntry[] {
    return this.byCategory.get(category) ?? [];
  }

  /** Returns whether `tag`, exactly as written, is listed under `category`. */
  contains(category: SlotCategory, tag: string): boolean {
    return this.entries(category).some((entry) => entry.tag === tag);
  }

  /** The first Italian alias of `tag`, or the tag itself when the vocabulary does not hold it. */
  label(category: SlotCategory, tag: string): string {
    return this.entries(category).find((entry) => entry.tag === tag)?.aliases_it[0] ?? tag;
  }

  /**
   * Returns the entries of `category` whose English tag or Italian alias contains `query`, ignoring case and accents.
   * Entries where a word starts with the query come first. An empty query returns the whole category.
   */
  search(category: SlotCategory, query: string): readonly VocabularyEntry[] {
    const needle = fold(query);
    const entries = this.entries(category);
    if (needle === '') {
      return entries;
    }
    const scored: { entry: VocabularyEntry; rank: number }[] = [];
    for (const entry of entries) {
      const names = [entry.tag, ...entry.aliases_it].map(fold);
      if (names.some((name) => name.startsWith(needle) || name.split(' ').some((word) => word.startsWith(needle)))) {
        scored.push({ entry, rank: 0 });
      } else if (names.some((name) => name.includes(needle))) {
        scored.push({ entry, rank: 1 });
      }
    }
    return scored.sort((a, b) => a.rank - b.rank).map((item) => item.entry);
  }
}
