// How a length of sound is written: minutes and seconds.

/** `ms` as `m:ss`, such as `0:07` or `2:30`. Rounded down, so the last second of a sound shows its whole length. */
export function soundTime(ms: number): string {
  const seconds = Math.floor(Math.max(0, ms) / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
}
