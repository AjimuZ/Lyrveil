// The search of a whole chat (T-MSG-14): when it asks the server, which match is the current one, how the steps wrap,
// what happens to the reader's place when the chat changes, and a search that is late or fails. The conversation is a
// fake with the three signals the store reads.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { WritableSignal, signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { ApiError } from '../../core/api/api-error';
import { provideApi } from '../../core/api/providers';
import { Conversation } from '../chats/chats.model';
import { ChatFindStore, FIND_DELAY_MS } from './chat-find-store';
import { ConversationStore } from './conversation-store';
import { Message } from './conversation.model';

const chat = { id: 'c1' } as Conversation;
const isSearch = (request: { url: string }): boolean => request.url === '/api/v1/conversations/c1/search';

describe('ChatFindStore', () => {
  let find: ChatFindStore;
  let backend: HttpTestingController;
  let conversation: WritableSignal<Conversation | null>;
  let messages: WritableSignal<readonly Message[]>;
  let error: WritableSignal<ApiError | null>;

  beforeEach(() => {
    vi.useFakeTimers();
    conversation = signal<Conversation | null>(chat);
    messages = signal<readonly Message[]>([]);
    error = signal<ApiError | null>(null);
    TestBed.configureTestingModule({
      providers: [
        ChatFindStore,
        provideApi(),
        provideHttpClientTesting(),
        { provide: ConversationStore, useValue: { conversation, messages, error } },
      ],
    });
    find = TestBed.inject(ChatFindStore);
    backend = TestBed.inject(HttpTestingController);
    TestBed.tick();
  });

  afterEach(() => {
    vi.useRealTimers();
    backend.verify();
  });

  /** Lets the typing rest, and returns the search that this sends. */
  async function sent(): Promise<TestRequest> {
    await vi.advanceTimersByTimeAsync(FIND_DELAY_MS);
    return backend.expectOne(isSearch);
  }

  async function answer(request: TestRequest, seqs: readonly number[]): Promise<void> {
    request.flush({ seqs });
    await vi.advanceTimersByTimeAsync(0);
  }

  async function search(text: string, seqs: readonly number[]): Promise<void> {
    find.type(text);
    await answer(await sent(), seqs);
  }

  /** A message was sent, finished, edited or deleted: the list is a new one. */
  function changeChat(): void {
    messages.set([]);
    TestBed.tick();
  }

  it('asks the server once typing rests, without the blanks around the text, and never for a blank one', async () => {
    find.type('m');
    await vi.advanceTimersByTimeAsync(FIND_DELAY_MS - 1);
    find.type(' mare ');
    expect(find.searching()).toBe(true);
    await vi.advanceTimersByTimeAsync(FIND_DELAY_MS - 1);
    backend.expectNone(isSearch);
    await vi.advanceTimersByTimeAsync(1);
    const request = backend.expectOne(isSearch);
    expect(request.request.params.get('q')).toBe('mare');
    await answer(request, []);
    expect(find.searching()).toBe(false);
    expect(find.position()).toBe(0);
    expect(find.current()).toBeNull();

    find.type('   ');
    await vi.advanceTimersByTimeAsync(FIND_DELAY_MS);
    backend.expectNone(isSearch);
    expect(find.searching()).toBe(false);
  });

  it('starts at the newest match and wraps around the ends', async () => {
    await search('mare', [3, 8, 20]);
    expect([find.position(), find.current()]).toEqual([3, 20]);
    expect(find.matchSet().has(8)).toBe(true);
    find.step(1);
    expect([find.position(), find.current()]).toEqual([1, 3]);
    find.step(-1);
    find.step(-1);
    expect([find.position(), find.current()]).toEqual([2, 8]);
    expect(find.steps()).toBe(3);
  });

  it('counts a step onto the only match, so the screen can go back to it', async () => {
    await search('mare', [5]);
    find.step(1);
    expect(find.current()).toBe(5);
    expect(find.steps()).toBe(1);
  });

  it('forgets the matches of a text as soon as it changes, and drops an answer that comes late', async () => {
    await search('ma', [1, 2]);
    find.type('mar');
    expect(find.matches()).toEqual([]);
    const late = await sent();
    find.type('mare');
    const last = await sent();
    await answer(late, [1, 2, 3]);
    expect(find.matches()).toEqual([]);
    expect(find.searching()).toBe(true);
    await answer(last, [2]);
    expect(find.matches()).toEqual([2]);
  });

  it('searches again when the chat changes and keeps the reader on the same message', async () => {
    await search('mare', [3, 8]);
    changeChat();
    const request = await sent();
    // The old matches stay while the new answer is on its way.
    expect(find.matches()).toEqual([3, 8]);
    expect(find.searching()).toBe(false);
    // The reader was at the newest match: one that comes later is counted and does not take its place.
    await answer(request, [3, 8, 12]);
    expect([find.position(), find.current()]).toEqual([2, 8]);
  });

  it('is not held back by a chat whose messages keep changing', async () => {
    find.type('mare');
    await vi.advanceTimersByTimeAsync(FIND_DELAY_MS - 1);
    changeChat();
    await vi.advanceTimersByTimeAsync(1);
    await answer(backend.expectOne(isSearch), [6]);
    expect(find.current()).toBe(6);
  });

  it('moves to the match before the current one when that message no longer matches', async () => {
    await search('mare', [3, 8, 12]);
    find.step(-1);
    changeChat();
    await answer(await sent(), [3, 12]);
    expect([find.position(), find.current()]).toEqual([1, 3]);
    changeChat();
    await answer(await sent(), [12]);
    expect([find.position(), find.current()]).toEqual([1, 12]);
  });

  it('says when a search failed, and a step searches again at once', async () => {
    find.type('mare');
    (await sent()).flush({ code: 'INTERNAL' }, { status: 500, statusText: 'Internal Server Error' });
    await vi.advanceTimersByTimeAsync(0);
    expect(find.failed()).toBe(true);
    expect(find.searching()).toBe(false);

    find.step(1);
    expect(find.failed()).toBe(false);
    expect(find.searching()).toBe(true);
    await answer(backend.expectOne(isSearch), [4]);
    expect(find.current()).toBe(4);
  });

  it('forgets everything when the bar closes, also the answer on its way', async () => {
    find.show();
    expect(find.open()).toBe(true);
    find.type('mare');
    const request = await sent();
    find.close();
    expect(find.open()).toBe(false);
    expect(find.query()).toBe('');
    await answer(request, [1]);
    expect(find.matches()).toEqual([]);
    expect(find.current()).toBeNull();
  });

  it('waits for a chat that is still opening, and fails with one that cannot be opened', async () => {
    conversation.set(null);
    TestBed.tick();
    find.type('mare');
    await vi.advanceTimersByTimeAsync(FIND_DELAY_MS);
    backend.expectNone(isSearch);
    expect(find.searching()).toBe(true);

    error.set(new ApiError('NETWORK', 0));
    expect(find.failed()).toBe(true);
    expect(find.searching()).toBe(false);

    error.set(null);
    conversation.set(chat);
    TestBed.tick();
    await answer(await sent(), [9]);
    expect(find.current()).toBe(9);
  });
});
