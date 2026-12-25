// T-VOC-12, a voice message from the microphone of the browser to its text and its answer. Chromium has a microphone of
// its own for tests, which beeps, and the fake speech service writes the same words for every sound.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { uniqueName } from '../support/chats.mjs';

const TRANSCRIPT = 'Ciao, sono qui.';

test.use({
  launchOptions: { args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] },
});

/** Opens a chat with a new character, both made through the API; returns the chat's id. */
async function openNewChat(page, base) {
  const name = uniqueName(base);
  const character = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: 'femminile' } },
  });
  expect(character.status()).toBe(201);
  const chat = await page.request.post('/api/v1/conversations', { data: { character_id: (await character.json()).id } });
  expect(chat.status()).toBe(201);
  const { id } = await chat.json();
  await page.goto(`/chats/${id}`);
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
  return id;
}

const recorder = (page) => page.getByRole('group', { name: 'Registrazione', exact: true });

/** Starts a recording from the composer and lets it run for two seconds. */
async function record(page) {
  await page.getByRole('button', { name: 'Registra un messaggio vocale' }).click();
  await expect(recorder(page).getByRole('button', { name: 'Ferma la registrazione' })).toBeFocused();
  await expect(recorder(page).getByRole('timer')).toHaveText(/^0:0[2-9]$/, { timeout: 10_000 });
}

/** The voice messages of the chat, read through REST. */
async function voiceMessages(page, chatId) {
  const { items } = await (await page.request.get(`/api/v1/conversations/${chatId}/messages`)).json();
  return items.filter((item) => item.voice);
}

test('a recording is heard, sent, written down and answered, from the keyboard', async ({ page }) => {
  const chatId = await openNewChat(page, 'Vera');
  await record(page);
  await expect(page.getByLabel('Scrivi un messaggio')).toBeHidden();
  expect(await axeViolations(page)).toEqual([]);

  await page.keyboard.press('Enter');
  const send = recorder(page).getByRole('button', { name: 'Invia' });
  await expect(send).toBeFocused();
  // Nothing plays by itself.
  await recorder(page).getByRole('button', { name: 'Riproduci' }).click();
  await expect(recorder(page).getByRole('button', { name: 'Pausa' })).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  await send.press('Enter');
  const note = page.locator('li.message.mine').first();
  await expect(note.getByText(TRANSCRIPT)).toBeVisible();
  await expect(note.getByRole('button', { name: 'Riproduci' })).toBeVisible();
  await expect(page.getByLabel('Scrivi un messaggio')).toBeFocused();
  await expect(page.locator('li.message:not(.mine)[data-status="complete"]')).toHaveCount(1);

  const [message] = await voiceMessages(page, chatId);
  expect(message.content).toBe(TRANSCRIPT);
  expect(message.voice.duration_ms).toBeGreaterThanOrEqual(1500);
  expect(message.voice.duration_ms).toBeLessThan(15_000);
  expect(message.voice.waveform).toHaveLength(64);
});

test('a recording that does not arrive waits for its retry, and is one message', async ({ page }) => {
  const chatId = await openNewChat(page, 'Rita');
  let attempts = 0;
  await page.route('**/voice-messages', (route) => {
    attempts += 1;
    return attempts === 1 ? route.abort() : route.continue();
  });
  await record(page);
  await recorder(page).getByRole('button', { name: 'Invia' }).click();
  await expect(page.getByText('Invio non riuscito.')).toBeVisible();

  await page.getByRole('button', { name: 'Riprova invio' }).click();
  await expect(page.locator('li.message.mine').getByText(TRANSCRIPT)).toBeVisible();
  expect(attempts).toBe(2);
  expect(await voiceMessages(page, chatId)).toHaveLength(1);
});

test('a recording waits in its chat while the user is elsewhere, and can be thrown away', async ({ page }) => {
  const chatId = await openNewChat(page, 'Lia');
  await record(page);
  await page.getByRole('navigation', { name: 'Navigazione principale' }).getByRole('link', { name: 'Personaggi' }).click();
  await expect(page).toHaveURL(/\/characters$/);
  await page.goBack();
  await expect(recorder(page).getByRole('button', { name: 'Riproduci' })).toBeVisible();
  await recorder(page).getByRole('button', { name: 'Elimina la registrazione' }).click();
  await expect(page.getByLabel('Scrivi un messaggio')).toBeVisible();
  expect(await voiceMessages(page, chatId)).toEqual([]);
});

test.describe('on the smallest phone', () => {
  test.use({ viewport: { width: 320, height: 640 }, hasTouch: true, isMobile: true });

  test('the recorder fits, and each button is as large as a thumb needs', async ({ page }) => {
    await openNewChat(page, 'Pia');
    const fits = async (names) => {
      for (const name of names) {
        const box = await recorder(page).getByRole('button', { name }).boundingBox();
        expect(box.width, name).toBeGreaterThanOrEqual(44);
        expect(box.height, name).toBeGreaterThanOrEqual(44);
        expect(box.x + box.width, name).toBeLessThanOrEqual(320);
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(320);
    };
    await record(page);
    await fits(['Elimina la registrazione', 'Ferma la registrazione', 'Invia']);
    await recorder(page).getByRole('button', { name: 'Ferma la registrazione' }).tap();
    await expect(recorder(page).getByRole('button', { name: 'Riproduci' })).toBeVisible();
    await fits(['Elimina la registrazione', 'Riproduci', 'Velocità', 'Invia']);
  });
});

test('says why the microphone does not open, and the chat can still be written', async ({ page }) => {
  await page.addInitScript(() => {
    navigator.mediaDevices.getUserMedia = () => Promise.reject(new DOMException('no device', 'NotFoundError'));
  });
  await openNewChat(page, 'Gaia');
  await page.getByRole('button', { name: 'Registra un messaggio vocale' }).click();
  await expect(page.getByTestId('voice-notice')).toHaveText("Non c'è nessun microfono.");
  const composer = page.getByLabel('Scrivi un messaggio');
  await expect(composer).toBeFocused();
  await composer.fill('Allora ti scrivo.');
  await expect(page.getByTestId('voice-notice')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Invia', exact: true })).toBeEnabled();
});
