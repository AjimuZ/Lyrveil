// T-VOC-12, a voice message from the microphone of the browser to its text and its answer. Chromium has a microphone of
// its own for tests, which beeps, and the fake speech service writes the same words for every sound.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { uniqueName } from '../support/chats.mjs';

const TRANSCRIPT = 'Ciao, sono qui.';
// LYRVEIL_LAN_ADDRESS and LYRVEIL_LAN_KEY of compose.test.yaml. A page at this address is not secure.
const LAN = `http://lan-device.test:${process.env.LYRVEIL_TEST_HTTP_PORT || '14200'}`;
const KEY = 'fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210';

test.use({
  launchOptions: {
    args: [
      '--use-fake-device-for-media-stream',
      '--use-fake-ui-for-media-stream',
      '--host-resolver-rules=MAP lan-device.test 127.0.0.1',
    ],
  },
});

/** Opens a chat with a new character at `origin`, both made through the API; returns the chat's id. */
async function openNewChat(page, base, origin = '') {
  const name = uniqueName(base);
  const character = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: 'femminile' } },
  });
  expect(character.status()).toBe(201);
  const chat = await page.request.post('/api/v1/conversations', { data: { character_id: (await character.json()).id } });
  expect(chat.status()).toBe(201);
  const { id } = await chat.json();
  await page.goto(`${origin}/chats/${id}`);
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
  return id;
}

const recorder = (page) => page.getByRole('group', { name: 'Registrazione', exact: true });
const help = (page) => page.getByRole('dialog', { name: 'Registrazione non riuscita' });

/** A WAV file with a tone of 440 Hz, 16-bit, mono, at 16 kHz. */
function beep(seconds) {
  const rate = 16_000;
  const bytes = seconds * rate * 2;
  const file = Buffer.alloc(44 + bytes);
  file.write('RIFF', 0);
  file.writeUInt32LE(36 + bytes, 4);
  file.write('WAVEfmt ', 8);
  file.writeUInt32LE(16, 16);
  file.writeUInt16LE(1, 20);
  file.writeUInt16LE(1, 22);
  file.writeUInt32LE(rate, 24);
  file.writeUInt32LE(rate * 2, 28);
  file.writeUInt16LE(2, 32);
  file.writeUInt16LE(16, 34);
  file.write('data', 36);
  file.writeUInt32LE(bytes, 40);
  for (let index = 0; index < seconds * rate; index += 1) {
    file.writeInt16LE(Math.round(8000 * Math.sin((2 * Math.PI * 440 * index) / rate)), 44 + index * 2);
  }
  return file;
}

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

test('the voice of a character is heard and chosen in its profile, then answers a recording', async ({ page }) => {
  const chatId = await openNewChat(page, 'Elsa');
  const { character_id: characterId } = await (await page.request.get(`/api/v1/conversations/${chatId}`)).json();
  await page.goto(`/characters/${characterId}`);
  const voices = page.getByRole('group', { name: /^Voci per / });
  await expect(voices.getByRole('radio')).toHaveCount(3);
  await page.getByRole('button', { name: 'Mostra tutte le voci' }).click();
  await expect(voices.getByRole('radio')).toHaveCount(10);
  await voices.getByRole('button', { name: 'Ascolta: Voce femminile 3' }).click();
  await expect(voices.getByRole('button', { name: 'Metti in pausa: Voce femminile 3' })).toBeVisible();

  await voices.getByRole('radio', { name: 'Voce femminile 3' }).check();
  await page.getByRole('button', { name: 'Salva la voce' }).click();
  await expect(page.getByText('Voce salvata.')).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);
  const { current } = await (await page.request.get(`/api/v1/characters/${characterId}/voice`)).json();
  expect(current).toMatchObject({ voice: 'F3', chosen_by: 'user' });

  // The choice of the settings that is there from the start: a recording is answered with a voice message.
  await page.goto(`/chats/${chatId}`);
  await record(page);
  await page.keyboard.press('Enter');
  await recorder(page).getByRole('button', { name: 'Invia' }).click();
  const answer = page.locator('li.message:not(.mine)[data-status="complete"]');
  await expect(answer.getByRole('button', { name: 'Riproduci' })).toBeVisible({ timeout: 30_000 });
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

test('says why the microphone does not open, and asks again', async ({ page }) => {
  await page.addInitScript(() => {
    const devices = navigator.mediaDevices;
    const ask = devices.getUserMedia.bind(devices);
    let refused = false;
    devices.getUserMedia = (constraints) => {
      if (refused) {
        return ask(constraints);
      }
      refused = true;
      return Promise.reject(new DOMException('no device', 'NotFoundError'));
    };
  });
  await openNewChat(page, 'Gaia');
  await page.getByRole('button', { name: 'Registra un messaggio vocale' }).click();
  await expect(help(page).getByRole('alert')).toHaveText("Non c'è nessun microfono.");
  expect(await axeViolations(page)).toEqual([]);

  await help(page).getByRole('button', { name: 'Riprova' }).click();
  await expect(recorder(page).getByRole('button', { name: 'Ferma la registrazione' })).toBeFocused();
  await expect(help(page)).toBeHidden();
  await recorder(page).getByRole('button', { name: 'Elimina la registrazione' }).click();
  await expect(page.getByLabel('Scrivi un messaggio')).toBeFocused();
});

test('over HTTP it leads to the page that turns the microphone on, and takes a sound file', async ({ page }) => {
  await page.goto(`${LAN}/`);
  await page.getByRole('textbox', { name: 'Link di abbinamento' }).fill(KEY);
  await Promise.all([page.waitForEvent('load'), page.getByRole('button', { name: 'Abbina', exact: true }).click()]);
  const chatId = await openNewChat(page, 'Nora', LAN);
  await page.getByRole('button', { name: 'Registra un messaggio vocale' }).click();
  await expect(help(page).getByRole('link', { name: 'Attiva il microfono su questo dispositivo' })).toHaveAttribute(
    'href',
    '/settings/phone',
  );
  const file = help(page).locator('input[type="file"]');
  await file.setInputFiles({ name: 'nota.wav', mimeType: 'audio/wav', buffer: Buffer.from('not a sound') });
  await expect(help(page).getByRole('alert')).toContainText('Questo file audio non si può usare.');

  await file.setInputFiles({ name: 'nota.wav', mimeType: 'audio/wav', buffer: beep(2) });
  await expect(help(page)).toBeHidden();
  await expect(recorder(page).getByRole('button', { name: 'Riproduci' })).toBeVisible();
  await recorder(page).getByRole('button', { name: 'Invia' }).click();
  await expect(page.locator('li.message.mine').getByText(TRANSCRIPT)).toBeVisible();
  const [message] = await voiceMessages(page, chatId);
  expect(message.voice.duration_ms).toBe(2000);
});
