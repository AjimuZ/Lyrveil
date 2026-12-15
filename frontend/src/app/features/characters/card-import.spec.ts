import { importCharacterFile } from './card-import';
import { CharactersStore } from './characters-store';

/** A picked file whose `text()` answers `text`, since jsdom's `File` may lack it. */
function picked(name: string, text: string): File {
  const file = new File([text], name);
  Object.defineProperty(file, 'text', { value: () => Promise.resolve(text) });
  return file;
}

/** The two imports of the store, recorded. */
function fakeStore() {
  const calls: string[] = [];
  const store = {
    importNative: (file: File) => {
      calls.push(`native ${file.name}`);
      return Promise.resolve({ id: 'c9' });
    },
    importCard: (file: File) => {
      calls.push(`card ${file.name}`);
      return Promise.resolve({ id: 'i4' });
    },
  } as unknown as CharactersStore;
  return { store, calls };
}

describe('importCharacterFile', () => {
  it('creates a character from a native file and opens it in the Creator', async () => {
    const { store, calls } = fakeStore();
    const commands = await importCharacterFile(store, picked('Alba.JSON', '{"format":"lyrveil.character","card":{}}'));
    expect(calls).toEqual(['native Alba.JSON']);
    expect(commands).toEqual(['/characters', 'c9', 'edit']);
  });

  it('sends a card, JSON or PNG, to the import preview', async () => {
    const { store, calls } = fakeStore();
    expect(await importCharacterFile(store, picked('card.json', '{"spec":"chara_card_v3"}'))).toEqual(['/characters/import', 'i4']);
    expect(await importCharacterFile(store, picked('card.png', 'not json'))).toEqual(['/characters/import', 'i4']);
    expect(calls).toEqual(['card card.json', 'card card.png']);
  });

  it('passes a refusal on to the caller', async () => {
    const store = { importCard: () => Promise.reject(new Error('refused')) } as unknown as CharactersStore;
    await expect(importCharacterFile(store, picked('card.png', ''))).rejects.toThrow('refused');
  });
});
