// The size of a file in the words of the interface language, for the screens that show backups and models.
const MEGABYTE = 1024 ** 2;
const GIGABYTE = 1024 ** 3;

/** The size in megabytes, or in gigabytes from 1024 MB on, as Windows counts them, with at most one decimal. */
export function sizeText(bytes: number, locale: string): string {
  const [value, unit] = bytes < GIGABYTE ? [bytes / MEGABYTE, 'megabyte'] : [bytes / GIGABYTE, 'gigabyte'];
  return new Intl.NumberFormat(locale, { style: 'unit', unit, maximumFractionDigits: 1 }).format(value);
}
