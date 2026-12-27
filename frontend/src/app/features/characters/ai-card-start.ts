// The Character Card of another application that a new character starts from (ADR 0119): the file the user picked, the
// text the model will read, the picture that came with it, and what the character in the form was written from.
import { DestroyRef, Injectable, inject, signal } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiError, toApiError } from '../../core/api/api-error';
import { Translator } from '../../core/i18n/translator';
import { AiCardOrigin, AiCardReading, KeptAiCard, keepsTheName, pictureFile } from './ai-card.model';
import { DraftResult } from './card.model';
import { CharactersStore } from './characters-store';
import { LookReading, emptyReason } from './look-reading';

/** The picture of the card, for as long as the page lives. */
export interface AiCardPicture {
  readonly file: File;
  /** The object URL that shows it. */
  readonly url: string;
  /**
   * What the safeguard of the look from a picture says of it: still asked, nothing against it, nobody could look at
   * it, or not a picture for a character.
   */
  readonly state: 'checking' | 'checked' | 'unchecked' | 'refused';
  /** The look that was read in it on that occasion; null when there is nothing to write in a card. */
  readonly look: LookReading | null;
}

/**
 * Holds the card at the opening question of the Creator, which provides it. The server reads the file and keeps
 * nothing, so the text lives here and goes back with the request of the draft. The draft in the browser keeps the text
 * and the choices; the file and its picture are too large for it, and go when the page is left.
 *
 * `card` is the card that the next character is written from, `origin` the one that the character in the form was
 * written from. They differ as soon as the user picks another file, or writes a character without one.
 *
 * The signals are for the screen and its panels to read; only the methods change them.
 */
@Injectable()
export class AiCardStart {
  private readonly store = inject(CharactersStore);
  private readonly translator = inject(Translator);
  /** Raised whenever another file is picked or the card goes, so that an answer still on its way is ignored. */
  private latest = 0;

  readonly card = signal<KeptAiCard | null>(null);
  /** Raised whenever a file is read or the card goes: what was said of the last card is over then. */
  readonly changes = signal(0);
  /** The file of `card`; null without a card, and once the page was left or reloaded. */
  readonly file = signal<File | null>(null);
  readonly picture = signal<AiCardPicture | null>(null);
  /** True while the server reads a file. */
  readonly reading = signal(false);
  /** Why the last file was not read; null when it was. */
  readonly failure = signal<ApiError | null>(null);
  readonly origin = signal<AiCardOrigin | null>(null);

  constructor() {
    inject(DestroyRef).onDestroy(() => {
      this.latest += 1;
      this.forgetPicture();
    });
  }

  /**
   * Reads `file` in place of the card that is here, and returns whether it did. The last file picked wins. A file that
   * the server refuses changes nothing but `failure`.
   */
  async read(file: File): Promise<boolean> {
    const ticket = ++this.latest;
    this.reading.set(true);
    this.failure.set(null);
    try {
      const reading = await this.store.readAiCard(file);
      if (ticket !== this.latest) {
        return false;
      }
      this.take(reading, file);
      return true;
    } catch (failure) {
      if (ticket === this.latest) {
        this.failure.set(toApiError(failure));
      }
      return false;
    } finally {
      if (ticket === this.latest) {
        this.reading.set(false);
      }
    }
  }

  setText(text: string): void {
    this.card.update((card) => card && { ...card, text });
  }

  usePicture(usePicture: boolean): void {
    this.card.update((card) => card && { ...card, usePicture });
  }

  /** Takes the card off. The character that was already written from it keeps its `origin`. */
  remove(): void {
    this.latest += 1;
    this.changes.update((count) => count + 1);
    this.reading.set(false);
    this.failure.set(null);
    this.card.set(null);
    this.file.set(null);
    this.forgetPicture();
  }

  /** Forgets everything, for a character that is saved or thrown away. */
  clear(): void {
    this.remove();
    this.origin.set(null);
  }

  /** Takes back what the browser kept. */
  restore(card: KeptAiCard | null, origin: AiCardOrigin | null): void {
    this.card.set(card);
    this.origin.set(origin);
  }

  /** Puts back the origin of the card that comes back in the form; null for one that was written without a card. */
  setOrigin(origin: AiCardOrigin | null): void {
    this.origin.set(origin);
  }

  /**
   * Takes the character of `result`, a new one, as the one in the form. Returns the picture to make its portrait: the
   * one of the card when the user chose it and the model kept the name, null otherwise. The beginning of the chat is the
   * model's own work and is kept unless the user says no; the lore is a stranger's and waits for a yes.
   */
  takeDraft(result: DraftResult): File | null {
    // Only the draft from a card says whether its text was shortened.
    const card = result.card_shortened === undefined ? null : this.card();
    if (card === null) {
      this.origin.set(null);
      return null;
    }
    // The picture is decided once, for the name that the model wrote. The rest follows the name in the form.
    const sameName = keepsTheName(card, result.card.identity.first_name);
    const chosen = card.usePicture && sameName ? (this.picture()?.file ?? null) : null;
    const left = sameName ? 'gone' : 'otherName';
    this.origin.set({
      name: card.name,
      first_name: card.first_name,
      shortened: result.card_shortened === true,
      pictureLeft: card.usePicture && chosen === null ? left : null,
      opening: result.opening ?? null,
      saveOpening: true,
      file: this.file(),
      loreEntries: card.lore_entries,
      addLore: false,
    });
    return chosen;
  }

  saveOpening(saveOpening: boolean): void {
    this.origin.update((origin) => origin && { ...origin, saveOpening });
  }

  addLore(addLore: boolean): void {
    this.origin.update((origin) => origin && { ...origin, addLore });
  }

  private take({ picture, ...reading }: AiCardReading, file: File): void {
    const kept = this.card();
    // After a reload the same file brings back what was lost, so what the user made of its text stays.
    const again = this.file() === null && kept?.original === reading.text;
    this.changes.update((count) => count + 1);
    this.card.set({
      ...reading,
      text: again ? kept.text : reading.text,
      original: reading.text,
      usePicture: false,
    });
    this.file.set(file);
    this.forgetPicture();
    if (picture !== null) {
      const image = pictureFile(picture);
      this.picture.set({ file: image, url: URL.createObjectURL(image), state: 'checking', look: null });
      void this.check(image);
    }
  }

  /**
   * Has the server look at `picture` before it can be chosen (`POST /look`, ADR 0116). The model that does it is
   * optional: without its answer the picture is `unchecked`, and the user is told.
   */
  private async check(picture: File): Promise<void> {
    let state: AiCardPicture['state'] = 'unchecked';
    let look: LookReading | null = null;
    try {
      if ((await firstValueFrom(this.store.lookState())) === 'ready') {
        const read = await firstValueFrom(this.store.readLook(picture, this.translator.language()));
        look = emptyReason(read) === null ? read : null;
        state = 'checked';
      }
    } catch (failure) {
      state = toApiError(failure).code === 'LOOK_PICTURE_REFUSED' ? 'refused' : 'unchecked';
    }
    // The answer is for the picture it was asked about: another card may be here by now.
    this.picture.update((shown) => (shown?.file === picture ? { ...shown, state, look } : shown));
  }

  private forgetPicture(): void {
    const picture = this.picture();
    if (picture !== null) {
      URL.revokeObjectURL(picture.url);
      this.picture.set(null);
    }
  }
}
