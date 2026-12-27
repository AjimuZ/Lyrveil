import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, EVENTS_SOCKET_URL, SocketLike } from '../../core/realtime/events-socket';
import { Conversation } from '../chats/chats.model';
import { CATCH_UP_MS, ConversationStore, JUMP_PAGE_SIZE, PAGE_SIZE, applyDelta } from './conversation-store';
import { ImageProposal, Message, MessagePage, Variant, Voice } from './conversation.model';
import { ProactiveSettings } from './proactive-settings.model';
import { VoiceOutbox } from './voice-outbox';

class FakeSocket implements SocketLike {
  onopen: ((event: Event) => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;
  onerror: ((event: Event) => void) | null = null;

  send(): void {
    // The server side is not simulated: the tests only look at what the store does with incoming frames.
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

function message(id: string, seq: number, overrides: Partial<Message> = {}): Message {
  return {
    id,
    conversation_id: 'c1',
    seq,
    author: 'character',
    kind: 'text',
    status: 'complete',
    read_state: null,
    active_variant_id: `v-${id}`,
    content: `Testo ${id}`,
    variant_count: 1,
    edited_at: null,
    created_at: '2026-11-07T10:00:00.000Z',
    ...overrides,
  };
}

const chat: Conversation = {
  id: 'c1',
  character_id: 'ch1',
  character_name: 'Alba',
  title: 'Alba',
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
};

/** The same chat with two characters. */
const group = {
  ...chat,
  title: 'Alba, Dario',
  members: [
    { character_id: 'ch1', first_name: 'Alba', name: 'Alba Neri', avatar_url: null },
    { character_id: 'ch2', first_name: 'Dario', name: 'Dario Conti', avatar_url: null },
  ],
} satisfies Conversation;

const page = (items: Message[], next: number | null = null): MessagePage => ({ items, next_before_seq: next });
const isChat = (request: { url: string }): boolean => request.url === '/api/v1/conversations/c1';
const isNewest = (request: { url: string; params: { has(name: string): boolean } }): boolean =>
  request.url === '/api/v1/conversations/c1/messages' && !request.params.has('before_seq');

describe('applyDelta', () => {
  it('appends at the end, adds only the new tail of an overlap, ignores a repeat and reports a gap', () => {
    expect(applyDelta('Ciao', 4, ' mondo')).toBe('Ciao mondo');
    expect(applyDelta('Ciao mon', 4, ' mondo')).toBe('Ciao mondo');
    expect(applyDelta('Ciao mondo', 4, ' mondo')).toBe('Ciao mondo');
    expect(applyDelta('Ciao', 5, 'x')).toBeNull();
  });
});

describe('ConversationStore', () => {
  let store: ConversationStore;
  let backend: HttpTestingController;
  let socket: FakeSocket;
  let sockets: FakeSocket[];

  beforeEach(() => {
    vi.useFakeTimers();
    // Without requestAnimationFrame the store batches deltas on a 16 ms timer, which the fake clock drives.
    vi.stubGlobal('requestAnimationFrame', undefined);
    sockets = [];
    TestBed.configureTestingModule({
      providers: [
        ConversationStore,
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
    store = TestBed.inject(ConversationStore);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.unstubAllGlobals();
    backend.verify();
  });

  /** Opens the chat, answers both requests with `items`, and connects the fake socket. */
  async function openWith(items: Message[], next: number | null = null, conversation: Conversation = chat): Promise<void> {
    const opened = store.open('c1');
    backend.expectOne(isChat).flush(conversation);
    backend.expectOne(isNewest).flush(page(items, next));
    await opened;
    // `open` connected the socket; the server now accepts it.
    socket = sockets[0] as FakeSocket;
    socket.open();
  }

  /** Delivers deltas and lets the batching timer fire. */
  async function stream(...deltas: { offset: number; text: string }[]): Promise<void> {
    for (const delta of deltas) {
      socket.receive(event('message.delta', { message_id: 'r1', variant_id: 'v-r1', ...delta }));
    }
    await vi.advanceTimersByTimeAsync(20);
  }

  it('opens a chat with its newest page', async () => {
    await openWith([message('m1', 1), message('m2', 2)], 1);
    expect(store.conversation()?.character_name).toBe('Alba');
    expect(store.messages().map((item) => item.id)).toEqual(['m1', 'm2']);
    expect(store.loading()).toBe(false);
    expect(store.hasOlder()).toBe(true);
  });

  describe('read mark', () => {
    const isMark = (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === '/api/v1/conversations/c1/read';

    it('reports the newest finished reply once and takes the unread count from the answer', async () => {
      await openWith([message('m1', 1, { author: 'user' }), message('m2', 2)]);
      expect(store.newestFinishedReply()).toBe(2);

      const marking = store.markRead();
      const mark = backend.expectOne(isMark);
      expect(mark.request.body).toEqual({ up_to_seq: 2 });
      mark.flush({ ...chat, unread_count: 0 });
      await marking;
      expect(store.conversation()?.unread_count).toBe(0);

      // Nothing finished since: asking again sends nothing (the afterEach verify fails on a stray request).
      await store.markRead();
    });

    it('ignores a reply that is still produced and marks the next finished one', async () => {
      await openWith([message('m1', 1, { author: 'user' }), message('r1', 2, { status: 'streaming', content: 'Ci' })]);
      expect(store.newestFinishedReply()).toBe(0);
      await store.markRead();

      socket.receive(event('message.completed', { message: message('r1', 2) }));
      const marking = store.markRead();
      backend.expectOne(isMark).flush(chat);
      await marking;
    });

    it('forgets a failed mark, so the next call sends it again', async () => {
      await openWith([message('m1', 1)]);
      const failing = store.markRead();
      backend.expectOne(isMark).flush({ code: 'NETWORK' }, { status: 503, statusText: 'Service Unavailable' });
      await failing;

      const retrying = store.markRead();
      backend.expectOne(isMark).flush(chat);
      await retrying;
    });
  });

  it('shows the error when the chat cannot be opened', async () => {
    const opened = store.open('c1');
    backend.expectOne(isChat).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
    backend.expectOne(isNewest).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
    await opened;
    expect(store.error()?.code).toBe('NOT_FOUND');
    expect(store.loading()).toBe(false);
  });

  it('adds streamed pieces in order, once per batch, and drops the live text when the reply completes (T-MSG-03)', async () => {
    await openWith([message('u1', 1, { author: 'user' }), message('r1', 2, { status: 'streaming', content: '' })]);
    expect(store.typing()).toBe(true);

    await stream({ offset: 0, text: 'Ciao' }, { offset: 4, text: ' mondo' });
    expect(store.streams()['r1']).toBe('Ciao mondo');

    // A repeated piece, as a replay delivers it, changes nothing.
    await stream({ offset: 4, text: ' mondo' });
    expect(store.streams()['r1']).toBe('Ciao mondo');

    socket.receive(event('message.completed', { message: message('r1', 2, { content: 'Ciao mondo!' }) }));
    expect(store.streams()['r1']).toBeUndefined();
    expect(store.messages().at(-1)?.content).toBe('Ciao mondo!');
    expect(store.typing()).toBe(false);
  });

  it('discards the streamed words when a check restarts the reply', async () => {
    await openWith([message('r1', 1, { status: 'streaming', content: '' })]);
    await stream({ offset: 0, text: 'Parole scartate' });
    socket.receive(event('message.restarted', { message_id: 'r1', variant_id: 'v-r1', check: 'V6' }));
    expect(store.streams()['r1']).toBe('');
    await stream({ offset: 0, text: 'Parole nuove' });
    expect(store.streams()['r1']).toBe('Parole nuove');
  });

  it('resumes a reply after a page reload by waiting for the stored text to reach the live pieces (T-MSG-07)', async () => {
    // The reload found the reply streaming with the 2-second flush: "Ciao" is stored, more has been said since.
    await openWith([message('r1', 1, { status: 'streaming', content: 'Ciao' })]);
    expect(store.streams()['r1']).toBeUndefined();

    await stream({ offset: 4, text: ' mondo' });
    expect(store.streams()['r1']).toBe('Ciao mondo');

    // This piece starts beyond what the page has seen, so it waits instead of leaving a hole in the text.
    await stream({ offset: 15, text: '!' });
    expect(store.streams()['r1']).toBe('Ciao mondo');

    await vi.advanceTimersByTimeAsync(CATCH_UP_MS);
    backend.expectOne(isNewest).flush(page([message('r1', 1, { status: 'streaming', content: 'Ciao mondo ciao' })]));
    await vi.advanceTimersByTimeAsync(0);
    expect(store.streams()['r1']).toBe('Ciao mondo ciao!');
    // Nothing waits any more and the socket is open, so no further reload is scheduled.
    await vi.advanceTimersByTimeAsync(CATCH_UP_MS * 2);
  });

  it('reloads through REST when the server asks for a resync, keeping older pages (T-MSG-12)', async () => {
    await openWith([message('m3', 3), message('m4', 4)], 3);
    const older = store.loadOlder();
    const olderRequest = backend.expectOne((request) => request.params.get('before_seq') === '3');
    olderRequest.flush(page([message('m1', 1), message('m2', 2)]));
    await older;
    expect(store.messages().map((item) => item.id)).toEqual(['m1', 'm2', 'm3', 'm4']);
    expect(store.hasOlder()).toBe(false);

    socket.receive({ v: 1, id: 99, type: 'resync.required', ts: '2026-11-07T10:00:00Z', data: {} });
    backend.expectOne(isChat).flush(chat);
    backend.expectOne(isNewest).flush(page([message('m3', 3), message('m4', 4, { content: 'Corretto' }), message('m5', 5)], 3));
    await vi.advanceTimersByTimeAsync(0);
    expect(store.messages().map((item) => item.id)).toEqual(['m1', 'm2', 'm3', 'm4', 'm5']);
    expect(store.messages()[3]?.content).toBe('Corretto');
    // The older pages stay loaded, so the resync does not bring back the cursor to a page already shown.
    expect(store.hasOlder()).toBe(false);
  });

  it('puts a message that joined a waiting reply before it, also against a page read earlier (T-MSG-16)', async () => {
    await openWith([message('u1', 1, { author: 'user' }), message('r1', 2, { status: 'queued', content: '' })]);
    const list = (): [string, number][] => store.messages().map((item) => [item.id, item.seq]);
    socket.receive({ v: 1, id: 99, type: 'resync.required', ts: '2026-11-07T10:00:00Z', data: {} });
    backend.expectOne(isChat).flush(chat);
    const earlier = backend.expectOne(isNewest);

    const sending = store.send('E tu?');
    backend.expectOne((request) => request.method === 'POST').flush({
      message: message('u2', 2, { author: 'user' }),
      reply: message('r1', 3, { status: 'queued', content: '' }),
      job: { id: 'j1', kind: 'chat_reply', status: 'queued', queue_position: 1 },
    });
    await sending;
    expect(list()).toEqual([['u1', 1], ['u2', 2], ['r1', 3]]);

    // The page left the server before the second message was sent.
    earlier.flush(page([message('u1', 1, { author: 'user' }), message('r1', 2, { status: 'queued', content: '' })]));
    await vi.advanceTimersByTimeAsync(0);
    expect(list()).toEqual([['u1', 1], ['u2', 2], ['r1', 3]]);
  });

  describe('loading back to a message (T-MSG-14)', () => {
    const ids = (): string[] => store.messages().map((item) => item.id);
    /** The request for the messages before the one numbered `seq`. */
    const before = (seq: number): TestRequest => backend.expectOne((request) => request.params.get('before_seq') === String(seq));

    it('loads the largest pages back to the message and adds them in one change', async () => {
      await openWith([message('m900', 900), message('m901', 901)], 900);
      const lists: string[][] = [];
      const jump = store.loadBackTo(300, (merge) => {
        lists.push(ids());
        merge();
        lists.push(ids());
      });
      expect(store.loadingOlder()).toBe(true);
      const first = before(900);
      expect(first.request.params.get('limit')).toBe(String(JUMP_PAGE_SIZE));
      first.flush(page([message('m700', 700), message('m899', 899)], 700));
      await vi.advanceTimersByTimeAsync(0);
      expect(ids()).toEqual(['m900', 'm901']);
      before(700).flush(page([message('m250', 250), message('m699', 699)], 250));
      await jump;
      expect(lists).toEqual([
        ['m900', 'm901'],
        ['m250', 'm699', 'm700', 'm899', 'm900', 'm901'],
      ]);
      expect(store.loadingOlder()).toBe(false);
      expect(store.hasLoaded(250)).toBe(true);
      expect(store.hasLoaded(249)).toBe(false);
      // What reads the end of the list is not touched by what is added in front of it.
      expect(store.latestReply()?.id).toBe('m901');
      expect(store.newestFinishedReply()).toBe(901);
    });

    it('asks nothing for a message that is loaded, or for none', async () => {
      await openWith([message('m900', 900)], 900);
      await store.loadBackTo(900);
      await store.loadBackTo(null);
      expect(store.loadingOlder()).toBe(false);
    });

    it('goes on from the page that is already loading', async () => {
      await openWith([message('m500', 500)], 500);
      const older = store.loadOlder();
      await store.loadBackTo(100);
      const first = before(500);
      expect(first.request.params.get('limit')).toBe(String(PAGE_SIZE));
      first.flush(page([message('m450', 450)], 450));
      await vi.advanceTimersByTimeAsync(0);
      const second = before(450);
      expect(second.request.params.get('limit')).toBe(String(JUMP_PAGE_SIZE));
      second.flush(page([message('m90', 90)], 90));
      await older;
      expect(ids()).toEqual(['m90', 'm450', 'm500']);
    });

    it('ends with the page on its way when a nearer message, or none, is wanted meanwhile', async () => {
      await openWith([message('m900', 900)], 900);
      const far = store.loadBackTo(10);
      await store.loadBackTo(750);
      before(900).flush(page([message('m700', 700)], 700));
      await far;
      expect(ids()).toEqual(['m700', 'm900']);

      const abandoned = store.loadBackTo(10);
      await store.loadBackTo(null);
      before(700).flush(page([message('m500', 500)], 500));
      await abandoned;
      expect(ids()).toEqual(['m500', 'm700', 'm900']);
      expect(store.hasOlder()).toBe(true);
    });

    it('keeps the pages before one that failed, and the next call goes on from them', async () => {
      await openWith([message('m500', 500)], 500);
      const jump = store.loadBackTo(100);
      before(500).flush(page([message('m300', 300)], 300));
      await vi.advanceTimersByTimeAsync(0);
      before(300).flush({ code: 'NETWORK' }, { status: 503, statusText: 'Service Unavailable' });
      await jump;
      expect(ids()).toEqual(['m300', 'm500']);
      expect(store.actionError()).not.toBeNull();
      expect(store.loadingOlder()).toBe(false);

      const again = store.loadBackTo(100);
      expect(store.actionError()).toBeNull();
      before(300).flush(page([message('m90', 90)], 90));
      await again;
      expect(ids()).toEqual(['m90', 'm300', 'm500']);
    });

    it('adds nothing to another chat opened meanwhile', async () => {
      await openWith([message('m500', 500)], 500);
      const jump = store.loadBackTo(100);
      const request = before(500);
      const other = store.open('c2');
      request.flush(page([message('m300', 300)], 300));
      await jump;
      expect(ids()).toEqual([]);

      backend.expectOne((r) => r.url === '/api/v1/conversations/c2').flush({ ...chat, id: 'c2' });
      backend.expectOne((r) => r.url === '/api/v1/conversations/c2/messages').flush(page([]));
      await other;
      expect(ids()).toEqual([]);
      expect(store.hasOlder()).toBe(false);
      expect(store.loadingOlder()).toBe(false);
    });
  });

  it('shows a sent message at once, replaces it with the confirmed pair, and keeps it for a retry on failure (T-MSG-02)', async () => {
    await openWith([]);
    const sending = store.send('Ciao!');
    expect(store.pending().map((item) => [item.content, item.state])).toEqual([['Ciao!', 'sending']]);

    const first = backend.expectOne((request) => request.method === 'POST' && request.url.endsWith('/messages'));
    const clientId = (first.request.body as { client_message_id: string }).client_message_id;
    first.flush({ code: 'NETWORK' }, { status: 503, statusText: 'Service Unavailable' });
    await sending;
    expect(store.pending().map((item) => item.state)).toEqual(['failed']);
    expect(store.pending()[0]?.content).toBe('Ciao!');

    const retried = store.retry(clientId);
    const second: TestRequest = backend.expectOne((request) => request.method === 'POST' && request.url.endsWith('/messages'));
    expect((second.request.body as { client_message_id: string }).client_message_id).toBe(clientId);
    second.flush({
      message: message('u1', 1, { author: 'user', content: 'Ciao!', read_state: 'sent' }),
      reply: message('r1', 2, { status: 'queued', content: '' }),
      job: { id: 'j1', kind: 'chat_reply', status: 'queued', queue_position: 1 },
    });
    await retried;
    expect(store.pending()).toEqual([]);
    expect(store.messages().map((item) => item.id)).toEqual(['u1', 'r1']);
    expect(store.queued()).toBe(true);
  });

  it('edits and deletes a message and reports a refusal (T-MSG-05, T-MSG-06)', async () => {
    await openWith([message('u1', 1, { author: 'user', content: 'Prima' }), message('r1', 2)]);
    const edited = store.edit(store.messages()[0] as Message, 'Dopo');
    const patch = backend.expectOne((request) => request.method === 'PATCH' && request.url === '/api/v1/messages/u1');
    expect(patch.request.body).toEqual({ content: 'Dopo' });
    patch.flush(message('u1', 1, { author: 'user', content: 'Dopo', edited_at: '2026-11-07T11:00:00.000Z' }));
    expect(await edited).toBe(true);
    expect(store.messages()[0]?.content).toBe('Dopo');

    const removed = store.remove(store.messages()[1] as Message);
    backend.expectOne((request) => request.method === 'DELETE' && request.url === '/api/v1/messages/r1').flush(null, { status: 204, statusText: 'No Content' });
    expect(await removed).toBe(true);
    expect(store.messages().map((item) => item.id)).toEqual(['u1']);

    const refused = store.remove(store.messages()[0] as Message);
    backend
      .expectOne((request) => request.method === 'DELETE' && request.url === '/api/v1/messages/u1')
      .flush({ code: 'CONFLICT' }, { status: 409, statusText: 'Conflict' });
    expect(await refused).toBe(false);
    expect(store.actionError()?.code).toBe('CONFLICT');
    expect(store.messages().map((item) => item.id)).toEqual(['u1']);
  });

  it('regenerates the latest reply and steps between its alternatives (T-MSG-04)', async () => {
    const variants = (active: string): Variant[] =>
      ['v1', 'v2'].map((id, index): Variant => ({
        id,
        message_id: 'r1',
        variant_no: index + 1,
        content: `Versione ${id}`,
        source: 'generated',
        status: 'complete',
        created_at: active,
      }));
    await openWith([message('u1', 1, { author: 'user' }), message('r1', 2, { variant_count: 2, active_variant_id: 'v2' })]);
    backend.expectOne('/api/v1/messages/r1/variants').flush({ items: variants('a') });
    await vi.advanceTimersByTimeAsync(0);
    expect(store.alternatives()).toEqual({ index: 1, count: 2 });

    const stepped = store.stepAlternative(-1);
    const activate = backend.expectOne((request) => request.method === 'POST' && request.url === '/api/v1/messages/r1/variants/v1/activate');
    activate.flush(message('r1', 2, { variant_count: 2, active_variant_id: 'v1', content: 'Versione v1' }));
    await stepped;
    // The message changed, so the versions are read again before the control shows a position.
    backend.expectOne('/api/v1/messages/r1/variants').flush({ items: variants('b') });
    await vi.advanceTimersByTimeAsync(0);
    expect(store.alternatives()).toEqual({ index: 0, count: 2 });
    expect(await store.stepAlternative(-1)).toBe(false);

    const regenerated = store.regenerate(store.latestReply() as Message);
    const asked = backend.expectOne((request) => request.method === 'POST' && request.url === '/api/v1/messages/r1/regenerate');
    // T-MSG-20: without a direction the request has no body.
    expect(asked.request.body).toBeNull();
    asked.flush({ message: message('r1', 2, { status: 'queued', content: '', variant_count: 3, active_variant_id: 'v3' }), variant_id: 'v3', job: {} });
    await regenerated;
    expect(store.messages().at(-1)?.status).toBe('queued');
    expect(store.alternatives()).toBeNull();
    backend.expectOne('/api/v1/messages/r1/variants').flush({ items: [] });
  });

  it('draws a photo again as another version of its message, and sets the action error on a refusal (T-IMG-20)', async () => {
    const isRedraw = (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === '/api/v1/images/i1/regenerate';
    await openWith([message('r1', 1, { kind: 'image', content: '', image_id: 'i1' })]);
    const refused = store.redraw(store.messages()[0] as Message);
    backend
      .expectOne(isRedraw)
      .flush({ code: 'CONFLICT', detail: 'La coda è piena.' }, { status: 409, statusText: 'Conflict' });
    expect(await refused).toBe(false);
    expect(store.actionError()?.detail).toBe('La coda è piena.');
    expect(store.messages()[0]?.image_id).toBe('i1');

    const accepted = store.redraw(store.messages()[0] as Message);
    const request = backend.expectOne(isRedraw);
    expect(request.request.body).toEqual({ keep_seed: false });
    request.flush({
      message: message('r1', 1, { kind: 'image', content: '', status: 'queued', image_id: null, job_id: 'j1' }),
      variant_id: 'v2',
      job: {},
    });
    expect(await accepted).toBe(true);
    expect(store.actionError()).toBeNull();
    expect(store.messages()[0]).toMatchObject({ status: 'queued', image_id: null, job_id: 'j1' });

    // A message without a photo has nothing to draw again.
    expect(await store.redraw(store.messages()[0] as Message)).toBe(false);
  });

  describe('stopping a reply or a drawing (T-MSG-15)', () => {
    const queued = (): Message => message('r1', 2, { status: 'queued', content: '', job_id: 'j1' });
    const user = (): Message => message('u1', 1, { author: 'user', read_state: 'sent' });
    const isCancel = (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === '/api/v1/jobs/j1/cancel';
    const refusal = { code: 'CONFLICT', detail: "L'operazione è già terminata." };
    const conflict = { status: 409, statusText: 'Conflict' };

    it('removes the placeholder of a queued reply, also when its event never arrives', async () => {
      await openWith([user(), queued()]);
      const stopped = store.stop(store.messages()[1] as Message);
      expect(store.stopping().has('r1')).toBe(true);
      backend.expectOne(isCancel).flush({ id: 'j1', status: 'cancelled' });
      await vi.advanceTimersByTimeAsync(0);
      // The page ends before the placeholder, which the server has removed; the user's message stays.
      backend.expectOne(isNewest).flush(page([user()]));
      expect(await stopped).toBe('stopped');
      expect(store.messages().map((item) => item.id)).toEqual(['u1']);
      expect(store.stopping().size).toBe(0);
    });

    it('waits for a running reply to end with the words it had written, and asks only once', async () => {
      await openWith([user(), message('r1', 2, { status: 'streaming', content: '', job_id: 'j1' })]);
      await stream({ offset: 0, text: 'Ciao' });
      const reply = store.messages()[1] as Message;
      const stopped = store.stop(reply);
      expect(await store.stop(reply)).toBeNull();
      backend.expectOne(isCancel).flush({ id: 'j1', status: 'running' });
      expect(await stopped).toBe('stopping');
      expect(store.stopping().has('r1')).toBe(true);

      socket.receive(event('message.completed', { message: message('r1', 2, { status: 'interrupted', content: 'Ciao', job_id: null }) }));
      expect(store.stopping().size).toBe(0);
      expect(store.messages()[1]).toMatchObject({ status: 'interrupted', content: 'Ciao' });
      expect(store.actionError()).toBeNull();
    });

    it('shows the result and no error when the job ended first', async () => {
      await openWith([user(), queued()]);
      const stopped = store.stop(store.messages()[1] as Message);
      backend.expectOne(isCancel).flush(refusal, conflict);
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isNewest).flush(page([user(), message('r1', 2, { content: 'Eccomi' })]));
      expect(await stopped).toBeNull();
      expect(store.messages()[1]?.content).toBe('Eccomi');
      expect(store.stopping().size).toBe(0);
      expect(store.actionError()).toBeNull();
    });

    it('reports a refusal and offers the control again while the message is still produced', async () => {
      await openWith([user(), message('r1', 2, { kind: 'image', status: 'streaming', content: '', job_id: 'j1' })]);
      const stopped = store.stop(store.messages()[1] as Message);
      backend.expectOne(isCancel).flush(refusal, conflict);
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isNewest).flush(page(store.messages() as Message[]));
      expect(await stopped).toBeNull();
      expect(store.stopping().size).toBe(0);
      expect(store.actionError()?.detail).toBe(refusal.detail);
    });

    it('asks nothing for a message whose job is not known', async () => {
      await openWith([message('r1', 1)]);
      expect(await store.stop(store.messages()[0] as Message)).toBeNull();
      expect(store.stopping().size).toBe(0);
    });
  });

  describe('voice messages (T-VOC-12)', () => {
    const voice = (overrides: Partial<Voice> = {}): Voice => ({
      id: 'a1',
      source: 'recorded',
      status: 'failed',
      duration_ms: 4200,
      waveform: [],
      truncated: false,
      error_code: 'TRANSCRIPT_EMPTY',
      ...overrides,
    });
    const failed = (seq: number): Message =>
      message('n1', seq, { author: 'user', status: 'failed', content: '', job_id: null, voice: voice() });
    const waiting = (seq: number): Message =>
      message('n1', seq, {
        author: 'user',
        status: 'queued',
        content: '',
        job_id: 'j1',
        voice: voice({ status: 'queued', error_code: null }),
      });
    const reply = (seq: number): Message => message('r1', seq, { status: 'queued', content: '' });
    const list = (): [string, number][] => store.messages().map((item) => [item.id, item.seq]);
    const isTranscript = (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === '/api/v1/messages/n1/transcript';

    it('sends a recording without a text again, transcribed or typed: it moves to the end with its reply', async () => {
      await openWith([failed(1), message('m2', 2)]);
      const again = store.transcribe(failed(1));
      expect(await store.transcribe(failed(1))).toBe(false);
      const first = backend.expectOne(isTranscript);
      expect(first.request.body).toEqual({});
      first.flush({ message: waiting(3), reply: reply(4), job: null });
      expect(await again).toBe(true);
      expect(list()).toEqual([['m2', 2], ['n1', 3], ['r1', 4]]);

      socket.receive(event('message.updated', { message: failed(3) }));
      socket.receive(event('message.deleted', { message: reply(4) }));
      const typed = store.transcribe(failed(3), 'Ciao!');
      const second = backend.expectOne(isTranscript);
      expect(second.request.body).toEqual({ content: 'Ciao!' });
      second.flush({ message: message('n1', 5, { author: 'user', content: 'Ciao!', voice: voice() }), reply: null, job: null });
      expect(await typed).toBe(true);
      expect(list()).toEqual([['m2', 2], ['n1', 5]]);
    });

    it('says why a second chance was refused, and can ask again', async () => {
      await openWith([failed(1)]);
      const refused = store.transcribe(failed(1));
      backend.expectOne(isTranscript).flush({ code: 'CONFLICT', detail: 'La coda è piena.' }, { status: 409, statusText: 'Conflict' });
      expect(await refused).toBe(false);
      expect(store.actionError()?.detail).toBe('La coda è piena.');
      const again = store.transcribe(failed(1));
      backend.expectOne(isTranscript).flush({ message: waiting(2), reply: null, job: null });
      expect(await again).toBe(true);
    });

    it('shows a recording that moved once, also when a page or the history holds its old place', async () => {
      await openWith([message('m8', 8), message('m9', 9)], 8);
      const older = store.loadOlder();
      const history = backend.expectOne((request) => request.params.get('before_seq') === '8');
      // It moved after the page of the history was read.
      socket.receive(event('message.updated', { message: waiting(10) }));
      history.flush(page([failed(3), message('m7', 7)], 3));
      await older;
      expect(list()).toEqual([['m7', 7], ['m8', 8], ['m9', 9], ['n1', 10]]);

      // It moves again, and this time only the newest page tells.
      socket.receive({ v: 1, id: 99, type: 'resync.required', ts: '2026-11-07T10:00:00Z', data: {} });
      backend.expectOne(isChat).flush(chat);
      backend.expectOne(isNewest).flush(page([message('m20', 20), waiting(21)], 20));
      await vi.advanceTimersByTimeAsync(0);
      expect(list().filter(([id]) => id === 'n1')).toEqual([['n1', 21]]);
    });

    it('takes away the reply of a recording that got no text, also when its event never arrives', async () => {
      await openWith([waiting(1), reply(2)]);
      expect(store.queued()).toBe(true);
      const read = store.refresh();
      backend.expectOne(isNewest).flush(page([failed(1)]));
      await read;
      expect(list()).toEqual([['n1', 1]]);
    });

    it('tells a voice message of the character that is on its way from a reply that is being written', async () => {
      await openWith([message('u1', 1, { author: 'user' })]);
      const typing = (type: string, data: object): void => socket.receive(event(type, { conversation_id: 'c1', ...data }));
      typing('typing.started', { recording: true });
      expect([store.typing(), store.recording()]).toEqual([true, true]);
      // The voice went away in the meantime, and the same reply starts again as a written one.
      typing('typing.started', {});
      expect([store.typing(), store.recording()]).toEqual([true, false]);
      typing('typing.started', { recording: true });
      typing('typing.stopped', {});
      expect([store.typing(), store.recording()]).toEqual([false, false]);
      typing('typing.started', { conversation_id: 'c2', recording: true });
      expect([store.typing(), store.recording()]).toEqual([false, false]);
    });

    it('knows from the chat that the character was recording before it was opened', async () => {
      const opened = store.open('c1');
      backend.expectOne(isChat).flush({ ...chat, activity: 'typing', recording: true });
      backend.expectOne(isNewest).flush(page([message('r1', 1, { status: 'streaming', content: '' })]));
      await opened;
      expect(store.recording()).toBe(true);
    });

    describe('the sound of a message of the character', () => {
      const spoken = (status: Voice['status'], id = 'a1'): Message =>
        message('r1', 2, { voice: voice({ id, source: 'synthesized', status, error_code: null }) });
      const isVoice = (request: { url: string }): boolean => request.url === '/api/v1/messages/r1/voice';
      const shown = (): (string | undefined)[] => [store.messages()[0]?.voice?.id, store.messages()[0]?.voice?.status];

      it('is asked for once at a time, and an event that comes before the answer is not taken back', async () => {
        await openWith([message('r1', 2)]);
        const asked = store.speak(store.messages()[0] as Message);
        expect(await store.speak(store.messages()[0] as Message)).toBe(false);
        const request = backend.expectOne(isVoice);
        expect([request.request.method, request.request.body]).toEqual(['POST', {}]);
        socket.receive(event('message.updated', { message: spoken('ready') }));
        request.flush({ message: spoken('queued'), job: null });
        expect(await asked).toBe(true);
        expect(shown()).toEqual(['a1', 'ready']);

        // A second sound of the same message has another id.
        const again = store.speak(store.messages()[0] as Message);
        backend.expectOne(isVoice).flush({ message: spoken('queued', 'a2'), job: null });
        expect(await again).toBe(true);
        expect(shown()).toEqual(['a2', 'queued']);
      });

      it('leaves the message as it is and says why when the server refuses', async () => {
        await openWith([message('r1', 2)]);
        const asked = store.speak(store.messages()[0] as Message);
        const detail = 'Il messaggio è troppo lungo da dire a voce.';
        backend.expectOne(isVoice).flush({ code: 'VALIDATION_FAILED', detail }, { status: 422, statusText: 'Unprocessable' });
        expect(await asked).toBe(false);
        expect(store.actionError()?.detail).toBe(detail);
        expect(shown()).toEqual([undefined, undefined]);
      });
    });

    it('does not say that a reply is queued while only a recording waits', async () => {
      await openWith([waiting(1)]);
      expect(store.queued()).toBe(false);
    });

    it('shows the recordings on their way to this chat, and the message with its reply once one arrives', async () => {
      const outbox = TestBed.inject(VoiceOutbox);
      const sound = { wav: new Blob(['sound']), durationMs: 2000, waveform: [] };
      const isUpload = (chat: string) => `/api/v1/conversations/${chat}/voice-messages`;
      outbox.send('c1', sound);
      outbox.send('c2', sound);
      await openWith([message('m1', 1)]);
      const sent = store.pending();
      expect(sent.map((item) => [item.content, item.voice?.take, item.state])).toEqual([['', sound, 'sending']]);

      backend.expectOne(isUpload('c1')).flush({ code: 'NETWORK' }, { status: 503, statusText: 'Service Unavailable' });
      await vi.advanceTimersByTimeAsync(0);
      expect(store.pending().map((item) => item.state)).toEqual(['failed']);
      // The recording for the other chat arrives, and changes nothing here.
      const other = { ...waiting(1), id: 'n9', conversation_id: 'c2' };
      backend.expectOne(isUpload('c2')).flush({ message: other, reply: null, job: null });
      await vi.advanceTimersByTimeAsync(0);
      expect(list()).toEqual([['m1', 1]]);

      await store.retry(sent[0]?.clientMessageId ?? '');
      backend.expectOne(isUpload('c1')).flush({ message: waiting(2), reply: reply(3), job: null });
      await vi.advanceTimersByTimeAsync(0);
      expect(store.pending()).toEqual([]);
      expect(list()).toEqual([['m1', 1], ['n1', 2], ['r1', 3]]);
    });

    it('shows the photo that a recording asked for, which only an update tells', async () => {
      await openWith([message('n1', 1, { author: 'user', voice: voice({ status: 'ready' }) })]);
      socket.receive(event('message.updated', { message: message('i1', 2, { kind: 'image', status: 'queued', content: '' }) }));
      expect(list()).toEqual([['n1', 1], ['i1', 2]]);
    });
  });

  describe('a group (T-GRP-10)', () => {
    const from = (character: string, id: string, seq: number, overrides: Partial<Message> = {}): Message =>
      message(id, seq, { character_id: character, status: 'queued', content: '', ...overrides });
    const ids = (): string[] => store.messages().map((item) => item.id);
    const isPost = (path: string) => (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === `/api/v1/${path}`;
    const changed = (): void => socket.receive(event('conversation.updated', { conversation_id: 'c1' }));

    it('shows every reply that a message, a recording or its transcript waits for', async () => {
      await openWith([], null, group);
      const sending = store.send('Ciao a tutti');
      backend.expectOne(isPost('conversations/c1/messages')).flush({
        message: message('u1', 1, { author: 'user' }),
        reply: from('ch1', 'r1', 2),
        others: [from('ch2', 'r2', 3)],
      });
      await sending;
      expect(ids()).toEqual(['u1', 'r1', 'r2']);

      TestBed.inject(VoiceOutbox).send('c1', { wav: new Blob(['sound']), durationMs: 2000, waveform: [] });
      backend.expectOne(isPost('conversations/c1/voice-messages')).flush({
        message: message('n1', 4, { author: 'user', status: 'queued', content: '' }),
        reply: from('ch2', 'r3', 5),
        others: [from('ch1', 'r4', 6)],
      });
      await vi.advanceTimersByTimeAsync(0);
      expect(ids()).toEqual(['u1', 'r1', 'r2', 'n1', 'r3', 'r4']);

      const again = store.transcribe(message('n1', 4, { author: 'user', status: 'failed', content: '' }), 'Ci siete?');
      backend.expectOne(isPost('messages/n1/transcript')).flush({
        message: message('n1', 7, { author: 'user', content: 'Ci siete?' }),
        reply: from('ch1', 'r5', 8),
        others: [from('ch2', 'r6', 9)],
      });
      expect(await again).toBe(true);
      expect(ids()).toEqual(['u1', 'r1', 'r2', 'r3', 'r4', 'n1', 'r5', 'r6']);
    });

    it('tells who writes, who draws and who waits', async () => {
      const busy = (): string | undefined => store.busyMember()?.first_name;
      await openWith([message('u1', 1, { author: 'user' }), from('ch2', 'r1', 2), from('ch1', 'r2', 3)], null, group);
      expect(store.group().map((member) => member.first_name)).toEqual(['Alba', 'Dario']);
      expect([store.queued(), busy()]).toEqual([true, 'Dario']);

      // Only the event says who writes, until the first word is in the message.
      socket.receive(event('typing.started', { conversation_id: 'c1', character_id: 'ch2', recording: true }));
      expect([store.recording(), busy()]).toEqual([true, 'Dario']);
      socket.receive(event('message.completed', { message: from('ch2', 'r1', 2, { status: 'complete', content: 'Eccomi' }) }));
      socket.receive(event('typing.stopped', { conversation_id: 'c1', character_id: 'ch2' }));
      expect([store.typing(), busy()]).toEqual([false, 'Alba']);

      socket.receive(event('message.updated', { message: from('ch1', 'r2', 3, { status: 'streaming' }) }));
      expect([store.typing(), busy()]).toEqual([true, 'Alba']);
      socket.receive(event('message.completed', { message: from('ch1', 'r2', 3, { status: 'complete', content: 'Ciao' }) }));
      expect(store.busyMember()).toBeNull();

      socket.receive(event('message.created', { message: from('ch2', 'i1', 4, { kind: 'image' }) }));
      socket.receive(event('image.progress', { job_id: 'j1', message_id: 'i1', phase: 'loading', value: null, max: null }));
      expect([store.drawing(), busy()]).toEqual([true, 'Dario']);
    });

    it('names nobody in a chat with one character', async () => {
      await openWith([from('ch1', 'r1', 1)], null, { ...group, members: group.members.slice(0, 1) });
      expect(store.group()).toEqual([]);
      expect([store.queued(), store.busyMember()]).toEqual([true, null]);
    });

    it('knows who wrote a message after it left, and shows nobody for an unknown one (T-GRP-21)', async () => {
      const [alba, dario] = group.members;
      const chiara = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null, place: 2 };
      await openWith([], null, {
        ...group,
        members: [{ ...alba, place: 0 }, chiara],
        past_members: [{ ...dario, place: 1 }],
      } as Conversation);
      expect(store.characters().map(({ name }) => name)).toEqual(['Alba', 'Chiara']);
      expect(store.everyone().map(({ name, place }) => `${name} ${place}`)).toEqual(['Alba 0', 'Chiara 2', 'Dario 1']);
      expect(store.characterOf(from('ch2', 'r1', 1))).toMatchObject({ name: 'Dario', fullName: 'Dario Conti' });
      expect(store.character('ch9')).toMatchObject({ id: 'ch9', name: '?', place: null });
      expect(store.character(null).name).toBe('Alba');
    });

    it('adds and removes a character, and rejects with the reason of a refusal (T-GRP-21)', async () => {
      const [alba, dario] = group.members;
      const chiara = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null };
      await openWith([from('ch2', 'r1', 1, { status: 'complete' })], null, group);
      expect(store.producing()).toBe(false);

      const adding = store.addMember('ch3');
      const add = backend.expectOne('/api/v1/conversations/c1/members');
      expect([add.request.method, add.request.body]).toEqual(['POST', { character_id: 'ch3' }]);
      add.flush({ ...group, members: [alba, dario, chiara] });
      await adding;
      expect(store.characters().map(({ name }) => name)).toEqual(['Alba', 'Dario', 'Chiara']);

      const removing = store.removeMember('ch2');
      const remove = backend.expectOne('/api/v1/conversations/c1/members/ch2');
      expect(remove.request.method).toBe('DELETE');
      remove.flush({ ...group, members: [alba, chiara], past_members: [{ ...dario, left_seq: 1 }] });
      await removing;
      expect(store.characters().map(({ name }) => name)).toEqual(['Alba', 'Chiara']);
      // Who left is still named, but writes no other version of what it wrote.
      const written = from('ch2', 'r1', 1);
      expect([store.characterOf(written).name, store.authorPresent(written)]).toEqual(['Dario', false]);
      expect(store.authorPresent(from('ch3', 'r2', 2))).toBe(true);

      const refused = store.removeMember('ch1');
      backend
        .expectOne('/api/v1/conversations/c1/members/ch1')
        .flush({ code: 'CONFLICT', detail: 'Resta.' }, { status: 409, statusText: 'Conflict' });
      await expect(refused).rejects.toMatchObject({ detail: 'Resta.' });
      expect(store.characters()).toHaveLength(2);
      expect(store.actionError()).toBeNull();
    });

    it('chooses how the group answers, and leaves another chat alone (T-GRP-21)', async () => {
      await openWith([from('ch1', 'r1', 1)], null, group);
      expect(store.producing()).toBe(true);
      const isPatch = (request: { method: string }): boolean => request.method === 'PATCH';

      const choosing = store.setReplyMode('some');
      const mode = backend.expectOne(isPatch);
      expect([mode.request.url, mode.request.body]).toEqual(['/api/v1/conversations/c1', { group_reply_mode: 'some' }]);
      mode.flush({ ...group, group_reply_mode: 'some', group_reply_mode_chosen: true });
      await choosing;
      expect(store.conversation()?.group_reply_mode).toBe('some');

      const switching = store.setCrossReplies(null);
      const cross = backend.expectOne(isPatch);
      expect(cross.request.body).toEqual({ group_cross_replies: null });
      const opened = store.open('c2');
      cross.flush(group);
      await switching;
      expect(store.conversation()).toBeNull();
      backend.expectOne('/api/v1/conversations/c2').flush({ ...chat, id: 'c2' });
      backend.expectOne((request) => request.url === '/api/v1/conversations/c2/messages').flush(page([]));
      await opened;
      expect(store.conversation()?.id).toBe('c2');
    });

    it('reads the chat again, once, when a message comes from a character that it does not hold (T-GRP-21)', async () => {
      const chiara = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null };
      const arrives = (id: string, seq: number): void =>
        socket.receive(event('message.created', { message: from('ch3', id, seq) }));
      await openWith([from('ch1', 'r1', 1)], null, group);
      arrives('r2', 2);
      const failing = backend.expectOne(isChat);
      arrives('r3', 3);
      backend.expectNone(isChat);
      failing.flush(null, { status: 503, statusText: 'Unavailable' });
      await vi.advanceTimersByTimeAsync(0);
      expect(store.character('ch3').name).toBe('?');

      // What failed is asked again by the next message; an answer that still lacks the character is the last one.
      arrives('r4', 4);
      backend.expectOne(isChat).flush(group);
      await vi.advanceTimersByTimeAsync(0);
      arrives('r5', 5);
      backend.expectNone(isChat);

      changed();
      backend.expectOne(isChat).flush({ ...group, members: [...group.members, chiara] });
      await vi.advanceTimersByTimeAsync(0);
      expect(store.character('ch3').name).toBe('Chiara');
    });

    it('reads the chat again after a new version of what was written before a character left (T-GRP-21)', async () => {
      const [alba, dario] = group.members;
      const chiara = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null };
      const left = (seq: number): Conversation =>
        ({ ...group, members: [alba, chiara], past_members: [{ ...dario, left_seq: seq }] }) as Conversation;
      const reply = (status: Message['status']): Message => from('ch1', 'r1', 2, { status, content: 'Ciao' });
      await openWith([message('u1', 1, { author: 'user' }), reply('complete')], null, left(2));
      // Its sound, for example: no other version.
      socket.receive(event('message.updated', { message: reply('complete') }));
      socket.receive(event('message.updated', { message: reply('streaming') }));
      backend.expectNone(isChat);
      socket.receive(event('message.failed', { message_id: 'r1', error_code: 'RUNTIME_ERROR' }));
      backend.expectOne(isChat).flush(left(2));
      await vi.advanceTimersByTimeAsync(0);

      socket.receive(event('message.updated', { message: reply('streaming') }));
      socket.receive(event('message.completed', { message: reply('complete') }));
      backend.expectOne(isChat).flush(left(1));
      await vi.advanceTimersByTimeAsync(0);
      expect(store.conversation()?.past_members?.[0]?.left_seq).toBe(1);

      // The character left before the message now, so one more version changes nothing.
      socket.receive(event('message.updated', { message: reply('streaming') }));
      socket.receive(event('message.completed', { message: reply('complete') }));
      backend.expectNone(isChat);
    });

    it('gives the one character of a chat for every id (T-GRP-21)', async () => {
      expect(store.character('ch1').name).toBe('');
      await openWith([]);
      expect([store.character('ch9').id, store.character(undefined).id]).toEqual(['ch1', 'ch1']);
      expect(store.everyone()).toEqual(store.characters());
    });
  });

  describe('one character made to write (T-GRP-21)', () => {
    const isSpeak = (id: string) => (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === `/api/v1/conversations/c1/members/${id}/speak`;
    const queued = (id: string, seq: number, overrides: Partial<Message> = {}): Message =>
      message(id, seq, { character_id: 'ch2', status: 'queued', content: '', ...overrides });
    const list = (): string[] => store.messages().map((item) => `${item.id} ${item.status}`);

    it('is asked for once at a time, and its reply enters the list as one that was asked for', async () => {
      await openWith([message('u1', 1, { author: 'user' })], null, group);
      const asked = store.letSpeak('ch2');
      expect(await store.letSpeak('ch2')).toBe(false);
      expect([...store.asking()]).toEqual(['ch2']);
      const request = backend.expectOne(isSpeak('ch2'));
      expect(request.request.body).toEqual({});
      request.flush({ reply: queued('r1', 2), job: {} });
      expect(await asked).toBe(true);
      expect(list()).toEqual(['u1 complete', 'r1 queued']);
      expect([[...store.asking()], [...store.askedReplies()]]).toEqual([[], ['r1']]);
    });

    it('does not take back what its events have already told', async () => {
      await openWith([message('u1', 1, { author: 'user' })], null, group);
      const asked = store.letSpeak('ch2');
      socket.receive(event('message.created', { message: queued('r1', 2) }));
      socket.receive(event('message.completed', { message: queued('r1', 2, { status: 'complete', content: 'Eccomi.' }) }));
      backend.expectOne(isSpeak('ch2')).flush({ reply: queued('r1', 2), job: {} });
      expect(await asked).toBe(true);
      expect(list()).toEqual(['u1 complete', 'r1 complete']);
    });

    it('says why the server refuses, and can be asked again', async () => {
      await openWith([message('u1', 1, { author: 'user' })], null, group);
      const refused = store.letSpeak('ch2');
      const detail = 'Troppe richieste in coda: riprova tra poco.';
      backend.expectOne(isSpeak('ch2')).flush({ code: 'CONFLICT', detail }, { status: 409, statusText: 'Conflict' });
      expect(await refused).toBe(false);
      expect(store.actionError()?.detail).toBe(detail);
      expect(list()).toEqual(['u1 complete']);

      const asked = store.letSpeak('ch2');
      expect(store.actionError()).toBeNull();
      backend.expectOne(isSpeak('ch2')).flush({ reply: queued('r1', 2), job: {} });
      expect(await asked).toBe(true);
    });

    it('is forgotten when another chat opens before the answer', async () => {
      await openWith([message('u1', 1, { author: 'user' })], null, group);
      const asked = store.letSpeak('ch2');
      const request = backend.expectOne(isSpeak('ch2'));
      void store.open('c2');
      request.flush({ reply: queued('r1', 2), job: {} });
      await asked;
      expect([list(), [...store.asking()], [...store.askedReplies()]]).toEqual([[], [], []]);
      backend.match(() => true);
    });
  });

  describe('a change of the chat (T-GRP-21)', () => {
    const LATER = '2026-11-07T11:00:00.000Z';
    const isPatch = (request: { method: string }): boolean => request.method === 'PATCH';
    const isRead = (request: { method: string; url: string }): boolean => request.method === 'GET' && isChat(request);
    const changed = (conversationId = 'c1'): void =>
      socket.receive(event('conversation.updated', { conversation_id: conversationId }));
    const answered = async (): Promise<void> => {
      await vi.advanceTimersByTimeAsync(0);
    };

    it('made on another device is read again, and one of another chat is not', async () => {
      await openWith([message('m1', 1)]);
      changed('c2');
      backend.expectNone(isRead);
      changed();
      backend.expectOne(isRead).flush({ ...chat, title: 'Cena di sabato', updated_at: LATER });
      await answered();
      expect(store.conversation()?.title).toBe('Cena di sabato');
      // Messages have events of their own: only the chat was read.
      expect(store.messages()).toHaveLength(1);
    });

    it('made here is not read again when its own event comes before the answer', async () => {
      await openWith([message('m1', 1)]);
      const saving = store.setDebugMode(true);
      const patch = backend.expectOne(isPatch);
      changed();
      patch.flush({ ...chat, debug_mode: true, updated_at: LATER });
      expect(await saving).toBe(true);
      backend.expectNone(isRead);

      const pinning = store.togglePin();
      const pin = backend.expectOne(isPatch);
      changed();
      pin.flush({ ...chat, pinned: true, updated_at: LATER });
      await answered();
      backend.expectOne((request) => request.url === '/api/v1/conversations').flush({ items: [] });
      expect(await pinning).toBe(true);
      backend.expectNone(isRead);
      // The pin alone comes from the list: the rest is what the chat had.
      expect(store.conversation()).toMatchObject({ pinned: true, debug_mode: true });
    });

    it('made on another device meanwhile is read once the change made here has its answer', async () => {
      await openWith([message('m1', 1)]);
      const saving = store.setDebugMode(true);
      const patch = backend.expectOne(isPatch);
      changed();
      changed();
      backend.expectNone(isRead);
      patch.flush({ ...chat, debug_mode: true, updated_at: LATER });
      await saving;
      backend.expectOne(isRead).flush({ ...chat, debug_mode: true, title: 'Cena', updated_at: LATER });
      await answered();
      expect(store.conversation()).toMatchObject({ debug_mode: true, title: 'Cena' });

      // The server accepted nothing here, so the event is about somebody else's change.
      const refused = store.setDebugMode(false);
      const refusal = backend.expectOne(isPatch);
      changed();
      refusal.flush({ code: 'CONFLICT' }, { status: 409, statusText: 'Conflict' });
      expect(await refused).toBe(false);
      backend.expectOne(isRead).flush({ ...chat, updated_at: LATER });
    });

    it('never takes the place of a newer one', async () => {
      await openWith([message('m1', 1)]);
      changed();
      const early = backend.expectOne(isRead);
      const saving = store.setDebugMode(true);
      backend.expectOne(isPatch).flush({ ...chat, debug_mode: true, updated_at: LATER });
      await saving;
      early.flush(chat);
      await answered();
      expect(store.conversation()?.debug_mode).toBe(true);
    });

    it('that comes while the chat opens is read after it', async () => {
      await openWith([]);
      const opened = store.open('c1');
      changed();
      backend.expectOne(isRead).flush(chat);
      backend.expectOne(isNewest).flush(page([]));
      await opened;
      backend.expectOne(isRead).flush({ ...chat, title: 'Cena', updated_at: LATER });
      await answered();
      expect(store.conversation()?.title).toBe('Cena');
    });
  });

  describe('image requests (T-IMG-07)', () => {
    const placeholder = (): Message => message('i1', 2, { kind: 'image', status: 'queued', content: '', active_variant_id: 'v-i1' });
    const progress = (phase: string, value: number | null = null, max: number | null = null) =>
      socket.receive(event('image.progress', { job_id: 'j1', message_id: 'i1', phase, value, max }));

    it('follows the progress of both passes and drops it when the message completes', async () => {
      await openWith([message('u1', 1, { author: 'user' }), placeholder()]);
      expect(store.drawing()).toBe(false);

      progress('prompt');
      expect(store.imageProgress()['i1']).toEqual({ phase: 'prompt', value: null, max: null });
      expect(store.drawing()).toBe(true);

      progress('sampling', 14, 28);
      expect(store.imageProgress()['i1']).toEqual({ phase: 'sampling', value: 14, max: 28 });
      progress('refining', 5, 20);
      expect(store.imageProgress()['i1']).toEqual({ phase: 'refining', value: 5, max: 20 });

      // An event with no message (character mode) or with a phase the screen does not know is ignored.
      socket.receive(event('image.progress', { job_id: 'j2', message_id: null, phase: 'sampling', value: 1, max: 2 }));
      socket.receive(event('image.progress', { job_id: 'j1', message_id: 'i1', phase: 'unknown', value: 1, max: 2 }));
      expect(Object.keys(store.imageProgress())).toEqual(['i1']);
      expect(store.imageProgress()['i1']?.phase).toBe('refining');

      socket.receive(event('message.completed', { message: message('i1', 2, { kind: 'mixed', content: 'Eccola.', image_id: 'img1' }) }));
      expect(store.imageProgress()['i1']).toBeUndefined();
      expect(store.drawing()).toBe(false);
      expect(store.messages().at(-1)?.image_id).toBe('img1');

      // A late progress event for a finished image does not bring the bar back.
      progress('saving');
      expect(store.imageProgress()['i1']).toBeUndefined();
    });

    it('follows a photo with a caption while it is drawn again', async () => {
      const redrawn = message('i1', 1, { kind: 'mixed', status: 'queued', content: '', image_id: null, job_id: 'j1' });
      await openWith([redrawn, message('u2', 2, { author: 'user' }), message('r2', 3, { status: 'queued', content: '' })]);
      expect([...store.waitingForImage()]).toEqual(['r2']);
      progress('sampling', 14, 28);
      expect(store.drawing()).toBe(true);
    });

    it('drops the progress of an image that failed', async () => {
      await openWith([placeholder()]);
      progress('loading');
      expect(store.drawing()).toBe(true);
      socket.receive(event('message.failed', { message_id: 'i1', error_code: 'RUNTIME_UNAVAILABLE' }));
      expect(store.imageProgress()['i1']).toBeUndefined();
      expect(store.messages()[0]?.status).toBe('failed');
      expect(store.noModel().size).toBe(0);
    });

    it('keeps which image stopped for want of its model, until it fails for another reason', async () => {
      await openWith([placeholder()]);
      socket.receive(event('message.failed', { message_id: 'i1', error_code: 'MODEL_FILE_MISSING' }));
      expect([...store.noModel()]).toEqual(['i1']);
      socket.receive(event('message.failed', { message_id: 'i1', error_code: 'RUNTIME_UNAVAILABLE' }));
      expect(store.noModel().size).toBe(0);
    });

    it('says a reply queued behind image work answers once the image is done (T-ORC-13)', async () => {
      const reply = message('r2', 4, { status: 'queued', content: '' });
      await openWith([message('u1', 1, { author: 'user' }), placeholder(), message('u2', 3, { author: 'user' }), reply]);
      expect([...store.waitingForImage()]).toEqual(['r2']);

      // Once the image is done, the reply waits for the text model only.
      socket.receive(event('message.completed', { message: message('i1', 2, { kind: 'mixed', content: 'Eccola.', image_id: 'img1' }) }));
      expect(store.waitingForImage().size).toBe(0);

      // Image work of any chat, which `gpu.state` reports, holds the reply too, until the GPU returns to text.
      const gpu = (state: string, labelKey: string | null) =>
        socket.receive(event('gpu.state', { state, label_key: labelKey, queue: 2, blocked_reason: null }));
      gpu('GENERATING_IMAGE', 'gpu.state.drawing');
      expect([...store.waitingForImage()]).toEqual(['r2']);
      gpu('UNLOADING_IMAGE', 'gpu.state.returning');
      expect(store.waitingForImage().size).toBe(0);
      gpu('LOADING_IMAGE', 'gpu.state.waiting');
      expect([...store.waitingForImage()]).toEqual(['r2']);
      gpu('LLM_READY', null);
      expect(store.waitingForImage().size).toBe(0);
    });
  });

  describe('the photo that the character offers (T-IMG-30)', () => {
    const offer = (overrides: Partial<ImageProposal> = {}): ImageProposal => ({
      id: 'p1',
      conversation_id: 'c1',
      message_id: 'r1',
      scene: 'il porto al tramonto',
      reason: 'Ne ha appena parlato.',
      status: 'pending',
      job_id: null,
      created_at: '2026-12-26T10:00:00.000Z',
      decided_at: null,
      ...overrides,
    });
    /** The chat as the server describes it while `proposal` waits. */
    const offering = (proposal: ImageProposal | null): Conversation => ({ ...chat, image_proposal: proposal });
    const drawing = message('i1', 3, { kind: 'image', status: 'queued', content: '', job_id: 'j1' });
    const sent = { message: drawing, reply: drawing, job: { id: 'j1', kind: 'image_request', status: 'queued', queue_position: 1 } };
    const isAnswer = (answer: 'accept' | 'reject') => (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === `/api/v1/image-proposals/p1/${answer}`;
    const isSend = (request: { method: string; url: string }): boolean =>
      request.method === 'POST' && request.url === '/api/v1/conversations/c1/messages';
    const conflict = { status: 409, statusText: 'Conflict' };
    const down = { status: 503, statusText: 'Service Unavailable' };
    const ids = (): string[] => store.messages().map((item) => item.id);
    const proposed = (proposal: ImageProposal): void => socket.receive(event('image.proposed', { proposal }));
    const closed = (id: string, conversationId = 'c1'): void =>
      socket.receive(event('image.proposal_closed', { proposal_id: id, conversation_id: conversationId, status: 'rejected' }));

    it('comes with the chat, while it waits and the chat is active', async () => {
      const shown = async (conversation: Conversation): Promise<string | undefined> => {
        const opened = store.open('c1');
        backend.expectOne(isChat).flush(conversation);
        backend.expectOne(isNewest).flush(page([message('r1', 1)]));
        await opened;
        return store.proposal()?.id;
      };
      expect(await shown(offering(offer()))).toBe('p1');
      // An older backend says nothing about it.
      expect(await shown(chat)).toBeUndefined();
      expect(await shown(offering(null))).toBeUndefined();
      expect(await shown(offering(offer({ status: 'expired' })))).toBeUndefined();
      expect(await shown({ ...offering(offer()), status: 'archived' })).toBeUndefined();
    });

    it('comes and goes with the events of this chat, and with no others', async () => {
      await openWith([message('r1', 1)]);
      proposed(offer({ id: 'p9', conversation_id: 'c2' }));
      expect(store.proposal()).toBeNull();
      proposed(offer());
      expect(store.proposal()).toEqual(offer());
      closed('p1', 'c2');
      closed('p0');
      expect(store.proposal()?.id).toBe('p1');
      closed('p1');
      expect(store.proposal()).toBeNull();
    });

    it('is not brought back by the chat that was on its way when it was answered elsewhere', async () => {
      const opened = store.open('c1');
      const chatRead = backend.expectOne(isChat);
      const messagesRead = backend.expectOne(isNewest);
      socket = sockets[0] as FakeSocket;
      socket.open();
      closed('p1');
      chatRead.flush(offering(offer()));
      messagesRead.flush(page([message('r1', 1)]));
      await opened;
      expect(store.conversation()?.id).toBe('c1');
      expect(store.proposal()).toBeNull();
    });

    it('is read again after a resync, and an event that comes meanwhile wins', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      socket.receive(event('resync.required', {}));
      backend.expectOne(isNewest).flush(page([message('r1', 1)]));
      const read = backend.expectOne(isChat);
      closed('p1');
      proposed(offer({ id: 'p2' }));
      read.flush(offering(offer()));
      await vi.advanceTimersByTimeAsync(0);
      expect(store.proposal()?.id).toBe('p2');
    });

    it('goes when a resync finds none', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      socket.receive(event('resync.required', {}));
      backend.expectOne(isNewest).flush(page([message('r1', 1)]));
      backend.expectOne(isChat).flush(offering(null));
      await vi.advanceTimersByTimeAsync(0);
      expect(store.proposal()).toBeNull();
    });

    describe('with the answer of a read mark', () => {
      const isMark = (request: { method: string; url: string }): boolean =>
        request.method === 'POST' && request.url === '/api/v1/conversations/c1/read';

      it.each<[string, Conversation, string | undefined]>([
        ['goes when it has expired', offering(null), undefined],
        ['stays while it waits', offering(offer()), 'p1'],
        ['stays when an older backend says nothing about it', chat, 'p1'],
      ])('%s', async (_what, answer, left) => {
        await openWith([message('r1', 1)], null, offering(offer()));
        socket.receive(event('message.completed', { message: message('r2', 2) }));
        const marking = store.markRead();
        backend.expectOne(isMark).flush(answer);
        await marking;
        expect(store.proposal()?.id).toBe(left);
      });

      it('is not undone by a mark that was sent before its event', async () => {
        await openWith([message('r1', 1)]);
        const first = store.markRead();
        const before = backend.expectOne(isMark);
        proposed(offer());
        before.flush(offering(null));
        await first;
        expect(store.proposal()?.id).toBe('p1');

        socket.receive(event('message.completed', { message: message('r2', 2) }));
        const second = store.markRead();
        const whileWaiting = backend.expectOne(isMark);
        closed('p1');
        whileWaiting.flush(offering(offer()));
        await second;
        expect(store.proposal()).toBeNull();
      });
    });

    describe('after a message changes', () => {
      const VARIANTS = '/api/v1/messages/r1/variants';
      const reply = (overrides: Partial<Message> = {}): Message =>
        message('r1', 2, { variant_count: 2, active_variant_id: 'v2', ...overrides });

      it.each<[string, () => Promise<boolean>, string, object | null]>([
        ['an edit', () => store.edit(reply(), 'Dopo'), 'PATCH /api/v1/messages/r1', reply({ content: 'Dopo' })],
        ['a deletion', () => store.remove(reply()), 'DELETE /api/v1/messages/r1', null],
        [
          'a new version',
          () => store.regenerate(reply()),
          'POST /api/v1/messages/r1/regenerate',
          { message: reply({ status: 'queued', content: '', variant_count: 3 }), variant_id: 'v3', job: {} },
        ],
        [
          'an earlier version',
          () => store.stepAlternative(-1),
          'POST /api/v1/messages/r1/variants/v1/activate',
          reply({ active_variant_id: 'v1' }),
        ],
      ])('is read again after %s, and goes when the server has closed it', async (_change, change, request, answer) => {
        const versions = ['v1', 'v2'].map(
          (id, index): Variant => ({
            id,
            message_id: 'r1',
            variant_no: index + 1,
            content: `Versione ${id}`,
            source: 'generated',
            status: 'complete',
            created_at: '2026-12-26T10:00:00.000Z',
          }),
        );
        await openWith([message('u1', 1, { author: 'user' }), reply()], null, offering(offer()));
        backend.expectOne(VARIANTS).flush({ items: versions });
        await vi.advanceTimersByTimeAsync(0);

        const done = change();
        backend.expectOne(({ method, url }) => `${method} ${url}` === request).flush(answer);
        expect(await done).toBe(true);
        backend.expectOne(isChat).flush(offering(null));
        for (const read of backend.match(VARIANTS)) {
          read.flush({ items: versions });
        }
        await vi.advanceTimersByTimeAsync(0);
        expect(store.proposal()).toBeNull();
      });

      it('stays when it cannot be read again, and is not read after a change that was refused', async () => {
        await openWith([message('u1', 1, { author: 'user' })], null, offering(offer()));
        const isDelete = (request: { method: string }): boolean => request.method === 'DELETE';
        const refused = store.remove(message('u1', 1));
        backend.expectOne(isDelete).flush({ code: 'CONFLICT' }, conflict);
        expect(await refused).toBe(false);
        backend.expectNone(isChat);

        const removed = store.remove(message('u1', 1));
        backend.expectOne(isDelete).flush(null);
        expect(await removed).toBe(true);
        backend.expectOne(isChat).flush({ code: 'NETWORK' }, down);
        await vi.advanceTimersByTimeAsync(0);
        expect(store.proposal()?.id).toBe('p1');
      });
    });

    it.each<[string, (photo: Message) => Promise<void>]>([
      [
        'the answer of a send',
        async (photo) => {
          const sending = store.send('Sì, mandamela');
          backend.expectOne(isSend).flush({ ...sent, message: message('u1', 2, { author: 'user' }), reply: photo });
          await sending;
        },
      ],
      [
        'an event',
        (photo) => {
          socket.receive(event('message.updated', { message: photo }));
          return Promise.resolve();
        },
      ],
    ])('is read again, once, when a new photo comes with %s', async (_origin, arrive) => {
      await openWith([message('r1', 1)], null, offering(offer()));
      await arrive(drawing);
      backend.expectOne(isChat).flush(offering(null));
      await vi.advanceTimersByTimeAsync(0);
      expect(ids()).toContain('i1');
      expect(store.proposal()).toBeNull();
      // Neither another photo with no card on screen, nor the same photo once it is drawn, reads the chat.
      socket.receive(event('message.updated', { message: { ...drawing, id: 'i2', seq: 4 } }));
      proposed(offer({ id: 'p2' }));
      socket.receive(event('message.completed', { message: { ...drawing, kind: 'mixed', status: 'complete' } }));
      backend.expectNone(isChat);
      expect(store.proposal()?.id).toBe('p2');
    });

    it('is not read again for a new message without a photo, nor while its answer is on its way', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      socket.receive(event('message.updated', { message: message('r2', 2) }));
      const answered = store.answerProposal(true);
      socket.receive(event('message.updated', { message: drawing }));
      backend.expectOne(isAnswer('accept')).flush(sent);
      expect(await answered).toBe(true);
      backend.expectNone(isChat);
      expect(store.proposal()).toBeNull();
    });

    it('puts the photo that waits into the list with a yes, sent once', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      const answered = store.answerProposal(true);
      expect(store.answering()).toBe(true);
      expect(await store.answerProposal(true)).toBe(false);
      expect(await store.answerProposal(false)).toBe(false);
      const request = backend.expectOne(isAnswer('accept'));
      expect(request.request.body).toEqual({});
      request.flush(sent);
      expect(await answered).toBe(true);
      expect(ids()).toEqual(['r1', 'i1']);
      expect([store.proposal(), store.answering(), store.actionError()]).toEqual([null, false, null]);
    });

    it('goes with a no, also when its event comes before the answer', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      const answered = store.answerProposal(false);
      closed('p1');
      expect(store.proposal()).toBeNull();
      const request = backend.expectOne(isAnswer('reject'));
      expect(request.request.body).toEqual({});
      request.flush(offer({ status: 'rejected' }));
      expect(await answered).toBe(true);
      expect(ids()).toEqual(['r1']);
      expect([store.proposal(), store.answering()]).toEqual([null, false]);
      // Nothing is left to answer.
      expect(await store.answerProposal(true)).toBe(false);
    });

    it('stays with a full queue, says why, and can be accepted again', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      const refused = store.answerProposal(true);
      const detail = 'Troppe richieste in coda: riprova tra poco.';
      backend.expectOne(isAnswer('accept')).flush({ code: 'CONFLICT', detail }, conflict);
      await vi.advanceTimersByTimeAsync(0);
      // The buttons wait until it is known whether the offer is still there.
      expect(store.answering()).toBe(true);
      backend.expectOne(isChat).flush(offering(offer()));
      expect(await refused).toBe(false);
      expect(store.actionError()?.detail).toBe(detail);
      expect([store.proposal()?.id, store.answering()]).toEqual(['p1', false]);

      const accepted = store.answerProposal(true);
      expect(store.actionError()).toBeNull();
      backend.expectOne(isAnswer('accept')).flush(sent);
      expect(await accepted).toBe(true);
      expect(store.proposal()).toBeNull();
    });

    it('goes with the reason when it has expired', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      const refused = store.answerProposal(true);
      backend.expectOne(isAnswer('accept')).flush({ code: 'CONFLICT', detail: 'La proposta è scaduta.' }, conflict);
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isChat).flush(offering(null));
      expect(await refused).toBe(false);
      expect(store.actionError()?.detail).toBe('La proposta è scaduta.');
      expect([store.proposal(), store.answering()]).toEqual([null, false]);
    });

    it('stays, ready for another answer, while the server cannot be reached', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      const refused = store.answerProposal(false);
      backend.expectOne(isAnswer('reject')).flush({ code: 'NETWORK' }, down);
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isChat).flush({ code: 'NETWORK' }, down);
      expect(await refused).toBe(false);
      expect([store.proposal()?.id, store.answering()]).toEqual(['p1', false]);
    });

    it('is not touched by the answer of another chat that was left meanwhile', async () => {
      await openWith([message('r1', 1)], null, offering(offer()));
      const answered = store.answerProposal(true);
      const request = backend.expectOne(isAnswer('accept'));
      const other = store.open('c2');
      expect([store.proposal(), store.answering()]).toEqual([null, false]);
      const second = offer({ id: 'p2', conversation_id: 'c2' });
      backend.expectOne('/api/v1/conversations/c2').flush({ ...offering(second), id: 'c2' });
      backend.expectOne((r) => r.url === '/api/v1/conversations/c2/messages').flush(page([]));
      await other;
      request.flush(sent);
      expect(await answered).toBe(true);
      expect(store.proposal()?.id).toBe('p2');
      expect(ids()).toEqual([]);
    });
  });

  describe('chat actions of the header', () => {
    const isPatch = (request: { method: string; url: string }): boolean =>
      request.method === 'PATCH' && request.url === '/api/v1/conversations/c1';
    const isList = (request: { method: string; url: string }): boolean =>
      request.method === 'GET' && request.url === '/api/v1/conversations';
    const isProactive = (request: { url: string }): boolean => request.url === '/api/v1/conversations/c1/proactive';
    const rules: ProactiveSettings = {
      enabled: false,
      min_interval_minutes: 360,
      max_per_day: 2,
      max_unanswered: 2,
      windows: [{ from: '08:30', to: '22:30' }],
      inactivity_hours: 24,
      kinds: ['scheduled_message', 'inactivity_check', 'follow_up', 'contextual_initiative'],
      missed_policy: 'skip',
    };

    it('pins and archives the open chat through the list and keeps its own copy in step', async () => {
      await openWith([message('m1', 1)]);

      const pinning = store.togglePin();
      const pin = backend.expectOne(isPatch);
      expect(pin.request.body).toEqual({ pinned: true });
      pin.flush({ ...chat, pinned: true });
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isList).flush({ items: [] });
      expect(await pinning).toBe(true);
      expect(store.conversation()?.pinned).toBe(true);

      const archiving = store.toggleArchive();
      const archive = backend.expectOne(isPatch);
      expect(archive.request.body).toEqual({ archived: true });
      archive.flush({ ...chat, status: 'archived' });
      await vi.advanceTimersByTimeAsync(0);
      backend.expectOne(isList).flush({ items: [] });
      expect(await archiving).toBe(true);
      expect(store.conversation()?.status).toBe('archived');
    });

    it("switches the chat's debug mode, keeps the answer, and reports a refusal", async () => {
      await openWith([message('m1', 1)]);
      expect(store.conversation()?.debug_mode).toBe(false);

      const turning = store.setDebugMode(true);
      const patch = backend.expectOne(isPatch);
      expect(patch.request.body).toEqual({ debug_mode: true });
      patch.flush({ ...chat, debug_mode: true });
      expect(await turning).toBe(true);
      expect(store.conversation()?.debug_mode).toBe(true);

      const refused = store.setDebugMode(false);
      backend.expectOne(isPatch).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
      expect(await refused).toBe(false);
      expect(store.actionError()?.code).toBe('NOT_FOUND');
      expect(store.conversation()?.debug_mode).toBe(true);
    });

    it("switches the chat's shared memory, keeps the answer, and reports a refusal", async () => {
      await openWith([message('m1', 1)]);
      expect(store.conversation()?.shares_memory).toBe(false);

      const turning = store.setSharesMemory(true);
      const patch = backend.expectOne(isPatch);
      expect(patch.request.body).toEqual({ shares_memory: true });
      patch.flush({ ...chat, shares_memory: true });
      expect(await turning).toBe(true);
      expect(store.conversation()?.shares_memory).toBe(true);

      const refused = store.setSharesMemory(false);
      backend.expectOne(isPatch).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
      expect(await refused).toBe(false);
      expect(store.actionError()?.code).toBe('NOT_FOUND');
      expect(store.conversation()?.shares_memory).toBe(true);
    });

    it('sets the language of the chat, keeps the answer, and reports a refusal (ADR 0099)', async () => {
      await openWith([message('m1', 1)]);
      const setting = store.setLanguage('en');
      const patch = backend.expectOne(isPatch);
      expect(patch.request.body).toEqual({ language: 'en' });
      patch.flush({ ...chat, language: 'en', effective_language: 'en' });
      expect(await setting).toBe(true);
      expect(store.conversation()?.effective_language).toBe('en');

      const refused = store.setLanguage('it');
      backend.expectOne(isPatch).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
      expect(await refused).toBe(false);
      expect(store.actionError()?.code).toBe('NOT_FOUND');
      expect(store.conversation()?.effective_language).toBe('en');
    });

    it('reads the proactive settings, changes them, and keeps the switch of the chat in step (ADR 0086)', async () => {
      await openWith([message('m1', 1)]);
      expect(store.proactive()).toBeNull();
      const reading = store.loadProactive();
      backend.expectOne(isProactive).flush(rules);
      await reading;
      expect(store.proactive()).toEqual(rules);

      const turning = store.changeProactive({ enabled: true });
      const patch = backend.expectOne(isProactive);
      expect(patch.request.method).toBe('PATCH');
      expect(patch.request.body).toEqual({ enabled: true });
      patch.flush({ ...rules, enabled: true });
      await turning;
      expect(store.proactive()?.enabled).toBe(true);
      expect(store.conversation()?.proactive_enabled).toBe(true);

      const stopping = store.stopProactive();
      const stop = backend.expectOne(isProactive);
      expect(stop.request.body).toEqual({ enabled: false });
      stop.flush(rules);
      expect(await stopping).toBe(true);
      expect(store.proactive()?.enabled).toBe(false);
      expect(store.conversation()?.proactive_enabled).toBe(false);
    });

    it('leaves the refusal of a proactive change to its caller, and reports a refused stop in actionError', async () => {
      await openWith([message('m1', 1)]);
      const changing = store.changeProactive({ max_per_day: 2 });
      backend.expectOne(isProactive).flush({ code: 'VALIDATION_ERROR' }, { status: 422, statusText: 'Unprocessable' });
      await expect(changing).rejects.toMatchObject({ code: 'VALIDATION_ERROR' });
      expect(store.actionError()).toBeNull();

      const stopping = store.stopProactive();
      backend.expectOne(isProactive).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
      expect(await stopping).toBe(false);
      expect(store.actionError()?.code).toBe('INTERNAL');
      expect(store.proactive()).toBeNull();
    });

    it('drops a proactive read that a change or another chat overtook, and its failure too', async () => {
      await openWith([message('m1', 1)]);
      const reading = store.loadProactive();
      const read = backend.expectOne(isProactive);
      const turning = store.changeProactive({ enabled: true });
      backend.expectOne(isProactive).flush({ ...rules, enabled: true });
      await turning;
      read.flush(rules);
      await reading;
      expect(store.proactive()?.enabled).toBe(true);

      const late = store.loadProactive();
      const failing = store.loadProactive();
      const [first, second] = backend.match(isProactive);
      const opened = store.open('c2');
      backend.expectOne('/api/v1/conversations/c2').flush({ ...chat, id: 'c2' });
      backend.expectOne((request) => request.url === '/api/v1/conversations/c2/messages').flush(page([]));
      first?.flush({ ...rules, enabled: true });
      second?.flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Server Error' });
      await Promise.all([late, failing, opened]);
      expect(store.conversation()?.id).toBe('c2');
      expect(store.proactive()).toBeNull();
    });

    it('reports the refusal of the list and leaves the chat as it was', async () => {
      await openWith([message('m1', 1)]);
      const pinning = store.togglePin();
      backend.expectOne(isPatch).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
      expect(await pinning).toBe(false);
      expect(store.actionError()?.code).toBe('NOT_FOUND');
      expect(store.conversation()?.pinned).toBe(false);
    });
  });
});
