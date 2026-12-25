// The start of a memory of "Ricorda questo": the words of a message, cut where they still make sense.
import { excerpt } from './remember-message';

describe('excerpt (T-MEM-34)', () => {
  it('keeps a text that fits, on one line', () => {
    expect(excerpt('  Ho un gatto.\n\nSi chiama   Briciola. ', 40)).toBe('Ho un gatto. Si chiama Briciola.');
  });

  it('ends a longer text at the last sentence that fits, or after a whole word when that keeps too little', () => {
    expect(excerpt('Uno due tre. Quattro cinque', 14)).toBe('Uno due tre.');
    expect(excerpt('Ciao! Oggi sono andata al mare', 20)).toBe('Ciao! Oggi sono…');
    expect(excerpt('aaaa bbbb cccc', 10)).toBe('aaaa bbbb…');
  });

  it('never leaves half a character', () => {
    expect(excerpt('😀😀😀😀😀', 4)).toBe('😀…');
  });
});
