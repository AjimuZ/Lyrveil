// **Ascolta** on a message of the character (P24.9, ADR 0095): where it is offered, and when the sound that it asked for
// starts by itself.
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { AUDIO_ELEMENT_FACTORY, VoicePlayer } from '../../core/audio/voice-player';
import { FakeAudio } from '../../core/audio/voice-player.testing';
import { Announcer } from '../../core/shell/announcer';
import { Conversation } from '../chats/chats.model';
import { ConversationStore } from './conversation-store';
import { Message, Voice } from './conversation.model';
import { VoiceAbilitiesStore } from './voice-abilities';
import { VoiceInput, VoiceInputMode } from './voice-input';
import { LISTEN_WAIT_MS, VoiceRequest } from './voice-request';

const sound = (id: string, status: Voice['status']): Voice => ({
  id,
  source: 'synthesized',
  status,
  duration_ms: status === 'ready' ? 2000 : null,
  waveform: [],
  truncated: false,
  error_code: status === 'failed' ? 'SPEECH_FAILED' : null,
});

const message = (overrides: Partial<Message> = {}): Message => ({
  id: 'r1',
  conversation_id: 'c1',
  seq: 2,
  author: 'character',
  kind: 'text',
  status: 'complete',
  read_state: null,
  active_variant_id: 'v1',
  content: 'Arrivo!',
  variant_count: 1,
  edited_at: null,
  created_at: '2026-12-25T10:00:00.000Z',
  voice: null,
  ...overrides,
});

describe('VoiceRequest (T-VOC-12)', () => {
  const chat = signal<Partial<Conversation> | null>(null);
  const messages = signal<readonly Message[]>([]);
  const canSpeak = signal(true);
  const mode = signal<VoiceInputMode>('none');
  /** What the server makes of the request: the voice that the message has afterwards, or null when it refuses. */
  let answer: Voice | null;
  let audio: FakeAudio;
  let request: VoiceRequest;
  let player: VoicePlayer;
  let announced: string[];

  beforeEach(() => {
    chat.set({ status: 'active', effective_language: 'it' });
    messages.set([message()]);
    canSpeak.set(true);
    mode.set('none');
    answer = sound('a1', 'queued');
    audio = new FakeAudio();
    const store = {
      conversation: chat,
      messages,
      speak: () => {
        messages.update((list) => (answer === null ? list : list.map((item) => ({ ...item, voice: answer }))));
        return Promise.resolve(answer !== null);
      },
    };
    TestBed.configureTestingModule({
      providers: [
        VoiceRequest,
        { provide: ConversationStore, useValue: store },
        { provide: VoiceAbilitiesStore, useValue: { canSpeak } },
        { provide: VoiceInput, useValue: { mode } },
        { provide: AUDIO_ELEMENT_FACTORY, useValue: () => audio.element },
      ],
    });
    announced = [];
    vi.spyOn(TestBed.inject(Announcer), 'announce').mockImplementation((text) => void announced.push(text));
    request = TestBed.inject(VoiceRequest);
    player = TestBed.inject(VoicePlayer);
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.useRealTimers();
  });

  const first = (): Message => messages()[0] as Message;
  /** The sound is made, `status` says how, and the event reaches the chat. */
  const made = (status: Voice['status']): void => {
    messages.update((list) => list.map((item) => ({ ...item, voice: sound('a1', status) })));
    TestBed.tick();
  };
  const ask = async (): Promise<void> => {
    await request.ask(first());
    TestBed.tick();
  };

  it('is offered on a finished text of the character without a sound, where the voice can speak', () => {
    expect(request.offeredOn(message())).toBe(true);
    expect(request.offeredOn(message({ status: 'interrupted', voice: sound('a1', 'failed') }))).toBe(true);
    expect(request.offeredOn(message({ author: 'user' }))).toBe(false);
    expect(request.offeredOn(message({ kind: 'mixed' }))).toBe(false);
    expect(request.offeredOn(message({ status: 'streaming' }))).toBe(false);
    expect(request.offeredOn(message({ status: 'interrupted', content: ' ' }))).toBe(false);
    expect(request.offeredOn(message({ voice: sound('a1', 'queued') }))).toBe(false);
    expect(request.offeredOn(message({ voice: sound('a1', 'ready') }))).toBe(false);

    chat.set({ status: 'active', effective_language: 'fr' });
    expect(request.offeredOn(message())).toBe(false);
    chat.set({ status: 'archived', effective_language: 'it' });
    expect(request.offeredOn(message())).toBe(false);
    chat.set({ status: 'active', effective_language: 'en' });
    expect(request.offeredOn(message())).toBe(true);
    canSpeak.set(false);
    expect(request.offeredOn(message())).toBe(false);
  });

  it('starts the sound once it is made, and only the first time', async () => {
    await ask();
    expect(announced).toEqual(['Preparo la voce…']);
    expect(player.current()).toBeNull();
    made('ready');
    expect([player.current(), player.state(), audio.src]).toEqual(['a1', 'loading', '/media/voice/a1']);

    player.stop();
    made('ready');
    expect(player.current()).toBeNull();
  });

  it('starts at once a sound that is already there', async () => {
    answer = sound('a1', 'ready');
    await ask();
    expect(player.current()).toBe('a1');
  });

  it('leaves the sound in its bubble when something else plays, the user records, or too long has passed', async () => {
    const quiet = async (disturb: () => void): Promise<void> => {
      announced.length = 0;
      await ask();
      disturb();
      made('ready');
      expect(player.current()).not.toBe('a1');
      expect(announced).toEqual(['Preparo la voce…', 'La voce è pronta.']);
    };
    await quiet(() => player.toggle({ id: 'other', sound: '/media/voice/other' }));
    player.stop();
    await quiet(() => mode.set('recording'));
    mode.set('none');
    const now = Date.now();
    await quiet(() => vi.spyOn(Date, 'now').mockReturnValue(now + LISTEN_WAIT_MS + 60_000));
  });

  it('says that the voice could not be made, and nothing of a message that is gone or a refused request', async () => {
    await ask();
    made('failed');
    expect(announced).toEqual(['Preparo la voce…', 'La voce non è riuscita: ecco il testo.']);

    announced.length = 0;
    await ask();
    messages.set([]);
    TestBed.tick();
    messages.set([message()]);
    answer = null;
    await ask();
    made('ready');
    expect(player.current()).toBeNull();
    expect(announced).toEqual(['Preparo la voce…', 'Preparo la voce…']);
  });
});
