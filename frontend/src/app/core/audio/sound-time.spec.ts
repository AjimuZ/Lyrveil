import { soundTime } from './sound-time';

describe('soundTime', () => {
  it('writes minutes and seconds, rounded down', () => {
    expect([0, 999, 7000, 18_400, 60_000, 180_000, -5].map(soundTime)).toEqual(['0:00', '0:00', '0:07', '0:18', '1:00', '3:00', '0:00']);
  });
});
