// **Personaggi del gruppo** in the details of a chat (T-GRP-21, ADR 0120): who stays and who can leave, a removal that is
// asked once and can be taken back, the picker without who is or was there, and every refusal in the server's words.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../../core/realtime/events-socket';
import { Character, ChatMember, Conversation } from '../../chats/chats.model';
import { ConversationStore } from '../conversation-store';
import { Message } from '../conversation.model';
import { DetailsMembers } from './details-members';

const member = (id: string, firstName: string, place: number, overrides: Partial<ChatMember> = {}): ChatMember => ({
  character_id: id,
  first_name: firstName,
  name: `${firstName} Neri`,
  avatar_url: null,
  place,
  joined_seq: 0,
  left_seq: null,
  ...overrides,
});
const [ALBA, DARIO, CHIARA] = [member('ch1', 'Alba', 0), member('ch2', 'Dario', 1), member('ch3', 'Chiara', 2)] as const;

const group = (members: readonly ChatMember[], overrides: Partial<Conversation> = {}): Conversation => ({
  id: 'c1',
  character_id: 'ch1',
  character_name: 'Alba Neri',
  title: members.map((item) => item.first_name).join(', '),
  members,
  past_members: [],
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
  persona_name: 'Bea Riva',
  ...overrides,
});

const message = (id: string, seq: number, overrides: Partial<Message> = {}): Message => ({
  id,
  conversation_id: 'c1',
  seq,
  author: 'character',
  character_id: 'ch1',
  kind: 'text',
  status: 'complete',
  read_state: null,
  active_variant_id: `v-${id}`,
  content: 'Ciao',
  variant_count: 1,
  edited_at: null,
  created_at: '2026-12-01T10:00:00.000Z',
  ...overrides,
});

const character = (id: string, firstName: string): Character => ({
  id,
  first_name: firstName,
  last_name: 'Conti',
  full_name: `${firstName} Conti`,
  age: 30,
  grammatical_gender: 'non_indicato',
  primary_language: 'it',
  status: 'active',
  created_at: '2026-12-01T10:00:00.000Z',
  updated_at: '2026-12-01T10:00:00.000Z',
});

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

const NOT_BACK = 'Ha già fatto parte di questo gruppo: per riaverlo inizia un gruppo nuovo.';
const SAME_NAME = 'In un gruppo ognuno deve avere un nome diverso, anche tu: dal nome si capisce chi scrive.';

describe('DetailsMembers (T-GRP-21)', () => {
  const originalDialog = { showModal: HTMLDialogElement.prototype.showModal, close: HTMLDialogElement.prototype.close };
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DetailsMembers>;
  let root: HTMLElement;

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
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
  };

  async function show(conversation: Conversation, messages: readonly Message[] = [message('m1', 1)]): Promise<void> {
    const opened = TestBed.inject(ConversationStore).open('c1');
    backend.expectOne('/api/v1/conversations/c1').flush(conversation);
    backend
      .expectOne((request) => request.url === '/api/v1/conversations/c1/messages')
      .flush({ items: messages, next_before_seq: null });
    await opened;
    fixture = TestBed.createComponent(DetailsMembers);
    root = fixture.nativeElement as HTMLElement;
    await settle();
  }

  /** The lines of each row that has this test id. */
  const rows = (id: string): readonly string[] =>
    [...root.querySelectorAll(`[data-testid="${id}"] .text`)].map((item) =>
      [...item.children].map((line) => line.textContent?.trim() ?? '').join(' | '),
    );
  const button = (name: string, within: ParentNode = root): HTMLButtonElement => {
    const found = [...within.querySelectorAll<HTMLButtonElement>('button')].find(
      (item) => (item.getAttribute('aria-label') ?? item.textContent?.trim()) === name,
    );
    if (found === undefined) {
      throw new Error(`No button "${name}"`);
    }
    return found;
  };
  const removeButtons = (): readonly (string | null)[] =>
    [...root.querySelectorAll('[data-testid="group-member"] button')].map((item) => item.getAttribute('aria-label'));
  const openDialog = (): HTMLDialogElement => {
    const open = [...root.querySelectorAll('dialog')].filter((item) => item.open);
    expect(open).toHaveLength(1);
    return open[0] as HTMLDialogElement;
  };
  const anyDialog = (): boolean => [...root.querySelectorAll('dialog')].some((item) => item.open);
  const alerts = (): readonly (string | undefined)[] =>
    [...root.querySelectorAll('[role="alert"]')].map((item) => item.textContent?.trim());
  const said = (): string | undefined => root.querySelector('section > [role="status"]')?.textContent?.trim();
  const press = async (name: string, within?: ParentNode): Promise<void> => {
    button(name, within).click();
    await settle();
  };
  const tick = async (name: string): Promise<void> => {
    const row = [...openDialog().querySelectorAll('label')].find((item) => item.textContent?.includes(name));
    row?.querySelector('input')?.click();
    await settle();
  };
  const answer = async (request: TestRequest, conversation: Conversation): Promise<void> => {
    request.flush(conversation);
    await settle();
  };
  const refuse = async (request: TestRequest, detail: string, status = 409): Promise<void> => {
    request.flush({ code: 'CONFLICT', detail }, { status, statusText: 'Conflict' });
    await settle();
  };
  const adding = (): TestRequest =>
    backend.expectOne((request) => request.method === 'POST' && request.url === '/api/v1/conversations/c1/members');
  const removing = (id: string): TestRequest =>
    backend.expectOne((request) => request.method === 'DELETE' && request.url === `/api/v1/conversations/c1/members/${id}`);

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        ConversationStore,
        provideRouter([]),
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('lists who is there, and only those who came with the first one can leave', async () => {
    await show(group([ALBA, DARIO, CHIARA]));
    expect(rows('group-member')).toEqual([
      'Alba Neri | La chat è nata con questo personaggio, che resta sempre.',
      'Dario Neri',
      'Chiara Neri',
    ]);
    expect(root.querySelector('a.name')?.getAttribute('href')).toBe('/characters/ch1');
    expect(removeButtons()).toEqual(['Rimuovi Dario dal gruppo', 'Rimuovi Chiara dal gruppo']);
    expect(root.textContent).not.toContain('In un gruppo restano almeno due personaggi.');
  });

  it('keeps two characters, and says so', async () => {
    await show(group([ALBA, DARIO]));
    expect(removeButtons()).toEqual([]);
    expect(root.textContent).toContain('In un gruppo restano almeno due personaggi.');
    expect(button('Aggiungi personaggi')).toBeTruthy();
  });

  it('asks once before a character leaves, then takes the removal back', async () => {
    await show(group([ALBA, DARIO, CHIARA]));
    await press('Rimuovi Dario dal gruppo');
    expect(openDialog().getAttribute('aria-label')).toBe('Rimuovere Dario dal gruppo?');
    expect(openDialog().textContent).toContain('Puoi annullare finché nessuno scrive');
    await press('Annulla', openDialog());
    expect(anyDialog()).toBe(false);

    await press('Rimuovi Dario dal gruppo');
    await press('Rimuovi', openDialog());
    await answer(removing('ch2'), group([ALBA, CHIARA], { past_members: [{ ...DARIO, left_seq: 1 }] }));
    expect(anyDialog()).toBe(false);
    expect(rows('group-member')).toHaveLength(2);
    expect(rows('group-removed')).toEqual(['Hai rimosso Dario | Puoi annullare finché nessuno scrive.']);
    // The button that asked is gone with its row, so the focus is on the title of the list.
    await vi.waitFor(() => expect([said(), document.activeElement?.id]).toEqual(['Hai rimosso Dario', 'dtl-members-title']));

    await press('Annulla la rimozione di Dario');
    const undo = adding();
    expect(undo.request.body).toEqual({ character_id: 'ch2' });
    await answer(undo, group([ALBA, DARIO, CHIARA]));
    expect([rows('group-member').length, rows('group-removed').length]).toEqual([3, 0]);
    await vi.waitFor(() => expect(said()).toBe('Dario è di nuovo nel gruppo.'));
  });

  it('forgets who leaves before anybody has written since it came, and offers it again', async () => {
    const tessa = member('ch7', 'Tessa', 3, { joined_seq: 1 });
    await show(group([ALBA, DARIO, tessa]));
    await press('Rimuovi Tessa dal gruppo');
    expect(openDialog().textContent).toContain('se cambi idea puoi aggiungere di nuovo Tessa');
    expect(openDialog().textContent).not.toContain('Puoi annullare');
    await press('Rimuovi', openDialog());
    await answer(removing('ch7'), group([ALBA, DARIO]));
    expect([rows('group-member').length, rows('group-removed').length]).toEqual([2, 0]);
    await vi.waitFor(() => expect(said()).toBe('Hai rimosso Tessa'));

    await press('Aggiungi personaggi');
    backend.expectOne('/api/v1/characters').flush({ items: [character('ch1', 'Alba'), character('ch7', 'Tessa')] });
    await settle();
    expect(openDialog().textContent).not.toContain('Chi è già uscito dal gruppo non è in elenco');
    await tick('Tessa');
    await press('Aggiungi', openDialog());
    const again = adding();
    expect(again.request.body).toEqual({ character_id: 'ch7' });
    await answer(again, group([ALBA, DARIO, tessa]));
    expect(rows('group-member')).toHaveLength(3);
  });

  it('takes no removal back once somebody has written, and says why a late one is refused', async () => {
    const left = [{ ...DARIO, left_seq: 1 }];
    await show(group([ALBA, CHIARA], { past_members: left }), [message('m1', 1), message('m2', 2, { author: 'user' })]);
    expect(rows('group-removed')).toEqual([]);

    fixture.destroy();
    // The message written since was deleted: only the server knows that there was one.
    await show(group([ALBA, CHIARA], { past_members: left }));
    await press('Annulla la rimozione di Dario');
    await refuse(adding(), NOT_BACK);
    expect(alerts()).toEqual([NOT_BACK]);
    expect(rows('group-member')).toHaveLength(2);
  });

  it('shows the refusal of a removal in the question, and forgets it with the question', async () => {
    await show(group([ALBA, DARIO, CHIARA]));
    await press('Rimuovi Chiara dal gruppo');
    await press('Rimuovi', openDialog());
    const reason = "Aspetta che finiscano di rispondere, poi puoi cambiare chi c'è nel gruppo.";
    await refuse(removing('ch3'), reason);
    expect(openDialog().querySelector('[role="alert"]')?.textContent?.trim()).toBe(reason);
    await press('Annulla', openDialog());
    expect(alerts()).toEqual([]);
    expect(rows('group-member')).toHaveLength(3);
  });

  it('offers who never was in the group, with the names taken, and adds them in the order of the choice', async () => {
    const past = [{ ...DARIO, left_seq: 1 }];
    await show(group([ALBA, CHIARA], { past_members: past, shares_memory: true }), [message('m1', 1), message('m2', 2)]);
    await press('Aggiungi personaggi');
    expect(openDialog().textContent).toContain('Caricamento dei personaggi…');
    backend.expectOne('/api/v1/characters').flush({
      items: [
        character('ch1', 'Alba'),
        character('ch2', 'Dario'),
        character('ch3', 'Chiara'),
        character('ch4', 'Dàrio'),
        character('ch5', 'Bea'),
        character('ch6', 'Gino'),
        character('ch7', 'Tessa'),
      ],
    });
    await settle();
    const offered = [...openDialog().querySelectorAll<HTMLInputElement>('input[type="checkbox"]')];
    // Dàrio has the name of who left, whose messages stay, and Bea the one of the user.
    expect(offered.map((item) => item.disabled)).toEqual([true, true, false, false]);
    const text = openDialog().textContent;
    expect(text).toContain('Chi aggiungi legge tutta la chat, anche i messaggi già scritti.');
    expect(text).toContain('In questa chat la memoria è condivisa: chi aggiungi porta i ricordi');
    expect(text).toContain('Chi è già uscito dal gruppo non è in elenco');
    expect(button('Aggiungi', openDialog()).disabled).toBe(true);

    await tick('Tessa');
    await tick('Gino');
    await press('Aggiungi', openDialog());
    const tessa = adding();
    expect(tessa.request.body).toEqual({ character_id: 'ch7' });
    const [withTessa, gino] = [member('ch7', 'Tessa', 3, { joined_seq: 2 }), member('ch6', 'Gino', 4, { joined_seq: 2 })];
    await answer(tessa, group([ALBA, CHIARA, withTessa], { past_members: past }));
    const second = adding();
    expect(second.request.body).toEqual({ character_id: 'ch6' });
    await answer(second, group([ALBA, CHIARA, withTessa, gino], { past_members: past }));
    expect(anyDialog()).toBe(false);
    expect(rows('group-member')).toHaveLength(4);
    await vi.waitFor(() => expect(said()).toBe('Hai aggiunto Tessa, Gino'));
  });

  it('stops at the first one that is refused, and keeps the choice of the others', async () => {
    await show(group([ALBA, DARIO]));
    await press('Aggiungi personaggi');
    expect(openDialog().textContent).not.toContain('la memoria è condivisa');
    backend.expectOne('/api/v1/characters').flush({ items: [character('ch6', 'Gino'), character('ch7', 'Tessa')] });
    await settle();
    await tick('Gino');
    await tick('Tessa');
    await press('Aggiungi', openDialog());
    await answer(adding(), group([ALBA, DARIO, member('ch6', 'Gino', 2)]));
    await refuse(adding(), SAME_NAME, 422);
    expect(alerts()).toEqual([SAME_NAME]);
    const left = [...openDialog().querySelectorAll<HTMLInputElement>('input[type="checkbox"]')];
    expect(left.map((item) => item.checked)).toEqual([true]);
    expect(rows('group-member')).toHaveLength(3);
  });

  it('asks for nobody else once its dialog is closed', async () => {
    await show(group([ALBA, DARIO]));
    await press('Aggiungi personaggi');
    backend.expectOne('/api/v1/characters').flush({ items: [character('ch6', 'Gino'), character('ch7', 'Tessa')] });
    await settle();
    await tick('Gino');
    await tick('Tessa');
    await press('Aggiungi', openDialog());
    const first = adding();
    await press('Annulla', openDialog());
    await answer(first, group([ALBA, DARIO, member('ch6', 'Gino', 2)]));
    backend.expectNone((request) => request.method === 'POST');
    expect(rows('group-member')).toHaveLength(3);
  });

  it('says that the group is full, that nobody is left to add, or that the characters could not be read', async () => {
    const six = ['Alba', 'Dario', 'Chiara', 'Gino', 'Tessa', 'Ivo'].map((name, place) => member(`ch${place + 1}`, name, place));
    await show(group(six));
    expect(root.textContent).toContain('Il gruppo è al completo.');
    expect(() => button('Aggiungi personaggi')).toThrow();

    fixture.destroy();
    await show(group([ALBA, DARIO]));
    await press('Aggiungi personaggi');
    backend.expectOne('/api/v1/characters').flush({ items: [character('ch1', 'Alba'), character('ch2', 'Dario')] });
    await settle();
    expect(openDialog().textContent).toContain('Non ci sono altri personaggi da aggiungere.');
    await press('Annulla', openDialog());

    await press('Aggiungi personaggi');
    await refuse(backend.expectOne('/api/v1/characters'), 'Non disponibile.', 503);
    expect(alerts()).toEqual(['Non disponibile.']);
    expect(openDialog().textContent).not.toContain('Non ci sono altri personaggi');
  });

  it('changes nobody while a message is still to come, or in an archived chat, and says why', async () => {
    const note = (): string | undefined => root.querySelector('#dtl-members-obstacle')?.textContent?.trim();
    await show(group([ALBA, DARIO, CHIARA]), [message('m1', 1, { status: 'queued', content: '' })]);
    expect(note()).toBe("Aspetta che finiscano di rispondere, poi puoi cambiare chi c'è.");
    for (const name of ['Rimuovi Dario dal gruppo', 'Aggiungi personaggi']) {
      expect(button(name).getAttribute('aria-disabled')).toBe('true');
      expect(button(name).getAttribute('aria-describedby')).toBe('dtl-members-obstacle');
      await press(name);
      expect(anyDialog()).toBe(false);
    }

    fixture.destroy();
    await show(group([ALBA, DARIO, CHIARA], { status: 'archived' }));
    expect(note()).toBe("La chat è archiviata: ripristinala per cambiare chi c'è.");
    await press('Aggiungi personaggi');
    expect(anyDialog()).toBe(false);
  });

  it('forgets the question when another chat takes its place', async () => {
    await show(group([ALBA, DARIO, CHIARA]));
    await press('Rimuovi Dario dal gruppo');
    const opened = TestBed.inject(ConversationStore).open('c2');
    backend.expectOne('/api/v1/conversations/c2').flush({ ...group([ALBA, DARIO, CHIARA]), id: 'c2' });
    backend
      .expectOne((request) => request.url === '/api/v1/conversations/c2/messages')
      .flush({ items: [], next_before_seq: null });
    await opened;
    await settle();
    expect(anyDialog()).toBe(false);
  });
});
