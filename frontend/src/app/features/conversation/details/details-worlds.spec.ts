// **Mondi di questa chat** (T-LOR-12, ADR 0118): each book once with its reasons, the links of this chat to change,
// what a group adds, and the list read again when something changes elsewhere.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';
import { Subject } from 'rxjs';

import { provideApi } from '../../../core/api/providers';
import { EventsSocket } from '../../../core/realtime/events-socket';
import { ChatBook, ChatBookReason, LoreBook } from '../../lore/lore.model';
import { DetailsWorlds } from './details-worlds';

const OF_CHAT: ChatBookReason = { kind: 'conversation', link_id: 'l-chat', character_id: null, character_name: null };

function profile(id: string, name: string): ChatBookReason {
  return { kind: 'character', link_id: `l-${id}`, character_id: id, character_name: name };
}

function book(id: string, name: string, reasons: readonly ChatBookReason[], overrides: Partial<ChatBook> = {}): ChatBook {
  return { book_id: id, kind: 'world', name, status: 'active', entry_count: 2, read: true, reasons, ...overrides };
}

function world(id: string, name: string): LoreBook {
  return {
    id,
    kind: 'world',
    character_id: null,
    name,
    description: '',
    scan_depth: 4,
    token_budget: null,
    status: 'active',
    entry_count: 2,
    created_at: '2026-12-26T10:00:00.000Z',
    updated_at: '2026-12-26T10:00:00.000Z',
  };
}

const ALDARA = world('w1', 'Aldara');
const BRUME = world('w2', 'Brume');
const CENERE = world('w3', 'Cenere');
const OWN_OF_MARTA = book('b1', 'Marta', [{ kind: 'own', link_id: null, character_id: 'c1', character_name: 'Marta' }], {
  kind: 'character',
  entry_count: 1,
});

describe('DetailsWorlds (T-LOR-12)', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DetailsWorlds>;
  let root: HTMLElement;
  let changes: Subject<unknown>;
  let resync: Subject<void>;

  async function settle(): Promise<void> {
    for (let round = 0; round < 3; round++) {
      await fixture.whenStable();
      fixture.detectChanges();
    }
  }

  /** Answers one read of the panel: the books of the chat and the active worlds. */
  async function answer(books: readonly ChatBook[], worlds: readonly LoreBook[], chatId = 'k1'): Promise<void> {
    await vi.waitFor(() => backend.expectOne(`/api/v1/conversations/${chatId}/lore`).flush({ items: books }));
    backend.expectOne('/api/v1/lore/worlds?status=active').flush({ items: worlds });
    await settle();
  }

  async function show(books: readonly ChatBook[], worlds: readonly LoreBook[], group = false): Promise<void> {
    fixture = TestBed.createComponent(DetailsWorlds);
    fixture.componentRef.setInput('chatId', 'k1');
    fixture.componentRef.setInput('group', group);
    root = fixture.nativeElement as HTMLElement;
    fixture.detectChanges();
    await answer(books, worlds);
  }

  const rows = (): readonly Element[] => [...root.querySelectorAll('[data-testid="chat-world"]')];
  const named = (row: Element | undefined): string | undefined => row?.querySelector('.name')?.textContent?.trim();
  const facts = (row: Element | undefined): string | undefined => row?.querySelector('.facts')?.textContent?.trim();
  const profileLinks = (row: Element | undefined): readonly (string | null)[] =>
    [...(row?.querySelectorAll('a.change') ?? [])].map((item) => item.getAttribute('href'));
  const unlink = (row: Element | undefined): HTMLButtonElement | null => row?.querySelector('button') ?? null;
  const offered = (): readonly (string | undefined)[] =>
    [...root.querySelectorAll('select option')].map((option) => option.textContent?.trim());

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
  });

  afterEach(() => backend.verify());

  it('says why each book is there, once, and who can change it', async () => {
    await show(
      [
        book('w1', 'Aldara', [OF_CHAT, profile('c1', 'Marta')]),
        book('w2', 'Brume', [profile('c1', 'Marta')], { status: 'archived', read: false, entry_count: 1 }),
        OWN_OF_MARTA,
      ],
      [ALDARA, CENERE],
    );
    expect(rows().map(named)).toEqual(['Aldara', 'Brume', 'Libro personale di Marta']);
    expect(rows().map(facts)).toEqual([
      'Collegato a questa chat · Dal profilo di Marta · 2 voci',
      'Dal profilo di Marta · 1 voce',
      '1 voce',
    ]);
    expect(rows().map((row) => row.querySelector('.name')?.getAttribute('href'))).toEqual([
      '/worlds/w1',
      '/worlds/w2',
      '/characters/c1/lore',
    ]);
    expect(rows().map((row) => row.textContent?.includes('Archiviato: non viene letto'))).toEqual([false, true, false]);

    // The link of the chat goes from here, the one of the character from its profile, the own book from nowhere.
    expect(unlink(rows()[0])?.getAttribute('aria-label')).toBe('Scollega il mondo «Aldara»');
    expect(rows().map(profileLinks)).toEqual([[], ['/characters/c1'], []]);
    expect(rows()[1]?.querySelector('a.change')?.textContent?.trim()).toBe('Cambia nel profilo di Marta');
    expect(rows().slice(1).map(unlink)).toEqual([null, null]);
    expect(offered()).toEqual(['Scegli un mondo', 'Cenere']);
    expect(root.textContent).not.toContain('li legge solo lui');
  });

  it('removes the link of the chat alone: a world of the character stays, and the focus is not lost', async () => {
    await show([book('w1', 'Aldara', [OF_CHAT, profile('c1', 'Marta')])], [ALDARA]);
    unlink(rows()[0])?.focus();
    unlink(rows()[0])?.click();
    const removal = backend.expectOne('/api/v1/lore/links/l-chat');
    expect(removal.request.method).toBe('DELETE');
    removal.flush(null, { status: 204, statusText: 'No Content' });
    await answer([book('w1', 'Aldara', [profile('c1', 'Marta')])], [ALDARA]);

    expect(rows().map(facts)).toEqual(['Dal profilo di Marta · 2 voci']);
    expect(unlink(rows()[0])).toBeNull();
    expect(profileLinks(rows()[0])).toEqual(['/characters/c1']);
    expect(root.querySelector('select')).toBeNull();
    // The focus moves after the render that follows the end of the change, which can come after the new rows are there.
    await vi.waitFor(() => expect(document.activeElement?.id).toBe('dtl-worlds-title'));
  });

  it('links a world to the chat, and shows why a refused one was not', async () => {
    await show([], [ALDARA, BRUME]);
    expect(root.textContent).toContain('Questa chat non legge nessun mondo.');
    const select = root.querySelector('select') as HTMLSelectElement;
    const add = (): HTMLButtonElement => root.querySelector('.add button') as HTMLButtonElement;
    expect(add().disabled).toBe(true);
    select.value = 'w2';
    select.dispatchEvent(new Event('change', { bubbles: true }));
    fixture.detectChanges();

    add().click();
    backend
      .expectOne('/api/v1/lore/books/w2/links')
      .flush({ code: 'CONFLICT', detail: 'Il mondo è già collegato a questa destinazione.' }, { status: 409, statusText: 'Conflict' });
    await settle();
    expect(root.querySelector('[role="alert"]')?.textContent).toContain('Il mondo è già collegato');
    expect(select.value).toBe('w2');

    add().click();
    const post = backend.expectOne('/api/v1/lore/books/w2/links');
    expect(post.request.body).toEqual({ conversation_id: 'k1' });
    post.flush({ id: 'l-chat' }, { status: 201, statusText: 'Created' });
    await answer([book('w2', 'Brume', [OF_CHAT])], [ALDARA, BRUME]);
    expect(root.querySelector('[role="alert"]')).toBeNull();
    expect(rows().map(named)).toEqual(['Brume']);
    expect(offered()).toEqual(['Scegli un mondo', 'Aldara']);
    expect(add().disabled).toBe(true);
  });

  it('in a group says who reads what, and offers to everyone a world that one character brings', async () => {
    await show(
      [
        book('w1', 'Aldara', [profile('c1', 'Marta'), profile('c2', 'Dario')]),
        book('w2', 'Brume', [OF_CHAT]),
      ],
      [ALDARA, BRUME, CENERE],
      true,
    );
    expect(root.textContent).toContain('li legge solo lui');
    expect(facts(rows()[0])).toBe('Dal profilo di Marta · Dal profilo di Dario · 2 voci');
    expect(profileLinks(rows()[0])).toEqual(['/characters/c1', '/characters/c2']);
    expect(offered()).toEqual(['Scegli un mondo', 'Aldara', 'Cenere']);
  });

  it('reads the list again after a change elsewhere and after a resync, and for another chat', async () => {
    await show([book('w1', 'Aldara', [OF_CHAT])], [ALDARA, BRUME]);
    changes.next({});
    await answer([book('w1', 'Aldara', [OF_CHAT], { status: 'archived', read: false })], [BRUME]);
    expect(rows()[0]?.textContent).toContain('Archiviato: non viene letto');

    // A list that cannot be read keeps the last one, with the reason.
    resync.next();
    backend.expectOne('/api/v1/conversations/k1/lore').flush(null, { status: 500, statusText: 'Internal Server Error' });
    backend.expectOne('/api/v1/lore/worlds?status=active').flush({ items: [BRUME] });
    await settle();
    expect(root.querySelector('[role="alert"]')).not.toBeNull();
    expect(rows().map(named)).toEqual(['Aldara']);

    // Who leaves a group takes its books away: the list is read again, and stays until the answer is there (T-GRP-21).
    fixture.componentRef.setInput('people', 'c1');
    fixture.detectChanges();
    expect(rows().map(named)).toEqual(['Aldara']);
    await answer([book('w2', 'Brume', [OF_CHAT])], [ALDARA, BRUME]);
    expect(rows().map(named)).toEqual(['Brume']);

    fixture.componentRef.setInput('chatId', 'k2');
    fixture.detectChanges();
    expect(rows()).toHaveLength(0);
    await answer([], [BRUME], 'k2');
    expect(root.querySelector('[role="alert"]')).toBeNull();
    expect(root.textContent).toContain('Questa chat non legge nessun mondo.');
  });
});
