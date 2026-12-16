// Interface language (ADR 0059): Italian by default, English chosen in Settings, kept by this browser across reloads,
// with no accessibility violation in English and the way back to Italian.
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('the interface switches to English from Settings, stays English after a reload, and switches back', async ({
  page,
}) => {
  await page.goto('/settings');
  await expect(page.locator('html')).toHaveAttribute('lang', 'it');
  await expect(page.getByRole('heading', { level: 1, name: 'Impostazioni', exact: true })).toBeVisible();
  const menu = page.getByRole('combobox', { name: "Lingua dell'interfaccia" });
  await expect(menu).toHaveValue('it');

  // The change reloads the app in the new language.
  await Promise.all([page.waitForEvent('load'), menu.selectOption('en')]);
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  await expect(page.getByRole('heading', { level: 1, name: 'Settings', exact: true })).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Interface language' })).toHaveValue('en');

  await page.goto('/chats');
  await expect(page.getByRole('heading', { level: 1, name: 'Chats', exact: true })).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('lang', 'en');
  // The default 1280 px viewport shows the wide navigation, where Stories splits into Scenarios and Worlds.
  for (const name of ['Characters', 'Scenarios', 'Worlds', 'Images', 'Settings']) {
    await expect(page.getByRole('link', { name, exact: true }).first()).toBeAttached();
  }
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map((violation) => violation.id)).toEqual([]);

  await page.goto('/settings');
  await Promise.all([page.waitForEvent('load'), page.getByRole('combobox', { name: 'Interface language' }).selectOption('it')]);
  await expect(page.locator('html')).toHaveAttribute('lang', 'it');
  await expect(page.getByRole('heading', { level: 1, name: 'Impostazioni', exact: true })).toBeVisible();
});
