// lyr-details-memories: the Memoria tab of the details: the chat's newest memories in use and the link to all of them.
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../../core/i18n/translator';
import { ObIcon } from '../../../shared/ui/icon';
import { MemoryKind } from '../../memory/memory.model';
import { ConversationStore } from '../conversation-store';
import { ConversationDetailsStore } from './conversation-details-store';
import { DetailsFailure } from './details-failure';
import { dayText } from './details-text';

/**
 * The tone class of a kind's pill (styles/details.css): commitments green, limits danger, open threads neutral (the
 * pill's own look), the others violet.
 */
const KIND_TONE: Readonly<Partial<Record<MemoryKind, string>>> = {
  promise: 'ob-pill--green',
  decision: 'ob-pill--green',
  boundary: 'ob-pill--danger',
  open_thread: '',
};

/**
 * **Ricordi**: the newest memories of this chat that prompts use (active and uncertain, as the Memory Studio's default
 * filter), each with its kind, a lock when it is locked, its day and its text, then **Apri la memoria** to the Memory
 * Studio on this chat. While the chat has **Memoria condivisa** on, a note says that replies can also use the memories
 * of the other chats that have it on, which are not listed here.
 */
@Component({
  selector: 'lyr-details-memories',
  imports: [RouterLink, TranslatePipe, ObIcon, DetailsFailure],
  templateUrl: './details-memories.html',
  styleUrl: './details-memories.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsMemories {
  protected readonly details = inject(ConversationDetailsStore);
  protected readonly conversation = inject(ConversationStore);
  private readonly translator = inject(Translator);

  protected readonly rows = computed(() => {
    const now = new Date();
    return this.details.memories().data.map((memory) => ({
      id: memory.id,
      content: memory.content,
      locked: memory.locked,
      kind: `memory.kind.${memory.kind}` as TextKey,
      tone: KIND_TONE[memory.kind] ?? 'ob-pill--violet',
      when: dayText(memory.updated_at, now, this.translator),
    }));
  });
}
