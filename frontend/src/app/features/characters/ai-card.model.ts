// The Character Card of another application in the browser (ADR 0119): the shapes of its routes, and what tells whether
// a character still is the one of a card. In the code it is an `ai card`, since a card alone is Lyrveil's own. The
// committed OpenAPI document does not hold the routes.
import { fold } from '../../core/text/fold';
import { DraftOpening } from './card.model';

/** The longest text of a card that a draft takes (`POST /characters/drafts`), the user's additions included. */
export const MAX_AI_CARD_CHARS = 30_000;

/** The parts of a card, as the server names them. */
export type AiCardSection =
  | 'name'
  | 'tags'
  | 'description'
  | 'personality'
  | 'scenario'
  | 'first_message'
  | 'examples';

/** A part that no character can be written from until the user changes it: `minor` for children it speaks of. */
export interface AiCardWarning {
  readonly section: AiCardSection;
  readonly reason: 'minor' | 'likeness';
}

/** The answer of `POST /characters/ai-card`: `text` is what the model will read, for the user to correct. */
export interface AiCardReading {
  readonly name: string;
  /** What the text calls the character: the first word of its nickname, or of its name. */
  readonly first_name: string;
  readonly text: string;
  /** The parts that were too long and lost their end. */
  readonly shortened: readonly AiCardSection[];
  readonly warnings: readonly AiCardWarning[];
  /** What the file has and nobody gets. */
  readonly left_out: { readonly instructions: boolean; readonly notes: boolean; readonly greetings: number };
  /** How many entries of its lore can enter the own book of a character. */
  readonly lore_entries: number;
  readonly picture_state: 'none' | 'ready' | 'unusable';
  /** The picture without its metadata, only when `picture_state` is `ready`. */
  readonly picture: { readonly media_type: string; readonly data_base64: string } | null;
}

/** The card that a new character starts from, as the draft in the browser keeps it: without its file and its picture. */
export interface KeptAiCard extends Omit<AiCardReading, 'picture'> {
  /** The text as the file gave it, which tells the same file when it is picked again. `text` is the corrected one. */
  readonly original: string;
  /** Whether the user wants the picture of the card as the portrait. */
  readonly usePicture: boolean;
}

/** The card that the character in the form was written from, what the user has to know of it, and what to keep of it. */
export interface AiCardOrigin {
  /** The names of the card, which `keepsTheName` compares with the one in the form. */
  readonly name: string;
  readonly first_name: string;
  /** True when the model could read only the beginning of the text. */
  readonly shortened: boolean;
  /** Why the picture that the user chose is not the portrait; null when it is, or when none was chosen. */
  readonly pictureLeft: 'otherName' | 'gone' | null;
  /**
   * How the chat can begin; null when the model wrote nothing that can be used. `{{char}}` and `{{user}}` hold the
   * places of the two names, so that it follows the name in the form.
   */
  readonly opening: DraftOpening | null;
  /** Whether the user wants that beginning as a scenario. */
  readonly saveOpening: boolean;
  /** The file itself, which holds the lore; null after a reload, since the browser cannot keep it. */
  readonly file: File | null;
  /** How many entries of its lore the character can take. */
  readonly loreEntries: number;
  /** Whether the user wants them. */
  readonly addLore: boolean;
}

/**
 * Returns whether the lore of the card can go to the character called `firstName`: it speaks of the one that kept the
 * name of the card.
 */
export function offersLore(origin: AiCardOrigin, firstName: string): boolean {
  return origin.file !== null && origin.loreEntries > 0 && keepsTheName(origin, firstName);
}

/**
 * Returns whether `firstName` is a name of `card`: one of the words of its name or what its text calls it. Any word
 * counts, because a card can have the family name first, or a title before the name. A blank one, as while the user
 * writes another, is not yet the name of somebody else.
 */
export function keepsTheName(card: Pick<AiCardReading, 'name' | 'first_name'>, firstName: string): boolean {
  if (firstName.trim() === '') {
    return true;
  }
  const words = (text: string): readonly string[] =>
    fold(text)
      .split(/[^\p{L}\p{N}]+/u)
      .filter((word) => word !== '');
  const [called] = words(firstName);
  return called !== undefined && words(`${card.name} ${card.first_name}`).includes(called);
}

/** Returns the picture of a reading as a file that can be uploaded as an avatar. */
export function pictureFile({ media_type, data_base64 }: NonNullable<AiCardReading['picture']>): File {
  const binary = atob(data_base64);
  const bytes = new Uint8Array(binary.length);
  for (let at = 0; at < binary.length; at++) {
    bytes[at] = binary.charCodeAt(at);
  }
  return new File([bytes], 'ritratto', { type: media_type });
}
