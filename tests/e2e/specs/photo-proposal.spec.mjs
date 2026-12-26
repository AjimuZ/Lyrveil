// T-IMG-30 (P30, ADR 0117): the photo that a character offers, on the screen. The card comes with its event and is
// still there after a reload, **Sì** puts the photo that waits into the chat and **No** leaves the chat as it was; its
// switch in **Impostazioni** is off by default and survives a reload. axe finds nothing at 1440 px and on a phone, and
// at 320 px nothing scrolls sideways.
//
// Whether a character offers a photo is decided by the text model, and the fake one of this project always writes the
// same words. So the offer is played by the browser's side of the connection: Playwright adds it to the chat that the
// real backend returns, delivers `image.proposed` on the real socket and answers **Sì** and **No**. The chat, its
// messages and the switch are the real backend's. The backend's half of the offer is T-IMG-28 and T-IMG-29.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { sendText, uniqueName } from '../support/chats.mjs';

const REPLY = 'Ciao, sono qui.';
const SCENE = 'Una tazza di tè sul davanzale, con la pioggia sui vetri e la luce grigia del pomeriggio';
const QUEUED = "In coda: l'immagine arriverà a breve.";

// Far above the real ids, so the client's replay check (an event counts only if its id is newer than the last one)
// accepts the injected event whatever came before it.
let injectedId = 1_000_000_000;

/** Creates a character and a chat with it through the API; returns the chat's id. */
async function createChat(page, name) {
  const created = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: 'femminile' } },
  });
  expect(created.status()).toBe(201);
  const chat = await page.request.post('/api/v1/conversations', {
    data: { character_id: (await created.json()).id },
  });
  expect(chat.status()).toBe(201);
  return (await chat.json()).id;
}

/** The stored messages of the chat, oldest first. */
async function messages(page, chatId) {
  return (await (await page.request.get(`/api/v1/conversations/${chatId}/messages`)).json()).items;
}

/**
 * Plays the server's part of an offer in the chat `chatId`. `arrive` stores the offer and delivers its event, and
 * `answers` holds the body of each answer the page sent, by its path. An answer takes the offer away for good.
 */
async function playOffer(page, chatId) {
  const answers = [];
  let waiting = null;
  let toPage = null;

  await page.routeWebSocket(/\/ws$/, (socket) => {
    toPage = socket;
    const server = socket.connectToServer();
    socket.onMessage((message) => server.send(message));
    server.onMessage((message) => socket.send(message));
  });
  // The answer of the read mark holds the chat too, and the page takes the offer from both.
  await page.route(new RegExp(`/api/v1/conversations/${chatId}(/read)?$`), async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), image_proposal: waiting } });
  });
  await page.route('**/api/v1/image-proposals/**', async (route) => {
    const path = new URL(route.request().url()).pathname;
    answers.push([path, route.request().postDataJSON()]);
    const offer = waiting;
    waiting = null;
    if (path.endsWith('/reject')) {
      await route.fulfill({ json: { ...offer, status: 'rejected', decided_at: new Date().toISOString() } });
      return;
    }
    // The placeholder of the photo comes after the last message, as the character's.
    const last = (await messages(page, chatId)).at(-1);
    const placeholder = {
      ...last,
      id: '7c1f0a52-3c1e-4c53-9d5e-9a4d1f2b7c10',
      seq: last.seq + 1,
      kind: 'image',
      status: 'queued',
      content: '',
      active_variant_id: null,
      image_id: null,
      job_id: '8d1f0a52-3c1e-4c53-9d5e-9a4d1f2b7c10',
      created_at: new Date().toISOString(),
    };
    await route.fulfill({ status: 202, json: { message: placeholder, reply: placeholder, others: [] } });
  });

  const arrive = async () => {
    waiting = {
      id: '6b1f0a52-3c1e-4c53-9d5e-9a4d1f2b7c10',
      conversation_id: chatId,
      message_id: (await messages(page, chatId)).at(-1).id,
      scene: SCENE,
      reason: 'cue',
      status: 'pending',
      job_id: null,
      created_at: new Date().toISOString(),
      decided_at: null,
    };
    await expect.poll(() => toPage !== null).toBe(true);
    injectedId += 1;
    toPage.send(
      JSON.stringify({
        v: 1,
        id: injectedId,
        type: 'image.proposed',
        ts: new Date().toISOString(),
        data: { conversation_id: chatId, proposal: waiting },
      }),
    );
    return waiting;
  };
  return { arrive, answers };
}

/**
 * Opens a new chat, sends a message and waits for its whole reply: an event of the reply that came after the injected
 * one would have a lower id, and the client would drop it.
 */
async function openAnsweredChat(page, base) {
  const name = uniqueName(base);
  const chatId = await createChat(page, name);
  const offer = await playOffer(page, chatId);
  await page.goto(`/chats/${chatId}`);
  await sendText(page, 'Che tempo fa da te?');
  const reply = page.locator('li.message:not(.mine)').last();
  await expect(reply).toContainText(REPLY, { timeout: 30_000 });
  await expect(reply).toHaveAttribute('data-status', 'complete');
  return { name, chatId, ...offer };
}

/** The card with the offer of the character `name`. */
function cardOf(page, name) {
  return page.getByRole('group', { name: `${name} vorrebbe mandarti una foto`, exact: true });
}

test.describe('on a computer', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('an offer survives a reload, and Sì puts the photo that waits in the chat (T-IMG-30)', async ({ page }) => {
    const { name, arrive, answers } = await openAnsweredChat(page, 'Vera');
    const card = cardOf(page, name);
    const rows = page.locator('li.message');
    await expect(card).toHaveCount(0);
    await expect(rows).toHaveCount(2);

    const offer = await arrive();
    await expect(card).toBeInViewport({ ratio: 1 });
    await expect(card.getByText(SCENE, { exact: true })).toBeVisible();
    await expect(page.getByTestId('announcer')).toHaveText(`${name} vorrebbe mandarti una foto: ${SCENE}`);
    // It is not a message.
    await expect(rows).toHaveCount(2);
    expect(await axeViolations(page)).toEqual([]);

    await page.reload();
    await expect(card).toBeInViewport({ ratio: 1 });
    await expect(card.getByText(SCENE, { exact: true })).toBeVisible();

    await card.getByRole('button', { name: 'Sì', exact: true }).click();
    await expect(page.getByText(QUEUED)).toBeVisible();
    await expect(card).toHaveCount(0);
    await expect(rows).toHaveCount(3);
    await expect(page.getByLabel('Scrivi un messaggio')).toBeFocused();
    expect(answers).toEqual([[`/api/v1/image-proposals/${offer.id}/accept`, {}]]);
  });
});

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true });

  test('the card fits down to 320 px, and No leaves the chat as it was (T-IMG-30)', async ({ page }) => {
    const { name, chatId, arrive, answers } = await openAnsweredChat(page, 'Nives');
    const card = cardOf(page, name);
    const offer = await arrive();
    await expect(card).toBeInViewport({ ratio: 1 });
    expect(await axeViolations(page)).toEqual([]);

    await page.setViewportSize({ width: 320, height: 640 });
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    for (const label of ['Sì', 'No']) {
      const button = card.getByRole('button', { name: label, exact: true });
      await button.scrollIntoViewIfNeeded();
      const box = await button.boundingBox();
      expect(box.width, label).toBeGreaterThanOrEqual(44);
      expect(box.height, label).toBeGreaterThanOrEqual(44);
      expect(box.x, label).toBeGreaterThanOrEqual(0);
      expect(box.x + box.width, label).toBeLessThanOrEqual(320);
    }
    expect(await axeViolations(page)).toEqual([]);

    const before = await messages(page, chatId);
    await card.getByRole('button', { name: 'No', exact: true }).tap();
    await expect(card).toHaveCount(0);
    await expect(page.locator('li.message')).toHaveCount(2);
    expect(answers).toEqual([[`/api/v1/image-proposals/${offer.id}/reject`, {}]]);
    expect((await messages(page, chatId)).map((message) => message.id)).toEqual(before.map((message) => message.id));

    // The page marks the chat as read once more, and that answer brings no offer back. The test waits for it, or it could
    // end while the route still holds the request.
    const marked = page.waitForResponse(
      (response) => response.url().endsWith(`/api/v1/conversations/${chatId}/read`) && response.status() === 200,
    );
    await page.reload();
    await expect(page.locator('li.message')).toHaveCount(2);
    await marked;
    await expect(card).toHaveCount(0);
  });
});

test('Foto proposte dal personaggio is off at first, and the choice survives a reload (T-IMG-30)', async ({ page }) => {
  try {
    await page.goto('/settings');
    const offers = page.getByRole('switch', { name: 'Foto proposte dal personaggio' });
    await expect(offers).toBeEnabled();
    await expect(offers).not.toBeChecked();
    const answer = page.waitForResponse(
      (response) =>
        response.request().method() === 'PATCH' && new URL(response.url()).pathname === '/api/v1/settings',
    );
    await offers.click();
    expect((await answer).status()).toBe(200);
    await expect(offers).not.toHaveAttribute('aria-disabled', 'true');
    await expect(offers).toBeChecked();
    expect(await axeViolations(page)).toEqual([]);
    await page.reload();
    await expect(offers).toBeChecked();
  } finally {
    await page.request.patch('/api/v1/settings', { data: { 'images.contextual_enabled': false } });
  }
});
