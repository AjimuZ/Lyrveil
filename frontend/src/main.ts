// Browser entry point: loads the Italian catalog, then starts the root component with the application providers.
import { mergeApplicationConfig } from '@angular/core';
import { bootstrapApplication } from '@angular/platform-browser';

import { App } from './app/app';
import { appConfig } from './app/app.config';
import { ITALIAN_CATALOG } from './app/core/i18n/translator';

async function start(): Promise<void> {
  const { default: italian } = await import('./i18n/it.json');
  const catalog = { providers: [{ provide: ITALIAN_CATALOG, useValue: italian }] };
  await bootstrapApplication(App, mergeApplicationConfig(appConfig, catalog));
}

start().catch((error: unknown) => {
  console.error(error);
});
