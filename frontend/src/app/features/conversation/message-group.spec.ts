import { startsGroup } from './message-group';

describe('startsGroup', () => {
  it('opens a run on the first message, under a new day and when the author changes', () => {
    expect(startsGroup(undefined, 'character', false)).toBe(true);
    expect(startsGroup('character', 'character', true)).toBe(true);
    expect(startsGroup('user', 'character', false)).toBe(true);
    expect(startsGroup('character', 'system', false)).toBe(true);
  });

  it('continues a run of the same author on the same day', () => {
    expect(startsGroup('character', 'character', false)).toBe(false);
    expect(startsGroup('user', 'user', false)).toBe(false);
  });
});
