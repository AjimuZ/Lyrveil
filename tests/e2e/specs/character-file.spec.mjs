// The character files of ADR 0073 in the browser through nginx and the real backend: the Creator's header exports a
// character as its picture (the PNG of the primary avatar with the character inside) and as a JSON file with all its
// images, refuses the picture of a character with no primary avatar with the server's reason, and **Importa un
// personaggio** imports the picture as a new character whose primary avatar is the picture, or refuses another file.
import { readFileSync } from 'node:fs';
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

test('a character is exported as a picture and a JSON file, and its picture imports as a new character', async ({
  page,
}) => {
  const name = uniqueName('Selene');
  const id = await createCharacter(page, { first_name: name, age: 31 });
  const avatar = await page.request.post(`/api/v1/characters/${id}/assets`, {
    multipart: { kind: 'avatar', file: { name: 'selene.png', mimeType: 'image/png', buffer: png(64) } },
  });
  expect(avatar.status()).toBe(201);

  await page.goto(`/characters/${id}/edit`);
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);

  const pictureDownload = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Esporta come immagine' }).click();
  const picture = await pictureDownload;
  expect(picture.suggestedFilename()).toMatch(/\.lyrveil\.png$/);
  const bytes = readFileSync(await picture.path());
  expect([...bytes.subarray(0, 8)]).toEqual([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]);
  expect(bytes.includes(Buffer.from('lyrveil.character\0'))).toBe(true);

  const jsonDownload = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Esporta come file JSON' }).click();
  const json = await jsonDownload;
  expect(json.suggestedFilename()).toMatch(/\.lyrveil-character\.json$/);
  const document = JSON.parse(readFileSync(await json.path(), 'utf8'));
  expect(document.format).toBe('lyrveil.character');
  expect(document.assets.some((asset) => asset.is_primary && typeof asset.data_base64 === 'string')).toBe(true);

  // The picture picked in the same header opens a new character whose primary avatar is the picture.
  await page
    .getByLabel('Importa un personaggio')
    .setInputFiles({ name: picture.suggestedFilename(), mimeType: 'image/png', buffer: bytes });
  await expect(page).not.toHaveURL(new RegExp(`/characters/${id}/edit$`));
  await expect(page).toHaveURL(/\/characters\/[^/]+\/edit$/);
  const copy = page.url().split('/').at(-2);
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
  const avatars = await (await page.request.get(`/api/v1/characters/${copy}/assets?kind=avatar`)).json();
  expect(avatars.items.filter((item) => item.is_primary)).toHaveLength(1);
});

test('the picture of a character with no primary avatar is refused with the reason of the server', async ({ page }) => {
  const name = uniqueName('Vela');
  const id = await createCharacter(page, { first_name: name, age: 27 });

  await page.goto(`/characters/${id}/edit`);
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
  await page.getByRole('button', { name: 'Esporta come immagine' }).click();
  await expect(page.getByRole('alert').filter({ hasText: 'non ha un avatar principale' })).toBeVisible();
});

test('a file that is not a character of Lyrveil shows the Italian reason and stores nothing', async ({ page }) => {
  await page.goto('/characters/new');
  await page.getByLabel('Importa un personaggio').setInputFiles({
    name: 'altra-app.json',
    mimeType: 'application/json',
    buffer: Buffer.from('{"spec":"chara_card_v2","data":{}}'),
  });
  await expect(page.getByRole('alert').filter({ hasText: 'non è un personaggio di Lyrveil' })).toBeVisible();
  await expect(page).toHaveURL(/\/characters\/new$/);
});
