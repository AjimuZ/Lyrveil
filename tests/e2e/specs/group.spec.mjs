// T-GRP-12, a chat with two characters from its start to a reload, and T-GRP-21, a group of three on a phone: a scenario,
// Fai parlare, who leaves and who comes. Through nginx and the real backend. The fake KoboldCpp writes the same words for
// everybody, so the names are what tells the replies apart.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { openChat, sendText, uniqueName } from '../support/chats.mjs';

const REPLY = 'Ciao, sono qui.';

/** Creates a character through the API and returns its id and its first name, which no other test uses. */
async function newCharacter(page, base, gender) {
  const name = uniqueName(base);
  const created = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: gender } },
  });
  expect(created.status()).toBe(201);
  return { id: (await created.json()).id, name };
}

/** The bubbles written by the characters. */
function replies(page) {
  return page.locator('li.message:not(.mine)');
}

/** Waits until the finished replies on screen are those of `names`, in this order. */
async function expectReplies(page, names) {
  await expect(replies(page)).toHaveCount(names.length, { timeout: 30_000 });
  for (const [index, name] of names.entries()) {
    // The second character starts once the first has finished.
    await expect(replies(page).nth(index)).toContainText(REPLY, { timeout: 30_000 });
    await expect(replies(page).nth(index)).toContainText(`${name}:`);
  }
}

/** Waits until the character `name` has written `count` replies, all finished. */
async function expectRepliesOf(page, name, count) {
  const theirs = page.locator('li.message:not(.mine)[data-status="complete"]').filter({ hasText: `${name}:` });
  await expect(theirs.filter({ hasText: REPLY })).toHaveCount(count, { timeout: 30_000 });
}

/** Checks what is on screen with axe, and that nothing makes it scroll sideways. */
async function expectClean(page) {
  expect(await axeViolations(page)).toEqual([]);
  expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);
}

test('two characters answer in one chat, or only the one called by name (T-GRP-12)', async ({ page }) => {
  await page.goto('/chats');
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();
  const { name: alba } = await newCharacter(page, 'Alba', 'femminile');
  const { name: dario } = await newCharacter(page, 'Dario', 'maschile');

  await page.getByRole('button', { name: 'Nuova conversazione' }).click();
  const dialog = page.getByRole('dialog', { name: 'Nuova conversazione' });
  await dialog.getByLabel('Personaggio').selectOption({ label: alba });
  await dialog.getByRole('group', { name: 'Insieme a' }).getByRole('checkbox', { name: dario }).check();
  expect(await axeViolations(page)).toEqual([]);
  await dialog.getByRole('button', { name: 'Inizia conversazione' }).click();
  await expect(dialog).toBeHidden();

  await openChat(page, `${alba}, ${dario}`);
  await sendText(page, 'Ciao a tutti e due!');
  await expectReplies(page, [alba, dario]);

  await sendText(page, `${dario}, ci sei?`);
  await expectReplies(page, [alba, dario, dario]);
  expect(await axeViolations(page)).toEqual([]);

  // The stored messages know who wrote them.
  await page.reload();
  await expectReplies(page, [alba, dario, dario]);
});

test.describe('on a phone', () => {
  test.use({ viewport: { width: 360, height: 740 } });

  test('a group of three starts from a scenario, one is made to write, one leaves and one comes (T-GRP-21)', async ({
    page,
  }) => {
    test.setTimeout(180_000);
    await page.goto('/chats');
    await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();
    const alba = await newCharacter(page, 'Alba', 'femminile');
    const bruno = await newCharacter(page, 'Bruno', 'maschile');
    const carla = await newCharacter(page, 'Carla', 'femminile');
    const dora = await newCharacter(page, 'Dora', 'femminile');
    // The scenario is made for the second character, which writes its opening message.
    const scenario = uniqueName('Cena');
    const created = await page.request.post('/api/v1/scenarios', {
      data: { title: scenario, opening_message: 'Sono {{char}}, la cena è pronta.', character_id: bruno.id },
    });
    expect(created.status()).toBe(201);

    await page.getByRole('button', { name: 'Nuova conversazione' }).click();
    const start = page.getByRole('dialog', { name: 'Nuova conversazione' });
    await start.getByLabel('Personaggio').selectOption({ label: alba.name });
    const others = start.getByRole('group', { name: 'Insieme a' });
    await others.getByRole('checkbox', { name: bruno.name }).check();
    await others.getByRole('checkbox', { name: carla.name }).check();
    await expect(start.getByText('A ogni messaggio rispondono in due')).toBeVisible();
    await start.getByLabel('Scenario', { exact: true }).selectOption({ label: scenario });
    await expectClean(page);
    await start.getByRole('button', { name: 'Inizia conversazione' }).click();
    await expect(start).toBeHidden();

    await openChat(page, `${alba.name}, ${bruno.name}, ${carla.name}`);
    await expect(replies(page)).toHaveCount(1);
    await expect(replies(page)).toContainText(`${bruno.name}:`);
    await expect(replies(page)).toContainText(`Sono ${bruno.name}, la cena è pronta.`);

    // Before the user has written nobody can be made to write, and the menu says why.
    const speak = page.getByRole('button', { name: 'Fai parlare qualcuno' });
    const menu = page.getByRole('menu', { name: 'Fai parlare qualcuno' });
    await speak.click();
    await expect(menu.getByRole('menuitem')).toHaveCount(3);
    await expect(page.getByText('Scrivi prima un messaggio: poi puoi scegliere chi risponde.')).toBeVisible();
    await expect(menu.getByRole('menuitem', { name: carla.name })).toHaveAttribute('aria-disabled', 'true');
    await expectClean(page);
    await page.keyboard.press('Escape');
    await expect(menu).toBeHidden();
    const field = await page.getByLabel('Scrivi un messaggio').boundingBox();
    expect(field.width).toBeGreaterThanOrEqual(170);

    // Two answer a message that names nobody, and everybody this one.
    await sendText(page, 'Ciao a tutti!');
    for (const { name } of [alba, bruno, carla]) {
      await expectRepliesOf(page, name, 1);
    }
    await speak.click();
    await menu.getByRole('menuitem', { name: carla.name }).click();
    await expect(menu).toBeHidden();
    await expectRepliesOf(page, carla.name, 2);
    await expect(replies(page)).toHaveCount(5);
    await expect(replies(page).last()).toContainText(`${carla.name}:`);

    await page.getByRole('link', { name: /^Dettagli di / }).click();
    await page.getByRole('tab', { name: 'Chat' }).click();
    const members = page.getByTestId('details-members');
    await expect(members.getByTestId('group-member')).toHaveCount(3);
    await expect(page.getByLabel('Chi risponde')).toBeVisible();
    await expectClean(page);

    // Who leaves can come back until somebody writes.
    const leave = members.getByRole('button', { name: `Rimuovi ${bruno.name} dal gruppo` });
    const question = page.getByRole('dialog', { name: `Rimuovere ${bruno.name} dal gruppo?` });
    await leave.click();
    await expectClean(page);
    await question.getByRole('button', { name: 'Rimuovi', exact: true }).click();
    await expect(question).toBeHidden();
    await expect(members.getByTestId('group-member')).toHaveCount(2);
    await members.getByRole('button', { name: `Annulla la rimozione di ${bruno.name}` }).click();
    await expect(members.getByTestId('group-member')).toHaveCount(3);
    await leave.click();
    await question.getByRole('button', { name: 'Rimuovi', exact: true }).click();
    await expect(members.getByTestId('group-removed')).toContainText(`Hai rimosso ${bruno.name}`);

    await members.getByRole('button', { name: 'Aggiungi personaggi' }).click();
    const add = page.getByRole('dialog', { name: 'Aggiungi al gruppo' });
    await add.getByRole('checkbox', { name: dora.name }).check();
    await expect(add.getByRole('checkbox', { name: bruno.name })).toHaveCount(0);
    await expect(add.getByText('Chi aggiungi legge tutta la chat')).toBeVisible();
    await expectClean(page);
    await add.getByRole('button', { name: 'Aggiungi', exact: true }).click();
    await expect(add).toBeHidden();
    await expect(members.getByTestId('group-member')).toHaveCount(3);
    await expect(members.getByTestId('group-member').last()).toContainText(dora.name);

    // The chat says it where it happened: before what is written from now on.
    await page.getByRole('button', { name: 'Torna alla chat' }).click();
    const names = `${alba.name}, ${carla.name}, ${dora.name}`;
    await expect(page.getByRole('heading', { level: 1, name: names })).toBeVisible();
    const lines = page.locator('li.line:not(.day)');
    const told = [`Hai rimosso ${bruno.name}`, `Hai aggiunto ${dora.name}`];
    await expect(lines).toHaveText(told);
    await sendText(page, `${dora.name}, ci sei?`);
    await expectRepliesOf(page, dora.name, 1);
    await expect(page.locator('li.line:not(.day) ~ li.message')).toHaveCount(2);
    await expectClean(page);

    // All of it is stored, and who left still remembers the group.
    await page.reload();
    await expect(lines).toHaveText(told);
    await expect(page.locator('li.line:not(.day) ~ li.message')).toHaveCount(2);
    await expectRepliesOf(page, bruno.name, 1);
    await page.goto(`/characters/${bruno.id}/memory`);
    const chats = page.getByLabel('Conversazione', { exact: true }).locator('option');
    await expect(chats).toHaveText(['Tutte le conversazioni', `${names} (non è più nel gruppo)`]);
  });
});
