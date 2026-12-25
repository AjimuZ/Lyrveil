// T-MOD-10: the app offers and downloads the models that are not there (ADR 0107), through nginx and the real backend.
//
// The models volume of compose.test.yaml holds a file for every text and image profile, so the first test rewrites the
// overview of the downloads to that of a new installation and answers the start itself. The speech profiles are really
// missing: the other tests download those, with fakes.fake_downloader as the container, which "fetches" sparse files in
// about fifteen seconds. The speech profiles have no button yet, so these downloads start through the API.
import { expect, test } from '@playwright/test';

import { axeViolations } from '../support/axe.mjs';

const DOWNLOAD = '/api/v1/settings/models/download';

/** The speech profiles that are not there yet, smallest first. */
async function missingSpeech(page) {
  const overview = await (await page.request.get(DOWNLOAD)).json();
  expect(overview.download, 'no download is open when a test starts').toBeNull();
  return overview.profiles
    .filter((profile) => profile.kind === 'speech' && profile.state === 'missing')
    .sort((one, other) => one.bytes - other.bytes);
}

async function entry(page, id) {
  const overview = await (await page.request.get(DOWNLOAD)).json();
  return overview.profiles.find((profile) => profile.id === id);
}

const card = (page) => page.getByRole('region', { name: 'Download dei modelli' });

test('a new installation offers the two models that every chat needs, with their licenses, and downloads both', async ({
  page,
}) => {
  const started = [];
  let open = null;
  await page.route(`**${DOWNLOAD}`, async (route) => {
    const post = route.request().method() === 'POST';
    // Requests of `page.request` do not come through this route, so this is the real overview.
    const body = await (await page.request.get(DOWNLOAD)).json();
    body.available_bytes = 100 * 1024 ** 3;
    body.profiles = body.profiles.map((profile) => (profile.needed ? { ...profile, state: 'missing', present_bytes: 0 } : profile));
    if (post) {
      const request = route.request().postDataJSON();
      started.push(request);
      const chosen = body.profiles.filter((profile) => request.profiles.includes(profile.id));
      open = {
        state: 'starting',
        profiles: chosen.map((profile) => ({
          id: profile.id,
          display_name: profile.display_name,
          state: 'waiting',
          done_bytes: 0,
          total_bytes: profile.bytes,
        })),
        done_bytes: 0,
        total_bytes: chosen.reduce((sum, profile) => sum + profile.bytes, 0),
        bytes_per_second: null,
        seconds_left: null,
        error: null,
      };
    }
    body.download = open;
    await route.fulfill({ status: post ? 202 : 200, json: body });
  });
  const overview = await (await page.request.get(DOWNLOAD)).json();
  const needed = overview.profiles.filter((profile) => profile.needed);
  expect(needed.map((profile) => profile.kind)).toEqual(['text', 'image']);

  await page.goto('/chats');
  const offer = page.getByRole('region', { name: 'Per iniziare servono due modelli' });
  for (const profile of needed) {
    await expect(offer).toContainText(profile.display_name);
  }
  await offer.getByRole('button', { name: 'Scarica' }).click();

  // Nothing starts before the licenses are on screen and accepted.
  const dialog = page.getByRole('dialog', { name: 'Scaricare da Internet?' });
  for (const profile of needed) {
    const model = dialog.getByRole('listitem').filter({ hasText: profile.display_name });
    await expect(model.getByRole('link')).toHaveAttribute('href', profile.license_url);
  }
  await expect(dialog.getByText('Spazio libero nel disco di Docker')).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);
  await dialog.getByRole('button', { name: 'Annulla' }).click();
  await expect(dialog).toBeHidden();
  expect(started).toEqual([]);

  await offer.getByRole('button', { name: 'Scarica' }).click();
  await dialog.getByRole('button', { name: 'Accetto e scarico' }).click();
  await expect(dialog).toBeHidden();
  expect(started).toEqual([{ profiles: needed.map((profile) => profile.id), accept_licenses: true }]);
  await expect(offer).toContainText('Download in corso: 0%');
  await expect(page.getByRole('link', { name: /^Scarico i modelli/ })).toBeVisible();
  expect(await axeViolations(page)).toEqual([]);

  // The models screen has the commands, and each row shows its part.
  await offer.getByRole('link', { name: 'Apri Modelli AI' }).click();
  await expect(page).toHaveURL(/\/settings\/models$/);
  await expect(card(page)).toContainText('Avvio il download');
  await expect(card(page).getByRole('button', { name: 'Pausa' })).toBeVisible();
});

test('a download pauses, survives a reload of the page, goes on and ends with the model in its place', async ({ page }) => {
  test.setTimeout(120_000);
  const [model] = await missingSpeech(page);
  expect(model, 'a speech profile is missing in the test volume').toBeDefined();
  const refused = await page.request.post(DOWNLOAD, { data: { profiles: [model.id], accept_licenses: false } });
  expect(refused.status()).toBe(422);
  const accepted = await page.request.post(DOWNLOAD, { data: { profiles: [model.id], accept_licenses: true } });
  expect(accepted.status()).toBe(202);

  await page.goto('/settings/models');
  await expect(card(page)).toContainText(model.display_name);
  await expect(card(page)).toContainText('Sto scaricando', { timeout: 15_000 });
  await card(page).getByRole('button', { name: 'Pausa' }).click();
  await expect(card(page)).toContainText('In pausa. Quello che è arrivato resta.');
  expect(await axeViolations(page)).toEqual([]);

  await page.reload();
  await expect(card(page)).toContainText('In pausa');
  await expect(page.getByRole('link', { name: /^Download in pausa/ })).toBeVisible();
  expect((await entry(page, model.id)).present_bytes).toBeGreaterThan(0);

  await card(page).getByRole('button', { name: 'Riprendi' }).click();
  await expect(card(page)).toHaveCount(0, { timeout: 60_000 });
  await expect(page.getByTestId('announcer')).toHaveText('Download dei modelli finito.');
  const arrived = await entry(page, model.id);
  expect(arrived.state).toBe('verified');
  expect(arrived.license_accepted_on).toMatch(/^\d{4}-\d{2}-\d{2}$/);
});

test('a cancelled download asks once and leaves nothing behind', async ({ page }) => {
  test.setTimeout(90_000);
  const [model] = await missingSpeech(page);
  expect(model, 'a second speech profile is missing in the test volume').toBeDefined();
  const accepted = await page.request.post(DOWNLOAD, { data: { profiles: [model.id], accept_licenses: true } });
  expect(accepted.status()).toBe(202);

  await page.goto('/settings/models');
  await expect(card(page)).toContainText('Sto scaricando', { timeout: 15_000 });
  await card(page).getByRole('button', { name: 'Annulla' }).click();
  await expect(card(page).getByRole('button', { name: 'Continua' })).toBeFocused();
  await card(page).getByRole('button', { name: 'Annulla il download' }).click();
  await expect(card(page)).toHaveCount(0, { timeout: 30_000 });
  await expect(page.getByTestId('announcer')).toHaveText('Download dei modelli annullato.');
  const left = await entry(page, model.id);
  expect([left.state, left.present_bytes]).toEqual(['missing', 0]);
});
