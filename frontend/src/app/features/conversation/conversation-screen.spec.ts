// The conversation screen in a router: the header opens the find bar, Esc leaves it unless a popover menu is open, and a
// match that is not loaded is loaded, marked and scrolled to. The day separators say "Oggi" and "Ieri", and a sent
// message keeps the caret on a desktop but closes a phone's keyboard.
// The header's menu pins the chat, stops its spontaneous messages, opens the question of its download and deletes it
// after one confirmation, and its pill tells that debug mode is on. The latest reply can be written again with a
// direction, ready or in the user's words. A finished text says which memories were behind it, and becomes one itself.
// The photo that the character offers waits under the messages until it is answered.
import { Location } from '@angular/common';
import { HttpEventType } from '@angular/common/http';
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { TestBed } from '@angular/core/testing';
import { provideRouter, withComponentInputBinding } from '@angular/router';
import { RouterTestingHarness } from '@angular/router/testing';

import { provideApi } from '../../core/api/providers';
import { AUDIO_ELEMENT_FACTORY, VoicePlayer } from '../../core/audio/voice-player';
import { FakeAudio } from '../../core/audio/voice-player.testing';
import { RECORDING_HOST } from '../../core/audio/voice-recorder';
import { FakeMicrophone } from '../../core/audio/voice-recorder.testing';
import { DecodedSound, SAMPLE_RATE } from '../../core/audio/wav-encoder';
import { SECURE_PAGE } from '../../core/lan/secure-page';
import { Announcer } from '../../core/shell/announcer';
import { TOUCH_QUERY } from '../../core/shell/viewport';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../core/realtime/events-socket';
import { ChatMember, Conversation } from '../chats/chats.model';
import { ModelDownloadsStore } from '../models/model-downloads-store';
import { downloadable, overview } from '../models/model-downloads.testing';
import { FIND_DELAY_MS } from './chat-find-store';
import { ConversationScreen, SELECT_QUERY } from './conversation-screen';
import { ImageProposal, Message, Voice } from './conversation.model';
import { SOUND_DECODER } from './voice-input';
import { VoiceOutbox } from './voice-outbox';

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
};

function message(id: string, seq: number, createdAt: string, overrides: Partial<Message> = {}): Message {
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
    created_at: createdAt,
    ...overrides,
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

describe('ConversationScreen', () => {
  const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let harness: RouterTestingHarness;
  let backend: HttpTestingController;
  let microphone: FakeMicrophone;
  /** How long the browser finds each recording to be. */
  let recordedSeconds: number;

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

  const root = (): HTMLElement => harness.routeNativeElement as HTMLElement;
  const settle = async (): Promise<void> => {
    // The store applies an answer once its promise settles, in a later task than the flush.
    await new Promise((resolve) => setTimeout(resolve));
    await harness.fixture.whenStable();
  };
  const findBar = (): Element | null => root().querySelector('lyr-chat-find');
  const escape = (target: Element): void => {
    target.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
  };

  let eventId = 0;
  /** Delivers one server event to the open chat. */
  const receive = (type: string, data: object): void => {
    const frame = { v: 1, id: ++eventId, type, ts: '2026-12-24T10:00:00Z', data };
    idleSocket.onmessage?.({ data: JSON.stringify(frame) } as MessageEvent);
  };

  async function open(messages: Message[], conversation: Conversation = chat, next: number | null = null): Promise<void> {
    microphone = new FakeMicrophone();
    recordedSeconds = 2;
    const decode = (): Promise<DecodedSound> => {
      const samples = new Float32Array(recordedSeconds * SAMPLE_RATE);
      return Promise.resolve({
        sampleRate: SAMPLE_RATE,
        length: samples.length,
        numberOfChannels: 1,
        getChannelData: () => samples,
      });
    };
    TestBed.configureTestingModule({
      providers: [
        provideRouter(
          [
            { path: 'chats', children: [] },
            { path: 'chats/:conversationId', component: ConversationScreen },
          ],
          withComponentInputBinding(),
        ),
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
        { provide: AUDIO_ELEMENT_FACTORY, useValue: () => new FakeAudio().element },
        { provide: RECORDING_HOST, useValue: microphone.host },
        { provide: SECURE_PAGE, useValue: true },
        { provide: SOUND_DECODER, useValue: decode },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
    harness = await RouterTestingHarness.create('/chats/c1');
    backend.expectOne((request) => request.url === '/api/v1/conversations/c1').flush(conversation);
    backend.expectOne((request) => request.url === '/api/v1/conversations/c1/messages').flush({
      items: messages,
      next_before_seq: next,
    });
    await settle();
    // The read mark answers with the chat, and so does the second read, for a character that the chat does not hold. The
    // lore links of the details answer empty, and no voice message can be made.
    for (const request of backend.match(() => true)) {
      const aboutChat = ['/api/v1/conversations/c1', '/api/v1/conversations/c1/read'].includes(request.request.url);
      request.flush(aboutChat ? conversation : { items: [] });
    }
    await settle();
  }

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('opens the find bar from the header and closes it with Esc, unless a popover menu is open', async () => {
    await open([message('m1', 1, new Date().toISOString())]);
    expect(root().querySelector('h1')?.textContent?.trim()).toBe('Alba');

    const search = root().querySelector<HTMLButtonElement>('button[aria-label="Cerca nella chat"]');
    expect(search?.getAttribute('aria-expanded')).toBe('false');
    search?.click();
    await settle();
    expect(findBar()).not.toBeNull();
    expect(search?.getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement?.id).toBe('chat-find-field');

    // An open popover closes itself on Esc, so the screen leaves the find bar alone.
    const query = document.querySelector.bind(document);
    const withPopover = (selector: string): Element | null => (selector === ':popover-open' ? document.body : query(selector));
    const spy = vi.spyOn(document, 'querySelector').mockImplementation(withPopover as typeof document.querySelector);
    escape(root().querySelector('.scroller') as Element);
    await settle();
    expect(findBar()).not.toBeNull();

    spy.mockRestore();
    escape(root().querySelector('.scroller') as Element);
    await settle();
    expect(findBar()).toBeNull();
  });

  it('says that a waiting reply needs a model that is not there, with the way to its download', async () => {
    const now = new Date().toISOString();
    await open([message('m1', 1, now, { status: 'queued', content: '', job_id: 'j1' })]);
    const bubble = (): Element => root().querySelector('li.message') as Element;
    expect(bubble().textContent).toContain('In coda: la risposta arriverà a breve.');

    const downloads = TestBed.inject(ModelDownloadsStore);
    downloads.acquire();
    const text = downloadable('testo', { needed: true });
    const image = downloadable('anime', { kind: 'image', needed: true });
    backend
      .expectOne((request) => request.url === '/api/v1/settings/models/download')
      .flush(overview({ profiles: [text, image] }));
    await settle();
    expect(bubble().textContent).toContain("Il modello che scrive le risposte non c'è ancora");
    expect(bubble().querySelector('a.ob-link')?.getAttribute('href')).toBe('/settings/models');

    // Without the image model alone the replies arrive as usual.
    const read = downloads.refresh();
    backend
      .expectOne((request) => request.url === '/api/v1/settings/models/download')
      .flush(overview({ profiles: [{ ...text, state: 'verified' }, image] }));
    await read;
    await settle();
    expect(bubble().textContent).toContain('In coda: la risposta arriverà a breve.');
    downloads.release();
  });

  describe('the find bar over the whole chat (T-MSG-14)', () => {
    const now = new Date().toISOString();
    const isSearch = (request: { url: string }): boolean => request.url === '/api/v1/conversations/c1/search';
    const isHistory = (request: { url: string; params: { has(name: string): boolean } }): boolean =>
      request.url === '/api/v1/conversations/c1/messages' && request.params.has('before_seq');
    const count = (): string | undefined => root().querySelector('[data-testid="find-count"]')?.textContent?.trim();
    const current = (): string[] => Array.from(root().querySelectorAll('li.message.current')).map((item) => item.id);
    let centred: string[] = [];

    beforeEach(() => {
      centred = [];
      // jsdom has no layout and no `scrollIntoView`: the stub records which rows were scrolled to.
      HTMLElement.prototype.scrollIntoView = function (this: HTMLElement) {
        centred.push(this.id);
      };
    });

    afterEach(() => {
      Reflect.deleteProperty(HTMLElement.prototype, 'scrollIntoView');
    });

    /** Opens the bar, types `text` and answers the search with `seqs`. */
    async function search(text: string, seqs: number[]): Promise<HTMLInputElement> {
      root().querySelector<HTMLButtonElement>('button[aria-label="Cerca nella chat"]')?.click();
      await settle();
      const field = root().querySelector<HTMLInputElement>('#chat-find-field') as HTMLInputElement;
      field.value = text;
      field.dispatchEvent(new Event('input', { bubbles: true }));
      await new Promise((resolve) => setTimeout(resolve, FIND_DELAY_MS + 50));
      const request = backend.expectOne(isSearch);
      expect(request.request.params.get('q')).toBe(text);
      request.flush({ seqs });
      await settle();
      return field;
    }

    it('loads the history back to a match that is not loaded, marks it and scrolls to it', async () => {
      await open([message('m90', 90, now), message('m91', 91, now)], chat, 90);
      await search('faro', [7]);
      expect(count()).toBe('Cerco…');
      expect(centred).toEqual([]);

      const history = backend.expectOne(isHistory);
      expect(history.request.params.get('before_seq')).toBe('90');
      history.flush({ items: [message('m7', 7, now), message('m89', 89, now)], next_before_seq: null });
      await settle();
      expect(root().querySelectorAll('li.message')).toHaveLength(4);
      expect(count()).toBe('1 di 1');
      expect(current()).toEqual(['msg-m7']);
      expect(centred).toEqual(['msg-m7']);
    });

    it('steps between loaded matches without loading anything', async () => {
      await open([message('m1', 1, now), message('m2', 2, now), message('m3', 3, now)]);
      const field = await search('testo', [1, 3]);
      expect(count()).toBe('2 di 2');
      expect(current()).toEqual(['msg-m3']);
      expect(root().querySelectorAll('li.message.found')).toHaveLength(2);

      field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
      await settle();
      expect(count()).toBe('1 di 2');
      expect(current()).toEqual(['msg-m1']);
      expect(centred).toEqual(['msg-m3', 'msg-m1']);
      expect(backend.match(isHistory)).toHaveLength(0);
    });

    it('stops loading when the bar closes, and leaves the reader where they are', async () => {
      await open([message('m90', 90, now)], chat, 90);
      const field = await search('faro', [7]);
      const history = backend.expectOne(isHistory);
      escape(field);
      await settle();
      expect(findBar()).toBeNull();

      history.flush({ items: [message('m60', 60, now)], next_before_seq: 60 });
      await settle();
      expect(backend.match(isHistory)).toHaveLength(0);
      expect(root().querySelectorAll('li.message')).toHaveLength(2);
      expect(current()).toEqual([]);
      expect(centred).toEqual([]);
    });
  });

  it('tells that an image stopped because its model is not ready, and leads to Modelli AI', async () => {
    const now = new Date().toISOString();
    await open([message('i1', 1, now, { kind: 'image', status: 'queued', content: '' })]);
    receive('message.failed', { message_id: 'i1', error_code: 'MODEL_FILE_MISSING' });
    await settle();
    const warning = root().querySelector('.hint.warn');
    expect(warning?.textContent).toContain("L'immagine si è fermata: il suo modello non è pronto su questo computer.");
    expect(warning?.querySelector('a')?.getAttribute('href')).toBe('/settings/models');

    receive('message.failed', { message_id: 'i1', error_code: 'RUNTIME_UNAVAILABLE' });
    await settle();
    expect(root().querySelector('.hint.warn')?.textContent).toContain("L'immagine non è riuscita.");
  });

  it('names the separators of today and yesterday, and dates the older ones', async () => {
    const now = Date.now();
    const day = 24 * 60 * 60 * 1000;
    await open([
      message('m1', 1, new Date(now - 9 * day).toISOString()),
      message('m2', 2, new Date(now - day).toISOString()),
      message('m3', 3, new Date(now).toISOString(), { author: 'user' }),
    ]);
    const labels = Array.from(root().querySelectorAll('li.day')).map((item) => item.textContent?.trim());
    expect(labels).toHaveLength(3);
    expect(labels[0]).not.toMatch(/^(Oggi|Ieri)$/);
    expect(labels.slice(1)).toEqual(['Ieri', 'Oggi']);
    // Every message here opens a run, so each bubble has its tail.
    expect(root().querySelectorAll('li.message.start')).toHaveLength(3);
  });

  it('marks only the first bubble of a run by one author', async () => {
    const now = new Date().toISOString();
    await open([
      message('m1', 1, now),
      message('m2', 2, now),
      message('m3', 3, now, { author: 'user' }),
      message('m4', 4, now, { author: 'user' }),
    ]);
    const starts = Array.from(root().querySelectorAll('li.message')).map((item) => item.classList.contains('start'));
    expect(starts).toEqual([true, false, true, false]);
  });

  it('pins the chat from the header menu, which then offers to unpin it', async () => {
    await open([message('m1', 1, new Date().toISOString())]);
    const item = (): HTMLButtonElement | undefined =>
      Array.from(root().querySelectorAll<HTMLButtonElement>('#conversation-menu button[role="menuitem"]'))[0];
    expect(item()?.textContent?.trim()).toBe('Fissa in alto');

    item()?.click();
    const patch = backend.expectOne((request) => request.method === 'PATCH' && request.url === '/api/v1/conversations/c1');
    expect(patch.request.body).toEqual({ pinned: true });
    patch.flush({ ...chat, pinned: true });
    await settle();
    for (const request of backend.match(() => true)) {
      request.flush({ items: [] });
    }
    await settle();
    expect(item()?.textContent?.trim()).toBe('Rimuovi dalla cima');
  });

  it('offers Non scrivermi per primo only while the character may write first, and stops it at once (R-SAF-05)', async () => {
    await open([message('m1', 1, new Date().toISOString())], { ...chat, proactive_enabled: true });
    const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
    const items = (): (string | undefined)[] =>
      Array.from(root().querySelectorAll('#conversation-menu button[role="menuitem"]')).map((item) => item.textContent?.trim());
    expect(items()).toEqual(['Fissa in alto', 'Archivia', 'Non scrivermi per primo', 'Scarica la chat', 'Elimina la chat']);

    root().querySelectorAll<HTMLButtonElement>('#conversation-menu button[role="menuitem"]')[2]?.click();
    const patch = backend.expectOne((request) => request.url === '/api/v1/conversations/c1/proactive');
    expect(patch.request.method).toBe('PATCH');
    expect(patch.request.body).toEqual({ enabled: false });
    patch.flush({
      enabled: false,
      min_interval_minutes: 360,
      max_per_day: 2,
      max_unanswered: 2,
      windows: [{ from: '08:30', to: '22:30' }],
      inactivity_hours: 24,
      kinds: ['scheduled_message', 'inactivity_check', 'follow_up', 'contextual_initiative'],
      missed_policy: 'skip',
    });
    await settle();
    expect(items()).toEqual(['Fissa in alto', 'Archivia', 'Scarica la chat', 'Elimina la chat']);
    expect(announce).toHaveBeenCalledWith('In questa chat non arriveranno più messaggi spontanei.');
  });

  it('says what the file of the chat holds before the header menu downloads it (T-MSG-22)', async () => {
    await open([message('m1', 1, new Date().toISOString())]);
    const item = Array.from(root().querySelectorAll<HTMLButtonElement>('#conversation-menu button[role="menuitem"]')).at(-2);
    expect(item?.textContent?.trim()).toBe('Scarica la chat');
    item?.click();
    await settle();
    const dialog = root().querySelector('lyr-download-chat-dialog dialog') as HTMLDialogElement;
    expect(dialog.open).toBe(true);
    expect(dialog.getAttribute('aria-label')).toBe('Scaricare la chat «Alba»?');
    expect(dialog.textContent).toContain('Il file non è cifrato');
    backend.expectNone((request) => request.url.endsWith('/export'));
  });

  it('deletes the chat from the header menu after one confirmation and returns to the list', async () => {
    await open([message('m1', 1, new Date().toISOString())]);
    const items = Array.from(root().querySelectorAll<HTMLButtonElement>('#conversation-menu button[role="menuitem"]'));
    const remove = items.at(-1);
    expect(remove?.textContent?.trim()).toBe('Elimina la chat');
    remove?.click();
    await settle();

    const dialog = root().querySelector('lyr-conversation-header lyr-delete-chat-dialog dialog') as HTMLDialogElement;
    expect(dialog.open).toBe(true);
    expect(dialog.getAttribute('aria-label')).toBe('Eliminare la chat «Alba»?');
    const box = dialog.querySelector<HTMLInputElement>('input[type="checkbox"]') as HTMLInputElement;
    expect(box.checked).toBe(true);
    box.click();
    await settle();
    Array.from(dialog.querySelectorAll<HTMLButtonElement>('button'))
      .find((button) => button.textContent?.trim() === 'Elimina')
      ?.click();
    const request = backend.expectOne((r) => r.method === 'DELETE' && r.url === '/api/v1/conversations/c1');
    expect(request.request.params.get('delete_images')).toBe('false');
    request.flush(null, { status: 204, statusText: 'No Content' });
    await settle();
    for (const pending of backend.match(() => true)) {
      pending.flush({ items: [] });
    }
    await settle();
    expect(TestBed.inject(Location).path()).toBe('/chats');
  });

  it('shows the Debug pill beside the name only while the chat is in debug mode', async () => {
    await open([message('m1', 1, new Date().toISOString())], { ...chat, debug_mode: true });
    const pill = root().querySelector('lyr-conversation-header [data-testid="debug-pill"]');
    expect(pill?.querySelector('[aria-hidden="true"]')?.textContent?.trim()).toBe('Debug');
    expect(pill?.querySelector('.ob-sr-only')?.textContent?.trim()).toBe('Modalità debug attiva');
    expect(root().querySelector('h1')?.textContent?.trim()).toBe('Alba');
  });

  it('shows no Debug pill while debug mode is off', async () => {
    await open([message('m1', 1, new Date().toISOString())]);
    expect(root().querySelector('[data-testid="debug-pill"]')).toBeNull();
  });

  describe('a group (T-GRP-10)', () => {
    const now = new Date().toISOString();
    const group: Conversation = {
      ...chat,
      character_name: 'Alba Neri',
      title: 'Alba, Dario',
      members: [
        { character_id: 'ch1', first_name: 'Alba', name: 'Alba Neri', avatar_url: '/media/assets/a1/thumbnail' },
        { character_id: 'ch2', first_name: 'Dario', name: 'Dario Conti', avatar_url: null },
      ],
    };
    const from = (character: string, id: string, seq: number, overrides: Partial<Message> = {}): Message =>
      message(id, seq, now, { character_id: character, ...overrides });
    const bubble = (id: string, selector: string): Element | null => root().querySelector(`#msg-${id} ${selector}`);
    const texts = (selector: string): (string | undefined)[] =>
      Array.from(root().querySelectorAll(selector)).map((item) => item.textContent?.trim());

    it('names who wrote each message, with a picture beside the first of a run', async () => {
      await open(
        [
          message('u1', 1, now, { author: 'user' }),
          from('ch1', 'a1', 2),
          from('ch1', 'a2', 3),
          from('ch2', 'd1', 4, { kind: 'image', content: '', image_id: 'i1' }),
        ],
        group,
      );
      expect(root().querySelector('h1')?.textContent?.trim()).toBe('Alba, Dario');
      expect(root().querySelectorAll('lyr-conversation-header ob-avatar')).toHaveLength(2);
      expect(texts('li.message .bubble > .ob-sr-only')).toEqual(['Tu:', 'Alba:', 'Alba:', 'Dario:']);
      expect(texts('li.message .author')).toEqual(['Alba', 'Dario']);
      expect(root().querySelectorAll('li.message ob-avatar')).toHaveLength(2);
      expect(bubble('a1', 'ob-avatar img')?.getAttribute('src')).toBe('/media/assets/a1/thumbnail');
      expect(bubble('d1', 'ob-avatar')?.textContent?.trim()).toBe('D');
      expect(bubble('d1', 'img.image')?.getAttribute('alt')).toBe('Immagine inviata da Dario');

      bubble('d1', 'button.picture')?.dispatchEvent(new Event('click'));
      await settle();
      const gallery = root().querySelector('lyr-chat-photos a[aria-label="Apri in Immagini"]');
      expect(gallery?.getAttribute('href')).toBe('/gallery?character=ch2&image=i1');
    });

    it('says who is writing, and reads the reply with the name of who wrote it', async () => {
      const waiting = { status: 'queued', content: '' } as const;
      await open([message('u1', 1, now, { author: 'user' }), from('ch2', 'd1', 2, waiting), from('ch1', 'a1', 3, waiting)], group);
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      const status = (): string | undefined => root().querySelector('lyr-conversation-header [role="status"]')?.textContent?.trim();
      expect(status()).toBe('In coda');

      receive('message.updated', { message: from('ch2', 'd1', 2, { status: 'streaming', content: '' }) });
      await settle();
      expect(status()).toBe('Dario sta scrivendo…');
      expect(bubble('d1', '.typing')?.getAttribute('aria-label')).toBe('Dario sta scrivendo');

      receive('message.completed', { message: from('ch2', 'd1', 2, { content: 'Eccomi.' }) });
      await settle();
      expect(announce).toHaveBeenLastCalledWith('Dario ha risposto: Eccomi.');
    });

    it('keeps the name and the colour of each character when another one has left (T-GRP-21)', async () => {
      const person = (id: string, name: string, place: number): ChatMember => ({
        character_id: id,
        first_name: name,
        name,
        avatar_url: null,
        place,
      });
      await open(['ch1', 'ch2', 'ch3', 'ch7', 'ch9'].map((id, index) => from(id, id, index + 1)), {
        ...group,
        title: 'Alba, Chiara, Gino',
        members: [person('ch1', 'Alba', 0), person('ch3', 'Chiara', 2), person('ch7', 'Gino', 6)],
        past_members: [person('ch2', 'Dario', 1)],
      });
      const authors = Array.from(root().querySelectorAll('li.message .author'));
      // The seventh character of a chat has the colour of the first, and one that the chat does not know has none.
      expect(authors.map((item) => [item.textContent?.trim(), item.getAttribute('data-color')])).toEqual([
        ['Alba', '0'],
        ['Dario', '1'],
        ['Chiara', '2'],
        ['Gino', '0'],
        ['?', null],
      ]);
    });

    it('makes the chosen character write from the composer, and says why it cannot (T-GRP-21)', async () => {
      await open([message('u1', 1, now, { author: 'user' }), from('ch1', 'a1', 2)], group);
      const items = (): HTMLButtonElement[] =>
        Array.from(root().querySelectorAll<HTMLButtonElement>('lyr-conversation-composer lyr-speak-menu [role="menuitem"]'));
      expect(items().map((item) => item.querySelector('.name')?.textContent)).toEqual(['Alba', 'Dario']);
      items()[1]?.click();
      const asked = backend.expectOne('/api/v1/conversations/c1/members/ch2/speak');
      asked.flush({ reply: from('ch2', 'd1', 3, { status: 'queued', content: '' }), job: {} });
      await settle();
      expect(texts('li.message .author')).toEqual(['Alba', 'Dario']);
      expect(bubble('d1', '.hint')?.textContent?.trim()).toBe('In coda: la risposta arriverà a breve.');
      expect(document.activeElement?.id).toBe('composer');

      items()[0]?.click();
      const detail = 'Troppe richieste in coda: riprova tra poco.';
      backend
        .expectOne('/api/v1/conversations/c1/members/ch1/speak')
        .flush({ code: 'CONFLICT', detail }, { status: 409, statusText: 'Conflict' });
      await settle();
      expect(root().querySelector('.banner.error span')?.textContent?.trim()).toBe(detail);
    });

    it('has no such menu in a chat with one character (T-GRP-21)', async () => {
      await open([message('u1', 1, now, { author: 'user' })]);
      expect(root().querySelector('lyr-conversation-composer')).not.toBeNull();
      expect(root().querySelector('lyr-speak-menu')).toBeNull();
    });

    describe('who came and who left (T-GRP-21)', () => {
      const mine = (id: string, seq: number, createdAt = now): Message => message(id, seq, createdAt, { author: 'user' });
      const changed = (left: number, joined: number): Conversation => {
        const [alba, dario] = (group.members ?? []) as [ChatMember, ChatMember];
        const tessa = { character_id: 'ch3', first_name: 'Tessa', name: 'Tessa Riva', avatar_url: null, place: 2 };
        return {
          ...group,
          title: 'Alba, Tessa',
          members: [alba, { ...tessa, joined_seq: joined }],
          past_members: [{ ...dario, joined_seq: 0, left_seq: left }],
        };
      };
      /** Every row of the chat: the text of a line, or the id of a message. */
      const rows = (): (string | undefined)[] =>
        Array.from(root().querySelectorAll<HTMLElement>('ol.messages > li')).map((item) =>
          item.classList.contains('message') ? item.dataset['row'] : item.textContent?.trim(),
        );
      const starts = (id: string): boolean | undefined => root().querySelector(`#msg-${id}`)?.classList.contains('start');

      it('stands after the last message before it, over the next day, and starts a new run', async () => {
        const yesterday = new Date(Date.now() - 24 * 60 * 60 * 1000).toISOString();
        await open([mine('u1', 1, yesterday), from('ch1', 'a1', 5), from('ch1', 'a2', 6)], changed(1, 5));
        expect(rows()).toEqual(['Ieri', 'u1', 'Hai rimosso Dario', 'Oggi', 'a1', 'Hai aggiunto Tessa', 'a2']);
        expect([starts('a1'), starts('a2')]).toEqual([true, true]);
        expect(root().querySelectorAll('li.day')).toHaveLength(2);
      });

      it('finds its place where numbers are missing, and at the end of the chat', async () => {
        await open([mine('u1', 1), mine('u4', 4)], changed(2, 9));
        expect(rows()).toEqual(['Oggi', 'u1', 'Hai rimosso Dario', 'u4', 'Hai aggiunto Tessa']);
        // What is sent then stands under the line, as the first of a run.
        const field = root().querySelector<HTMLTextAreaElement>('#composer') as HTMLTextAreaElement;
        field.value = 'Ciao Tessa';
        field.dispatchEvent(new Event('input'));
        await settle();
        root().querySelector<HTMLButtonElement>('button[aria-label="Invia"]')?.click();
        await settle();
        expect(root().querySelector('li.pending')?.classList.contains('start')).toBe(true);
      });

      it('waits for the older messages it may stand among', async () => {
        await open([mine('u5', 5), mine('u6', 6)], changed(2, 5), 5);
        expect(rows()).toEqual(['Oggi', 'u5', 'Hai aggiunto Tessa', 'u6']);
        Array.from(root().querySelectorAll<HTMLButtonElement>('button'))
          .find((button) => button.textContent?.trim() === 'Mostra messaggi precedenti')
          ?.click();
        backend
          .expectOne((request) => request.url.endsWith('/messages') && request.params.get('before_seq') === '5')
          .flush({ items: [mine('u2', 2), mine('u4', 4)], next_before_seq: null });
        await settle();
        expect(rows()).toEqual(['Oggi', 'u2', 'Hai rimosso Dario', 'u4', 'u5', 'Hai aggiunto Tessa', 'u6']);
      });

      it('leaves the note of a chat without messages where it is', async () => {
        await open([], changed(0, 0));
        expect(rows()).toEqual([]);
        expect(root().querySelector('ob-empty-state')).not.toBeNull();
      });

      it('is told also when every message was deleted', async () => {
        await open([], changed(3, 3));
        expect(rows()).toEqual(['Hai rimosso Dario', 'Hai aggiunto Tessa']);
        expect(root().querySelector('ob-empty-state')).not.toBeNull();
      });
    });

    it('asks no other version of who has left, whose versions can still be compared (T-GRP-21)', async () => {
      const [alba, dario] = (group.members ?? []) as [ChatMember, ChatMember];
      const chiara: ChatMember = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null };
      const reply = from('ch2', 'd1', 2, { variant_count: 2, active_variant_id: 'v2' });
      await open([message('u1', 1, now, { author: 'user' }), reply], {
        ...group,
        members: [alba, chiara],
        past_members: [{ ...dario, left_seq: 2 }],
      });
      // `open` answered the versions with an empty list: a change of the message reads them again.
      receive('message.updated', { message: { ...reply, edited_at: now } });
      backend.expectOne('/api/v1/messages/d1/variants').flush({
        items: ['v1', 'v2'].map((id) => ({ id, message_id: 'd1', content: id, status: 'complete' })),
      });
      await settle();
      expect(bubble('d1', '.alt')).not.toBeNull();
      expect(bubble('d1', 'button[aria-label="Rigenera"], lyr-regenerate-menu')).toBeNull();
      expect(bubble('d1', 'button[aria-label="Modifica"]')).not.toBeNull();
    });

    it('says who is in the group under a title of its own, until somebody writes (T-GRP-21)', async () => {
      const line = (selector: string): string | undefined =>
        root().querySelector(`lyr-conversation-header ${selector}`)?.textContent?.trim();
      await open([from('ch2', 'd1', 1)], { ...group, title: 'Cena di sabato' });
      expect(root().querySelector('h1')?.textContent?.trim()).toBe('Cena di sabato');
      expect([line('.people'), line('[role="status"]')]).toEqual(['Alba, Dario', '']);

      receive('message.created', { message: from('ch1', 'a1', 2, { status: 'streaming', content: '' }) });
      await settle();
      expect([line('.people'), line('[role="status"]')]).toEqual([undefined, 'Alba sta scrivendo…']);
    });

    it('counts the characters of a larger group under a title made of their names (T-GRP-21)', async () => {
      const chiara: ChatMember = { character_id: 'ch3', first_name: 'Chiara', name: 'Chiara Riva', avatar_url: null };
      const members = [...(group.members ?? []), chiara];
      await open([from('ch3', 'c1', 1)], { ...group, title: 'Alba, Dario, Chiara', members });
      expect(root().querySelector('lyr-conversation-header .people')?.textContent?.trim()).toBe('3 personaggi');
      expect(root().querySelector('lyr-conversation-header .more')?.textContent).toBe('+1');
    });
  });

  it('names nobody above the messages of a chat with one character', async () => {
    await open([message('m1', 1, new Date().toISOString(), { character_id: 'ch1' })]);
    expect(root().querySelectorAll('li.message .author, li.message ob-avatar')).toHaveLength(0);
    expect(root().querySelectorAll('lyr-conversation-header ob-avatar')).toHaveLength(1);
  });

  describe('announcing a finished reply', () => {
    const now = new Date().toISOString();
    const again = { status: 'queued', content: '', active_variant_id: 'v2', variant_count: 2 } as const;
    const history = (): Message[] => [
      message('m1', 1, now),
      message('m2', 2, now, { author: 'user' }),
      message('m3', 3, now),
    ];

    it('reads the new version of the last reply, and not the reply before it meanwhile', async () => {
      await open(history());
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      receive('message.updated', { message: message('m3', 3, now, again) });
      await settle();
      expect(announce).not.toHaveBeenCalled();

      receive('message.completed', { message: message('m3', 3, now, { ...again, status: 'complete', content: 'Rieccomi.' }) });
      await settle();
      expect(announce.mock.calls).toEqual([['Alba ha risposto: Rieccomi.']]);

      receive('message.created', { message: message('m4', 4, now, { content: 'Ci sei?' }) });
      await settle();
      expect(announce).toHaveBeenLastCalledWith('Alba ha risposto: Ci sei?');
    });

    it('says nothing when a new version is stopped or the last reply is deleted', async () => {
      await open(history());
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      receive('message.updated', { message: message('m3', 3, now, again) });
      await settle();
      receive('message.updated', { message: message('m3', 3, now, { variant_count: 2 }) });
      await settle();
      receive('message.deleted', { message_id: 'm3' });
      await settle();
      expect(root().querySelectorAll('li.message')).toHaveLength(2);
      expect(announce).not.toHaveBeenCalled();
    });
  });

  describe('stopping a reply or a drawing (T-MSG-15)', () => {
    const now = new Date().toISOString();
    const control = (name: string): HTMLButtonElement | null =>
      root().querySelector<HTMLButtonElement>(`li.message button[aria-label="${name}"]`);
    const stopButtons = (): HTMLButtonElement[] =>
      Array.from(root().querySelectorAll<HTMLButtonElement>('li.message .main > .buttons button'));

    it('offers Ferma on a reply and a drawing still produced, and on nothing else', async () => {
      await open([
        message('m1', 1, now),
        message('m2', 2, now, { status: 'interrupted' }),
        message('m3', 3, now, { status: 'queued', content: '', job_id: 'j3' }),
        message('m4', 4, now, { kind: 'image', status: 'streaming', content: '', job_id: 'j4' }),
        // No job is left to stop: the control would do nothing.
        message('m5', 5, now, { status: 'queued', content: '', job_id: null }),
      ]);
      expect(control('Ferma la risposta')?.closest('li')?.getAttribute('data-row')).toBe('m3');
      expect(control('Ferma il disegno')?.closest('li')?.getAttribute('data-row')).toBe('m4');
      expect(stopButtons().map((button) => button.textContent?.trim())).toEqual(['Ferma', 'Ferma']);
    });

    it('says that a running reply is stopping, keeps the control in place and gives the focus to the composer', async () => {
      await open([message('m1', 1, now, { status: 'streaming', content: 'Cia', job_id: 'j1' })]);
      control('Ferma la risposta')?.click();
      backend.expectOne('/api/v1/jobs/j1/cancel').flush({ id: 'j1', status: 'running' });
      await settle();
      const [button] = stopButtons();
      expect(button?.textContent?.trim()).toBe('Sto fermando…');
      expect(button?.getAttribute('aria-disabled')).toBe('true');
      expect(button?.hasAttribute('aria-label')).toBe(false);
      expect(document.activeElement?.id).toBe('composer');

      button?.click();
      await settle();
      backend.expectNone('/api/v1/jobs/j1/cancel');
    });

    it('takes a queued reply off the chat', async () => {
      await open([
        message('m1', 1, now, { author: 'user' }),
        message('m2', 2, now, { status: 'queued', content: '', job_id: 'j2' }),
      ]);
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      control('Ferma la risposta')?.click();
      backend.expectOne('/api/v1/jobs/j2/cancel').flush({ id: 'j2', status: 'cancelled' });
      await settle();
      backend
        .expectOne((request) => request.url === '/api/v1/conversations/c1/messages')
        .flush({ items: [message('m1', 1, now, { author: 'user' })], next_before_seq: null });
      await settle();
      expect(root().querySelectorAll('li.message')).toHaveLength(1);
      expect(stopButtons()).toHaveLength(0);
      expect(announce.mock.calls).toEqual([['La risposta è stata fermata.']]);
    });

    describe('for a screen reader', () => {
      /**
       * Opens a chat that is making `running`, a new version of `earlier` if given, stops it, delivers the event that
       * ends it and returns what is announced from then on.
       */
      async function announced(running: Message, type: string, data: object, earlier?: Message): Promise<string[]> {
        await open([message('m1', 1, now), message('m2', 2, now, { author: 'user' }), earlier ?? running]);
        const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
        receive('message.updated', { message: running });
        await settle();
        control(running.kind === 'text' ? 'Ferma la risposta' : 'Ferma il disegno')?.click();
        backend.expectOne('/api/v1/jobs/j3/cancel').flush({ id: 'j3', status: 'running' });
        await settle();
        expect(announce.mock.calls).toEqual([['Sto fermando…']]);
        receive(type, data);
        await settle();
        return announce.mock.calls.slice(1).map(([text]) => text);
      }
      const reply = message('m3', 3, now, { status: 'streaming', content: 'Cia', job_id: 'j3' });
      const drawing = message('m3', 3, now, { kind: 'image', status: 'streaming', content: '', job_id: 'j3' });

      it('says that a running reply was stopped', async () => {
        const stopped = { ...reply, status: 'interrupted', job_id: null };
        expect(await announced(reply, 'message.completed', { message: stopped })).toEqual(['La risposta è stata fermata.']);
      });

      it('says that a running drawing was stopped', async () => {
        expect(await announced(drawing, 'message.deleted', { message_id: 'm3' })).toEqual(['Il disegno è stato fermato.']);
      });

      it('says that a new version of a drawing was stopped, and not that the earlier one arrived', async () => {
        const earlier = message('m3', 3, now, { kind: 'image', content: '', active_variant_id: 'v-earlier' });
        expect(await announced(drawing, 'message.updated', { message: earlier }, earlier)).toEqual([
          'Il disegno è stato fermato.',
        ]);
      });

      it('reads a reply that was already whole when the stop came', async () => {
        const whole = { ...reply, status: 'complete', content: 'Ciao!', job_id: null };
        expect(await announced(reply, 'message.completed', { message: whole })).toEqual(['Alba ha risposto: Ciao!']);
      });
    });
  });

  describe('voice messages (T-VOC-12)', () => {
    const now = new Date().toISOString();
    const sound = (overrides: Partial<Voice> = {}): Voice => ({
      id: 'a1',
      source: 'recorded',
      status: 'ready',
      duration_ms: 4200,
      waveform: [],
      truncated: false,
      error_code: null,
      ...overrides,
    });
    const recording = (overrides: Partial<Message> = {}, voice: Partial<Voice> = {}): Message =>
      message('n1', 1, now, { author: 'user', read_state: 'sent', voice: sound(voice), ...overrides });
    const waiting = recording({ status: 'queued', content: '', job_id: 'j1' }, { status: 'queued' });
    const failed = (code: string): Message =>
      recording({ status: 'failed', content: '', job_id: null }, { status: 'failed', error_code: code });
    const reply = (seq: number): Message => message('r1', seq, now, { status: 'queued', content: '', job_id: 'j2' });
    const row = (): Element => root().querySelector('#msg-n1') as Element;
    const buttons = (): (string | undefined)[] =>
      Array.from(row().querySelectorAll('.main > .buttons button')).map((button) => button.textContent?.trim());
    const press = async (name: string): Promise<void> => {
      const found = Array.from(row().querySelectorAll('button')).find((button) => button.textContent?.trim() === name);
      found?.click();
      await settle();
    };
    const isTranscript = (request: { url: string }): boolean => request.url === '/api/v1/messages/n1/transcript';

    it('plays a recording above its text, which can be corrected, and never by itself', async () => {
      await open([recording({ content: 'Ci vediamo giovedì' })]);
      expect(row().querySelector('lyr-voice-note')?.getAttribute('aria-label')).toBe('Messaggio vocale, 0:04');
      expect(row().querySelector('.text')?.textContent).toBe('Ci vediamo giovedì');
      expect(TestBed.inject(VoicePlayer).state()).toBe('idle');
      expect(row().querySelector('button[aria-label="Modifica"]')).not.toBeNull();
      expect(buttons()).toEqual([]);
    });

    it('waits for the transcript, which can be stopped, and reads it once it is there', async () => {
      await open([waiting, reply(2)]);
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      expect(row().textContent).toContain('Trascrivo il messaggio…');
      expect(row().querySelector('lyr-voice-note')).not.toBeNull();
      expect(row().querySelector('.main > .buttons button')?.getAttribute('aria-label')).toBe('Ferma la trascrizione');
      expect(row().querySelector('button[aria-label="Elimina"]')).not.toBeNull();
      expect(row().querySelector('button[aria-label="Modifica"]')).toBeNull();

      receive('message.updated', { message: recording({ content: 'Come stai?' }) });
      await settle();
      expect(announce.mock.calls).toEqual([['Trascritto: Come stai?']]);
      expect(row().querySelector('.text')?.textContent).toBe('Come stai?');
    });

    it('says that a transcription was stopped as the reason, and nothing about a reply', async () => {
      await open([waiting]);
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      await press('Ferma');
      backend.expectOne('/api/v1/jobs/j1/cancel').flush({ id: 'j1', status: 'running' });
      await settle();
      receive('message.updated', { message: failed('JOB_CANCELLED') });
      await settle();
      expect(announce.mock.calls).toEqual([['Sto fermando…'], ['La trascrizione è stata fermata.']]);
      expect(row().querySelector('.hint.warn')?.textContent).toBe('La trascrizione è stata fermata.');
      expect(buttons()).toEqual(['Trascrivi di nuovo', 'Scrivi il testo']);
    });

    it('transcribes a failed recording again, once, and moves it to the end', async () => {
      await open([failed('TRANSCRIPT_EMPTY'), message('m2', 2, now)]);
      expect(row().textContent).toContain('Nella registrazione non si sente nessuna parola.');
      expect(row().textContent).not.toContain('La risposta non è riuscita');
      // The character has written after it, but has not read what has no text.
      expect(row().querySelector('.read')?.getAttribute('aria-label')).toBe('Inviato');

      await press('Trascrivi di nuovo');
      backend.expectOne(isTranscript).flush({ message: { ...waiting, seq: 3 }, reply: reply(4), job: null });
      await settle();
      expect(Array.from(root().querySelectorAll('li.message')).map((item) => item.id)).toEqual(['msg-m2', 'msg-n1', 'msg-r1']);
      expect(row().textContent).toContain('Trascrivo il messaggio…');
    });

    it('sends the text that the user types, with the sound still there to listen to', async () => {
      await open([failed('REAL_PERSON_REFUSED'), message('m2', 2, now)]);
      // The same recording would be refused again.
      expect(buttons()).toEqual(['Scrivi il testo']);
      await press('Scrivi il testo');
      expect(row().querySelector('lyr-voice-note')).not.toBeNull();
      expect(row().textContent).not.toContain('I ricordi collegati verranno rivalutati.');
      const field = row().querySelector('textarea') as HTMLTextAreaElement;
      field.value = 'Mandami una foto del mare';
      field.dispatchEvent(new Event('input'));
      await settle();
      await press('Invia');
      const request = backend.expectOne(isTranscript);
      expect(request.request.body).toEqual({ content: 'Mandami una foto del mare' });
      request.flush({ message: { ...recording({ content: 'Mandami una foto del mare' }), seq: 3 }, reply: null, job: null });
      await settle();
      expect(row().querySelector('textarea')).toBeNull();
      expect(row().querySelector('.text')?.textContent).toBe('Mandami una foto del mare');
    });

    it('offers the model that transcribes only while it is not on the computer', async () => {
      await open([failed('SPEECH_MODEL_MISSING')]);
      expect(buttons()).toEqual(['Trascrivi di nuovo', 'Scrivi il testo']);
      const downloads = TestBed.inject(ModelDownloadsStore);
      const model = downloadable('transcriber', { kind: 'speech', task: 'transcription' });
      const read = async (state: 'missing' | 'verified'): Promise<void> => {
        const reading = downloads.refresh();
        backend
          .expectOne((request) => request.url === '/api/v1/settings/models/download')
          .flush(overview({ profiles: [{ ...model, state }] }));
        await reading;
        await settle();
      };
      await read('missing');
      expect(buttons()).toEqual(['Scarica il modello', 'Trascrivi di nuovo', 'Scrivi il testo']);
      await press('Scarica il modello');
      expect(root().querySelector('lyr-download-dialog dialog')?.hasAttribute('open')).toBe(true);
      backend.expectOne((request) => request.url === '/api/v1/settings/models/download').flush(overview({ profiles: [model] }));
      await settle();
      await read('verified');
      expect(buttons()).toEqual(['Trascrivi di nuovo', 'Scrivi il testo']);
    });

    it('shows the text of a character with its generated voice, while it is made and when it fails', async () => {
      const spoken = (voice: Partial<Voice>): Message =>
        message('n1', 1, now, { content: 'Arrivo!', voice: sound({ source: 'synthesized', ...voice }) });
      await open([spoken({ status: 'queued', duration_ms: null })]);
      expect(row().querySelector('.text')?.textContent).toBe('Arrivo!');
      expect(row().textContent).toContain('Preparo la voce…');

      receive('message.updated', { message: spoken({}) });
      await settle();
      expect(row().textContent).toContain("Voce generata dall'IA");
      expect(row().querySelector('button[aria-label="Riproduci"]')).not.toBeNull();

      receive('message.updated', { message: spoken({ status: 'failed', error_code: 'SPEECH_FAILED' }) });
      await settle();
      expect(row().querySelector('lyr-voice-note')).toBeNull();
      expect(row().textContent).toContain('La voce non è riuscita: ecco il testo.');
      expect(row().querySelector('.text')?.textContent).toBe('Arrivo!');
    });

    it('asks for the sound of a written message, shows it being made and plays it once it is there', async () => {
      await open([message('n1', 1, now, { content: 'Arrivo!' }), message('m2', 2, now, { author: 'user' })]);
      const listen = (): Element | null => root().querySelector('button[aria-label="Ascolta"]');
      expect(listen()).toBeNull();
      document.dispatchEvent(new Event('visibilitychange'));
      backend
        .expectOne('/api/v1/voice')
        .flush({ enabled: true, replies: 'mirror', transcription_ready: true, speech_ready: true });
      await settle();
      // Only the message of the character has it.
      expect(root().querySelectorAll('button[aria-label="Ascolta"]')).toHaveLength(1);
      expect(row().contains(listen())).toBe(true);

      (listen() as HTMLButtonElement).click();
      expect(document.activeElement).toBe(root().querySelector('#composer'));
      const made = (voice: Partial<Voice>): Message =>
        message('n1', 1, now, { content: 'Arrivo!', voice: sound({ source: 'synthesized', ...voice }) });
      backend.expectOne('/api/v1/messages/n1/voice').flush({ message: made({ status: 'queued', duration_ms: null }), job: null });
      await settle();
      expect(row().textContent).toContain('Preparo la voce…');
      expect(listen()).toBeNull();
      expect(TestBed.inject(VoicePlayer).current()).toBeNull();

      receive('message.updated', { message: made({}) });
      await settle();
      expect(TestBed.inject(VoicePlayer).current()).toBe('a1');
    });

    it('says that the character is recording, in the header and in the bubble, and shows no word before the end', async () => {
      await open([message('n1', 1, now, { status: 'streaming', content: '' })]);
      const status = (): string | undefined => root().querySelector('lyr-conversation-header [role="status"]')?.textContent?.trim();
      receive('typing.started', { conversation_id: 'c1', recording: true });
      await settle();
      expect(status()).toBe('Sta registrando un vocale…');
      expect(row().querySelector('.typing')?.getAttribute('aria-label')).toBe('Alba sta registrando un vocale');

      receive('typing.started', { conversation_id: 'c1' });
      await settle();
      expect(status()).toBe('Sta scrivendo…');
      expect(row().querySelector('.typing')?.getAttribute('aria-label')).toBe('Alba sta scrivendo');
    });

    it('shows a recording on its way with its sound and its progress, and what to do when it does not arrive', async () => {
      await open([message('m1', 1, now)]);
      const pending = (): Element | null => root().querySelector('li.pending');
      TestBed.inject(VoiceOutbox).send('c1', { wav: new Blob(['sound']), durationMs: 2000, waveform: [] });
      await settle();
      expect(pending()?.querySelector('lyr-voice-note')?.getAttribute('aria-label')).toBe('Messaggio vocale, 0:02');
      expect(pending()?.querySelector('.meta')?.textContent).toBe('Invio in corso… 0%');
      const isUpload = '/api/v1/conversations/c1/voice-messages';
      const first = backend.expectOne(isUpload);
      first.event({ type: HttpEventType.UploadProgress, loaded: 2, total: 5 });
      await settle();
      expect(pending()?.querySelector('.meta')?.textContent).toBe('Invio in corso… 40%');

      first.flush({ code: 'CONFLICT', detail: 'La coda è piena.' }, { status: 409, statusText: 'Conflict' });
      await settle();
      expect(pending()?.querySelector('[role="alert"]')?.textContent).toContain('La coda è piena.');
      const choices = Array.from(pending()?.querySelectorAll<HTMLButtonElement>('.buttons button') ?? []);
      expect(choices.map((button) => button.textContent?.trim())).toEqual(['Riprova invio', 'Scarta']);
      choices[0]?.click();
      await settle();
      backend.expectOne(isUpload).flush({ message: { ...waiting, seq: 2 }, reply: null, job: null });
      await settle();
      expect(pending()).toBeNull();
      expect(row().textContent).toContain('Trascrivo il messaggio…');
    });

    it('stops the sound of a message that leaves the chat, and no sound that it does not show', async () => {
      await open([recording(), message('m2', 2, now)]);
      const player = TestBed.inject(VoicePlayer);
      row().querySelector<HTMLButtonElement>('button[aria-label="Riproduci"]')?.click();
      await settle();
      expect(player.current()).toBe('a1');
      receive('message.deleted', { message_id: 'n1' });
      await settle();
      expect(player.current()).toBeNull();

      player.toggle({ id: 'elsewhere', sound: '/media/voice/x' });
      receive('message.deleted', { message_id: 'm2' });
      await settle();
      expect(player.current()).toBe('elsewhere');
    });
  });

  describe('recording a voice message (T-VOC-12)', () => {
    const now = new Date().toISOString();
    const named = (name: string): HTMLButtonElement | null =>
      root().querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`);
    const press = async (name: string): Promise<void> => {
      named(name)?.click();
      await settle();
    };

    /** Opens the chat and lets the server say that voice messages work, as it does once their model has arrived. */
    async function openWithVoice(): Promise<void> {
      await open([message('m1', 1, now)]);
      expect(named('Registra un messaggio vocale')).toBeNull();
      document.dispatchEvent(new Event('visibilitychange'));
      backend
        .expectOne('/api/v1/voice')
        .flush({ enabled: true, replies: 'mirror', transcription_ready: true, speech_ready: true });
      await settle();
    }

    it('records in the place of the composer, sends it and gives the caret back', async () => {
      await openWithVoice();
      await press('Registra un messaggio vocale');
      expect(root().querySelector('#composer')).toBeNull();
      microphone.allow();
      await settle();
      microphone.speak('ciao');
      // The clock stands still, so the taps below are quick however slow the test is.
      vi.spyOn(Date, 'now').mockReturnValue(Date.now());
      await press('Invia');
      expect(microphone.open).toBe(0);
      expect(root().querySelector('li.pending lyr-voice-note')).not.toBeNull();
      backend.expectOne('/api/v1/conversations/c1/voice-messages');
      expect(document.activeElement).toBe(root().querySelector('#composer'));

      // The second of two quick taps falls on the microphone, which is where Invia was.
      await press('Registra un messaggio vocale');
      expect([microphone.asked, root().querySelector('#composer') === null]).toEqual([0, false]);
    });

    it('says that a recording was too short until the user goes on', async () => {
      await openWithVoice();
      recordedSeconds = 0.5;
      await press('Registra un messaggio vocale');
      microphone.allow();
      await settle();
      microphone.speak('ciao');
      await press('Ferma la registrazione');
      const notice = (): string | undefined => root().querySelector('[data-testid="voice-notice"]')?.textContent?.trim();
      expect(notice()).toBe('La registrazione è troppo breve: serve almeno un secondo.');
      const field = root().querySelector<HTMLTextAreaElement>('#composer') as HTMLTextAreaElement;
      field.value = 'Ciao';
      field.dispatchEvent(new Event('input', { bubbles: true }));
      await settle();
      expect(notice()).toBeUndefined();
      expect(named('Invia')?.disabled).toBe(false);
    });

    it('opens the help when the microphone does not open, and gives the caret back when it closes', async () => {
      await openWithVoice();
      await press('Registra un messaggio vocale');
      microphone.refuse('NotFoundError');
      await settle();
      const help = root().querySelector('lyr-voice-help dialog') as HTMLDialogElement;
      expect(help.hasAttribute('open')).toBe(true);
      expect(help.textContent).toContain("Non c'è nessun microfono.");
      (document.activeElement as HTMLElement).blur();
      Array.from(help.querySelectorAll('button')).at(-1)?.click();
      await settle();
      expect(help.hasAttribute('open')).toBe(false);
      expect(document.activeElement).toBe(root().querySelector('#composer'));
    });

    it('gives the microphone back and keeps the recording in its chat when the user goes elsewhere', async () => {
      await openWithVoice();
      await press('Registra un messaggio vocale');
      microphone.allow();
      await settle();
      microphone.speak('ciao');
      await harness.navigateByUrl('/chats');
      expect(microphone.open).toBe(0);
      await settle();
      expect([...TestBed.inject(VoiceOutbox).drafts().keys()]).toEqual(['c1']);
    });
  });

  describe('a photo of the chat, full screen (T-IMG-20)', () => {
    const now = new Date().toISOString();
    const photo = (id: string, seq: number, image: string | null, overrides: Partial<Message> = {}): Message =>
      message(id, seq, now, { kind: 'image', content: '', image_id: image, ...overrides });
    const thumbnail = (id: string): HTMLButtonElement | null => root().querySelector(`#msg-${id} button.picture`);
    const viewer = (): HTMLDialogElement => root().querySelector('lyr-chat-photos dialog') as HTMLDialogElement;
    const shown = (): string | null | undefined => viewer().querySelector('img.original')?.getAttribute('src');
    const press = async (name: string): Promise<void> => {
      viewer().querySelector<HTMLButtonElement>(`button[aria-label="${name}"]`)?.click();
      await settle();
    };

    async function show(id: string): Promise<void> {
      thumbnail(id)?.click();
      await settle();
    }

    it('opens inside the app with its caption, steps among the loaded photos and closes with Back', async () => {
      await open([photo('m1', 1, 'i1'), message('m2', 2, now), photo('m3', 3, 'i3', { kind: 'mixed', content: 'Al mare' })]);
      expect(root().querySelector('a[target="_blank"]')).toBeNull();
      await show('m3');
      expect(viewer().open).toBe(true);
      expect(shown()).toBe('/media/images/i3/original');
      expect(viewer().querySelector('.caption')?.textContent?.trim()).toBe('Al mare');
      expect(viewer().querySelector('[data-testid="lightbox-position"]')?.textContent?.trim()).toBe('Immagine 2 di 2');
      const gallery = viewer().querySelector<HTMLAnchorElement>('a[aria-label="Apri in Immagini"]');
      expect(gallery?.getAttribute('href')).toBe('/gallery?character=ch1&image=i3');

      await press('Immagine precedente');
      expect(shown()).toBe('/media/images/i1/original');
      expect(viewer().querySelector('.caption')).toBeNull();

      TestBed.inject(Location).back();
      await settle();
      expect(viewer().open).toBe(false);
      expect(TestBed.inject(Location).path()).toBe('/chats/c1');
      expect(root().querySelector('h1')?.textContent?.trim()).toBe('Alba');
    });

    it('offers Rigenera on the photo of the last message only, and closes while the new one is drawn', async () => {
      await open([photo('m1', 1, 'i1'), photo('m2', 2, 'i2', { kind: 'mixed', content: 'Al mare' })]);
      await show('m1');
      expect(viewer().querySelector('button[aria-label="Rigenera"]')).toBeNull();
      await press('Immagine successiva');
      await press('Rigenera');
      const request = backend.expectOne('/api/v1/images/i2/regenerate');
      expect(request.request.body).toEqual({ keep_seed: false });
      // The message keeps its kind while it is drawn again, and has no caption until the photo is ready.
      request.flush({ message: photo('m2', 2, null, { kind: 'mixed', status: 'queued', job_id: 'j2' }), variant_id: 'v2', job: {} });
      await settle();
      await settle();
      expect(viewer().open).toBe(false);
      expect(thumbnail('m2')).toBeNull();
      expect(root().querySelector('#msg-m2 .drawing')?.textContent?.trim()).toBe("In coda: l'immagine arriverà a breve.");
      expect(document.activeElement?.id).toBe('composer');
    });

    it('says that the photo failed, not the reply, when a photo with a caption cannot be drawn again', async () => {
      await open([photo('m1', 1, null, { kind: 'mixed', status: 'failed' })]);
      expect(root().querySelector('#msg-m1 .warn')?.textContent?.trim()).toBe("L'immagine non è riuscita. Puoi chiederla di nuovo.");
    });

    it('stays open and says why when the server refuses to draw it again', async () => {
      await open([photo('m1', 1, 'i1')]);
      await show('m1');
      await press('Rigenera');
      backend
        .expectOne('/api/v1/images/i1/regenerate')
        .flush({ code: 'CONFLICT', detail: 'La coda è piena.' }, { status: 409, statusText: 'Conflict' });
      await settle();
      expect(viewer().open).toBe(true);
      expect(viewer().querySelector('[role="alert"]')?.textContent?.trim()).toBe('La coda è piena.');
    });

    it('offers no Rigenera in an archived chat', async () => {
      await open([photo('m1', 1, 'i1')], { ...chat, status: 'archived' });
      await show('m1');
      expect(viewer().open).toBe(true);
      expect(viewer().querySelector('button[aria-label="Rigenera"]')).toBeNull();
    });
  });

  describe('the photo that the character offers (T-IMG-30)', () => {
    const now = new Date().toISOString();
    const offer = (overrides: Partial<ImageProposal> = {}): ImageProposal => ({
      id: 'p1',
      conversation_id: 'c1',
      message_id: 'm1',
      scene: 'il porto al tramonto',
      reason: 'Ne ha appena parlato.',
      status: 'pending',
      job_id: null,
      created_at: now,
      decided_at: null,
      ...overrides,
    });
    const offering = (proposal: ImageProposal | null): Conversation => ({ ...chat, image_proposal: proposal });
    const card = (): Element | null => root().querySelector('[data-testid="photo-proposal"]');
    const button = (name: 'Sì' | 'No'): HTMLButtonElement =>
      Array.from(card()?.querySelectorAll('button') ?? []).find((item) => item.textContent?.trim() === name) as HTMLButtonElement;
    const disabled = (): (string | null)[] => [button('Sì'), button('No')].map((item) => item.getAttribute('aria-disabled'));
    const ACCEPT = '/api/v1/image-proposals/p1/accept';
    const REJECT = '/api/v1/image-proposals/p1/reject';
    const conflict = { status: 409, statusText: 'Conflict' };
    const closed = (id: string): void =>
      receive('image.proposal_closed', { proposal_id: id, conversation_id: 'c1', status: 'rejected' });

    /** Presses a button of the card as the keyboard does, with the focus on it. */
    const press = async (name: 'Sì' | 'No'): Promise<void> => {
      button(name).focus();
      button(name).click();
      await settle();
    };

    it('stands under the last message, shows the scene as text and is not announced at the opening', async () => {
      const announce = vi.spyOn(Announcer.prototype, 'announce');
      await open([message('m1', 1, now)], offering(offer({ scene: 'il porto con <b>tre</b> barche' })));
      expect(card()?.getAttribute('role')).toBe('group');
      const words = (attribute: string): string | undefined =>
        root().querySelector(`#${card()?.getAttribute(attribute) ?? 'none'}`)?.textContent?.trim();
      expect(words('aria-labelledby')).toBe('Alba vorrebbe mandarti una foto');
      expect(words('aria-describedby')).toBe('il porto con <b>tre</b> barche');
      expect(card()?.querySelector('b')).toBeNull();
      expect(root().querySelector('.scroller > .log')?.nextElementSibling?.contains(card())).toBe(true);
      expect(Array.from(card()?.querySelectorAll('button') ?? []).map((item) => item.textContent?.trim())).toEqual(['Sì', 'No']);
      expect(disabled()).toEqual([null, null]);
      expect(announce).not.toHaveBeenCalled();
    });

    it('is announced once when it comes, and goes when another device has answered', async () => {
      await open([message('m1', 1, now)]);
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      expect(card()).toBeNull();
      receive('image.proposed', { proposal: offer() });
      await settle();
      expect(card()).not.toBeNull();
      receive('image.proposed', { proposal: offer() });
      await settle();
      expect(announce.mock.calls).toEqual([['Alba vorrebbe mandarti una foto: il porto al tramonto']]);
      closed('p1');
      await settle();
      expect(card()).toBeNull();
      expect(announce).toHaveBeenCalledTimes(1);
    });

    it('scrolls into view only while the reader follows the bottom', async () => {
      await open([message('m1', 1, now)]);
      const scroller = root().querySelector('.scroller') as HTMLElement;
      // jsdom has no layout: the heights are the test's.
      const heightOf = (value: number): void => {
        Object.defineProperty(scroller, 'scrollHeight', { configurable: true, value });
      };
      const scrollTo = async (top: number): Promise<void> => {
        scroller.scrollTop = top;
        scroller.dispatchEvent(new Event('scroll'));
        await settle();
      };
      heightOf(1000);
      await scrollTo(500);
      receive('image.proposed', { proposal: offer() });
      await settle();
      expect(card()).not.toBeNull();
      expect(scroller.scrollTop).toBe(500);

      closed('p1');
      await scrollTo(1000);
      heightOf(1100);
      receive('image.proposed', { proposal: offer({ id: 'p2' }) });
      await settle();
      expect(scroller.scrollTop).toBe(1100);
    });

    it('sends a yes once, shows the photo that waits and gives the caret back to the composer', async () => {
      await open([message('m1', 1, now)], offering(offer()));
      await press('Sì');
      expect(disabled()).toEqual(['true', 'true']);
      // The button that was pressed keeps the focus meanwhile, which a disabled one would lose.
      expect(button('Sì').disabled).toBe(false);
      expect(document.activeElement).toBe(button('Sì'));
      button('Sì').click();
      button('No').click();
      const drawing = message('i1', 2, now, { kind: 'image', status: 'queued', content: '', job_id: 'j1' });
      backend.expectOne(ACCEPT).flush({ message: drawing, reply: drawing, job: { id: 'j1' } });
      await settle();
      backend.expectNone(REJECT);
      expect(card()).toBeNull();
      expect(root().querySelector('#msg-i1 .drawing')?.textContent?.trim()).toBe("In coda: l'immagine arriverà a breve.");
      expect(document.activeElement?.id).toBe('composer');
    });

    it('does not stop the photo with the second of two quick taps on Sì, where Ferma then stands', async () => {
      await open([message('m1', 1, now)], offering(offer()));
      const stop = async (): Promise<void> => {
        const ferma = root().querySelector<HTMLButtonElement>('li.message button[aria-label="Ferma il disegno"]');
        // As the press of a pointer does in a browser.
        ferma?.focus();
        expect(document.activeElement).toBe(ferma);
        ferma?.click();
        await settle();
      };
      // The clock moves only when the test says so, so the taps are quick however slow the test is.
      const pressed = Date.now();
      const clock = vi.spyOn(Date, 'now').mockReturnValue(pressed);
      await press('Sì');
      const drawing = message('i1', 2, now, { kind: 'image', status: 'queued', content: '', job_id: 'j1' });
      // The half second counts from the answer, which brings Ferma, and not from the first tap.
      clock.mockReturnValue(pressed + 2000);
      backend.expectOne(ACCEPT).flush({ message: drawing, reply: drawing, job: { id: 'j1' } });
      await settle();
      clock.mockReturnValue(pressed + 2499);
      await stop();
      backend.expectNone('/api/v1/jobs/j1/cancel');
      expect(root().querySelector('#msg-i1')).not.toBeNull();
      expect(document.activeElement?.id).toBe('composer');

      clock.mockReturnValue(pressed + 2500);
      await stop();
      backend.expectOne('/api/v1/jobs/j1/cancel');
    });

    it('leaves with a no, and the chat stays as it was', async () => {
      await open([message('m1', 1, now)], offering(offer()));
      await press('No');
      backend.expectOne(REJECT).flush(offer({ status: 'rejected' }));
      await settle();
      expect(card()).toBeNull();
      expect(root().querySelectorAll('li.message')).toHaveLength(1);
      expect(document.activeElement?.id).toBe('composer');
    });

    it('stays with the focus on its button while the queue is full, and leaves once it has expired', async () => {
      await open([message('m1', 1, now)], offering(offer()));
      const refuse = async (detail: string, left: ImageProposal | null): Promise<void> => {
        await press('Sì');
        backend.expectOne(ACCEPT).flush({ code: 'CONFLICT', detail }, conflict);
        await settle();
        backend.expectOne('/api/v1/conversations/c1').flush(offering(left));
        await settle();
        expect(root().querySelector('.banner.error')?.textContent).toContain(detail);
      };
      await refuse('Troppe richieste in coda: riprova tra poco.', offer());
      expect(disabled()).toEqual([null, null]);
      expect(document.activeElement).toBe(button('Sì'));

      await refuse('La proposta è scaduta.', null);
      expect(card()).toBeNull();
      expect(document.activeElement?.id).toBe('composer');
    });
  });

  describe('Perché questa risposta (T-MSG-21)', () => {
    const now = new Date().toISOString();
    const sheet = (): HTMLDialogElement => root().querySelector('lyr-reply-memories dialog') as HTMLDialogElement;
    const words = (): string => sheet().textContent?.replace(/\s+/g, ' ').trim() ?? '';
    const asks = (id: string): HTMLButtonElement | null =>
      root().querySelector(`#msg-${id} button[aria-label="Perché questa risposta"]`);

    async function explain(id: string, answer: object): Promise<void> {
      asks(id)?.click();
      backend.expectOne(`/api/v1/messages/${id}/memories`).flush(answer);
      await settle();
      await settle();
    }

    it('names the memories the reply had, each with its place in the Memory Studio', async () => {
      await open([message('m1', 1, now)]);
      const cat = {
        id: 'r1',
        type: 'memory',
        kind: 'user_fact',
        place: 'recalled',
        quoted: false,
        content: 'Ha un gatto.',
        conversation_id: 'c1',
        origin_title: null,
      };
      await explain('m1', {
        recorded: true,
        memories: [
          cat,
          { ...cat, id: 'e1', type: 'episode', kind: 'episode', content: 'La gita al lago', conversation_id: 'c2', origin_title: 'Vacanze' },
          { ...cat, id: 'r2', kind: 'promise', content: null },
          { ...cat, id: 'r3', place: 'profile', content: 'Vive a Torino.' },
          { ...cat, id: 'r4', quoted: true, content: 'Ha paura dei cani.' },
        ],
      });
      expect(sheet().open).toBe(true);
      expect(words()).toContain('I ricordi che Alba aveva davanti');
      const items = Array.from(sheet().querySelectorAll('li')).map((item) =>
        Array.from(item.querySelectorAll('span, .content, a')).map((part) => part.textContent?.trim()),
      );
      expect(items).toEqual([
        ["Fatto sull'utente", 'Ha un gatto.', 'Apri nella memoria'],
        ['Evento della storia', 'Dalla chat «Vacanze»', 'La gita al lago', 'Apri nella memoria'],
        ['Promessa', 'Questo ricordo è stato eliminato.'],
        ["Fatto sull'utente", 'Sempre presente', 'Vive a Torino.', 'Apri nella memoria'],
        ["Fatto sull'utente", 'Con le tue parole di allora', 'Ha paura dei cani.', 'Apri nella memoria'],
      ]);
      const links = Array.from(sheet().querySelectorAll('li a')).map((link) => link.getAttribute('href'));
      expect(links).toEqual([
        '/characters/ch1/memory?conversation=c1&memory=r1',
        '/characters/ch1/memory?conversation=c2&tab=events',
        '/characters/ch1/memory?conversation=c1&memory=r3',
        '/characters/ch1/memory?conversation=c1&memory=r4',
      ]);

      Array.from(sheet().querySelectorAll<HTMLButtonElement>('button')).at(-1)?.click();
      await settle();
      expect(sheet().open).toBe(false);
    });

    it('tells a reply without memories from a version with nothing stored', async () => {
      await open([message('m1', 1, now), message('m2', 2, now)]);
      await explain('m1', { recorded: true, memories: [] });
      expect(words()).toContain('Per questa risposta Alba non aveva davanti nessun ricordo.');
      await explain('m2', { recorded: false, memories: [] });
      expect(words()).toContain('Per questo testo non è rimasto scritto quali ricordi c');
      expect(sheet().querySelectorAll('li')).toHaveLength(0);
    });

    it('says why the memories could not be read and tries again', async () => {
      await open([message('m1', 1, now)]);
      asks('m1')?.click();
      backend.expectOne('/api/v1/messages/m1/memories').flush({ code: 'NOT_FOUND', detail: 'Il messaggio non esiste.' }, { status: 404, statusText: 'Not Found' });
      await settle();
      await settle();
      expect(sheet().querySelector('[role="alert"] p')?.textContent?.trim()).toBe('Il messaggio non esiste.');
      sheet().querySelector<HTMLButtonElement>('[role="alert"] button')?.click();
      backend.expectOne('/api/v1/messages/m1/memories').flush({ recorded: true, memories: [] });
      await settle();
      await settle();
      expect(sheet().querySelector('[role="alert"]')).toBeNull();
    });

    describe('from the selection bar of a phone', () => {
      const originalMatchMedia = window.matchMedia;

      beforeEach(() => {
        const matchMedia = (query: string) => ({
          matches: query === SELECT_QUERY,
          addEventListener: () => undefined,
          removeEventListener: () => undefined,
        });
        Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: matchMedia });
      });

      afterEach(() => {
        Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: originalMatchMedia });
      });

      it('gives the focus back to the header, because the button that opened it is gone', async () => {
        await open([message('m1', 1, now)]);
        // Unlike the stub of the other tests, a browser moves the focus into the dialog.
        vi.spyOn(HTMLDialogElement.prototype, 'showModal').mockImplementation(function (this: HTMLDialogElement) {
          this.setAttribute('open', '');
          this.querySelector('button')?.focus();
        });
        const press = new MouseEvent('contextmenu', { bubbles: true, cancelable: true, button: 2, clientX: 5, clientY: 5 });
        root().querySelector('#msg-m1')?.dispatchEvent(press);
        await settle();
        root().querySelector<HTMLButtonElement>('.selbar button[aria-label="Perché questa risposta"]')?.click();
        await settle();
        backend.expectOne('/api/v1/messages/m1/memories').flush({ recorded: true, memories: [] });
        await settle();
        expect(sheet().contains(document.activeElement)).toBe(true);

        Array.from(sheet().querySelectorAll('button')).at(-1)?.click();
        await settle();
        expect(sheet().open).toBe(false);
        expect(document.activeElement?.getAttribute('aria-label')).toBe('Cerca nella chat');
      });
    });

    it('is offered only on a finished text of the character', async () => {
      await open([
        message('m1', 1, now, { author: 'user' }),
        message('m2', 2, now, { kind: 'image', content: '', image_id: 'i2' }),
        message('m3', 3, now, { status: 'failed' }),
        message('m4', 4, now, { status: 'interrupted' }),
        message('m5', 5, now, { status: 'streaming', job_id: 'j5' }),
      ]);
      expect(['m1', 'm2', 'm3', 'm4', 'm5'].map((id) => asks(id) !== null)).toEqual([false, false, false, true, false]);
    });
  });

  describe('a new version with a direction (T-MSG-20)', () => {
    const now = new Date().toISOString();
    const originalMatchMedia = window.matchMedia;
    const queued = {
      message: message('m3', 3, now, { status: 'queued', content: '', variant_count: 2, active_variant_id: 'v2' }),
      variant_id: 'v2',
      job: {},
    };
    const items = (place: string): HTMLButtonElement[] =>
      Array.from(root().querySelectorAll<HTMLButtonElement>(`${place} lyr-regenerate-menu [role="menuitem"]`));
    const dialog = (): HTMLDialogElement => root().querySelector('lyr-direction-dialog dialog') as HTMLDialogElement;
    const openChat = (): Promise<void> =>
      open([message('m1', 1, now), message('m2', 2, now, { author: 'user' }), message('m3', 3, now)]);
    const asked = (): TestRequest => backend.expectOne('/api/v1/messages/m3/regenerate');

    /** Types `text` in the dialog's line and sends it as Enter does. */
    async function write(text: string): Promise<void> {
      const field = dialog().querySelector('input') as HTMLInputElement;
      field.value = text;
      field.dispatchEvent(new Event('input', { bubbles: true }));
      await settle();
      dialog().querySelector('form')?.dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
      await settle();
    }

    afterEach(() => {
      Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: originalMatchMedia });
    });

    it('offers the directions beside Rigenera on the latest reply only, and sends a ready one at once', async () => {
      await openChat();
      expect(root().querySelectorAll('li.message lyr-regenerate-menu')).toHaveLength(1);
      expect(items('#msg-m3').map((item) => item.textContent?.trim())).toEqual([
        'Più breve',
        'Più lunga',
        'Più dolce',
        'Più ironica',
        'Cambia argomento',
        "Scrivi un'indicazione…",
      ]);

      items('#msg-m3')[4]?.click();
      const request = asked();
      expect(request.request.body).toEqual({ choice: 'new_topic' });
      request.flush(queued);
      await settle();
      expect(root().querySelector('lyr-regenerate-menu')).toBeNull();
      expect(document.activeElement?.id).toBe('composer');
    });

    it('keeps a refused line and its reason in the dialog, and closes it once the version is asked for', async () => {
      await openChat();
      items('#msg-m3')[5]?.click();
      await settle();
      expect(dialog().open).toBe(true);
      const submit = dialog().querySelector<HTMLButtonElement>('button[type="submit"]');
      expect(submit?.disabled).toBe(true);
      expect(dialog().querySelector('input')?.maxLength).toBe(200);

      await write('  Parla del concerto ');
      const refused = asked();
      expect(refused.request.body).toEqual({ text: 'Parla del concerto' });
      refused.flush(
        { code: 'CONTENT_POLICY_BLOCKED', detail: 'Modifica il testo.' },
        { status: 422, statusText: 'Unprocessable Content' },
      );
      await settle();
      expect(dialog().open).toBe(true);
      expect(dialog().querySelector('[role="alert"]')?.textContent?.trim()).toBe('Modifica il testo.');
      expect(dialog().querySelector('input')?.value).toBe('  Parla del concerto ');
      expect(root().querySelector('.banner.error')).toBeNull();

      await write('Parla del mare');
      asked().flush(queued);
      await settle();
      expect(dialog().open).toBe(false);
      expect(document.activeElement?.id).toBe('composer');
    });

    it('offers them in the selection bar of a phone, which stays while the user writes one', async () => {
      const matchMedia = (query: string) => ({
        matches: query === SELECT_QUERY,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
      });
      Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: matchMedia });
      await openChat();
      const select = async (): Promise<void> => {
        const press = new MouseEvent('contextmenu', { bubbles: true, cancelable: true, button: 2, clientX: 10, clientY: 10 });
        root().querySelector('#msg-m3')?.dispatchEvent(press);
        await settle();
      };
      await select();
      items('.selbar')[5]?.click();
      await settle();
      expect(dialog().open).toBe(true);
      Array.from(dialog().querySelectorAll('button'))
        .find((button) => button.textContent?.trim() === 'Annulla')
        ?.click();
      await settle();
      expect(dialog().open).toBe(false);
      expect(root().querySelector('.selbar')).not.toBeNull();

      items('.selbar')[0]?.click();
      await settle();
      expect(root().querySelector('.selbar')).toBeNull();
      expect(asked().request.body).toEqual({ choice: 'shorter' });
    });
  });

  describe('Ricorda questo (T-MEM-34)', () => {
    const now = new Date().toISOString();
    const named: Conversation = { ...chat, persona_name: 'Marta' };
    const sheet = (): HTMLDialogElement => root().querySelector('lyr-remember-message dialog') as HTMLDialogElement;
    const words = (): string => sheet().textContent?.replace(/\s+/g, ' ').trim() ?? '';
    const field = (): HTMLTextAreaElement => sheet().querySelector('textarea') as HTMLTextAreaElement;
    const asks = (id: string): HTMLButtonElement | null => root().querySelector(`#msg-${id} button[aria-label="Ricorda questo"]`);
    const button = (text: string): HTMLButtonElement =>
      Array.from(sheet().querySelectorAll('button')).find((item) => item.textContent?.trim() === text) as HTMLButtonElement;
    const given = { id: 'r1', kind: 'user_preference', content: 'Ama il mare.', status: 'active', conversation_id: 'c1' };

    /** Opens the dialog of the message, which has already given `items`. */
    async function remember(id: string, items: object[] = []): Promise<void> {
      asks(id)?.click();
      const read = backend.expectOne((request) => request.url === '/api/v1/memories');
      expect(read.request.params.toString()).toBe(`character_id=ch1&message_id=${id}&status=active&status=uncertain`);
      read.flush({ items, next_cursor: null });
      await settle();
      await settle();
    }

    async function answer(id: string, body: object, result: object): Promise<void> {
      const save = backend.expectOne(`/api/v1/messages/${id}/remember`);
      expect(save.request.body).toEqual(body);
      save.flush(result);
      await settle();
      await settle();
    }

    it('starts from the words of the message with the name of who wrote them, and saves the text as corrected', async () => {
      await open([message('m1', 1, now, { author: 'user', content: 'Sono allergica\nalle noci!' })], named);
      const announce = vi.spyOn(TestBed.inject(Announcer), 'announce');
      await remember('m1');
      expect(sheet().open).toBe(true);
      expect(field().value).toBe('Marta: «Sono allergica alle noci!»');
      const kinds = Array.from(sheet().querySelectorAll('option')).map((option) => option.value);
      expect(kinds).toContain('boundary');
      expect(kinds).not.toContain('identity_candidate');

      field().value = 'Marta è allergica alle noci.';
      field().dispatchEvent(new Event('input'));
      await settle();
      button('Ricorda').click();
      button('Ricorda').click();
      const body = { content: 'Marta è allergica alle noci.', kind: 'user_fact' };
      await answer('m1', body, { created: true, memory: { status: 'active' } });
      expect(sheet().open).toBe(false);
      expect(root().querySelector('[data-testid="remembered"]')?.textContent).toBe('Alba lo ricorderà.');
      expect(announce).toHaveBeenCalledWith('Alba lo ricorderà.');
    });

    it('offers no fact about the user for a message of the character', async () => {
      await open([message('m1', 1, now, { content: 'Ti prometto che verrò.' })], named);
      await remember('m1');
      expect(field().value).toBe('Alba: «Ti prometto che verrò.»');
      const kinds = Array.from(sheet().querySelectorAll('option')).map((option) => option.value);
      expect(kinds).toEqual(['character_fact', 'narrative_event', 'promise', 'decision', 'open_thread']);
    });

    it('keeps a memory that the message has already given, and sends to the Memory Studio for one in doubt', async () => {
      await open([message('m1', 1, now, { author: 'user' })], named);
      await remember('m1', [
        given,
        { ...given, id: 'r2', content: 'Vive a Bari.', status: 'uncertain' },
        { ...given, id: 'r3', content: 'Alba è alta.', kind: 'identity_candidate' },
      ]);
      expect(words()).toContain('Da questo messaggio Alba ricorda già qualcosa.');
      const items = Array.from(sheet().querySelectorAll('li')).map((item) =>
        Array.from(item.querySelectorAll('span, .content, button, a')).map((part) => part.textContent?.trim()),
      );
      expect(items).toEqual([
        ['Preferenza', 'Ama il mare.', 'Tieni questo'],
        ['Preferenza', 'Vive a Bari.', 'Apri nella memoria'],
      ]);
      expect(sheet().querySelector('li a')?.getAttribute('href')).toBe('/characters/ch1/memory?conversation=c1&memory=r2');

      button('Tieni questo').click();
      const body = { content: 'Ama il mare.', kind: 'user_preference' };
      await answer('m1', body, { created: false, memory: { status: 'active' } });
      expect(root().querySelector('[data-testid="remembered"]')?.textContent).toContain('lo ricordava già');
    });

    it('says that a memory in doubt waits for a choice', async () => {
      await open([message('m1', 1, now, { author: 'user' })], named);
      await remember('m1');
      button('Ricorda').click();
      await answer('m1', { content: 'Marta: «Testo m1»', kind: 'user_fact' }, { created: false, memory: { status: 'uncertain' } });
      expect(root().querySelector('[data-testid="remembered"]')?.textContent).toContain('in Conflitti, scegli se è vero');
    });

    it('stays open with the reason when it cannot save, and asks nothing for an empty text', async () => {
      await open([message('m1', 1, now, { author: 'user' })], named);
      asks('m1')?.click();
      const gone = { status: 500, statusText: 'Error' };
      backend.expectOne((request) => request.url === '/api/v1/memories').flush({ code: 'INTERNAL_ERROR' }, gone);
      await settle();
      await settle();
      expect(sheet().querySelector('[role="alert"]')).toBeNull();

      button('Ricorda').click();
      const detail = "C'è già un ricordo che dice il contrario.";
      backend.expectOne('/api/v1/messages/m1/remember').flush({ code: 'CONFLICT', detail }, { status: 409, statusText: 'Conflict' });
      await settle();
      await settle();
      expect(sheet().open).toBe(true);
      expect(sheet().querySelector('[role="alert"]')?.textContent).toBe(detail);

      field().value = '  ';
      field().dispatchEvent(new Event('input'));
      button('Ricorda').click();
      await settle();
      backend.expectNone('/api/v1/messages/m1/remember');
      expect(field().getAttribute('aria-invalid')).toBe('true');
      expect(words()).toContain('Il testo deve avere tra 1 e 280 caratteri.');
    });

    it('is for the character of a group that wrote the message, and for everybody when the user did (T-GRP-11)', async () => {
      const group: Conversation = {
        ...named,
        title: 'Alba, Dario',
        members: [
          { character_id: 'ch1', first_name: 'Alba', name: 'Alba Neri', avatar_url: null },
          { character_id: 'ch2', first_name: 'Dario', name: 'Dario Conti', avatar_url: null },
        ],
      };
      const said = () => root().querySelector('[data-testid="remembered"]')?.textContent;
      await open([message('u1', 1, now, { author: 'user' }), message('d1', 2, now, { character_id: 'ch2' })], group);

      asks('d1')?.click();
      const read = backend.expectOne((request) => request.url === '/api/v1/memories');
      expect(read.request.params.get('character_id')).toBe('ch2');
      read.flush({ items: [{ ...given, status: 'uncertain' }], next_cursor: null });
      await settle();
      await settle();
      expect(field().value).toBe('Dario: «Testo d1»');
      expect(words()).toContain('Per Dario è un fatto sicuro');
      expect(sheet().querySelector('a')?.getAttribute('href')).toBe('/characters/ch2/memory?conversation=c1&memory=r1');
      button('Ricorda').click();
      const own = { content: 'Dario: «Testo d1»', kind: 'character_fact' };
      await answer('d1', own, { created: true, memory: { status: 'active' } });
      expect(said()).toBe('Dario lo ricorderà.');

      await remember('u1');
      expect(words()).toContain('Per tutti nel gruppo è un fatto sicuro');
      button('Ricorda').click();
      const shared = { content: 'Marta: «Testo u1»', kind: 'user_fact' };
      await answer('u1', shared, { created: true, memory: { status: 'active' } });
      expect(said()).toBe('Nel gruppo lo ricorderanno tutti.');

      root().querySelector<HTMLButtonElement>('#msg-d1 button[aria-label="Perché questa risposta"]')?.click();
      backend.expectOne('/api/v1/messages/d1/memories').flush({ recorded: true, memories: [] });
      await settle();
      await settle();
      const why = root().querySelector('lyr-reply-memories')?.textContent;
      expect(why).toContain('Per questa risposta Dario non aveva davanti nessun ricordo.');
    });

    it('does not promise a message of the user to who came to the group after it (T-GRP-21)', async () => {
      const group: Conversation = {
        ...named,
        title: 'Alba, Dario',
        members: [
          { character_id: 'ch1', first_name: 'Alba', name: 'Alba Neri', avatar_url: null },
          { character_id: 'ch2', first_name: 'Dario', name: 'Dario Conti', avatar_url: null, joined_seq: 1 },
        ],
      };
      const said = () => root().querySelector('[data-testid="remembered"]')?.textContent;
      await open([message('u1', 1, now, { author: 'user' }), message('u2', 2, now, { author: 'user' })], group);

      await remember('u1');
      expect(words()).toContain('Per chi era già nel gruppo è un fatto sicuro');
      expect(words()).toContain('Chi hai aggiunto dopo non lo ricorderà.');
      button('Ricorda').click();
      await answer('u1', { content: 'Marta: «Testo u1»', kind: 'user_fact' }, { created: true, memory: { status: 'active' } });
      expect(said()).toBe('Lo ricorderà chi era già nel gruppo.');

      await remember('u2');
      expect(words()).toContain('Per tutti nel gruppo è un fatto sicuro');
      button('Ricorda').click();
      await answer('u2', { content: 'Marta: «Testo u2»', kind: 'user_fact' }, { created: true, memory: { status: 'active' } });
      expect(said()).toBe('Nel gruppo lo ricorderanno tutti.');
    });

    it('is offered on every finished text', async () => {
      await open([
        message('m1', 1, now, { author: 'user' }),
        message('m2', 2, now, { kind: 'image', content: '', image_id: 'i2' }),
        message('m3', 3, now, { status: 'failed' }),
        message('m4', 4, now, { status: 'interrupted' }),
        message('m5', 5, now, { status: 'streaming', job_id: 'j5' }),
      ]);
      expect(['m1', 'm2', 'm3', 'm4', 'm5'].map((id) => asks(id) !== null)).toEqual([true, false, false, true, false]);
    });
  });

  describe('after a message is sent', () => {
    const originalMatchMedia = window.matchMedia;
    let touch = false;

    beforeEach(() => {
      const matchMedia = (query: string) => ({
        matches: touch && query === TOUCH_QUERY,
        addEventListener: () => undefined,
        removeEventListener: () => undefined,
      });
      Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: matchMedia });
    });

    afterEach(() => {
      Object.defineProperty(window, 'matchMedia', { configurable: true, writable: true, value: originalMatchMedia });
    });

    async function sendFromComposer(): Promise<HTMLTextAreaElement> {
      await open([message('m1', 1, new Date().toISOString())]);
      const field = root().querySelector<HTMLTextAreaElement>('#composer') as HTMLTextAreaElement;
      field.focus();
      field.value = 'Ciao';
      field.dispatchEvent(new Event('input', { bubbles: true }));
      await settle();
      field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
      await settle();
      for (const request of backend.match(() => true)) {
        request.flush({ items: [] });
      }
      await settle();
      return field;
    }

    it('keeps the caret in the composer with a mouse and keyboard', async () => {
      touch = false;
      const field = await sendFromComposer();
      expect(field.value).toBe('');
      expect(document.activeElement).toBe(field);
    });

    it('lets go of the composer on a touch screen, so the on-screen keyboard closes', async () => {
      touch = true;
      const field = await sendFromComposer();
      expect(field.value).toBe('');
      expect(document.activeElement).not.toBe(field);
    });

    it('says why a request for the likeness of a real person was refused (T-IMG-26)', async () => {
      await open([message('m1', 1, new Date().toISOString())]);
      const field = root().querySelector<HTMLTextAreaElement>('#composer') as HTMLTextAreaElement;
      field.value = 'Mandami una foto dove sei la sosia di Anna Rossi';
      field.dispatchEvent(new Event('input', { bubbles: true }));
      await settle();
      field.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
      await settle();
      backend
        .expectOne((request) => request.method === 'POST' && request.url === '/api/v1/conversations/c1/messages')
        .flush({ code: 'REAL_PERSON_REFUSED', detail: 'x' }, { status: 422, statusText: 'Unprocessable Content' });
      await settle();
      const warning = root().querySelector('.pending .hint.warn');
      expect(warning?.textContent).toContain('Invio non riuscito.');
      expect(warning?.textContent).toContain('Lyrveil disegna solo persone inventate');
    });
  });
});
