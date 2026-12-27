// lyr-details-chat: the Chat tab of the details: who is in a group and who answers, how the chat was set up, what the
// character knows of the user, the linked worlds, the shared memory, the spontaneous messages, the debug mode and the
// chat's own actions.
import {
  ChangeDetectionStrategy,
  Component,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { Router } from '@angular/router';

import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey } from '../../../core/i18n/translator';
import { ObIcon } from '../../../shared/ui/icon';
import { Conversation, LANGUAGE_CODES, LanguageCode } from '../../chats/chats.model';
import { DeleteChatDialog } from '../../chats/delete-chat-dialog';
import { PERSONA_LIMITS } from '../../personas/persona.model';
import { ConversationStore } from '../conversation-store';
import { DetailsMode } from './conversation-details-store';
import { DetailsAnswers } from './details-answers';
import { DetailsMembers } from './details-members';
import { DetailsProactive } from './details-proactive';
import { DetailsVoice } from './details-voice';
import { DetailsWorlds } from './details-worlds';

/**
 * - In a group **Personaggi del gruppo** (`lyr-details-members`) and **Chi risponde** (`lyr-details-answers`, P33.6).
 * - The setup, fixed when the chat started: **Scenario** (the title of the chat's copy, when it has one), **Lingua
 *   della chat** and **Persona** (a name only: it never changes), with a note that says so.
 * - **Cosa sa di te**: the note of this chat about the user, saved with `PATCH` and applied from the next reply
 *   (P11.4). **Salva la nota** is enabled only while the text differs from the saved note.
 * - **Mondi di questa chat** (`lyr-details-worlds`, P31.5): the books that its replies read and why, and the links of
 *   this chat to change.
 * - **Memoria condivisa**, a switch: while on, this chat and the others of the same character and persona that have it
 *   on use each other's memories (ADR 0079).
 * - **Messaggi spontanei** (`lyr-details-proactive`, P07.7): whether the character may write first in this chat, and the
 *   rules it follows. Not in a group, where nobody writes first.
 * - **Risposte vocali** (`lyr-details-voice`, P24.9): when the character answers with its voice in this chat.
 * - **Modalità debug**, a switch that is off for a new chat: while on, the character goes along with every request of
 *   the user and does what the user says; the safety limits stay.
 * - Both switches are saved with `PATCH` at once; a refusal puts the switch back and shows in the screen's error
 *   banner.
 * - **Fissa in alto** or **Rimuovi dalla cima**, **Archivia** or **Ripristina dall'archivio**, and **Elimina la chat**,
 *   which opens the one confirmation (`lyr-delete-chat-dialog`) and, once the chat is deleted for good, goes to
 *   `/chats` (the header menu's actions).
 */
@Component({
  selector: 'lyr-details-chat',
  imports: [
    TranslatePipe,
    DeleteChatDialog,
    DetailsAnswers,
    DetailsMembers,
    DetailsProactive,
    DetailsVoice,
    DetailsWorlds,
    ObIcon,
  ],
  templateUrl: './details-chat.html',
  styleUrl: './details-chat.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsChat {
  /** The form of the details; on the phone page, deleting replaces the page's history entry. */
  readonly mode = input.required<DetailsMode>();

  protected readonly conversation = inject(ConversationStore);
  private readonly router = inject(Router);
  private readonly deleteChat = viewChild.required(DeleteChatDialog);

  protected readonly noteLimit = PERSONA_LIMITS.note;
  /** The text in the note field while it differs from the saved note; null when it does not. */
  protected readonly noteDraft = signal<string | null>(null);
  protected readonly noteSaved = signal(false);
  /** True while the new state of **Memoria condivisa** is being saved. */
  protected readonly shareSaving = signal(false);
  /** True while the new state of **Modalità debug** is being saved. */
  protected readonly debugSaving = signal(false);
  protected readonly noteText = computed(
    () => this.noteDraft() ?? this.conversation.conversation()?.persona_note ?? '',
  );
  protected readonly noteChanged = computed(
    () => this.noteDraft() !== null && this.noteDraft() !== (this.conversation.conversation()?.persona_note ?? ''),
  );
  protected readonly language = computed<TextKey | null>(() => {
    const code = this.conversation.conversation()?.effective_language ?? '';
    return (LANGUAGE_CODES as readonly string[]).includes(code) ? `language.${code as LanguageCode}` : null;
  });
  /** The ids of the characters that are in the chat, as one key. */
  protected readonly people = computed(() => this.conversation.characters().map(({ id }) => id).join(' '));
  private readonly chatId = computed(() => this.conversation.conversation()?.id ?? null);

  constructor() {
    // Another chat starts with its own saved note.
    effect(() => {
      this.chatId();
      untracked(() => {
        this.noteDraft.set(null);
        this.noteSaved.set(false);
      });
    });
  }

  protected typedNote(event: Event): void {
    this.noteSaved.set(false);
    this.noteDraft.set((event.target as HTMLTextAreaElement).value);
  }

  /** Saves the note; on success the field shows the saved text again and says so, on failure the draft stays. */
  protected async saveNote(event: Event): Promise<void> {
    event.preventDefault();
    if (await this.conversation.saveNote(this.noteText())) {
      this.noteDraft.set(null);
      this.noteSaved.set(true);
    }
  }

  protected async pin(): Promise<void> {
    await this.conversation.togglePin();
  }

  protected async archive(): Promise<void> {
    await this.conversation.toggleArchive();
  }

  /** Sends the switch's new state; on a refusal the switch shows the saved state again. */
  protected async toggleSharedMemory(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (this.shareSaving()) {
      input.checked = this.conversation.conversation()?.shares_memory ?? false;
      return;
    }
    this.shareSaving.set(true);
    const saved = await this.conversation.setSharesMemory(input.checked);
    this.shareSaving.set(false);
    if (!saved) {
      input.checked = this.conversation.conversation()?.shares_memory ?? false;
    }
  }

  /** Sends the debug switch's new state, like toggleSharedMemory. */
  protected async toggleDebugMode(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    if (this.debugSaving()) {
      input.checked = this.conversation.conversation()?.debug_mode ?? false;
      return;
    }
    this.debugSaving.set(true);
    const saved = await this.conversation.setDebugMode(input.checked);
    this.debugSaving.set(false);
    if (!saved) {
      input.checked = this.conversation.conversation()?.debug_mode ?? false;
    }
  }

  /** **Elimina la chat**: asks once before the chat is deleted for good. */
  protected remove(chat: Conversation): void {
    this.deleteChat().open(chat);
  }

  /** The chat is gone: the list takes the screen; on the phone page it replaces the page's history entry. */
  protected async chatDeleted(): Promise<void> {
    await this.router.navigate(['/chats'], { replaceUrl: this.mode() === 'page' });
  }
}
