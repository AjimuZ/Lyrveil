import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, EVENTS_SOCKET_URL, SocketLike } from '../../core/realtime/events-socket';
import { VoiceOutbox } from '../conversation/voice-outbox';
import { ChatsStore, LIVE_DELAY_MS, SEARCH_DELAY_MS } from './chats-store';
import { Conversation } from './chats.model';
import { UnreadTotal } from './unread-total';

function chat(id: string, overrides: Partial<Conversation> = {}): Conversation {
  return {
    id,
    character_id: 'c1',
    character_name: 'Alba',
    title: `Chat ${id}`,
    language: null,
    effective_language: 'it',
    status: 'active',
    pinned: false,
    pinned_at: null,
    shares_memory: false,
    debug_mode: false,
    unread_count: 0,
    last_message_at: null,
    created_at: '2026-11-07T10:00:00.000Z',
    updated_at: '2026-11-07T10:00:00.000Z',
    ...overrides,
  };
}

const isList = (request: { url: string }): boolean => request.url === '/api/v1/conversations';

class FakeSocket implements SocketLike {
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;

  send(): void {
    // The server side is not simulated.
  }

  close(): void {
    // Nothing to release.
  }

  open(): void {
    this.onopen?.(new Event('open'));
    this.receive({ v: 1, type: 'connected', boot_id: 'boot' });
  }

  receive(frame: object): void {
    this.onmessage?.({ data: JSON.stringify(frame) } as MessageEvent);
  }
}

let nextEventId = 0;
const event = (type: string, data: object) => ({ v: 1, id: ++nextEventId, type, ts: '2026-11-07T10:00:00Z', data });

describe('ChatsStore', () => {
  let store: ChatsStore;
  let backend: HttpTestingController;
  let sockets: FakeSocket[];

  beforeEach(() => {
    vi.useFakeTimers();
    sockets = [];
    TestBed.configureTestingModule({
      providers: [
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_URL, useValue: 'ws://lyrveil.test/ws' },
        {
          provide: EVENTS_SOCKET_FACTORY,
          useValue: () => {
            const created = new FakeSocket();
            sockets.push(created);
            return created;
          },
        },
      ],
    });
    store = TestBed.inject(ChatsStore);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    vi.useRealTimers();
    localStorage.clear();
    backend.verify();
  });

  it('asks for the tab and leaves a blank search out', async () => {
    const loaded = store.showTab('archived');
    const request = backend.expectOne(isList);
    expect(request.request.params.get('status')).toBe('archived');
    expect(request.request.params.has('q')).toBe(false);
    request.flush({ items: [chat('a', { status: 'archived' })] });
    await loaded;
    expect(store.items().map((item) => item.id)).toEqual(['a']);
    expect(store.loading()).toBe(false);
  });

  it('starts a chat with the choices of the dialog and shares its memories only when asked', async () => {
    const isStart = (request: { method: string; url: string }): boolean => request.method === 'POST' && isList(request);
    const plain = store.startChat('c1', null);
    const first = backend.expectOne(isStart);
    expect(first.request.body).toEqual({
      character_id: 'c1',
      other_character_ids: [],
      language: null,
      scenario_id: null,
      persona_id: null,
      persona_note: null,
      shares_memory: false,
    });
    first.flush(chat('a'));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [chat('a')] });
    expect((await plain).id).toBe('a');

    const sharing = store.startChat('c1', 'en', 's1', 'p1', ' Ha un gatto. ', true);
    const second = backend.expectOne(isStart);
    expect(second.request.body).toEqual({
      character_id: 'c1',
      other_character_ids: [],
      language: 'en',
      scenario_id: 's1',
      persona_id: 'p1',
      persona_note: 'Ha un gatto.',
      shares_memory: true,
    });
    second.flush(chat('b', { shares_memory: true }));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [] });
    expect((await sharing).shares_memory).toBe(true);
  });

  it('has the unread total read again once a chat has started, and not for one that is refused', async () => {
    const changed = vi.spyOn(TestBed.inject(UnreadTotal), 'changed');
    const refused = store.startChat('c1', null).catch((failure: unknown) => failure);
    backend
      .expectOne((request) => request.method === 'POST' && isList(request))
      .flush({ code: 'CONFLICT', detail: 'Il personaggio è archiviato.' }, { status: 409, statusText: 'Conflict' });
    expect(await refused).toMatchObject({ code: 'CONFLICT' });
    expect(changed).not.toHaveBeenCalled();

    const starting = store.startChat('c1', null, 's1');
    backend.expectOne((request) => request.method === 'POST' && isList(request)).flush(chat('a', { unread_count: 1 }));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [chat('a', { unread_count: 1 })] });
    await starting;
    expect(changed).toHaveBeenCalledOnce();
  });

  it('requests a search once typing rests and drops an answer that a newer request overtook', async () => {
    store.search('al');
    store.search('alba');
    await vi.advanceTimersByTimeAsync(SEARCH_DELAY_MS - 1);
    backend.expectNone(isList);
    await vi.advanceTimersByTimeAsync(1);
    const first = backend.expectOne(isList);
    expect(first.request.params.get('q')).toBe('alba');

    const second = store.reload();
    const newer = backend.expectOne(isList);
    newer.flush({ items: [chat('new')] });
    await second;
    first.flush({ items: [chat('old')] });
    await vi.advanceTimersByTimeAsync(0);
    expect(store.items().map((item) => item.id)).toEqual(['new']);
  });

  it('reloads the rows once after a burst of message events while it follows, and stops after unfollow', async () => {
    store.follow();
    const socket = sockets[0] as FakeSocket;
    socket.open();
    socket.receive(event('message.created', { message: {} }));
    socket.receive(event('typing.started', { conversation_id: 'a' }));
    socket.receive(event('message.completed', { message: {} }));
    await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS - 1);
    backend.expectNone(isList);
    await vi.advanceTimersByTimeAsync(1);
    backend
      .expectOne(isList)
      .flush({ items: [chat('a', { unread_count: 2, activity: 'typing', last_message: { author: 'character', kind: 'text', text: 'Ciao', voice: false } })] });
    await vi.advanceTimersByTimeAsync(0);
    expect(store.items()[0]?.unread_count).toBe(2);

    store.unfollow();
    socket.receive(event('message.created', { message: {} }));
    await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS * 2);
    backend.expectNone(isList);
  });

  it('reloads after a change reported from outside while it follows, and ignores one before', async () => {
    store.changed();
    await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS * 2);
    backend.expectNone(isList);

    store.follow();
    store.changed();
    store.changed();
    await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS - 1);
    backend.expectNone(isList);
    await vi.advanceTimersByTimeAsync(1);
    backend.expectOne(isList).flush({ items: [chat('a', { unread_count: 0 })] });
    await vi.advanceTimersByTimeAsync(0);
    expect(store.items()[0]?.unread_count).toBe(0);
    store.unfollow();
  });

  describe('delete', () => {
    const isDelete = (request: { method: string; url: string }): boolean =>
      request.method === 'DELETE' && request.url === '/api/v1/conversations/a';

    beforeEach(async () => {
      const loaded = store.reload();
      backend.expectOne(isList).flush({ items: [chat('a'), chat('b')] });
      await loaded;
      localStorage.setItem('lyrveil.chat-draft.a', 'Un messaggio non inviato');
      localStorage.setItem('lyrveil.language-notice.a', 'it');
    });

    it('deletes a chat for good with its pictures, drops its row at once and forgets what was not sent', async () => {
      const outbox = TestBed.inject(VoiceOutbox);
      outbox.keep('a', { wav: new Blob(['sound']), durationMs: 2000, waveform: [] });
      const deleting = store.remove(chat('a'), true);
      const request = backend.expectOne(isDelete);
      expect(request.request.params.get('delete_images')).toBe('true');
      request.flush(null, { status: 204, statusText: 'No Content' });
      await vi.advanceTimersByTimeAsync(0);
      expect(store.items().map((item) => item.id)).toEqual(['b']);
      expect(localStorage.getItem('lyrveil.chat-draft.a')).toBeNull();
      expect(localStorage.getItem('lyrveil.language-notice.a')).toBeNull();
      expect(outbox.drafts().size).toBe(0);

      backend.expectOne(isList).flush({ items: [chat('b')] });
      await deleting;
      expect(store.items().map((item) => item.id)).toEqual(['b']);
      backend.expectNone((request) => request.url.endsWith('/undelete'));
    });

    it('keeps the pictures on request', async () => {
      const deleting = store.remove(chat('a'), false);
      const request = backend.expectOne(isDelete);
      expect(request.request.params.get('delete_images')).toBe('false');
      request.flush(null, { status: 204, statusText: 'No Content' });
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isList).flush({ items: [chat('b')] });
      await deleting;
    });

    it('rejects with the reason of a refusal and keeps the row and the unsent text', async () => {
      const deleting = store.remove(chat('a'), true);
      const settled = deleting.catch((failure: unknown) => failure);
      backend
        .expectOne(isDelete)
        .flush(
          { code: 'CONFLICT', detail: 'La chat sta ancora rispondendo. Riprova tra poco.' },
          { status: 409, statusText: 'Conflict' },
        );
      const failure = await settled;
      expect(failure).toMatchObject({ code: 'CONFLICT', detail: 'La chat sta ancora rispondendo. Riprova tra poco.' });
      expect(store.items().map((item) => item.id)).toEqual(['a', 'b']);
      expect(localStorage.getItem('lyrveil.chat-draft.a')).toBe('Un messaggio non inviato');
      expect(store.actionError()).toBeNull();
      backend.expectNone(isList);
    });
  });

  it('reports a refused action and keeps the rows', async () => {
    const pinning = store.togglePin(chat('a'));
    const request = backend.expectOne('/api/v1/conversations/a');
    expect(request.request.body).toEqual({ pinned: true });
    request.flush({ code: 'NOT_FOUND', detail: 'Conversazione non trovata.' }, { status: 404, statusText: 'Not Found' });
    expect(await pinning).toBe(false);
    expect(store.actionError()?.code).toBe('NOT_FOUND');
  });
});
