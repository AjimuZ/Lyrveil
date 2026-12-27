// The menu of Fai parlare (T-GRP-21, ADR 0120): who can write now, and why somebody or everybody cannot.
import { signal } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { Conversation } from '../chats/chats.model';
import { ConversationStore, ShownCharacter } from './conversation-store';
import { MAX_ROUND_REPLIES, Message } from './conversation.model';
import { SpeakMenu } from './speak-menu';

const character = (id: string, name: string, place: number): ShownCharacter => ({
  id,
  name,
  fullName: `${name} Neri`,
  avatarUrl: null,
  place,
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
  created_at: '2026-12-26T10:00:00.000Z',
  ...overrides,
});
const mine = (id: string, seq: number, overrides: Partial<Message> = {}): Message =>
  message(id, seq, { author: 'user', character_id: null, ...overrides });
const waiting = { status: 'queued', content: '' } as const;

const HINT = 'Chi scegli scrive adesso, senza aspettare un tuo messaggio.';
const NOTHING_WRITTEN = 'Scrivi prima un messaggio: poi puoi scegliere chi risponde.';
const ENOUGH = 'Hanno già scritto in tanti: rispondi anche tu, poi continuano loro.';
const BUSY = 'Sta già rispondendo';

describe('SpeakMenu (T-GRP-21)', () => {
  const conversation = signal<Partial<Conversation> | null>(null);
  const messages = signal<readonly Message[]>([]);
  const hasOlder = signal(false);
  const asking = signal<ReadonlySet<string>>(new Set());
  const askedReplies = signal<ReadonlySet<string>>(new Set());
  let fixture: ComponentFixture<SpeakMenu>;
  let picked: string[];

  beforeEach(() => {
    conversation.set({ id: 'c1', status: 'active' });
    messages.set([mine('u1', 1)]);
    hasOlder.set(false);
    asking.set(new Set());
    askedReplies.set(new Set());
    const characters = signal([character('ch1', 'Alba', 0), character('ch2', 'Dario', 1), character('ch3', 'Chiara', 2)]);
    TestBed.configureTestingModule({
      providers: [
        {
          provide: ConversationStore,
          useValue: { conversation, messages, hasOlder, asking, askedReplies, characters },
        },
      ],
    });
    fixture = TestBed.createComponent(SpeakMenu);
    picked = [];
    fixture.componentInstance.picked.subscribe((id) => picked.push(id));
    fixture.detectChanges();
  });

  const root = (): HTMLElement => fixture.nativeElement as HTMLElement;
  const items = (): HTMLButtonElement[] => [...root().querySelectorAll<HTMLButtonElement>('[role="menuitem"]')];
  /** What the line above the characters says, and each character that cannot write, with the reason of its own. */
  const shown = (): { line: string | undefined; blocked: string[] } => {
    fixture.detectChanges();
    return {
      line: root().querySelector('#speak-hint')?.textContent?.trim(),
      blocked: items()
        .filter((item) => item.getAttribute('aria-disabled') === 'true')
        .map((item) =>
          [...item.querySelectorAll('span.name, span.busy')].map((part) => part.textContent?.trim()).join(' | '),
        ),
    };
  };

  it('offers each character that is in the group, also one that has just written', () => {
    messages.set([mine('u1', 1), message('a1', 2)]);
    expect(shown()).toEqual({ line: HINT, blocked: [] });
    expect(items().map((item) => item.querySelector('.name')?.textContent)).toEqual(['Alba', 'Dario', 'Chiara']);
    items()[1]?.click();
    expect(picked).toEqual(['ch2']);
  });

  it('says why nobody can write, and a press then does nothing', () => {
    const everybody = ['Alba', 'Dario', 'Chiara'];
    // The opening message of a scenario, and a recording that got no words.
    messages.set([message('a1', 1), mine('u1', 2, { kind: 'voice', status: 'failed', content: '' })]);
    expect(shown()).toEqual({ line: NOTHING_WRITTEN, blocked: everybody });
    items()[0]?.click();
    expect(picked).toEqual([]);

    // The message of the user can be among the older ones, which the server knows.
    hasOlder.set(true);
    expect(shown()).toEqual({ line: HINT, blocked: [] });

    conversation.set({ id: 'c1', status: 'archived' });
    messages.set([mine('u1', 1)]);
    expect(shown()).toEqual({ line: 'La chat è archiviata: ripristinala per far parlare qualcuno.', blocked: everybody });
  });

  it('counts the messages of characters since the last one of the user, as the server does', () => {
    const replies = Array.from({ length: MAX_ROUND_REPLIES - 1 }, (_, index) => message(`a${index}`, index + 3));
    const before = [message('a', 1), mine('u1', 2)];
    // A reply that failed and a photo without words are not read by anybody; a photo that is drawn is still to come.
    const uncounted = [
      message('f', 30, { status: 'failed' }),
      message('i', 31, { kind: 'image', content: '' }),
    ];
    messages.set([...before, ...replies, ...uncounted]);
    expect(shown().line).toBe(HINT);
    messages.set([...before, ...replies, ...uncounted, message('p', 32, { kind: 'image', ...waiting })]);
    expect(shown()).toEqual({ line: ENOUGH, blocked: ['Alba', 'Dario', 'Chiara'] });
    messages.update((list) => [...list, mine('u2', 33)]);
    expect(shown().line).toBe(HINT);
  });

  it('holds back who is already answering or was just asked, and not who sends a photo', () => {
    messages.set([
      mine('u1', 1),
      message('a1', 2, { status: 'streaming', content: '' }),
      message('d1', 3, { character_id: 'ch2', kind: 'image', ...waiting }),
    ]);
    expect(shown()).toEqual({ line: HINT, blocked: [`Alba | ${BUSY}`] });
    asking.set(new Set(['ch3']));
    expect(shown().blocked).toEqual([`Alba | ${BUSY}`, `Chiara | ${BUSY}`]);
  });

  it('lets one be chosen while all wait for the words of a recording, once', () => {
    messages.set([
      mine('n1', 1, { kind: 'voice', ...waiting }),
      message('a1', 2, waiting),
      message('d1', 3, { character_id: 'ch2', ...waiting }),
      // Another version of an earlier reply is not for the recording.
      message('c1', 4, { character_id: 'ch3', variant_count: 2, ...waiting }),
    ]);
    expect(shown().blocked).toEqual([`Chiara | ${BUSY}`]);
    askedReplies.set(new Set(['d1']));
    expect(shown().blocked).toEqual([`Dario | ${BUSY}`, `Chiara | ${BUSY}`]);
  });

  it('gives the focus to the first character when it opens, and the arrows move it', () => {
    const trigger = root().querySelector<HTMLButtonElement>('button.trigger');
    expect(trigger?.getAttribute('aria-label')).toBe('Fai parlare qualcuno');
    const panel = root().querySelector('#speak-menu') as HTMLElement;
    panel.dispatchEvent(Object.assign(new Event('toggle'), { newState: 'open' }));
    fixture.detectChanges();
    expect(trigger?.getAttribute('aria-expanded')).toBe('true');
    expect(document.activeElement).toBe(items()[0]);
    items()[0]?.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowDown', bubbles: true, cancelable: true }));
    expect(document.activeElement).toBe(items()[1]);
  });
});
