// T-CHR-25: the look of a character from a picture, through nginx, the real backend and the fake speech service, which
// reads the same drawing in every picture: a woman with long, wavy brown hair, brown eyes, glasses, a white shirt and
// jeans.
//   At the opening question the words are kept, also over a reload. The model that writes the card is told them, and
//   they go into its card before the portrait is asked for. In **Aspetto** they fill a stored character, except for
//   what it locks, and the free tags that stay are named.
// The fake text model writes no card and the fake ComfyUI depends on the mode switch, so the browser's side of the
// connection plays both jobs, as in `character-creator.spec.mjs`. The readings, the create and the save are real.
import { crc32, deflateSync } from 'node:zlib';

import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { uniqueName } from '../support/chats.mjs';

const READ = {
  hair: 'Capelli castani, lunghi, mossi.',
  eyes: 'Occhi marroni.',
  accessories: 'Occhiali.',
  clothing: 'Camicia bianca, jeans.',
};
const WORDS = Object.values(READ).join(' ');
const KEPT = `Nella scheda metterò: ${WORDS}`;

function chunk(type, data) {
  const body = Buffer.concat([Buffer.from(type, 'ascii'), data]);
  const head = Buffer.alloc(4);
  head.writeUInt32BE(data.length);
  const tail = Buffer.alloc(4);
  tail.writeUInt32BE(crc32(body));
  return Buffer.concat([head, body, tail]);
}

/** A grey PNG of 64 by 96 pixels. */
function png() {
  const [width, height] = [64, 96];
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  header[8] = 8; // bit depth
  header[9] = 2; // RGB
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(width * 3, 0x9a)]);
  const raw = Buffer.concat(Array.from({ length: height }, () => row));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', header),
    chunk('IDAT', deflateSync(raw)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

const choose = (page) => page.getByRole('button', { name: "Ricava l'aspetto da un'immagine" });
const state = (page) => page.getByTestId('look-state');
const openAspect = (page) => page.getByRole('button', { name: /^Aspetto/ }).click();

/** Presses the button and gives its dialog a picture. */
async function pickPicture(page) {
  const asked = page.waitForEvent('filechooser');
  await choose(page).click();
  const dialog = await asked;
  await dialog.setFiles({ name: 'disegno.png', mimeType: 'image/png', buffer: png() });
}

/** Plays the text model and the image model for the page. Returns the bodies of the cards and portraits it asks for. */
async function playModels(page, card) {
  const [drafts, portraits] = [[], []];
  const queued = (id, kind) => ({ id, kind, status: 'queued', queue_position: 1 });
  const ended = { status: 'completed', queue_position: 0, stage: 'render', attempt: 1, max_attempts: 2 };
  const drafted = {
    card,
    proposed_fields: ['identity.first_name', 'identity.age', 'visual.hair'],
    character_id: null,
    attempts: 1,
    tags_error: null,
  };
  await page.route('**/api/v1/characters/drafts', async (route) => {
    drafts.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued('scheda', 'character_draft') });
  });
  await page.route('**/api/v1/characters/portraits', async (route) => {
    portraits.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued('ritratto', 'image_request') });
  });
  await page.route('**/api/v1/characters/portraits/*', (route) => route.fulfill({ status: 204 }));
  await page.route('**/api/v1/jobs/scheda', (route) =>
    route.fulfill({ json: { ...queued('scheda', 'character_draft'), ...ended, result: drafted } }),
  );
  await page.route('**/api/v1/jobs/ritratto', (route) =>
    route.fulfill({ json: { ...queued('ritratto', 'image_request'), ...ended, result: { seed: 1 } } }),
  );
  await page.route('**/media/portraits/**', (route) => route.fulfill({ body: png(), contentType: 'image/png' }));
  return { drafts, portraits };
}

/** The answer to the request that `method` makes for `path` while `act` runs. */
async function answerTo(page, method, path, act) {
  const answered = page.waitForResponse(
    (response) => response.request().method() === method && new URL(response.url()).pathname === path,
  );
  await act();
  return (await answered).json();
}

const save = (page) => page.getByRole('button', { name: 'Salva personaggio' }).click();

test('the look of a picture goes into the card that a description gives (T-CHR-25)', async ({ page }) => {
  const name = uniqueName('Livia');
  // The card as the server fills it in: read from a character created through the API.
  const model = await page.request.post('/api/v1/characters', {
    data: {
      identity: { first_name: name, age: 31, grammatical_gender: 'femminile' },
      visual: { hair: 'Capelli neri.' },
    },
  });
  expect(model.status()).toBe(201);
  const { card } = await (await page.request.get(`/api/v1/characters/${(await model.json()).id}`)).json();
  const { drafts, portraits } = await playModels(page, card);

  await page.goto('/characters/new');
  await expect(choose(page)).toBeVisible();
  await expect(page.getByText('Il viso non viene copiato: volto e corpo li scrivi tu.')).toBeVisible();
  await expect(page.getByText('Non usare foto di persone reali senza il loro consenso.')).toBeVisible();
  await pickPicture(page);
  await expect(state(page)).toHaveText(KEPT);
  const preview = page.getByRole('img', { name: "Anteprima dell'immagine scelta" });
  await expect(preview).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  // Taken off, with the focus back on the button, and read again.
  await page.getByRole('button', { name: "Togli l'aspetto ricavato dall'immagine" }).click();
  await expect(state(page)).toHaveText('');
  await expect(choose(page)).toBeFocused();
  await pickPicture(page);
  await expect(state(page)).toHaveText(KEPT);

  // A reload keeps the words, and the picture is gone.
  await page.reload();
  await expect(state(page)).toHaveText(KEPT);
  await expect(preview).toHaveCount(0);

  const description = 'Una libraia di 31 anni, curiosa.';
  await page.getByRole('textbox', { name: 'Descrivi il personaggio' }).fill(description);
  await page.getByRole('button', { name: 'Crea personaggio' }).click();
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
  await expect(page.getByTestId('portrait')).toHaveAttribute('src', '/media/portraits/ritratto/original');
  expect(drafts).toEqual([{ description: `${description}\n\nIl suo aspetto: ${WORDS}` }]);
  expect(portraits).toHaveLength(1);
  expect(portraits[0]).toMatchObject({ card: { visual: READ }, draft_job_id: 'scheda' });

  await openAspect(page);
  await expect(page.getByLabel('Capelli', { exact: true })).toHaveValue(READ.hair);
  await expect(page.getByLabel('Colore dei capelli')).toHaveValue('brown hair');
  await expect(state(page)).toHaveText('Ho compilato: capelli, occhi, accessori, vestiti. Controlla che vada bene.');

  // The tags came with their text, so the server has nothing left to translate.
  const created = await answerTo(page, 'POST', '/api/v1/characters', () => save(page));
  expect(created.tags_job).toBeNull();
  await expect(page).toHaveURL(new RegExp(`/characters/${created.id}/edit$`));
  const stored = await (await page.request.get(`/api/v1/characters/${created.id}`)).json();
  expect(stored.card.identity.first_name).toBe(name);
  expect(stored.card.visual).toMatchObject({
    ...READ,
    identity_en: {
      hair_color: 'brown hair',
      hair_length: 'long hair',
      hairstyle: ['wavy hair'],
      eye_color: 'brown eyes',
      accessories: ['glasses'],
    },
    usual_outfit_en: ['white shirt', 'jeans'],
  });
});

test('a picture fills the look of a stored character, except for what is locked (T-CHR-25)', async ({ page }) => {
  const created = await page.request.post('/api/v1/characters', {
    data: {
      identity: { first_name: uniqueName('Marta'), age: 40, grammatical_gender: 'femminile' },
      visual: {
        hair: 'Capelli neri.',
        eyes: 'Occhi verdi.',
        identity_en: { hair_color: 'black hair', eye_color: 'green eyes', extra: ['silver pendant'] },
        locked_fields: ['eyes'],
      },
    },
  });
  expect(created.status()).toBe(201);
  const { id } = await created.json();
  // The narrowest phone of the design: the button wraps instead of leaving the screen.
  await page.setViewportSize({ width: 320, height: 640 });
  await page.goto(`/characters/${id}/edit`);
  await openAspect(page);
  await pickPicture(page);
  await expect(state(page)).toHaveText(
    'Ho compilato: capelli, accessori, vestiti. Controlla che vada bene. ' +
      'Bloccati, quindi lasciati come sono: occhi. ' +
      'Restano i tag liberi: silver pendant. Controlla che vadano ancora bene.',
  );
  const box = await choose(page).boundingBox();
  expect(box.x).toBeGreaterThanOrEqual(0);
  expect(box.x + box.width).toBeLessThanOrEqual(320);
  expect(await axeViolations(page)).toEqual([]);

  const hair = page.getByLabel('Capelli', { exact: true });
  await expect(hair).toHaveValue(READ.hair);
  await expect(page.getByLabel('Occhi', { exact: true })).toHaveValue('Occhi verdi.');
  await page.getByRole('button', { name: 'Torna alla scheda di prima' }).click();
  await expect(hair).toHaveValue('Capelli neri.');
  await expect(state(page)).toHaveText('');

  await pickPicture(page);
  await expect(hair).toHaveValue(READ.hair);
  const saved = await answerTo(page, 'PUT', `/api/v1/characters/${id}`, () => save(page));
  expect(saved.tags_job).toBeNull();
  await expect(page.getByText('Modifiche salvate. Versione 2.')).toBeVisible();
  const { card } = await (await page.request.get(`/api/v1/characters/${id}`)).json();
  expect(card.visual).toMatchObject({
    ...READ,
    eyes: 'Occhi verdi.',
    identity_en: { hair_color: 'brown hair', eye_color: 'green eyes', accessories: ['glasses'] },
    usual_outfit_en: ['white shirt', 'jeans'],
  });
});
