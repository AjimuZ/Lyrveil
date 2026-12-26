import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, EVENTS_SOCKET_URL, SocketLike } from '../../core/realtime/events-socket';
import { Conversation } from './chats.model';
import { UNREAD_DELAY_MS, UnreadTotal } from './unread-total';

function chat(id: string, unread: number): Conversation {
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
    unread_count: unread,
    last_message_at: null,
    created_at: '2026-12-15T10:00:00.000Z',
    updated_at: '2026-12-15T10:00:00.000Z',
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
const event = (type: string, data: object) => ({ v: 1, id: ++nextEventId, type, ts: '2026-12-15T10:00:00Z', data });

describe('UnreadTotal', () => {
  let total: UnreadTotal;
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
    total = TestBed.inject(UnreadTotal);
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => {
    total.stop();
    vi.useRealTimers();
    sessionStorage.clear();
    backend.verify();
  });

  it('sums the unread replies of the active chats, whatever world filters the list (T-MSG-24)', async () => {
    sessionStorage.setItem('lyrveil.chat-world', '{"id":"w1","name":"Aldara"}');
    expect([total.total(), total.lastRead()]).toEqual([0, null]);
    const asked = Date.now();
    total.start();
    const request = backend.expectOne(isList);
    // The default status of the API is the active chats; the total asks for nothing else.
    expect(request.request.params.keys()).toEqual([]);
    await vi.advanceTimersByTimeAsync(80);
    request.flush({ items: [chat('a', 2), chat('b', 0), chat('c', 1)] });
    await vi.advanceTimersByTimeAsync(0);
    expect(total.total()).toBe(3);
    // The time is the one of the question: a message that came while the answer was on its way is later (T-SND-03).
    expect(total.lastRead()).toEqual({ at: asked, chats: [chat('a', 2), chat('b', 0), chat('c', 1)] });
  });

  it('reads again once per burst of unread events and after a resync, and stops after stop', async () => {
    total.start();
    backend.expectOne(isList).flush({ items: [chat('a', 0)] });
    const socket = sockets[0] as FakeSocket;
    socket.open();

    socket.receive(event('message.created', { message: {} }));
    socket.receive(event('typing.started', { conversation_id: 'a' }));
    socket.receive(event('message.completed', { message: {} }));
    await vi.advanceTimersByTimeAsync(UNREAD_DELAY_MS - 1);
    backend.expectNone(isList);
    await vi.advanceTimersByTimeAsync(1);
    backend.expectOne(isList).flush({ items: [chat('a', 1)] });
    await vi.advanceTimersByTimeAsync(0);
    expect(total.total()).toBe(1);

    total.stop();
    socket.receive(event('message.created', { message: {} }));
    await vi.advanceTimersByTimeAsync(UNREAD_DELAY_MS * 2);
    backend.expectNone(isList);
    expect(total.total()).toBe(1);
  });

  it('reads again after a change reported by a view, but only while it follows', async () => {
    total.changed();
    await vi.advanceTimersByTimeAsync(UNREAD_DELAY_MS);
    backend.expectNone(isList);

    total.start();
    backend.expectOne(isList).flush({ items: [chat('a', 2)] });
    total.changed();
    total.changed();
    await vi.advanceTimersByTimeAsync(UNREAD_DELAY_MS);
    backend.expectOne(isList).flush({ items: [chat('a', 0)] });
    await vi.advanceTimersByTimeAsync(0);
    expect(total.total()).toBe(0);
  });

  it('keeps the last total when a read fails, and drops a read that a newer one overtook', async () => {
    total.start();
    backend.expectOne(isList).flush({ items: [chat('a', 4)] });
    await vi.advanceTimersByTimeAsync(0);

    const failing = total.refresh();
    backend.expectOne(isList).flush({ detail: 'down' }, { status: 503, statusText: 'Service Unavailable' });
    await failing;
    expect(total.total()).toBe(4);

    const older = total.refresh();
    const newer = total.refresh();
    const [first, second] = backend.match(isList);
    second?.flush({ items: [chat('a', 1)] });
    first?.flush({ items: [chat('a', 9)] });
    await Promise.all([older, newer]);
    expect(total.total()).toBe(1);
  });
});
