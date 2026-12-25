// lyr-remember-message: "Ricorda questo", which makes a memory by hand of what a message says.
import { ChangeDetectionStrategy, Component, computed, inject, output, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { ObDialog } from '../../shared/ui/dialog';
import { ObIcon } from '../../shared/ui/icon';
import { MAX_MEMORY_CHARS, MEMORY_KINDS, MemoryDetail, MemoryItem, MemoryKind, MemoryPage } from '../memory/memory.model';
import { ConversationStore } from './conversation-store';
import { Message } from './conversation.model';

/** The kinds a message of the user can become. A proposal for the card comes from the reading of the chat only. */
const USER_KINDS: readonly MemoryKind[] = MEMORY_KINDS.filter((kind) => kind !== 'identity_candidate');
/** The kinds a message of the character can become; the server refuses the others, which are about the user. */
const CHARACTER_KINDS: readonly MemoryKind[] = ['character_fact', 'narrative_event', 'promise', 'decision', 'open_thread'];

/** The answer of `POST /messages/{id}/remember`; `created` is false when a memory in use already said it. */
interface Remembered {
  readonly created: boolean;
  readonly memory: MemoryDetail;
}

/**
 * The text on one line, whole when it fits `room` characters. A longer one ends at the last sentence that fits, when
 * that keeps at least half of the room, or after its last whole word with an ellipsis.
 */
export function excerpt(text: string, room: number): string {
  const line = text.trim().replace(/\s+/g, ' ');
  if (line.length <= room) {
    return line;
  }
  const sentences = /^.*[.!?…](?= )/.exec(line.slice(0, room + 1))?.[0] ?? '';
  if (sentences.length * 2 >= room) {
    return sentences;
  }
  const start = line.slice(0, room - 1);
  const lastSpace = line.charAt(room - 1) === ' ' ? start.length : start.lastIndexOf(' ');
  // A text with no space is cut anywhere, but never through a character that takes two units, such as an emoji.
  return `${lastSpace > 0 ? start.slice(0, lastSpace) : start.replace(/[\uD800-\uDBFF]$/, '')}…`;
}

/**
 * A modal `ob-dialog` that `open(message)` fills with the words of the message after the name of who wrote them, so that
 * a sentence in the first person is never taken for the character's own, ready to be corrected, and with the kind of
 * memory. Saving writes a memory confirmed by the user (`POST /messages/{id}/remember`), with no model and no wait.
 *
 * The memories that the message has already given are listed too, because the same fact in other words would be
 * remembered twice: **Tieni questo** remembers one with its own words, and one in doubt, or of a kind this message
 * cannot give, has a link to its place in the Memory Studio. The dialog works without that list when it cannot be read.
 *
 * `remembered` gives the sentence that tells what happened, also when the dialog was closed before the answer arrived.
 */
@Component({
  selector: 'lyr-remember-message',
  imports: [RouterLink, TranslatePipe, ObDialog, ObIcon],
  templateUrl: './remember-message.html',
  styleUrl: './remember-message.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RememberMessage {
  readonly remembered = output<string>();

  private readonly api = inject(ApiClient);
  private readonly translator = inject(Translator);
  protected readonly store = inject(ConversationStore);

  protected readonly maxChars = MAX_MEMORY_CHARS;
  private messageId = '';
  /** Changes at every opening, so an answer that arrives later never touches the dialog of another message. */
  private ticket = 0;

  protected readonly isOpen = signal(false);
  /** The character's name when the dialog opened: the sentence of `remembered` is about it whatever chat is open then. */
  protected readonly name = signal('');
  protected readonly content = signal('');
  protected readonly kind = signal<MemoryKind>('user_fact');
  protected readonly kinds = signal<readonly MemoryKind[]>(USER_KINDS);
  protected readonly attempted = signal(false);
  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);
  private readonly given = signal<readonly MemoryItem[]>([]);

  protected readonly valid = computed(() => this.content().trim() !== '' && this.content().length <= MAX_MEMORY_CHARS);
  protected readonly known = computed(() =>
    this.given()
      .filter((memory) => memory.kind !== 'identity_candidate')
      .map((memory) => ({ ...memory, canKeep: memory.status === 'active' && this.kinds().includes(memory.kind) })),
  );

  open(message: Message): void {
    const chat = this.store.conversation();
    if (chat === null) {
      return;
    }
    const mine = message.author === 'user';
    const author = mine ? (chat.persona_name ?? this.translator.t('conv.remember.user')) : chat.character_name;
    const frame = this.translator.t('conv.remember.quote', { name: author, text: '' });
    const text = excerpt(message.content, MAX_MEMORY_CHARS - frame.length);
    this.messageId = message.id;
    this.name.set(chat.character_name);
    this.content.set(this.translator.t('conv.remember.quote', { name: author, text }));
    this.kinds.set(mine ? USER_KINDS : CHARACTER_KINDS);
    this.kind.set(mine ? 'user_fact' : 'character_fact');
    this.attempted.set(false);
    this.busy.set(false);
    this.error.set(null);
    this.given.set([]);
    this.isOpen.set(true);
    void this.readGiven(++this.ticket, chat.character_id);
  }

  protected kindLabel(kind: MemoryKind): TextKey {
    return `memory.kind.${kind}`;
  }

  protected typed(event: Event): void {
    this.content.set((event.target as HTMLTextAreaElement).value);
  }

  protected chooseKind(event: Event): void {
    this.kind.set((event.target as HTMLSelectElement).value as MemoryKind);
  }

  protected submit(event: Event): void {
    event.preventDefault();
    this.attempted.set(true);
    if (this.valid()) {
      void this.remember(this.content(), this.kind());
    }
  }

  /** Remembers `content`, once at a time. The dialog closes when it is done and stays open, with the reason, if not. */
  protected async remember(content: string, kind: MemoryKind): Promise<void> {
    if (this.busy()) {
      return;
    }
    const ticket = this.ticket;
    const name = this.name();
    this.busy.set(true);
    this.error.set(null);
    try {
      const path = `/messages/${encodeURIComponent(this.messageId)}/remember`;
      const answer = await firstValueFrom(this.api.post<Remembered>(path, { content, kind }));
      if (ticket === this.ticket) {
        this.isOpen.set(false);
      }
      this.remembered.emit(this.translator.t(outcome(answer), { name }));
    } catch (failure) {
      if (ticket === this.ticket) {
        this.error.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.ticket) {
        this.busy.set(false);
      }
    }
  }

  private async readGiven(ticket: number, characterId: string): Promise<void> {
    try {
      const query = { character_id: characterId, message_id: this.messageId, status: ['active', 'uncertain'] };
      const found = await firstValueFrom(this.api.get<MemoryPage>('/memories', query));
      if (ticket === this.ticket) {
        this.given.set(found.items);
      }
    } catch {
      // The list is a help: the server finds a memory with the same words by itself.
    }
  }
}

function outcome(answer: Remembered): TextKey {
  if (answer.created) {
    return 'conv.remember.done.new';
  }
  return answer.memory.status === 'uncertain' ? 'conv.remember.done.doubt' : 'conv.remember.done.known';
}
