import {
  ATTACK_SECONDS,
  PARTIALS,
  SOUND_GROUPS,
  SOUND_RECIPES,
  SOUND_VOLUMES,
  SoundName,
  VOLUME_LEVELS,
  isSoundVolume,
  soundSeconds,
} from './sound-recipes';

const names = Object.keys(SOUND_RECIPES) as SoundName[];

describe('the recipes of the sound effects (T-SND-01)', () => {
  it('are short, never start with a jump and stay inside what a phone can play', () => {
    for (const name of names) {
      expect(soundSeconds(name)).toBeLessThan(0.4);
      for (const note of SOUND_RECIPES[name]) {
        expect(note.at).toBeGreaterThanOrEqual(0);
        expect(note.level).toBeGreaterThan(0);
        expect(note.level).toBeLessThanOrEqual(1);
        for (const pitch of [note.pitch, note.glideTo ?? note.pitch]) {
          expect(pitch).toBeGreaterThan(300);
          expect(pitch).toBeLessThan(2000);
        }
        // Even the shortest partial has the time to rise and to fade.
        expect(note.seconds * Math.min(...PARTIALS.map((partial) => partial.ring))).toBeGreaterThan(4 * ATTACK_SECONDS);
      }
    }
  });

  it('go beyond full scale at no volume, also if all their notes rang together', () => {
    expect(PARTIALS.reduce((sum, partial) => sum + partial.level, 0)).toBeCloseTo(1);
    const loudest = Math.max(...names.map((name) => SOUND_RECIPES[name].reduce((sum, note) => sum + note.level, 0)));
    expect(loudest * VOLUME_LEVELS.high).toBeLessThan(1);
  });

  it('rise for what comes and fall only for what goes wrong', () => {
    const falls = names.filter((name) => {
      const pitches = SOUND_RECIPES[name].flatMap((note) => [note.pitch, note.glideTo ?? note.pitch]);
      return (pitches.at(-1) ?? 0) < (pitches[0] ?? 0);
    });
    expect(falls).toEqual(['alert']);
    expect(names.filter((name) => SOUND_GROUPS[name] === 'news')).toEqual(['received', 'photo', 'arrived']);
  });

  it('knows its volumes, from the lowest to the highest', () => {
    const levels = SOUND_VOLUMES.map((volume) => VOLUME_LEVELS[volume]);
    expect(levels).toEqual([...levels].sort((a, b) => a - b));
    expect(['low', 'normal', 'loud', 'toString', null].map(isSoundVolume)).toEqual([true, true, false, false, false]);
  });
});
