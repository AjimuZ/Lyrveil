// T-GRP-12, a chat with two characters from its start to a reload, through nginx and the real backend. The fake
// KoboldCpp writes the same words for everybody, so the names are what tells the replies apart.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { openChat, sendText, uniqueName } from '../support/chats.mjs';

const REPLY = 'Ciao, sono qui.';

/** Creates a character through the API and returns its first name, which no other test uses. */
async function newCharacter(page, base, gender) {
  const name = uniqueName(base);
  const created = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: gender } },
  });
  expect(created.status()).toBe(201);
  return name;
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

test('two characters answer in one chat, or only the one called by name (T-GRP-12)', async ({ page }) => {
  await page.goto('/chats');
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();
  const alba = await newCharacter(page, 'Alba', 'femminile');
  const dario = await newCharacter(page, 'Dario', 'maschile');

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
