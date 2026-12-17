// Importa un personaggio: where a picked file goes. Shared by the Creator's actions, the characters list and the phone
// app menu.
import type { CharactersStore } from './characters-store';

/**
 * Imports a picked character file as a new character and returns the router commands of the Creator that opens it.
 * Lyrveil reads only its own format (ADR 0073): a `.lyrveil-character.json` file or a `.lyrveil.png` character picture.
 * Every file goes to the same import, which tells the two apart by their content, so a picture that was renamed still
 * imports; any other file is refused by the server with an Italian reason, which rejects here for the caller to show.
 */
export async function importCharacterFile(store: CharactersStore, file: File): Promise<readonly string[]> {
  const character = await store.importNative(file);
  return ['/characters', character.id, 'edit'];
}
