// T-CHR-30: a new character from the character card of another application, through nginx, the real backend and the
// fake speech service, which finds nothing against any picture.
//   On a narrow phone the card is read, its text corrected and its picture ticked. The character that keeps its name
//   gets the picture as its avatar, the scenario that the model wrote and the lore of the card.
//   **Importa un personaggio** leads there with the same file. A character with another name gets a portrait of its
//   own, whatever was ticked, and no lore, and the scenario only when the user wants it.
//   The scenario speaks of the character and of the user by the names that they have when it is shown.
//   A picture without a card and a card about a minor say why, and nothing can be written from them.
// The jobs of the two models are played (`playModels`). The readings, the create and what follows it are real.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { uniqueName } from '../support/chats.mjs';
import { answerTo, chunk, playModels, png, save } from '../support/creator.mjs';

const TEXT = 'Il testo che leggerà il modello';
const choose = (page) => page.getByRole('button', { name: 'Parti da una character card' });
const create = (page) => page.getByRole('button', { name: 'Crea personaggio' });
const titleOf = (page, name) => page.getByRole('heading', { name: `Card di ${name}` });
const pictureTick = (page) => page.getByRole('checkbox', { name: "Usa l'immagine della card come ritratto" });
const loreTick = (page) => page.getByRole('checkbox', { name: /voci di lore della card/ });

/** A name of letters only: with digits it can hold an age, such as "8yo", and the safeguards refuse the card. */
const nameOf = (base) => uniqueName(base).replace(/\d/g, (digit) => 'abcdefghij'[digit]);

/** A card V2 of another application, with instructions for the model and two entries of lore, one always active. */
function cardOf(name, age = 34) {
  return JSON.stringify({
    spec: 'chara_card_v2',
    spec_version: '2.0',
    data: {
      name,
      description: `${name} is ${age} and works the night shift in a bar by the harbour.`,
      personality: 'calm, ironic',
      scenario: 'The bar is about to close.',
      first_mes: '*{{char}} wipes the counter.* Last round, {{user}}.',
      system_prompt: 'Stay in character.',
      character_book: {
        entries: [
          { keys: ['harbour'], content: 'The harbour closes at four.', insertion_order: 1, constant: true },
          { keys: ['lighthouse'], content: 'The lighthouse is dark.', insertion_order: 2 },
        ],
      },
    },
  });
}

const jsonFile = (card) => ({ name: 'card.json', mimeType: 'application/json', buffer: Buffer.from(card) });

/** The picture of a card, which holds the card as other applications write it. */
const pictureFile = (card) => ({
  name: 'card.png',
  mimeType: 'image/png',
  buffer: png(chunk('tEXt', Buffer.from(`chara\0${Buffer.from(card).toString('base64')}`, 'latin1'))),
});

/** Presses `button` and gives its dialog `file`. */
async function pick(page, button, file) {
  const asked = page.waitForEvent('filechooser');
  await button.click();
  await (await asked).setFiles(file);
}

/** What the model answers from a card: the character `name`, read from one created through the API, and a scenario. */
async function drafted(page, name) {
  const model = await page.request.post('/api/v1/characters', { data: { identity: { first_name: name, age: 34 } } });
  expect(model.status()).toBe(201);
  const { card } = await read(page, `/characters/${(await model.json()).id}`);
  const opening = {
    title: 'Ultimo giro da {{char}}',
    description: '{{char}} e {{user}} si sono scambiati il numero.',
    setting: 'Un bar del porto, di notte.',
    opening_message: 'Sto chiudendo la cassa. Sei ancora sveglio, {{user}}?',
  };
  return { card, opening, card_shortened: false };
}

async function read(page, path) {
  const answer = await page.request.get(`/api/v1${path}`);
  expect(answer.status()).toBe(200);
  return answer.json();
}

const scenarioTick = (page, name) =>
  page.getByRole('checkbox', { name: `Salva anche lo scenario «Ultimo giro da ${name}»` });

const scenariosOf = async (page, id) => (await read(page, `/scenarios?character_id=${id}`)).items;

test('a card gives a character with its picture, a scenario and its lore (T-CHR-30)', async ({ page }) => {
  const name = nameOf('Selma');
  const result = await drafted(page, name);
  const { drafts, portraits } = await playModels(page, result);
  await page.setViewportSize({ width: 360, height: 740 });

  await page.goto('/characters/new');
  await pick(page, choose(page), pictureFile(cardOf(name)));
  await expect(titleOf(page, name)).toBeFocused();
  await expect(page.getByText('Non uso: le istruzioni per il modello.')).toBeVisible();
  await expect(page.getByText('La card ha anche 2 voci di lore:')).toBeVisible();

  await page.getByText(TEXT).click();
  const text = page.getByRole('textbox', { name: TEXT });
  const given = await text.inputValue();
  expect(given).toContain('works the night shift in a bar');
  const corrected = given.replace('a bar', 'a bookshop');
  await text.fill(corrected);

  await expect(pictureTick(page)).not.toBeChecked();
  await expect(page.getByText("Nessuno l'ha controllata")).toHaveCount(0);
  await pictureTick(page).check();
  expect(await axeViolations(page)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);

  await create(page).click();
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(name);
  expect(drafts).toEqual([{ description: '', ai_card_text: corrected.trim(), language: 'it' }]);
  await expect(page.getByTestId('portrait')).toHaveAttribute('src', /^blob:/);
  await expect(scenarioTick(page, name)).toBeChecked();
  // The persona of a new chat, which the list has first.
  const [{ name: user }] = (await read(page, '/personas?status=active')).items;
  await expect(page.getByText(`${name} e ${user} si sono scambiati il numero.`)).toBeVisible();
  await expect(page.getByText(`Sei ancora sveglio, ${user}?`)).toBeVisible();
  await expect(loreTick(page)).not.toBeChecked();
  await loreTick(page).check();
  expect(await axeViolations(page)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360);

  const { id } = await answerTo(page, 'POST', '/api/v1/characters', () => save(page));
  await expect(page).toHaveURL(new RegExp(`/characters/${id}/edit$`));
  await expect(page.getByText('Ho salvato anche lo scenario.')).toBeVisible();
  await expect(page.getByText('Ho aggiunto 2 voci di lore della card.')).toBeVisible();
  expect(portraits).toEqual([]);

  const avatars = await read(page, `/characters/${id}/assets?kind=avatar`);
  expect(avatars.items.filter((item) => item.is_primary)).toHaveLength(1);
  // A chat puts the names into the texts, and nothing puts one into a title.
  expect(await scenariosOf(page, id)).toMatchObject([
    { ...result.opening, title: `Ultimo giro da ${name}`, character_id: id, language: 'it' },
  ]);
  const book = await read(page, `/characters/${id}/lore`);
  const { items: entries } = await read(page, `/lore/books/${book.id}/entries`);
  expect(entries).toMatchObject([
    { keys: ['harbour'], content: 'The harbour closes at four.', constant: false, enabled: true },
    { keys: ['lighthouse'], content: 'The lighthouse is dark.', constant: false, enabled: true },
  ]);
});

test('the import leads there, and another name takes neither picture nor lore (T-CHR-30)', async ({ page }) => {
  const [name, other, last] = [nameOf('Nives'), nameOf('Bruna'), nameOf('Carla')];
  const result = await drafted(page, other);
  const { drafts, portraits } = await playModels(page, result);

  await page.goto('/characters');
  await pick(page, page.getByRole('button', { name: 'Importa un personaggio' }), pictureFile(cardOf(name)));
  await expect(page).toHaveURL(/\/characters\/new$/);
  await expect(titleOf(page, name)).toBeFocused();
  await pictureTick(page).check();

  await create(page).click();
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(other);
  expect(drafts).toHaveLength(1);
  await expect(page.getByText(`Il personaggio non ha lo stesso nome della card (${name}).`)).toContainText(
    "L'immagine della card mostrerebbe qualcun altro, quindi disegno un ritratto. " +
      'Le voci di lore della card parlano di qualcun altro, quindi non si possono aggiungere.',
  );
  await expect(loreTick(page)).toHaveCount(0);
  await expect(page.getByTestId('portrait')).toHaveAttribute('src', '/media/portraits/ritratto/original');
  expect(portraits).toHaveLength(1);
  await expect(scenarioTick(page, other)).toBeChecked();
  await page.getByLabel('Nome', { exact: true }).fill(last);
  await scenarioTick(page, last).uncheck();

  const { id } = await answerTo(page, 'POST', '/api/v1/characters', () => save(page));
  await expect(page).toHaveURL(new RegExp(`/characters/${id}/edit$`));
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(last);
  expect(await scenariosOf(page, id)).toEqual([]);
  expect((await read(page, `/characters/${id}/lore`)).entry_count).toBe(0);
});

test('a file that gives no character says why (T-CHR-30)', async ({ page }) => {
  await page.goto('/characters/new');
  const alert = page.getByRole('alert');
  await pick(page, choose(page), { name: 'foto.png', mimeType: 'image/png', buffer: png() });
  await expect(alert).toContainText("In questa immagine non c'è una card.");
  await pick(page, choose(page), jsonFile(cardOf(nameOf('Marta'), 16)));
  await expect(alert).toContainText('Questa card parla di un minorenne.');
  await expect(create(page)).toBeDisabled();
});
