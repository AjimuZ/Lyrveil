// Application providers: zoneless change detection, the router with route data bound to component inputs, HTTP.
import {
  ApplicationConfig,
  Injector,
  inject,
  provideAppInitializer,
  provideBrowserGlobalErrorListeners,
  provideZonelessChangeDetection,
} from '@angular/core';
import { APP_BASE_HREF, DOCUMENT } from '@angular/common';
import { provideRouter, withComponentInputBinding } from '@angular/router';

import { routes } from './app.routes';
import { provideApi } from './core/api/providers';
import { readLanguagePreference } from './core/i18n/language';
import { Translator } from './core/i18n/translator';
import { TextSize } from './core/shell/text-size';

export const appConfig: ApplicationConfig = {
  providers: [
    provideBrowserGlobalErrorListeners(),
    // Zoneless is the default since Angular 21; stating it keeps the choice of ADR 0015 explicit.
    provideZonelessChangeDetection(),
    // The app is served from the root. index.html has no <base> element, because the Content-Security-Policy says
    // base-uri 'none'; the build writes absolute asset URLs (deployUrl in angular.json), so a client route that is
    // two segments deep, such as /chats/:conversationId, loads on a direct visit or a reload.
    { provide: APP_BASE_HREF, useValue: '/' },
    provideRouter(routes, withComponentInputBinding()),
    provideApi(),
    // The interface language of this browser (ADR 0059), loaded before the first screen draws. A catalog that fails to
    // load leaves the default Italian rather than stopping the app.
    provideAppInitializer(() => {
      const storage = inject(DOCUMENT).defaultView?.localStorage;
      return inject(Translator)
        .use(readLanguagePreference(storage))
        .catch(() => undefined);
    }),
    // The size of the messages' text on this device, before the first screen draws.
    provideAppInitializer(() => inject(TextSize).restore()),
    // The sound effects of this browser. Nothing waits for them: their code comes beside the first screen, because they
    // cannot be heard before a touch of the page, and an app that did not get them is only silent.
    provideAppInitializer(() => {
      const injector = inject(Injector);
      void import('./core/audio/sound-effects')
        .then(({ SoundEffects }) => injector.get(SoundEffects).start())
        .catch(() => undefined);
    }),
  ],
};
