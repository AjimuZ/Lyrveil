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
import { isTypingTarget } from '../../core/shell/shortcuts';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { Character } from '../chats/chats.model';
import { formatClock, formatDayLabel, relativeDay } from '../conversation/day-label';
import { GalleryStore } from './gallery-store';
import { GalleryImage, IMAGE_PURPOSES, ImagePurpose, NO_FILTERS } from './gallery.model';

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
 * **Carica altre** for the next page. A thumbnail opens the lightbox over the whole viewport: the character, the date
 * and the purpose; the original; the request, a link to the source chat and **Mantieni il seed**; and the technical
 * data (prompts, aspect, seed, steps, CFG, profile, preset and workflow) folded in **Dettagli tecnici**, a native
 * `details`. **Rigenera** (a new variant in the source chat) exists only for images of a chat, as the API allows;
 * **Elimina** asks for a confirmation in a bar under the top row and puts the focus on its **Annulla**. ← and → (and
 * two buttons) move to the previous or next loaded image without closing the lightbox.
 */
@Component({
  selector: 'lyr-gallery-screen',
  imports: [RouterLink, TranslatePipe, ObAvatar, ObEmptyState, ObIcon, ObSkeleton],
  templateUrl: './gallery-screen.html',
  styleUrl: './gallery-screen.scss',
  host: { '(document:keydown)': 'lightboxKey($event)' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class GalleryScreen implements OnInit {
  /**
   * The character to filter on, from the `character` query parameter (the details' **Immagini** links). With it the
   * gallery opens on that character's images of every purpose; without it the filters of the last visit stay.
   */
  readonly character = input<string | undefined>();

  protected readonly store = inject(GalleryStore);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly dialog = viewChild.required<ElementRef<HTMLDialogElement>>('lightbox');
  private readonly cancelDelete = viewChild<ElementRef<HTMLButtonElement>>('cancelDelete');

  protected readonly purposes = IMAGE_PURPOSES.map((value) => ({ value, label: PURPOSE_TEXT[value] }));
  protected readonly characters = signal<readonly Character[]>([]);
  /** The image in the lightbox, or null while it is closed. */
  protected readonly selected = signal<GalleryImage | null>(null);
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
  }

  protected filterCharacter(event: Event): void {
    void this.store.load({ ...this.store.filters(), characterId: this.valueOf(event) });
  }

  protected filterPurpose(event: Event): void {
    void this.store.load({ ...this.store.filters(), purpose: this.valueOf(event) as ImagePurpose | '' });
  }

  protected open(image: GalleryImage): void {
    this.store.clearActionError();
    this.confirmingDelete.set(false);
    this.keepSeed.set(false);
    this.regenerated.set(false);
    this.selected.set(image);
    this.dialog().nativeElement.showModal();
  }

  protected close(): void {
    this.dialog().nativeElement.close();
  }

  /** Where the lightbox image sits among the loaded thumbnails: its 1-based place and their count, or null. */
  protected readonly place = computed(() => {
    const image = this.selected();
    const index = image === null ? -1 : this.store.items().findIndex((item) => item.id === image.id);
    return index === -1 ? null : { index: index + 1, total: this.store.items().length };
  });

  /** Shows the image `delta` places away (-1 before, 1 after) in the same dialog. Does nothing at either end. */
  protected step(delta: -1 | 1): void {
    const place = this.place();
    const next = place === null ? undefined : this.store.items()[place.index - 1 + delta];
    if (next === undefined) {
      return;
    }
    this.store.clearActionError();
    this.confirmingDelete.set(false);
    this.keepSeed.set(false);
    this.regenerated.set(false);
    this.selected.set(next);
  }

  /**
   * ← and → move between images (docs/frontend.md, Keyboard), except where the arrows belong to a control. Only while
   * the lightbox is open: the modal dialog makes the rest of the page inert, so every such key comes from inside it.
   */
  protected lightboxKey(event: KeyboardEvent): void {
    if (this.selected() === null || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || isTypingTarget(event.target)) {
      return;
    }
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      this.step(event.key === 'ArrowLeft' ? -1 : 1);
    }
  }

  protected positionText(): string {
    const place = this.place();
    return place === null ? '' : this.translator.t('gallery.lightbox.position', place);
  }

  /** Runs when the dialog closes, by the button or by Escape. */
  protected closed(): void {
    this.selected.set(null);
  }

  protected async confirmRemove(image: GalleryImage): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.busy.set(true);
    try {
      if (await this.store.remove(image)) {
        this.close();
      }
    } finally {
      this.busy.set(false);
      this.confirmingDelete.set(false);
    }
  }

  protected async regenerate(image: GalleryImage): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.busy.set(true);
    try {
      this.regenerated.set(await this.store.regenerate(image, this.keepSeed()));
    } finally {
      this.busy.set(false);
    }
  }

  protected characterName(image: GalleryImage): string {
    return this.characterOf(image)?.full_name ?? '';
  }

  /** The thumbnail of the character's primary avatar, or null: the lightbox then shows the initial. */
  protected characterAvatar(image: GalleryImage): string | null {
    return this.characterOf(image)?.avatar_url ?? null;
  }

  /** When the image was made: **Oggi, 22:13**, **Ieri, 22:13** or the weekday and date, with the time. */
  protected dateText(image: GalleryImage): string {
    const clock = formatClock(image.created_at, this.translator.locale());
    if (clock === '') {
      return '';
    }
    const now = new Date();
    const near = relativeDay(image.created_at, now);
    const day =
      near === null
        ? formatDayLabel(image.created_at, now, this.translator.locale())
        : this.translator.t(near === 'today' ? 'conv.day.today' : 'conv.day.yesterday');
    return this.translator.t('gallery.meta.when', { day, time: clock });
  }

  private characterOf(image: GalleryImage): Character | undefined {
    return this.characters().find((character) => character.id === image.character_id);
  }

  protected valueOf(event: Event): string {
    return (event.target as HTMLInputElement | HTMLSelectElement).value;
  }

  protected checked(event: Event): boolean {
    return (event.target as HTMLInputElement).checked;
  }

  protected purposeText(purpose: ImagePurpose): TextKey {
    return PURPOSE_TEXT[purpose];
  }
}
