// lyr-reply-memories: "Perché questa risposta", the memories a reply had when it was written.
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';
import { RouterLink } from '@angular/router';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { ObDialog } from '../../shared/ui/dialog';
import { MEMORY_KINDS } from '../memory/memory.model';
import { ConversationStore } from './conversation-store';
import { Message } from './conversation.model';

/** One memory of `GET /messages/{id}/memories`. `content` is its text now, null once it was deleted. */
interface MemoryBehind {
  readonly id: string;
  readonly type: 'memory' | 'episode';
  readonly kind: string;
  /** `profile` for a basic fact about the user that every reply of the chat has, `recalled` for the others. */
  readonly place: 'recalled' | 'profile';
  /** Whether the words the user wrote then stood beside it. */
  readonly quoted: boolean;
  readonly content: string | null;
  /** The chat it was learned in, and that chat's title when it is not this one. */
  readonly conversation_id: string;
  readonly origin_title: string | null;
}

interface ReplyMemoriesAnswer {
  /** False when nothing is stored for the version on screen, which is not the same as a reply without memories. */
  readonly recorded: boolean;
  readonly memories: readonly MemoryBehind[];
}

/**
 * A modal `ob-dialog` that `open(message)` fills with the memories that were in the prompt of the version of the reply
 * on screen (`GET /messages/{id}/memories`): each one's kind, its text as it is now, whether the character always has it
 * at hand, whether it had the user's words of then beside it and, when it was learned in another chat, which one.
 * **Apri nella memoria** goes to it in the Memory Studio; an event goes to the Eventi tab. The text says that these are
 * the memories the character had, because having one does not prove that it made the reply. A reply without memories and
 * a version with nothing stored each say so.
 */
@Component({
  selector: 'lyr-reply-memories',
  imports: [RouterLink, TranslatePipe, ObDialog],
  templateUrl: './reply-memories.html',
  styleUrl: './reply-memories.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ReplyMemories {
  private readonly api = inject(ApiClient);
  private readonly store = inject(ConversationStore);

  private messageId = '';
  private ticket = 0;

  protected readonly isOpen = signal(false);
  /** The character that wrote the reply: the memories are its own. */
  protected readonly who = signal(this.store.character(null));
  protected readonly answer = signal<ReplyMemoriesAnswer | null>(null);
  protected readonly error = signal<ApiError | null>(null);
  protected readonly rows = computed(() =>
    (this.answer()?.memories ?? []).map((memory) => ({
      ...memory,
      label: labelOf(memory),
      target:
        memory.type === 'memory'
          ? { conversation: memory.conversation_id, memory: memory.id }
          : { conversation: memory.conversation_id, tab: 'events' },
    })),
  );

  open(message: Message): void {
    this.messageId = message.id;
    this.who.set(this.store.characterOf(message));
    this.isOpen.set(true);
    void this.load();
  }

  protected async load(): Promise<void> {
    const ticket = ++this.ticket;
    this.answer.set(null);
    this.error.set(null);
    try {
      const answer = await firstValueFrom(
        this.api.get<ReplyMemoriesAnswer>(`/messages/${encodeURIComponent(this.messageId)}/memories`),
      );
      if (ticket === this.ticket) {
        this.answer.set(answer);
      }
    } catch (failure) {
      if (ticket === this.ticket) {
        this.error.set(toApiError(failure));
      }
    }
  }
}

/** The kind in the words of the Memory Studio; an event, and a kind this version does not know, count as an event. */
function labelOf(memory: MemoryBehind): TextKey {
  const known = MEMORY_KINDS.find((kind) => kind === memory.kind);
  return `memory.kind.${known ?? 'narrative_event'}`;
}
