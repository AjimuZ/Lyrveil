import { startsGroup } from './message-group';

const user = { author: 'user' } as const;
const system = { author: 'system' } as const;
const alba = { author: 'character', character_id: 'ch1' } as const;
const dario = { author: 'character', character_id: 'ch2' } as const;

describe('startsGroup', () => {
  it('opens a run on the first message, under a new day and when the author changes', () => {
    expect(startsGroup(undefined, alba, false)).toBe(true);
    expect(startsGroup(alba, alba, true)).toBe(true);
    expect(startsGroup(user, alba, false)).toBe(true);
    expect(startsGroup(alba, system, false)).toBe(true);
  });

  it('continues a run of the same author on the same day', () => {
    expect(startsGroup(alba, alba, false)).toBe(false);
    expect(startsGroup(user, { author: 'user', character_id: null }, false)).toBe(false);
  });

  it('tells the characters of a group apart (T-GRP-10)', () => {
    expect(startsGroup(alba, dario, false)).toBe(true);
    expect(startsGroup(dario, dario, false)).toBe(false);
  });
});
