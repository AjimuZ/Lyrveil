// T-SCH-08 (P07.7, ADR 0086): spontaneous messages are switched on in **Impostazioni** and in the **Chat** tab of the
// details, a changed rule survives a reload, and **Non scrivermi per primo** in the header's menu stops them. axe finds
// nothing on the two screens, beside the chat at 1440 px and on the page of a phone.
//
// No message arrives here: the shortest silence that is a reason to write lasts an hour. What the switches allow is
// checked by `backend/tests/integration/test_proactive_settings.py`.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';
import { uniqueName } from '../support/chats.mjs';

/** Creates a character and a chat with it through the API; returns the chat's id. */
async function createChat(page, name) {
  const created = await page.request.post('/api/v1/characters', {
    data: { identity: { first_name: name, age: 30, grammatical_gender: 'femminile' } },
  });
  expect(created.status()).toBe(201);
  const chat = await page.request.post('/api/v1/conversations', {
    data: { character_id: (await created.json()).id },
  });
  expect(chat.status()).toBe(201);
  return (await chat.json()).id;
}

/**
 * Does `act`, waits until the server has stored the change it sends to `path`, then until the screen has taken the
 * answer: while `control` is aria-disabled the screen puts another change back.
 */
async function saved(page, path, control, act) {
  const answer = page.waitForResponse(
    (response) => response.request().method() === 'PATCH' && new URL(response.url()).pathname === `/api/v1${path}`,
  );
  await act();
  expect((await answer).status()).toBe(200);
  await expect(control).not.toHaveAttribute('aria-disabled', 'true');
}

test.describe('beside the chat', () => {
  test.use({ viewport: { width: 1440, height: 900 } });

  test('are switched on in both places, keep a changed rule, and stop from the menu', async ({ page }) => {
    const name = uniqueName('Spontanea');
    const chatId = await createChat(page, name);
    try {
      await page.goto('/settings');
      const everywhere = page.getByRole('switch', { name: 'Messaggi spontanei' });
      const cap = page.getByRole('combobox', { name: 'Massimo al giorno' });
      await expect(everywhere).toBeEnabled();
      await expect(everywhere).not.toBeChecked();
      await expect(cap).toHaveCount(0);
      await saved(page, '/settings', everywhere, () => everywhere.click());
      await expect(cap).toHaveValue('6');
      await saved(page, '/settings', cap, () => cap.selectOption('3'));
      expect(await axeViolations(page)).toEqual([]);
      await page.reload();
      await expect(everywhere).toBeChecked();
      await expect(cap).toHaveValue('3');

      // The chat's own switch is still off, and its menu has nothing to stop.
      await page.goto(`/chats/${chatId}`);
      const aside = page.locator('aside#context-panel');
      const here = aside.getByRole('switch', { name: 'Messaggi spontanei' });
      const from = aside.getByRole('combobox', { name: 'Fascia oraria Dalle' });
      await aside.getByRole('tab', { name: 'Chat' }).click();
      await expect(here).toBeEnabled();
      await expect(here).not.toBeChecked();
      await expect(from).toHaveCount(0);
      await saved(page, `/conversations/${chatId}/proactive`, here, () => here.click());
      await expect(from).toHaveValue('08:30');
      await expect(aside.getByRole('link', { name: 'Apri le Impostazioni' })).toHaveCount(0);
      await saved(page, `/conversations/${chatId}/proactive`, from, () => from.selectOption('10:30'));
      expect(await axeViolations(page)).toEqual([]);

      await page.reload();
      await aside.getByRole('tab', { name: 'Chat' }).click();
      await expect(here).toBeChecked();
      await expect(from).toHaveValue('10:30');

      const more = page.locator('lyr-conversation-header').getByRole('button', { name: 'Altre azioni' });
      const stop = page.getByRole('menuitem', { name: 'Non scrivermi per primo' });
      await more.click();
      await saved(page, `/conversations/${chatId}/proactive`, here, () => stop.click());
      await expect(here).not.toBeChecked();
      await expect(from).toHaveCount(0);
      await more.click();
      await expect(page.getByRole('menuitem', { name: 'Elimina la chat' })).toBeVisible();
      await expect(stop).toHaveCount(0);
    } finally {
      await page.request.patch('/api/v1/settings', {
        data: { 'proactive.enabled': false, 'proactive.max_per_day_global': 6 },
      });
    }
  });
});

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 } });

  test('say that Impostazioni holds them back, and refuse a window of two equal times', async ({ page }) => {
    const chatId = await createChat(page, uniqueName('Spontanea'));
    const on = await page.request.patch(`/api/v1/conversations/${chatId}/proactive`, { data: { enabled: true } });
    expect(on.status()).toBe(200);

    await page.goto(`/chats/${chatId}/details`);
    await page.getByRole('tab', { name: 'Chat' }).click();
    await expect(page.getByRole('switch', { name: 'Messaggi spontanei' })).toBeChecked();
    await expect(page.getByText('Nelle Impostazioni i messaggi spontanei sono spenti')).toBeVisible();
    await expect(page.getByRole('link', { name: 'Apri le Impostazioni' })).toBeVisible();

    const to = page.getByRole('combobox', { name: 'Fascia oraria Alle' });
    await to.selectOption('08:30');
    const refusal = page.getByRole('alert').filter({ hasText: 'I due orari devono essere diversi.' });
    await expect(refusal).toBeVisible();
    await expect(to).toHaveValue('08:30');
    expect(await axeViolations(page)).toEqual([]);
    // Nothing was sent: the choice that follows is the first one the server gets.
    await saved(page, `/conversations/${chatId}/proactive`, to, () => to.selectOption('09:00'));
    await expect(refusal).toHaveCount(0);
    await expect(to).toHaveValue('09:00');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  });
});
