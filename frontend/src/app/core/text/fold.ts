// Text without case and accents, to search in it and to compare names.

/** `text` in lower case, without accents and outer spaces: "arte" is in "Studentessa d'Arte", and "e" finds "è". */
export function fold(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase().trim();
}
