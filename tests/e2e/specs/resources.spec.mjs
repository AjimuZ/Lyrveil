// P06.6b: the AI resources screen, through nginx and the real backend, orchestrator and fake NVML of compose.test.yaml.
// The live update on a `gpu.state` event is covered by the store's unit tests, since the fake runtimes move too fast
// between states for a browser to watch.
import AxeBuilder from '@axe-core/playwright';
import { expect, test } from '@playwright/test';

test('the screen shows the GPU state, the card memory, the queue and the active model with its launch level', async ({
  page,
}) => {
  const models = await (await page.request.get('/api/v1/settings/models')).json();
  const active = models.text.find((profile) => profile.id === models.active.text);

  await page.goto('/settings/resources');
  await expect(page.getByRole('heading', { level: 1, name: 'Risorse AI' })).toBeVisible();

  // The state shows in words and as the orchestrator's code.
  const gpu = page.getByRole('region', { name: 'Scheda video' });
  await expect(gpu.locator('code')).toHaveText(
    /^(IDLE|LOADING_LLM|LLM_READY|GENERATING_TEXT|UNLOADING_LLM|LOADING_IMAGE|IMAGE_READY|GENERATING_IMAGE|UNLOADING_IMAGE|RECOVERING|ERROR)$/,
  );

  // The fake NVML reports a 12282 MiB card; the gauge and its numbers come from the orchestrator's reading.
  const vram = page.getByRole('region', { name: 'Memoria video (VRAM)' });
  await expect(vram).toContainText('12.282 MiB');
  await expect(vram).toContainText('MiB liberi');
  await expect(vram.getByRole('meter', { name: 'Memoria video in uso' })).toBeVisible();

  const queue = page.getByRole('region', { name: 'Coda' });
  await expect(queue).toContainText('in coda');
  await expect(queue.getByRole('listitem')).toHaveCount(3);

  const model = page.getByRole('region', { name: 'Modello attivo' });
  await expect(model).toContainText(active.display_name);
  await expect(model).toContainText('Livello di avvio');

  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map((violation) => ({ rule: violation.id, targets: violation.nodes.map((node) => node.target) }))).toEqual([]);
});

test('Impostazioni reaches the model settings and the resources', async ({ page }) => {
  await page.goto('/chats');
  const settings = page.getByRole('navigation').getByRole('link', { name: 'Impostazioni', exact: true });
  await settings.click();
  await page.getByRole('main').getByRole('link', { name: /^Modelli AI/ }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Modelli AI', exact: true })).toBeVisible();
  // Impostazioni stays the current item on its sub-screens.
  await expect(settings).toHaveAttribute('aria-current', 'page');
  await settings.click();
  await page.getByRole('main').getByRole('link', { name: /^Risorse AI/ }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Risorse AI' })).toBeVisible();
});

test('the status block of the sidebar shows the runtimes in words and links to the resources', async ({ page }) => {
  // The default viewport is 1280 px wide: the sidebar with the full block.
  await page.goto('/chats');
  const status = page.getByRole('region', { name: 'Stato delle risorse' });
  await expect(status).toContainText('Tutto in locale');
  await expect(status).toContainText('Testo');
  await expect(status).toContainText('Scheda video');
  // The fake NVML reports a 12282 MiB card, which is 12 GB.
  await expect(status).toContainText(/\d+(,\d)? di 12 GB/);
  // The link is named by its own words after a hidden "Risorse AI: tutto in locale." (the label is in the name).
  const word = '(Pronto|Si avvia…|In pausa|Non risponde|Non disponibile)';
  const link = status.getByRole('link', { name: /^Risorse AI: tutto in locale\.\s+Testo/ });
  await expect(link).toHaveAccessibleName(
    new RegExp(`^Risorse AI: tutto in locale\\.\\s+Testo\\s+${word}\\s*,\\s+Immagini\\s+${word}\\s*,\\s+Scheda video\\s+\\d+(,\\d)? di 12 GB$`),
  );

  // The information button explains "Tutto in locale" in a popover, which Esc closes.
  const info = status.getByRole('button', { name: 'Che cosa vuol dire Tutto in locale' });
  await info.click();
  await expect(page.getByText('non vengono inviati a servizi esterni')).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(page.getByText('non vengono inviati a servizi esterni')).toBeHidden();

  await link.click();
  await expect(page.getByRole('heading', { level: 1, name: 'Risorse AI' })).toBeVisible();
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations.map((violation) => ({ rule: violation.id, targets: violation.nodes.map((node) => node.target) }))).toEqual([]);
});
