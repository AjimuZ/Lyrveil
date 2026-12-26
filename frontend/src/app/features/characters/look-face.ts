// The text about a face, when a picture tells of its skin, freckles or facial hair (ADR 0116). What it said of them
// goes and the shape of the face stays, since that is the user's to write. Pure, for texts in Italian and in English.

/** What a picture can tell of a face. */
export type FaceKind = 'skin' | 'freckles' | 'beard';

/** The words that name each kind. A shaven face tells of the beard too, and a shaven head does not. */
const KIND_WORDS: Readonly<Record<FaceKind, string>> = {
  skin: 'pelle|carnagione|incarnato|colorito|skin(?:ned)?|complexion',
  freckles: 'lentiggin\\w*|efelidi|freckle\\w*',
  beard:
    'barb(?:a|etta|ut[oa])|baff(?:i|etti|ut[oa])|pizzetto|sbarbat[oa]|' +
    '(?<!\\b(?:testa|capo|cranio|nuca)\\s+(?:[^\\s,;]+\\s+){0,2})rasat[oa]|' +
    'beard\\w*|stubble|mo?ustache\\w*|goatee|(?:un)?shaven(?!\\s+(?:head|skull|scalp))',
};

/** The words that name something else in a face. "Nei" is left out: it is also "in the". */
const OTHER_WORDS =
  'vis(?:o|etto)|volto|faccia|lineamenti|tratti|profilo|aspetto|aria|espressione|sguardo|sorriso|trucco|fronte|' +
  'sopraccigli[ao]|ciglia|occhi\\w*|naso|zigom[oi]|guanc(?:ia|e)|fossett[ae]|bocca|labbr[ao]|denti|mascell[ae]|' +
  'mandibola|mento|orecch\\w*|capelli|basette|testa|capo|cranio|nuca|tempi[ae]|got[ae]|palpebr[ae]|narici|collo|' +
  'cicatric[ei]|neo|rug(?:a|he)|vogli[ae]|macchi[ae]|segn[oi]|tatuagg(?:io|i)|piercing|rossetto|' +
  'maschera|benda|velo|corn[ao]|zann[ae]|canin[oi]|squam[ae]|antenn[ae]|branchie|vibrisse|muso|becco|pelliccia|' +
  'face[ds]?|features?|profile|expression|gaze|smile|make-?up|forehead|brows?|eye\\w*|lashes|nose|cheek\\w*|' +
  'dimples?|mouth|lips?|teeth|jaw\\w*|chin|ears?|earrings?|hair|sideburns|head|skull|scalp|temples?|nostrils?|' +
  'neck|scars?|moles?|wrinkles?|birthmarks?|spots?|mark(?:s|ings?)?|tattoos?|piercings?|lipstick|' +
  'mask|eyepatch|veil|horns?|tusks?|fangs?|scales?|antennae?|gills|whiskers|snout|muzzle|beak|fur';

/** What parts a sentence about a face. The group keeps the separators, so that what stays reads as it did. */
const JOINT = "(?:(?:e|ed|ma|con|da(?:i|gli|l|lla|lle)|and|but|with)\\s+|dall['’])";
const SEPARATOR = new RegExp(`(\\s*[,;]\\s*${JOINT}*|\\s+${JOINT}+)`, 'i');
const WITH = /\b(?:con|with)\s+$/i;
/** The start of a piece with a noun of its own. "Un po' grigia" and "a bit grey" have none. */
const ARTICLE = new RegExp(
  '^(?!un po\\b|a (?:bit|little|touch)\\b)' +
    "(?:(?:un[ao]?|il|lo|la|i|gli|le|d(?:ei|egli|elle)|an?|the|some)\\s|(?:un|l)['’])",
  'i',
);
/** A piece that only says where: "sulle guance", "le guance", "fino al collo", "across the nose". */
const PLACE = new RegExp(
  '^(?:(?:su(?:i|gli|ll?|ll[aeo])?|fino|attorno|intorno|on|over|across|around|down)\\b.*|' +
    '(?:(?:il|la|le|the|his|her)\\s+)?(?:naso|guance|zigomi|fronte|mento|nose|cheeks|forehead|chin))$',
  'i',
);
/** A face of which nothing is left to say. */
const FACE_ALONE = /^(?:(?:un|il|a|the)\s+)?(?:viso|volto|faccia|face)$/i;

const anyOf = (words: readonly string[]): RegExp => new RegExp(`\\b(?:${words.join('|')})\\b`, 'i');
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/**
 * Returns `present`, the text about a face, with `phrase` in place of what it said of `kinds`, the ones that the
 * picture tells. For the skin alone "Viso ovale con lentiggini, pelle scura." and "Pelle chiara." give "Viso ovale con
 * lentiggini. Pelle chiara.". A sentence that names none of them stays as it was written.
 */
export function withFacePhrase(present: string, phrase: string, kinds: readonly FaceKind[]): string {
  const told = anyOf(kinds.map((kind) => KIND_WORDS[kind]));
  const known = anyOf([...Object.values(KIND_WORDS), OTHER_WORDS]);
  const left = present
    .replace(/(\s*)([^.!?…\n]+)([.!?…]*)/g, (sentence: string, space: string, words: string, end: string) => {
      const rest = told.test(words) ? withoutTold(words.trim(), told, known) : words;
      return rest === words ? sentence : rest === '' ? '' : `${space}${capital(rest)}${end}`;
    })
    .replace(/[\s,;:]+$/, '')
    .trimStart();
  if (left === '') {
    return phrase;
  }
  return `${capital(left)}${/[.!?…]$/.test(left) ? '' : '.'} ${phrase}`;
}

/** A piece of a sentence, with the separator before it. */
interface Piece {
  readonly before: string;
  readonly words: string;
}

/**
 * Returns `sentence` without the pieces that match `told`, or an empty text when nothing is left. A piece that names
 * nothing in a face, which `known` does not match, belongs to the noun beside it. After a piece that goes it goes too,
 * unless it starts with an article of its own; for the ones before it see `withoutItsAdjectives`.
 */
function withoutTold(sentence: string, told: RegExp, known: RegExp): string {
  // The separators are at the odd places.
  const parts = sentence.split(SEPARATOR);
  let kept: Piece[] = [];
  let gone = false;
  for (let at = 0; at < parts.length; at += 2) {
    const words = parts[at] ?? '';
    if (told.test(words)) {
      kept = withoutItsAdjectives(kept, known);
      gone = true;
    } else if (!gone || !(PLACE.test(words) || (!known.test(words) && !ARTICLE.test(words)))) {
      kept.push({ before: parts[at - 1] ?? '', words });
      gone = false;
    }
  }
  const rest = kept.map(({ before, words }, at) => (at === 0 ? words : before + words)).join('');
  return FACE_ALONE.test(rest) ? '' : rest;
}

/**
 * Returns the pieces of `kept` that stay when the piece after them goes: not "una folta" before "lunga barba nera", nor
 * "warm" before "freckled skin". One without an article or a "con" goes only when nothing in a face is named before it,
 * because otherwise it tells of that: "Viso ovale, allungato, barba corta".
 */
function withoutItsAdjectives(kept: Piece[], known: RegExp): Piece[] {
  for (let at = kept.length - 1; ; at--) {
    const piece = kept[at];
    if (piece === undefined) {
      return [];
    }
    if (known.test(piece.words)) {
      return kept;
    }
    if (ARTICLE.test(piece.words) || WITH.test(piece.before)) {
      return kept.slice(0, at);
    }
  }
}
