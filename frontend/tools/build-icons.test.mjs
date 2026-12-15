// Unit tests of the icon build: icon validation, the pinned package, determinism, and the check that fails when the
// built icons drift, an icon is missing or a color other than currentColor appears.
import assert from 'node:assert/strict';
import { cpSync, mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import {
  NAMES_FILE,
  PACKAGE,
  REQUIRED_ICONS,
  SOURCE_DIR,
  SPRITE_FILE,
  buildIcons,
  buildNames,
  checkIcons,
  foreignColors,
  licenseComment,
  parseIcon,
  readIcons,
  readPackage,
} from './build-icons.mjs';

const ROOT = fileURLToPath(new URL('..', import.meta.url));

/** The opening tag lucide-static writes, with the attributes the sprite expects. */
const SVG_OPEN =
  '<svg class="lucide" xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" ' +
  'stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">';
const icon = (children, open = SVG_OPEN) => `<!-- @license lucide-static - ISC -->\n${open}\n  ${children}\n</svg>\n`;

/**
 * A temporary frontend folder with package.json, the required icons of the package, its LICENSE and package.json, and
 * the built files, removed after fn runs. Only the files the build reads are copied, not the whole package.
 */
function withCopy(fn) {
  const root = mkdtempSync(join(tmpdir(), 'lyrveil-icons-'));
  try {
    cpSync(join(ROOT, 'package.json'), join(root, 'package.json'));
    const packageDir = join('node_modules', PACKAGE);
    mkdirSync(join(root, SOURCE_DIR), { recursive: true });
    for (const file of ['package.json', 'LICENSE']) {
      cpSync(join(ROOT, packageDir, file), join(root, packageDir, file));
    }
    for (const name of REQUIRED_ICONS) {
      cpSync(join(ROOT, SOURCE_DIR, `${name}.svg`), join(root, SOURCE_DIR, `${name}.svg`));
    }
    for (const file of [SPRITE_FILE, NAMES_FILE]) {
      mkdirSync(dirname(join(root, file)), { recursive: true });
      cpSync(join(ROOT, file), join(root, file));
    }
    fn(root);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
}

test('an icon becomes its normalized shapes, and the root must carry the Lucide stroke attributes', () => {
  const parsed = parseIcon('plus', icon('<path d="M5 12h14" />\n  <circle cx="12" cy="12" r="10" />'));
  assert.deepEqual(parsed, { name: 'plus', shapes: '<path d="M5 12h14"/><circle cx="12" cy="12" r="10"/>' });
  assert.equal(parseIcon('dot', icon('<circle cx="1" cy="1" r="1" fill="currentColor" />')).shapes.includes('fill'), true);

  assert.throws(() => parseIcon('plus', icon('<path d="M5 12h14" />', SVG_OPEN.replace('stroke-width="2"', 'stroke-width="1.5"'))), /stroke-width="2"/);
  assert.throws(() => parseIcon('plus', icon('<path d="M5 12h14" />', SVG_OPEN.replace('0 0 24 24', '0 0 16 16'))), /viewBox/);
  assert.throws(() => parseIcon('plus', icon('')), /icon is empty/);
  assert.throws(() => parseIcon('plus', 'not svg'), /single <svg>/);
  assert.throws(() => parseIcon('plus', icon('<text x="1">a</text>')), /unexpected content/);
  assert.throws(() => parseIcon('plus', icon('<g d="M0 0" />')), /not a plain shape/);
  assert.throws(() => parseIcon('plus', icon('<path d="M0 0" style="opacity:.5" />')), /not geometry or paint/);
  assert.throws(() => parseIcon('Bad_Name', icon('<path d="M0 0" />')), /lowercase words/);
});

test('an icon fails on any color other than currentColor', () => {
  assert.throws(() => parseIcon('plus', icon('<path d="M0 0" fill="#ff0000" />')), /fill="#ff0000" is a color other than currentColor/);
  assert.throws(() => parseIcon('plus', icon('<path d="M0 0" stroke="red" />')), /stroke="red"/);
  assert.throws(() => parseIcon('plus', icon('<path d="M0 0" />', SVG_OPEN.replace('stroke="currentColor"', 'stroke="black"'))), /stroke="currentColor"/);
  assert.deepEqual(foreignColors('<svg><!-- fill="#000" --><symbol fill="none" stroke="currentColor"><path fill="rgb(0,0,0)"/></symbol></svg>'), ['rgb(0,0,0)']);
});

test('the license becomes a comment body without "--", which an SVG comment cannot hold', () => {
  assert.equal(licenseComment('ISC License\r\n\r\n---\r\n\r\nMIT  \r\n'), 'ISC License\n\n\n\nMIT');
  assert.throws(() => licenseComment('a -- b'), /cannot carry/);
});

test('the installed package is the exact version package.json pins, and every required icon exists in it', () => {
  const pinned = JSON.parse(readFileSync(join(ROOT, 'package.json'), 'utf8')).dependencies[PACKAGE];
  assert.equal(pinned, '1.92.0');
  assert.equal(readPackage(ROOT).version, pinned);
  const names = readIcons(ROOT).map((entry) => entry.name);
  assert.deepEqual(names, [...REQUIRED_ICONS].sort());
  assert.equal(new Set(REQUIRED_ICONS).size, REQUIRED_ICONS.length);
});

test('the build is deterministic and the committed icons match the package', () => {
  assert.deepEqual(buildIcons(ROOT), buildIcons(ROOT));
  assert.deepEqual(checkIcons(ROOT), []);
  const sprite = readFileSync(join(ROOT, SPRITE_FILE), 'utf8');
  assert.equal(sprite.match(/<symbol /g).length, REQUIRED_ICONS.length);
  for (const symbol of sprite.match(/<symbol [^>]*>/g)) {
    assert.match(
      symbol,
      /viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/,
    );
  }
  assert.match(sprite, /lucide-static 1\.92\.0/);
  assert.match(sprite, /ISC License/);
  assert.match(sprite, /Cole Bemis/);
  assert.deepEqual(foreignColors(sprite), []);
  assert.equal(buildNames([{ name: 'a' }, { name: 'b' }]), [
    '// Generated by tools/build-icons.mjs from lucide-static. Do not edit by hand: run "node tools/build-icons.mjs build".',
    '',
    '/** The name of an icon of the sprite: a Lucide icon name. */',
    'export type IconName =',
    "  | 'a'",
    "  | 'b';",
    '',
  ].join('\n'));
});

test('the check fails when the sprite drifts or is missing, and when it holds another color', () => {
  withCopy((root) => {
    assert.deepEqual(checkIcons(root), []);
    rmSync(join(root, SPRITE_FILE));
    assert.equal(checkIcons(root).length, 1);
    writeFileSync(join(root, SPRITE_FILE), buildIcons(root)[SPRITE_FILE]);
    assert.deepEqual(checkIcons(root), []);

    const sprite = join(root, SPRITE_FILE);
    writeFileSync(sprite, readFileSync(sprite, 'utf8').replace('stroke="currentColor"', 'stroke="#c4adf3"'));
    const problems = checkIcons(root);
    assert.equal(problems.length, 2);
    assert.match(problems[0], /holds the color "#c4adf3"; icons may only use currentColor/);
    assert.match(problems[1], /sprite\.svg is out of date with lucide-static and REQUIRED_ICONS \(first difference at line \d+\)/);

    writeFileSync(sprite, buildIcons(root)[SPRITE_FILE]);
    const names = join(root, NAMES_FILE);
    writeFileSync(names, readFileSync(names, 'utf8').replace("  | 'x';", "  | 'x'\n  | 'y';"));
    assert.match(checkIcons(root)[0], /icon-names\.ts is out of date/);
  });
});

test('the check fails when a required icon is missing, invalid, or the installed version is not the pinned one', () => {
  withCopy((root) => {
    rmSync(join(root, SOURCE_DIR, 'settings.svg'));
    assert.match(checkIcons(root)[0], /missing icons in lucide-static: settings/);
    writeFileSync(join(root, SOURCE_DIR, 'settings.svg'), icon('<path d="M0 0" fill="#000" />'));
    assert.match(checkIcons(root)[0], /settings: fill="#000" is a color other than currentColor/);
    assert.match(checkIcons(root, ['plus', 'plus'])[0], /icons listed twice: plus/);

    const installed = join(root, 'node_modules', PACKAGE, 'package.json');
    writeFileSync(installed, JSON.stringify({ name: PACKAGE, version: '1.0.0' }));
    assert.match(checkIcons(root)[0], /lucide-static 1\.0\.0 is installed, package\.json pins 1\.92\.0/);
  });
});
