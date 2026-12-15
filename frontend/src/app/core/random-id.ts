/**
 * Random identifiers that work on every origin the app is served from.
 *
 * `crypto.randomUUID` exists only in secure contexts, and the app on the home network (ADR 0053) is plain HTTP on a
 * LAN address, which is not one. `crypto.getRandomValues` exists everywhere, so the fallback builds the same RFC 4122
 * version 4 identifier from it.
 */
export function randomId(): string {
  if (typeof crypto.randomUUID === 'function') {
    return crypto.randomUUID();
  }
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, '0')).join('');
  // The version nibble is 4 and the variant's two high bits are 10.
  const variant = ((parseInt(hex.charAt(16), 16) & 0x3) | 0x8).toString(16);
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-4${hex.slice(13, 16)}-${variant}${hex.slice(17, 20)}-${hex.slice(20)}`;
}
