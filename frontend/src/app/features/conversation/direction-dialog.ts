// lyr-direction-dialog: the line in which the user writes a direction for the new version of a reply.
import { ChangeDetectionStrategy, Component, inject, output, signal } from '@angular/core';

import { ApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { ObDialog } from '../../shared/ui/dialog';
import { ConversationStore } from './conversation-store';
import { MAX_DIRECTION_CHARS, Message } from './conversation.model';

/**
 * A modal `ob-dialog` opened by `open(message)` (**Scrivi un'indicazione…**, ADR 0101): one line of at most
 * `MAX_DIRECTION_CHARS` characters, **Annulla** and **Rigenera**, which Enter presses too. The line holds for that new
 * version only.
 *
 * Once the server has queued the version, the dialog closes and `asked` fires. A refusal, such as the content guard's,
 * keeps it open with the server's reason and the line as it was typed. One request runs at a time; a dialog closed by Esc
 * while it runs leaves the reason of a refusal to the screen's banner.
 */
@Component({
  selector: 'lyr-direction-dialog',
  imports: [TranslatePipe, ObDialog],
  templateUrl: './direction-dialog.html',
  styleUrl: './direction-dialog.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DirectionDialog {
  /** Fires once the new version is asked for. */
  readonly asked = output();

  private readonly store = inject(ConversationStore);

  protected readonly max = MAX_DIRECTION_CHARS;
  /** The reply to write again; the dialog is open while it is set. */
  protected readonly target = signal<Message | null>(null);
  protected readonly text = signal('');
  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);

  /** Asks for the direction of a new version of `message`, with an empty line. Does nothing while a request runs. */
  open(message: Message): void {
    if (this.busy()) {
      return;
    }
    this.text.set('');
    this.error.set(null);
    this.target.set(message);
  }

  close(): void {
    this.target.set(null);
  }

  /** The dialog closed: by Esc, a click on the backdrop or **Annulla**. */
  protected openChanged(open: boolean): void {
    if (!open) {
      this.close();
    }
  }

  protected typed(event: Event): void {
    this.text.set((event.target as HTMLInputElement).value);
  }

  /** **Rigenera**: asks for the new version with the line. */
  protected async send(event: Event): Promise<void> {
    event.preventDefault();
    const message = this.target();
    const text = this.text().trim();
    if (message === null || text === '' || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    const queued = await this.store.regenerate(message, { text });
    this.busy.set(false);
    if (this.target() !== message) {
      return;
    }
    if (queued) {
      this.close();
      this.asked.emit();
    } else {
      this.error.set(this.store.actionError());
      this.store.clearActionError();
    }
  }
}
