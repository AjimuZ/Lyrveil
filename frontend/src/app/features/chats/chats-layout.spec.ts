// The chats layout: the list's heading level and the open row follow the URL, nothing opens a chat by itself, a row's
// delete asks once and closes the chat it deleted, and the list can be filtered by a world.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter, withComponentInputBinding } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../core/realtime/events-socket';
import { ChatsLayout } from './chats-layout';
import { Conversation, LastMessage } from './chats.model';
import { ChatsStore } from './chats-store';

@Component({ template: '<p class="pane">pane</p>' })
class Pane {}

function chat(id: string, title: string): Conversation {
  return {
    id,
    character_id: `c-${id}`,
    character_name: title,
    title,
    language: null,
    effective_language: 'it',
    status: 'active',
    pinned: false,
    pinned_at: null,
    shares_memory: false,
    debug_mode: false,
    unread_count: 0,
    last_message_at: null,
    created_at: '2026-12-15T10:00:00.000Z',
    updated_at: '2026-12-15T10:00:00.000Z',
  };
}

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

describe('ChatsLayout', () => {
  const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let harness: RouterTestingHarness;
  let backend: HttpTestingController;

  beforeAll(() => {
    // jsdom does not implement modal dialogs: the stubs keep the attribute and the close event of a browser.
    HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
      this.setAttribute('open', '');
    };
    HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
      this.removeAttribute('open');
      this.dispatchEvent(new Event('close'));
    };
  });

  afterAll(() => {
    HTMLDialogElement.prototype.showModal = originalDialog.showModal;
    HTMLDialogElement.prototype.close = originalDialog.close;
  });

  const settle = async (): Promise<void> => {
    // The store applies an answer once its promise settles, in a later task than the flush.
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
  };

  const root = (): HTMLElement => harness.routeNativeElement as HTMLElement;
  const headings = (level: 'h1' | 'h2'): string[] =>
    Array.from(root().querySelectorAll(`lyr-chat-list-screen .head > ${level}`)).map((heading) => heading.textContent?.trim() ?? '');
  const current = (): string[] =>
    Array.from(root().querySelectorAll('a.chat[aria-current="page"]')).map((link) => link.getAttribute('href') ?? '');

  beforeEach(async () => {
    TestBed.configureTestingModule({
      providers: [
        provideRouter(
          [
            {
              path: 'chats',
              component: ChatsLayout,
              children: [
                { path: '', component: Pane },
                { path: ':conversationId', component: Pane },
              ],
            },
          ],
          withComponentInputBinding(),
        ),
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    harness = await RouterTestingHarness.create('/chats');
    backend
      .expectOne((request) => request.url === '/api/v1/conversations')
      .flush({ items: [chat('a', 'Aiko'), chat('b', 'Rin')] });
    backend.expectOne((request) => request.url === '/api/v1/lore/worlds').flush({ items: [] });
    // The store sets its rows once the answer's promise settles, in a later task than the flush.
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
  });

  afterEach(() => {
    sessionStorage.clear();
    backend.verify();
  });

  it('titles the list with the h1 "Chat" while no chat is open, and marks no row', () => {
    expect(headings('h1')).toEqual(['Chat']);
    expect(headings('h2')).toEqual([]);
    expect(root().querySelector('ul[aria-label="Conversazioni"]')?.querySelectorAll('li').length).toBe(2);
    expect(current()).toEqual([]);
    expect(root().querySelector('.pane')).not.toBeNull();
  });

  it('turns the heading into an h2 and marks the row of the chat that the URL opens', async () => {
    await harness.navigateByUrl('/chats/b');
    expect(headings('h1')).toEqual([]);
    expect(headings('h2')).toEqual(['Chat']);
    expect(current()).toEqual(['/chats/b']);

    await harness.navigateByUrl('/chats');
    expect(headings('h1')).toEqual(['Chat']);
    expect(current()).toEqual([]);
  });

  it('deletes the open chat from its row menu after one confirmation, and the pane returns to the placeholder', async () => {
    await harness.navigateByUrl('/chats/b');
    const item = Array.from(root().querySelectorAll<HTMLButtonElement>('#chat-menu-b button')).find(
      (button) => button.textContent?.trim() === 'Elimina',
    );
    item?.click();
    await settle();
    const dialog = root().querySelector('lyr-delete-chat-dialog dialog') as HTMLDialogElement;
    expect(dialog.open).toBe(true);
    expect(dialog.getAttribute('aria-label')).toBe('Eliminare la chat «Rin»?');
    expect(dialog.querySelector<HTMLInputElement>('input[type="checkbox"]')?.checked).toBe(true);
    // Nothing is deleted until the confirmation says so, and no notice offers to restore a deleted chat.
    backend.expectNone((request) => request.method === 'DELETE');

    Array.from(dialog.querySelectorAll<HTMLButtonElement>('button'))
      .find((button) => button.textContent?.trim() === 'Elimina')
      ?.click();
    const request = backend.expectOne((r) => r.method === 'DELETE' && r.url === '/api/v1/conversations/b');
    expect(request.request.params.get('delete_images')).toBe('true');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    backend.expectOne((r) => r.url === '/api/v1/conversations').flush({ items: [chat('a', 'Aiko')] });
    await settle();
    await settle();

    expect(TestBed.inject(Router).url).toBe('/chats');
    expect(dialog.open).toBe(false);
    expect(root().querySelectorAll('ul[aria-label="Conversazioni"] li')).toHaveLength(1);
    expect(root().textContent).not.toContain('Ripristina');
    expect(root().querySelector('.pane')).not.toBeNull();
  });

  it('says in a row that the last message is a voice message, with its text once it is there (T-VOC-12)', async () => {
    const row = (id: string, last: LastMessage): Conversation => ({ ...chat(id, id), last_message: last });
    void TestBed.inject(ChatsStore).reload();
    backend.expectOne((request) => request.url === '/api/v1/conversations').flush({
      items: [
        row('a', { author: 'user', kind: 'text', text: '', voice: true }),
        row('b', { author: 'user', kind: 'text', text: 'Ciao, sono qui.', voice: true }),
        row('c', { author: 'character', kind: 'text', text: 'Arrivo!', voice: true }),
        row('d', { author: 'character', kind: 'text', text: 'Arrivo!', voice: false }),
        row('e', { author: 'character', kind: 'image', text: '', voice: false }),
      ],
    });
    await settle();
    const previews = Array.from(root().querySelectorAll('[data-testid="chat-preview"]')).map((line) => line.textContent);
    expect(previews).toEqual([
      'Tu: Messaggio vocale',
      'Tu: Messaggio vocale: Ciao, sono qui.',
      'Messaggio vocale: Arrivo!',
      'Arrivo!',
      'Immagine',
    ]);
  });

  it('says in a row that the character is recording a voice message, and not that it is writing (T-VOC-12)', async () => {
    void TestBed.inject(ChatsStore).reload();
    backend.expectOne((request) => request.url === '/api/v1/conversations').flush({
      items: [
        { ...chat('a', 'Aiko'), activity: 'typing', recording: true },
        { ...chat('b', 'Rin'), activity: 'typing', recording: false },
        { ...chat('c', 'Mio'), activity: 'queued' },
      ],
    });
    await settle();
    const lines = Array.from(root().querySelectorAll('[data-testid="chat-activity"]')).map((line) => line.textContent);
    expect(lines).toEqual(['Sta registrando un vocale…', 'Sta scrivendo…', 'In coda']);
  });

  it('shows two pictures for a group, and says who wrote last and who is writing (T-GRP-10)', async () => {
    const alba = { character_id: 'c1', first_name: 'Alba', name: 'Alba Neri', avatar_url: '/media/assets/a1/thumbnail' };
    const dario = { character_id: 'c2', first_name: 'Dario', name: 'Dario Conti', avatar_url: null };
    const group = (id: string, title: string): Conversation => ({
      ...chat(id, title),
      character_id: 'c1',
      character_name: 'Alba Neri',
      members: [alba, dario],
    });
    const last = { author: 'character', kind: 'text', text: 'Arrivo!', voice: false, character_id: 'c2' } as const;
    void TestBed.inject(ChatsStore).reload();
    backend.expectOne((request) => request.url === '/api/v1/conversations').flush({
      items: [
        { ...group('a', 'Alba, Dario'), last_message: last },
        { ...group('b', 'Cena di sabato'), last_message: { ...last, author: 'user', character_id: null } },
        { ...group('c', 'Alba, Dario'), activity: 'typing', activity_character_id: 'c2' },
        { ...group('d', 'Alba, Dario'), activity: 'queued', activity_character_id: 'c1' },
        { ...chat('e', 'Alba'), members: [alba], last_message: { ...last, character_id: 'c1' } },
      ],
    });
    await settle();
    const rows = Array.from(root().querySelectorAll('a.chat'));
    const text = (row: Element, selector: string): string | undefined => row.querySelector(selector)?.textContent?.trim();
    expect(rows.map((row) => text(row, '.preview'))).toEqual([
      'Dario: Arrivo!',
      'Tu: Arrivo!',
      'Dario sta scrivendo…',
      'In coda',
      'Arrivo!',
    ]);
    // The names stand beside a title that does not say them.
    expect(rows.map((row) => text(row, '.meta'))).toEqual([undefined, 'Alba, Dario', undefined, undefined, undefined]);
    expect(rows.map((row) => row.querySelectorAll('ob-avatar').length)).toEqual([2, 2, 2, 2, 1]);
    expect(rows[0]?.querySelector('ob-avatar img')?.getAttribute('src')).toBe('/media/assets/a1/thumbnail');
    expect(text(rows[0] as Element, 'ob-avatar.second')).toBe('D');
  });

  it('offers the worlds when there are some, and an empty list names the one that filters it (T-MSG-24)', async () => {
    const field = (): HTMLSelectElement | null => root().querySelector<HTMLSelectElement>('select#chat-world');
    expect(field()).toBeNull();

    const reading = TestBed.inject(ChatsStore).loadWorlds();
    backend
      .expectOne((request) => request.url === '/api/v1/lore/worlds')
      .flush({ items: [{ id: 'w1', name: 'Aldara' }] });
    await reading;
    await settle();
    const select = field() as HTMLSelectElement;
    expect(root().querySelector('label[for="chat-world"]')?.textContent?.trim()).toBe('Mondo');
    expect(Array.from(select.options, (option) => option.text)).toEqual(['Tutti i mondi', 'Aldara']);
    expect(select.value).toBe('');

    select.value = 'w1';
    select.dispatchEvent(new Event('change'));
    const filtered = backend.expectOne((request) => request.url === '/api/v1/conversations');
    expect(filtered.request.params.get('world_id')).toBe('w1');
    filtered.flush({ items: [] });
    await settle();
    const empty = root().querySelector('ob-empty-state');
    expect(empty?.querySelector('p')?.textContent).toBe('Nessuna conversazione attiva legge il mondo «Aldara».');

    const clear = empty?.querySelector('button');
    expect(clear?.textContent?.trim()).toBe('Togli il filtro');
    clear?.click();
    const every = backend.expectOne((request) => request.url === '/api/v1/conversations');
    expect(every.request.params.has('world_id')).toBe(false);
    every.flush({ items: [chat('a', 'Aiko')] });
    await settle();
    expect(document.activeElement).toBe(select);
    expect(select.value).toBe('');
    expect(root().querySelectorAll('a.chat').length).toBe(1);
  });

  it('keeps the list while chats open and close, so it does not load again', async () => {
    const list = root().querySelector('lyr-chat-list-screen');
    await harness.navigateByUrl('/chats/a');
    await harness.navigateByUrl('/chats');
    expect(root().querySelector('lyr-chat-list-screen')).toBe(list);
    backend.expectNone((request) => request.url === '/api/v1/conversations');
  });
});
