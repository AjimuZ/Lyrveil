// Importa un personaggio: where a picked file goes. Shared by the Creator's actions, the characters list and the phone
// app menu.
import type { Router } from '@angular/router';

import { toApiError } from '../../core/api/api-error';
import type { CharactersStore } from './characters-store';

/**
 * Imports a picked character file as a new character and opens it in the Creator: a `.lyrveil-character.json` file or a
 * `.lyrveil.png` character picture (ADR 0073). Every file goes to the same import, which tells them apart by their
 * content, so a picture that was renamed still imports. The character card of another application is no import: the
 * Creator opens at its question with that card, for a new character (ADR 0119). Any other file is refused by the server
 * with an Italian reason, which rejects here for the caller to show.
 */
export async function importCharacterFile(store: CharactersStore, router: Router, file: File): Promise<void> {
  let imported: string;
  try {
    imported = (await store.importNative(file)).id;
  } catch (failure) {
    if (toApiError(failure).code !== 'CHARACTER_CARD') {
      throw failure;
    }
    await openWithCard(store, router, file);
    return;
  }
  await router.navigate(['/characters', imported, 'edit']);
}

/** Opens the Creator with `file`, or forgets it when the user stays on a page with changes that are not saved. */
async function openWithCard(store: CharactersStore, router: Router, file: File): Promise<void> {
  store.offerAiCard(file);
  try {
    await router.navigate(['/characters', 'new']);
  } finally {
    // The answer of the router does not tell: it is no navigation when the Creator is already there.
    if (!router.url.startsWith('/characters/new')) {
      store.takeOfferedAiCard();
    }
  }
}
