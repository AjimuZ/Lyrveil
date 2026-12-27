// The local draft of a new character: the Creator's form, its portraits and the job that writes its card, kept in the
// browser until the character is saved.
import { AiCardOrigin, KeptAiCard } from './ai-card.model';
import { CreatorModel } from './card-form';
import { LookReading } from './look-reading';
import { DraftPortraits, NO_PORTRAITS } from './portrait-draft';

/** The key holds one draft: a new character. Editing a stored character never writes a draft. */
export const DRAFT_KEY = 'lyrveil.character-draft';
const DRAFT_VERSION = 1;

/** A new character as far as it was made. */
export interface LocalDraft {
  readonly model: CreatorModel;
  /** The draft or the portrait that the tags of the form come from (`draft_job_id` of the create), if any. */
  readonly draftJobId: string | null;
  /** True while the user is still at the question that opens the screen, before the form. */
  readonly opening: boolean;
  /** The description written there. */
  readonly description: string;
  /** The look read in a picture there, for the card that comes: its words and tags, never the picture. */
  readonly pictureLook: LookReading | null;
  /** The card of another application that the next character starts from: its text and the choices, never the file. */
  readonly aiCard: KeptAiCard | null;
  /** The one that the character in the form was written from. Its file is gone once the draft is read back. */
  readonly aiCardOrigin: AiCardOrigin | null;
  /** The job that writes the card from the description, while it runs. */
  readonly cardJobId: string | null;
  readonly portraits: DraftPortraits;
}

/**
 * Returns the stored draft, or null when there is none, it is unreadable, or another version of the form wrote it. A
 * draft from before the choice of the style has none and is anime, as the stored characters are. One from before the
 * opening question opens on its form, and one from before the look of a picture, or before the cards of other
 * applications, has none.
 */
export function readDraft(): LocalDraft | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    if (raw === null) {
      return null;
    }
    const stored = JSON.parse(raw) as { readonly version?: unknown } & Partial<Record<keyof LocalDraft, unknown>>;
    if (stored.version !== DRAFT_VERSION || typeof stored.model !== 'object' || stored.model === null) {
      return null;
    }
    const model = stored.model as CreatorModel;
    return {
      model: { ...model, visual: { ...model.visual, renderStyle: model.visual.renderStyle ?? 'anime' } },
      draftJobId: textOrNull(stored.draftJobId),
      opening: stored.opening === true,
      description: textOrNull(stored.description) ?? '',
      pictureLook: lookOrNull(stored.pictureLook),
      aiCard: aiCardOrNull(stored.aiCard),
      aiCardOrigin: originOrNull(stored.aiCardOrigin),
      cardJobId: textOrNull(stored.cardJobId),
      portraits: { ...NO_PORTRAITS, ...(stored.portraits as Partial<DraftPortraits> | undefined) },
    };
  } catch {
    return null;
  }
}

function textOrNull(value: unknown): string | null {
  return typeof value === 'string' ? value : null;
}

function lookOrNull(value: unknown): LookReading | null {
  const look = value as { readonly fields?: unknown; readonly visual?: unknown } | null | undefined;
  const whole = Array.isArray(look?.fields) && typeof look.visual === 'object' && look.visual !== null;
  return whole ? (value as LookReading) : null;
}

function aiCardOrNull(value: unknown): KeptAiCard | null {
  const card = value as Partial<Record<keyof KeptAiCard, unknown>> | null | undefined;
  const whole =
    [card?.name, card?.first_name, card?.text, card?.original].every((text) => typeof text === 'string') &&
    Array.isArray(card?.shortened) &&
    Array.isArray(card.warnings) &&
    typeof card.left_out === 'object' &&
    card.left_out !== null;
  return whole ? (value as KeptAiCard) : null;
}

function originOrNull(value: unknown): AiCardOrigin | null {
  const origin = value as Partial<Record<keyof AiCardOrigin, unknown>> | null | undefined;
  // Stored as text, a file is only an empty object. The drafts of the first version have no `first_name`.
  return typeof origin?.name === 'string'
    ? { ...(value as AiCardOrigin), first_name: textOrNull(origin.first_name) ?? '', file: null }
    : null;
}

/** Stores the draft. A browser that refuses storage (private mode, full quota) loses the draft, never the form. */
export function writeDraft(draft: LocalDraft): void {
  try {
    localStorage.setItem(DRAFT_KEY, JSON.stringify({ version: DRAFT_VERSION, ...draft }));
  } catch {
    // The draft is a convenience; the form keeps working without it.
  }
}

export function clearDraft(): void {
  try {
    localStorage.removeItem(DRAFT_KEY);
  } catch {
    // Nothing to clear when storage is unavailable.
  }
}
