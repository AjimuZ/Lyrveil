// The import and export actions of the Creator's header: a character file in, the character picture or the JSON file
// out (ADR 0073).
import { ChangeDetectionStrategy, Component, effect, inject, input, signal, untracked } from '@angular/core';
import { Router } from '@angular/router';

import { ApiError, toApiError } from '../../core/api/api-error';
import { DownloadedFile, saveFile } from '../../core/files/downloaded-file';
import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { importCharacterFile } from './character-import';
import { CharactersStore } from './characters-store';

/**
 * **Importa un personaggio** takes a `.lyrveil-character.json` file or a `.lyrveil.png` character picture, creates the
 * character at once and opens it in the Creator. The character card of another application opens the Creator too, for a
 * new character (`importCharacterFile`). With `characterId` two exports follow: **Esporta come immagine**, the character
 * picture (the PNG of the primary avatar with the character inside), and **Esporta come file JSON**, the character with
 * all its images. A refusal shows the server's Italian reason, such as the 409 of a picture for a character with no
 * primary avatar.
 */
@Component({
  selector: 'lyr-card-actions',
  imports: [TranslatePipe],
  templateUrl: './card-actions.html',
  styleUrl: './card-actions.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class CardActions {
  private readonly store = inject(CharactersStore);
  private readonly router = inject(Router);

  /** The stored character whose export is offered; absent on a screen with no stored character. */
  readonly characterId = input<string>();

  protected readonly busy = signal(false);
  protected readonly error = signal<ApiError | null>(null);

  constructor() {
    // External sync: another character forgets the refusal shown for the previous one.
    effect(() => {
      this.characterId();
      untracked(() => this.error.set(null));
    });
  }

  /** Imports the picked file as a new character and opens it, or opens the Creator with the card of another application. */
  protected async pick(event: Event): Promise<void> {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    input.value = '';
    if (file === null) {
      return;
    }
    await this.run(() => importCharacterFile(this.store, this.router, file));
  }

  /** **Esporta come immagine**: saves the character picture. */
  protected async exportPicture(): Promise<void> {
    await this.save((id) => this.store.exportPicture(id));
  }

  /** **Esporta come file JSON**: saves the character file with all its images. */
  protected async exportJson(): Promise<void> {
    await this.save((id) => this.store.exportNative(id));
  }

  private async save(read: (id: string) => Promise<DownloadedFile>): Promise<void> {
    const id = this.characterId();
    if (id !== undefined) {
      await this.run(async () => saveFile(await read(id)));
    }
  }

  /** Runs `work` once at a time; a failure becomes `error`. */
  private async run(work: () => Promise<void>): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      await work();
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.busy.set(false);
    }
  }
}
