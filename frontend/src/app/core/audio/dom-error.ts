// Why a browser API refused, which only the name of its error tells.

/** The name of what a promise of the browser rejected with, such as `NotAllowedError`; empty when it has none. */
export function errorName(failure: unknown): string {
  const name = typeof failure === 'object' && failure !== null && 'name' in failure ? failure.name : '';
  return typeof name === 'string' ? name : '';
}
