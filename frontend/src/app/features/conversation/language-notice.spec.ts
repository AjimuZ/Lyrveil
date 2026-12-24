// The language notice (T-CON-15, ADR 0099): it shows only while the user writes in another language than the chat's,
// changes the chat only when the user accepts, and stays away once dismissed for that chat.
import { HttpTestingController, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../core/realtime/events-socket';
import { Conversation } from '../chats/chats.model';
import { ConversationStore } from './conversation-store';
import { LanguageNotice, languageName } from './language-notice';

const CHAT = '/api/v1/conversations/c1';
const KEY = 'lyrveil.language-notice.c1';

const chat: Conversation = {
  id: 'c1',
  character_id: 'ch1',
  character_name: 'Alba',
  title: 'Alba',
  language: null,
  effective_language: 'en',
  status: 'active',
  pinned: false,
  pinned_at: null,
  shares_memory: false,
  debug_mode: false,
  unread_count: 0,
  last_message_at: null,
  created_at: '2026-12-01T10:00:00.000Z',
  updated_at: '2026-12-01T10:00:00.000Z',
  written_language: 'it',
};

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

describe('LanguageNotice', () => {
  let backend: HttpTestingController;
  let store: ConversationStore;
  let fixture: ComponentFixture<LanguageNotice>;
  let closed = 0;

  const notice = (): Element | null => (fixture.nativeElement as HTMLElement).querySelector('.notice');
  const button = (label: string): HTMLButtonElement => {
    const buttons = Array.from((fixture.nativeElement as HTMLElement).querySelectorAll('button'));
    const found = buttons.find((item) => item.textContent?.trim() === label);
    if (found === undefined) {
      throw new Error(`no button ${label}`);
    }
    return found;
  };

  async function settle(): Promise<void> {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
  }

  async function show(conversation: Conversation): Promise<void> {
    const opened = store.open('c1');
    backend.expectOne(CHAT).flush(conversation);
    backend.expectOne((request) => request.url === `${CHAT}/messages`).flush({ items: [], next_before_seq: null });
    await opened;
    fixture = TestBed.createComponent(LanguageNotice);
    closed = 0;
    fixture.componentInstance.closed.subscribe(() => (closed += 1));
    fixture.detectChanges();
    await settle();
  }

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        ConversationStore,
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    store = TestBed.inject(ConversationStore);
  });

  afterEach(() => {
    backend.verify();
    localStorage.clear();
  });

  it('says which language the user writes and sets it only when the user accepts', async () => {
    await show(chat);
    expect(notice()?.textContent).toContain('Scrivi in italiano, ma questa chat è impostata in inglese.');
    backend.expectNone(CHAT);

    button('Imposta italiano').click();
    const patch = backend.expectOne(CHAT);
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ language: 'it' });
    patch.flush({ ...chat, language: 'it', effective_language: 'it' });
    await settle();
    expect(notice()).toBeNull();
    expect(closed).toBe(1);
  });

  it('stays when the server refuses the change', async () => {
    await show(chat);
    button('Imposta italiano').click();
    backend.expectOne(CHAT).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
    await settle();
    expect(notice()).not.toBeNull();
    expect(button('Imposta italiano').disabled).toBe(false);
    expect(store.actionError()?.code).toBe('NOT_FOUND');
    expect(closed).toBe(0);
  });

  it('goes away for this chat once dismissed, without a request', async () => {
    await show(chat);
    button('Lascia così').click();
    await settle();
    expect(notice()).toBeNull();
    expect(closed).toBe(1);
    expect(localStorage.getItem(KEY)).toBe('it');

    // The next visit remembers it, and another language is another notice.
    await show(chat);
    expect(notice()).toBeNull();
    await show({ ...chat, written_language: 'fr' });
    expect(notice()?.textContent).toContain('Scrivi in francese');
  });

  it('shows nothing while the languages agree or the messages do not tell', async () => {
    await show({ ...chat, effective_language: 'it-IT' });
    expect(notice()).toBeNull();
    await show({ ...chat, written_language: null });
    expect(notice()).toBeNull();
  });

  it('names a language, and falls back to its code', () => {
    expect(languageName('it', 'it-IT')).toBe('italiano');
    expect(languageName('it', 'en-US')).toBe('Italian');
    expect(languageName('not a code', 'it-IT')).toBe('not a code');
  });
});
