// Regenerates the README and docs screenshots (R-PUB-05) into docs/images/screenshots/ from the Compose test project.
//
// Only the original demo characters (POST /api/v1/characters/demo) and synthetic data appear: two chats with the demo
// characters whose replies are the test runtime's fake text, one made-up scenario, and the gallery's fake image
// routes of `support/images.mjs`. Run it with the test project up: `node screenshots/capture.mjs` from tests/e2e
// (LYRVEIL_TEST_HTTP_PORT overrides the port). The layouts of ADR 0057 are shot at their sizes: 1440 x 900 (sidebar,
// details docked), 1024 x 768 (rail, list beside the chat), 768 x 1024 (rail, the chat on its own) and 390 x 844 (a
// phone with a touch screen). Every shot is checked against a short list of strings that must never appear (home paths,
// tokens, e-mail addresses, private network addresses) before it is written.
import { mkdir } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { chromium } from '@playwright/test';

import { fakeImages } from '../support/images.mjs';

const port = process.env.LYRVEIL_TEST_HTTP_PORT || '14200';
const baseURL = `http://127.0.0.1:${port}`;
const outDir = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'docs', 'images', 'screenshots');

/** Text that would reveal a real person, machine or network; a screen showing any of it is not saved. */
const forbidden = [
  /[A-Za-z]:\\Users\\/i,
  /\/home\/[a-z]/i,
  /\/Users\/[A-Za-z]/,
  /[\w.+-]+@[\w-]+\.[a-z]{2,}/i,
  /\b(?:sk|ghp|hf)_[A-Za-z0-9]{10,}/,
  /\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}(?:\.\d{1,3})?\b/,
];

/** The sizes of the shots, by name. The phone emulates a touch screen, as the phone e2e spec does. */
const sizes = {
  wide: { viewport: { width: 1440, height: 900 } },
  laptop: { viewport: { width: 1024, height: 768 } },
  tablet: { viewport: { width: 768, height: 1024 } },
  phone: { viewport: { width: 390, height: 844 }, hasTouch: true },
};

/** Saves a screenshot of the current page after the animations finish and its text passes `forbidden`. */
async function shoot(page, name) {
  await page.evaluate(() => Promise.all(document.getAnimations().map((animation) => animation.finished)));
  const text = await page.evaluate(() => document.body.innerText);
  for (const pattern of forbidden) {
    if (pattern.test(text)) {
      throw new Error(`${name}: the screen shows text that matches ${pattern}`);
    }
  }
  await page.screenshot({ path: join(outDir, `${name}.png`) });
  console.log(`saved ${name}.png`);
}

/** Opens `path` and waits for its one h1. */
async function visit(page, path) {
  await page.goto(path);
  await page.getByRole('heading', { level: 1 }).first().waitFor({ state: 'attached' });
}

/**
 * Opens chat `chatId` and waits until its replies are drawn and the chat is marked read, so no unread badge of the
 * open chat is left in the list or the navigation.
 */
async function openChat(page, chatId) {
  await visit(page, `/chats/${chatId}`);
  await page.getByRole('list', { name: 'Messaggi' }).getByRole('listitem').last().waitFor();
  await page.waitForFunction(() => document.querySelector('a.chat[aria-current="page"] [data-testid="chat-unread"]') === null);
}

/** Sends `content` in chat `chatId` and waits until the fake runtime's reply is complete. */
async function sendAndWait(request, chatId, content) {
  const sent = await request.post(`${baseURL}/api/v1/conversations/${chatId}/messages`, { data: { content } });
  if (sent.status() !== 202) {
    throw new Error(`the message was not accepted: HTTP ${sent.status()}`);
  }
  const replyId = (await sent.json()).reply.id;
  for (let attempt = 0; attempt < 120; attempt += 1) {
    const latest = await (await request.get(`${baseURL}/api/v1/conversations/${chatId}/messages`)).json();
    if (latest.items.find((item) => item.id === replyId)?.status === 'complete') {
      return;
    }
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
  throw new Error('the fake reply did not complete within a minute');
}

/** Returns the chat with character `characterId`, starting it with two exchanges when there is none yet. */
async function demoChat(request, characterId, lines) {
  const chats = (await (await request.get(`${baseURL}/api/v1/conversations`)).json()).items;
  const existing = chats.find((chat) => chat.character_id === characterId);
  if (existing !== undefined) {
    return existing.id;
  }
  const created = await request.post(`${baseURL}/api/v1/conversations`, { data: { character_id: characterId } });
  if (created.status() !== 201) {
    throw new Error(`the demo chat was not created: HTTP ${created.status()}`);
  }
  const chatId = (await created.json()).id;
  for (const line of lines) {
    await sendAndWait(request, chatId, line);
  }
  return chatId;
}

await mkdir(outDir, { recursive: true });
const browser = await chromium.launch();
try {
  const setup = await browser.newContext({ baseURL });
  const request = setup.request;

  // Demo characters: loaded on request, skipping the ones that already exist.
  const loaded = await request.post(`${baseURL}/api/v1/characters/demo`);
  if (!loaded.ok()) {
    throw new Error(`the demo characters did not load: HTTP ${loaded.status()}`);
  }
  const { created } = await loaded.json();
  const characters = (await (await request.get(`${baseURL}/api/v1/characters`)).json()).items;
  // The list items carry no `is_demo` flag, so the demo characters are found by their names.
  const byName = (first) => characters.find((item) => item.first_name === first);
  const nerea = byName('Nerea');
  const ilario = byName('Ilario');
  if (nerea === undefined || ilario === undefined) {
    throw new Error(`the demo characters Nerea and Ilario are missing (${created.length} created)`);
  }

  // Synthetic data: one scenario for Nerea and two short chats; the replies are the fake runtime's text.
  const scenarios = (await (await request.get(`${baseURL}/api/v1/scenarios`)).json()).items;
  if (!scenarios.some((scenario) => scenario.title === 'La mappa che cambia')) {
    const scenario = await request.post(`${baseURL}/api/v1/scenarios`, {
      data: {
        title: 'La mappa che cambia',
        description: 'Una mappa del porto di Velmara mostra una strada che ieri non c’era.',
        setting: 'La bottega di Nerea, al tramonto',
        opening_message: 'Guarda qui: questa via non esisteva ieri sera.',
        character_id: nerea.id,
      },
    });
    if (scenario.status() !== 201) {
      throw new Error(`the scenario was not created: HTTP ${scenario.status()}`);
    }
  }
  await demoChat(request, ilario.id, ['Che cielo c’è stanotte sulla linea?']);
  const chatId = await demoChat(request, nerea.id, [
    'Ciao Nerea! Com’è andata oggi al porto?',
    'Mi fai vedere la mappa nuova?',
  ]);
  await setup.close();

  // 1440 x 900: the labelled sidebar, the list beside the chat and the details docked.
  const wide = await (await browser.newContext({ ...sizes.wide, locale: 'it-IT', baseURL })).newPage();
  await openChat(wide, chatId);
  await wide.locator('aside#context-panel').getByText(/27 anni/).waitFor();
  await shoot(wide, 'chats');
  await visit(wide, '/characters');
  await shoot(wide, 'characters');
  await visit(wide, `/characters/${nerea.id}`);
  await shoot(wide, 'character-profile');
  await visit(wide, '/scenarios');
  await shoot(wide, 'scenarios');
  await visit(wide, '/settings');
  await shoot(wide, 'settings');
  await visit(wide, '/settings/models');
  await shoot(wide, 'models');
  // The gallery uses the synthetic image fake: 1 x 1 pixel images under made-up requests.
  await fakeImages(wide, { total: 12 });
  await visit(wide, '/gallery');
  await wide.getByRole('list', { name: 'Immagini' }).waitFor();
  await shoot(wide, 'gallery');

  // 1024 x 768: the icon rail, the list beside the chat, the details as a drawer (closed).
  const laptop = await (await browser.newContext({ ...sizes.laptop, locale: 'it-IT', baseURL })).newPage();
  await openChat(laptop, chatId);
  await shoot(laptop, 'chats-1024');

  // 768 x 1024: the icon rail, the chat on its own.
  const tablet = await (await browser.newContext({ ...sizes.tablet, locale: 'it-IT', baseURL })).newPage();
  await openChat(tablet, chatId);
  await shoot(tablet, 'chats-768');

  // 390 x 844: the chat list with its app bar, bottom navigation and floating button; the chat; its details page.
  const phone = await (await browser.newContext({ ...sizes.phone, locale: 'it-IT', baseURL })).newPage();
  await visit(phone, '/chats');
  await phone.getByRole('list', { name: 'Conversazioni' }).waitFor();
  await shoot(phone, 'phone-chats');
  await openChat(phone, chatId);
  await shoot(phone, 'phone-chat');
  await visit(phone, `/chats/${chatId}/details`);
  await phone.getByText(/27 anni/).waitFor();
  await phone.getByText('Cartografa di una città portuale', { exact: false }).waitFor();
  await shoot(phone, 'phone-details');
} finally {
  await browser.close();
}
