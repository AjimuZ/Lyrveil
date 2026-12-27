// T-CHR-25: the look of a character from a picture, through nginx, the real backend and the fake speech service, which
// reads the same drawing in every picture: a woman with long, wavy brown hair, brown eyes, glasses, a white shirt and
// jeans.
//   At the opening question the words are kept, also over a reload. The model that writes the card is told them, and
//   they go into its card before the portrait is asked for. In **Aspetto** they fill a stored character, except for
//   what it locks, and the free tags that stay are named.
// The jobs of the two models are played (`playModels`). The readings, the create and the save are real.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { uniqueName } from '../support/chats.mjs';
import { answerTo, playModels, png, save } from '../support/creator.mjs';

const READ = {
  hair: 'Capelli castani, lunghi, mossi.',
  eyes: 'Occhi marroni.',
  accessories: 'Occhiali.',
  clothing: 'Camicia bianca, jeans.',
};
const WORDS = Object.values(READ).join(' ');
const KEPT = `Nella scheda metterò: ${WORDS}`;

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
  const { drafts, portraits } = await playModels(page, { card });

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
