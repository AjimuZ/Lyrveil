// lyr-chat-photos: the photos of the open chat, full screen, with what the chat can do with one.
import { ChangeDetectionStrategy, Component, computed, inject, output, signal } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { PhotoViewer } from '../gallery/photo-viewer';
import { ViewerPhoto, photoFileName, photoMoment } from '../gallery/photo.model';
import { ConversationStore, isActive } from './conversation-store';
import { Message, imageOriginalUrl } from './conversation.model';

/**
 * `open(imageId)` shows a photo of the chat in the photo viewer, which steps through the photos of the messages loaded
 * so far and no others. Under the photo is the caption that came with it. **Apri in Immagini** opens it in the gallery,
 * where its request and its technical data are. **Rigenera** draws it again as another version of the message, and is
 * there only where the server accepts it: the last message of a chat that is not archived, from a character that is still
 * in it.
 *
 * A photo that is drawn again leaves its message until the new one is ready, so the viewer closes. The button that opened
 * it is gone too, and `redrawn` tells the screen to place the focus.
 */
@Component({
  selector: 'lyr-chat-photos',
  imports: [RouterLink, TranslatePipe, ObIcon, PhotoViewer],
  templateUrl: './chat-photos.html',
  styleUrl: './chat-photos.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatPhotos {
  readonly redrawn = output();

  protected readonly store = inject(ConversationStore);
  private readonly translator = inject(Translator);

  /** The id of the image in the viewer, or null while it is closed. */
  protected readonly viewed = signal<string | null>(null);
  protected readonly busy = signal(false);
  /** The last **Rigenera** of this photo was refused: the store holds the reason. */
  protected readonly refused = signal(false);
  /** Empty while the viewer is closed, so a long chat does not describe its photos at every message. */
  protected readonly photos = computed<readonly ViewerPhoto[]>(() =>
    this.viewed() === null ? [] : this.store.messages().flatMap((message) => this.photoOf(message)),
  );
  private readonly message = computed(() => {
    const id = this.viewed();
    return id === null ? null : (this.store.messages().find((message) => message.image_id === id) ?? null);
  });
  protected readonly caption = computed(() => this.message()?.content.trim() ?? '');
  /** The character that sent the photo, whose gallery holds it; null while the viewer is closed. */
  protected readonly characterId = computed(() => {
    const message = this.message();
    return message === null ? null : this.store.characterOf(message).id;
  });
  protected readonly canRedraw = computed(() => {
    const message = this.message();
    return (
      message !== null &&
      !isActive(message) &&
      this.store.messages().at(-1)?.id === message.id &&
      this.store.authorPresent(message) &&
      this.store.conversation()?.status === 'active'
    );
  });

  open(imageId: string): void {
    this.show(imageId);
  }

  protected show(id: string | null): void {
    this.refused.set(false);
    this.viewed.set(id);
  }

  protected async redraw(): Promise<void> {
    const message = this.message();
    if (message === null || this.busy()) {
      return;
    }
    this.busy.set(true);
    this.refused.set(false);
    const done = await this.store.redraw(message);
    this.busy.set(false);
    if (done) {
      this.redrawn.emit();
    } else {
      this.refused.set(true);
    }
  }

  private photoOf(message: Message): ViewerPhoto[] {
    const id = message.image_id;
    if (typeof id !== 'string') {
      return [];
    }
    const { name, avatarUrl } = this.store.characterOf(message);
    return [
      {
        id,
        url: imageOriginalUrl(id),
        alt: this.translator.t('conv.image.alt', { name }),
        name,
        avatarUrl,
        when: photoMoment(message.created_at, new Date(), this.translator),
        kind: '',
        fileName: photoFileName(id, message.created_at),
      },
    ];
  }
}
