// lyr-delete-chat-dialog: the one confirmation before a chat is deleted for good, shared by the chat list, the
// conversation's header and its details.
import { ChangeDetectionStrategy, Component, computed, inject, output, signal } from '@angular/core';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { ObDialog } from '../../shared/ui/dialog';
import { ChatsStore } from './chats-store';
import { Conversation } from './chats.model';

/**
 * A modal `ob-dialog` opened by `open(conversation)`: **Eliminare la chat «‹titolo›»?**, a line that says the chat is
 * deleted for good and cannot be recovered, the checkbox **Elimina anche le foto di questa chat dalla galleria**
 * (checked each time the dialog opens), **Annulla** and **Elimina**. There is no other step.
 *
 * **Elimina** calls `ChatsStore.remove` with the checkbox's value: the row leaves the list and the chat's unsent text
 * leaves the browser. Then the dialog closes, the shell's live region says **Conversazione «‹titolo›» eliminata.** and
 * `deleted` fires, so a host that shows the chat can leave it. A refusal (a 409 while a reply or a picture of the chat
 * is being made) keeps the dialog open with the server's reason. One request runs at a time; while it runs the
 * backdrop does not close the dialog, and a close by Esc or **Annulla** only drops the reason of a later refusal.
 */
@Component({
  selector: 'lyr-delete-chat-dialog',
  imports: [TranslatePipe, ObDialog],
  templateUrl: './delete-chat-dialog.html',
  styleUrl: './delete-chat-dialog.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeleteChatDialog {
  /** Fires with the chat once the server deleted it. */
  readonly deleted = output<Conversation>();

  private readonly chats = inject(ChatsStore);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);

  /** The chat the dialog asks about; the dialog is open while it is set. */
  protected readonly target = signal<Conversation | null>(null);
  /** Whether the chat's pictures go too: checked by default. */
  protected readonly withImages = signal(true);
  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);
  protected readonly title = computed(() => {
    const chat = this.target();
    return chat === null ? '' : this.translator.t('chats.delete.title', { title: chat.title });
  });

  /** Asks about `conversation`, with the photos checked. Does nothing while a deletion is still running. */
  open(conversation: Conversation): void {
    if (this.busy()) {
      return;
    }
    this.withImages.set(true);
    this.error.set(null);
    this.target.set(conversation);
  }

  /** The dialog closed: by Esc, a click on the backdrop or **Annulla**. */
  protected openChanged(open: boolean): void {
    if (!open) {
      this.target.set(null);
    }
  }

  protected checked(event: Event): boolean {
    return (event.target as HTMLInputElement).checked;
  }

  /** **Elimina**: deletes the chat, with its pictures when the box is checked. */
  protected async confirm(): Promise<void> {
    const chat = this.target();
    if (chat === null || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      await this.chats.remove(chat, this.withImages());
    } catch (failure) {
      if (this.target() === chat) {
        this.error.set(toApiError(failure));
      }
      return;
    } finally {
      this.busy.set(false);
    }
    if (this.target() === chat) {
      this.target.set(null);
    }
    this.announcer.announce(this.translator.t('chats.deleted', { title: chat.title }));
    this.deleted.emit(chat);
  }
}
