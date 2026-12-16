// Style checks of the frontend, run by `npm run lint`. Four rules, each reported as "file:line: problem":
//   1. No color literal in a stylesheet under src/: only src/styles/tokens.scss may define colors.
//   2. Every `var(--ob-*)` in a stylesheet under src/ names a custom property that tokens.scss declares, so a token can
//      be renamed or removed only together with its last use (ADR 0057).
//   3. No color literal in the `fill`, `stroke` or `stop-color` attribute of a template under src/app/, either a
//      template file (.html) or the inline `template` string of a component (.ts, specs excluded): inline SVG takes
//      `currentColor` or a token set from the component stylesheet (ADR 0057).
//   4. No stylesheet under src/, the token file included, declares or uses a retired token name: the aliases of the
//      first Obsidian Bloom names and `--ob-px`, removed in P13.12. Rule 2 alone would let an alias come back together
//      with a declaration in tokens.scss; this rule keeps the names out for good (ADR 0057).
//
// Usage: node tools/check-styles.mjs. Exit status 0 when every rule holds, 1 otherwise.
// eslint.config.mjs forbids inline `styles` and style attributes in templates, inline ones included, so stylesheets
// and SVG color attributes are the only places a color can appear in the app.
import { readFileSync, readdirSync } from 'node:fs';
import { join, relative, sep } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

/** The one stylesheet allowed to hold color literals and to declare tokens, relative to the frontend folder. */
export const TOKEN_FILE = 'src/styles/tokens.scss';

/**
 * Rule 4: retired token names and the token that replaces each one (docs/design-system.md, Color tokens). The aliases
 * kept the first palette's names working from P13.2 to P13.11; `--ob-px` was the pixel ornaments' unit.
 */
export const RETIRED_TOKENS = new Map([
  ['--ob-elevated', '--ob-surface-2'],
  ['--ob-border', '--ob-divider'],
  ['--ob-primary-hover', '--ob-layer-hover over the fill, or --ob-lavender for text'],
  ['--ob-accent', '--ob-primary'],
  ['--ob-warning', '--ob-amber'],
  ['--ob-success', '--ob-green'],
  ['--ob-control-border', '--ob-line-control'],
  ['--ob-hover', '--ob-state-hover or --ob-layer-hover'],
  ['--ob-radius-sm', '--ob-r-sm'],
  ['--ob-radius-md', '--ob-r-lg'],
  ['--ob-radius-bubble', '--ob-r-xl'],
  ['--ob-space-1', '--ob-sp-1'],
  ['--ob-space-2', '--ob-sp-2'],
  ['--ob-space-3', '--ob-sp-3'],
  ['--ob-space-4', '--ob-sp-4'],
  ['--ob-space-5', '--ob-sp-6'],
  ['--ob-space-6', '--ob-sp-8'],
  ['--ob-quick', '--ob-dur-fast'],
  ['--ob-panel', '--ob-dur-base'],
  ['--ob-shadow-overlay', '--ob-shadow-lg'],
  ['--ob-font-ui', '--ob-font-sans'],
  ['--ob-font-pixel', '--ob-font-sans'],
  ['--ob-px', 'a --ob-sp- spacing token or 1px'],
]);

/** The SVG presentation attributes whose values rule 3 checks. */
export const SVG_COLOR_ATTRIBUTES = ['fill', 'stroke', 'stop-color'];

// CSS named colors (CSS Color Module Level 4). `transparent` and `currentColor` are not literals and stay allowed.
const NAMED_COLORS = new Set(
  (
    'aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood ' +
    'cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod ' +
    'darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon ' +
    'darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray ' +
    'dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray green ' +
    'greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon ' +
    'lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon ' +
    'lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime limegreen linen ' +
    'magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue ' +
    'mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy ' +
    'oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred ' +
    'papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown ' +
    'salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow springgreen ' +
    'steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen'
  ).split(' '),
);

const HEX = /#(?:[0-9a-f]{8}|[0-9a-f]{6}|[0-9a-f]{3,4})\b/gi;
const COLOR_FUNCTION = /\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(/gi;
// A declaration's value, from the colon to the end of the declaration or block.
const DECLARATION = /[a-z-]+\s*:\s*([^;{}]+)/gi;
// A word of a value. Hyphens join, so `--ob-green` is the word `ob-green` and never the named color `green`.
const WORD = /[a-z]+(?:-[a-z]+)*/gi;
// A use of an `--ob-` custom property, and a declaration of one.
// A name built with SCSS interpolation (`--ob-space-#{$n}`) is not a whole name and is skipped. Names keep their case:
// custom properties are case-sensitive, so `var(--ob-Text)` does not use `--ob-text`.
const TOKEN_REFERENCE = /\bvar\(\s*(--ob-[a-z0-9_-]+)(?![\w#-])/gi;
const TOKEN_DECLARATION = /(?<![\w-])(--ob-[a-z0-9_-]+)\s*:/gi;
// A static attribute: not part of a longer name (`stroke-width`, `data-fill`) and not an Angular binding
// (`[attr.fill]`). The value is double-quoted, single-quoted or unquoted.
const SVG_COLOR_ATTRIBUTE = new RegExp(
  `(?<![\\w\\-.:\\[(])(${SVG_COLOR_ATTRIBUTES.join('|')})\\s*=\\s*(?:"([^"]*)"|'([^']*)'|([^\\s"'=<>\`]+))`,
  'gi',
);
// The inline `template` of a component decorator: a backtick, single-quoted or double-quoted string literal.
const INLINE_TEMPLATE = /\btemplate\s*:\s*(`(?:[^`\\]|\\.)*`|'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*")/g;

const blank = (match) => match.replace(/[^\n]/g, ' ');

/** Replaces comments and quoted strings with spaces, keeping line breaks so reported lines stay exact. */
function blankNonCode(text) {
  return text
    .replace(/\/\*[\s\S]*?\*\//g, blank)
    .replace(/(^|[^:])\/\/[^\n]*/g, (match, before) => before + blank(match.slice(before.length)))
    .replace(/"[^"\n]*"|'[^'\n]*'/g, blank);
}

function lineOf(text, index) {
  return text.slice(0, index).split('\n').length;
}

/** Returns the start index and text of every color literal in a value: hex colors, color functions, named colors. */
function colorLiteralsIn(value) {
  const found = [];
  for (const pattern of [HEX, COLOR_FUNCTION]) {
    for (const match of value.matchAll(pattern)) {
      found.push({ index: match.index, literal: match[0] });
    }
  }
  for (const word of value.matchAll(WORD)) {
    if (NAMED_COLORS.has(word[0].toLowerCase())) {
      found.push({ index: word.index, literal: word[0] });
    }
  }
  return found;
}

/**
 * Returns every color literal in a stylesheet's text as { line, literal }, in source order: hex colors, color
 * functions such as rgb( or oklch(, and named colors inside declaration values. Comments and strings are ignored.
 * color-mix( is allowed, because it only combines tokens.
 */
export function findColorLiterals(text) {
  const code = blankNonCode(text);
  const found = [];
  for (const pattern of [HEX, COLOR_FUNCTION]) {
    for (const match of code.matchAll(pattern)) {
      found.push({ index: match.index, literal: match[0] });
    }
  }
  for (const declaration of code.matchAll(DECLARATION)) {
    const valueStart = declaration.index + declaration[0].length - declaration[1].length;
    for (const word of declaration[1].matchAll(WORD)) {
      if (NAMED_COLORS.has(word[0].toLowerCase())) {
        found.push({ index: valueStart + word.index, literal: word[0] });
      }
    }
  }
  return found.sort((a, b) => a.index - b.index).map(({ index, literal }) => ({ line: lineOf(code, index), literal }));
}

/** Returns the set of `--ob-` custom properties that a stylesheet declares, outside comments and strings. */
export function declaredTokens(text) {
  return new Set(Array.from(blankNonCode(text).matchAll(TOKEN_DECLARATION), (match) => match[1]));
}

/**
 * Returns every declaration or `var()` use of a retired token in a stylesheet as { line, name, replacement }, in
 * source order. Comments and strings are ignored; `--ob-panel-w` and other longer names are not `--ob-panel`.
 */
export function findRetiredTokens(text) {
  const code = blankNonCode(text);
  const found = [];
  for (const pattern of [TOKEN_DECLARATION, TOKEN_REFERENCE]) {
    for (const match of code.matchAll(pattern)) {
      if (RETIRED_TOKENS.has(match[1])) {
        found.push({ index: match.index, name: match[1], replacement: RETIRED_TOKENS.get(match[1]) });
      }
    }
  }
  return found
    .sort((a, b) => a.index - b.index)
    .map(({ index, name, replacement }) => ({ line: lineOf(code, index), name, replacement }));
}

/** Returns every `var(--ob-*)` of a stylesheet as { line, name }, in source order. Comments and strings are ignored. */
export function findTokenReferences(text) {
  const code = blankNonCode(text);
  return Array.from(code.matchAll(TOKEN_REFERENCE), (match) => ({
    line: lineOf(code, match.index),
    name: match[1],
  }));
}

/**
 * Returns every color literal in a static `fill`, `stroke` or `stop-color` attribute of a template as
 * { line, attribute, literal }, in source order. HTML comments are ignored, and so are `url(...)` references to a
 * gradient or pattern, whose ids may look like hex colors. `none`, `currentColor`, `transparent` and bindings pass.
 */
export function findSvgColorLiterals(text) {
  const code = text.replace(/<!--[\s\S]*?-->/g, blank);
  const found = [];
  for (const match of code.matchAll(SVG_COLOR_ATTRIBUTE)) {
    const value = (match[2] ?? match[3] ?? match[4]).replace(/url\([^)]*\)/gi, blank);
    for (const { literal } of colorLiteralsIn(value)) {
      found.push({ line: lineOf(code, match.index), attribute: match[1].toLowerCase(), literal });
    }
  }
  return found;
}

/**
 * Returns the text of a component source file with everything but its inline `template` strings blanked, keeping line
 * breaks, so findSvgColorLiterals reports the lines of the .ts file. A file without `@Component(` gives only blanks.
 */
export function inlineTemplates(text) {
  if (!text.includes('@Component(')) {
    return blank(text);
  }
  let kept = blank(text);
  for (const match of text.matchAll(INLINE_TEMPLATE)) {
    const start = match.index + match[0].length - match[1].length;
    kept = kept.slice(0, start) + match[1] + kept.slice(start + match[1].length);
  }
  return kept;
}

/** Returns the source files under root/src as frontend-relative paths with forward slashes, sorted. */
function sourceFiles(root) {
  return readdirSync(join(root, 'src'), { recursive: true })
    .map((entry) => relative(root, join(root, 'src', entry)).split(sep).join('/'))
    .sort();
}

/** Returns "file:line: problem" for every breach of the four rules in the sources under root/src. */
export function checkStyles(root) {
  const failures = [];
  const files = sourceFiles(root);
  let declared = new Set();
  try {
    declared = declaredTokens(readFileSync(join(root, TOKEN_FILE), 'utf8'));
  } catch {
    failures.push(`${TOKEN_FILE}: the token file is missing`);
  }
  for (const name of files.filter((file) => /\.(s?css)$/.test(file))) {
    const text = readFileSync(join(root, name), 'utf8');
    if (name !== TOKEN_FILE) {
      for (const { line, literal } of findColorLiterals(text)) {
        failures.push(`${name}:${line}: color literal ${literal}; use a token of ${TOKEN_FILE}`);
      }
    }
    const retired = findRetiredTokens(text);
    for (const { line, name: token } of findTokenReferences(text)) {
      if (!declared.has(token) && !RETIRED_TOKENS.has(token)) {
        failures.push(`${name}:${line}: token ${token} is not declared in ${TOKEN_FILE}`);
      }
    }
    for (const { line, name: token, replacement } of retired) {
      failures.push(`${name}:${line}: token ${token} was retired in P13.12; use ${replacement}`);
    }
  }
  const isTemplateSource = (file) =>
    file.startsWith('src/app/') && (file.endsWith('.html') || (file.endsWith('.ts') && !file.endsWith('.spec.ts')));
  for (const name of files.filter(isTemplateSource)) {
    const text = readFileSync(join(root, name), 'utf8');
    const template = name.endsWith('.ts') ? inlineTemplates(text) : text;
    for (const { line, attribute, literal } of findSvgColorLiterals(template)) {
      failures.push(
        `${name}:${line}: color literal ${literal} in ${attribute}; use currentColor or a token from the stylesheet`,
      );
    }
  }
  return failures;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = fileURLToPath(new URL('..', import.meta.url));
  const failures = checkStyles(root);
  for (const failure of failures) {
    console.error(failure);
  }
  console.log(
    `Style check: ${failures.length} problem(s): color literals outside ${TOKEN_FILE}, undeclared --ob- tokens, ` +
      `color literals in SVG ${SVG_COLOR_ATTRIBUTES.join(', ')} attributes, and retired token names`,
  );
  process.exitCode = failures.length === 0 ? 0 : 1;
}
