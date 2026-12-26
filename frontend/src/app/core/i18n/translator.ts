// Resolves interface text from the catalog of the interface language, with typed keys, placeholders and Intl plural
// rules. Italian is a chunk that main.ts loads before the app starts, so its size never delays the code of the shell;
// English is another one, loaded only when chosen (ADR 0059).
import { DOCUMENT } from '@angular/common';
import { Injectable, InjectionToken, computed, inject, signal } from '@angular/core';

import type italian from '../../../i18n/it.json';
import { DEFAULT_LANGUAGE, InterfaceLanguage, LANGUAGE_LOCALES } from './language';

/** The shape of every catalog: the Italian one is the reference, so another language must provide the same keys. */
export type Catalog = typeof italian;

/** Plural forms of one entry, by Intl plural category. `other` is required because every locale has it. */
export type PluralForms = { readonly other: string } & Partial<Readonly<Record<Intl.LDMLPluralRule, string>>>;

/** Keys of plain text entries. The compiler derives them from the catalog, so an unknown key does not build. */
export type TextKey = { [K in keyof Catalog]: Catalog[K] extends string ? K : never }[keyof Catalog];

/** Keys of entries with plural forms. */
export type PluralKey = { [K in keyof Catalog]: Catalog[K] extends PluralForms ? K : never }[keyof Catalog];

/** Values for `{name}` placeholders. Numbers are formatted for the interface locale. */
export type TextParams = Readonly<Record<string, string | number>>;

type CatalogEntries = Readonly<Record<string, string | PluralForms>>;

/**
 * The Italian catalog, the reference and the one that is always there. main.ts provides it to the app and
 * tools/spec-providers.ts to the specs: an import here would put every text in the first bundle.
 */
export const ITALIAN_CATALOG = new InjectionToken<CatalogEntries>('The Italian catalog');

/** Loads the English catalog. Its own chunk, so the Italian interface never downloads it. */
async function loadEnglish(): Promise<CatalogEntries> {
  return (await import('../../../i18n/en.json')).default;
}

const PLACEHOLDER = /\{(\w+)\}/g;

@Injectable({ providedIn: 'root' })
export class Translator {
  private readonly document = inject(DOCUMENT);
  private readonly italian = inject(ITALIAN_CATALOG);
  // Signals, so that templates reading text re-render when the catalog or the locale changes.
  private readonly entries = signal<CatalogEntries>(this.italian);
  /** The interface language in use. */
  readonly language = signal<InterfaceLanguage>(DEFAULT_LANGUAGE);
  /** The BCP 47 locale of the language in use, for Intl formatting. */
  readonly locale = computed(() => LANGUAGE_LOCALES[this.language()]);

  private readonly pluralRules = computed(() => new Intl.PluralRules(this.locale()));
  private readonly numbers = computed(() => new Intl.NumberFormat(this.locale()));

  /**
   * Switches the interface to language: loads its catalog when needed, then sets the catalog, the locale and the
   * document's `lang` together. When the English chunk cannot load it keeps Italian and rejects, so the caller can
   * say so; the app's start catches that and starts in Italian.
   */
  async use(language: InterfaceLanguage): Promise<void> {
    const entries = language === 'en' ? await loadEnglish() : this.italian;
    this.entries.set(entries);
    this.language.set(language);
    this.document.documentElement.lang = language;
  }

  /**
   * Returns the text for key with its placeholders filled from params. A placeholder without a value stays as
   * written, so a missing parameter shows instead of vanishing silently. Never throws for a typed key.
   */
  t(key: TextKey, params: TextParams = {}): string {
    const entry = this.entries()[key];
    return this.fill(typeof entry === 'string' ? entry : key, params);
  }

  /**
   * Returns the plural form of key that Intl.PluralRules selects for count in the current locale, falling back to
   * `other` when the catalog lacks that category. `{count}` receives the formatted count, unless params sets it.
   */
  plural(key: PluralKey, count: number, params: TextParams = {}): string {
    const entry = this.entries()[key];
    if (entry === undefined || typeof entry === 'string') {
      return this.fill(key, params);
    }
    const form = entry[this.pluralRules().select(count)] ?? entry.other;
    return this.fill(form, { count, ...params });
  }

  private fill(template: string, params: TextParams): string {
    return template.replace(PLACEHOLDER, (placeholder, name: string) => {
      const value = params[name];
      if (value === undefined) {
        return placeholder;
      }
      return typeof value === 'number' ? this.numbers().format(value) : value;
    });
  }
}
