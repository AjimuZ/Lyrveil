// Changes the interface language of this browser (ADR 0059): stores the choice and reloads the app in it.
import { DOCUMENT } from '@angular/common';
import { Injectable, inject } from '@angular/core';

import { InterfaceLanguage, writeLanguagePreference } from './language';

@Injectable({ providedIn: 'root' })
export class LanguageSwitch {
  private readonly document = inject(DOCUMENT);

  /**
   * Stores language as this browser's preference and reloads the page, so every screen, store and formatter starts
   * again in it; the start-up loads the catalog before the first screen draws. Returns false, without reloading, when
   * the browser refuses to store the choice.
   */
  change(language: InterfaceLanguage): boolean {
    const window = this.document.defaultView;
    if (!writeLanguagePreference(window?.localStorage, language)) {
      return false;
    }
    window?.location.reload();
    return true;
  }
}
