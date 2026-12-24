import { TestBed } from '@angular/core/testing';

import { Translator } from '../../core/i18n/translator';
import { photoFileName, photoMoment } from './photo.model';

describe('photo', () => {
  it('is saved under its day and the start of its id', () => {
    expect(photoFileName('0199aabb-ccdd-7000-8000-000000000000', '2026-11-07T12:00:00.000Z')).toBe('lyrveil-2026-11-07-0199aabb.png');
    expect(photoFileName('0199aabb-ccdd', 'no date')).toBe('lyrveil-0199aabb.png');
  });

  it('says when it was made with the word of a near day, and nothing without a date', () => {
    const translator = TestBed.inject(Translator);
    const now = new Date(2026, 10, 7, 22, 30);
    const at = (day: number): string => new Date(2026, 10, day, 21, 5).toISOString();
    expect(photoMoment(at(7), now, translator)).toBe('Oggi, 21:05');
    expect(photoMoment(at(6), now, translator)).toBe('Ieri, 21:05');
    expect(photoMoment(at(2), now, translator)).toMatch(/2 novembre.*, 21:05$/i);
    expect(photoMoment('no date', now, translator)).toBe('');
  });
});
