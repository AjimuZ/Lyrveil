// The choice of how a character's pictures are drawn, **Anime** or **Realistico**, shared by the Creator and the short
// form of a new character.
import { ChangeDetectionStrategy, Component, computed, effect, inject, input, model, untracked } from '@angular/core';
import { FormValueControl } from '@angular/forms/signals';
import { RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { RenderStyle } from '../chats/chats.model';
import { ModelSettingsStore } from '../models/model-settings-store';

/** The two styles with their names on screen. */
export const RENDER_STYLES: readonly { readonly value: RenderStyle; readonly label: TextKey }[] = [
  { value: 'anime', label: 'creator.renderStyle.anime' },
  { value: 'realistic', label: 'creator.renderStyle.realistic' },
];

/**
 * Two chips with a title and the line that says what the choice changes (ADR 0104). It is a Signal Forms control whose
 * value is the style; without a form, `[(value)]` binds a signal. `idPrefix` starts the ids of the title and of the
 * line, so two choices on one page stay apart.
 *
 * **Realistico** needs a model that comes only on request. The choice works without it, and a line then names the model
 * and leads to **Modelli AI**, where it is downloaded (ADR 0107). The state of the models is read each time the style
 * becomes realistic; when it cannot be read there is no line, and a picture that needs the model says so when it stops.
 */
@Component({
  selector: 'lyr-style-choice',
  imports: [RouterLink, TranslatePipe],
  templateUrl: './style-choice.html',
  styleUrl: './style-choice.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StyleChoice implements FormValueControl<RenderStyle> {
  readonly value = model<RenderStyle>('anime');
  readonly idPrefix = input.required<string>();

  private readonly models = inject(ModelSettingsStore);
  protected readonly styles = RENDER_STYLES;
  /** The realistic image model in use while its file is not in place, otherwise null. */
  protected readonly notReady = computed(() => {
    const settings = this.models.settings();
    if (this.value() !== 'realistic' || settings === null) {
      return null;
    }
    const used = settings.image.find((profile) => profile.id === settings.active.realistic_image);
    return used === undefined || used.state === 'verified' ? null : used;
  });

  constructor() {
    effect(() => {
      if (this.value() === 'realistic') {
        void untracked(() => this.models.load());
      }
    });
  }
}
