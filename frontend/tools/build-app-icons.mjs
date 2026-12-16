// Draws the PNG icons of the installed web app from the favicon's butterfly, with the Chromium of the end-to-end tests.
//
// Usage: node tools/build-app-icons.mjs (after `npm ci` in tests/e2e and `npx playwright install chromium` there).
// Writes src/assets/app-icons/: apple-touch-icon.png (180 px, the icon iOS puts on the Home Screen) and icon-192.png and
// icon-512.png (the manifest's icons, also usable as maskable). iOS reads no SVG icon, so these are drawn once and
// committed; run the script again only when favicon.svg changes. The butterfly fills 62 % of the square, inside the
// 80 % safe zone of a maskable icon, so no platform's rounding or mask cuts it.
import { Buffer } from 'node:buffer';
import { mkdirSync, readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const FRONTEND = join(dirname(fileURLToPath(import.meta.url)), '..');
/** The source drawing: the butterfly of lyr-brand-mark, with its colors written out. */
export const SOURCE = join(FRONTEND, 'src/assets/favicon.svg');
/** The folder angular.json copies to the site root. */
export const OUTPUT_DIR = join(FRONTEND, 'src/assets/app-icons');
/** The icon background: --ob-bg of styles/tokens.scss, the color the app opens on. */
export const BACKGROUND = '#10101B';
/** The part of the square the butterfly fills. */
export const MARK_SHARE = 0.62;
/** File name and side in pixels of each icon. */
export const ICONS = [
  { file: 'apple-touch-icon.png', size: 180 },
  { file: 'icon-192.png', size: 192 },
  { file: 'icon-512.png', size: 512 },
];

// Playwright is a dependency of the end-to-end package, not of the app, so it is loaded from there.
const requireFromE2e = createRequire(join(FRONTEND, '../tests/e2e/package.json'));
const { chromium } = requireFromE2e('@playwright/test');

const svg = readFileSync(SOURCE, 'utf8');
const source = `data:image/svg+xml;base64,${Buffer.from(svg).toString('base64')}`;
mkdirSync(OUTPUT_DIR, { recursive: true });

const browser = await chromium.launch();
try {
  for (const { file, size } of ICONS) {
    const page = await browser.newPage({ viewport: { width: size, height: size }, deviceScaleFactor: 1 });
    const mark = Math.round(size * MARK_SHARE);
    await page.setContent(
      `<body style="margin:0;display:grid;place-items:center;width:${size}px;height:${size}px;background:${BACKGROUND}">` +
        `<img src="${source}" width="${mark}" height="${mark}" alt=""></body>`,
    );
    await page.locator('img').evaluate((image) => image.decode());
    await page.screenshot({ path: join(OUTPUT_DIR, file), omitBackground: false });
    await page.close();
    console.log(`${file}: ${size} x ${size}`);
  }
} finally {
  await browser.close();
}
