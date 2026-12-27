import type { Router } from '@angular/router';

import { ApiError } from '../../core/api/api-error';
import { importCharacterFile } from './character-import';
import { CharactersStore } from './characters-store';

/** A store whose import answers with `answer`. It records the files it was given and the card that waits. */
function fakeStore(answer: (file: File) => Promise<{ id: string }>) {
  const sent: string[] = [];
  let offered: File | null = null;
  const store = {
    importNative: (file: File) => {
      sent.push(file.name);
      return answer(file);
    },
    offerAiCard: (file: File) => (offered = file),
    takeOfferedAiCard: () => (offered = null),
  } as unknown as CharactersStore;
  return { store, sent, offered: () => offered };
}

/** A router at `url`, where `leads` says where a navigation ends. It records where it was sent. */
function fakeRouter(url: string, leads: (path: string) => string = (path) => path) {
  const asked: string[] = [];
  const router = {
    url,
    navigate: (commands: readonly string[]) => {
      const path = commands.join('/');
      asked.push(path);
      router.url = leads(path);
      return Promise.resolve(router.url !== url);
    },
  };
  return { router: router as unknown as Router, asked };
}

const refusal = () => Promise.reject(new ApiError('CHARACTER_CARD', 422));
const CARD = new File(['{}'], 'Mia.json', { type: 'application/json' });

describe('importCharacterFile', () => {
  it('imports a JSON file and a character picture alike, and opens the new character in the Creator', async () => {
    const { store, sent } = fakeStore(() => Promise.resolve({ id: 'c9' }));
    const { router, asked } = fakeRouter('/characters');
    const json = new File(['{"format":"lyrveil.character"}'], 'Alba.lyrveil-character.json', { type: 'application/json' });
    const picture = new File(['PNG'], 'Alba.lyrveil.png', { type: 'image/png' });
    await importCharacterFile(store, router, json);
    await importCharacterFile(store, router, picture);
    expect(asked).toEqual(['/characters/c9/edit', '/characters/c9/edit']);
    expect(sent).toEqual(['Alba.lyrveil-character.json', 'Alba.lyrveil.png']);
  });

  it('passes a refusal on to the caller and goes nowhere', async () => {
    const { store, offered } = fakeStore(() => Promise.reject(new Error('refused')));
    const { router, asked } = fakeRouter('/characters');
    await expect(importCharacterFile(store, router, CARD)).rejects.toThrow('refused');
    expect([asked, offered()]).toEqual([[], null]);
  });

  it('leaves the card of another application to the Creator of a new character (T-CHR-30)', async () => {
    const { store, offered } = fakeStore(refusal);
    const { router, asked } = fakeRouter('/characters');
    await importCharacterFile(store, router, CARD);
    expect(asked).toEqual(['/characters/new']);
    expect(offered()).toBe(CARD);
  });

  it('leaves it there also when the Creator is open already, which is no navigation (T-CHR-30)', async () => {
    const { store, offered } = fakeStore(refusal);
    await importCharacterFile(store, fakeRouter('/characters/new').router, CARD);
    expect(offered()).toBe(CARD);
  });

  it('forgets the card when the user stays on a page with changes that are not saved (T-CHR-30)', async () => {
    const { store, offered } = fakeStore(refusal);
    await importCharacterFile(store, fakeRouter('/characters/c1/edit', () => '/characters/c1/edit').router, CARD);
    expect(offered()).toBeNull();
  });
});
