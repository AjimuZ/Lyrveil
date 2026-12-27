// The `{{char}}` and `{{user}}` placeholders of a card's and a scenario's texts. The server renders them in a chat; a
// screen that shows such a text, or saves a part that no chat renders, puts the names in here.

/** The placeholders in any case and with blanks inside the braces, as the server reads them. */
const PLACEHOLDER = /\{\{\s*(char|user)\s*\}\}/gi;

/** The names that take the place of the placeholders. One that is left out stays as it is written. */
export interface PlaceholderNames {
  readonly char?: string;
  readonly user?: string;
}

/** `text` with `names` in place of its placeholders. */
export function withNames(text: string, names: PlaceholderNames): string {
  return text.replace(
    PLACEHOLDER,
    (written, kind: string) => (kind.toLowerCase() === 'char' ? names.char : names.user) ?? written,
  );
}

/** Whether one of `texts` has a place for the name of the user. */
export function namesTheUser(texts: readonly string[]): boolean {
  return texts.some((text) => withNames(text, { user: '' }) !== text);
}
