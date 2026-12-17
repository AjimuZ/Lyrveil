import { importCharacterFile } from './character-import';
import { CharactersStore } from './characters-store';

/** A store whose native import answers character `c9` and records the names of the files it received. */
function fakeStore() {
  const calls: string[] = [];
  const store = {
    importNative: (file: File) => {
      calls.push(file.name);
      return Promise.resolve({ id: 'c9' });
    },
  } as unknown as CharactersStore;
  return { store, calls };
}

describe('importCharacterFile', () => {
  it('imports a JSON file and a character picture alike, and opens the new character in the Creator', async () => {
    const { store, calls } = fakeStore();
    const json = new File(['{"format":"lyrveil.character"}'], 'Alba.lyrveil-character.json', { type: 'application/json' });
    const picture = new File(['PNG'], 'Alba.lyrveil.png', { type: 'image/png' });
    expect(await importCharacterFile(store, json)).toEqual(['/characters', 'c9', 'edit']);
    expect(await importCharacterFile(store, picture)).toEqual(['/characters', 'c9', 'edit']);
    expect(calls).toEqual(['Alba.lyrveil-character.json', 'Alba.lyrveil.png']);
  });

  it('passes a refusal on to the caller', async () => {
    const store = { importNative: () => Promise.reject(new Error('refused')) } as unknown as CharactersStore;
    await expect(importCharacterFile(store, new File([''], 'altra-app.png'))).rejects.toThrow('refused');
  });
});
