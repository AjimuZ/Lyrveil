// The bars that draw how loud a sound is: the waveform of a note and the meter of a recording.

/** The width that a bar takes, with the space after it, and the height of the drawing, in its own units. */
export const BAR_STEP = 2;
export const BARS_HEIGHT = 100;
const MIDDLE = BARS_HEIGHT / 2;
/** Half the height of a bar of silence. */
const QUIET = 3;

/**
 * The bars from `first` to `last`, not included, as the path of an SVG. Each one is a level from 0 to 100, and keeps
 * its place whatever part of them is drawn.
 */
export function barsPath(levels: readonly number[], first = 0, last = levels.length): string {
  let path = '';
  for (let bar = first; bar < last; bar += 1) {
    const half = Math.max(QUIET, Math.round(((levels[bar] ?? 0) / 100) * (MIDDLE - QUIET)));
    path += `M${bar * BAR_STEP + 1} ${MIDDLE - half}V${MIDDLE + half}`;
  }
  return path;
}
