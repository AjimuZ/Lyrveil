// The folding that searches and comparisons of names share.
import { fold } from './fold';

describe('fold', () => {
  it('drops the case, the accents and the outer spaces, and nothing else', () => {
    expect(fold('  Bellè Studentessa D’Arte ')).toBe('belle studentessa d’arte');
    expect(fold('Nicolò')).toBe(fold('NICOLO'));
    expect(fold('Zoë')).not.toBe(fold('Zoa'));
    expect(fold('   ')).toBe('');
  });
});
