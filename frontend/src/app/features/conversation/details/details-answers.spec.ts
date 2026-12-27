// **Chi risponde** and the answers between characters in the details of a group (T-GRP-21, ADR 0120): what is automatic
// and what the user chose, a change that is saved at once, and one that is refused.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { provideApi } from '../../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../../core/realtime/events-socket';
import { Conversation } from '../../chats/chats.model';
import { ConversationStore } from '../conversation-store';
import { DetailsAnswers } from './details-answers';

const NAMES = ['Alba', 'Dario', 'Chiara'];

/** A group of `size` characters that answers by itself, unless `overrides` says otherwise. */
const group = (size: number, overrides: Partial<Conversation> = {}): Conversation => ({
  id: 'c1',
  character_id: 'ch1',
  character_name: 'Alba',
  title: NAMES.slice(0, size).join(', '),
  members: NAMES.slice(0, size).map((name, index) => ({
    character_id: `ch${index + 1}`,
    first_name: name,
    name,
    avatar_url: null,
  })),
  group_reply_mode: size > 2 ? 'some' : 'all',
  group_reply_mode_chosen: false,
  group_cross_replies: size > 2,
  group_cross_replies_chosen: false,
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
  ...overrides,
});

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

describe('DetailsAnswers (T-GRP-21)', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DetailsAnswers>;
  let root: HTMLElement;

  const settle = async (): Promise<void> => {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
  };
  const menu = (): HTMLSelectElement => root.querySelector('select') as HTMLSelectElement;
  const cross = (): HTMLInputElement => root.querySelector('input[role="switch"]') as HTMLInputElement;
  const text = (selector: string): string | undefined => root.querySelector(selector)?.textContent?.trim();
  const reset = (): HTMLButtonElement | null => root.querySelector('button');

  async function show(conversation: Conversation): Promise<void> {
    const opened = TestBed.inject(ConversationStore).open('c1');
    backend.expectOne('/api/v1/conversations/c1').flush(conversation);
    backend
      .expectOne((request) => request.url === '/api/v1/conversations/c1/messages')
      .flush({ items: [], next_before_seq: null });
    await opened;
    fixture = TestBed.createComponent(DetailsAnswers);
    root = fixture.nativeElement as HTMLElement;
    await settle();
  }

  const patch = (): TestRequest =>
    backend.expectOne((request) => request.method === 'PATCH' && request.url === '/api/v1/conversations/c1');
  async function pick(value: string): Promise<TestRequest> {
    menu().value = value;
    menu().dispatchEvent(new Event('change'));
    await settle();
    return patch();
  }
  const answer = async (request: TestRequest, conversation: Conversation): Promise<void> => {
    request.flush(conversation);
    await settle();
  };
  const refuse = async (request: TestRequest, detail: string): Promise<void> => {
    request.flush({ code: 'CONFLICT', detail }, { status: 409, statusText: 'Conflict' });
    await settle();
  };

  beforeEach(() => {
    TestBed.configureTestingModule({
      providers: [
        ConversationStore,
        provideApi(),
        provideHttpClientTesting(),
        { provide: EVENTS_SOCKET_FACTORY, useValue: () => idleSocket },
      ],
    });
    backend = TestBed.inject(HttpTestingController);
  });

  afterEach(() => backend.verify());

  it('says what is automatic with two characters and with three', async () => {
    await show(group(2));
    const options = (): string[] => [...menu().options].map((option) => option.text.trim());
    expect(root.querySelector('label[for="dtl-answers"]')?.textContent).toBe('Chi risponde');
    expect(options()).toEqual(['Automatico: tutti', 'Tutti', 'Due alla volta']);
    expect([menu().value, cross().checked, reset()]).toEqual(['automatic', false, null]);
    expect(text('#dtl-answers-hint')).toContain("A ogni messaggio rispondono tutti, uno dopo l'altro.");
    expect(text('#dtl-cross')).toBe('Possono rispondersi tra loro');
    expect(text('#dtl-cross-note')).toBe('Automatico: spento, perché i personaggi sono due.');

    fixture.destroy();
    await show(group(3));
    expect(options()[0]).toBe('Automatico: due alla volta');
    expect([menu().value, cross().checked]).toEqual(['automatic', true]);
    expect(text('#dtl-answers-hint')).toContain('A ogni messaggio rispondono in due');
    expect(text('#dtl-cross-note')).toBe('Automatico: acceso, perché i personaggi sono almeno tre.');
  });

  it('saves who answers at once, and goes back to the automatic rule', async () => {
    await show(group(3));
    const chosen = await pick('all');
    expect(chosen.request.body).toEqual({ group_reply_mode: 'all' });
    // Another choice waits for the first one: it is put back.
    menu().value = 'some';
    menu().dispatchEvent(new Event('change'));
    await settle();
    expect([menu().value, menu().getAttribute('aria-disabled')]).toEqual(['automatic', 'true']);
    await answer(chosen, group(3, { group_reply_mode: 'all', group_reply_mode_chosen: true }));
    expect([menu().value, menu().getAttribute('aria-disabled')]).toEqual(['all', null]);
    expect(text('#dtl-answers-hint')).toContain('rispondono tutti');

    const automatic = await pick('automatic');
    expect(automatic.request.body).toEqual({ group_reply_mode: null });
    await answer(automatic, group(3));
    expect(menu().value).toBe('automatic');
  });

  it('switches the answers between characters, and gives the way back to the automatic value', async () => {
    await show(group(3));
    cross().click();
    await settle();
    const off = patch();
    expect(off.request.body).toEqual({ group_cross_replies: false });
    await answer(off, group(3, { group_cross_replies: false, group_cross_replies_chosen: true }));
    expect(cross().checked).toBe(false);
    expect(text('#dtl-cross-note')).toBe('Lo hai scelto tu. In automatico sarebbe acceso.');
    expect(reset()?.textContent?.trim()).toBe("Torna all'automatico");

    reset()?.click();
    await settle();
    const automatic = patch();
    expect(automatic.request.body).toEqual({ group_cross_replies: null });
    await answer(automatic, group(3));
    expect([cross().checked, reset()]).toEqual([true, null]);
    // The button is gone, so the focus is on the switch it was about.
    await vi.waitFor(() => expect(document.activeElement).toBe(cross()));
  });

  it('puts a refused change back and says why under its control', async () => {
    await show(group(2, { group_cross_replies: true, group_cross_replies_chosen: true }));
    expect(text('#dtl-cross-note')).toBe('Lo hai scelto tu. In automatico sarebbe spento.');
    await refuse(await pick('some'), 'Non ora.');
    expect(menu().value).toBe('automatic');
    expect(menu().closest('li')?.querySelector('[role="alert"]')?.textContent).toBe('Non ora.');

    cross().click();
    await settle();
    await refuse(patch(), 'Nemmeno questo.');
    expect(cross().checked).toBe(true);
    expect([...root.querySelectorAll('[role="alert"]')].map((item) => item.textContent)).toEqual(['Nemmeno questo.']);
    expect(cross().closest('li')?.querySelector('[role="alert"]')).not.toBeNull();
  });
});
