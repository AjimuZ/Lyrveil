// lyr-details-chat: the Chat tab of the details: how the chat was set up, what the character knows of the user, the
// linked worlds and the chat's own actions.
import { ChangeDetectionStrategy, Component, computed, effect, inject, input, signal, untracked } from '@angular/core';
import { Router } from '@angular/router';

import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { TextKey } from '../../../core/i18n/translator';
import { ObIcon } from '../../../shared/ui/icon';
import { LANGUAGE_CODES, LanguageCode } from '../../chats/chats.model';
import { WorldLinks } from '../../lore/world-links';
import { PERSONA_LIMITS } from '../../personas/persona.model';
import { ConversationStore } from '../conversation-store';
import { DetailsMode } from './conversation-details-store';

/**
 * - The setup, fixed when the chat started: **Scenario** (the title of the chat's copy, when it has one), **Lingua
 *   della chat** and **Persona** (a name only: it never changes), with a note that says so.
 * - **Cosa sa di te**: the note of this chat about the user, saved with `PATCH` and applied from the next reply
 *   (P11.4). **Salva la nota** is enabled only while the text differs from the saved note.
 * - **Mondi collegati** (`lyr-world-links`, P12.5b): link and unlink worlds for this chat.
 * - **Fissa in alto** or **Rimuovi dalla cima**, **Archivia** or **Ripristina dall'archivio**, and **Elimina la chat**,
 *   which deletes it and goes to `/chats`, where the list offers to restore it (the header menu's actions).
 */
@Component({
  selector: 'lyr-details-chat',
  imports: [TranslatePipe, ObIcon, WorldLinks],
  templateUrl: './details-chat.html',
  styleUrl: './details-chat.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsChat {
  /** The form of the details; on the phone page, deleting replaces the page's history entry. */
  readonly mode = input.required<DetailsMode>();

  protected readonly conversation = inject(ConversationStore);
  private readonly router = inject(Router);

  protected readonly noteLimit = PERSONA_LIMITS.note;
  /** The text in the note field while it differs from the saved note; null when it does not. */
  protected readonly noteDraft = signal<string | null>(null);
  protected readonly noteSaved = signal(false);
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

  /** Deletes the chat; the list at `/chats` then shows the notice that restores it. */
  protected async remove(): Promise<void> {
    if (await this.conversation.removeChat()) {
      await this.router.navigate(['/chats'], { replaceUrl: this.mode() === 'page' });
    }
  }
}
