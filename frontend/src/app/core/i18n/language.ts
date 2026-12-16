// The interface languages of ADR 0059 and the device preference that picks one: Italian, the default, or English.

/** A language the interface ships in. */
export type InterfaceLanguage = 'it' | 'en';

/** Every interface language, in the order the settings list them. */
export const INTERFACE_LANGUAGES: readonly InterfaceLanguage[] = ['it', 'en'];

/** The language used when no valid preference is stored (R-LNG-01). */
export const DEFAULT_LANGUAGE: InterfaceLanguage = 'it';

/** The BCP 47 locale of each language, for Intl formatting and plural rules. */
export const LANGUAGE_LOCALES: Readonly<Record<InterfaceLanguage, string>> = { it: 'it-IT', en: 'en-US' };

/** The browser storage key of the preference. It is per device and per browser, like the theme of a messaging app. */
export const LANGUAGE_STORAGE_KEY = 'lyrveil.language';

/** Narrows a stored value to a language; anything else, including null, is not one. */
export function isInterfaceLanguage(value: unknown): value is InterfaceLanguage {
  return value === 'it' || value === 'en';
}

/**
 * Returns the stored preference, or the default when none is stored, the value is unknown or the storage cannot be
 * read (a private window, a blocked storage). Never throws.
 */
export function readLanguagePreference(storage: Pick<Storage, 'getItem'> | null | undefined): InterfaceLanguage {
  try {
    const stored = storage?.getItem(LANGUAGE_STORAGE_KEY);
    return isInterfaceLanguage(stored) ? stored : DEFAULT_LANGUAGE;
  } catch {
    return DEFAULT_LANGUAGE;
  }
}

/** Stores the preference. Returns false when the storage refuses it, so the caller can say the choice did not stick. */
export function writeLanguagePreference(
  storage: Pick<Storage, 'setItem'> | null | undefined,
  language: InterfaceLanguage,
): boolean {
  try {
    if (storage === null || storage === undefined) {
      return false;
    }
    storage.setItem(LANGUAGE_STORAGE_KEY, language);
    return true;
  } catch {
    return false;
  }
}
