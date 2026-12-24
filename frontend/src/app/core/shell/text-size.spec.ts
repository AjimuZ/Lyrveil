import { TestBed } from '@angular/core/testing';

import { TEXT_SCALES, TEXT_SIZE_STEPS, TEXT_SIZE_STORAGE_KEY, TextSize, isTextSizeStep } from './text-size';

const applied = (): string => document.documentElement.style.getPropertyValue('--ob-text-scale');

describe('TextSize', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    localStorage.removeItem(TEXT_SIZE_STORAGE_KEY);
    document.documentElement.style.removeProperty('--ob-text-scale');
  });

  it('knows its steps, from the smallest to the largest', () => {
    const scales = TEXT_SIZE_STEPS.map((step) => TEXT_SCALES[step]);
    expect(scales).toEqual([...scales].sort((a, b) => a - b));
    expect(scales).toContain(1);
    expect(['small', 'normal', 'huge', 'toString', null].map(isTextSizeStep)).toEqual([true, true, false, false, false]);
  });

  it('applies a chosen size at once and restores it at the next start', () => {
    const size = TestBed.inject(TextSize);
    size.restore();
    expect([size.step(), applied()]).toEqual(['normal', '1']);
    expect(size.choose('larger')).toBe(true);
    expect([size.step(), applied()]).toEqual(['larger', '1.3']);

    TestBed.resetTestingModule();
    document.documentElement.style.removeProperty('--ob-text-scale');
    const next = TestBed.inject(TextSize);
    next.restore();
    expect([next.step(), applied()]).toEqual(['larger', '1.3']);
  });

  it('starts at the normal size when the stored value is unknown', () => {
    localStorage.setItem(TEXT_SIZE_STORAGE_KEY, 'huge');
    const size = TestBed.inject(TextSize);
    size.restore();
    expect(size.step()).toBe('normal');
  });

  it('uses the size until a reload when the browser refuses its storage, and says so', () => {
    const refuse = (): never => {
      throw new Error('blocked');
    };
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(refuse);
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(refuse);
    const size = TestBed.inject(TextSize);
    size.restore();
    expect(size.step()).toBe('normal');
    expect(size.choose('large')).toBe(false);
    expect([size.step(), applied()]).toEqual(['large', '1.15']);
  });
});
