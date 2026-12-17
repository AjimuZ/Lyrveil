// The Personaggi screen of P13.10 in the browser through nginx and the real backend: a card per character with the
// primary avatar and the job from `GET /characters`, the search, the profile link, **Chatta** (the newest chat, or a
// new one), the archived list, the Creator link and **Importa un personaggio**.
import { crc32, deflateSync } from 'node:zlib';

import { expect, test } from '@playwright/test';

import { uniqueName } from '../support/chats.mjs';

function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const head = Buffer.alloc(4);
  head.writeUInt32BE(data.length);
  const tail = Buffer.alloc(4);
  tail.writeUInt32BE(crc32(body));
  return Buffer.concat([head, body, tail]);
}

/** A solid-colour RGB PNG of `size` x `size` pixels. */
function png(size) {
  const header = Buffer.alloc(13);
  header.writeUInt32BE(size, 0);
  header.writeUInt32BE(size, 4);
  header[8] = 8;
  header[9] = 2;
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(size * 3, 0x9a)]);
  const raw = Buffer.concat(Array.from({ length: size }, () => row));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', header),
    chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

async function createCharacter(page, identity) {
  const created = await page.request.post('/api/v1/characters', { data: { identity } });
  expect(created.status()).toBe(201);
  return (await created.json()).id;
}

/** The card of the character named `name` in the list "Personaggi". */
function card(page, name) {
  return page.getByRole('list', { name: 'Personaggi' }).getByRole('listitem').filter({ hasText: name });
}

test('the list shows the avatar, the job and the age, and the search finds a character by job', async ({ page }) => {
  const name = uniqueName('Nerea');
  const plain = uniqueName('Livio');
  const id = await createCharacter(page, { first_name: name, age: 29, occupation: 'Fotografa di porti' });
  await createCharacter(page, { first_name: plain, age: 41 });
  const avatar = await page.request.post(`/api/v1/characters/${id}/assets`, {
    multipart: { kind: 'avatar', file: { name: 'nerea.png', mimeType: 'image/png', buffer: png(64) } },
  });
  expect(avatar.status()).toBe(201);
  const thumbnail = (await avatar.json()).thumbnail_url;

  await page.goto('/characters');
  await expect(page.getByRole('heading', { level: 1, name: 'Personaggi' })).toBeVisible();
  await expect(page.getByRole('navigation').getByRole('link', { name: 'Personaggi' })).toHaveAttribute('aria-current', 'page');

  const nerea = card(page, name);
  // The heading is named by the character alone; the link says where it leads in its description.
  await expect(nerea.getByRole('heading', { level: 2, name, exact: true })).toBeVisible();
  await expect(nerea.getByRole('link', { name, exact: true })).toHaveAccessibleDescription('Apri il profilo');
  await expect(nerea).toContainText('29 anni');
  await expect(nerea).toContainText('Fotografa di porti');
  await expect(nerea.locator('ob-avatar img.image')).toHaveAttribute('src', thumbnail);
  await expect(nerea.locator('ob-avatar img.image')).toHaveJSProperty('complete', true);
  expect(await nerea.locator('ob-avatar img.image').evaluate((image) => image.naturalWidth)).toBeGreaterThan(0);

  const livio = card(page, plain);
  await expect(livio).toContainText('41 anni');
  await expect(livio.locator('ob-avatar img')).toHaveCount(0);
  await expect(livio.locator('ob-avatar')).toHaveText(plain[0]);

  const search = page.getByRole('searchbox', { name: 'Cerca tra i personaggi' });
  await search.fill('fotografa di PORTI');
  await expect(nerea).toBeVisible();
  await expect(livio).toHaveCount(0);
  await search.press('Escape');
  await expect(search).toHaveValue('');
  await expect(livio).toBeVisible();

  await search.fill(`${name}zz`);
  await expect(page.getByText('Nessun personaggio corrisponde alla ricerca.')).toBeVisible();
  await search.fill(name);

  // The whole card opens the profile; the link is the name.
  await nerea.getByRole('link', { name, exact: true }).click();
  await expect(page).toHaveURL(new RegExp(`/characters/${id}$`));
  await expect(page.getByRole('heading', { level: 1, name: 'Profilo del personaggio' })).toBeVisible();
});

test('Chatta starts a chat for a character without one, then opens the same chat again', async ({ page }) => {
  const name = uniqueName('Selva');
  const id = await createCharacter(page, { first_name: name, age: 33, occupation: 'Botanica' });

  await page.goto('/characters');
  await page.getByRole('searchbox', { name: 'Cerca tra i personaggi' }).fill(name);
  await card(page, name).getByRole('button', { name: `Chatta con ${name}` }).click();
  await expect(page).toHaveURL(/\/chats\/[^/]+$/);
  const first = page.url().split('/').at(-1);
  await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();

  await page.goto('/characters');
  await page.getByRole('searchbox', { name: 'Cerca tra i personaggi' }).fill(name);
  await card(page, name).getByRole('button', { name: `Chatta con ${name}` }).click();
  await expect(page).toHaveURL(new RegExp(`/chats/${first}$`));
  const chats = await (await page.request.get(`/api/v1/conversations?character_id=${id}`)).json();
  expect(chats.items).toHaveLength(1);
});

test('an archived character is listed under Archiviati, without Chatta', async ({ page }) => {
  const name = uniqueName('Ombra');
  const id = await createCharacter(page, { first_name: name, age: 50 });
  expect((await page.request.post(`/api/v1/characters/${id}/archive`)).status()).toBe(200);

  await page.goto('/characters');
  await expect(page.getByRole('list', { name: 'Personaggi' })).toBeVisible();
  await expect(card(page, name)).toHaveCount(0);
  await page.getByRole('button', { name: 'Archiviati' }).click();
  await expect(page.getByRole('button', { name: 'Archiviati' })).toHaveAttribute('aria-pressed', 'true');
  await expect(card(page, name)).toBeVisible();
  await expect(card(page, name).getByRole('button', { name: /^Chatta/ })).toHaveCount(0);
});

test('Nuovo personaggio opens the Creator and Importa un personaggio opens the character of a file', async ({ page }) => {
  await page.goto('/characters');
  await page.getByRole('link', { name: 'Nuovo personaggio' }).click();
  await expect(page).toHaveURL(/\/characters\/new$/);

  // A .lyrveil-character.json file, written by the server's own export and given a new name.
  const source = await createCharacter(page, { first_name: uniqueName('Fonte'), age: 33 });
  const exported = await page.request.get(`/api/v1/characters/${source}/export`);
  expect(exported.status()).toBe(200);
  const file = await exported.json();
  const name = uniqueName('Brina');
  file.character.identity.first_name = name;

  await page.goto('/characters');
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: 'Importa un personaggio' }).click();
  await (await chooser).setFiles({
    name: `${name}.lyrveil-character.json`,
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(file)),
  });
  await expect(page).toHaveURL(/\/characters\/[^/]+\/edit$/);
  expect(page.url().split('/').at(-2)).not.toBe(source);
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
});

test('on a phone the app bar imports, the floating button creates, and the cards sit two by two', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const first = uniqueName('Coppia');
  const second = uniqueName('Coppia');
  await createCharacter(page, { first_name: first, age: 25, occupation: 'Cantante' });
  await createCharacter(page, { first_name: second, age: 26 });

  await page.goto('/characters');
  await expect(page.getByRole('heading', { level: 1, name: 'Personaggi' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Nuovo personaggio' })).toHaveCount(1);
  await expect(page.getByRole('button', { name: 'Importa un personaggio' })).toHaveCount(1);
  for (const control of [
    page.getByRole('link', { name: 'Nuovo personaggio' }),
    page.getByRole('button', { name: 'Importa un personaggio' }),
  ]) {
    const box = await control.boundingBox();
    expect(box?.width).toBeGreaterThanOrEqual(44);
    expect(box?.height).toBeGreaterThanOrEqual(44);
  }

  await page.getByRole('searchbox', { name: 'Cerca tra i personaggi' }).fill('Coppia');
  const one = await card(page, first).boundingBox();
  const two = await card(page, second).boundingBox();
  expect(Math.abs((one?.y ?? 0) - (two?.y ?? 1))).toBeLessThan(1);
  const chat = await card(page, first).getByRole('button', { name: /^Chatta/ }).boundingBox();
  expect(chat?.height).toBeGreaterThanOrEqual(44);

  await page.getByRole('link', { name: 'Nuovo personaggio' }).click();
  await expect(page).toHaveURL(/\/characters\/new$/);
});
