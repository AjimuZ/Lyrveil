// lyr-download-chat-dialog: what the file of a chat holds and that it is not encrypted, before it is downloaded.
import { ChangeDetectionStrategy, Component, computed, inject, signal } from '@angular/core';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { ObDialog } from '../../shared/ui/dialog';
import { ChatDownload } from './chat-download';
import { Conversation } from './chats.model';

/**
 * A modal `ob-dialog` opened by `open(conversation)`: **Scaricare la chat «‹titolo›»?**, what the file holds, that it
 * is not encrypted, **Annulla** and **Scarica**. Once the browser has the file the dialog closes and the shell's live
 * region says so. A failure keeps it open with the reason. One download runs at a time.
 */
@Component({
  selector: 'lyr-download-chat-dialog',
  imports: [TranslatePipe, ObDialog],
  templateUrl: './download-chat-dialog.html',
  styleUrl: './download-chat-dialog.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DownloadChatDialog {
  private readonly download = inject(ChatDownload);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);

  /** The chat the dialog asks about; the dialog is open while it is set. */
  protected readonly target = signal<Conversation | null>(null);
  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);
  protected readonly title = computed(() => {
    const chat = this.target();
    return chat === null ? '' : this.translator.t('chats.download.title', { title: chat.title });
  });

  /** Asks about `conversation`. Does nothing while a download is still running. */
  open(conversation: Conversation): void {
    if (this.busy()) {
      return;
    }
    this.error.set(null);
    this.target.set(conversation);
  }

  /** The dialog closed: by Esc, a click on the backdrop or **Annulla**. */
  protected openChanged(open: boolean): void {
    if (!open) {
      this.target.set(null);
    }
  }

  /** **Scarica**. */
  protected async confirm(): Promise<void> {
    const chat = this.target();
    if (chat === null || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      await this.download.save(chat.id);
    } catch (failure) {
      this.error.set(toApiError(failure));
      return;
    } finally {
      this.busy.set(false);
    }
    this.target.set(null);
    this.announcer.announce(this.translator.t('chats.download.done'));
  }
}
