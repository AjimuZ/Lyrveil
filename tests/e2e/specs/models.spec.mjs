// P06.6b: the model settings screen, through nginx and the real backend with the fake runtimes behind it. The models
// volume of compose.test.yaml holds a sparse file of the catalog's size for every profile, so each one reads as
// verified, and two small files named like a custom text model and a custom checkpoint for the registration.
//
// All tests share one project, so each test puts the active profiles back before it ends.
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

const CUSTOM_FILE = 'e2e-custom.Q4_K_M.gguf';
const CUSTOM_CHECKPOINT = 'e2e-custom.safetensors';

function card(page, name) {
  return page.getByRole('listitem').filter({ has: page.getByRole('heading', { name, exact: true }) });
}

test('the profiles show tier, licence and state, a profile is chosen and applied, and a custom file is registered', async ({
  page,
}) => {
  const settings = await (await page.request.get('/api/v1/settings/models')).json();
  const original = settings.text.find((profile) => profile.id === settings.active.text);
  const other = settings.text.find((profile) => profile.selectable && profile.id !== settings.active.text);
  expect(other, 'the machine tier allows a second text profile').toBeDefined();

  await page.goto('/settings/models');
  await expect(page.getByRole('heading', { level: 1, name: 'Modelli AI', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: 'Modello di testo' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: 'Modello per immagini anime' })).toBeVisible();
  await expect(page.getByRole('heading', { level: 2, name: 'Modello per immagini realistiche' })).toBeVisible();

  // Every catalog profile is listed with its licence, its minimum tier and the state of its local file.
  for (const profile of [...settings.text, ...settings.image]) {
    const row = card(page, profile.display_name);
    await expect(row).toBeVisible();
    await expect(row).toContainText(`Licenza ${profile.license}`);
    await expect(row).toContainText(profile.min_tier === 'target' ? 'Livello minimo: Completo' : 'Livello minimo: Ridotto');
    await expect(row).toContainText('Pronto');
  }
  await expect(card(page, original.display_name)).toContainText('In uso');
  await expect(page.getByRole('button', { name: 'Applica ora' })).toHaveCount(0);
  // The card of the profile in use names it; Usa reads as one word and is named by the full action.
  const textColumn = page.getByRole('region', { name: 'Modello di testo' });
  await expect(textColumn.getByText(original.display_name, { exact: true }).first()).toBeVisible();
  const use = card(page, other.display_name).getByRole('button', { name: 'Usa questo modello' });
  await expect(use).toHaveText('Usa');
  await expect(use).toHaveAccessibleDescription(other.display_name);

  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map((violation) => ({ rule: violation.id, targets: violation.nodes.map((node) => node.target) }))).toEqual([]);

  // Choosing a profile writes the launch file and offers Applica ora, which reloads the model.
  await card(page, other.display_name).getByRole('button', { name: 'Usa questo modello' }).click();
  await expect(card(page, other.display_name)).toContainText('In uso');
  const chosen = await (await page.request.get('/api/v1/settings/models')).json();
  expect(chosen.active.text).toBe(other.id);
  expect(chosen.launch.MODEL_PROFILE).toBe(other.id);
  await page.getByRole('button', { name: 'Applica ora' }).click();
  await expect(page.getByText('Ricarica avviata: il nuovo modello si sta caricando.')).toBeVisible({ timeout: 90_000 });

  // A file already in the models folder is registered by name; it stays marked as not verified.
  const form = page.getByRole('form', { name: 'Aggiungi file locale' });
  await expect(form.getByLabel('File', { exact: true })).toHaveValue(CUSTOM_FILE);
  await form.getByLabel('Formato del prompt').selectOption({ label: 'Formato ChatML' });
  await form.getByRole('button', { name: 'Registra file' }).click();
  await expect(page.getByText('File registrato. Non è verificato dal catalogo.')).toBeVisible({ timeout: 60_000 });
  const custom = card(page, CUSTOM_FILE);
  await expect(custom).toContainText('non verificato');
  await expect(custom.getByRole('button', { name: 'Usa questo modello' })).toBeEnabled();

  // Removing the registration keeps the file, which is offered for registration again.
  await custom.getByRole('button', { name: 'Rimuovi' }).click();
  await custom.getByRole('button', { name: "Rimuovi dall'elenco" }).click();
  await expect(card(page, CUSTOM_FILE)).toHaveCount(0);
  await expect(form.getByLabel('File', { exact: true })).toHaveValue(CUSTOM_FILE);

  // Put the original profile back, so the other specs run on the default.
  await card(page, original.display_name).getByRole('button', { name: 'Usa questo modello' }).click();
  await expect(card(page, original.display_name)).toContainText('In uso');
});

test('an image profile and the quality are chosen and hold after a reload of the page', async ({ page }) => {
  const settings = await (await page.request.get('/api/v1/settings/models')).json();
  const original = settings.image.find((profile) => profile.id === settings.active.image);
  expect(settings.image_quality).toBe('alta');

  await page.goto('/settings/models');
  // The catalog has one anime model (ADR 0104), so the second one is a registered checkpoint that says its style.
  const form = page.getByRole('form', { name: 'Aggiungi file locale' });
  await form.getByLabel('Tipo di file').selectOption({ label: 'Modello per immagini (.safetensors)' });
  await expect(form.getByLabel('File', { exact: true })).toHaveValue(CUSTOM_CHECKPOINT);
  await form.getByLabel('Stile delle immagini').selectOption({ label: 'Anime' });
  await form.getByRole('button', { name: 'Registra file' }).click();
  await expect(page.getByText('File registrato. Non è verificato dal catalogo.')).toBeVisible({ timeout: 60_000 });
  const anime = page.getByRole('region', { name: 'Modello per immagini anime' });
  await expect(anime.getByRole('heading', { name: CUSTOM_CHECKPOINT, exact: true })).toBeVisible();

  const quality = page.getByRole('group', { name: 'Qualità immagini' });
  await expect(quality.getByRole('button', { name: 'Alta' })).toHaveAttribute('aria-pressed', 'true');

  await card(page, CUSTOM_CHECKPOINT).getByRole('button', { name: 'Usa questo modello' }).click();
  await expect(card(page, CUSTOM_CHECKPOINT)).toContainText('In uso');
  await quality.getByRole('button', { name: 'Rapida' }).click();
  await expect(quality.getByRole('button', { name: 'Rapida' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('button', { name: 'Applica ora' })).toHaveCount(0);

  await page.reload();
  await expect(card(page, CUSTOM_CHECKPOINT)).toContainText('In uso');
  await expect(quality.getByRole('button', { name: 'Rapida' })).toHaveAttribute('aria-pressed', 'true');

  // Put both back and remove the registration, so the other specs run on the default.
  await card(page, original.display_name).getByRole('button', { name: 'Usa questo modello' }).click();
  await expect(card(page, original.display_name)).toContainText('In uso');
  await card(page, CUSTOM_CHECKPOINT).getByRole('button', { name: 'Rimuovi' }).click();
  await card(page, CUSTOM_CHECKPOINT).getByRole('button', { name: "Rimuovi dall'elenco" }).click();
  await expect(card(page, CUSTOM_CHECKPOINT)).toHaveCount(0);
  await quality.getByRole('button', { name: 'Alta' }).click();
  await expect(quality.getByRole('button', { name: 'Alta' })).toHaveAttribute('aria-pressed', 'true');
});

// The tier of the e2e machine is whatever the host reports, so this test rewrites the response of the settings call to
// a reduced machine with one missing file. The catalog has no text profile that needs the full tier, so the response
// also gets one such profile, copied from a catalog profile. That makes the "above the tier" and "to download" cases
// always present, instead of depending on the host or on the catalog; the real backend still answers every other call.
const ABOVE_TIER_NAME = 'Profilo e2e di livello Completo';

test('a profile above the machine tier cannot be chosen, and one without its file has its download', async ({ page }) => {
  await page.route('**/api/v1/settings/models', async (route) => {
    if (route.request().method() !== 'GET') {
      await route.continue();
      return;
    }
    const response = await route.fetch();
    const body = await response.json();
    body.tier = 'reduced';
    const active = body.active.text;
    const template = body.text.find((profile) => profile.id !== active);
    body.text = body.text.map((profile) =>
      profile.id === active ? profile : { ...profile, state: 'missing', selectable: false },
    );
    body.text.push({
      ...template,
      id: 'e2e-above-tier',
      display_name: ABOVE_TIER_NAME,
      min_tier: 'target',
      state: 'missing',
      selectable: false,
    });
    await route.fulfill({ response, json: body });
  });

  const settings = await (await page.request.get('/api/v1/settings/models')).json();
  const missing = settings.text.find((profile) => profile.min_tier === 'reduced' && profile.id !== settings.active.text);
  expect(missing, 'the catalog has a reduced-tier text profile that is not active').toBeDefined();

  await page.goto('/settings/models');
  const aboveRow = card(page, ABOVE_TIER_NAME);
  await expect(aboveRow).toContainText('Serve un computer di livello Completo');
  await expect(aboveRow.getByRole('button', { name: 'Usa questo modello' })).toBeDisabled();
  await expect(aboveRow.getByRole('button', { name: /^Scarica/ })).toHaveCount(0);

  const missingRow = card(page, missing.display_name);
  await expect(missingRow).toContainText('Da scaricare');
  await expect(missingRow.getByRole('button', { name: `Scarica ${missing.display_name}` })).toBeVisible();
  await expect(missingRow.getByRole('button', { name: 'Usa questo modello' })).toHaveCount(0);
});
