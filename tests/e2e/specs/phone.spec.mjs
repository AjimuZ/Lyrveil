// P13.12: the phone layout of ADR 0057 at 390 x 844 with a touch screen. The bottom navigation has five links of at
// least 44 px and marks the current one (Storie on the scenarios and on the worlds); the chat list has its app bar and
// one floating "Nuova conversazione" button; a chat opens over the list with its own app bar, its details are a page,
// and Back returns along the same way. A long press opens a row's menu in the list and the selection bar on a message.
// No main route scrolls sideways. The size of the messages chosen in Impostazioni reaches the bubbles and the composer.
//
// The characters and chats are set up through the API, so each test starts from its own data. The long press is a real
// touch: the Chrome DevTools Protocol holds a touch point down for longer than LONG_PRESS_MS (500 ms).
import { expect, test } from '@playwright/test';

import { bubble, openChat, sendText, uniqueName } from '../support/chats.mjs';

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true });

/** The fake runtime's text for every reply (compose.test.yaml). */
const REPLY = 'Ciao, sono qui.';

/** The main routes of the phone layout: the five destinations, the worlds and the screens under Impostazioni. */
const routes = [
  '/chats',
  '/characters',
  '/characters/new',
  '/gallery',
  '/scenarios',
  '/worlds',
  '/settings',
  '/settings/models',
  '/settings/resources',
  '/settings/personas',
  '/settings/phone',
];

/** The current link of the bottom navigation on each route that has one. */
const currentLink = {
  '/chats': 'Chat',
  '/characters': 'Personaggi',
  '/gallery': 'Immagini',
  '/scenarios': 'Storie',
  '/worlds': 'Storie',
  '/settings': 'Impostazioni',
};

/** Creates a character and a chat with it through the API; returns the chat's id. */
async function createChat(page, name) {
  const created = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: 'femminile' } },
  });
  expect(created.status()).toBe(201);
  const chat = await page.request.post('/api/v1/conversations', { data: { character_id: (await created.json()).id } });
  expect(chat.status()).toBe(201);
  return (await chat.json()).id;
}

/** Holds a finger on the middle of `locator` for 800 ms, then lifts it. */
async function longPress(page, locator) {
  await locator.scrollIntoViewIfNeeded();
  const box = await locator.boundingBox();
  expect(box).not.toBeNull();
  const point = { x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2) };
  const cdp = await page.context().newCDPSession(page);
  try {
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [point] });
    await page.waitForTimeout(800);
    await cdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  } finally {
    await cdp.detach();
  }
}

/** The page's and the screen area's sideways scroll, and the visible controls that leave the viewport sideways. */
async function sidewaysOverflow(page) {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const content = document.querySelector('main.content');
    const sticking = [];
    for (const element of document.querySelectorAll('a[href], button, input, select, textarea, summary, [role="button"]')) {
      const box = element.getBoundingClientRect();
      const drawn = box.width > 1 && box.height > 1 && getComputedStyle(element).visibility !== 'hidden';
      if (drawn && (box.left < -1 || box.right > width + 1)) {
        sticking.push(`${element.tagName.toLowerCase()} ${(element.textContent ?? '').trim().slice(0, 30)}`);
      }
    }
    return {
      pageScroll: document.documentElement.scrollWidth - width,
      contentScroll: content === null ? 0 : content.scrollWidth - content.clientWidth,
      sticking,
    };
  });
}

test.describe('the bottom navigation', () => {
  for (const path of routes) {
    test(`${path} has the bar, no sideways scroll and no clipped control`, async ({ page }) => {
      await page.goto(path);
      await expect(page.getByRole('heading', { level: 1 })).toHaveCount(1);
      const nav = page.getByRole('navigation', { name: 'Navigazione principale' });
      await expect(nav).toBeVisible();
      const links = nav.getByRole('link');
      // Names, not text: Chat's unread badge adds hidden digits once other specs have left unread replies.
      const names = ['Chat', 'Personaggi', 'Storie', 'Immagini', 'Impostazioni'];
      await expect(links).toHaveCount(names.length);
      for (const [index, name] of names.entries()) {
        await expect(links.nth(index)).toHaveAccessibleName(name);
      }
      for (const link of await links.all()) {
        const box = await link.boundingBox();
        expect(box.width).toBeGreaterThanOrEqual(44);
        expect(box.height).toBeGreaterThanOrEqual(44);
      }
      // Exactly one current link: the route's own, or Impostazioni below it.
      const expected = currentLink[path] ?? (path.startsWith('/settings') ? 'Impostazioni' : 'Personaggi');
      // Scenari and Mondi stay in the markup for wider layouts, hidden here, so only drawn links count.
      await expect(nav.locator('[aria-current="page"]').filter({ visible: true })).toHaveCount(1);
      await expect(nav.getByRole('link', { name: expected, exact: true })).toHaveAttribute('aria-current', 'page');

      const found = await sidewaysOverflow(page);
      expect(found.pageScroll, 'the page scrolls sideways').toBeLessThanOrEqual(0);
      expect(found.contentScroll, 'the screen area scrolls sideways').toBeLessThanOrEqual(0);
      expect(found.sticking, 'controls outside the viewport').toEqual([]);
    });
  }

  test('moves between the destinations and follows the current one', async ({ page }) => {
    await page.goto('/chats');
    const nav = page.getByRole('navigation', { name: 'Navigazione principale' });
    for (const [name, url] of [
      ['Personaggi', /\/characters$/],
      ['Storie', /\/scenarios$/],
      ['Immagini', /\/gallery$/],
      ['Impostazioni', /\/settings$/],
      ['Chat', /\/chats$/],
    ]) {
      await nav.getByRole('link', { name, exact: true }).tap();
      await expect(page).toHaveURL(url);
      await expect(nav.getByRole('link', { name, exact: true })).toHaveAttribute('aria-current', 'page');
    }
  });
});

test.describe('the chat list', () => {
  test('has the app bar and one floating button that opens Nuova conversazione full screen', async ({ page }) => {
    await page.goto('/chats');
    // The app bar: the brand, the bell and Altre azioni; the h1 "Chat" is for assistive technology only.
    await expect(page.getByText('Lyrveil', { exact: true })).toBeVisible();
    await expect(page.getByRole('button', { name: /^Notifiche/ })).toBeVisible();
    await expect(page.getByRole('button', { name: 'Altre azioni' })).toBeVisible();
    await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeAttached();

    const fab = page.getByRole('button', { name: 'Nuova conversazione' });
    await expect(fab).toHaveCount(1);
    const box = await fab.boundingBox();
    expect(box.width).toBeGreaterThanOrEqual(56);
    expect(box.height).toBeGreaterThanOrEqual(56);
    // Above the bottom navigation, at the right edge.
    const navBox = await page.getByRole('navigation', { name: 'Navigazione principale' }).boundingBox();
    expect(box.y + box.height).toBeLessThanOrEqual(navBox.y);
    expect(box.x + box.width).toBeGreaterThan(390 - 40);

    await fab.tap();
    // The dialog opens on the picker, or on the character form while there is no character yet.
    const dialog = page.getByRole('dialog');
    await expect(dialog).toBeVisible();
    const sheet = await dialog.boundingBox();
    expect(Math.round(sheet.width)).toBe(390);
    await expect(dialog.getByRole('button', { name: 'Annulla' })).toBeVisible();
    await dialog.getByRole('button', { name: 'Annulla' }).tap();
    await expect(dialog).toBeHidden();
  });

  test('opens a row menu on a long press without opening the chat', async ({ page }) => {
    const name = uniqueName('Press');
    await createChat(page, name);
    await page.goto('/chats');
    const row = page.getByRole('list', { name: 'Conversazioni' }).getByRole('listitem').filter({ hasText: name });
    await expect(row).toBeVisible();

    await longPress(page, row.getByRole('link'));
    const pin = row.getByRole('button', { name: 'Fissa in alto' });
    await expect(pin).toBeVisible();
    await expect(pin).toBeFocused();
    await expect(row.getByRole('button', { name: 'Archivia' })).toBeVisible();
    await expect(row.getByRole('button', { name: 'Elimina' })).toBeVisible();
    await expect(page).toHaveURL(/\/chats$/);
    // While the menu is open the floating button steps aside, so it never covers a menu item.
    await expect(page.getByRole('button', { name: 'Nuova conversazione' })).toBeHidden();

    await page.keyboard.press('Escape');
    await expect(pin).toBeHidden();
    await expect(page.getByRole('button', { name: 'Nuova conversazione' })).toBeVisible();
  });
});

test.describe('a chat', () => {
  test('opens over the list, shows its details as a page, and Back returns along the same way', async ({ page }) => {
    const name = uniqueName('Phone');
    await createChat(page, name);
    await page.goto('/chats');
    await openChat(page, name);
    const chatUrl = page.url();

    // The chat replaces the list and the bottom navigation; its app bar has the way back and the details link.
    await expect(page.getByRole('list', { name: 'Conversazioni' })).toBeHidden();
    await expect(page.getByRole('navigation', { name: 'Navigazione principale' })).toBeHidden();
    await expect(page.getByRole('link', { name: 'Torna alle conversazioni' })).toBeVisible();
    // The microphone is in the place of **Invia** while the message is empty.
    const microphone = page.getByRole('button', { name: 'Registra un messaggio vocale' });
    await expect(microphone).toBeVisible();
    const box = await microphone.boundingBox();
    expect(Math.round(box.width)).toBe(48);
    expect(Math.round(box.height)).toBe(48);
    const photo = await page.getByRole('button', { name: 'Chiedi una foto' }).boundingBox();
    expect(photo.width).toBeGreaterThanOrEqual(44);
    expect(photo.height).toBeGreaterThanOrEqual(44);

    await page.getByRole('link', { name: `Dettagli di ${name}` }).tap();
    await expect(page).toHaveURL(`${chatUrl}/details`);
    await expect(page.getByRole('heading', { level: 1, name })).toBeVisible();
    await expect(page.getByLabel('Scrivi un messaggio')).toBeHidden();

    await page.getByRole('button', { name: 'Torna alla chat' }).tap();
    await expect(page).toHaveURL(chatUrl);
    await expect(page.getByLabel('Scrivi un messaggio')).toBeVisible();
    await page.getByRole('link', { name: 'Torna alle conversazioni' }).tap();
    await expect(page).toHaveURL(/\/chats$/);
    await expect(page.getByRole('list', { name: 'Conversazioni' })).toBeVisible();
    await expect(page.getByRole('navigation', { name: 'Navigazione principale' })).toBeVisible();

    // The browser's Back walks the same way: list, chat, details, then back to the chat and the list.
    await openChat(page, name);
    await page.getByRole('link', { name: `Dettagli di ${name}` }).tap();
    await expect(page).toHaveURL(`${chatUrl}/details`);
    await page.goBack();
    await expect(page).toHaveURL(chatUrl);
    await page.goBack();
    await expect(page).toHaveURL(/\/chats$/);
  });

  test('opens the selection bar on a long press on a message', async ({ page }) => {
    const name = uniqueName('Select');
    await createChat(page, name);
    await page.goto('/chats');
    await openChat(page, name);
    const text = `Ciao ${name}`;
    await sendText(page, text);
    const message = bubble(page, text);
    await expect(message).toBeVisible();
    // The bubble is drawn again once the message is stored and the fake runtime's reply has finished.
    await expect(page.locator('li.message:not(.mine)').first()).toContainText(REPLY, { timeout: 30_000 });
    await expect(page.getByRole('status', { name: `${name} sta scrivendo` })).toHaveCount(0);

    await longPress(page, message.locator('.text').first());
    const bar = page.getByRole('group', { name: 'Messaggio selezionato' });
    await expect(bar).toBeVisible();
    await expect(bar.getByRole('button', { name: 'Chiudi la selezione' })).toBeFocused();
    await expect(bar.getByRole('button', { name: 'Copia' })).toBeVisible();
    for (const button of await bar.getByRole('button').all()) {
      const box = await button.boundingBox();
      expect(box.width).toBeGreaterThanOrEqual(44);
      expect(box.height).toBeGreaterThanOrEqual(44);
    }
    // The long press selects, it does not open anything else.
    await expect(page).toHaveURL(/\/chats\/[^/]+$/);

    await bar.getByRole('button', { name: 'Chiudi la selezione' }).tap();
    await expect(bar).toBeHidden();

    // The newest reply has every action. They stay on one line of the narrowest phone, inside the screen.
    await page.setViewportSize({ width: 320, height: 640 });
    await longPress(page, page.locator('li.message:not(.mine) .text').first());
    await expect(bar.getByRole('button')).toHaveCount(9);
    expect((await sidewaysOverflow(page)).sticking, 'controls outside the viewport').toEqual([]);
    for (const button of await bar.getByRole('button').all()) {
      expect((await button.boundingBox()).height).toBeGreaterThanOrEqual(44);
    }
    await page.setViewportSize({ width: 390, height: 844 });
    await bar.getByRole('button', { name: 'Chiudi la selezione' }).tap();
    await expect(page.getByRole('link', { name: `Dettagli di ${name}` })).toBeVisible();
  });

  test('takes the size of its text from Impostazioni, and the composer never goes under 16 px (P25.17)', async ({ page }) => {
    const name = uniqueName('Size');
    const id = await createChat(page, name);
    // The page draws an element again while it loads or a message arrives, and one that has just left the page has no
    // size: each check asks until the size is there.
    const expectSize = (locator, message, size) =>
      expect
        .poll(() => locator.evaluate((element) => Number.parseFloat(getComputedStyle(element).fontSize)), { message })
        .toBeCloseTo(size, 1);
    for (const [choice, message, composer] of [
      ['Molto grande', 19.5, 19.5],
      ['Piccola', 13.5, 16],
    ]) {
      await page.goto('/settings');
      await page.getByLabel('Dimensione dei messaggi').selectOption({ label: choice });
      await expectSize(page.getByText('Ci sentiamo stasera?'), 'the sample', message);
      await page.goto(`/chats/${id}`);
      await expectSize(page.getByLabel('Scrivi un messaggio'), 'the composer', composer);
      await sendText(page, `Ciao ${choice}`);
      await expectSize(bubble(page, `Ciao ${choice}`).locator('.text'), 'the bubble', message);
      expect((await sidewaysOverflow(page)).pageScroll, 'the page scrolls sideways').toBeLessThanOrEqual(0);
    }
  });
});
