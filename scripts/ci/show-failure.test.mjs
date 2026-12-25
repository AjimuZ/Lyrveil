// Tests how the end of a failed job's output becomes notices of the CI run.
import assert from 'node:assert/strict';
import { test } from 'node:test';

import { lastPieces, noticeCommand } from './show-failure.mjs';

test('keeps a short output whole, without colors and empty lines', () => {
  assert.deepEqual(lastPieces('\x1b[31mone\x1b[0m\r\n\r\ntwo  \n'), ['one\ntwo']);
  assert.deepEqual(lastPieces(''), []);
});

test('leaves out the tests that passed', () => {
  assert.deepEqual(lastPieces('  [+] starts 12ms\n  [-] stops 3ms\n  ✓ one\n  ok 2 [chromium]\n  x  3 [chromium]\nokay then'), [
    '  [-] stops 3ms\n  x  3 [chromium]\nokay then',
  ]);
});

test('leaves out what repeats an error', () => {
  const output = 'FAIL one\n::error file=a.spec.ts,line=1::Error\nPS>TerminatingError(): "x"\n>> TerminatingError(): "x"\n::error::[-] stops';
  assert.deepEqual(lastPieces(output), ['FAIL one\n::error::[-] stops']);
});

test('splits between lines, in order', () => {
  assert.deepEqual(lastPieces('aaa\nbbb\nccc\nddd', 8, 10), ['aaa\nbbb', 'ccc\nddd']);
});

test('drops the oldest lines when there are too many, and cuts one that does not fit', () => {
  assert.deepEqual(lastPieces('old\naaaa\nbbbb\ncccc', 5, 2), ['bbbb', 'cccc']);
  assert.deepEqual(lastPieces('abcdefgh', 5, 2), ['abcde']);
});

test('escapes what the runner would read as its own syntax', () => {
  assert.equal(noticeCommand('Unit: a, b (1/1)', '100%\nnext'), '::notice title=Unit%3A a%2C b (1/1)::100%25%0Anext');
});
