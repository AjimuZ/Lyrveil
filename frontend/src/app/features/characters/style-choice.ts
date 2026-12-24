// The choice of how a character's pictures are drawn, **Anime** or **Realistico**, shared by the Creator and the short
// form of a new character.
import { ChangeDetectionStrategy, Component, input, model } from '@angular/core';
import { FormValueControl } from '@angular/forms/signals';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { RenderStyle } from '../chats/chats.model';

const STYLES: readonly { readonly value: RenderStyle; readonly label: TextKey }[] = [
  { value: 'anime', label: 'creator.renderStyle.anime' },
  { value: 'realistic', label: 'creator.renderStyle.realistic' },
];

/**
 * Two chips with a title and the line that says what the choice changes (ADR 0104). It is a Signal Forms control whose
 * value is the style; without a form, `[(value)]` binds a signal. `idPrefix` starts the ids of the title and of the
 * line, so two choices on one page stay apart.
 */
@Component({
  selector: 'lyr-style-choice',
  imports: [TranslatePipe],
  templateUrl: './style-choice.html',
  styleUrl: './style-choice.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class StyleChoice implements FormValueControl<RenderStyle> {
  readonly value = model<RenderStyle>('anime');
  readonly idPrefix = input.required<string>();

  protected readonly styles = STYLES;
}
