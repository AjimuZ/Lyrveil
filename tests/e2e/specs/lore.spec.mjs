// T-LOR-07 (P12.5b): create a world, add an entry, link it to two characters, use **Prova le parole chiave** and see the
// entry under **Voci di lore** of a reply; then remove one link and see that the next reply no longer reads the world.
// T-LOR-09: export a world, import the file as a new one, read the report, and see the reason of a refused file.
// T-LOR-11: start a chat from a world, with the world and a character linked to it already chosen.
// T-LOR-13: copy a world, which opens the copy with its entries and with no link.
// T-LOR-16: have the text model propose a world and more entries, correct them and save them; a proposal that nobody
// saved is not lost without a question.
// Through nginx and the real backend with the fake runtimes behind it. In T-LOR-16 the page plays the text model, whose
// job the backend's own tests cover (T-LOR-14).
//
// All tests share one database, so each test uses names unique to the run and looks only at them. The characters and
// their chat are set up through the API; the world, its entry, the links and the keyword test are driven in the browser.
// The diagnostic mode is turned on through `PATCH /settings` for the one reply that is inspected and off again after.
// This spec was written but not run in this change.
import { readFileSync } from 'node:fs';

import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { openChat, uniqueName } from '../support/chats.mjs';

async function makeCharacter(page, name) {
  const created = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: 'femminile' } },
  });
  expect(created.status()).toBe(201);
  return (await created.json()).id;
}

/** Sends a message and waits until the reply is complete; returns the reply's id. */
async function sendAndWait(page, chatId, content) {
  const sent = await page.request.post(`/api/v1/conversations/${chatId}/messages`, { data: { content } });
  expect(sent.status()).toBe(202);
  const replyId = (await sent.json()).reply.id;
  await expect
    .poll(
      async () => {
        const latest = await (await page.request.get(`/api/v1/conversations/${chatId}/messages`)).json();
        return latest.items.find((item) => item.id === replyId)?.status;
      },
      { timeout: 60_000 },
    )
    .toBe('complete');
  return replyId;
}

test('a world with an entry is linked to two characters, tested, and read by a reply until a link is removed (T-LOR-07)', async ({
  page,
}) => {
  const first = uniqueName('Marta');
  const second = uniqueName('Livia');
  const world = uniqueName('Aldara');
  const firstId = await makeCharacter(page, first);
  const secondId = await makeCharacter(page, second);
  const chat = await page.request.post('/api/v1/conversations', { data: { character_id: firstId } });
  expect(chat.status()).toBe(201);
  const chatId = (await chat.json()).id;
  const setMode = (on) => page.request.patch('/api/v1/settings', { data: { 'app.diagnostic_mode': on } });

  // The world is created from the list and opens in its editor.
  await page.goto('/worlds');
  await page.getByRole('button', { name: 'Nuovo mondo' }).click();
  await page.getByLabel('Nome', { exact: true }).fill(world);
  await page.getByRole('button', { name: 'Crea mondo' }).click();
  await expect(page).toHaveURL(/\/worlds\/[^/]+$/);
  const worldId = new URL(page.url()).pathname.split('/').pop();
  await expect(page.getByRole('button', { name: 'Nuova voce' })).toBeVisible();

  // An entry with one key.
  await page.getByRole('button', { name: 'Nuova voce' }).click();
  await page.getByLabel('Titolo', { exact: true }).fill('Il faro');
  await page.getByLabel('Contenuto', { exact: true }).fill('Il faro di Aldara ha una luce bianca che si vede da lontano.');
  await page.getByLabel('Parole chiave', { exact: true }).fill('faro');
  await page.getByRole('button', { name: 'Salva voce' }).click();
  await expect(page.getByRole('listitem').filter({ hasText: 'Il faro di Aldara' })).toBeVisible();

  // The world is linked to both characters from its editor.
  const targets = page.getByTestId('world-targets');
  await expect(targets.getByText('Questo mondo non è collegato a nulla: nessuna risposta lo legge.')).toBeVisible();
  for (const name of [first, second]) {
    await targets.getByLabel('Destinazione', { exact: true }).selectOption({ label: name });
    await targets.getByRole('button', { name: 'Collega', exact: true }).click();
    await expect(targets.getByTestId('world-target').filter({ hasText: name })).toBeVisible();
  }
  const links = await (await page.request.get(`/api/v1/lore/books/${worldId}/links`)).json();
  expect(links.items.map((item) => item.character_id).sort()).toEqual([firstId, secondId].sort());

  // **Prova le parole chiave**: the pasted text activates the entry because of its key; a text without it does not.
  const keywordTest = page.getByTestId('keyword-test');
  await keywordTest.getByLabel('Testo da provare').fill('Vedo un faro in lontananza.');
  await keywordTest.getByRole('button', { name: 'Prova il testo' }).click();
  const entry = keywordTest.getByTestId('keyword-test-entry').filter({ hasText: 'Il faro' });
  await expect(entry).toHaveAttribute('data-active', 'true');
  await expect(entry).toContainText('Compare la parola chiave «faro».');
  await expect(keywordTest.getByTestId('keyword-test-summary')).toContainText('1 su 1 voci');
  await keywordTest.getByLabel('Testo da provare').fill('Il mare è calmo oggi.');
  await keywordTest.getByRole('button', { name: 'Prova il testo' }).click();
  await expect(entry).toHaveAttribute('data-active', 'false');
  await expect(entry).toContainText('Nessuna parola chiave compare nel testo.');

  // A reply to a message with the key reads the entry, and diagnostic mode lists it under **Voci di lore**.
  try {
    expect((await setMode(true)).status()).toBe(200);
    const firstReply = await sendAndWait(page, chatId, 'Hai visto il faro?');
    await page.goto(`/characters/${firstId}/memory?conversation=${chatId}`);
    await page.getByRole('button', { name: 'Diagnostica' }).click();
    await page.getByLabel('Risposta', { exact: true }).selectOption({ index: 1 });
    await expect(page.getByRole('heading', { name: 'Voci di lore' })).toBeVisible();
    const used = page.getByTestId('diagnostics-lore-entry').filter({ hasText: 'Il faro' });
    await expect(used).toBeVisible();
    await expect(used).toContainText(world);
    await expect(used).toContainText('Parola chiave: faro');
    const stored = await (await page.request.get(`/api/v1/messages/${firstReply}/diagnostics`)).json();
    expect(stored.lore_refs.map((ref) => ref.title)).toEqual(['Il faro']);

    // The character's profile lists the world and unlinks it; the world and the other link stay.
    await page.goto(`/characters/${firstId}`);
    const linked = page.getByTestId('world-links');
    await expect(linked.getByTestId('world-link').filter({ hasText: world })).toBeVisible();
    await linked.getByRole('button', { name: `Scollega il mondo «${world}»` }).click();
    await expect(linked.getByText('Nessun mondo collegato.')).toBeVisible();
    const afterLinks = await (await page.request.get(`/api/v1/lore/links?character_id=${firstId}`)).json();
    expect(afterLinks.items).toEqual([]);
    const remaining = await (await page.request.get(`/api/v1/lore/books/${worldId}/links`)).json();
    expect(remaining.items.map((item) => item.character_id)).toEqual([secondId]);
    expect((await page.request.get(`/api/v1/lore/books/${worldId}`)).status()).toBe(200);

    // The next reply to the same kind of message no longer reads the world.
    const secondReply = await sendAndWait(page, chatId, 'Il faro è ancora acceso?');
    const next = await (await page.request.get(`/api/v1/messages/${secondReply}/diagnostics`)).json();
    expect(next.lore_refs).toEqual([]);
  } finally {
    await setMode(false);
  }
});

test('a world is exported, its file imports as a new world with a report, and a foreign file is refused (T-LOR-09)', async ({
  page,
}) => {
  const world = uniqueName('Merenia');
  const created = await page.request.post('/api/v1/lore/worlds', { data: { name: world } });
  expect(created.status()).toBe(201);
  const worldId = (await created.json()).id;
  for (const entry of [
    { title: 'Il porto', content: 'Il porto di Merenia chiude al tramonto.', keys: ['porto'] },
    { title: 'La torre', content: 'La torre suona a mezzogiorno.', keys: ['torre'], enabled: false },
  ]) {
    expect((await page.request.post(`/api/v1/lore/books/${worldId}/entries`, { data: entry })).status()).toBe(201);
  }

  await page.goto(`/worlds/${worldId}`);
  const download = page.waitForEvent('download');
  await page.getByRole('button', { name: 'Esporta', exact: true }).click();
  const file = await download;
  expect(file.suggestedFilename()).toMatch(/\.lorebook\.json$/);
  const bytes = readFileSync(await file.path());
  const document = JSON.parse(bytes.toString('utf8'));
  expect(document.spec).toBe('lorebook_v3');
  expect(document.data.entries).toHaveLength(2);

  // The same file under another name, with an entry that uses regular expressions: imported, turned off and reported.
  const copy = uniqueName('Merenia');
  document.data.name = copy;
  document.data.entries.push({ ...document.data.entries[0], name: 'Il molo', use_regex: true });
  await page.goto('/worlds');
  const chooser = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: 'Importa mondo' }).click();
  await (await chooser).setFiles({
    name: file.suggestedFilename(),
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(document)),
  });
  const report = page.getByTestId('world-import');
  await expect(report.getByRole('heading')).toHaveText(
    `Mondo «${copy}» importato con 3 voci. 2 voci sono disattivate.`,
  );
  await expect(report.getByRole('listitem').filter({ hasText: 'Il molo' })).toContainText('espressioni regolari');
  await report.getByRole('link', { name: 'Apri il mondo' }).click();
  await expect(page).toHaveURL(/\/worlds\/[^/]+$/);
  expect(new URL(page.url()).pathname.split('/').pop()).not.toBe(worldId);
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(copy);
  await expect(page.getByRole('listitem').filter({ hasText: 'Il porto di Merenia' }).first()).toBeVisible();

  await page.goto('/worlds');
  const second = page.waitForEvent('filechooser');
  await page.getByRole('button', { name: 'Importa mondo' }).click();
  await (await second).setFiles({ name: 'altro.json', mimeType: 'application/json', buffer: Buffer.from('{"spec":"altro"}') });
  await expect(page.getByRole('alert').filter({ hasText: 'lorebook' })).toBeVisible();
});

test('a world is copied with its entries and without its links, and the copy opens (T-LOR-13)', async ({ page }) => {
  const world = uniqueName('Ondara');
  const created = await page.request.post('/api/v1/lore/worlds', { data: { name: world, scan_depth: 6 } });
  expect(created.status()).toBe(201);
  const worldId = (await created.json()).id;
  for (const entry of [
    { title: 'Il porto', content: 'Il porto di Ondara chiude al tramonto.', keys: ['porto'] },
    { title: 'La torre', content: 'La torre suona a mezzogiorno.', keys: ['torre'], enabled: false },
  ]) {
    expect((await page.request.post(`/api/v1/lore/books/${worldId}/entries`, { data: entry })).status()).toBe(201);
  }
  const characterId = await makeCharacter(page, uniqueName('Marta'));
  const link = await page.request.post(`/api/v1/lore/books/${worldId}/links`, { data: { character_id: characterId } });
  expect(link.status()).toBe(201);

  await page.goto(`/worlds/${worldId}`);
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(world);
  await expect(page.getByTestId('world-target')).toHaveCount(1);
  const duplicate = page.getByRole('button', { name: 'Duplica', exact: true });
  await expect(duplicate).toHaveAccessibleDescription('La copia ha le stesse voci e nessun collegamento.');
  await duplicate.press('Enter');

  // The screen is the same one, with the data of the copy and the focus on its heading.
  await expect(page.getByLabel('Nome', { exact: true })).toHaveValue(`${world} (copia)`);
  await expect(page).not.toHaveURL(new RegExp(worldId));
  await expect(page.getByRole('heading', { level: 1 })).toBeFocused();
  await expect(page.getByLabel('Messaggi da leggere')).toHaveValue('6');
  await expect(page.getByRole('listitem').filter({ hasText: 'Il porto di Ondara' })).toBeVisible();
  await expect(page.getByRole('listitem').filter({ hasText: 'La torre suona' })).toContainText('Disattivata');
  await expect(page.getByText('Questo mondo non è collegato a nulla: nessuna risposta lo legge.')).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  const links = await (await page.request.get(`/api/v1/lore/books/${worldId}/links`)).json();
  expect(links.items.map((item) => item.character_id)).toEqual([characterId]);
});

/**
 * Plays the text model for the page: every request for a draft gets the next one of `proposals`, at the third read of
 * its job. Returns what the page asked for.
 */
async function playStories(page, proposals) {
  const asked = [];
  const reads = new Map();
  const queued = (id) => ({ id, kind: 'story_draft', status: 'queued', queue_position: 1 });
  await page.route('**/api/v1/lore/drafts', async (route) => {
    asked.push(route.request().postDataJSON());
    await route.fulfill({ status: 202, json: queued(`storia-${asked.length}`) });
  });
  await page.route('**/api/v1/jobs/storia-*', async (route) => {
    const id = route.request().url().split('/').pop();
    reads.set(id, (reads.get(id) ?? 0) + 1);
    const done = reads.get(id) > 2;
    await route.fulfill({
      json: {
        ...queued(id),
        status: done ? 'completed' : 'running',
        queue_position: 0,
        stage: 'run',
        attempt: 1,
        max_attempts: 2,
        error_code: null,
        error_detail: null,
        result: done ? proposals[Number(id.split('-')[1]) - 1] : null,
      },
    });
  });
  return asked;
}

test('the text model proposes a world and more entries, and the user corrects and saves them (T-LOR-16)', async ({ page }) => {
  const world = uniqueName('Brumora');
  const nothing = { blocked: 0, repeated: 0, unusable: 0 };
  const inn = { title: 'La locanda', content: 'La locanda del porto la gestisce Oreste.', keys: ['locanda', 'oste'] };
  const market = { title: 'Il mercato', content: 'Il mercato si tiene ogni sabato.', keys: ['mercato'] };
  const asked = await playStories(page, [
    {
      task: 'world',
      name: 'Brumora',
      description: 'Una città di mare avvolta dalla nebbia.',
      entries: [
        { title: 'Il porto', content: 'Il porto dorme sotto la nebbia.', keys: ['porto', 'moli'] },
        { title: 'Il faro', content: 'La luce del faro è spenta da anni.', keys: ['faro'] },
        { title: 'Il drago', content: 'Un drago dorme sotto il faro.', keys: ['drago'] },
      ],
      left_out: { ...nothing, repeated: 1 },
    },
    { task: 'entries', entries: [inn, market], left_out: nothing },
    { task: 'entries', entries: [market], left_out: nothing },
  ]);
  const dialogs = [];
  const answerNext = (accept) =>
    page.once('dialog', async (dialog) => {
      dialogs.push(dialog.type());
      await (accept ? dialog.accept() : dialog.dismiss());
    });
  const entry = (number) => page.getByRole('group', { name: `Voce ${number}`, exact: true });

  // The form asks for a description, or for a name as before.
  await page.goto('/worlds');
  await page.getByRole('button', { name: 'Nuovo mondo' }).click();
  const question = page.getByRole('textbox', { name: 'Fallo scrivere al modello' });
  const propose = page.getByRole('button', { name: 'Proponi il mondo' });
  await expect(propose).toBeDisabled();
  await question.fill('Una città di mare con la nebbia.');
  expect(await axeViolations(page)).toEqual([]);
  await propose.click();
  await expect(page.getByTestId('story-progress')).toHaveText('Il modello sta scrivendo…');

  // The proposal is in the form, to be corrected.
  const name = page.getByLabel('Nome', { exact: true });
  await expect(name).toHaveValue('Brumora');
  await expect(page.getByRole('heading', { level: 2, name: 'Nuovo mondo' })).toBeFocused();
  await expect(page.getByRole('heading', { level: 3, name: '3 voci proposte, non ancora salvate.' })).toBeVisible();
  await expect(page.getByText('1 voce è stata scartata')).toBeVisible();
  expect(asked[0]).toEqual({ description: 'Una città di mare con la nebbia.', language: 'it', book_id: null });
  expect(await axeViolations(page)).toEqual([]);
  await name.fill(world);
  await entry(2).getByLabel('Contenuto').fill('La luce del faro è accesa.');
  await page.getByRole('button', { name: 'Togli la voce 3' }).click();
  await page.getByRole('button', { name: 'Aggiungi una voce' }).click();
  await expect(entry(3).getByLabel('Titolo')).toBeFocused();
  await entry(3).getByLabel('Contenuto').fill('Le campane suonano quando la nebbia si alza.');
  await entry(3).getByLabel('Parole chiave').fill('campane, nebbia');

  // Leaving asks first, and the user stays.
  answerNext(false);
  await page.getByRole('button', { name: 'Annulla', exact: true }).click();
  await expect(name).toHaveValue(world);
  await page.getByRole('button', { name: 'Crea mondo' }).click();
  await expect(page).toHaveURL(/\/worlds\/[^/]+$/);
  const worldId = new URL(page.url()).pathname.split('/').pop();
  const saved = async () => (await (await page.request.get(`/api/v1/lore/books/${worldId}/entries`)).json()).items;
  expect((await saved()).map((item) => [item.title, item.content, item.keys])).toEqual([
    ['Il porto', 'Il porto dorme sotto la nebbia.', ['porto', 'moli']],
    ['Il faro', 'La luce del faro è accesa.', ['faro']],
    ['', 'Le campane suonano quando la nebbia si alza.', ['campane', 'nebbia']],
  ]);

  // More entries for the same world, on a phone.
  await page.setViewportSize({ width: 390, height: 844 });
  const more = page.getByText('Aggiungi voci da una descrizione');
  expect((await more.boundingBox())?.height ?? 0).toBeGreaterThanOrEqual(44);
  await more.focus();
  await more.press('Enter');
  const missing = page.getByRole('textbox', { name: 'Che cosa manca' });
  await missing.fill('La locanda e il mercato.');
  await page.getByRole('button', { name: 'Proponi le voci' }).click();
  await expect(page.getByRole('heading', { level: 3, name: '2 voci proposte, non ancora salvate.' })).toBeFocused();
  expect(asked[1]).toEqual({ description: 'La locanda e il mercato.', language: 'it', book_id: worldId });
  expect(await axeViolations(page)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
  await page.getByRole('button', { name: 'Togli la voce 2' }).click();
  await page.getByRole('button', { name: 'Salva 1 voce' }).click();
  await expect(page.getByTestId('entries-saved')).toHaveText('1 voce aggiunta.');
  await expect(more).toBeFocused();
  await expect(page.getByRole('listitem').filter({ hasText: inn.content })).toBeVisible();
  expect(await saved()).toHaveLength(4);

  // A second request; its proposal is not saved, so the browser and the app ask before it goes.
  await missing.fill('Il mercato.');
  await page.getByRole('button', { name: 'Proponi le voci' }).click();
  await expect(entry(1).getByLabel('Contenuto')).toHaveValue(market.content);
  answerNext(false);
  await page.getByRole('link', { name: 'Tutti i mondi' }).click();
  await expect(page.getByRole('button', { name: 'Salva 1 voce' })).toBeVisible();
  answerNext(true);
  await page.reload();
  await expect(page.getByRole('listitem').filter({ hasText: inn.content })).toBeVisible();
  await expect(page.getByTestId('proposed-entry')).toHaveCount(0);
  expect(await saved()).toHaveLength(4);
  expect(dialogs).toEqual(['confirm', 'confirm', 'beforeunload']);
});

test('a chat starts from a world, with a character linked to it and one more world (T-LOR-11)', async ({ page }) => {
  const ids = [];
  const names = [uniqueName('Selvana'), uniqueName('Ostrea'), uniqueName('Nevara')];
  for (const name of names) {
    const created = await page.request.post('/api/v1/lore/worlds', { data: { name } });
    expect(created.status()).toBe(201);
    ids.push((await created.json()).id);
  }
  const linked = uniqueName('Marta');
  const linkedId = await makeCharacter(page, linked);
  // Another character is newer, and the picker proposes the newest one when a chat starts from nowhere.
  await makeCharacter(page, uniqueName('Livia'));
  const link = await page.request.post(`/api/v1/lore/books/${ids[0]}/links`, { data: { character_id: linkedId } });
  expect(link.status()).toBe(201);

  await page.goto('/worlds');
  await page.getByRole('listitem').filter({ hasText: names[0] }).getByRole('link', { name: 'Inizia conversazione' }).click();
  const dialog = page.getByRole('dialog', { name: 'Nuova conversazione' });
  await expect(dialog.getByLabel('Personaggio')).toHaveValue(linkedId);
  const worlds = dialog.getByRole('group', { name: 'Mondi' });
  const chip = (name) => worlds.getByRole('button', { name, exact: true });
  await expect(chip(names[0])).toHaveAttribute('aria-pressed', 'true');
  await expect(chip(names[1])).toHaveAttribute('aria-pressed', 'false');
  // The address keeps no trace of the world, so a reload does not open the dialog again.
  await expect(page).toHaveURL(/\/chats$/);

  await chip(names[1]).click();
  await chip(names[2]).press('Space');
  await expect(chip(names[2])).toHaveAttribute('aria-pressed', 'true');
  await chip(names[2]).press('Space');
  await expect(chip(names[2])).toHaveAttribute('aria-pressed', 'false');
  expect(await axeViolations(page)).toEqual([]);
  await dialog.getByRole('button', { name: 'Inizia conversazione' }).click();
  await expect(dialog).toBeHidden();

  // The chat has its own link to each chosen world, also to the one that its character already brings.
  const chatId = await openChat(page, linked);
  const links = await (await page.request.get(`/api/v1/lore/links?conversation_id=${chatId}`)).json();
  expect(links.items.map((item) => item.book_id).sort()).toEqual([ids[0], ids[1]].sort());
});
