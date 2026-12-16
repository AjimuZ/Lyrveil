import { LANGUAGE_STORAGE_KEY, isInterfaceLanguage, readLanguagePreference, writeLanguagePreference } from './language';

/** A storage that holds one value, or throws on every access when `broken`. */
function storage(value: string | null, broken = false): Storage {
  const fail = (): never => {
    throw new Error('blocked');
  };
  let held = value;
  return {
    getItem: (key: string) => (broken ? fail() : key === LANGUAGE_STORAGE_KEY ? held : null),
    setItem: (_key: string, next: string) => (broken ? fail() : void (held = next)),
  } as Storage;
}

describe('interface language preference', () => {
  it('reads English or Italian, and falls back to Italian for anything else', () => {
    expect(readLanguagePreference(storage('en'))).toBe('en');
    expect(readLanguagePreference(storage('it'))).toBe('it');
    expect(readLanguagePreference(storage(null))).toBe('it');
    expect(readLanguagePreference(storage('fr'))).toBe('it');
    expect(readLanguagePreference(storage('en', true))).toBe('it');
    expect(readLanguagePreference(undefined)).toBe('it');
  });

  it('stores a language, and reports a storage that refuses it', () => {
    const held = storage(null);
    expect(writeLanguagePreference(held, 'en')).toBe(true);
    expect(readLanguagePreference(held)).toBe('en');
    expect(writeLanguagePreference(storage(null, true), 'en')).toBe(false);
    expect(writeLanguagePreference(null, 'en')).toBe(false);
  });

  it('knows only the two interface languages', () => {
    expect(['it', 'en', 'fr', '', null].map(isInterfaceLanguage)).toEqual([true, true, false, false, false]);
  });
});
