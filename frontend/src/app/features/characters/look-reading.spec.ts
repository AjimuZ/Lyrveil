// T-CHR-25, how the look read in a picture goes into the form: which fields it fills, what stays because the picture
// does not tell it, what a lock keeps, what the model wrote well enough by itself, and what is said of it.
import { TestBed } from '@angular/core/testing';

import { Translator } from '../../core/i18n/translator';
import { CreatorModel, emptyModel } from './card-form';
import { LockableField } from './card.model';
import {
  LookField,
  LookReading,
  appliedText,
  emptyReason,
  lookWords,
  stillProposed,
  withLook,
} from './look-reading';

const FULL: LookReading = {
  people: 'one',
  fields: ['hair', 'eyes', 'face', 'distinctive_marks', 'accessories', 'clothing'],
  visual: {
    hair: 'Capelli castani, lunghi, mossi.',
    eyes: 'Occhi marroni.',
    face: 'Pelle chiara, lentiggini.',
    distinctive_marks: 'Cicatrice sulla guancia.',
    accessories: 'Occhiali.',
    clothing: 'Camicia bianca, jeans.',
    identity_en: {
      hair_color: 'brown hair',
      hair_length: 'long hair',
      hairstyle: ['wavy hair'],
      eye_color: 'brown eyes',
      skin: 'pale skin',
      face: ['freckles'],
      marks: ['scar on cheek'],
      accessories: ['glasses'],
    },
    usual_outfit_en: ['white shirt', 'jeans'],
  },
};

/** A form with a value of its own in every field of the look. */
function filledForm(lockedFields: LockableField[] = []): CreatorModel {
  const empty = emptyModel();
  return {
    ...empty,
    identity: { ...empty.identity, firstName: 'Nerea', age: '27' },
    visual: {
      ...empty.visual,
      renderStyle: 'realistic',
      subjectTag: '1girl',
      face: 'Viso ovale.',
      hair: 'Capelli neri, corti.',
      eyes: 'Occhi neri.',
      body: 'Alta.',
      clothing: 'Un cappotto.',
      accessories: 'Un anello.',
      distinctiveMarks: 'Un neo.',
      artStyle: 'Linee pulite.',
      hairColor: 'black hair',
      hairLength: 'short hair',
      eyeColor: 'black eyes',
      skin: 'tan skin',
      hairstyle: ['bangs'],
      faceTags: ['oval face'],
      bodyTags: ['tall'],
      marks: ['mole'],
      accessoryTags: ['ring'],
      extra: ['brass pendant'],
      usualOutfit: ['black coat'],
      lockedFields,
    },
  };
}

type Tags = LookReading['visual']['identity_en'];
const NO_TAGS: Tags = {
  hair_color: null,
  hair_length: null,
  hairstyle: [],
  eye_color: null,
  skin: null,
  face: [],
  marks: [],
  accessories: [],
};

/** A reading of `field` alone, with `text` and only `tags`. */
function only(field: LookField, text: string, tags: Partial<Tags>): LookReading {
  const visual = { ...FULL.visual, [field]: text, identity_en: { ...NO_TAGS, ...tags } };
  return { people: 'one', fields: [field], visual };
}

/** The form of `filledForm` with `visual` over its look. */
function formWith(visual: Partial<CreatorModel['visual']>): CreatorModel {
  const form = filledForm();
  return { ...form, visual: { ...form.visual, ...visual } };
}

describe('withLook (T-CHR-25)', () => {
  it('fills the text and the tags of every field that was read, and nothing else', () => {
    const before = filledForm();
    const { form, filled } = withLook(before, FULL);
    expect(filled).toEqual(FULL.fields);
    expect(form).toEqual({
      ...before,
      visual: {
        ...before.visual,
        hair: 'Capelli castani, lunghi, mossi.',
        hairColor: 'brown hair',
        hairLength: 'long hair',
        hairstyle: ['wavy hair'],
        eyes: 'Occhi marroni.',
        eyeColor: 'brown eyes',
        face: 'Viso ovale. Pelle chiara, lentiggini.',
        skin: 'pale skin',
        faceTags: ['oval face', 'freckles'],
        distinctiveMarks: 'Cicatrice sulla guancia.',
        marks: ['scar on cheek'],
        accessories: 'Occhiali.',
        accessoryTags: ['glasses'],
        clothing: 'Camicia bianca, jeans.',
        usualOutfit: ['white shirt', 'jeans'],
      },
    });
    // The form that came in is the one that **Torna alla scheda di prima** puts back.
    expect(before).toEqual(filledForm());
  });

  it('leaves a locked field as it is, text and tags', () => {
    const before = filledForm(['hair', 'clothing', 'body']);
    const { form, filled } = withLook(before, FULL);
    expect(filled).toEqual(['eyes', 'face', 'distinctive_marks', 'accessories']);
    const { hair, hairColor, hairLength, hairstyle, clothing, usualOutfit, lockedFields } = before.visual;
    expect(form.visual).toMatchObject({ hair, hairColor, hairLength, hairstyle, clothing, usualOutfit, lockedFields });
  });

  it('leaves the fields that were not read', () => {
    const before = filledForm();
    const { form } = withLook(before, only('eyes', 'Occhi verdi.', { eye_color: 'green eyes' }));
    expect(form.visual).toEqual({ ...before.visual, eyes: 'Occhi verdi.', eyeColor: 'green eyes' });
  });

  it('replaces the whole hair when the picture tells its colour, over a form and over a draft', () => {
    const before = formWith({ hair: 'Capelli neri, lunghi, raccolti in una coda.', hairstyle: ['ponytail'] });
    const loose = only('hair', 'Capelli castani.', { hair_color: 'brown hair' });
    for (const over of ['form', 'draft'] as const) {
      expect(withLook(before, loose, over).form.visual, over).toEqual({
        ...before.visual,
        hair: 'Capelli castani.',
        hairColor: 'brown hair',
        hairLength: '',
        hairstyle: [],
      });
    }
  });

  it('puts hair without a colour only where the form has none', () => {
    const sketch = only('hair', 'Capelli lunghi, mossi.', { hair_length: 'long hair', hairstyle: ['wavy hair'] });
    const none = { hair: '', hairColor: '', hairLength: '', hairstyle: [] };
    const written = [formWith({}), formWith({ ...none, hair: 'Rossi.' }), formWith({ ...none, hairColor: 'red hair' })];
    for (const before of written) {
      expect(withLook(before, sketch)).toEqual({ form: before, filled: [] });
      expect(withLook(before, sketch, 'draft')).toEqual({ form: before, filled: [] });
    }

    const { form, filled } = withLook(formWith(none), sketch);
    const hair = { hair: 'Capelli lunghi, mossi.', hairLength: 'long hair', hairstyle: ['wavy hair'] };
    expect(form.visual).toMatchObject({ ...hair, hairColor: '' });
    expect(filled).toEqual(['hair']);
  });

  it('replaces in the face only what the picture tells of', () => {
    const before = formWith({
      face: 'Viso squadrato, pelle scura con lentiggini, baffi sottili.',
      skin: 'dark skin',
      faceTags: ['freckles', 'mustache', 'strong jaw'],
    });
    const bearded = withLook(before, only('face', 'Barba.', { face: ['beard'] })).form.visual;
    expect(bearded).toMatchObject({
      face: 'Viso squadrato, pelle scura con lentiggini. Barba.',
      skin: 'dark skin',
      faceTags: ['freckles', 'strong jaw', 'beard'],
    });
    const pale = withLook(before, only('face', 'Pelle chiara.', { skin: 'pale skin' })).form.visual;
    expect(pale).toMatchObject({
      face: 'Viso squadrato con lentiggini, baffi sottili. Pelle chiara.',
      skin: 'pale skin',
      faceTags: ['freckles', 'mustache', 'strong jaw'],
    });
  });

  /** A look with the tags of FULL in several fields, in words of its own. */
  const inOtherWords = formWith({
    hair: 'Lunghi capelli castani e mossi, con una ciocca chiara.',
    hairColor: 'brown hair',
    hairLength: 'long hair',
    hairstyle: ['wavy hair'],
    face: 'Pelle chiarissima, piena di lentiggini.',
    skin: 'pale skin',
    faceTags: ['freckles', 'oval face'],
    usualOutfit: ['jeans', 'white shirt'],
  });

  it('writes a field of a form again when only its tags are those of the picture', () => {
    const { form, filled } = withLook(inOtherWords, FULL);
    expect(filled).toEqual(FULL.fields);
    const { hair, clothing } = FULL.visual;
    expect(form.visual).toMatchObject({ hair, clothing, face: 'Pelle chiara, lentiggini.' });
  });

  it('leaves to a draft the words that the model wrote for the tags of the picture', () => {
    const { form, filled } = withLook(inOtherWords, FULL, 'draft');
    expect(filled).toEqual(['eyes', 'distinctive_marks', 'accessories']);
    const { hair, face, faceTags, clothing, usualOutfit } = inOtherWords.visual;
    expect(form.visual).toMatchObject({ hair, face, faceTags, clothing, usualOutfit });
  });

  it('leaves to a draft the length of the hair that the picture does not tell, when the rest is the same', () => {
    const wavy = { hair_color: 'brown hair', hairstyle: ['wavy hair'] };
    const reading = only('hair', 'Capelli castani, mossi.', wavy);
    expect(withLook(inOtherWords, reading, 'draft')).toEqual({ form: inOtherWords, filled: [] });
    const { visual } = withLook(inOtherWords, reading).form;
    expect([visual.hair, visual.hairLength]).toEqual(['Capelli castani, mossi.', '']);
  });

  it('gives the same form when the same reading comes twice', () => {
    const once = withLook(filledForm(), FULL).form;
    const { form, filled } = withLook(once, FULL);
    expect(form).toEqual(once);
    expect(filled).toEqual([]);
  });

  it('keeps the tags of the face that a picture does not tell, up to what the card takes', () => {
    const { form } = withLook(formWith({ faceTags: ['round face', 'thick eyebrows', 'full lips', 'dimples'] }), FULL);
    expect(form.visual.faceTags).toEqual(['round face', 'thick eyebrows', 'full lips', 'freckles']);
  });

  it('keeps the free tags, which say what no other field can', () => {
    for (const over of ['form', 'draft'] as const) {
      expect(withLook(filledForm(), FULL, over).form.visual.extra, over).toEqual(['brass pendant']);
    }
  });

  it('names the card paths that are still those of the model', () => {
    const before = filledForm();
    const [face, faceTags] = ['visual.face', 'visual.identity_en.face'];
    const [eyes, eyeColor] = ['visual.eyes', 'visual.identity_en.eye_color'];
    const [skin, extra] = ['visual.identity_en.skin', 'visual.identity_en.extra'];
    const proposed = ['identity.first_name', 'traits', face, eyes, eyeColor, skin, faceTags, extra];
    const left = (reading: LookReading): readonly string[] =>
      stillProposed(proposed, before, withLook(before, reading, 'draft').form);
    expect(left(only('eyes', 'Occhi verdi.', { eye_color: 'green eyes' }))).toEqual(
      proposed.filter((path) => path !== eyes && path !== eyeColor),
    );
    // Some words and tags of the face are still the model's.
    expect(left(only('face', 'Pelle chiara, lentiggini.', { skin: 'pale skin', face: ['freckles'] }))).toEqual(
      proposed.filter((path) => path !== skin),
    );
    expect(stillProposed(proposed, before, before)).toEqual(proposed);
  });
});

describe('what is said of a reading (T-CHR-25)', () => {
  let translator: Translator;

  beforeEach(() => {
    translator = TestBed.inject(Translator);
  });

  it('names the reason why nothing can be filled', () => {
    const reading = (people: LookReading['people'], fields: readonly LookField[]): LookReading => ({
      ...FULL,
      people,
      fields,
    });
    expect(emptyReason(reading('several', []))).toBe('look.several');
    expect(emptyReason(reading('none', []))).toBe('look.none');
    expect(emptyReason(reading('one', []))).toBe('look.nothing');
    expect(emptyReason(reading('one', ['eyes']))).toBeNull();
  });

  /** What is said of `reading` laid over the form of `filledForm` with `visual`. */
  function said(reading: LookReading, visual: Partial<CreatorModel['visual']> = {}, over?: 'draft'): string {
    return appliedText(withLook(formWith({ extra: [], ...visual }), reading, over), reading, translator);
  }

  const LONG_BROWN = only('hair', 'Capelli castani, lunghi.', { hair_color: 'brown hair', hair_length: 'long hair' });
  const FILLED_HAIR = 'Ho compilato: capelli. Controlla che vada bene.';
  const CLOTHES_STAY = 'I vestiti non li ho riconosciuti: restano quelli della scheda.';
  const WRITE_CLOTHES = 'I vestiti non li ho riconosciuti: scrivili tu.';

  it('names the fields that were filled and those that were locked', () => {
    expect(said(FULL, { lockedFields: ['eyes', 'accessories'] })).toBe(
      'Ho compilato: capelli, pelle, lentiggini, segni particolari, vestiti. Controlla che vada bene. ' +
        'Bloccati, quindi lasciati come sono: occhi, accessori.',
    );
    expect(said({ ...FULL, fields: ['clothing'] }, { lockedFields: ['clothing'] })).toBe(
      'Bloccati, quindi lasciati come sono: vestiti.',
    );
  });

  it('names the face by what the picture tells of it', () => {
    const names: readonly [Partial<Tags>, string][] = [
      [{ skin: 'dark skin' }, 'pelle'],
      [{ face: ['stubble'] }, 'barba'],
      [{ face: ['mustache'] }, 'baffi'],
      [{ skin: 'tan', face: ['freckles', 'beard', 'mustache'] }, 'pelle, lentiggini, barba, baffi'],
    ];
    for (const [tags, name] of names) {
      const sentence = `Ho compilato: ${name}. Controlla che vada bene.`;
      expect(said(only('face', 'Testo.', tags), { lockedFields: ['clothing'] })).toBe(sentence);
    }
  });

  it('says what becomes of the clothes that were not read', () => {
    expect(said(LONG_BROWN)).toBe(`${FILLED_HAIR} ${CLOTHES_STAY}`);
    expect(said(LONG_BROWN, { clothing: '' })).toBe(`${FILLED_HAIR} ${CLOTHES_STAY}`);
    expect(said(LONG_BROWN, { clothing: ' ', usualOutfit: [] })).toBe(`${FILLED_HAIR} ${WRITE_CLOTHES}`);
    // Nobody expects clothes from the picture when they are locked.
    expect(said(LONG_BROWN, { lockedFields: ['clothing'] })).toBe(FILLED_HAIR);
  });

  it('asks for the length of the hair that it wrote without one', () => {
    const brown = only('hair', 'Capelli castani.', { hair_color: 'brown hair' });
    const noLength = 'La lunghezza dei capelli non si vede: aggiungila tu.';
    expect(said(brown)).toBe(`${FILLED_HAIR} ${noLength} ${CLOTHES_STAY}`);
    // The model wrote one with the hair of the picture.
    const drafted = { hairColor: 'brown hair', hairstyle: [] };
    expect(said(brown, drafted, 'draft')).toBe(`L'aspetto della scheda è già quello dell'immagine. ${CLOTHES_STAY}`);
  });

  it('says when the hair stays, when nothing changes, and which free tags are still there', () => {
    const lockedFields: LockableField[] = ['clothing'];
    const sketch = only('hair', 'Capelli lunghi.', { hair_length: 'long hair' });
    const stays = "I capelli li ho lasciati com'erano: nell'immagine il colore non si legge.";
    expect(said(sketch, { lockedFields })).toBe(stays);
    expect(said(sketch, { lockedFields: [...lockedFields, 'hair'] })).toBe(
      'Bloccati, quindi lasciati come sono: capelli.',
    );
    const extra = ['blue streak', 'moon earring'];
    expect(said(LONG_BROWN, { lockedFields, extra })).toBe(
      `${FILLED_HAIR} Restano i tag liberi: blue streak, moon earring. Controlla che vadano ancora bene.`,
    );
    const { form } = withLook(formWith({ extra }), FULL);
    expect(said(FULL, form.visual)).toBe("L'aspetto della scheda è già quello dell'immagine.");
  });

  it('gives the words of what was read', () => {
    expect(lookWords({ ...FULL, fields: ['eyes', 'clothing'] })).toBe('Occhi marroni. Camicia bianca, jeans.');
  });
});
