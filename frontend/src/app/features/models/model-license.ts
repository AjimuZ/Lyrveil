// What the license of a catalog model forbids, in one line of the interface language. A summary in our words
// (docs/licensing.md, Models): the license itself is one click away. A license that enters the catalog gets its line
// here; until then the dialog asks to read it.
import { TextKey } from '../../core/i18n/translator';

/** How the catalog marks a model whose author states no terms. */
const NOT_STATED = 'Not stated';

/** Models whose card adds terms of its own to the license. */
const BY_PROFILE: Readonly<Record<string, TextKey>> = {
  'noobai-xl-1.1': 'models.terms.noobai',
};

const BY_LICENSE: Readonly<Record<string, TextKey>> = {
  [NOT_STATED]: 'models.terms.notStated',
  'CreativeML-OpenRAIL-M': 'models.terms.openRail',
  'CreativeML OpenRAIL-M': 'models.terms.openRail',
  'CreativeML Open RAIL++-M': 'models.terms.openRail',
  'BigScience Open RAIL-M': 'models.terms.openRailVoice',
  'CircleStone Labs Non-Commercial License 1.2': 'models.terms.nonCommercial',
  'Apache-2.0': 'models.terms.apache',
};

/** The name of the license, or null when nothing states one. */
export function statedLicense(license: string | null): string | null {
  return license === NOT_STATED ? null : license;
}

/** The line that says what the license of the profile forbids. */
export function licenseTerms(profile: { readonly id: string; readonly license: string }): TextKey {
  return BY_PROFILE[profile.id] ?? BY_LICENSE[profile.license] ?? 'models.terms.unknown';
}
