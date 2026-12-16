// Small text helpers of the details: words from the server shown as labels, and short dates.
import { Translator } from '../../../core/i18n/translator';
import { relativeDay } from '../day-label';

/** `text` with its first letter uppercased in Italian: the relationship bands arrive lowercase, as sentence parts. */
export function capitalized(text: string): string {
  const first = [...text][0];
  return first === undefined ? '' : first.toLocaleUpperCase('it') + text.slice(first.length);
}

/**
 * The short day of `iso` for a list of the details: **Oggi**, **Ieri**, else day and short month ("13 dic"), with the
 * year when it is not the year of `now`. Text that is not a date gives an empty string.
 */
export function dayText(iso: string, now: Date, translator: Translator): string {
  const moment = new Date(iso);
  if (Number.isNaN(moment.getTime())) {
    return '';
  }
  const relative = relativeDay(iso, now);
  if (relative !== null) {
    return translator.t(relative === 'today' ? 'conv.day.today' : 'conv.day.yesterday');
  }
  const sameYear = moment.getFullYear() === now.getFullYear();
  return new Intl.DateTimeFormat(translator.locale(), {
    day: 'numeric',
    month: 'short',
    year: sameYear ? undefined : 'numeric',
  }).format(moment);
}
