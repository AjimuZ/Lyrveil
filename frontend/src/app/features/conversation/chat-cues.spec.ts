// The sounds of the open chat (P34, ADR 0121): which change of it is heard, and as what.
import { signal } from '@angular/core';
import { TestBed } from '@angular/core/testing';

import { SoundEffects } from '../../core/audio/sound-effects';
import { SoundName } from '../../core/audio/sound-recipes';
import { setPageHidden } from '../../core/audio/voice-recorder.testing';
import { Conversation } from '../chats/chats.model';
import { ChatCues } from './chat-cues';
import { ConversationStore } from './conversation-store';
import { ImageProposal, Message, PendingSend } from './conversation.model';

const message = (id: string, seq: number, overrides: Partial<Message> = {}): Message => ({
  id,
  conversation_id: 'c1',
  seq,
  author: 'character',
  kind: 'text',
  status: 'complete',
  read_state: null,
  active_variant_id: `v-${id}`,
  content: 'Arrivo!',
  variant_count: 1,
  edited_at: null,
  created_at: '2026-12-26T10:00:00.000Z',
  ...overrides,
});

const entry = (id: string, state: PendingSend['state']): PendingSend => ({
  clientMessageId: id,
  content: 'Ciao',
  state,
  error: null,
  createdAt: '2026-12-26T10:00:00.000Z',
});

const offer = (id: string): ImageProposal => ({
  id,
  conversation_id: 'c1',
  message_id: 'm2',
  scene: 'un selfie sul divano',
  reason: '',
  status: 'pending',
  job_id: null,
  created_at: '2026-12-26T10:00:00.000Z',
  decided_at: null,
});

describe('ChatCues (T-SND-02)', () => {
  const chat = signal<Partial<Conversation> | null>(null);
  const group = signal<readonly string[]>([]);
  const messages = signal<readonly Message[]>([]);
  const pending = signal<readonly PendingSend[]>([]);
  const proposal = signal<ImageProposal | null>(null);
  const stopping = signal<ReadonlySet<string>>(new Set());
  const askedReplies = signal<ReadonlySet<string>>(new Set());
  let heard: SoundName[];
  /** `SoundEffects` drops what it is asked, as while a voice message plays. */
  let quiet: boolean;
  const play = (name: SoundName): boolean => {
    if (!quiet) {
      heard.push(name);
    }
    return !quiet;
  };

  beforeEach(() => {
    chat.set(null);
    group.set([]);
    messages.set([]);
    pending.set([]);
    proposal.set(null);
    stopping.set(new Set());
    askedReplies.set(new Set());
    heard = [];
    quiet = false;
    TestBed.configureTestingModule({
      providers: [
        ChatCues,
        {
          provide: ConversationStore,
          useValue: { conversation: chat, group, messages, pending, proposal, stopping, askedReplies },
        },
        { provide: SoundEffects, useValue: { play } },
      ],
    });
    TestBed.inject(ChatCues);
    TestBed.tick();
  });

  afterEach(() => {
    TestBed.resetTestingModule();
    setPageHidden(false);
    Reflect.deleteProperty(document, 'visibilityState');
    vi.unstubAllGlobals();
  });

  /** Opens the chat with these messages, as one change of the store. */
  function open(...items: Message[]): void {
    chat.set({ id: 'c1' });
    messages.set(items);
    TestBed.tick();
  }

  /** Puts `item` in the place of the message with its id, or at the end, and returns what was heard for it. */
  function change(item: Message): SoundName[] {
    heard = [];
    messages.update((list) => [...list.filter((other) => other.id !== item.id), item].sort((a, b) => a.seq - b.seq));
    TestBed.tick();
    return heard;
  }

  it('hears nothing of what is there when a chat opens, also after another one', () => {
    pending.set([entry('p1', 'failed')]);
    proposal.set(offer('o1'));
    open(message('m1', 1, { author: 'user' }), message('m2', 2));
    chat.set({ id: 'c2' });
    messages.set([message('m9', 9)]);
    TestBed.tick();
    expect(heard).toEqual([]);
  });

  it('hears nothing of a recording that waits or fails while its chat loads, and hears what becomes of it later', () => {
    for (const state of ['sending', 'failed'] as const) {
      chat.set(null);
      pending.set([]);
      TestBed.tick();
      // The recordings are those of the whole app, so they are there before the chat is.
      pending.set([entry('p1', state)]);
      TestBed.tick();
      expect(heard).toEqual([]);
      open(message('m1', 1, { author: 'user' }));
      expect(heard).toEqual([]);
    }
    pending.set([entry('p1', 'sending')]);
    TestBed.tick();
    pending.set([entry('p1', 'failed')]);
    TestBed.tick();
    expect(heard).toEqual(['sent', 'alert']);
  });

  it('hears a reply once, when it is finished', () => {
    open(message('m1', 1, { author: 'user' }));
    expect(change(message('m2', 2, { status: 'queued' }))).toEqual([]);
    expect(change(message('m2', 2, { status: 'streaming' }))).toEqual([]);
    expect(change(message('m2', 2))).toEqual(['received']);
    // The event is repeated after the socket was away, and the sound of a spoken reply becomes ready later.
    expect(change(message('m2', 2, { content: 'Arrivo! ' }))).toEqual([]);
  });

  it('hears a message that comes finished, but not an older page or an edit', () => {
    open(message('m5', 5));
    expect(change(message('m6', 6))).toEqual(['received']);
    expect(change(message('m3', 3))).toEqual([]);
    expect(change(message('m5', 5, { edited_at: '2026-12-26T11:00:00.000Z' }))).toEqual([]);
    expect(change(message('m7', 7, { author: 'user' }))).toEqual([]);
  });

  it('hears one reply for each round of a group, and one that is written again', () => {
    group.set(['Alba', 'Dario', 'Luna']);
    open(message('m1', 1, { author: 'user' }), message('m2', 2), message('m3', 3, { author: 'user' }));
    change(message('m4', 4, { status: 'queued' }));
    change(message('m5', 5, { status: 'queued' }));
    expect(change(message('m4', 4))).toEqual(['received']);
    expect(change(message('m5', 5))).toEqual([]);
    // A character that answers another one is still in the round.
    change(message('m6', 6, { status: 'streaming' }));
    expect(change(message('m6', 6))).toEqual([]);
    change(message('m6', 6, { status: 'streaming' }));
    expect(change(message('m6', 6))).toEqual(['received']);

    change(message('m7', 7, { author: 'user' }));
    change(message('m8', 8, { status: 'streaming' }));
    expect(change(message('m8', 8))).toEqual(['received']);
  });

  it('hears a reply that the user asked a character for, also in a round that was heard', () => {
    group.set(['Alba', 'Dario', 'Luna']);
    open(message('m1', 1, { author: 'user' }));
    expect(change(message('m2', 2))).toEqual(['received']);
    askedReplies.set(new Set(['m3']));
    change(message('m3', 3, { status: 'queued' }));
    expect(change(message('m3', 3))).toEqual(['received']);
    // A character that answers it is in the same round.
    change(message('m4', 4, { status: 'queued' }));
    expect(change(message('m4', 4))).toEqual([]);
  });

  it('hears the next reply of a round when the first one could not be heard', () => {
    group.set(['Alba', 'Dario', 'Luna']);
    open(message('m1', 1, { author: 'user' }));
    quiet = true;
    expect(change(message('m2', 2))).toEqual([]);
    quiet = false;
    expect(change(message('m3', 3))).toEqual(['received']);
    expect(change(message('m4', 4))).toEqual([]);
  });

  it('leaves a round to the other sound while the page is hidden on a computer, and not on a phone', () => {
    group.set(['Alba', 'Dario', 'Luna']);
    open(message('m1', 1, { author: 'user' }));
    const whileHidden = (item: Message): void => {
      setPageHidden(true);
      quiet = true;
      change(item);
      setPageHidden(false);
      quiet = false;
    };
    // `ArrivalCue` plays there.
    whileHidden(message('m2', 2));
    expect(change(message('m3', 3))).toEqual([]);

    vi.stubGlobal('matchMedia', () => ({ matches: true }));
    change(message('m4', 4, { author: 'user' }));
    whileHidden(message('m5', 5));
    expect(change(message('m6', 6))).toEqual(['received']);
  });

  it('counts the replies that are there when the chat opens as the answer of their round', () => {
    group.set(['Alba', 'Dario', 'Luna']);
    open(message('m1', 1, { author: 'user' }), message('m2', 2));
    expect(change(message('m3', 3))).toEqual([]);
    change(message('m4', 4, { author: 'user' }));
    expect(change(message('m5', 5))).toEqual(['received']);
  });

  it('hears a photo as a photo, also one that is ready after a later reply, and the offer of one', () => {
    open(message('m1', 1, { author: 'user' }));
    change(message('m2', 2, { kind: 'image', status: 'queued' }));
    expect(change(message('m3', 3))).toEqual(['received']);
    expect(change(message('m2', 2, { kind: 'image' }))).toEqual(['photo']);

    heard = [];
    proposal.set(offer('o1'));
    TestBed.tick();
    proposal.set({ ...offer('o1') });
    TestBed.tick();
    expect(heard).toEqual(['received']);
  });

  it('hears what fails, and nothing of what the user stops', () => {
    open(message('m1', 1, { author: 'user' }));
    change(message('m2', 2, { status: 'streaming' }));
    expect(change(message('m2', 2, { status: 'failed' }))).toEqual(['alert']);
    // The transcript of a recording.
    change(message('m3', 3, { author: 'user', kind: 'voice', status: 'queued' }));
    expect(change(message('m3', 3, { author: 'user', kind: 'voice', status: 'failed' }))).toEqual(['alert']);

    for (const status of ['interrupted', 'failed', 'complete'] as const) {
      change(message('m4', 4, { status: 'streaming' }));
      stopping.set(new Set(['m4']));
      TestBed.tick();
      stopping.set(new Set());
      expect(change(message('m4', 4, { status }))).toEqual([]);
    }
  });

  it('hears a message that leaves, that does not arrive and that is tried again', () => {
    open();
    const states = (...entries: PendingSend[]): SoundName[] => {
      heard = [];
      pending.set(entries);
      TestBed.tick();
      return heard;
    };
    expect(states(entry('p1', 'sending'))).toEqual(['sent']);
    expect(states({ ...entry('p1', 'sending'), content: 'Ciao!' })).toEqual([]);
    expect(states(entry('p1', 'failed'))).toEqual(['alert']);
    expect(states(entry('p1', 'sending'))).toEqual(['sent']);
    expect(states()).toEqual([]);
    // Several at once are one sound: the one that matters most.
    expect(states(entry('p2', 'sending'), entry('p3', 'failed'))).toEqual(['alert']);
  });
});
