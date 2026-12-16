// lyr-delete-character-dialog: the one confirmation before a character is deleted for good, shared by the characters
// grid and the profile.
import { ChangeDetectionStrategy, Component, computed, inject, output, signal } from '@angular/core';

import { ApiError, toApiError } from '../../core/api/api-error';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { ObDialog } from '../../shared/ui/dialog';
import { UnreadTotal } from '../chats/unread-total';
import { CharactersStore } from './characters-store';

/** What the confirmation needs of a character: a list item and a stored card both have it. */
export interface CharacterToDelete {
  readonly id: string;
  readonly full_name: string;
}

/**
 * A modal `ob-dialog` opened by `open(character)`: **Eliminare ‹nome completo›?**, the line **Verranno cancellate per
 * sempre anche tutte le sue chat, foto e ricordi.**, **Annulla** and **Elimina**. There is no other step: no preview and
 * no name to type.
 *
 * **Elimina** sends `POST /characters/{id}/purge` (`CharactersStore.purge`). Then the dialog closes, the navigation's
 * unread total is read again (the character's chats are gone), the shell's live region says **Hai eliminato ‹nome›.**
 * and `deleted` fires, so the host can drop the card or leave the profile. A refusal (a 409 while a job of the
 * character runs) keeps the dialog open with the server's reason. One request runs at a time; while it runs the
 * backdrop does not close the dialog.
 */
@Component({
  selector: 'lyr-delete-character-dialog',
  imports: [TranslatePipe, ObDialog],
  templateUrl: './delete-character-dialog.html',
  styleUrl: './delete-character-dialog.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DeleteCharacterDialog {
  /** Fires with the character once the server deleted it. */
  readonly deleted = output<CharacterToDelete>();

  private readonly store = inject(CharactersStore);
  private readonly unreadTotal = inject(UnreadTotal);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);

  /** The character the dialog asks about; the dialog is open while it is set. */
  protected readonly target = signal<CharacterToDelete | null>(null);
  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);
  protected readonly title = computed(() => {
    const character = this.target();
    return character === null ? '' : this.translator.t('characters.delete.title', { name: character.full_name });
  });

  /** Asks about `character`. Does nothing while a deletion is still running. */
  open(character: CharacterToDelete): void {
    if (this.busy()) {
      return;
    }
    this.error.set(null);
    this.target.set(character);
  }

  /** The dialog closed: by Esc, a click on the backdrop or **Annulla**. */
  protected openChanged(open: boolean): void {
    if (!open) {
      this.target.set(null);
    }
  }

  /** **Elimina**: deletes the character with its chats, pictures and memories. */
  protected async confirm(): Promise<void> {
    const character = this.target();
    if (character === null || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      await this.store.purge(character.id);
    } catch (failure) {
      if (this.target() === character) {
        this.error.set(toApiError(failure));
      }
      return;
    } finally {
      this.busy.set(false);
    }
    if (this.target() === character) {
      this.target.set(null);
    }
    this.unreadTotal.changed();
    this.announcer.announce(this.translator.t('characters.deleted', { name: character.full_name }));
    this.deleted.emit(character);
  }
}
