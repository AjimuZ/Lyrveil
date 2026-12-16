// Pairing from inside the app on the home network (ADR 0053): a browser on the LAN name without the cookie sees only
// the pairing screen, a wrong link is refused there, and the right one pairs it and opens the app.
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const port = process.env.LYRVEIL_TEST_HTTP_PORT || '14200';
// LYRVEIL_LAN_ADDRESS and LYRVEIL_LAN_KEY of compose.test.yaml.
const LAN = `http://lan-device.test:${port}`;
const KEY = 'fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210';

// The browser resolves the test name to the published test port, as a phone resolves the computer's name.
test.use({ launchOptions: { args: ['--host-resolver-rules=MAP lan-device.test 127.0.0.1'] } });

test('an unpaired device on the LAN name gets the pairing screen and pairs with the link', async ({ page, context }) => {
  await page.goto(`${LAN}/`);
  await expect(page.getByRole('heading', { level: 1, name: 'Abbina questo dispositivo' })).toBeVisible();
  await expect(page.getByRole('navigation')).toHaveCount(0);

  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map((violation) => violation.id)).toEqual([]);

  const field = page.getByRole('textbox', { name: 'Link di abbinamento' });
  const pair = page.getByRole('button', { name: 'Abbina', exact: true });
  await field.fill(`${LAN}/api/v1/lan/pair/${'0'.repeat(64)}`);
  await pair.click();
  await expect(page.getByRole('alert')).toContainText('Abbinamento rifiutato');
  expect(await context.cookies(LAN)).toEqual([]);

  await field.fill(`${LAN}/api/v1/lan/pair/${KEY}`);
  await Promise.all([page.waitForEvent('load'), pair.click()]);
  await expect(page).toHaveURL(`${LAN}/chats`);
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();
  const [cookie] = await context.cookies(LAN);
  expect(cookie).toMatchObject({ name: 'lyrveil_lan', httpOnly: true, sameSite: 'Strict' });
  expect(cookie?.value).not.toContain(KEY);
});

test('the key alone pairs too, and the local name never asks for pairing', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();

  await page.goto(`${LAN}/`);
  await page.getByRole('textbox', { name: 'Link di abbinamento' }).fill(KEY);
  await Promise.all([page.waitForEvent('load'), page.getByRole('button', { name: 'Abbina', exact: true }).click()]);
  await expect(page.getByRole('heading', { level: 1, name: 'Chat', exact: true })).toBeVisible();
});
