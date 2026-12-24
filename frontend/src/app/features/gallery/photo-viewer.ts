// lyr-photo-viewer: one photo over the whole screen, for the gallery, the chat and the details of a chat.
import { ChangeDetectionStrategy, Component, computed, effect, inject, input, model, untracked } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { BackStep } from '../../core/shell/back-step';
import { isTypingTarget } from '../../core/shell/shortcuts';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObDialog } from '../../shared/ui/dialog';
import { ObIcon } from '../../shared/ui/icon';
import { ViewerPhoto } from './photo.model';

/**
 * Shows the photo of `photos` whose id is `current`, and nothing while `current` is null. It never leaves the app, which
 * a link to the file does in an app opened from the Home Screen. It closes with **Chiudi**, a tap on the photo or
 * around it, Esc, and the back button of a phone (`BackStep`). `current` then becomes null; it does so too when the photo
 * leaves `photos`, because it was deleted or is being drawn again.
 *
 * ← and → and two buttons move through `photos` and stop at the ends. **Salva** downloads the original. The screen
 * that owns the photos adds what it can do with them: buttons with `photoAction` beside **Salva**, a bar with `photoBar`
 * under the title, and any other content below the photo. A link in there navigates with `replaceUrl` (`BackStep`).
 */
@Component({
  selector: 'lyr-photo-viewer',
  imports: [TranslatePipe, ObAvatar, ObDialog, ObIcon],
  providers: [BackStep],
  templateUrl: './photo-viewer.html',
  styleUrl: './photo-viewer.scss',
  host: { '(document:keydown)': 'key($event)', '(click)': 'tapped($event)' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PhotoViewer {
  readonly photos = input.required<readonly ViewerPhoto[]>();
  /** The id of the open photo, or null while the viewer is closed. */
  readonly current = model<string | null>(null);

  private readonly translator = inject(Translator);
  private readonly back = inject(BackStep);

  private readonly index = computed(() => {
    const id = this.current();
    return id === null ? -1 : this.photos().findIndex((photo) => photo.id === id);
  });
  protected readonly photo = computed(() => this.photos()[this.index()] ?? null);
  protected readonly isOpen = computed(() => this.photo() !== null);
  protected readonly first = computed(() => this.index() === 0);
  protected readonly last = computed(() => this.index() === this.photos().length - 1);
  protected readonly position = computed(() =>
    this.translator.t('gallery.lightbox.position', { index: this.index() + 1, total: this.photos().length }),
  );

  constructor() {
    effect(() => {
      if (this.current() !== null && !this.isOpen()) {
        untracked(() => this.close());
      }
    });
    effect(() => {
      const open = this.isOpen();
      untracked(() => {
        if (open) {
          this.back.enter(() => this.close());
        } else {
          this.back.leave();
        }
      });
    });
  }

  protected close(): void {
    this.current.set(null);
  }

  /** The dialog closed by itself: Esc, or the browser's own back gesture on a dialog. */
  protected dialogChanged(open: boolean): void {
    if (!open) {
      this.close();
    }
  }

  /** Shows the photo `delta` places away (-1 before, 1 after). Does nothing at either end. */
  protected step(delta: -1 | 1): void {
    const next = this.photos()[this.index() + delta];
    if (this.isOpen() && next !== undefined) {
      this.current.set(next.id);
    }
  }

  /**
   * ← and → move between photos, except where the arrows belong to a control. Only while the viewer is open: its modal
   * dialog makes the rest of the page inert, so every such key comes from inside it.
   */
  protected key(event: KeyboardEvent): void {
    if (!this.isOpen() || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey || isTypingTarget(event.target)) {
      return;
    }
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      this.step(event.key === 'ArrowLeft' ? -1 : 1);
    }
  }

  /** A tap on the photo or on the empty space around it closes the viewer; the buttons over it do not. */
  protected tapped(event: Event): void {
    if (event.target instanceof Element && event.target.matches('.lb-stage, .original')) {
      this.close();
    }
  }
}
