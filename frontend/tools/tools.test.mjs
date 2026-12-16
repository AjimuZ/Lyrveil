// Unit tests of the build and style checks: what they report and what they let through.
import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { fileURLToPath } from 'node:url';

import { cssReferences, findWarnings, htmlReferences, isNetworkReference } from './build-strict.mjs';
import { checkCatalogs, compareCatalogs } from './check-i18n.mjs';
import {
  RETIRED_TOKENS,
  TOKEN_FILE,
  checkStyles,
  declaredTokens,
  findColorLiterals,
  findRetiredTokens,
  findSvgColorLiterals,
  findTokenReferences,
  inlineTemplates,
} from './check-styles.mjs';

test('color literals are found with their lines; tokens, color-mix, comments and strings are not', () => {
  const text = [
    '.a { color: var(--ob-text); background: color-mix(in srgb, var(--ob-primary) 10%, transparent); }',
    '/* #ffffff in a comment */ // red in a line comment',
    '.b { color: #FFF; border-color: rgba(0, 0, 0, 0.5); }',
    '.c:hover { outline: 1px solid red; content: "white"; transition: background-color 1s; }',
  ].join('\n');
  assert.deepEqual(findColorLiterals(text), [
    { line: 3, literal: '#FFF' },
    { line: 3, literal: 'rgba(' },
    { line: 4, literal: 'red' },
  ]);
});

test('declared tokens are the --ob- custom properties of the token file, outside comments', () => {
  const tokens = [
    ':root {',
    '  --ob-bg: #10101b; /* --ob-ghost: #000; */',
    '  --ob-line: color-mix(in srgb, var(--ob-text) 5%, transparent);',
    '  --other: 1px;',
    '}',
    '@media (max-width: 639px) { :root { --ob-gutter: 12px; } }',
  ].join('\n');
  assert.deepEqual([...declaredTokens(tokens)].sort(), ['--ob-bg', '--ob-gutter', '--ob-line']);
});

test('token references are every var(--ob-*) with its line; comments, strings and other prefixes are not', () => {
  const text = [
    '.a { color: var(--ob-text); padding: var( --ob-gutter , 12px); }',
    '/* var(--ob-ghost) */ // var(--ob-ghost)',
    '.b { content: "var(--ob-ghost)"; margin: var(--x); height: var(--ob-viewport-height, 100dvh); }',
    '.c { gap: var(--ob-space-#{$n}); color: var(--ob-Text); }',
  ].join('\n');
  assert.deepEqual(findTokenReferences(text), [
    { line: 1, name: '--ob-text' },
    { line: 1, name: '--ob-gutter' },
    { line: 3, name: '--ob-viewport-height' },
    { line: 4, name: '--ob-Text' },
  ]);
});

test('SVG color attributes are checked; currentColor, none, url(), bindings and other attributes pass', () => {
  const template = [
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2">',
    '  <!-- <path fill="red"/> -->',
    '  <path fill="#C4ADF3" data-fill="red" [attr.fill]="color()" d="M0 0"/>',
    "  <stop offset=\"0\" stop-color='rgb(0, 0, 0)' />",
    '  <rect fill="url(#face)" stroke="transparent" />',
    '  <circle STROKE="white" />',
    '  <path fill=#fff d="M1 1"/>',
    '</svg>',
  ].join('\n');
  assert.deepEqual(findSvgColorLiterals(template), [
    { line: 3, attribute: 'fill', literal: '#C4ADF3' },
    { line: 4, attribute: 'stop-color', literal: 'rgb(' },
    { line: 6, attribute: 'stroke', literal: 'white' },
    { line: 7, attribute: 'fill', literal: '#fff' },
  ]);
});

test('inline templates keep only the template string of a component, on its own lines', () => {
  const source = [
    "@Component({",
    "  selector: 'ob-mark',",
    '  template: `',
    '    <svg><path fill="red" /></svg>',
    '  `,',
    '})',
    'export class Mark { readonly fill = \'fill="blue"\'; }',
  ].join('\n');
  assert.deepEqual(findSvgColorLiterals(inlineTemplates(source)), [{ line: 4, attribute: 'fill', literal: 'red' }]);
  assert.deepEqual(findSvgColorLiterals(inlineTemplates("const template = { template: '<path fill=\"red\"/>' };")), []);
});

test('the app sources pass every style check rule', () => {
  assert.deepEqual(checkStyles(fileURLToPath(new URL('..', import.meta.url))), []);
});

test('the style check fails on a color literal outside the token file and passes on tokens', () => {
  const root = mkdtempSync(join(tmpdir(), 'lyrveil-styles-'));
  try {
    mkdirSync(join(root, 'src/styles'), { recursive: true });
    mkdirSync(join(root, 'src/app/shared/ui'), { recursive: true });
    writeFileSync(join(root, TOKEN_FILE), ':root { --ob-bg: #100d15; --ob-text: #fff; }\n');
    writeFileSync(join(root, 'src/app/shared/ui/good.scss'), '.a { color: var(--ob-text); border-color: transparent; }\n');
    assert.deepEqual(checkStyles(root), []);
    writeFileSync(join(root, 'src/app/shared/ui/bad.scss'), '.a {\n  color: #fff;\n}\n');
    assert.deepEqual(checkStyles(root), [
      `src/app/shared/ui/bad.scss:2: color literal #fff; use a token of ${TOKEN_FILE}`,
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('the style check fails on a token that the token file does not declare, in any stylesheet', () => {
  const root = mkdtempSync(join(tmpdir(), 'lyrveil-tokens-'));
  try {
    mkdirSync(join(root, 'src/styles'), { recursive: true });
    mkdirSync(join(root, 'src/app'), { recursive: true });
    writeFileSync(join(root, TOKEN_FILE), ':root {\n  --ob-text: #fff;\n  --ob-focus: var(--ob-lavender);\n}\n');
    writeFileSync(join(root, 'src/app/a.scss'), '.a { color: var(--ob-text); }\n.b { color: var(--ob-green); }\n');
    assert.deepEqual(checkStyles(root), [
      `src/app/a.scss:2: token --ob-green is not declared in ${TOKEN_FILE}`,
      `${TOKEN_FILE}:3: token --ob-lavender is not declared in ${TOKEN_FILE}`,
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('the style check fails on a color literal in an SVG attribute of an app template, file or inline', () => {
  const root = mkdtempSync(join(tmpdir(), 'lyrveil-svg-'));
  try {
    mkdirSync(join(root, 'src/styles'), { recursive: true });
    mkdirSync(join(root, 'src/app/shell'), { recursive: true });
    writeFileSync(join(root, TOKEN_FILE), ':root { --ob-text: #fff; }\n');
    writeFileSync(join(root, 'src/index.html'), '<svg><path fill="#fff"/></svg>\n');
    const mark = '<svg>\n  <path fill="currentColor" stroke="#D191F1"/>\n</svg>\n';
    writeFileSync(join(root, 'src/app/shell/mark.html'), mark);
    const inline = "@Component({\n  selector: 'ob-dot',\n  template: `\n    <svg><circle fill='white' /></svg>`,\n})\n";
    writeFileSync(join(root, 'src/app/shell/dot.ts'), inline);
    writeFileSync(join(root, 'src/app/shell/dot.spec.ts'), inline);
    assert.deepEqual(checkStyles(root), [
      'src/app/shell/dot.ts:4: color literal white in fill; use currentColor or a token from the stylesheet',
      'src/app/shell/mark.html:2: color literal #D191F1 in stroke; use currentColor or a token from the stylesheet',
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('retired tokens are found where declared or used; longer names, comments and strings are not', () => {
  const text = [
    ':root { --ob-px: 2px; --ob-panel-w: 430px; }',
    '.a { padding: var(--ob-space-3); transition: opacity var(--ob-dur-fast); }',
    '/* var(--ob-border) */ .b { content: "var(--ob-hover)"; background-image: var(--ob-layer-hover); }',
    '.c { width: var(--ob-panel-w); border-radius: var( --ob-radius-md ); }',
  ].join('\n');
  assert.deepEqual(findRetiredTokens(text), [
    { line: 1, name: '--ob-px', replacement: RETIRED_TOKENS.get('--ob-px') },
    { line: 2, name: '--ob-space-3', replacement: '--ob-sp-3' },
    { line: 4, name: '--ob-radius-md', replacement: '--ob-r-lg' },
  ]);
});

test('the style check refuses a retired token, even when the token file declares it again', () => {
  const root = mkdtempSync(join(tmpdir(), 'lyrveil-retired-'));
  try {
    mkdirSync(join(root, 'src/styles'), { recursive: true });
    mkdirSync(join(root, 'src/app'), { recursive: true });
    writeFileSync(join(root, TOKEN_FILE), ':root {\n  --ob-r-sm: 8px;\n  --ob-radius-sm: var(--ob-r-sm);\n}\n');
    writeFileSync(join(root, 'src/app/a.scss'), '.a { border-radius: var(--ob-r-sm); }\n.b { gap: var(--ob-space-2); }\n');
    assert.deepEqual(checkStyles(root), [
      'src/app/a.scss:2: token --ob-space-2 was retired in P13.12; use --ob-sp-2',
      `${TOKEN_FILE}:3: token --ob-radius-sm was retired in P13.12; use --ob-r-sm`,
    ]);
  } finally {
    rmSync(root, { recursive: true, force: true });
  }
});

test('no retired token is declared in the real token file', () => {
  const tokens = readFileSync(fileURLToPath(new URL(`../${TOKEN_FILE}`, import.meta.url)), 'utf8');
  const declared = declaredTokens(tokens);
  assert.deepEqual([...RETIRED_TOKENS.keys()].filter((name) => declared.has(name)), []);
});

test('build warnings are the lines that say WARNING', () => {
  const output = 'Building...\n▲ [WARNING] bundle initial exceeded maximum budget.\nApplication bundle generation complete.';
  assert.deepEqual(findWarnings(output), ['▲ [WARNING] bundle initial exceeded maximum budget.']);
});

test('build warnings are found through terminal colors', () => {
  const output = '\x1b[33m▲ \x1b[43;33m[\x1b[43;30mWARNING\x1b[43;33m]\x1b[0m \x1b[1mstyle exceeded maximum budget.\x1b[0m';
  assert.deepEqual(findWarnings(output), ['▲ [WARNING] style exceeded maximum budget.']);
});

test('only references to another origin count as network loads', () => {
  for (const reference of ['https://fonts.example/a.woff2', 'http://x/y.css', '//cdn.example/f.woff2', 'ws://h/']) {
    assert.equal(isNetworkReference(reference), true, reference);
  }
  for (const reference of ['./media/inter.woff2', 'media/a.woff', '/favicon.ico', 'data:font/woff2;base64,AA', '#a']) {
    assert.equal(isNetworkReference(reference), false, reference);
  }
});

test('CSS and HTML references are extracted from url(), @import and attributes', () => {
  assert.deepEqual(cssReferences('@import "a.css"; .x { src: url(./media/a.woff2) format("woff2"), url("b.woff"); }'), [
    'a.css',
    './media/a.woff2',
    'b.woff',
  ]);
  assert.deepEqual(htmlReferences('<link rel="stylesheet" href="styles-ABC.css"><script src="https://x/y.js"></script>'), [
    'styles-ABC.css',
    'https://x/y.js',
  ]);
});

test('the English catalog has the keys, kinds and placeholders of the Italian one', () => {
  assert.deepEqual(checkCatalogs(fileURLToPath(new URL('..', import.meta.url))), []);
});

test('the catalog check reports missing and extra keys, order, kinds, placeholders and empty values', () => {
  const it = { a: 'Ciao {name}', b: { one: '{count} chat', other: '{count} chat' }, c: 'Sì' };
  assert.deepEqual(compareCatalogs(it, { a: 'Hi {name}', b: { one: '{count} chat', other: '{count} chats' }, c: 'Yes' }), []);
  assert.deepEqual(compareCatalogs(it, { a: 'Hi {name}', b: { one: '{count} chat', other: '{count} chats' } }), [
    'c: missing from en',
  ]);
  assert.deepEqual(compareCatalogs(it, { c: 'Yes', a: 'Hi {name}', b: { one: 'x {count}', other: '{count}' } }), [
    'en: the keys are not in the order of it',
  ]);
  assert.deepEqual(compareCatalogs(it, { a: 'Hi', b: 'chats', c: ' ', d: 'x' }), [
    'd: in en but not in it',
    'a: placeholders {name} in it but {} in en',
    'b: plain text in one catalog and plural forms in the other',
    'c: an empty value in en',
  ]);
  assert.deepEqual(compareCatalogs({ b: { other: '{count}' } }, { b: { one: '{count}' } }), [
    'b: the plural forms in en have no "other"',
  ]);
});
