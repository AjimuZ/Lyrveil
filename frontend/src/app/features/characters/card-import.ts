// Importa una card: where a picked file goes. Shared by the Creator's card actions and the phone app menu.
import { isNativeCharacterFile } from './card-import.model';
import { CharactersStore } from './characters-store';

/**
 * Sends a picked file to the right import and returns the router commands of the screen that follows it. A
 * `lyrveil.character` file (`.json` whose content is a native character) creates the character at once, as the native
 * import always did, and opens it in the Creator. Any other file is a Character Card (JSON or PNG): the server stores
 * it and its conversion, nothing is written to the characters yet, and the Creator's import preview opens. A refusal
 * rejects with the server's error, which the caller shows.
 */
export async function importCharacterFile(store: CharactersStore, file: File): Promise<readonly string[]> {
  if (file.name.toLowerCase().endsWith('.json') && isNativeCharacterFile(await file.text())) {
    const character = await store.importNative(file);
    return ['/characters', character.id, 'edit'];
  }
  const imported = await store.importCard(file);
  return ['/characters/import', imported.id];
}
