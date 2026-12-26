// P13.9: the conversation's details in their three forms (ADR 0057). Docked beside the chat from 1440 px, a drawer from
// 640 to 1439 px that traps focus, closes with Esc, the backdrop or its button and returns focus to **Dettagli**, and a
// page below 640 px whose Back returns to the chat without leaving a second copy of it in history. The tabs follow
// the WAI-ARIA keyboard pattern, axe finds nothing once the animations have finished, and the links of the details open
// the Memory Studio on the right tab and the gallery on the character. T-LOR-12: on a phone the Chat tab says which
// worlds the chat reads and why, and links and unlinks those of the chat.
//
// The characters and chats are set up through the API, so each test starts from its own chat.
import { expect, test } from '@playwright/test';

import { axeViolations, settleAnimations } from '../support/axe.mjs';
import { openChat, uniqueName } from '../support/chats.mjs';

/** Creates a character and a chat with it through the API; returns their ids. */
async function createChat(page, name) {
  const created = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: 'femminile', occupation: 'fotografa' } },
  });
  expect(created.status()).toBe(201);
  const characterId = (await created.json()).id;
  const chat = await page.request.post('/api/v1/conversations', { data: { character_id: characterId } });
  expect(chat.status()).toBe(201);
  return { characterId, chatId: (await chat.json()).id };
}

function detailsButton(page) {
  return page.getByRole('button', { name: 'Dettagli', exact: true });
}

test.describe('docked from 1440 px', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('stand beside the chat, follow the tab keys, and stay collapsed once collapsed', async ({ page }) => {
    const name = uniqueName('Dock');
    const { chatId } = await createChat(page, name);
    await page.goto(`/chats/${chatId}`);
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();

    const aside = page.locator('aside#context-panel');
    await expect(aside).toBeVisible();
    await expect(aside.getByRole('heading', { level: 2, name })).toBeVisible();
    await expect(aside.getByText('30 anni · fotografa')).toBeVisible();
    await expect(detailsButton(page)).toHaveAttribute('aria-expanded', 'true');
    // One h1 on the screen: the details name the character with an h2 beside the chat.
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
    expect(await axeViolations(page)).toEqual([]);

    // Tabs: only the selected one is in the Tab order; the arrows, Home and End move and select.
    const profile = aside.getByRole('tab', { name: 'Profilo' });
    await expect(profile).toHaveAttribute('aria-selected', 'true');
    await profile.focus();
    await page.keyboard.press('ArrowRight');
    const memory = aside.getByRole('tab', { name: 'Memoria' });
    await expect(memory).toBeFocused();
    await expect(memory).toHaveAttribute('aria-selected', 'true');
    await expect(aside.getByRole('heading', { level: 3, name: 'Ricordi' })).toBeVisible();
    await page.keyboard.press('End');
    await expect(aside.getByRole('tab', { name: 'Chat' })).toHaveAttribute('aria-selected', 'true');
    await expect(aside.getByText('Lingua della chat')).toBeVisible();
    await page.keyboard.press('ArrowRight');
    await expect(profile).toBeFocused();

    // Dettagli collapses the column, and the choice survives a reload.
    await detailsButton(page).click();
    await expect(aside).toHaveCount(0);
    await expect(detailsButton(page)).toHaveAttribute('aria-expanded', 'false');
    await page.reload();
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
    await expect(detailsButton(page)).toHaveAttribute('aria-expanded', 'false');
    await expect(aside).toHaveCount(0);
    await detailsButton(page).click();
    await expect(aside).toBeVisible();
  });
});

for (const size of [
  { width: 1024, height: 768 },
  { width: 1280, height: 800 },
]) {
  test.describe(`a drawer at ${size.width} px`, () => {
    test.use({ viewport: size });

    test('traps focus, closes with Esc, backdrop or button, and returns focus to Dettagli', async ({ page }) => {
      const name = uniqueName('Drawer');
      const { chatId } = await createChat(page, name);
      await page.goto(`/chats/${chatId}`);
      await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
      await expect(page.locator('aside#context-panel')).toHaveCount(0);

      const dialog = page.getByRole('dialog', { name: 'Dettagli della conversazione' });
      await detailsButton(page).click();
      await expect(dialog).toBeVisible();
      await expect(detailsButton(page)).toHaveAttribute('aria-expanded', 'true');
      // Anchored to the right edge, at most 430 px wide; the focus starts on its close button.
      await settleAnimations(page);
      const box = await dialog.boundingBox();
      expect(Math.round(box.width)).toBeLessThanOrEqual(430);
      expect(Math.round(box.x + box.width)).toBe(size.width);
      await expect(dialog.getByRole('button', { name: 'Chiudi i dettagli' })).toBeFocused();
      await expect(dialog.getByRole('heading', { level: 2, name })).toBeVisible();
      expect(await axeViolations(page)).toEqual([]);

      // Tab and Shift+Tab never leave the drawer.
      for (let step = 0; step < 12; step++) {
        await page.keyboard.press('Tab');
        expect(await dialog.evaluate((element) => element.contains(document.activeElement))).toBe(true);
      }
      for (let step = 0; step < 4; step++) {
        await page.keyboard.press('Shift+Tab');
        expect(await dialog.evaluate((element) => element.contains(document.activeElement))).toBe(true);
      }

      // Esc closes it and the focus is back on Dettagli.
      await page.keyboard.press('Escape');
      await expect(dialog).toBeHidden();
      await expect(detailsButton(page)).toBeFocused();
      await expect(detailsButton(page)).toHaveAttribute('aria-expanded', 'false');

      // The backdrop closes it.
      await detailsButton(page).click();
      await expect(dialog).toBeVisible();
      await page.mouse.click(20, size.height / 2);
      await expect(dialog).toBeHidden();
      await expect(detailsButton(page)).toBeFocused();

      // So does its button.
      await detailsButton(page).click();
      await dialog.getByRole('button', { name: 'Chiudi i dettagli' }).click();
      await expect(dialog).toBeHidden();
      await expect(detailsButton(page)).toBeFocused();
      await expect(page).toHaveURL(new RegExp(`/chats/${chatId}$`));
    });
  });
}

test.describe('links of the details', () => {
  test.use({ viewport: { width: 1024, height: 768 } });

  test('open the Memory Studio on the chosen tab and the gallery on the character', async ({ page }) => {
    const name = uniqueName('Links');
    const { characterId, chatId } = await createChat(page, name);
    await page.goto(`/chats/${chatId}`);
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
    const dialog = page.getByRole('dialog', { name: 'Dettagli della conversazione' });

    // Eventi recenti → Vedi tutti: the Memory Studio of the character, on this chat and its Eventi tab.
    await detailsButton(page).click();
    await dialog.getByRole('link', { name: 'Vedi tutti' }).click();
    await expect(page).toHaveURL(new RegExp(`/characters/${characterId}/memory\\?conversation=${chatId}&tab=events$`));
    await expect(page.getByRole('button', { name: 'Eventi', exact: true })).toHaveAttribute('aria-pressed', 'true');

    // Relazione → Vedi tutti: its Rapporto tab.
    await page.goBack();
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
    await detailsButton(page).click();
    await dialog.getByRole('tab', { name: 'Relazione' }).click();
    await dialog.getByRole('link', { name: 'Vedi tutti' }).click();
    await expect(page).toHaveURL(new RegExp(`tab=relationship$`));
    await expect(page.getByRole('button', { name: 'Rapporto', exact: true })).toHaveAttribute('aria-pressed', 'true');

    // Immagini della chat → Vedi tutte: the gallery filtered on the character.
    await page.goBack();
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
    await detailsButton(page).click();
    await dialog.getByRole('tab', { name: 'Profilo' }).click();
    await dialog.getByRole('link', { name: 'Vedi tutte' }).click();
    await expect(page).toHaveURL(new RegExp(`/gallery\\?character=${characterId}$`));
    await expect(page.getByLabel('Personaggio')).toHaveValue(characterId);
  });
});

test.describe('a page on phones', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('replaces the chat, and Back returns to it without a second copy in history', async ({ page }) => {
    const name = uniqueName('Page');
    await createChat(page, name);
    await page.goto('/chats');
    await openChat(page, name);
    const chatUrl = page.url();
    const composer = page.getByLabel('Scrivi un messaggio');

    await page.getByRole('link', { name: `Dettagli di ${name}` }).click();
    await expect(page).toHaveURL(`${chatUrl}/details`);
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
    await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
    await expect(composer).toBeHidden();
    const quick = page.getByRole('list', { name: 'Azioni rapide' });
    await expect(quick.getByRole('listitem')).toHaveCount(4);
    for (const label of ['Torna alla chat', 'Modifica il personaggio']) {
      const target = page.getByRole(label === 'Torna alla chat' ? 'button' : 'link', { name: label });
      const box = await target.boundingBox();
      expect(box.width).toBeGreaterThanOrEqual(40);
    }
    expect(await axeViolations(page)).toEqual([]);

    // The browser's Back returns to the chat, and the next Back to the list: the page left no copy of the chat.
    await page.goBack();
    await expect(page).toHaveURL(chatUrl);
    await expect(composer).toBeVisible();
    await page.goBack();
    await expect(page).toHaveURL(/\/chats$/);

    // The page's own back button does the same.
    await openChat(page, name);
    await page.getByRole('link', { name: `Dettagli di ${name}` }).click();
    await expect(page).toHaveURL(`${chatUrl}/details`);
    await page.getByRole('button', { name: 'Torna alla chat' }).click();
    await expect(page).toHaveURL(chatUrl);
    await expect(composer).toBeVisible();
    await page.goBack();
    await expect(page).toHaveURL(/\/chats$/);

    // Cerca closes the page and opens the chat's find bar with the focus in its field.
    await openChat(page, name);
    await page.getByRole('link', { name: `Dettagli di ${name}` }).click();
    await page.getByRole('list', { name: 'Azioni rapide' }).getByRole('button', { name: 'Cerca' }).click();
    await expect(page).toHaveURL(chatUrl);
    await expect(page.getByRole('searchbox', { name: 'Cerca nella conversazione' })).toBeFocused();
  });

  test('say which worlds the chat reads and why, and change those of the chat alone (T-LOR-12)', async ({ page }) => {
    const name = uniqueName('Nives');
    const { characterId, chatId } = await createChat(page, name);
    const worlds = [];
    for (const base of ['Selvana', 'Ostrea', 'Nevara']) {
      const world = `${uniqueName(base)} delle isole lontane di ponente`;
      const created = await page.request.post('/api/v1/lore/worlds', { data: { name: world } });
      expect(created.status()).toBe(201);
      worlds.push({ id: (await created.json()).id, name: world });
    }
    const [ofCharacter, ofChat, other] = worlds;
    for (const [world, target] of [
      [ofCharacter, { character_id: characterId }],
      [ofChat, { conversation_id: chatId }],
    ]) {
      expect((await page.request.post(`/api/v1/lore/books/${world.id}/links`, { data: target })).status()).toBe(201);
    }

    await page.goto(`/chats/${chatId}/details`);
    await page.getByRole('tab', { name: 'Chat' }).click();
    const panel = page.getByTestId('chat-worlds');
    const row = (world) => panel.getByTestId('chat-world').filter({ hasText: world.name });
    await expect(panel.getByTestId('chat-world')).toHaveCount(2);
    await expect(row(ofCharacter)).toContainText(`Dal profilo di ${name}`);
    await expect(row(ofCharacter).getByRole('link', { name: `Cambia nel profilo di ${name}` })).toBeVisible();
    await expect(row(ofCharacter).getByRole('button')).toHaveCount(0);
    await expect(row(ofChat)).toContainText('Collegato a questa chat');
    expect(await axeViolations(page)).toEqual([]);
    expect(await panel.evaluate((element) => element.scrollWidth - element.clientWidth)).toBeLessThanOrEqual(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(0);

    // The link of the chat goes, and the focus stays in the panel.
    await row(ofChat).getByRole('button', { name: `Scollega il mondo «${ofChat.name}»` }).click();
    await expect(row(ofChat)).toHaveCount(0);
    await expect(panel.getByRole('heading', { name: 'Mondi di questa chat' })).toBeFocused();
    await panel.getByLabel('Mondo da collegare').selectOption({ label: other.name });
    await panel.getByRole('button', { name: 'Collega', exact: true }).click();
    await expect(row(other)).toContainText('Collegato a questa chat');

    // A world archived elsewhere says so at once, without a reload.
    expect((await page.request.post(`/api/v1/lore/books/${ofCharacter.id}/archive`)).status()).toBe(200);
    await expect(row(ofCharacter)).toContainText('Archiviato: non viene letto');
    const books = await (await page.request.get(`/api/v1/conversations/${chatId}/lore`)).json();
    expect(books.items.map((item) => [item.book_id, item.read])).toEqual(
      expect.arrayContaining([
        [ofCharacter.id, false],
        [other.id, true],
      ]),
    );
  });

  test('loaded directly, gives way to the chat when closed', async ({ page }) => {
    const name = uniqueName('Direct');
    const { chatId } = await createChat(page, name);
    await page.goto(`/chats/${chatId}/details`);
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
    await page.getByRole('button', { name: 'Torna alla chat' }).click();
    await expect(page).toHaveURL(new RegExp(`/chats/${chatId}$`));
    await expect(page.getByLabel('Scrivi un messaggio')).toBeVisible();
  });
});
