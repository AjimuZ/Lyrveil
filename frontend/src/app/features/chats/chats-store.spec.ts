import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, EVENTS_SOCKET_URL, SocketLike } from '../../core/realtime/events-socket';
import { VoiceOutbox } from '../conversation/voice-outbox';
import { LoreBook } from '../lore/lore.model';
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
    entry_count: 0,
    created_at: '2026-12-26T10:00:00.000Z',
    updated_at: '2026-12-26T10:00:00.000Z',
  };
}

const isList = (request: { url: string }): boolean => request.url === '/api/v1/conversations';
const isWorlds = (request: { url: string }): boolean => request.url === '/api/v1/lore/worlds';

/** Matches the requests of one method to the list of chats: GET reads it, POST starts a chat. */
const backendOf =
  (method: string) =>
  (request: { method: string; url: string }): boolean =>
    request.method === method && isList(request);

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
    sessionStorage.clear();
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
    const plain = store.startChat({ characterIds: ['c1'] });
    const first = backend.expectOne(isStart);
    expect(first.request.body).toEqual({
      character_id: 'c1',
      other_character_ids: [],
      language: null,
      scenario_id: null,
      world_ids: [],
      persona_id: null,
      persona_note: null,
      shares_memory: false,
    });
    first.flush(chat('a'));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [chat('a')] });
    expect((await plain).id).toBe('a');

    const sharing = store.startChat({
      characterIds: ['c1', 'c2', 'c3'],
      language: 'en',
      scenarioId: 's1',
      personaId: 'p1',
      personaNote: ' Ha un gatto. ',
      sharesMemory: true,
      worldIds: ['w1', 'w2'],
    });
    const second = backend.expectOne(isStart);
    expect(second.request.body).toEqual({
      character_id: 'c1',
      other_character_ids: ['c2', 'c3'],
      language: 'en',
      scenario_id: 's1',
      world_ids: ['w1', 'w2'],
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
    const refused = store.startChat({ characterIds: ['c1'] }).catch((failure: unknown) => failure);
    backend
      .expectOne((request) => request.method === 'POST' && isList(request))
      .flush({ code: 'CONFLICT', detail: 'Il personaggio è archiviato.' }, { status: 409, statusText: 'Conflict' });
    expect(await refused).toMatchObject({ code: 'CONFLICT' });
    expect(changed).not.toHaveBeenCalled();

    const starting = store.startChat({ characterIds: ['c1'], scenarioId: 's1' });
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

  it('reads the rows once for a change of a chat, made elsewhere or here (T-GRP-21)', async () => {
    store.follow();
    const socket = sockets[0] as FakeSocket;
    socket.open();
    socket.receive(event('conversation.updated', { conversation_id: 'a' }));
    await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS);
    backend.expectOne(isList).flush({ items: [chat('a', { title: 'Cena' })] });
    await vi.advanceTimersByTimeAsync(0);
    expect(store.items()[0]?.title).toBe('Cena');

    // The event of a pin comes before the answer, after which the list is read at once.
    const pinning = store.togglePin(chat('a'));
    const pin = backend.expectOne((request) => request.method === 'PATCH');
    socket.receive(event('conversation.updated', { conversation_id: 'a' }));
    pin.flush(chat('a', { pinned: true }));
    await vi.advanceTimersByTimeAsync(0);
    backend.expectOne(isList).flush({ items: [chat('a', { pinned: true })] });
    expect(await pinning).toBe(true);
    await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS * 2);
    backend.expectNone(isList);
    store.unfollow();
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

  describe('the filter by world (T-MSG-24)', () => {
    const KEY = 'lyrveil.chat-world';
    const kept = (): unknown => JSON.parse(sessionStorage.getItem(KEY) ?? 'null');

    /** Answers the next read of the worlds. */
    async function readWorlds(...worlds: LoreBook[]): Promise<void> {
      const reading = store.loadWorlds();
      const request = backend.expectOne(isWorlds);
      expect(request.request.params.get('status')).toBe('active');
      request.flush({ items: worlds });
      await vi.advanceTimersByTimeAsync(0);
      await reading;
    }

    /** Reads two worlds and lists the chats of the first. */
    async function chooseAldara(): Promise<void> {
      await readWorlds(world('w1', 'Aldara'), world('w2', 'Brume'));
      const chosen = store.showWorld('w1');
      backend.expectOne(isList).flush({ items: [chat('a')] });
      await chosen;
    }

    it('sends the world beside the tab and the search, and every chat comes back without it', async () => {
      await chooseAldara();
      expect(store.world()).toEqual({ id: 'w1', name: 'Aldara' });

      store.search('faro');
      await vi.advanceTimersByTimeAsync(SEARCH_DELAY_MS);
      backend.expectOne(isList).flush({ items: [] });
      const archived = store.showTab('archived');
      const narrowed = backend.expectOne(isList);
      expect(narrowed.request.params.get('status')).toBe('archived');
      expect(narrowed.request.params.get('q')).toBe('faro');
      expect(narrowed.request.params.get('world_id')).toBe('w1');
      narrowed.flush({ items: [] });
      await archived;

      const every = store.showWorld(null);
      const plain = backend.expectOne(isList);
      expect(plain.request.params.has('world_id')).toBe(false);
      plain.flush({ items: [] });
      await every;
      expect(store.world()).toBeNull();
      expect(kept()).toBeNull();
    });

    it('ignores a world that is not among the active ones', async () => {
      await chooseAldara();
      await store.showWorld('unknown');
      backend.expectNone(isList);
      expect(store.world()?.id).toBe('w1');
    });

    it('is found again after a reload of the page, and a broken value filters nothing', async () => {
      await chooseAldara();
      expect(kept()).toEqual({ id: 'w1', name: 'Aldara' });
      const reloaded = TestBed.runInInjectionContext(() => new ChatsStore());
      expect(reloaded.world()).toEqual({ id: 'w1', name: 'Aldara' });

      for (const broken of ['{', '"w1"', 'null', '{"id":7,"name":"Aldara"}', '{"id":"","name":""}', '{"id":"w1"}']) {
        sessionStorage.setItem(KEY, broken);
        expect(TestBed.runInInjectionContext(() => new ChatsStore()).world(), broken).toBeNull();
      }
    });

    it('takes the new name of a renamed world without asking for the chats', async () => {
      await chooseAldara();
      await readWorlds(world('w1', 'Aldara II'));
      expect(store.world()).toEqual({ id: 'w1', name: 'Aldara II' });
      expect(kept()).toEqual({ id: 'w1', name: 'Aldara II' });
      backend.expectNone(isList);
    });

    it('stops filtering when the chosen world is gone, and not when the worlds cannot be read', async () => {
      await chooseAldara();
      const failing = store.loadWorlds();
      backend.expectOne(isWorlds).flush(null, { status: 500, statusText: 'Internal Server Error' });
      await failing;
      expect(store.world()?.id).toBe('w1');
      expect(store.worlds().map((item) => item.name)).toEqual(['Aldara', 'Brume']);

      const reading = store.loadWorlds();
      backend.expectOne(isWorlds).flush({ items: [world('w2', 'Brume')] });
      await vi.advanceTimersByTimeAsync(0);
      const every = backend.expectOne(isList);
      expect(every.request.params.has('world_id')).toBe(false);
      every.flush({ items: [chat('a'), chat('b')] });
      await reading;
      expect(store.world()).toBeNull();
      expect(kept()).toBeNull();
      expect(store.items().length).toBe(2);
    });

    it('reads the worlds once after a burst of changes, and the chats too only while it filters', async () => {
      store.follow();
      const socket = sockets[0] as FakeSocket;
      socket.open();
      socket.receive(event('lore.updated', { book_id: 'w1' }));
      socket.receive(event('lore.updated', { book_id: 'w2' }));
      await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS - 1);
      backend.expectNone(isWorlds);
      await vi.advanceTimersByTimeAsync(1);
      backend.expectOne(isWorlds).flush({ items: [world('w1', 'Aldara')] });
      await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS);
      backend.expectNone(isList);
      expect(store.worlds().map((item) => item.name)).toEqual(['Aldara']);

      const chosen = store.showWorld('w1');
      backend.expectOne(isList).flush({ items: [chat('a')] });
      await chosen;
      socket.receive(event('lore.updated', { book_id: 'w1' }));
      socket.receive(event('lore.updated', { book_id: 'w1' }));
      await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS);
      backend.expectOne(isWorlds).flush({ items: [world('w1', 'Aldara')] });
      const again = backend.expectOne(isList);
      expect(again.request.params.get('world_id')).toBe('w1');
      again.flush({ items: [] });
      await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS);
      expect(store.items()).toEqual([]);

      socket.receive(event('lore.updated', { book_id: 'w1' }));
      store.unfollow();
      await vi.advanceTimersByTimeAsync(LIVE_DELAY_MS * 2);
      backend.expectNone(isWorlds);
      backend.expectNone(isList);
    });

    it('stays on when a started chat reads the world, and goes when it would hide the chat', async () => {
      const isStart = backendOf('POST');
      const isRead = backendOf('GET');
      await chooseAldara();

      const inside = store.startChat({ characterIds: ['c1'], worldIds: ['w1'] });
      backend.expectOne(isStart).flush(chat('b'));
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isRead).flush({ items: [chat('b'), chat('a')] });
      await inside;
      expect(store.world()?.id).toBe('w1');

      const outside = store.startChat({ characterIds: ['c1'] });
      backend.expectOne(isStart).flush(chat('c'));
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isRead).flush({ items: [chat('b'), chat('a')] });
      await vi.advanceTimersByTimeAsync(0);
      const every = backend.expectOne(isRead);
      expect(every.request.params.has('world_id')).toBe(false);
      every.flush({ items: [chat('c'), chat('b'), chat('a')] });
      await outside;
      expect(store.world()).toBeNull();
      expect(store.items().map((item) => item.id)).toEqual(['c', 'b', 'a']);
    });

    it('stays on when the list of a started chat comes late or not at all', async () => {
      const start = backendOf('POST');
      const read = backendOf('GET');
      await chooseAldara();

      const overtaken = store.startChat({ characterIds: ['c1'], worldIds: ['w1'] });
      backend.expectOne(start).flush(chat('b'));
      await vi.advanceTimersByTimeAsync(0);
      const first = backend.expectOne(read);
      const newer = store.reload();
      const second = backend.expectOne(read);
      first.flush({ items: [chat('b'), chat('a')] });
      await overtaken;
      expect(store.world()?.id).toBe('w1');
      second.flush({ items: [chat('b'), chat('a')] });
      await newer;
      expect(store.items().map((item) => item.id)).toEqual(['b', 'a']);

      const failed = store.startChat({ characterIds: ['c1'], worldIds: ['w1'] });
      backend.expectOne(start).flush(chat('c'));
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(read).flush(null, { status: 503, statusText: 'Service Unavailable' });
      await failed;
      expect(store.world()?.id).toBe('w1');
      expect(store.error()?.status).toBe(503);
    });

    it('goes when a chat started from a character does not read the world, and costs no request without a filter', async () => {
      await store.startedElsewhere('z');
      backend.expectNone(isList);

      await chooseAldara();
      const hidden = store.startedElsewhere('z');
      const filtered = backend.expectOne(isList);
      expect(filtered.request.params.get('world_id')).toBe('w1');
      expect(filtered.request.params.get('status')).toBe('active');
      filtered.flush({ items: [chat('a')] });
      await vi.advanceTimersByTimeAsync(0);
      const every = backend.expectOne(isList);
      expect(every.request.params.has('world_id')).toBe(false);
      every.flush({ items: [chat('z'), chat('a')] });
      await hidden;
      expect(store.world()).toBeNull();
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
