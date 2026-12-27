// P03.7a: several conversations per character, and the scenario screen (create, edit, search, archive, delete) with a
// new chat started from a scenario, through nginx and the real backend with the fake runtimes behind it. T-LOR-11: the
// scenario is created with a world, which the chat then reads. T-LOR-13: a copy of the scenario has the same world.
// T-LOR-17: the text model writes the blank fields of a scenario, and the page plays the model.
//
// All tests share one database, so each test uses names unique to the run and looks only at them.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { bubble, openChat, startChatWithNewCharacter, uniqueName } from '../support/chats.mjs';
import { playStories } from '../support/stories.mjs';

/** The opening message of the scenario, and what the chat with `name` shows of it. */
const OPENING = 'Sono {{char}}, qui piove da un\'ora. Tu dove sei?';
const openingOf = (name) => OPENING.replace('{{char}}', name);

function card(page, title) {
  return page.getByRole('listitem').filter({ hasText: title });
}

/** Opens the new-chat dialog from the chat list and waits until its picker is ready. */
async function openPicker(page) {
  await page.getByRole('button', { name: 'Nuova conversazione' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByLabel('Personaggio')).toBeVisible();
  return dialog;
}

test('a character can have several conversations and the list shows each one', async ({ page }) => {
  await page.goto('/chats');
  const name = uniqueName('Irene');
  await startChatWithNewCharacter(page, name);

  const dialog = await openPicker(page);
  await dialog.getByLabel('Personaggio').selectOption({ label: name });
  await dialog.getByRole('button', { name: 'Inizia conversazione' }).click();
  await expect(dialog).toBeHidden();
  await expect(card(page, name)).toHaveCount(2);

  // The two chats are stored as two conversations of one character.
  const characters = await (await page.request.get('/api/v1/characters')).json();
  const character = characters.items.find((item) => item.first_name === name);
  const chats = await (await page.request.get(`/api/v1/conversations?character_id=${character.id}`)).json();
  expect(chats.items).toHaveLength(2);
});

test('scenarios are created, edited, searched, archived and deleted, and start a chat', async ({ page }) => {
  await page.goto('/chats');
  const name = uniqueName('Sofia');
  await startChatWithNewCharacter(page, name);
  const title = uniqueName('Faro');
  const world = uniqueName('Selvana');
  const worldCreated = await page.request.post('/api/v1/lore/worlds', { data: { name: world } });
  expect(worldCreated.status()).toBe(201);
  const worldId = (await worldCreated.json()).id;

  await page.getByRole('link', { name: 'Scenari', exact: true }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Scenari' })).toBeVisible();
  await expect(page.getByText('Le conversazioni già iniziate tengono la loro copia')).toBeVisible();

  // The title is required, and a refusal of the form shows its reason.
  await page.getByRole('button', { name: 'Nuovo scenario' }).click();
  await page.getByRole('button', { name: 'Salva scenario' }).click();
  await expect(page.getByText('Il titolo deve avere da 1 a 200 caratteri.')).toBeVisible();
  await page.getByLabel('Titolo').fill(title);
  await page.getByLabel('Descrizione').fill('Una sera di pioggia.');
  await page.getByLabel('Messaggio iniziale').fill(OPENING);
  const chip = page.getByRole('group', { name: 'Mondi', exact: true }).getByRole('button', { name: world, exact: true });
  await chip.click();
  await expect(chip).toHaveAttribute('aria-pressed', 'true');
  expect(await axeViolations(page)).toEqual([]);
  await page.getByRole('button', { name: 'Salva scenario' }).click();
  await expect(card(page, title)).toBeVisible();
  await expect(card(page, title)).toContainText('Qualsiasi personaggio');

  // Edit replaces the fields; search finds it by its text.
  await card(page, title).getByRole('button', { name: 'Modifica' }).click();
  await page.getByLabel('Descrizione').fill('Una mattina di vento.');
  await page.getByRole('button', { name: 'Salva scenario' }).click();
  await expect(card(page, title)).toContainText('Una mattina di vento.');
  await page.getByLabel('Cerca negli scenari').fill('mattina vento');
  await expect(card(page, title)).toBeVisible();
  await page.getByLabel('Cerca negli scenari').fill('parolainesistentexyz');
  await expect(page.getByText('Nessuno scenario corrisponde alla ricerca.')).toBeVisible();
  await page.getByLabel('Cerca negli scenari').fill('');

  // A copy comes first, has the same world and is deleted alone.
  await card(page, title).getByRole('button', { name: 'Duplica' }).click();
  const copy = card(page, `${title} (copia)`);
  await expect(copy).toContainText('Una mattina di vento.');
  await expect(card(page, title)).toHaveCount(2);
  await expect(card(page, title).first()).toContainText(`${title} (copia)`);
  const stored = await (await page.request.get('/api/v1/scenarios')).json();
  const copied = stored.items.find((item) => item.title === `${title} (copia)`);
  const copiedLinks = await (await page.request.get(`/api/v1/lore/links?scenario_id=${copied.id}`)).json();
  expect(copiedLinks.items.map((item) => item.book_id)).toEqual([worldId]);
  await copy.getByRole('button', { name: 'Elimina' }).click();
  await copy.getByRole('button', { name: 'Elimina scenario' }).click();
  await expect(copy).toHaveCount(0);
  await expect(card(page, title)).toBeVisible();

  // A new chat starts from the scenario: its opening message is the first message.
  await card(page, title).getByRole('link', { name: 'Inizia conversazione' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByLabel('Scenario')).toHaveValue(/.+/);
  await dialog.getByLabel('Personaggio').selectOption({ label: name });
  await dialog.getByLabel('Scenario').selectOption({ label: title });
  await dialog.getByRole('button', { name: 'Inizia conversazione' }).click();
  await expect(dialog).toBeHidden();
  const chatId = await openChat(page, name);
  await expect(bubble(page, openingOf(name))).toBeVisible();
  const links = await (await page.request.get(`/api/v1/lore/links?conversation_id=${chatId}`)).json();
  expect(links.items.map((item) => item.book_id)).toEqual([worldId]);

  // Archive moves the scenario to its tab; delete asks first and leaves the running chat alone.
  await page.getByRole('link', { name: 'Scenari', exact: true }).click();
  await card(page, title).getByRole('button', { name: 'Archivia' }).click();
  await expect(card(page, title)).toBeHidden();
  await page.getByRole('button', { name: 'Archiviati' }).click();
  await card(page, title).getByRole('button', { name: 'Elimina' }).click();
  await expect(page.getByText(`Eliminare lo scenario «${title}»?`)).toBeVisible();
  await card(page, title).getByRole('button', { name: 'Elimina scenario' }).click();
  await expect(card(page, title)).toBeHidden();

  await page.goto('/chats');
  await openChat(page, name);
  await expect(bubble(page, openingOf(name))).toBeVisible();
});

test('the text model writes the blank fields of a scenario, which the user corrects and saves (T-LOR-17)', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  const title = uniqueName('Stazione');
  const opening = "com'è finita con il tuo treno, {{user}}?";
  const asked = await playStories(page, '/scenarios/drafts', [
    {
      task: 'scenario',
      fields: {
        description: '{{char}} e {{user}} hanno perso lo stesso treno.',
        setting: 'È sera, e {{char}} è a casa.',
        opening_message: opening,
      },
    },
    { task: 'scenario', fields: { setting: 'È mattina, e {{char}} è al lavoro.' } },
  ]);
  await page.goto('/scenarios');
  await page.getByRole('button', { name: 'Nuovo scenario' }).click();
  await expect(page.getByRole('heading', { level: 2, name: 'Nuovo scenario' })).toBeFocused();
  const write = page.getByRole('button', { name: 'Scrivi i campi vuoti' });
  await expect(write).toBeDisabled();
  await page.getByLabel('Titolo').fill(title);
  await page.getByRole('textbox', { name: 'Fallo scrivere al modello' }).fill('Ci siamo conosciuti ieri in stazione.');
  await write.click();
  await expect(page.getByTestId('story-progress')).toHaveText('Il modello sta scrivendo…');
  await expect(page.getByTestId('scenario-written')).toHaveText(
    'Campi scritti dal modello: Descrizione, Ambientazione, Messaggio iniziale. Controllali, poi salva lo scenario.',
  );
  await expect(page.getByTestId('scenario-written')).toBeFocused();
  await expect(page.getByLabel('Titolo')).toHaveValue(title);
  await expect(page.getByLabel('Messaggio iniziale')).toHaveValue(opening);
  await expect(write).toBeDisabled();
  expect(await axeViolations(page)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);

  // Leaving asks first. An emptied field is written again, in agreement with the others.
  page.once('dialog', (dialog) => dialog.dismiss());
  await page.getByRole('navigation', { name: 'Storie', exact: true }).getByRole('link', { name: 'Mondi', exact: true }).click();
  await expect(page).toHaveURL(/\/scenarios$/);
  const setting = page.getByLabel('Ambientazione');
  await setting.fill('');
  await write.click();
  await expect(setting).toHaveValue('È mattina, e {{char}} è al lavoro.');
  expect(asked.map((body) => body.current.title)).toEqual([title, title]);
  expect(asked[0]).toMatchObject({ language: 'it', character_id: null, current: { description: '', opening_message: '' } });
  expect(asked[1].current).toMatchObject({ setting: '', opening_message: opening });

  await page.getByRole('button', { name: 'Salva scenario' }).click();
  // The list reads with names; what is stored keeps the places for them.
  await expect(card(page, title)).toContainText('È mattina, e Qualsiasi personaggio è al lavoro.');
  const stored = await (await page.request.get('/api/v1/scenarios')).json();
  expect(stored.items.find((item) => item.title === title)).toMatchObject({
    setting: 'È mattina, e {{char}} è al lavoro.',
    opening_message: opening,
  });
});

test('on a phone Storie switches between the scenarios and the worlds, and a world counts its entries', async ({ page }) => {
  const world = uniqueName('Mareva');
  const created = await page.request.post('/api/v1/lore/worlds', {
    data: { name: world, description: 'Isole e fari.', scan_depth: 4, token_budget: null },
  });
  expect(created.status()).toBe(201);
  const worldId = (await created.json()).id;
  for (const title of ['Il faro', 'Il porto']) {
    const entry = await page.request.post(`/api/v1/lore/books/${worldId}/entries`, {
      data: { title, content: `${title} di Mareva.`, keys: [title.split(' ')[1]] },
    });
    expect(entry.status()).toBe(201);
  }

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/scenarios');
  const stories = page.getByRole('navigation', { name: 'Storie', exact: true });
  await expect(stories.getByRole('link', { name: 'Scenari', exact: true })).toHaveAttribute('aria-current', 'page');
  const worlds = stories.getByRole('link', { name: 'Mondi', exact: true });
  const box = await worlds.boundingBox();
  expect(box?.height ?? 0).toBeGreaterThanOrEqual(44);
  await worlds.click();
  await expect(page).toHaveURL(/\/worlds$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Mondi', exact: true })).toBeVisible();
  await expect(stories.getByRole('link', { name: 'Mondi', exact: true })).toHaveAttribute('aria-current', 'page');
  await expect(page.getByRole('listitem').filter({ hasText: world })).toContainText('2 voci');
  // The bottom navigation keeps Storie as the current item on both screens.
  await expect(page.getByRole('navigation', { name: 'Navigazione principale' }).getByRole('link', { name: 'Storie' })).toHaveAttribute(
    'aria-current',
    'page',
  );

  // Wider layouts list Scenari and Mondi in the navigation itself, so the switch is not drawn.
  await page.setViewportSize({ width: 1280, height: 800 });
  await expect(stories).toHaveCount(0);
});
