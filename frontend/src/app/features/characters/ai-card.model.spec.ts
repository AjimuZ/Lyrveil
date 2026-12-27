// T-CHR-30, what tells whether a character still is the one of the card it was written from, whether the lore of that
// card can go to it, and the picture of a card.
import { AiCardOrigin, keepsTheName, offersLore, pictureFile } from './ai-card.model';

describe('keepsTheName (T-CHR-30)', () => {
  const rows: readonly [name: string, called: string, drafted: string, kept: boolean][] = [
    ['Mia Rossi', 'Mia', 'Mia', true],
    ['Zoë Ferré', 'Zoë', 'zoe', true],
    // The nickname is what the text calls the character.
    ['Francesca Neri', 'Franci', 'Franci', true],
    ['Francesca Neri', 'Franci', 'Francesca', true],
    // The family name first, and what an author adds to a name.
    ['Tanaka Yui', 'Tanaka', 'Yui', true],
    ['Dr. Elena Voss - The cold doctor', 'Elena', 'Elena Maria', true],
    ['Mia Rossi', 'Mia', 'Sofia', false],
    // A part of a word is another name.
    ['Marianna', 'Marianna', 'Anna', false],
    ['Mia Rossi', 'Mia', '?', false],
    // The user is writing another one.
    ['Mia Rossi', 'Mia', ' ', true],
  ];

  it('takes any word of the name of the card, without its case and accents', () => {
    for (const [name, first_name, drafted, kept] of rows) {
      expect(keepsTheName({ name, first_name }, drafted), `${name} / ${drafted}`).toBe(kept);
    }
  });
});

describe('offersLore (T-CHR-30)', () => {
  it('needs the name of the card, its file and an entry', () => {
    const names = { name: 'Mia Rossi', first_name: 'Mia' };
    const origin = { ...names, file: new File(['x'], 'mia.png'), loreEntries: 3 } as unknown as AiCardOrigin;
    expect(offersLore(origin, 'Mia')).toBe(true);
    expect(offersLore(origin, 'Sofia')).toBe(false);
    expect(offersLore({ ...origin, file: null }, 'Mia')).toBe(false);
    expect(offersLore({ ...origin, loreEntries: 0 }, 'Mia')).toBe(false);
  });
});

describe('pictureFile (T-CHR-30)', () => {
  it('makes of the picture a file that can be uploaded', () => {
    const file = pictureFile({ media_type: 'image/webp', data_base64: btoa('\x89\x00\xffpixel') });
    expect([file.type, file.size]).toEqual(['image/webp', 8]);
  });
});
