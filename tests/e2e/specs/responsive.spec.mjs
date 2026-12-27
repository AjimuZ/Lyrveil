// T-QLT-04: the layouts of docs/design-system.md (Layout) at 320, 390, 640, 1024, 1280 and 1440 px and at 200 % zoom.
// At every size no screen scrolls sideways and no control sticks out of the viewport; each breakpoint shows its own
// layout (ADR 0057: bottom navigation under 640 px, a 72 px rail from 640 to 1279 px, a 190 px sidebar from 1280 px).
// 200 % zoom is checked the way a browser applies it: the CSS viewport is half as wide and half as tall.
import { expect, test } from '@playwright/test';

import { settleAnimations } from '../support/axe.mjs';
import { openChat, sendText, startChatWithNewCharacter, uniqueName } from '../support/chats.mjs';

/** The sizes of the plan: width, height and a name. */
const sizes = [
  { name: '320 px', width: 320, height: 640 },
  { name: '390 px', width: 390, height: 844 },
  { name: '640 px', width: 640, height: 800 },
  { name: '1024 px', width: 1024, height: 768 },
  { name: '1280 px', width: 1280, height: 800 },
  { name: '1440 px', width: 1440, height: 900 },
  { name: '200 % zoom of 1440 px', width: 720, height: 450 },
  { name: '200 % zoom of 640 px', width: 320, height: 400 },
];

/** Screens that need no data: the lists show their empty or loaded state, the forms their fields. */
const screens = [
  '/chats',
  '/gallery',
  '/scenarios',
  '/characters',
  '/characters/new',
  '/settings',
  '/settings/models',
  '/settings/resources',
  '/settings/phone',
];

/**
 * Returns what sticks out of the viewport: the page's own scroll width against its client width, the scroll width of
 * the screen area, and every visible control whose box leaves the viewport sideways. A control inside a region that
 * scrolls on its own (a code block, say) is allowed to be wider than its region, but not to start outside the screen.
 */
async function overflow(page) {
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth;
    const content = document.querySelector('main.content');
    const sticking = [];
    const controls = document.querySelectorAll('a[href], button, input, select, textarea, summary, [role="button"]');
    for (const element of controls) {
      const box = element.getBoundingClientRect();
      if (box.width === 0 || box.height === 0 || getComputedStyle(element).visibility === 'hidden') {
        continue;
      }
      // A visually hidden control (a one-pixel clip) is not drawn, so it cannot be clipped.
      if (box.width <= 1 && box.height <= 1) {
        continue;
      }
      if (box.left < -1 || box.right > width + 1) {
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

/** Asserts that nothing scrolls sideways or leaves the viewport. */
async function expectNoSidewaysOverflow(page) {
  const found = await overflow(page);
  expect(found.pageScroll, 'the page scrolls sideways').toBeLessThanOrEqual(0);
  expect(found.contentScroll, 'the screen area scrolls sideways').toBeLessThanOrEqual(0);
  expect(found.sticking, 'controls outside the viewport').toEqual([]);
}

for (const size of sizes) {
  test.describe(`at ${size.name}`, () => {
    test.use({ viewport: { width: size.width, height: size.height } });

    for (const path of screens) {
      test(`${path} has no sideways scroll and no clipped control`, async ({ page }) => {
        await page.goto(path);
        await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
        await expectNoSidewaysOverflow(page);
      });
    }

    test('the form of a new character has no sideways scroll and no clipped control', async ({ page }) => {
      await page.goto('/characters/new');
      await page.getByRole('button', { name: 'Compila a mano' }).click();
      await expect(page.getByLabel('Nome', { exact: true })).toBeVisible();
      await expectNoSidewaysOverflow(page);
    });

    test('the chat list of a world with a long name has no sideways scroll', async ({ page }) => {
      const name = `${uniqueName('Arcipelago')} delle isole lontane di ponente e di levante`;
      const created = await page.request.post('/api/v1/lore/worlds', { data: { name } });
      expect(created.status()).toBe(201);
      await page.goto('/chats');
      await page.getByLabel('Mondo', { exact: true }).selectOption({ label: name });
      await expect(page.getByText(`Nessuna conversazione attiva legge il mondo «${name}».`)).toBeVisible();
      await expect(page.getByRole('button', { name: 'Togli il filtro' })).toBeVisible();
      await expectNoSidewaysOverflow(page);

      // The same name among the worlds of a new chat stays inside the dialog, which no control may leave either.
      const character = await page.request.post('/api/v1/characters', {
        data: { identity: { first_name: uniqueName('Nora'), age: 30, grammatical_gender: 'femminile' } },
      });
      expect(character.status()).toBe(201);
      await page.getByRole('button', { name: 'Nuova conversazione' }).click();
      const dialog = page.getByRole('dialog', { name: 'Nuova conversazione' });
      const world = dialog.getByRole('button', { name, exact: true });
      await expect(world).toHaveAttribute('aria-pressed', 'true');
      await expectNoSidewaysOverflow(page);
      const outer = await dialog.boundingBox();
      const inner = await world.boundingBox();
      expect(inner.x).toBeGreaterThanOrEqual(outer.x);
      expect(inner.x + inner.width).toBeLessThanOrEqual(outer.x + outer.width);
      const removed = await page.request.delete(`/api/v1/lore/books/${(await created.json()).id}`);
      expect(removed.status()).toBe(204);
    });

    test('the shell has the layout of its breakpoint', async ({ page }) => {
      await page.goto('/chats');
      const nav = page.getByRole('navigation');
      await expect(nav).toBeVisible();
      const navBox = await nav.boundingBox();
      const mainBox = await page.locator('main.content').boundingBox();
      expect(navBox).not.toBeNull();
      expect(mainBox).not.toBeNull();
      const links = nav.getByRole('link');
      if (size.width < 640) {
        // Phones: the navigation is a bar under the screen, across its whole width, with five links of at least 44 px
        // (Storie stands for Scenari and Mondi), and the chat list's app bar holds the bell.
        expect(navBox.y).toBeGreaterThanOrEqual(mainBox.y + mainBox.height - 1);
        expect(navBox.width).toBeGreaterThanOrEqual(size.width - 1);
        await expect(links).toHaveCount(5);
        for (const link of await links.all()) {
          const box = await link.boundingBox();
          expect(box.width).toBeGreaterThanOrEqual(44);
          expect(box.height).toBeGreaterThanOrEqual(44);
        }
        await expect(page.getByRole('button', { name: /^Notifiche/ })).toBeVisible();
        await expect(page.getByRole('button', { name: 'Altre azioni' })).toBeVisible();
        await expect(page.getByRole('region', { name: 'Stato delle risorse' })).toBeHidden();
      } else {
        // From 640 px: on the left of the screen, a 72 px icon rail up to 1279 px and a 190 px sidebar from 1280 px,
        // with six links and the status block.
        expect(navBox.x).toBeLessThan(mainBox.x);
        expect(navBox.y).toBeLessThan(mainBox.y + mainBox.height);
        expect(Math.round(navBox.width)).toBe(size.width >= 1280 ? 190 : 72);
        await expect(links).toHaveCount(6);
        await expect(page.getByRole('button', { name: /^Notifiche/ })).toBeVisible();
        await expect(page.getByRole('button', { name: 'Altre azioni' })).toBeHidden();
        await expect(page.getByRole('region', { name: 'Stato delle risorse' }).getByRole('link')).toBeVisible();
      }
    });
  });
}

// WCAG 1.4.13 for the rail's tooltips (640 to 1279 px): each is dismissible with Escape without moving the pointer or
// the focus, and hoverable, so the pointer can move onto it without losing it.
test.describe('the rail tooltips', () => {
  test.use({ viewport: { width: 1024, height: 768 } });

  test('show on keyboard focus and hide on Escape', async ({ page }) => {
    await page.goto('/chats');
    const link = page.getByRole('navigation').getByRole('link', { name: 'Impostazioni', exact: true });
    const tip = link.locator('.label');
    await expect(tip).toHaveCSS('opacity', '0');
    await link.focus();
    await expect(link).toBeFocused();
    await expect(tip).toHaveCSS('opacity', '1');
    await page.keyboard.press('Escape');
    await expect(tip).toHaveCSS('opacity', '0');
    await expect(link).toBeFocused();
  });

  const owners = [
    {
      name: 'a navigation link',
      link: (page) => page.getByRole('navigation').getByRole('link', { name: 'Immagini', exact: true }),
      tip: '.label',
    },
    {
      name: 'the status cluster',
      link: (page) => page.getByRole('region', { name: 'Stato delle risorse' }).getByRole('link'),
      tip: '.tip',
    },
  ];
  for (const owner of owners) {
    test(`of ${owner.name} stay while hovered and hide on Escape until the pointer leaves`, async ({ page }) => {
      await page.goto('/chats');
      const link = owner.link(page);
      const tip = link.locator(owner.tip);
      await link.hover();
      await expect(tip).toHaveCSS('opacity', '1');

      // Across the gap and onto the tooltip: it stays.
      const box = await tip.boundingBox();
      await page.mouse.move(box.x + 4, box.y + box.height / 2, { steps: 6 });
      await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2, { steps: 4 });
      await expect(tip).toHaveCSS('opacity', '1');

      await page.keyboard.press('Escape');
      await expect(tip).toHaveCSS('opacity', '0');

      // It comes back once the pointer has left and returns.
      await page.mouse.move(600, 400);
      await link.hover();
      await expect(tip).toHaveCSS('opacity', '1');
    });
  }
});

test.describe('the conversation', () => {
  test.describe.configure({ mode: 'serial' });

  let conversationPath = '';
  const characterName = uniqueName('Resp');

  test('is created for the checks below', async ({ page }) => {
    await page.goto('/chats');
    await startChatWithNewCharacter(page, characterName);
    await openChat(page, characterName);
    conversationPath = new URL(page.url()).pathname;
    await sendText(page, 'Una parola lunghissima: ' + 'a'.repeat(120));
    await expect(page.getByRole('list', { name: 'Messaggi' }).getByRole('listitem').filter({ hasText: 'Una parola lunghissima' })).toBeVisible();
  });

  for (const size of sizes) {
    test.describe(`at ${size.name}`, () => {
      test.use({ viewport: { width: size.width, height: size.height } });

      test('has no sideways scroll, a visible composer and the layout of its breakpoint', async ({ page }) => {
        await page.goto(conversationPath);
        await expect(page.getByRole('heading', { level: 1, name: characterName })).toBeVisible();
        await expectNoSidewaysOverflow(page);

        const composer = page.getByLabel('Scrivi un messaggio');
        await expect(composer).toBeVisible();
        // The composer is at the bottom of the visible area: it is inside the viewport vertically.
        const composerBox = await composer.boundingBox();
        expect(composerBox.y + composerBox.height).toBeLessThanOrEqual(size.height + 1);

        const nav = page.getByRole('navigation');
        const context = page.locator('aside#context-panel');
        const details = page.getByRole('button', { name: 'Dettagli', exact: true });
        // The details (P13.9): docked from 1440 px at --ob-panel-w (374 px at 1440), a drawer from 640 px, and on
        // phones a page at /chats/:id/details that takes the chat's place and returns to it.
        if (size.width >= 1440) {
          await expect(nav).toBeVisible();
          await expect(context).toBeVisible();
          const panelWidth = Math.round(Math.min(430, Math.max(360, size.width * 0.26)));
          expect(Math.round((await context.boundingBox()).width)).toBe(panelWidth);
          // The panel collapses and comes back.
          await details.click();
          await expect(context).toBeHidden();
          await details.click();
          await expect(context).toBeVisible();
        } else if (size.width >= 640) {
          await expect(context).toHaveCount(0);
          await details.click();
          const dialog = page.getByRole('dialog', { name: 'Dettagli della conversazione' });
          await expect(dialog).toBeVisible();
          // Anchored to the right edge, at most 430 px wide, once it has slid in.
          await settleAnimations(page);
          const box = await dialog.boundingBox();
          expect(Math.round(box.width)).toBeLessThanOrEqual(430);
          expect(Math.round(box.x + box.width)).toBe(size.width);
          await expect(dialog.getByRole('link', { name: 'Apri il profilo' }).first()).toBeVisible();
          await dialog.getByRole('button', { name: 'Chiudi i dettagli' }).click();
          await expect(dialog).toBeHidden();
          await expect(page).toHaveURL(new RegExp(`${conversationPath}$`));
        } else {
          await expect(context).toHaveCount(0);
          await expect(details).toBeHidden();
          await page.getByRole('link', { name: `Dettagli di ${characterName}` }).click();
          await expect(page).toHaveURL(new RegExp(`${conversationPath}/details$`));
          await expect(page.getByRole('heading', { level: 1, name: characterName })).toBeVisible();
          await expect(composer).toBeHidden();
          await expectNoSidewaysOverflow(page);
          await page.getByRole('button', { name: 'Torna alla chat' }).click();
          await expect(page).toHaveURL(new RegExp(`${conversationPath}$`));
          await expect(composer).toBeVisible();
        }

        if (size.width < 640) {
          // Mobile: no shell navigation around the conversation, and a tappable composer row.
          await expect(nav).toBeHidden();
          for (const name of ['Chiedi una foto', 'Registra un messaggio vocale']) {
            const box = await page.getByRole('button', { name }).boundingBox();
            expect(box.width).toBeGreaterThanOrEqual(44);
            expect(box.height).toBeGreaterThanOrEqual(44);
            // The image button, the field and the microphone, in the place of the send button, share one row.
            expect(Math.abs(box.y + box.height - (composerBox.y + composerBox.height))).toBeLessThanOrEqual(12);
          }
        } else {
          await expect(nav).toBeVisible();
        }
      });
    });
  }

  test('keeps messages within 760 px on a wide screen', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(conversationPath);
    const list = page.getByRole('list', { name: 'Messaggi' });
    await expect(list).toBeVisible();
    expect((await list.boundingBox()).width).toBeLessThanOrEqual(760);
  });

  test('the chat list is separate from the conversation on a phone', async ({ page }) => {
    await page.setViewportSize({ width: 320, height: 640 });
    await page.goto('/chats');
    await expect(page.getByRole('navigation')).toBeVisible();
    await expect(page.getByLabel('Scrivi un messaggio')).toHaveCount(0);
    await page.goto(conversationPath);
    await expect(page.getByLabel('Scrivi un messaggio')).toBeVisible();
    await expect(page.getByRole('navigation')).toBeHidden();
  });
});
