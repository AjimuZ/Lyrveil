// The conversation list of P02.6a: the minimal character form and a new chat (T-MSG-01), then pin, archive, search and
// the delete after one confirmation (T-MSG-11), and the filter by world (T-MSG-24), through nginx and the real backend
// with the fake runtimes behind it.
//
// All tests share one database, so each test creates characters with names unique to the run and looks only at them.
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';

const run = Date.now().toString(36);
let counter = 0;

/** Returns a first name no other test or run uses, made of letters and digits so that search treats it as one word. */
function uniqueName(base) {
  counter += 1;
  return `${base}${run}x${counter}`;
}

/** The conversation list, whose rows are the only list items on the screen that the tests look at. */
function rows(page) {
  return page.getByRole('list', { name: 'Conversazioni' }).getByRole('listitem');
}

function row(page, title) {
  return rows(page).filter({ hasText: title });
}

/** Opens the new-chat dialog and leaves it on the character form, whether or not characters exist yet. */
async function openCharacterForm(page) {
  await page.getByRole('button', { name: 'Nuova conversazione' }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  // The dialog paints the picker once before its loading note, and shows the form at once when no character exists, so
  // no single look tells that it has settled. Click "Nuovo personaggio" whenever it shows until the name field does;
  // the click only resets an empty form, so repeating it is harmless.
  const create = dialog.getByRole('button', { name: 'Nuovo personaggio' });
  const nameField = dialog.getByLabel('Nome', { exact: true });
  await expect(async () => {
    if (!(await nameField.isVisible()) && (await create.isVisible())) {
      await create.click({ timeout: 1_000 });
    }
    await expect(nameField).toBeVisible({ timeout: 1_000 });
  }).toPass({ timeout: 15_000 });
  return dialog;
}

/** Creates a character with the minimal form and starts a chat with it; the chat's title is the character's name. */
async function startChatWithNewCharacter(page, firstName) {
  const dialog = await openCharacterForm(page);
  await dialog.getByLabel('Nome', { exact: true }).fill(firstName);
  await dialog.getByLabel('Età').fill('30');
  await dialog.getByRole('button', { name: 'Salva personaggio' }).click();
  await dialog.getByRole('button', { name: 'Inizia conversazione' }).click();
  await expect(dialog).toBeHidden();
  await expect(row(page, firstName)).toBeVisible();
}

/** Creates a character and a chat with it through the API; returns the chat's id. The chat's title is the name. */
async function createChat(page, firstName) {
  const character = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: firstName, age: 30, grammatical_gender: 'femminile' } },
  });
  expect(character.status()).toBe(201);
  const characterId = (await character.json()).id;
  const chat = await page.request.post('/api/v1/conversations', { data: { character_id: characterId } });
  expect(chat.status()).toBe(201);
  return (await chat.json()).id;
}

async function chooseAction(page, title, action) {
  await row(page, title).getByRole('button', { name: `Azioni per ${title}` }).click();
  await row(page, title).getByRole('button', { name: action }).click();
}

test.beforeEach(async ({ page }) => {
  await page.goto('/chats');
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();
});

test('the minimal character form validates, creates a character and starts a chat (T-MSG-01)', async ({ page }) => {
  const name = uniqueName('Alba');
  const dialog = await openCharacterForm(page);

  // Nothing is sent while a required value is wrong, and the reasons are shown in Italian.
  await dialog.getByLabel('Età').fill('17');
  await dialog.getByRole('button', { name: 'Salva personaggio' }).click();
  await expect(dialog.getByText('Inserisci un nome da 1 a 80 caratteri.')).toBeVisible();
  await expect(dialog.getByText('L\'età deve essere un numero intero da 18 a 120.')).toBeVisible();

  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map((violation) => ({ rule: violation.id, targets: violation.nodes.map((node) => node.target) }))).toEqual([]);

  await dialog.getByLabel('Nome', { exact: true }).fill(name);
  await dialog.getByLabel('Cognome (facoltativo)').fill('Rossi');
  await dialog.getByLabel('Età').fill('30');
  await dialog.getByLabel('Come parla di sé').selectOption({ label: 'Al femminile' });
  await dialog.getByRole('button', { name: 'Salva personaggio' }).click();

  // The new character is selected in the picker; the chat starts from there.
  await expect(dialog.getByLabel('Personaggio')).toContainText(`${name} Rossi`);
  await dialog.getByRole('button', { name: 'Inizia conversazione' }).click();
  await expect(dialog).toBeHidden();
  await expect(row(page, `${name} Rossi`)).toBeVisible();

  // The chat is stored: it is still there after a reload, and the character can start another one.
  await page.reload();
  await expect(row(page, `${name} Rossi`)).toBeVisible();
  await page.getByRole('button', { name: 'Nuova conversazione' }).click();
  await expect(page.getByRole('dialog').getByLabel('Personaggio')).toContainText(`${name} Rossi`);
  await page.getByRole('button', { name: 'Annulla' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();

  const list = await new AxeBuilder({ page }).analyze();
  expect(list.violations.map((violation) => ({ rule: violation.id, targets: violation.nodes.map((node) => node.target) }))).toEqual([]);
});

test('pin, archive, search and delete work on the list (T-MSG-11)', async ({ page }) => {
  const first = uniqueName('Livia');
  const second = uniqueName('Marta');
  await startChatWithNewCharacter(page, first);
  await startChatWithNewCharacter(page, second);

  // The newest chat is first; pinning the older one moves it to the top, and unpinning puts it back.
  await expect(rows(page).first()).toContainText(second);
  await chooseAction(page, first, 'Fissa in alto');
  await expect(rows(page).first()).toContainText(first);
  await expect(row(page, first)).toContainText('Fissata');
  await chooseAction(page, first, 'Rimuovi dalla cima');
  await expect(row(page, first)).not.toContainText('Fissata');
  await expect(rows(page).first()).toContainText(second);

  // Archive moves a chat to its own tab, and the tab can bring it back.
  await chooseAction(page, first, 'Archivia');
  await expect(row(page, first)).toBeHidden();
  await page.getByRole('button', { name: 'Archiviate' }).click();
  await expect(row(page, first)).toBeVisible();
  await expect(row(page, second)).toBeHidden();
  await chooseAction(page, first, 'Ripristina dall\'archivio');
  await expect(row(page, first)).toBeHidden();
  await page.getByRole('button', { name: 'Attive' }).click();
  await expect(row(page, first)).toBeVisible();

  // Search keeps the matching chat only, says so when nothing matches, and the full list returns when cleared.
  const search = page.getByLabel('Cerca nelle conversazioni');
  await search.fill(first);
  await expect(row(page, first)).toBeVisible();
  await expect(row(page, second)).toBeHidden();
  await search.fill('parolainesistentexyz');
  await expect(page.getByText('Nessuna conversazione corrisponde alla ricerca.')).toBeVisible();
  await search.fill('');
  await expect(row(page, first)).toBeVisible();
  await expect(row(page, second)).toBeVisible();

  // Delete asks once, with the chat's photos checked; Annulla keeps the chat.
  await chooseAction(page, first, 'Elimina');
  const confirmation = page.getByRole('dialog', { name: `Eliminare la chat «${first}»?` });
  await expect(confirmation).toBeVisible();
  await expect(confirmation.getByRole('checkbox', { name: 'Elimina anche le foto di questa chat dalla galleria' })).toBeChecked();
  await confirmation.getByRole('button', { name: 'Annulla' }).click();
  await expect(confirmation).toBeHidden();
  await expect(row(page, first)).toBeVisible();

  // Elimina deletes the chat for good: nothing offers to restore it, and it stays gone after a reload; the second chat
  // was never touched. The reload must not overtake the request: wait for the server's answer to the delete first.
  const deleted = page.waitForResponse((response) => response.request().method() === 'DELETE' && response.url().includes('/conversations/'));
  await chooseAction(page, first, 'Elimina');
  await confirmation.getByRole('button', { name: 'Elimina', exact: true }).click();
  const answer = await deleted;
  expect(answer.ok()).toBe(true);
  expect(new URL(answer.url()).searchParams.get('delete_images')).toBe('true');
  await expect(confirmation).toBeHidden();
  await expect(row(page, first)).toBeHidden();
  await expect(page.getByRole('button', { name: 'Ripristina', exact: true })).toHaveCount(0);
  await page.reload();
  await expect(row(page, first)).toBeHidden();
  await expect(row(page, second)).toBeVisible();
});

test('a world filters the list of its chats (T-MSG-24)', async ({ page }) => {
  const inside = uniqueName('Nives');
  const outside = uniqueName('Greta');
  const worldName = uniqueName('Aldara');
  const chatId = await createChat(page, inside);
  await createChat(page, outside);
  const created = await page.request.post('/api/v1/lore/worlds', { data: { name: worldName } });
  expect(created.status()).toBe(201);
  const book = `/api/v1/lore/books/${(await created.json()).id}`;
  const link = await page.request.post(`${book}/links`, { data: { conversation_id: chatId } });
  expect(link.status()).toBe(201);
  await page.reload();

  const field = page.getByLabel('Mondo', { exact: true });
  const chosen = field.locator('option:checked');
  await expect(chosen).toHaveText('Tutti i mondi');
  await expect(row(page, outside)).toBeVisible();
  await field.selectOption({ label: worldName });
  await expect(row(page, outside)).toBeHidden();
  await expect(row(page, inside)).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  // A reload keeps the choice, and another browser tab lists every chat.
  await page.reload();
  await expect(chosen).toHaveText(worldName);
  await expect(row(page, inside)).toBeVisible();
  await expect(row(page, outside)).toBeHidden();
  const other = await page.context().newPage();
  await other.goto('/chats');
  await expect(row(other, outside)).toBeVisible();
  await expect(other.getByLabel('Mondo', { exact: true }).locator('option:checked')).toHaveText('Tutti i mondi');
  await other.close();

  // An empty list says which world empties it, and its button brings every chat back.
  await page.getByRole('button', { name: 'Archiviate' }).click();
  await expect(page.getByText(`Nessuna conversazione archiviata legge il mondo «${worldName}».`)).toBeVisible();
  await page.getByRole('button', { name: 'Togli il filtro' }).click();
  await expect(field).toBeFocused();
  await expect(chosen).toHaveText('Tutti i mondi');
  await page.getByRole('button', { name: 'Attive' }).click();
  await expect(row(page, inside)).toBeVisible();
  await expect(row(page, outside)).toBeVisible();

  // The world archived elsewhere, by this request, is read by no chat: the open list stops filtering by itself.
  await field.selectOption({ label: worldName });
  await expect(row(page, outside)).toBeHidden();
  expect((await page.request.post(`${book}/archive`)).ok()).toBe(true);
  await expect(row(page, outside)).toBeVisible();
  await expect(page.locator('#chat-world option', { hasText: worldName })).toHaveCount(0);
});
