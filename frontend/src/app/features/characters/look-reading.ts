// The look of a character as the server read it in a picture (`POST /look`, ADR 0116), and how it goes into the form.
// Pure functions: the component `look-from-picture` asks for the reading, and the Creator lays it over its form.
import { TextKey, Translator } from '../../core/i18n/translator';
import { CreatorModel, toCard } from './card-form';
import { MAX_SLOT_TAGS } from './card-rules';
import { CharacterCard, LockableField } from './card.model';
import { FaceKind, withFacePhrase } from './look-face';

/** The card fields that a picture can fill, in card order. Nothing else is ever read: no body, no age, no name. */
export type LookField = Extract<
  LockableField,
  'hair' | 'eyes' | 'face' | 'distinctive_marks' | 'accessories' | 'clothing'
>;

type CardLook = CharacterCard['visual'];
type Visual = CreatorModel['visual'];

/** The answer of `GET /look`: the model can read a picture, it was not downloaded, or its service does not answer. */
export type LookState = 'ready' | 'missing' | 'unavailable';

/**
 * The answer of `POST /look`. `fields` holds what was read, in card order, and is empty unless `people` is `one`; a
 * field that is not in it has an empty text and no tag. The texts are in the language that was asked for. The committed
 * OpenAPI document does not hold the route.
 */
export interface LookReading {
  readonly people: 'one' | 'none' | 'several';
  readonly fields: readonly LookField[];
  readonly visual: Pick<CardLook, LookField | 'usual_outfit_en'> & {
    readonly identity_en: Pick<
      CardLook['identity_en'],
      'hair_color' | 'hair_length' | 'hairstyle' | 'eye_color' | 'skin' | 'face' | 'marks' | 'accessories'
    >;
  };
}

/** What `withLook` did with a reading. */
export interface AppliedLook {
  readonly form: CreatorModel;
  /** The fields that changed. */
  readonly filled: readonly LookField[];
}

/** What a picture writes in the form for one field: its text and its tags, which always go together. */
type LookPart = (read: LookReading['visual'], now: Visual) => readonly [text: Partial<Visual>, tags: Partial<Visual>];

const PARTS: Readonly<Record<LookField, LookPart>> = {
  hair: ({ hair, identity_en: read }) => [
    { hair },
    { hairColor: read.hair_color ?? '', hairLength: read.hair_length ?? '', hairstyle: [...read.hairstyle] },
  ],
  eyes: ({ eyes, identity_en: read }) => [{ eyes }, { eyeColor: read.eye_color ?? '' }],
  face: ({ face, identity_en: read }, now) => [
    { face: withFacePhrase(now.face, face, faceKinds(read)) },
    faceTags(read, now),
  ],
  distinctive_marks: ({ distinctive_marks: distinctiveMarks, identity_en: { marks } }) => [
    { distinctiveMarks },
    { marks: [...marks] },
  ],
  accessories: ({ accessories, identity_en: read }) => [{ accessories }, { accessoryTags: [...read.accessories] }],
  clothing: ({ clothing, usual_outfit_en: outfit }) => [{ clothing }, { usualOutfit: [...outfit] }],
};

/** What each face tag that a picture can give tells of. The other face tags describe its shape, which is never read. */
const FACE_TAG_KIND: ReadonlyMap<string, FaceKind> = new Map([
  ['freckles', 'freckles'],
  ['beard', 'beard'],
  ['stubble', 'beard'],
  ['goatee', 'beard'],
  ['mustache', 'beard'],
]);

/**
 * Lays `reading` over `form`: the text and the tags of each field that was read take the place of those in the form.
 * The face alone holds several things in one text, so it keeps what the picture does not tell: its shape, and the skin,
 * the freckles or the beard that were not read. A locked field stays, and so does the hair of the form when the picture
 * has no colour for it, because hair without a colour says less than the one it would replace.
 *
 * Over a form a field is left out when it has the text and the tags of the picture already. When only the text is
 * another one, both are written, and the server translates the new text again (ADR 0110).
 *
 * Over a `draft`, which the model has just written with the look in front of it, the tags of the picture are enough:
 * the text that the model wrote with them can say more. A length of the hair that the picture does not tell is the
 * model's to add.
 */
export function withLook(form: CreatorModel, reading: LookReading, over: 'form' | 'draft' = 'form'): AppliedLook {
  const now = form.visual;
  const filled: LookField[] = [];
  let visual = now;
  for (const field of reading.fields) {
    const [text, tags] = PARTS[field](reading.visual, now);
    const unread = tags.hairLength === '' ? { hairLength: now.hairLength } : {};
    const told = over === 'draft' ? { ...tags, ...unread } : { ...text, ...tags };
    const stays = now.lockedFields.includes(field) || (field === 'hair' && hasNoColour(reading) && hasHair(now));
    if (!stays && !isSame(told, now)) {
      visual = { ...visual, ...text, ...tags };
      filled.push(field);
    }
  }
  return { form: { ...form, visual }, filled };
}

/**
 * Returns the card paths of `proposed`, the ones that the model filled in, without those that a picture changed between
 * `before` and `after`. The face stays among them, since a picture tells only a part of it.
 */
export function stillProposed(
  proposed: readonly string[],
  before: CreatorModel,
  after: CreatorModel,
): readonly string[] {
  const [written, changed] = [toCard(before), toCard(after)];
  return proposed.filter((path) => path.endsWith('.face') || valueAt(written, path) === valueAt(changed, path));
}

/** The value of `card` at a dotted path, as text to compare. */
function valueAt(card: unknown, path: string): string {
  const value = path.split('.').reduce((at, key) => (at as Record<string, unknown> | undefined)?.[key], card);
  return JSON.stringify(value);
}

/** Why `reading` can fill nothing, or null when it can. */
export function emptyReason(reading: LookReading): TextKey | null {
  if (reading.people !== 'one') {
    return reading.people === 'several' ? 'look.several' : 'look.none';
  }
  return reading.fields.length === 0 ? 'look.nothing' : null;
}

/** Says what `withLook` did with `reading`, for the user to check. */
export function appliedText({ form, filled }: AppliedLook, reading: LookReading, translator: Translator): string {
  const { lockedFields, clothing, usualOutfit, extra } = form.visual;
  const isLocked = (field: LookField): boolean => lockedFields.includes(field);
  const names = (fields: readonly LookField[]): string =>
    fields
      .flatMap((field) => namesOf(field, reading))
      .map((key) => translator.t(key))
      .join(', ');
  const changed = filled.length > 0;
  const hairIn = filled.includes('hair');
  const hairStays = hasNoColour(reading) && !hairIn && !isLocked('hair');
  const locked = reading.fields.filter(isLocked);
  const noClothes = !reading.fields.includes('clothing') && !isLocked('clothing');
  const hasClothes = clothing.trim() !== '' || usualOutfit.length > 0;
  const sentences = [
    changed && translator.t('look.filled', { fields: names(filled) }),
    hairIn && reading.visual.identity_en.hair_length === null && translator.t('look.noLength'),
    !changed && !hairStays && locked.length === 0 && translator.t('look.same'),
    hairStays && translator.t('look.hairStays'),
    locked.length > 0 && translator.t('look.locked', { fields: names(locked) }),
    noClothes && translator.t(hasClothes ? 'look.clothesStay' : 'look.noClothes'),
    changed && extra.length > 0 && translator.t('look.freeTags', { tags: extra.join(', ') }),
  ];
  return sentences.filter(Boolean).join(' ');
}

/** The words of `reading`, a sentence for each field. */
export function lookWords({ fields, visual }: LookReading): string {
  return fields.map((field) => visual[field]).join(' ');
}

/** The names of what was read for `field`. The face is named by what the picture tells of it. */
function namesOf(field: LookField, { visual: { identity_en: read } }: LookReading): readonly TextKey[] {
  if (field !== 'face') {
    return [`look.field.${field}`];
  }
  const names: readonly [TextKey, boolean][] = [
    ['look.field.skin', read.skin !== null],
    ['look.field.freckles', read.face.includes('freckles')],
    ['look.field.beard', read.face.some((tag) => tag !== 'mustache' && FACE_TAG_KIND.get(tag) === 'beard')],
    ['look.field.mustache', read.face.includes('mustache')],
  ];
  return names.filter(([, there]) => there).map(([name]) => name);
}

/** Whether `now` holds `values` already. The order of the tags in a slot does not count. */
function isSame(values: Partial<Visual>, now: Visual): boolean {
  const comparable = (value: unknown): string =>
    JSON.stringify(Array.isArray(value) ? [...(value as unknown[])].sort() : value);
  return Object.entries(values).every(([key, value]) => comparable(value) === comparable(now[key as keyof Visual]));
}

/** Whether the picture tells something of the hair and not its colour, as a drawing in black and white does. */
function hasNoColour(reading: LookReading): boolean {
  return reading.fields.includes('hair') && reading.visual.identity_en.hair_color === null;
}

function hasHair({ hair, hairColor, hairLength, hairstyle }: Visual): boolean {
  return [hair.trim(), hairColor, hairLength, ...hairstyle].some(Boolean);
}

/** The kinds of what the picture tells of the face. */
function faceKinds(read: LookReading['visual']['identity_en']): readonly FaceKind[] {
  const kinds = read.face.map((tag) => FACE_TAG_KIND.get(tag)).filter((kind) => kind !== undefined);
  return read.skin === null ? kinds : ['skin', ...kinds];
}

/** The skin, and the face tags with those that were read in place of the ones of the same kinds, up to a full slot. */
function faceTags(read: LookReading['visual']['identity_en'], now: Visual): Partial<Visual> {
  const kinds = faceKinds(read);
  const others = now.faceTags.filter((tag) => !kinds.some((kind) => kind === FACE_TAG_KIND.get(tag)));
  return {
    skin: read.skin ?? now.skin,
    faceTags: [...others.slice(0, MAX_SLOT_TAGS - read.face.length), ...read.face],
  };
}
