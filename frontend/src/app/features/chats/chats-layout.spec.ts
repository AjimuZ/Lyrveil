// The chats layout: the list's heading level and the open row follow the URL, and nothing opens a chat by itself.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { Component } from '@angular/core';
import { TestBed } from '@angular/core/testing';
import { provideRouter, withComponentInputBinding } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../core/realtime/events-socket';
import { ChatsLayout } from './chats-layout';
import { Conversation } from './chats.model';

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
  let harness: RouterTestingHarness;
  let backend: HttpTestingController;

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
    // The store sets its rows once the answer's promise settles, in a later task than the flush.
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
  });

  afterEach(() => {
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

  it('keeps the list while chats open and close, so it does not load again', async () => {
    const list = root().querySelector('lyr-chat-list-screen');
    await harness.navigateByUrl('/chats/a');
    await harness.navigateByUrl('/chats');
    expect(root().querySelector('lyr-chat-list-screen')).toBe(list);
    backend.expectNone((request) => request.url === '/api/v1/conversations');
  });
});
