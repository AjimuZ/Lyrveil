// **Risposte vocali** of one chat (P24.9, ADR 0095): the line under the name says what the rule in force does, a choice is
// saved at once and put back with the reason when it is refused, and a note says why no reply can be spoken now.
import { HttpTestingController, TestRequest, provideHttpClientTesting } from '@angular/common/http/testing';
import { ComponentFixture, TestBed } from '@angular/core/testing';
import { provideRouter } from '@angular/router';

import { provideApi } from '../../../core/api/providers';
import { EVENTS_SOCKET_FACTORY, SocketLike } from '../../../core/realtime/events-socket';
import { Conversation } from '../../chats/chats.model';
import { VoiceAbilities } from '../conversation.model';
import { ConversationStore } from '../conversation-store';
import { VoiceAbilitiesStore } from '../voice-abilities';
import { DetailsVoice } from './details-voice';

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
  voice_replies: 'default',
};

const ready: VoiceAbilities = { enabled: true, replies: 'mirror', transcription_ready: true, speech_ready: true };

const idleSocket: SocketLike = {
  onopen: null,
  onmessage: null,
  onclose: null,
  onerror: null,
  send: () => undefined,
  close: () => undefined,
};

describe('DetailsVoice (T-VOC-12)', () => {
  let backend: HttpTestingController;
  let fixture: ComponentFixture<DetailsVoice>;
  let root: HTMLElement;

  const settle = async (): Promise<void> => {
    await new Promise((resolve) => setTimeout(resolve));
    await fixture.whenStable();
  };
  const menu = (): HTMLSelectElement => root.querySelector('select') as HTMLSelectElement;
  /** The lines that a screen reader reads as the description of the menu. */
  const described = (): (string | undefined)[] =>
    (menu().getAttribute('aria-describedby') ?? '')
      .split(' ')
      .filter((id) => id !== '')
      .map((id) => root.querySelector(`#${id}`)?.textContent?.trim());

  async function abilities(answer: VoiceAbilities): Promise<void> {
    const reading = TestBed.inject(VoiceAbilitiesStore).refresh();
    backend.expectOne('/api/v1/voice').flush(answer);
    await reading;
    await settle();
  }

  async function show(conversation: Conversation, answer: VoiceAbilities | null = ready): Promise<void> {
    const opened = TestBed.inject(ConversationStore).open('c1');
    backend.expectOne('/api/v1/conversations/c1').flush(conversation);
    backend
      .expectOne((request) => request.url === '/api/v1/conversations/c1/messages')
      .flush({ items: [], next_before_seq: null });
    await opened;
    fixture = TestBed.createComponent(DetailsVoice);
    root = fixture.nativeElement as HTMLElement;
    await settle();
    if (answer !== null) {
      await abilities(answer);
    }
  }

  async function pick(value: string): Promise<TestRequest> {
    menu().value = value;
    menu().dispatchEvent(new Event('change'));
    await settle();
    const request = backend.expectOne('/api/v1/conversations/c1');
    expect(request.request.method).toBe('PATCH');
    return request;
  }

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

  it('follows the settings until the chat has a rule of its own, and says what the rule in force does', async () => {
    await show(chat, null);
    expect(root.querySelector('label[for="dtl-voice"]')?.textContent).toBe('Risposte vocali');
    expect(Array.from(menu().options).map((option) => option.text.trim())).toEqual([
      'Come nelle Impostazioni',
      'Mai',
      'Dopo un vocale',
      'Ogni tanto',
    ]);
    // What the settings say is not known yet.
    expect([menu().value, described()]).toEqual(['default', []]);

    await abilities(ready);
    expect(described()).toEqual(['Quando mandi un vocale, o ne chiedi uno, ti risponde con la sua voce.']);
    await abilities({ ...ready, replies: 'never' });
    expect(described()).toEqual(['Risponde sempre per iscritto.']);

    const change = await pick('sometimes');
    expect(change.request.body).toEqual({ voice_replies: 'sometimes' });
    change.flush({ ...chat, voice_replies: 'sometimes' });
    await settle();
    expect(menu().value).toBe('sometimes');
    expect(described()).toEqual([
      'Risponde a voce ai tuoi vocali, quando lo chiedi e, ogni tanto, anche ai messaggi scritti.',
    ]);
  });

  it('puts a refused choice back with the reason under it, and takes one choice at a time', async () => {
    await show(chat);
    const refused = await pick('never');
    // The menu is not disabled, which would lose the focus: another choice meanwhile is only put back.
    expect(menu().getAttribute('aria-disabled')).toBe('true');
    menu().value = 'mirror';
    menu().dispatchEvent(new Event('change'));
    await settle();
    expect(menu().value).toBe('default');
    refused.flush({ code: 'NOT_FOUND', detail: 'La conversazione non esiste.' }, { status: 404, statusText: 'Not Found' });
    await settle();
    expect(menu().value).toBe('default');
    expect(root.querySelector('[role="alert"]')?.textContent).toBe('La conversazione non esiste.');

    (await pick('never')).flush({ ...chat, voice_replies: 'never' });
    await settle();
    expect(root.querySelector('[role="alert"]')).toBeNull();
    expect(menu().value).toBe('never');
  });

  it('says why no reply can be spoken now, with the way there, unless the chat wants none', async () => {
    const obstacle = (): (string | null | undefined)[] => {
      const link = root.querySelector('.obstacle a');
      return [root.querySelector('#dtl-voice-obstacle')?.textContent, link?.textContent, link?.getAttribute('href')];
    };
    await show(chat, { ...ready, speech_ready: false });
    expect(obstacle()).toEqual([
      'La voce non è pronta su questo computer: per ora ogni risposta è scritta.',
      'Apri Modelli AI',
      '/settings/models',
    ]);
    expect(described()).toHaveLength(2);
    await abilities({ ...ready, enabled: false });
    expect(obstacle()).toEqual([
      'Nelle Impostazioni i messaggi vocali sono spenti: ogni risposta è scritta.',
      'Apri le Impostazioni',
      '/settings',
    ]);
    (await pick('never')).flush({ ...chat, voice_replies: 'never' });
    await settle();
    expect(root.querySelector('.obstacle')).toBeNull();
  });

  it('is not there in a chat whose language no voice speaks', async () => {
    await show({ ...chat, effective_language: 'fr' });
    expect(root.querySelector('select')).toBeNull();
  });
});
