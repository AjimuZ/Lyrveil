// The portrait of a character that is not saved yet, at the top of its form: the picture the character will have, the
// earlier ones to go back to, and the ways to get another.
import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, input, output, viewChild } from '@angular/core';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { UPLOAD_TYPES } from './asset.model';
import { OWN_IMAGE, PortraitDraft } from './portrait-draft';

const STAGE_TEXT: Readonly<Record<string, TextKey>> = {
  prompt: 'portrait.running.tags',
  persist: 'portrait.running.persist',
};

/** One picture to choose from. `n` numbers the portraits from the oldest; the user's own image has none. */
interface Choice {
  readonly id: string;
  readonly url: string;
  readonly n: number | null;
}

/**
 * Shows the portraits that the Creator's `PortraitDraft` holds. The screen draws a new one when `drawAsked` says so,
 * because it has the card. `ready` tells whether the form has what a portrait needs, and `look` is the look it shows
 * now (`portraitLook`), so that a portrait of an earlier look says that it is one.
 *
 * A picture that is not drawn never stops the user: the reason shows here, and the form goes on. The panel also says
 * when the image that the user had chosen went with the page.
 */
@Component({
  selector: 'lyr-portrait-panel',
  imports: [ObIcon, RouterLink, TranslatePipe],
  templateUrl: './portrait-panel.html',
  styleUrl: './portrait-panel.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class PortraitPanel {
  readonly name = input.required<string>();
  readonly age = input.required<string>();
  readonly look = input.required<string>();
  readonly ready = input.required<boolean>();
  readonly drawAsked = output();

  protected readonly portraits = inject(PortraitDraft);
  protected readonly accept = UPLOAD_TYPES.join(',');
  private readonly title = viewChild.required<ElementRef<HTMLElement>>('title');

  protected readonly choices = computed<readonly Choice[]>(() => {
    const drawn = this.portraits
      .state()
      .drawn.map(({ jobId }, at) => ({ id: jobId, url: `/media/portraits/${jobId}/thumbnail`, n: at + 1 }));
    const own = this.portraits.own();
    return own === null ? drawn : [...drawn, { id: OWN_IMAGE, url: own.url, n: null }];
  });
  protected readonly chosen = computed(() => this.portraits.state().chosen);
  /** The picture on show at its full size, or null when there is none. */
  protected readonly shownUrl = computed(() => {
    const chosen = this.chosen();
    if (chosen === OWN_IMAGE) {
      return this.portraits.own()?.url ?? null;
    }
    return chosen === null ? null : `/media/portraits/${chosen}/original`;
  });
  protected readonly outdated = computed(() => {
    const look = this.portraits.chosenLook();
    return look !== null && look !== this.look();
  });
  protected readonly progress = computed<{ readonly key: TextKey; readonly position: number }>(() => {
    const progress = this.portraits.progress();
    if (progress?.status !== 'running') {
      return { key: 'portrait.queued', position: progress?.queue_position ?? 1 };
    }
    return { key: STAGE_TEXT[progress.stage] ?? 'portrait.running', position: 0 };
  });

  /** Moves the focus to the title, for the screen that has just shown the card. */
  focusTitle(): void {
    this.title().nativeElement.focus();
  }

  protected pickFile(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.item(0) ?? null;
    if (file !== null) {
      this.portraits.takeFile(file);
    }
    // The same file can be chosen again after a refusal.
    input.value = '';
  }
}
