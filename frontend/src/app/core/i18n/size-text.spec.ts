import { sizeText } from './size-text';

/** The size with plain spaces: the browser puts one that does not break before the unit. */
const size = (bytes: number, locale: string) => sizeText(bytes, locale).replace(/\s/g, ' ');

describe('sizeText', () => {
  it('changes from megabytes to gigabytes at 1024 MB, with one decimal at most', () => {
    expect(size(1024 ** 2, 'it')).toBe('1 MB');
    expect(size(1023 * 1024 ** 2, 'it')).toBe('1023 MB');
    expect(size(1024 ** 3, 'it')).toBe('1 GB');
    expect(size(6.96 * 1024 ** 3, 'it')).toBe('7 GB');
    expect(size(7.5 * 1024 ** 3, 'en')).toBe('7.5 GB');
  });
});
