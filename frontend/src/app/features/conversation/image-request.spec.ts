import { PHASE_TEXT, progressFraction, toImageProgress } from './image-request';

describe('image progress', () => {
  it('reads the phases the backend publishes and ignores any other', () => {
    for (const phase of Object.keys(PHASE_TEXT)) {
      expect(toImageProgress({ phase, value: null, max: null })?.phase).toBe(phase);
    }
    expect(toImageProgress({ phase: 'waiting' })).toBeNull();
    expect(toImageProgress({})).toBeNull();
  });

  it('keeps the step counts only when they are non-negative numbers', () => {
    expect(toImageProgress({ phase: 'sampling', value: 14, max: 28 })).toEqual({ phase: 'sampling', value: 14, max: 28 });
    expect(toImageProgress({ phase: 'sampling', value: '14', max: -1 })).toEqual({ phase: 'sampling', value: null, max: null });
  });

  it('gives the share of the pass, clamped to 1, and none while there is no count', () => {
    expect(progressFraction({ phase: 'sampling', value: 14, max: 28 })).toBe(0.5);
    expect(progressFraction({ phase: 'refining', value: 30, max: 20 })).toBe(1);
    expect(progressFraction({ phase: 'refining', value: 0, max: 20 })).toBe(0);
    expect(progressFraction({ phase: 'loading', value: null, max: null })).toBeNull();
    expect(progressFraction({ phase: 'sampling', value: 1, max: 0 })).toBeNull();
  });
});
