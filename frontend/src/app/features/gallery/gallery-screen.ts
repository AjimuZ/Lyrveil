// Screen 6 of docs/frontend.md: the Immagini screen, a gallery with filters, paging and a lightbox.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  OnInit,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  viewChild,
} from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { Character } from '../chats/chats.model';
import { GalleryStore } from './gallery-store';
import { GalleryImage, IMAGE_PURPOSES, ImagePurpose, NO_FILTERS } from './gallery.model';
import { PhotoViewer } from './photo-viewer';
import { ViewerPhoto, photoFileName, photoMoment } from './photo.model';

const PURPOSE_TEXT: Readonly<Record<ImagePurpose, TextKey>> = {
  chat: 'gallery.purpose.chat',
  avatar: 'gallery.purpose.avatar',
  profile: 'gallery.purpose.profile',
  scene: 'gallery.purpose.scene',
  variant: 'gallery.purpose.variant',
};

/**
 * The gallery, titled **Immagini**. A square grid of thumbnails (`/media/images/{id}/thumbnail`, so the list loads with
 * ComfyUI off and never pulls an original) that the browser fetches lazily, filtered by character and purpose, with
 * **Carica altre** for the next page. A thumbnail opens the photo viewer (`lyr-photo-viewer`) on it, which steps through
 * the loaded images. The gallery adds the purpose beside the date; the request, a link to the source chat and
 * **Mantieni il seed**; and the technical data (prompts, aspect, seed, steps, CFG, profile, preset and workflow) folded
 * in **Dettagli tecnici**, a native `details`. **Rigenera** (a new variant in the source chat) exists only for images of
 * a chat, as the API allows; **Elimina** asks for a confirmation in a bar under the top row and puts the focus on its
 * **Annulla**.
 */
@Component({
  selector: 'lyr-gallery-screen',
  imports: [RouterLink, TranslatePipe, ObEmptyState, ObIcon, ObSkeleton, PhotoViewer],
  templateUrl: './gallery-screen.html',
  styleUrl: './gallery-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class GalleryScreen implements OnInit {
  /**
   * The character to filter on, from the `character` query parameter (the details' **Immagini** links). With it the
   * gallery opens on that character's images of every purpose; without it the filters of the last visit stay.
   */
  readonly character = input<string | undefined>();
  /** The image to open in the viewer, from the `image` query parameter (**Apri in Immagini** of a photo in a chat). */
  readonly image = input<string | undefined>();

  protected readonly store = inject(GalleryStore);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly cancelDelete = viewChild<ElementRef<HTMLButtonElement>>('cancelDelete');

  protected readonly purposes = IMAGE_PURPOSES.map((value) => ({ value, label: PURPOSE_TEXT[value] }));
  protected readonly characters = signal<readonly Character[]>([]);
  /** The id of the image in the viewer, or null while it is closed. */
  protected readonly viewed = signal<string | null>(null);
  /** The image of the `image` parameter, which the loaded pages may not hold, while the viewer shows it. */
  private readonly linked = signal<GalleryImage | null>(null);
  /** What the viewer steps through: the loaded images, then the linked one when it is older than all of them. */
  private readonly listed = computed(() => {
    const items = this.store.items();
    const linked = this.linked();
    return linked === null || items.some((item) => item.id === linked.id) ? items : [...items, linked];
  });
  protected readonly photos = computed(() => this.listed().map((image) => this.photoOf(image)));
  protected readonly selected = computed(() => this.listed().find((image) => image.id === this.viewed()) ?? null);
  protected readonly confirmingDelete = signal(false);
  protected readonly keepSeed = signal(false);
  protected readonly busy = signal(false);
  /** Set after **Rigenera** was accepted: the new image arrives in the source chat. */
  protected readonly regenerated = signal(false);

  constructor() {
    // The confirmation bar appears away from the Elimina button that opened it, so the keyboard follows it there.
    effect(() => {
      if (this.confirmingDelete()) {
        afterNextRender(() => this.cancelDelete()?.nativeElement.focus(), { injector: this.injector });
      }
    });
  }

  ngOnInit(): void {
    this.store.clearActionError();
    const character = this.character();
    void this.store.load(character ? { ...NO_FILTERS, characterId: character } : this.store.filters());
    void this.store.listCharacters().then(
      (found) => this.characters.set(found),
      () => this.characters.set([]),
    );
    const image = this.image();
    if (image) {
      void this.openLinked(image);
    }
  }

  protected filterCharacter(event: Event): void {
    void this.store.load({ ...this.store.filters(), characterId: this.valueOf(event) });
  }

  protected filterPurpose(event: Event): void {
    void this.store.load({ ...this.store.filters(), purpose: this.valueOf(event) as ImagePurpose | '' });
  }

  /** Opens the viewer on the image `id`, moves it there, or closes it with null. Each photo starts with nothing asked. */
  protected show(id: string | null): void {
    this.store.clearActionError();
    this.confirmingDelete.set(false);
    this.keepSeed.set(false);
    this.regenerated.set(false);
    this.viewed.set(id);
    if (id === null) {
      this.linked.set(null);
    }
  }

  /** Reads the image a link names and opens it. When it is gone the screen says so above the grid. */
  private async openLinked(id: string): Promise<void> {
    const image = await this.store.find(id);
    if (image !== null) {
      this.linked.set(image);
      this.show(image.id);
    }
  }

  protected async confirmRemove(): Promise<void> {
    const image = this.selected();
    if (image === null || this.busy()) {
      return;
    }
    this.busy.set(true);
    try {
      if (await this.store.remove(image)) {
        this.show(null);
      }
    } finally {
      this.busy.set(false);
      this.confirmingDelete.set(false);
    }
  }

  protected async regenerate(): Promise<void> {
    const image = this.selected();
    if (image === null || this.busy()) {
      return;
    }
    this.busy.set(true);
    try {
      this.regenerated.set(await this.store.regenerate(image, this.keepSeed()));
    } finally {
      this.busy.set(false);
    }
  }

  private photoOf(image: GalleryImage): ViewerPhoto {
    const character = this.characters().find((candidate) => candidate.id === image.character_id);
    return {
      id: image.id,
      url: image.url,
      alt: image.user_request,
      name: character?.full_name ?? this.translator.t('gallery.meta.noCharacter'),
      avatarUrl: character?.avatar_url ?? null,
      when: photoMoment(image.created_at, new Date(), this.translator),
      kind: this.translator.t(PURPOSE_TEXT[image.purpose]),
      fileName: photoFileName(image.id, image.created_at),
    };
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement).value;
  }

  protected checked(event: Event): boolean {
    return (event.target as HTMLInputElement).checked;
  }
}
