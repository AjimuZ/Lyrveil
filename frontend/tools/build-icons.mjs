// Builds the Obsidian Bloom 2 icon sprite from the pinned lucide-static package, and checks it is up to date.
//
// Usage: node tools/build-icons.mjs build | check.
//   build  writes src/assets/icons/sprite.svg and src/app/shared/ui/icon-names.ts from REQUIRED_ICONS.
//   check  writes nothing; exit status 1 when an icon is missing or invalid, when the installed lucide-static is not
//          the version package.json pins, or when a built file differs from what the package gives.
// The output depends on REQUIRED_ICONS and the package only (sorted names, no timestamp), so building twice gives
// identical files. Only the icons listed here reach the sprite; the rest of lucide-static stays in node_modules.
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

/** The npm package the icons come from (ISC, with a part derived from Feather under MIT). */
export const PACKAGE = 'lucide-static';
/** Folder of the package's one-file-per-icon SVGs, relative to the frontend folder. */
export const SOURCE_DIR = 'node_modules/lucide-static/icons';
/** The SVG sprite: one <symbol> per required icon, referenced as sprite.svg#name. */
export const SPRITE_FILE = 'src/assets/icons/sprite.svg';
/** The TypeScript union of icon names, so a template cannot name an icon the sprite lacks. */
export const NAMES_FILE = 'src/app/shared/ui/icon-names.ts';

/**
 * The Lucide names the app draws, now or in the later steps of P13 (from the approved prototype). Keep it to icons
 * with a real use: an icon for a control Lyrveil does not have stays out of the sprite.
 */
export const REQUIRED_ICONS = [
  // Navigation, shell and status block.
  'message-square-more', 'users', 'book-open', 'globe', 'image', 'settings', 'bell', 'info', 'gpu',
  'message-square-text', 'scroll-text', 'panel-right',
  // Chat list, row menu and phone app bar.
  'search', 'plus', 'message-square-plus', 'pin', 'pin-off', 'ellipsis-vertical', 'archive', 'trash-2', 'x',
  'upload', 'user-plus', 'download', 'check', 'chevron-down',
  // Conversation: header, find bar, message tools, warnings and composer.
  'arrow-left', 'user-round', 'brain', 'chevron-up', 'chevron-left', 'chevron-right', 'copy', 'pencil', 'refresh-cw',
  'triangle-alert', 'image-plus', 'send-horizontal', 'check-check', 'bookmark',
  // Voice messages: the player, the recorder and the voice of the character.
  'play', 'pause', 'mic', 'square', 'volume-2',
  // Details panel.
  'maximize-2', 'smile', 'target', 'clock', 'lock', 'languages', 'users-round', 'activity', 'heart',
  // Toasts.
  'circle-alert', 'circle-check',
  // Settings, Modelli AI, Risorse AI and Le tue persone.
  'bug', 'cpu', 'microchip', 'memory-stick', 'hard-drive', 'hourglass', 'sliders-horizontal', 'book-user',
];

/** The attributes every Lucide icon carries on its <svg>; the sprite puts them on each <symbol>. */
export const SYMBOL_ATTRIBUTES = {
  viewBox: '0 0 24 24',
  fill: 'none',
  stroke: 'currentColor',
  'stroke-width': '2',
  'stroke-linecap': 'round',
  'stroke-linejoin': 'round',
};

const NAME = /^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$/;
const SHAPES = new Set(['path', 'circle', 'rect', 'line', 'polyline', 'polygon', 'ellipse']);
const GEOMETRY = new Set(['d', 'cx', 'cy', 'r', 'rx', 'ry', 'x', 'y', 'x1', 'x2', 'y1', 'y2', 'width', 'height', 'points']);
/** Paint attributes a shape may carry: only currentColor, or none. Any other color would break the one-color rule. */
const PAINT = new Set(['fill', 'stroke']);
const PAINT_VALUES = new Set(['currentColor', 'none']);

/** Parses `a="b" c="d"` into [[name, value]], in order. Throws on text that is not a quoted attribute list. */
function parseAttributes(text, where) {
  const attributes = [];
  const rest = text.replace(/([a-zA-Z][a-zA-Z0-9:-]*)\s*=\s*"([^"]*)"/g, (_, name, value) => {
    attributes.push([name, value]);
    return '';
  });
  if (rest.trim() !== '') {
    throw new Error(`${where}: unexpected markup "${rest.trim()}"`);
  }
  return attributes;
}

/**
 * Parses one lucide-static icon file. The root <svg> must carry SYMBOL_ATTRIBUTES; its children must be plain shapes
 * with geometry and, at most, currentColor or none as paint. Throws an Error naming the icon and the problem otherwise.
 * Returns { name, shapes } where shapes is the normalized children markup.
 */
export function parseIcon(name, text) {
  if (!NAME.test(name)) {
    throw new Error(`${name}: icon names are lowercase words joined by hyphens`);
  }
  const body = text.replace(/<!--[\s\S]*?-->/g, '').trim();
  const root = /^<svg\b([^>]*)>([\s\S]*)<\/svg>$/.exec(body);
  if (!root) {
    throw new Error(`${name}: not a single <svg> element`);
  }
  const rootAttributes = Object.fromEntries(parseAttributes(root[1], name));
  for (const [attribute, value] of Object.entries(SYMBOL_ATTRIBUTES)) {
    if (rootAttributes[attribute] !== value) {
      throw new Error(`${name}: expected ${attribute}="${value}" on <svg>, found "${rootAttributes[attribute] ?? ''}"`);
    }
  }
  const shapes = [];
  const rest = root[2].replace(/<([a-z]+)\b([^>]*?)\/>/g, (_, tag, attributeText) => {
    if (!SHAPES.has(tag)) {
      throw new Error(`${name}: <${tag}> is not a plain shape`);
    }
    const attributes = parseAttributes(attributeText, name);
    for (const [attribute, value] of attributes) {
      if (PAINT.has(attribute)) {
        if (!PAINT_VALUES.has(value)) {
          throw new Error(`${name}: ${attribute}="${value}" is a color other than currentColor`);
        }
      } else if (!GEOMETRY.has(attribute)) {
        throw new Error(`${name}: attribute ${attribute} on <${tag}> is not geometry or paint`);
      }
    }
    shapes.push(`<${tag} ${attributes.map(([key, value]) => `${key}="${value}"`).join(' ')}/>`);
    return '';
  });
  if (rest.trim() !== '') {
    throw new Error(`${name}: unexpected content "${rest.trim().slice(0, 40)}"`);
  }
  if (shapes.length === 0) {
    throw new Error(`${name}: the icon is empty`);
  }
  return { name, shapes: shapes.join('') };
}

/**
 * The license text of the package as an XML comment body: the dash rules between its parts become blank lines,
 * because "--" may not appear inside a comment. The sprite ships, so its license travels with it.
 */
export function licenseComment(text) {
  const body = text
    .replace(/\r\n/g, '\n')
    .split('\n')
    .map((line) => (/^-+$/.test(line.trim()) ? '' : line.trimEnd()))
    .join('\n')
    .trim();
  if (body.includes('--')) {
    throw new Error(`${PACKAGE}: its license text holds "--", which an SVG comment cannot carry`);
  }
  return body;
}

/** The sprite text for icons already sorted by name. */
export function buildSprite(icons, version, license) {
  const attributes = Object.entries(SYMBOL_ATTRIBUTES)
    .map(([key, value]) => `${key}="${value}"`)
    .join(' ');
  const symbols = icons.map(({ name, shapes }) => `  <symbol id="${name}" ${attributes}>${shapes}</symbol>`);
  return [
    '<svg xmlns="http://www.w3.org/2000/svg">',
    `  <!-- Lucide icons from ${PACKAGE} ${version}, built by tools/build-icons.mjs. Do not edit by hand.`,
    '',
    license,
    '  -->',
    ...symbols,
    '</svg>',
    '',
  ].join('\n');
}

/** The TypeScript module text with the union of icon names. */
export function buildNames(icons) {
  return [
    '// Generated by tools/build-icons.mjs from lucide-static. Do not edit by hand: run "node tools/build-icons.mjs build".',
    '',
    '/** The name of an icon of the sprite: a Lucide icon name. */',
    'export type IconName =',
    ...icons.map(({ name }, index) => `  | '${name}'${index === icons.length - 1 ? ';' : ''}`),
    '',
  ].join('\n');
}

/**
 * Reads the pinned package under root. Throws when it is missing or its version is not the exact version that the
 * frontend's package.json pins, so a stray install cannot change the sprite silently.
 */
export function readPackage(root) {
  const pinned = JSON.parse(readFileSync(join(root, 'package.json'), 'utf8')).dependencies?.[PACKAGE];
  if (!pinned || !/^\d+\.\d+\.\d+$/.test(pinned)) {
    throw new Error(`package.json must pin ${PACKAGE} to an exact version in dependencies`);
  }
  let installed;
  try {
    installed = JSON.parse(readFileSync(join(root, 'node_modules', PACKAGE, 'package.json'), 'utf8')).version;
  } catch {
    throw new Error(`${PACKAGE} is not installed; run "npm ci" in frontend`);
  }
  if (installed !== pinned) {
    throw new Error(`${PACKAGE} ${installed} is installed, package.json pins ${pinned}; run "npm ci" in frontend`);
  }
  const license = licenseComment(readFileSync(join(root, 'node_modules', PACKAGE, 'LICENSE'), 'utf8'));
  return { version: installed, license };
}

/** Reads and validates every required icon under root, sorted by name. Throws on a missing or invalid icon. */
export function readIcons(root, names = REQUIRED_ICONS) {
  const duplicates = names.filter((name, index) => names.indexOf(name) !== index);
  if (duplicates.length > 0) {
    throw new Error(`icons listed twice: ${duplicates.join(', ')}`);
  }
  const missing = [];
  const icons = [];
  for (const name of [...names].sort()) {
    let text;
    try {
      text = readFileSync(join(root, SOURCE_DIR, `${name}.svg`), 'utf8');
    } catch {
      missing.push(name);
      continue;
    }
    icons.push(parseIcon(name, text));
  }
  if (missing.length > 0) {
    throw new Error(`missing icons in ${PACKAGE}: ${missing.join(', ')}`);
  }
  return icons;
}

/** Returns the built files as { path relative to root: text }. */
export function buildIcons(root, names = REQUIRED_ICONS) {
  const { version, license } = readPackage(root);
  const icons = readIcons(root, names);
  return { [SPRITE_FILE]: buildSprite(icons, version, license), [NAMES_FILE]: buildNames(icons) };
}

function readNormalized(path) {
  try {
    return readFileSync(path, 'utf8').replace(/\r\n/g, '\n');
  } catch {
    return null;
  }
}

/** Every paint value in a sprite's symbols that is not currentColor or none, such as a hex color or a named color. */
export function foreignColors(sprite) {
  const markup = sprite.replace(/<!--[\s\S]*?-->/g, '');
  return [...markup.matchAll(/\b(?:fill|stroke|stop-color|color)\s*=\s*"([^"]*)"/g)]
    .map((match) => match[1])
    .filter((value) => !PAINT_VALUES.has(value));
}

/**
 * Returns one message per problem: a missing or invalid icon, a wrong package version, a color other than
 * currentColor in the committed sprite, or a built file that is missing or differs from the package.
 */
export function checkIcons(root, names = REQUIRED_ICONS) {
  let built;
  try {
    built = buildIcons(root, names);
  } catch (error) {
    return [error.message];
  }
  const problems = [];
  const committed = readNormalized(join(root, SPRITE_FILE));
  for (const color of new Set(committed === null ? [] : foreignColors(committed))) {
    problems.push(`${SPRITE_FILE} holds the color "${color}"; icons may only use currentColor`);
  }
  for (const [file, text] of Object.entries(built)) {
    const actual = readNormalized(join(root, file));
    if (actual !== text) {
      problems.push(
        `${file} is out of date with ${PACKAGE} and REQUIRED_ICONS (first difference at line ` +
          `${firstDifferingLine(actual, text)}); run "node tools/build-icons.mjs build"`,
      );
    }
  }
  return problems;
}

/** 1-based number of the first line where two texts differ, or 1 when the first text is missing. */
export function firstDifferingLine(actual, expected) {
  if (actual === null) {
    return 1;
  }
  const have = actual.split('\n');
  const want = expected.split('\n');
  const length = Math.max(have.length, want.length);
  for (let index = 0; index < length; index += 1) {
    if (have[index] !== want[index]) {
      return index + 1;
    }
  }
  return 1;
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = fileURLToPath(new URL('..', import.meta.url));
  const mode = process.argv[2];
  if (mode === 'build') {
    for (const [file, text] of Object.entries(buildIcons(root))) {
      mkdirSync(dirname(join(root, file)), { recursive: true });
      writeFileSync(join(root, file), text);
      console.log(`Wrote ${file}`);
    }
  } else if (mode === 'check') {
    const problems = checkIcons(root);
    for (const problem of problems) {
      console.error(problem);
    }
    console.log(`Icons: ${problems.length} problem(s)`);
    process.exitCode = problems.length === 0 ? 0 : 1;
  } else {
    console.error('Usage: node tools/build-icons.mjs build | check');
    process.exitCode = 2;
  }
}
