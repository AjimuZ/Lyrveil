// The Character Creator in the browser, through nginx and the real backend.
//   T-CHR-13: a character filled in by hand with every card section, reloaded, edited and saved, and the stored card
//   read through the API.
//   T-CHR-19: a character from a description: its card, its portrait, another portrait, a reload and the save. The fake
//   text model writes no card and the fake ComfyUI depends on the mode switch, so the browser's side of the connection
//   plays both jobs; the create is the real one. The backend half is `test_character_drafts.py` and `test_portraits.py`.
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { uniqueName } from '../support/chats.mjs';

/** A 1x1 PNG, enough for the browser to decode a portrait. */
const PIXEL = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==',
  'base64',
);

const tab = (page, name) => page.getByRole('button', { name: new RegExp(`^${name}`) });

async function expectNoAccessibilityViolations(page) {
  const results = await new AxeBuilder({ page }).analyze();
  expect(
    results.violations.map((violation) => ({ rule: violation.id, targets: violation.nodes.map((node) => node.target) })),
  ).toEqual([]);
}

test('the new-chat dialog links to the full Creator', async ({ page }) => {
  await page.goto('/chats');
  await page.getByRole('button', { name: 'Nuova conversazione' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByRole('button', { name: 'Annulla' })).toBeVisible();
  const create = dialog.getByRole('button', { name: 'Nuovo personaggio' });
  const link = dialog.getByRole('link', { name: 'Apri il Creatore completo' });
  // The dialog can repaint under the click while the characters load, so the click is repeated until the form is there.
  await expect(async () => {
    if (!(await link.isVisible())) {
      await create.click({ timeout: 1000 });
    }
    await expect(link).toBeVisible({ timeout: 1000 });
  }).toPass({ timeout: 15_000 });
  await link.click();
  await expect(page).toHaveURL(/\/characters\/new$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Nuovo personaggio' })).toBeVisible();
});

test('a character is created with every section, stored, edited and left only after confirmation (T-CHR-13)', async ({
  page,
}) => {
  const name = uniqueName('Nerea');
  await page.goto('/characters/new');
  await expect(page.getByRole('heading', { level: 1, name: 'Nuovo personaggio' })).toBeVisible();
  await page.getByRole('button', { name: 'Compila a mano' }).click();
  await expect(page.getByLabel('Nome', { exact: true })).toBeFocused();

  // Identità: nothing is sent while the age is under 18, and the reason is the API's own, in Italian.
  await page.getByLabel('Nome', { exact: true }).fill(name);
  await page.getByLabel('Età', { exact: true }).fill('17');
  await page.getByRole('button', { name: 'Salva personaggio' }).click();
  await expect(page.getByText("L'età deve essere almeno 18.")).toBeVisible();
  await expect(page).toHaveURL(/\/characters\/new$/);
  await expectNoAccessibilityViolations(page);

  await page.getByLabel('Età', { exact: true }).fill('27');
  await page.getByLabel('Cognome (facoltativo)').fill('Falchi');
  await page.getByLabel('Come parla di sé').selectOption({ label: 'Al femminile' });
  await page.getByLabel('Occupazione').fill('Cartografa indipendente');
  await page.getByLabel('Biografia').fill('È cresciuta sopra una bottega di bussole.');
  await page.getByRole('button', { name: 'Aggiungi interesse' }).click();
  await page.getByLabel('Interesse 1', { exact: true }).fill('mappe antiche');

  // Personalità: a trait, locked.
  await tab(page, 'Personalità').click();
  await page.getByRole('button', { name: 'Aggiungi tratto' }).click();
  await page.getByLabel('Categoria').selectOption({ label: 'Umorismo' });
  await page.getByLabel('Descrizione del tratto').fill('Ironia asciutta.');
  await page.getByRole('button', { name: 'Blocca tratto 1' }).click();
  await expect(page.getByRole('button', { name: 'Blocca tratto 1' })).toHaveAttribute('aria-pressed', 'true');

  // Comunicazione: a formal register proposes Lei, narration shows an example, then examples and phrases to avoid.
  await tab(page, 'Comunicazione').click();
  await page.getByLabel('Registro').selectOption({ label: 'Formale' });
  await expect(page.getByLabel('Forma di cortesia')).toHaveValue('lei');
  await page.getByLabel('Narrazione').selectOption({ label: 'Leggera' });
  await expect(page.getByText('Esempio: «Ciao, come stai?» *sorride*')).toBeVisible();
  await page.getByRole('button', { name: 'Aggiungi esempio' }).click();
  await page.getByLabel('Messaggio di chi scrive').fill('Dove sei stata?');
  await page.getByLabel('Risposta del personaggio').fill('In archivio, a rimettere in ordine il mondo.');
  await page.getByRole('button', { name: 'Aggiungi espressione' }).click();
  await page.getByLabel('Espressione 1', { exact: true }).fill('per mari e per monti');
  await page.getByRole('button', { name: 'Aggiungi frase da evitare' }).click();
  await page.getByLabel('Frase da evitare 1', { exact: true }).fill('Come modello linguistico');

  // Aspetto: the style of the pictures, Italian text with a lock, vocabulary slots found by their Italian words, the wardrobe.
  await tab(page, 'Aspetto').click();
  const style = page.getByRole('group', { name: 'Stile delle immagini' });
  await expect(style.getByRole('button', { name: 'Anime' })).toHaveAttribute('aria-pressed', 'true');
  await style.getByRole('button', { name: 'Realistico' }).click();
  await expect(style.getByRole('button', { name: 'Realistico' })).toHaveAttribute('aria-pressed', 'true');
  await page.getByLabel('Capelli', { exact: true }).fill('Capelli rossi, raccolti.');
  await page.getByRole('button', { name: 'Blocca: Capelli' }).click();
  await expect(page.getByRole('button', { name: 'Blocca: Capelli' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByLabel('Soggetto')).toHaveValue('1girl');
  await page.getByLabel('Colore dei capelli').selectOption('red hair');
  await page.getByLabel('Tag del viso').fill('lentiggini');
  await page.getByRole('button', { name: /^freckles/ }).click();
  await expect(page.getByTestId('persistent-identity')).toHaveText('red hair, freckles');
  await page.getByLabel('Tag liberi').fill('brass pendant');
  await page.getByLabel('Tag liberi').press('Enter');
  await page.getByLabel('Abito abituale (tag)').fill('canvas jacket');
  await page.getByLabel('Abito abituale (tag)').press('Enter');

  await page.getByRole('button', { name: 'Aggiungi abito' }).click();
  await page.getByLabel("Chiave dell'abito").fill('usual');
  // A message shows once the field is touched, so the user must leave the field first.
  await page.getByLabel("Chiave dell'abito").blur();
  await expect(page.getByText('La chiave di un abito non può essere «usual» né «scene».')).toBeVisible();
  await page.getByLabel("Chiave dell'abito").fill('sera');
  await page.getByLabel("Nome dell'abito").fill('Sera');
  await page.getByLabel("Descrizione dell'abito").fill('Abito blu con nastro.');
  await page.getByLabel("Tag dell'abito").fill('blue dress');
  await page.getByLabel("Tag dell'abito").press('Enter');

  // Save: the character exists and the screen moves to its edit address.
  await page.getByRole('button', { name: 'Salva personaggio' }).click();
  await expect(page).toHaveURL(/\/characters\/[^/]+\/edit$/);
  const id = new URL(page.url()).pathname.split('/')[2];
  await expect(page.getByRole('heading', { level: 1, name: 'Modifica personaggio' })).toBeVisible();
  await expect(page.getByText('Personaggio creato.')).toBeVisible();

  const stored = await (await page.request.get(`/api/v1/characters/${id}`)).json();
  expect(stored.card.identity).toMatchObject({
    first_name: name,
    last_name: 'Falchi',
    age: 27,
    grammatical_gender: 'femminile',
    interests: ['mappe antiche'],
  });
  expect(stored.card.traits).toEqual([{ category: 'humor', description: 'Ironia asciutta.', locked: true }]);
  expect(stored.card.communication).toMatchObject({
    formality: 'formale',
    address_form: 'lei',
    narration: 'leggera',
    examples: [{ user: 'Dove sei stata?', character: 'In archivio, a rimettere in ordine il mondo.' }],
    recurring_expressions: ['per mari e per monti'],
    avoid: ['Come modello linguistico'],
  });
  expect(stored.card.visual).toMatchObject({
    render_style: 'realistic',
    hair: 'Capelli rossi, raccolti.',
    subject_tag: '1girl',
    locked_fields: ['hair'],
    usual_outfit_en: ['canvas jacket'],
    outfits: [{ key: 'sera', label: 'Sera', description: 'Abito blu con nastro.', tags_en: ['blue dress'] }],
  });
  expect(stored.card.visual.identity_en).toMatchObject({
    hair_color: 'red hair',
    face: ['freckles'],
    extra: ['brass pendant'],
  });

  // A reload shows what was stored.
  await page.reload();
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
  await expect(page.getByLabel('Età', { exact: true })).toHaveValue('27');
  await tab(page, 'Aspetto').click();
  await expect(style.getByRole('button', { name: 'Realistico' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByLabel('Colore dei capelli')).toHaveValue('red hair');
  await expect(page.getByTestId('persistent-identity')).toHaveText('red hair, freckles, brass pendant');
  await expect(page.getByRole('button', { name: 'Blocca: Capelli' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByLabel("Chiave dell'abito")).toHaveValue('sera');
  await expectNoAccessibilityViolations(page);

  // An edit adds a version, and a save with no change adds none.
  await tab(page, 'Identità').click();
  await page.getByLabel('Età', { exact: true }).fill('28');
  await page.getByRole('button', { name: 'Salva personaggio' }).click();
  await expect(page.getByText('Modifiche salvate. Versione 2.')).toBeVisible();
  await page.getByRole('button', { name: 'Salva personaggio' }).click();
  await expect(page.getByText('Nessuna modifica da salvare.')).toBeVisible();
  const versions = await (await page.request.get(`/api/v1/characters/${id}/versions`)).json();
  expect(versions.items.map((item) => item.version_no)).toEqual([2, 1]);

  // Leaving with unsaved changes asks first; refusing keeps the screen, accepting leaves it.
  await page.getByLabel('Occupazione').fill('Cartografa di corte');
  page.once('dialog', (dialog) => dialog.dismiss());
  await page.getByRole('link', { name: 'Torna alle conversazioni' }).click();
  await expect(page).toHaveURL(/\/characters\/[^/]+\/edit$/);
  page.once('dialog', (dialog) => dialog.accept());
  await page.getByRole('link', { name: 'Torna alle conversazioni' }).click();
  await expect(page).toHaveURL(/\/chats$/);
});

/**
 * Plays the text model and the image model for the page: the card job `scheda` answers `card`, and every portrait gets
 * an id of its own and is drawn at its second read. Returns what the page asked for.
 */
async function playModels(page, card) {
  const seen = { descriptions: [], portraits: [], discarded: [], reads: new Map() };
  const queued = (id, kind) => ({ id, kind, status: 'queued', queue_position: 1 });
  await page.route('**/api/v1/characters/drafts', async (route) => {
    seen.descriptions.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued('scheda', 'character_draft') });
  });
  await page.route('**/api/v1/characters/portraits', async (route) => {
    seen.portraits.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued(`ritratto-${seen.portraits.length}`, 'image_request') });
  });
  await page.route('**/api/v1/characters/portraits/*', async (route) => {
    seen.discarded.push(route.request().url().split('/').pop());
    await route.fulfill({ status: 204 });
  });
  await page.route('**/api/v1/jobs/*', async (route) => {
    const id = route.request().url().split('/').pop();
    const reads = (seen.reads.get(id) ?? 0) + 1;
    seen.reads.set(id, reads);
    const kind = id === 'scheda' ? 'character_draft' : 'image_request';
    const proposed_fields = ['identity.first_name', 'identity.age', 'visual.hair'];
    const drafted = { card, proposed_fields, character_id: null, attempts: 1, tags_error: null };
    const common = { ...queued(id, kind), stage: 'render', attempt: 1, max_attempts: 2, error_code: null, error_detail: null };
    await route.fulfill({
      json:
        reads < 2
          ? { ...common, status: 'running', queue_position: 0, result: null }
          : { ...common, status: 'completed', queue_position: 0, result: id === 'scheda' ? drafted : { seed: reads } },
    });
  });
  await page.route('**/media/portraits/**', (route) => route.fulfill({ body: PIXEL, contentType: 'image/png' }));
  return seen;
}

test('a character is made from a description, with a portrait that can be drawn again (T-CHR-19)', async ({ page }) => {
  const name = uniqueName('Dario');
  // The card as the server fills it in: read from a character created through the API.
  const model = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 34, grammatical_gender: 'maschile' }, visual: { hair: 'Capelli neri.' } },
  });
  expect(model.status()).toBe(201);
  const { card } = await (await page.request.get(`/api/v1/characters/${(await model.json()).id}`)).json();
  const seen = await playModels(page, card);

  // One question, and nothing else to understand.
  await page.goto('/characters/new');
  const description = page.getByRole('textbox', { name: 'Descrivi il personaggio' });
  await expect(description).toBeVisible();
  await expect(page.getByLabel('Nome', { exact: true })).toHaveCount(0);
  const create = page.getByRole('button', { name: 'Crea personaggio' });
  await expect(create).toBeDisabled();
  await page.getByRole('button', { name: 'Un cuoco paziente' }).click();
  await expect(description).toHaveValue(/^Un cuoco di 45 anni/);
  await expectNoAccessibilityViolations(page);
  await description.fill('Un barista di 34 anni, calmo, con i capelli neri.');
  await create.click();
  await expect(page.getByTestId('card-progress')).toContainText('Scrivo la scheda…');

  // The card comes first, with its form, and the portrait after it.
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
  await expect(page.getByRole('heading', { level: 2, name: `${name}, 34 anni` })).toBeFocused();
  const portrait = page.getByTestId('portrait');
  await expect(portrait).toHaveAttribute('src', '/media/portraits/ritratto-1/original');
  expect(seen.descriptions).toEqual([{ description: 'Un barista di 34 anni, calmo, con i capelli neri.' }]);
  expect(seen.portraits[0]).toMatchObject({ card: { identity: { first_name: name } }, draft_job_id: 'scheda' });
  await expectNoAccessibilityViolations(page);

  // Another one takes its place, and the first can be chosen again.
  await page.getByRole('button', { name: 'Un altro ritratto' }).click();
  await expect(portrait).toHaveAttribute('src', '/media/portraits/ritratto-2/original');
  await page.getByRole('button', { name: 'Ritratto 1', exact: true }).click();
  await expect(portrait).toHaveAttribute('src', '/media/portraits/ritratto-1/original');
  await tab(page, 'Aspetto').click();
  await page.getByLabel('Occhi', { exact: true }).fill('Occhi grigi.');
  await expect(page.getByText('questo ritratto mostra quello di prima')).toBeVisible();

  // A reload goes on from here, with the same portrait.
  await page.reload();
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
  await expect(portrait).toHaveAttribute('src', '/media/portraits/ritratto-1/original');

  // The save names the portrait. The server never had it, so its answer is completed as if it did.
  let query = null;
  await page.route(/\/api\/v1\/characters\?/, async (route) => {
    if (route.request().method() !== 'POST') {
      await route.fallback();
      return;
    }
    query = Object.fromEntries(new URL(route.request().url()).searchParams);
    const response = await route.fetch();
    const created = await response.json();
    await route.fulfill({ response, json: { ...created, avatar_url: '/media/assets/finto/thumbnail' } });
  });
  await page.getByRole('button', { name: 'Salva personaggio' }).click();
  await expect(page).toHaveURL(/\/characters\/[^/]+\/edit$/);
  await expect(page.getByText('Personaggio creato.')).toBeVisible();
  expect(query).toEqual({ draft_job_id: 'ritratto-2', portrait_job_id: 'ritratto-1' });
  await expect.poll(() => seen.discarded).toEqual(['ritratto-2']);

  // Nothing is left of the draft: a new character starts from the question again.
  await page.goto('/characters/new');
  await expect(description).toHaveValue('');
});
