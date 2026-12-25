// Puts the end of a failed job's output on the page of its CI run, as notices: the whole log of a public repository
// opens only to who has signed in. Usage: node scripts/ci/show-failure.mjs <title> <log file>
import { existsSync, readFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';

// The limits of a hosted runner: it cuts the text of a notice at 4096 characters and keeps the first ten of a step.
const NOTICE_CHARS = 4000;
const MAX_NOTICES = 10;

// eslint-disable-next-line no-control-regex
const COLORS = /\x1b\[[0-9;]*[A-Za-z]/g;
// How Pester, Playwright, Vitest and the test runner of Node.js write a test that passed.
const PASSED = /^\s*(?:\[\+\]|✓|✔|ok\s+\d+)\s/;
// What says again something that is there: the annotations of Vitest, and what a PowerShell transcript adds to an error.
const REPEATED = /^(?:::error file=|(?:PS)?>+ ?TerminatingError)/;

/**
 * Returns the last lines of `text` in pieces that each fit in a notice, the oldest first. Colors, the
 * lines of passed tests and those that repeat another go, and a line longer than a notice is cut.
 */
export function lastPieces(text, chars = NOTICE_CHARS, most = MAX_NOTICES) {
  const lines = text.replace(COLORS, '').split(/\r?\n/).map((line) => line.trimEnd().slice(0, chars));
  const pieces = [];
  let piece = [];
  let size = 0;
  for (const line of lines.filter((item) => item !== '' && !PASSED.test(item) && !REPEATED.test(item)).reverse()) {
    if (piece.length > 0 && size + line.length + 1 > chars) {
      pieces.push(piece);
      if (pieces.length === most) {
        return finish(pieces);
      }
      piece = [];
      size = 0;
    }
    piece.push(line);
    size += line.length + 1;
  }
  if (piece.length > 0) {
    pieces.push(piece);
  }
  return finish(pieces);
}

function finish(pieces) {
  return pieces.map((piece) => piece.reverse().join('\n')).reverse();
}

/** The workflow command that makes a notice of `message`. The runner reads one line, so ends of lines are escaped. */
export function noticeCommand(title, message) {
  const data = (value) => value.replaceAll('%', '%25').replaceAll('\r', '%0D').replaceAll('\n', '%0A');
  const property = (value) => data(value).replaceAll(':', '%3A').replaceAll(',', '%2C');
  return `::notice title=${property(title)}::${data(message)}`;
}

if (process.argv[1] !== undefined && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const [title = 'Failed job', file = ''] = process.argv.slice(2);
  const pieces = existsSync(file) ? lastPieces(readFileSync(file, 'utf8')) : ['No output was kept.'];
  pieces.forEach((piece, index) => console.log(noticeCommand(`${title} (${index + 1}/${pieces.length})`, piece)));
}
