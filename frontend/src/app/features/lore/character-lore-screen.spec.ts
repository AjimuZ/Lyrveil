import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { Subject } from 'rxjs';

import { provideApi } from '../../core/api/providers';
import { EventsSocket } from '../../core/realtime/events-socket';
import { CharacterLoreScreen } from './character-lore-screen';
import { LoreBook, LoreEntry } from './lore.model';

const OWN: LoreBook = {
  id: 'o1',
  kind: 'character',
  character_id: 'c1',
  name: 'Alba',
  description: '',
  scan_depth: 4,
  token_budget: null,
  status: 'active',
  entry_count: 0,
  created_at: '2026-11-27T10:00:00.000Z',
  updated_at: '2026-11-27T10:00:00.000Z',
};
const HARBOUR: LoreEntry = {
  id: 'e1',
  book_id: 'o1',
  title: 'Il porto',
  content: 'Il porto chiude alle quattro.',
  keys: ['porto'],
  secondary_keys: [],
  exclude_keys: [],
  case_sensitive: false,
  constant: false,
  enabled: true,
  priority: 0,
  insertion_order: 100,
  note: '',
  never_inserted: false,
  created_at: '2026-11-27T10:00:00.000Z',
  updated_at: '2026-11-27T10:00:00.000Z',
};

describe('CharacterLoreScreen', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<CharacterLoreScreen>;
  let root: HTMLElement;
  let changes: Subject<unknown>;
  let resync: Subject<void>;

  const bookRead = () => backend.expectOne('/api/v1/lore/books/o1');
  const entriesRead = () => backend.expectOne((request) => request.url === '/api/v1/lore/books/o1/entries');
  const titles = (): readonly (string | undefined)[] =>
    [...root.querySelectorAll('.card-title')].map((title) => title.textContent?.trim());

  /** Answers the reads after a change: the entries, then the book, whose number of entries is shown. */
  async function answerAgain(items: readonly LoreEntry[]): Promise<void> {
    await vi.waitFor(() => entriesRead().flush({ items }));
    await vi.waitFor(() => bookRead().flush({ ...OWN, entry_count: items.length }));
    await settle();
  }

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  beforeEach(() => {
    changes = new Subject();
    resync = new Subject();
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        provideRouter([]),
        { provide: EventsSocket, useValue: { on: () => changes, resync$: resync } },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    fixture = TestBed.createComponent(CharacterLoreScreen);
    fixture.componentRef.setInput('id', 'c1');
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
  });

  afterEach(() => backend.verify());

  it('opens the own book of the character in the entry editor, with a way back to the profile', async () => {
    backend.expectOne('/api/v1/characters/c1/lore').flush(OWN);
    await settle();
    backend.expectOne('/api/v1/lore/books/o1').flush(OWN);
    backend.expectOne((request) => request.url === '/api/v1/lore/books/o1/entries').flush({ items: [] });
    await settle();

    expect(root.querySelector('h1')?.textContent?.trim()).toBe('Lore del personaggio');
    expect(root.querySelector('a.ob-btn')?.getAttribute('href')).toBe('/characters/c1');
    expect(root.querySelector('lyr-book-editor')).not.toBeNull();
    expect(root.textContent).toContain('Nuova voce');
    expect(root.querySelector('#book-name')).toBeNull();
  });

  it('shows the entries that arrive in the book, and keeps what the user is writing', async () => {
    backend.expectOne('/api/v1/characters/c1/lore').flush(OWN);
    await settle();
    bookRead().flush(OWN);
    entriesRead().flush({ items: [] });
    await settle();
    [...root.querySelectorAll('button')].find((item) => item.textContent?.trim() === 'Nuova voce')?.click();
    await settle();
    const [content, depth] = ['lyr-entry-form textarea', '#book-scan-depth'].map((selector) =>
      root.querySelector<HTMLInputElement | HTMLTextAreaElement>(selector),
    );
    for (const [field, value] of [
      [content, 'Un faro spento.'],
      [depth, '7'],
    ] as const) {
      if (!field) {
        throw new Error('a field is missing');
      }
      field.value = value;
      field.dispatchEvent(new Event('input', { bubbles: true }));
    }

    // The book of another character, or a world.
    changes.next({ type: 'lore.updated', data: { book_id: 'w1' } });
    await settle();
    changes.next({ type: 'lore.updated', data: { book_id: 'o1' } });
    await answerAgain([HARBOUR]);
    expect(titles()).toEqual(['Il porto']);
    expect(root.querySelector('.count')?.textContent).toBe('1 voce');
    expect(root.querySelector('lyr-entry-form textarea')).toBe(content);
    expect([content?.value, depth?.value]).toEqual(['Un faro spento.', '7']);

    resync.next();
    await answerAgain([HARBOUR, { ...HARBOUR, id: 'e2', title: 'Il faro' }]);
    expect(titles()).toEqual(['Il porto', 'Il faro']);
  });

  it('reads again after a first read that is still on its way', async () => {
    backend.expectOne('/api/v1/characters/c1/lore').flush(OWN);
    await settle();
    const [book, entries] = [bookRead(), entriesRead()];
    changes.next({ type: 'lore.updated', data: { book_id: 'o1' } });
    await settle();
    // What was read before the change comes last.
    book.flush(OWN);
    entries.flush({ items: [] });
    await answerAgain([HARBOUR]);
    expect(titles()).toEqual(['Il porto']);
  });

  it('says that the character does not exist and offers to try again', async () => {
    backend
      .expectOne('/api/v1/characters/c1/lore')
      .flush({ code: 'NOT_FOUND', detail: 'Personaggio non trovato.' }, { status: 404, statusText: 'Not Found' });
    await settle();

    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Elemento non trovato.');
    expect(root.querySelector('lyr-book-editor')).toBeNull();
  });
});
