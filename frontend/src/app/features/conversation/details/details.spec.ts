// The conversation's details (P13.9): the store's forms, opening and closing per form, the page's history, the reads,
// the three renderings inside the conversation screen (docked, drawer, phone page), and the Chat tab's switches and
// delete.
import { Location } from '@angular/common';
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { Router, provideRouter, withComponentInputBinding } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';

import { provideApi } from '../../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../../core/realtime/events-socket';
import { ChatMember, Conversation } from '../../chats/chats.model';
import { ConversationScreen } from '../conversation-screen';
import { ConversationDetailsStore } from './conversation-details-store';

/** A `matchMedia` that answers the width queries of the breakpoints for a window `width` pixels wide. */
type Listener = (event: { matches: boolean }) => void;

function fakeViewport(width: number) {
  const lists: { query: string; matches: boolean; listeners: Set<Listener> }[] = [];
  const answer = (query: string, at: number): boolean =>
    query.split(',').some((part) => {
      const min = /min-width:\s*([\d.]+)px/.exec(part);
      const max = /max-width:\s*([\d.]+)px/.exec(part);
      return min !== null ? at >= Number(min[1]) : max !== null ? at <= Number(max[1]) : false;
    });
  return {
    matchMedia: (query: string) => {
      const list = { query, matches: answer(query, width), listeners: new Set<Listener>() };
      lists.push(list);
      return {
        get matches() {
          return list.matches;
        },
        addEventListener: (_type: string, listener: Listener) => list.listeners.add(listener),
        removeEventListener: (_type: string, listener: Listener) => list.listeners.delete(listener),
      };
    },
    resize(next: number) {
      for (const list of lists) {
        const matches = answer(list.query, next);
        if (matches !== list.matches) {
          list.matches = matches;
          list.listeners.forEach((listener) => listener({ matches }));
        }
      }
    },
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
  created_at: '2026-12-01T10:00:00.000Z',
  updated_at: '2026-12-01T10:00:00.000Z',
  persona_name: 'Ben',
  persona_note: '',
  scenario_title: 'Serata film',
};

const group: Conversation = {
  ...chat,
  character_name: 'Alba Neri',
  title: 'Alba, Dario',
  members: [
    { character_id: 'ch1', first_name: 'Alba', name: 'Alba Neri', avatar_url: null },
    { character_id: 'ch2', first_name: 'Dario', name: 'Dario Conti', avatar_url: null },
  ],
};

const character = {
  id: 'ch1',
  full_name: 'Alba',
  card: {
    identity: { age: 21, occupation: "studentessa d'arte", narrative_identity: 'Alba è curiosa.', biography: '' },
  },
};

const relationship = {
  written: true,
  description: 'Vi conoscete bene.',
  narrative: '',
  expectations: '',
  boundaries: '',
  emotional_state: 'Felice',
  current_topic: 'Un film',
  open_threads: [],
  goals: ['Guardare un film'],
  narrative_changes: [],
  recent_events: [{ id: 'e1', title: 'Avete parlato del film', occurred_at: new Date().toISOString() }],
  bands: {
    familiarity: 'vi conoscete bene',
    trust: 'si fida di te',
    confidence: 'si apre su cose leggere',
    tension: 'nessuna tensione',
  },
  values: { familiarity: 55, trust: 60, confidence: 30, tension: 5 },
};

const proactive = {
  enabled: false,
  min_interval_minutes: 360,
  max_per_day: 2,
  max_unanswered: 2,
  windows: [{ from: '08:30', to: '22:30' }],
  inactivity_hours: 24,
  kinds: ['scheduled_message', 'inactivity_check', 'follow_up', 'contextual_initiative'],
  missed_policy: 'skip',
};

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

/** The images of the chat; a test sets them before it opens the screen. */
let images: object[] = [];

/** The chat that the backend answers with; a test sets it before it opens the screen. */
let opened: Conversation = chat;

/** What the backend answers for each route the screen and the details read. */
function answer(request: TestRequest): void {
  const url = request.request.url;
  if (url === '/api/v1/conversations/c1') {
    request.flush(opened);
  } else if (url === '/api/v1/conversations/c1/messages') {
    request.flush({ items: [], next_before_seq: null });
  } else if (url === '/api/v1/characters/ch1') {
    request.flush(character);
  } else if (url === '/api/v1/characters/ch2') {
    request.flush({ ...character, id: 'ch2', card: { identity: { ...character.card.identity, age: 34, occupation: 'cuoco' } } });
  } else if (url === '/api/v1/conversations/c1/relationship') {
    request.flush(relationship);
  } else if (url === '/api/v1/conversations/c1/proactive') {
    request.flush(proactive);
  } else if (url.endsWith('/read')) {
    request.flush(opened);
  } else if (url === '/api/v1/images') {
    request.flush({ items: images, next_cursor: null });
  } else {
    request.flush({ items: [], next_cursor: null });
  }
}

const originalMatchMedia = window.matchMedia;
const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };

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

afterEach(() => {
  Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: originalMatchMedia });
  localStorage.clear();
  vi.restoreAllMocks();
  images = [];
  opened = chat;
});

function install(width: number): ReturnType<typeof fakeViewport> {
  const viewport = fakeViewport(width);
  Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: viewport.matchMedia });
  return viewport;
}

const settle = async (): Promise<void> => {
  await new Promise((resolve) => setTimeout(resolve));
  await TestBed.inject(Router).navigated;
};

describe('ConversationDetailsStore', () => {
  let store: ConversationDetailsStore;
  let backend: HttpTestingController;
  let viewport: ReturnType<typeof fakeViewport>;

  function setup(width: number): void {
    viewport = install(width);
    TestBed.configureTestingModule({
      providers: [
        provideRouter([
          { path: 'chats/:id', children: [{ path: '', children: [] }, { path: 'details', children: [] }] },
        ]),
        provideApi(),
        provideHttpClientTesting(),
        ConversationDetailsStore,
      ],
    });
    store = TestBed.inject(ConversationDetailsStore);
    backend = TestBed.inject(HttpTestingController);
    store.follow('c1', 'ch1');
  }

  it('takes its form from the width: docked from 1440 px, a drawer from 640 px, a page below', () => {
    setup(1440);
    expect(store.mode()).toBe('docked');
    viewport.resize(1024);
    expect(store.mode()).toBe('drawer');
    viewport.resize(390);
    expect(store.mode()).toBe('page');
  });

  it('collapses and restores the docked column and remembers the choice', () => {
    setup(1440);
    expect(store.shown()).toBe(true);
    store.toggle();
    expect(store.shown()).toBe(false);
    expect(localStorage.getItem('lyrveil.context-panel')).toBe('collapsed');
    store.toggle();
    expect(store.shown()).toBe(true);
    expect(localStorage.getItem('lyrveil.context-panel')).toBeNull();
  });

  it('opens the drawer on request, closes it, and closes it when the form changes', () => {
    setup(1024);
    expect(store.shown()).toBe(false);
    store.toggle();
    expect(store.drawerOpen()).toBe(true);
    store.close();
    expect(store.shown()).toBe(false);
    store.open('relationship');
    expect(store.section()).toBe('relationship');
    viewport.resize(1440);
    expect(store.drawerOpen()).toBe(false);
  });

  it('goes back in history from a page entered from the chat, so Back never finds the chat twice', async () => {
    setup(390);
    const location = TestBed.inject(Location);
    const back = vi.spyOn(location, 'back');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate');
    store.followUrl('c1', false);
    store.open();
    expect(navigate).toHaveBeenCalledWith(['/chats', 'c1', 'details']);
    store.followUrl('c1', true);
    expect(store.page()).toBe(true);
    expect(store.shown()).toBe(true);

    store.close();
    expect(back).toHaveBeenCalledTimes(1);
    expect(navigate).toHaveBeenCalledTimes(1);
  });

  it('replaces a page loaded directly with the chat', async () => {
    setup(390);
    const back = vi.spyOn(TestBed.inject(Location), 'back');
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate');
    store.followUrl('c1', true);
    store.close();
    expect(back).not.toHaveBeenCalled();
    expect(navigate).toHaveBeenCalledWith(['/chats', 'c1'], { replaceUrl: true });
  });

  it('opens the drawer for the details URL on a wider screen and gives the URL back to the chat', () => {
    setup(1024);
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate');
    store.followUrl('c1', true);
    expect(store.drawerOpen()).toBe(true);
    expect(store.page()).toBe(false);
    expect(navigate).toHaveBeenCalledWith(['/chats', 'c1'], { replaceUrl: true });
  });

  it('opens the drawer when a page left open widens past 640 px', () => {
    setup(390);
    const navigate = vi.spyOn(TestBed.inject(Router), 'navigate');
    store.followUrl('c1', true);
    viewport.resize(800);
    expect(store.drawerOpen()).toBe(true);
    expect(navigate).toHaveBeenCalledWith(['/chats', 'c1'], { replaceUrl: true });
  });

  it('reads every part for the chat and keeps a failure per part', async () => {
    setup(1440);
    const loading = store.load();
    backend.expectOne('/api/v1/characters/ch1').flush(character);
    backend.expectOne((request) => request.url === '/api/v1/characters/ch1/assets').flush({
      items: [{ id: 'a1', is_primary: true, url: '/media/assets/a1/original' }],
    });
    backend.expectOne('/api/v1/conversations/c1/relationship?character_id=ch1').flush(relationship);
    backend.expectOne('/api/v1/conversations/c1/relationship/history?character_id=ch1').flush({ items: [] });
    const memories = backend.expectOne((request) => request.url === '/api/v1/memories');
    expect(memories.request.params.get('conversation_id')).toBe('c1');
    expect(memories.request.params.getAll('status')).toEqual(['active', 'uncertain']);
    memories.flush({ items: [], next_cursor: null });
    backend
      .expectOne((request) => request.url === '/api/v1/images' && request.params.get('conversation_id') === 'c1')
      .flush({ message: 'down' }, { status: 503, statusText: 'Unavailable' });
    await loading;

    expect(store.character().data?.full_name).toBe('Alba');
    expect(store.hero()).toBe('/media/assets/a1/original');
    expect(store.relationship().data?.state.written).toBe(true);
    expect(store.memories().error).toBeNull();
    expect(store.images().error).not.toBeNull();
  });

  it('is about the character of a group that the user chose, until another chat opens (T-GRP-11)', async () => {
    setup(1440);
    const first = store.load();
    store.choose('ch2');
    // The chat tells its characters again whenever it changes, and the choice stays while that one is there.
    store.follow('c1', 'ch1', ['ch1', 'ch2']);
    expect([store.characterId(), store.subject()]).toEqual(['ch2', 'c1:ch2']);
    for (const request of backend.match(() => true)) {
      answer(request);
    }
    await first;
    expect(store.character().data).toBeNull();

    const loading = store.load();
    const asked = backend.match(() => true);
    const about = asked.map((request) => request.request.urlWithParams.replace('/api/v1/', ''));
    expect(about.slice(0, 4)).toEqual([
      'characters/ch2',
      'characters/ch2/assets?kind=avatar',
      'conversations/c1/relationship?character_id=ch2',
      'conversations/c1/relationship/history?character_id=ch2',
    ]);
    expect(about[4]).toContain('memories?character_id=ch2&conversation_id=c1');
    expect(about[5]).toContain('images?conversation_id=c1');
    asked.forEach(answer);
    await loading;
    expect(store.character().data?.id).toBe('ch2');

    store.follow('c2', 'ch3');
    expect(store.characterId()).toBe('ch3');
  });

  it('is about the first character again once the chosen one has left the group (T-GRP-21)', () => {
    setup(1440);
    store.select('memory');
    store.choose('ch2');
    // While the same chat is read again nobody is known to be in it, which says nothing about the choice.
    store.follow('c1', null);
    store.follow('c1', 'ch1', ['ch1', 'ch2', 'ch3']);
    expect(store.characterId()).toBe('ch2');

    store.follow('c1', 'ch1', ['ch1', 'ch3']);
    expect([store.characterId(), store.section()]).toEqual(['ch1', 'memory']);
    expect(store.character().loading).toBe(true);
  });

  it('drops the answers of a chat that is no longer open', async () => {
    setup(1440);
    const loading = store.load();
    store.follow('c2', 'ch2');
    for (const request of backend.match(() => true)) {
      answer(request);
    }
    await loading;
    expect(store.character().data).toBeNull();
    expect(store.character().loading).toBe(true);
  });
});

describe('details in the conversation screen', () => {
  let harness: RouterTestingHarness;
  let backend: HttpTestingController;

  const root = (): HTMLElement => harness.routeNativeElement as HTMLElement;
  const detailsButton = (): HTMLButtonElement | null =>
    root().querySelector<HTMLButtonElement>('lyr-conversation-header button[aria-label="Dettagli"]');

  async function flushAll(): Promise<void> {
    for (let round = 0; round < 4; round++) {
      for (const request of backend.match(() => true)) {
        answer(request);
      }
      await settle();
      await harness.fixture.whenStable();
    }
  }

  async function open(width: number, url: string): Promise<void> {
    install(width);
    TestBed.configureTestingModule({
      providers: [
        provideRouter(
          [
            { path: 'chats', children: [] },
            {
              path: 'chats/:conversationId',
              component: ConversationScreen,
              children: [
                { path: '', children: [] },
                { path: 'details', children: [] },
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
    harness = await RouterTestingHarness.create(url);
    await flushAll();
  }

  it('docks the details beside the chat from 1440 px, named by an h2, with the tabs', async () => {
    await open(1440, '/chats/c1');
    const aside = root().querySelector('aside#context-panel');
    expect(aside?.getAttribute('aria-label')).toBe('Dettagli della conversazione');
    expect(aside?.querySelector('h2')?.textContent?.trim()).toBe('Alba');
    expect(aside?.querySelector('.line')?.textContent?.trim()).toBe("21 anni · studentessa d'arte");
    const tabs = Array.from(aside?.querySelectorAll('[role="tab"]') ?? []).map((tab) => tab.textContent?.trim());
    expect(tabs).toEqual(['Profilo', 'Memoria', 'Relazione', 'Chat']);
    expect(aside?.textContent).toContain('Avete parlato del film');
    expect(aside?.textContent).toContain('Vi conoscete bene');
    expect(root().querySelectorAll('h1')).toHaveLength(1);

    expect(detailsButton()?.getAttribute('aria-expanded')).toBe('true');
    detailsButton()?.click();
    await harness.fixture.whenStable();
    expect(root().querySelector('aside#context-panel')).toBeNull();
    expect(detailsButton()?.getAttribute('aria-expanded')).toBe('false');
  });

  it('shows one character of a group at a time, chosen by name, and no spontaneous messages (T-GRP-11)', async () => {
    opened = group;
    images = [{ id: 'i1', url: '/i1', thumbnail_url: '/t', user_request: '', character_id: 'ch2', created_at: new Date().toISOString() }];
    await open(1440, '/chats/c1');
    const aside = root().querySelector('aside#context-panel') as HTMLElement;
    const link = (text: string): string | null | undefined =>
      Array.from(aside.querySelectorAll('a')).find((item) => item.textContent?.trim() === text)?.getAttribute('href');
    const names = Array.from(aside.querySelectorAll<HTMLButtonElement>('[aria-label="Di chi sono i dettagli"] button'));
    const pressed = (): (string | null)[] => names.map((button) => button.getAttribute('aria-pressed'));
    expect(names.map((button) => button.textContent?.trim())).toEqual(['Alba', 'Dario']);
    expect(pressed()).toEqual(['true', 'false']);
    expect(aside.querySelector('h2')?.textContent?.trim()).toBe('Alba Neri');
    expect(link('Apri il profilo')).toBe('/characters/ch1');

    names[1]?.click();
    await flushAll();
    expect(pressed()).toEqual(['false', 'true']);
    expect(aside.querySelector('h2')?.textContent?.trim()).toBe('Dario Conti');
    expect(aside.querySelector('.line')?.textContent?.trim()).toBe('34 anni · cuoco');
    expect(link('Apri il profilo')).toBe('/characters/ch2');

    // The images are those of the chat, each with who sent it.
    names[0]?.click();
    await flushAll();
    aside.querySelector<HTMLButtonElement>('button.thumb')?.click();
    await harness.fixture.whenStable();
    expect(aside.querySelector('lyr-photo-viewer h2')?.textContent?.trim()).toBe('Dario Conti');
    expect(aside.querySelector('a[aria-label="Apri in Immagini"]')?.getAttribute('href')).toBe('/gallery?character=ch2&image=i1');
    TestBed.inject(Location).back();
    await flushAll();

    Array.from(aside.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
      .find((tab) => tab.textContent?.trim() === 'Chat')
      ?.click();
    await flushAll();
    expect(aside.querySelector('[data-testid="context-persona"]')?.textContent?.trim()).toBe('Ben');
    expect(aside.querySelector('[data-testid="details-proactive"]')).toBeNull();
    expect(aside.querySelectorAll('[data-testid="group-member"]')).toHaveLength(2);
    expect(aside.querySelector('[data-testid="details-answers"]')).not.toBeNull();

    const menu = Array.from(root().querySelectorAll('#conversation-menu a')).map((item) => item.textContent?.trim());
    expect(menu).toEqual(['Profilo di Alba', 'Memoria di Alba', 'Profilo di Dario', 'Memoria di Dario']);
  });

  it('shows who is still there, and their books, once the character on show was removed (T-GRP-21)', async () => {
    const chiara = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null, joined_seq: 0 };
    const [alba, dario] = (group.members ?? []) as [ChatMember, ChatMember];
    opened = { ...group, title: 'Alba, Dario, Chiara', members: [alba, dario, chiara] };
    await open(1440, '/chats/c1');
    const aside = root().querySelector('aside#context-panel') as HTMLElement;
    const press = async (name: string, within: ParentNode = aside): Promise<void> => {
      Array.from(within.querySelectorAll<HTMLButtonElement>('button'))
        .find((button) => (button.getAttribute('aria-label') ?? button.textContent?.trim()) === name)
        ?.click();
      await harness.fixture.whenStable();
    };
    await press('Dario', aside.querySelector('[aria-label="Di chi sono i dettagli"]') as Element);
    await press('Chat');
    await flushAll();
    expect(aside.querySelector('h2')?.textContent?.trim()).toBe('Dario Conti');

    await press('Rimuovi Dario dal gruppo');
    await press('Rimuovi', aside.querySelector('lyr-details-members dialog[open]') as Element);
    opened = { ...group, title: 'Alba, Chiara', members: [alba, chiara], past_members: [{ ...dario, left_seq: 1 }] };
    backend.expectOne((request) => request.method === 'DELETE').flush(opened);
    await settle();
    await harness.fixture.whenStable();
    const asked = backend.match(() => true).map((request) => {
      answer(request);
      return request.request.url;
    });
    expect(asked).toContain('/api/v1/characters/ch1');
    expect(asked).toContain('/api/v1/conversations/c1/lore');
    await flushAll();
    expect(aside.querySelector('h2')?.textContent?.trim()).toBe('Alba Neri');
    expect(aside.querySelector('[data-testid="group-removed"]')?.textContent).toContain('Hai rimosso Dario');
  });

  it('is where the menu of a larger group leads, with the focus on one of its characters (T-GRP-21)', async () => {
    const chiara = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null };
    opened = { ...group, title: 'Alba, Dario, Chiara', members: [...(group.members ?? []), chiara] };
    await open(1440, '/chats/c1');
    detailsButton()?.click();
    await flushAll();
    expect(root().querySelector('aside#context-panel')).toBeNull();

    expect(root().querySelectorAll('#conversation-menu a')).toHaveLength(0);
    Array.from(root().querySelectorAll<HTMLButtonElement>('#conversation-menu button'))
      .find((item) => item.textContent?.trim() === 'Personaggi del gruppo')
      ?.click();
    await flushAll();
    const people = root().querySelector('aside#context-panel [aria-label="Di chi sono i dettagli"]');
    const names = Array.from(people?.querySelectorAll('button') ?? []);
    expect(names.map((button) => button.textContent?.trim())).toEqual(['Alba', 'Dario', 'Chiara']);
    expect(document.activeElement).toBe(names[0]);
  });

  it('opens an image of the Profilo tab full screen, with a link to it in the gallery (T-IMG-20)', async () => {
    images = [{ id: 'i1', url: '/media/images/i1/original', thumbnail_url: '/t', user_request: 'al mare', created_at: new Date().toISOString() }];
    await open(1440, '/chats/c1');
    const card = root().querySelector('lyr-details-overview') as HTMLElement;
    expect(card.querySelector('a[target="_blank"]')).toBeNull();
    card.querySelector<HTMLButtonElement>('button.thumb')?.click();
    await harness.fixture.whenStable();

    const viewer = card.querySelector('lyr-photo-viewer dialog') as HTMLDialogElement;
    expect(viewer.open).toBe(true);
    expect(viewer.querySelector('h2')?.textContent?.trim()).toBe('Alba');
    expect(viewer.querySelector('img.original')?.getAttribute('src')).toBe('/media/images/i1/original');
    expect(viewer.querySelector('a[aria-label="Apri in Immagini"]')?.getAttribute('href')).toBe('/gallery?character=ch1&image=i1');
    TestBed.inject(Location).back();
    await flushAll();
    expect(viewer.open).toBe(false);
    expect(root().querySelector('aside#context-panel')).not.toBeNull();
  });

  it('opens the drawer from Dettagli, shows the chat setup in its Chat tab, and closes', async () => {
    await open(1024, '/chats/c1');
    const dialog = root().querySelector('ob-dialog[data-variant="drawer"] dialog') as HTMLDialogElement;
    expect(dialog.open).toBe(false);
    expect(root().querySelector('aside')).toBeNull();

    detailsButton()?.click();
    await flushAll();
    expect(dialog.open).toBe(true);
    expect(detailsButton()?.getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement?.getAttribute('aria-label')).toBe('Chiudi i dettagli');

    const chatTab = Array.from(dialog.querySelectorAll<HTMLButtonElement>('[role="tab"]')).find(
      (tab) => tab.textContent?.trim() === 'Chat',
    );
    chatTab?.click();
    await flushAll();
    expect(dialog.querySelector('[data-testid="context-persona"]')?.textContent?.trim()).toBe('Ben');
    expect(dialog.textContent).toContain('Serata film');
    expect(dialog.querySelector('[data-testid="details-proactive"]')?.textContent).toContain('Messaggi spontanei');
    expect(dialog.querySelector('lyr-details-members, lyr-details-answers')).toBeNull();

    dialog.querySelector<HTMLButtonElement>('button[aria-label="Chiudi i dettagli"]')?.click();
    await harness.fixture.whenStable();
    expect(dialog.open).toBe(false);
    expect(detailsButton()?.getAttribute('aria-expanded')).toBe('false');
  });

  it('switches debug mode from the Chat tab and deletes the chat there after one confirmation', async () => {
    await open(1440, '/chats/c1');
    const aside = root().querySelector('aside#context-panel') as HTMLElement;
    Array.from(aside.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
      .find((tab) => tab.textContent?.trim() === 'Chat')
      ?.click();
    await flushAll();

    const debug = aside.querySelector<HTMLInputElement>('input[aria-labelledby="dtl-debug"]') as HTMLInputElement;
    expect(debug.getAttribute('role')).toBe('switch');
    expect(aside.querySelector('#dtl-debug')?.textContent?.trim()).toBe('Modalità debug');
    expect(aside.querySelector(`#${debug.getAttribute('aria-describedby') ?? 'none'}`)?.textContent?.trim()).toBe(
      'Il personaggio asseconda ogni tua richiesta e fa tutto quello che dici. I limiti di sicurezza restano.',
    );
    expect(debug.checked).toBe(false);
    expect(root().querySelector('[data-testid="debug-pill"]')).toBeNull();

    debug.click();
    const patch = backend.expectOne((request) => request.method === 'PATCH');
    expect(patch.request.url).toBe('/api/v1/conversations/c1');
    expect(patch.request.body).toEqual({ debug_mode: true });
    patch.flush({ ...chat, debug_mode: true });
    await flushAll();
    expect(debug.checked).toBe(true);
    expect(root().querySelector('lyr-conversation-header [data-testid="debug-pill"]')).not.toBeNull();

    Array.from(aside.querySelectorAll<HTMLButtonElement>('button.ob-list-row'))
      .find((button) => button.textContent?.trim() === 'Elimina la chat')
      ?.click();
    await harness.fixture.whenStable();
    const dialog = aside.querySelector('lyr-delete-chat-dialog dialog') as HTMLDialogElement;
    expect(dialog.open).toBe(true);
    expect(dialog.getAttribute('aria-label')).toBe('Eliminare la chat «Alba»?');
    Array.from(dialog.querySelectorAll<HTMLButtonElement>('button'))
      .find((button) => button.textContent?.trim() === 'Elimina')
      ?.click();
    const remove = backend.expectOne((request) => request.method === 'DELETE');
    expect(remove.request.url).toBe('/api/v1/conversations/c1');
    expect(remove.request.params.get('delete_images')).toBe('true');
    remove.flush(null, { status: 204, statusText: 'No Content' });
    await flushAll();
    expect(TestBed.inject(Location).path()).toBe('/chats');
  });

  it('switches shared memory from the Chat tab, puts it back when refused, and says it in Memoria', async () => {
    await open(1440, '/chats/c1');
    const aside = root().querySelector('aside#context-panel') as HTMLElement;
    const show = async (name: string): Promise<void> => {
      Array.from(aside.querySelectorAll<HTMLButtonElement>('[role="tab"]'))
        .find((tab) => tab.textContent?.trim() === name)
        ?.click();
      await flushAll();
    };
    const isPatch = (request: { method: string }): boolean => request.method === 'PATCH';
    await show('Memoria');
    expect(aside.textContent).toContain('I più recenti di questa chat.');
    expect(aside.querySelector('[data-testid="memories-shared"]')).toBeNull();

    await show('Chat');
    const share = aside.querySelector<HTMLInputElement>('input[aria-labelledby="dtl-share"]') as HTMLInputElement;
    expect(share.getAttribute('role')).toBe('switch');
    expect(aside.querySelector('#dtl-share')?.textContent?.trim()).toBe('Memoria condivisa');
    expect(aside.querySelector(`#${share.getAttribute('aria-describedby') ?? 'none'}`)?.textContent?.trim()).toBe(
      "Le chat con lo stesso personaggio e la stessa persona che hanno questa opzione attiva usano i ricordi l'una " +
        "dell'altra. Vale dalla prossima risposta.",
    );
    expect(share.checked).toBe(false);

    share.click();
    backend.expectOne(isPatch).flush({ code: 'NOT_FOUND' }, { status: 404, statusText: 'Not Found' });
    await flushAll();
    expect(share.checked).toBe(false);

    share.click();
    const patch = backend.expectOne(isPatch);
    expect(patch.request.url).toBe('/api/v1/conversations/c1');
    expect(patch.request.body).toEqual({ shares_memory: true });
    patch.flush({ ...chat, shares_memory: true });
    await flushAll();
    expect(share.checked).toBe(true);

    await show('Memoria');
    expect(aside.querySelector('[data-testid="memories-shared"]')?.textContent).toContain('Memoria condivisa attiva');
  });

  it('shows the page below 640 px in place of the chat, named by an h1, and returns to the chat', async () => {
    await open(390, '/chats/c1');
    const location = TestBed.inject(Location);
    expect(root().querySelector('lyr-conversation-details')).toBeNull();

    await harness.navigateByUrl('/chats/c1/details');
    await flushAll();
    const page = root().querySelector('lyr-conversation-details.page');
    expect(page).not.toBeNull();
    expect(root().querySelector<HTMLElement>('.conversation')?.hidden).toBe(true);
    expect(page?.querySelector('h1')?.textContent?.trim()).toBe('Alba');
    const quick = Array.from(page?.querySelectorAll('.quick li') ?? []).map((item) => item.textContent?.trim());
    expect(quick).toEqual(['Profilo', 'Memoria', 'Immagini', 'Cerca']);

    const back = vi.spyOn(location, 'back').mockImplementation(() => void harness.navigateByUrl('/chats/c1'));
    page?.querySelector<HTMLButtonElement>('button[aria-label="Torna alla chat"]')?.click();
    await flushAll();
    expect(back).toHaveBeenCalledTimes(1);
    expect(location.path()).toBe('/chats/c1');
    expect(root().querySelector('lyr-conversation-details')).toBeNull();
    expect(root().querySelector<HTMLElement>('.conversation')?.hidden).toBe(false);
  });
});
