// The names in place of the placeholders of a card's and a scenario's texts.
import { namesTheUser, withNames } from './placeholders';

describe('withNames', () => {
  it('puts the names in, whatever the case and the blanks of the placeholders', () => {
    expect(withNames('{{char}} e {{ User }}: {{CHAR}}.', { char: 'Mia', user: 'Anna' })).toBe('Mia e Anna: Mia.');
    // A name is no pattern.
    expect(withNames('{{char}}', { char: '$& {{user}}', user: 'Anna' })).toBe('$& {{user}}');
  });

  it('leaves what it has no name for, and every other pair of braces', () => {
    expect(withNames('{{char}} e {{user}}', { user: 'Anna' })).toBe('{{char}} e Anna');
    expect(withNames('{{random: a}} {char} {{char}', { char: 'Mia' })).toBe('{{random: a}} {char} {{char}');
  });
});

describe('namesTheUser', () => {
  it('finds the place of the user in any of the texts', () => {
    expect(namesTheUser(['Piove.', 'Ciao {{ User }}'])).toBe(true);
    expect(namesTheUser(['{{char}} scrive.', ''])).toBe(false);
    expect(namesTheUser([])).toBe(false);
  });
});
