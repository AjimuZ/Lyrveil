// What the photo viewer shows of one photo, whichever screen opens it.
import { Translator } from '../../core/i18n/translator';
import { dayKey, formatClock, formatDayLabel, relativeDay } from '../conversation/day-label';

/** One photo of the viewer. `url` is the original; the grid and the bubbles show thumbnails. */
export interface ViewerPhoto {
  readonly id: string;
  readonly url: string;
  readonly alt: string;
  /** Who is in it, the title of the viewer, with the picture beside it (null shows the initial). */
  readonly name: string;
  readonly avatarUrl: string | null;
  /** When it was made, in words (`photoMoment`). */
  readonly when: string;
  /** What it was made for, beside the time; empty where it is always the same. */
  readonly kind: string;
  /** The name **Salva** proposes. */
  readonly fileName: string;
}

/** When a photo was made: **Oggi, 22:13**, **Ieri, 22:13** or the weekday and date, with the time. Empty without a date. */
export function photoMoment(iso: string, now: Date, translator: Translator): string {
  const clock = formatClock(iso, translator.locale());
  if (clock === '') {
    return '';
  }
  const near = relativeDay(iso, now);
  const day =
    near === null
      ? formatDayLabel(iso, now, translator.locale())
      : translator.t(near === 'today' ? 'conv.day.today' : 'conv.day.yesterday');
  return translator.t('gallery.meta.when', { day, time: clock });
}

/** The file name of a saved photo: its day and the start of its id. Every drawn original is a PNG. */
export function photoFileName(id: string, iso: string): string {
  return ['lyrveil', dayKey(iso), id.slice(0, 8)].filter((part) => part !== '').join('-') + '.png';
}
