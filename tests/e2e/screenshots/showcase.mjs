// Regenerates the README and docs screenshots (R-PUB-05) from real model output, as ADR 0058 decides.
//
// It runs against a Lyrveil started on the separate data volume "lyrveil-data-demo" (docs/screenshots.md, Showcase),
// never on the owner's data: the five original characters of `showcase-characters.mjs` are created through the API,
// each gets an avatar from the image model, each chat gets the user's lines and the text model's real replies, and
// Kaede's chat gets one picture. Every step is skipped when its result already exists, so a second run only shoots.
// Run it from tests/e2e with `npm run screenshots:showcase`; LYRVEIL_SHOWCASE_URL overrides http://localhost:4200.
// The interface is shot in English (ADR 0059): every page starts with the browser preference `lyrveil.language` set to
// `en`. Every shot is checked against the strings that must never appear before it is written, as in capture.mjs.
import { mkdir } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

import { chromium } from '@playwright/test';

import { showcase } from './showcase-characters.mjs';

const baseURL = process.env.LYRVEIL_SHOWCASE_URL || 'http://localhost:4200';
const api = `${baseURL}/api/v1`;
const outDir = join(dirname(fileURLToPath(import.meta.url)), '..', '..', '..', 'docs', 'images', 'screenshots');

/** Text that would reveal a real person, machine or network; a screen showing any of it is not saved. */
const forbidden = [
  /[A-Za-z]:\\Users\\/i,
  /\/home\/[a-z]/i,
  /\/Users\/[A-Za-z]/,
  /[\w.+-]+@[\w-]+\.[a-z]{2,}/i,
  /\b(?:sk|ghp|hf)_[A-Za-z0-9]{10,}/,
  /\b(?:10(?:\.\d{1,3}){3}|192\.168(?:\.\d{1,3}){2}|172\.(?:1[6-9]|2\d|3[01])(?:\.\d{1,3}){2})\b/,
];

const sizes = {
  wide: { viewport: { width: 1440, height: 900 } },
  laptop: { viewport: { width: 1024, height: 768 } },
  tablet: { viewport: { width: 768, height: 1024 } },
  phone: { viewport: { width: 390, height: 844 }, hasTouch: true },
};

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

/** Returns the JSON of a GET, or throws with the status. */
async function getJson(request, path) {
  const response = await request.get(`${api}${path}`);
  if (!response.ok()) {
    throw new Error(`GET ${path}: HTTP ${response.status()}`);
  }
  return response.json();
}

/** Returns the JSON of a POST that must answer `expected`, or throws with the status and body. */
async function postJson(request, path, data, expected) {
  const response = await request.post(`${api}${path}`, { data });
  if (response.status() !== expected) {
    throw new Error(`POST ${path}: HTTP ${response.status()} ${await response.text()}`);
  }
  return response.status() === 204 ? null : response.json();
}

/** Waits until `check` returns a value other than undefined, polling every 2 s for at most `minutes`. */
async function waitFor(what, minutes, check) {
  for (let elapsed = 0; elapsed < minutes * 60_000; elapsed += 2000) {
    const value = await check();
    if (value !== undefined) {
      return value;
    }
    await sleep(2000);
  }
  throw new Error(`${what} did not finish within ${minutes} minutes`);
}

/** Waits for job `jobId`; throws when it fails or is cancelled. */
async function waitForJob(request, jobId, what) {
  return waitFor(what, 15, async () => {
    const job = await getJson(request, `/jobs/${jobId}`);
    if (job.status === 'completed') {
      return job;
    }
    if (job.status === 'failed' || job.status === 'cancelled') {
      throw new Error(`${what}: job ${job.status} ${job.error_code ?? ''}`);
    }
    return undefined;
  });
}

/** Sends `content` in chat `chatId` and waits until the model's reply is complete. */
async function sendAndWait(request, chatId, content) {
  const sent = await postJson(request, `/conversations/${chatId}/messages`, { content }, 202);
  const replyId = sent.reply?.id;
  await waitFor(`the reply to "${content}"`, 10, async () => {
    const messages = (await getJson(request, `/conversations/${chatId}/messages`)).items;
    const reply = messages.find((item) => item.id === replyId);
    if (reply?.status === 'complete') {
      return reply;
    }
    if (reply?.status === 'failed') {
      throw new Error(`the reply to "${content}" failed`);
    }
    return undefined;
  });
  console.log(`replied: ${content}`);
}

/** Saves a screenshot after the animations finish and its text passes `forbidden`. */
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

/**
 * Leaves the models screen's "Add local file" form on a file type with no file to offer. The models volume is the
 * owner's, and a file outside the catalog is theirs to name, not the README's; with a file offered for every type, the
 * shot is refused.
 */
async function showNoLocalFile(page) {
  const kind = page.locator('#models-local-kind');
  await kind.waitFor();
  for (const value of await kind.locator('option').evaluateAll((options) => options.map((option) => option.value))) {
    await kind.selectOption(value);
    await sleep(500);
    if ((await page.locator('#models-local-file option').count()) === 0) {
      return;
    }
  }
  throw new Error('models: every file type offers a file outside the catalog, so the screen is not saved');
}

async function visit(page, path) {
  await page.goto(path);
  await page.getByRole('heading', { level: 1 }).first().waitFor({ state: 'attached' });
}

/** Opens a chat and waits until its messages and images are drawn and it is marked read. */
async function openChat(page, chatId) {
  await visit(page, `/chats/${chatId}`);
  await page.getByRole('list', { name: 'Messages' }).getByRole('listitem').last().waitFor();
  await page.waitForFunction(() => document.querySelector('a.chat[aria-current="page"] [data-testid="chat-unread"]') === null);
  await page.waitForFunction(() => [...document.images].every((image) => image.complete));
}

await mkdir(outDir, { recursive: true });
const browser = await chromium.launch();
try {
  const setup = await browser.newContext({ baseURL, extraHTTPHeaders: { Origin: baseURL } });
  const request = setup.request;

  // 1. The characters, created once and found again by first name.
  const characters = {};
  for (const entry of showcase) {
    const first = entry.card.identity.first_name;
    const found = (await getJson(request, `/characters?q=${encodeURIComponent(first)}`)).items.find(
      (item) => item.first_name === first,
    );
    characters[first] = found ?? (await postJson(request, '/characters', entry.card, 201));
  }

  // 2. One avatar each from the image model; the first generated avatar becomes the primary one.
  for (const entry of showcase) {
    const character = characters[entry.card.identity.first_name];
    const assets = (await getJson(request, `/characters/${character.id}/assets?kind=avatar`)).items;
    if (assets.length === 0) {
      const started = await postJson(
        request,
        `/characters/${character.id}/assets/generate`,
        { purpose: 'avatar', scene: '', aspect: 'square', outfit: null, seed: null },
        202,
      );
      await waitForJob(request, started.job.id, `the avatar of ${character.first_name}`);
      console.log(`avatar: ${character.first_name}`);
    }
  }

  // 3. One scenario for Kaede, for the scenarios screen.
  const kaede = characters.Kaede;
  const scenarios = (await getJson(request, '/scenarios')).items;
  if (!scenarios.some((scenario) => scenario.title === 'The festival cake')) {
    await postJson(
      request,
      '/scenarios',
      {
        title: 'The festival cake',
        description: 'The Kazehara summer festival is tomorrow and Kaede’s cake still has not come out the way she wants.',
        setting: 'The kitchen of Café Kumo, late at night',
        opening_message: 'Don’t say a word. This is the fourth try and the sponge has sunk again.',
        character_id: kaede.id,
      },
      201,
    );
  }

  // 4. The chats, Kaede's last so that it tops the list; the replies are the text model's.
  const chats = {};
  for (const entry of [...showcase.slice(1), showcase[0]]) {
    const character = characters[entry.card.identity.first_name];
    const existing = (await getJson(request, `/conversations?character_id=${character.id}`)).items[0];
    const chatId = existing?.id ?? (await postJson(request, '/conversations', { character_id: character.id }, 201)).id;
    chats[character.first_name] = chatId;
    const sent = (await getJson(request, `/conversations/${chatId}/messages`)).items.filter((item) => item.author === 'user');
    for (const line of entry.lines.slice(sent.length)) {
      await sendAndWait(request, chatId, line);
    }
    if (entry.photo !== undefined) {
      const images = (await getJson(request, `/images?conversation_id=${chatId}`)).items;
      if (images.length === 0) {
        // The intent "image" is what the composer's photo button sends: the message always becomes a picture.
        await postJson(request, `/conversations/${chatId}/messages`, { content: entry.photo, intent: 'image' }, 202);
        await waitFor(`the picture in ${character.first_name}'s chat`, 15, async () => {
          const ready = (await getJson(request, `/images?conversation_id=${chatId}`)).items;
          return ready.length > 0 ? ready : undefined;
        });
        console.log(`picture: ${character.first_name}`);
      }
    }
  }
  await setup.close();

  const chatId = chats.Kaede;
  const context = async (size) => {
    const made = await browser.newContext({ ...size, locale: 'en-US', baseURL });
    await made.addInitScript(() => window.localStorage.setItem('lyrveil.language', 'en'));
    return made;
  };

  // 1440 x 900: sidebar, list beside the chat, details docked.
  const wide = await (await context(sizes.wide)).newPage();
  await openChat(wide, chatId);
  await wide.locator('aside#context-panel').getByText(/23 years old/).waitFor();
  await shoot(wide, 'chats');
  await visit(wide, '/characters');
  await wide.waitForFunction(() => [...document.images].every((image) => image.complete));
  await shoot(wide, 'characters');
  await visit(wide, `/characters/${kaede.id}`);
  await wide.waitForFunction(() => [...document.images].every((image) => image.complete));
  await shoot(wide, 'character-profile');
  await visit(wide, '/scenarios');
  await shoot(wide, 'scenarios');
  await visit(wide, '/settings/models');
  await showNoLocalFile(wide);
  await shoot(wide, 'models');
  await visit(wide, '/gallery');
  await wide.getByRole('list', { name: 'Images' }).waitFor();
  await wide.waitForFunction(() => [...document.images].every((image) => image.complete));
  await shoot(wide, 'gallery');

  // 1024 x 768 and 768 x 1024: the rail, with and without the list.
  const laptop = await (await context(sizes.laptop)).newPage();
  await openChat(laptop, chatId);
  await shoot(laptop, 'chats-1024');
  const tablet = await (await context(sizes.tablet)).newPage();
  await openChat(tablet, chatId);
  await shoot(tablet, 'chats-768');

  // 390 x 844: the list, the chat and its details page.
  const phone = await (await context(sizes.phone)).newPage();
  await visit(phone, '/chats');
  await phone.getByRole('list', { name: 'Conversations' }).waitFor();
  await phone.waitForFunction(() => [...document.images].every((image) => image.complete));
  await shoot(phone, 'phone-chats');
  await openChat(phone, chatId);
  await shoot(phone, 'phone-chat');
  await visit(phone, `/chats/${chatId}/details`);
  await phone.getByText(/23 years old/).waitFor();
  await phone.waitForFunction(() => [...document.images].every((image) => image.complete));
  await shoot(phone, 'phone-details');
} finally {
  await browser.close();
}
