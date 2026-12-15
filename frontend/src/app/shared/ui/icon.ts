// ob-icon: draws one Lucide icon of the generated sprite, decorative unless it has a label.
import { ChangeDetectionStrategy, Component, computed, input } from '@angular/core';

import { IconName } from './icon-names';

/**
 * Where the build copies the sprite (angular.json, assets). The file name carries no content hash, so nginx serves it
 * through its revalidated default location and a new build shows new icons at the next load.
 */
export const SPRITE_URL = '/assets/icons/sprite.svg';

/** The default side of an icon in CSS pixels: the prototype's body icon size. */
export const DEFAULT_ICON_SIZE = 20;

/**
 * Shows the icon `name` as a stroke in the text color (`currentColor`), `size` CSS pixels square; Lucide draws on a
 * 24-unit grid, so any size scales cleanly. Without `label` the icon is decorative and hidden from assistive
 * technology; an icon that stands alone, without visible text or an accessible name on its control, must have one.
 */
@Component({
  selector: 'ob-icon',
  template: `
    <svg
      [attr.width]="pixels()"
      [attr.height]="pixels()"
      [attr.role]="label() ? 'img' : null"
      [attr.aria-label]="label() || null"
      [attr.aria-hidden]="label() ? null : 'true'"
      focusable="false"
    >
      <use [attr.href]="href()" />
    </svg>
  `,
  styleUrl: './icon.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ObIcon {
  readonly name = input.required<IconName>();
  readonly label = input('');
  /** Side in CSS pixels; a value that is not a positive number falls back to the default. */
  readonly size = input(DEFAULT_ICON_SIZE);

  protected readonly pixels = computed(() => {
    const size = this.size();
    return Number.isFinite(size) && size > 0 ? size : DEFAULT_ICON_SIZE;
  });
  protected readonly href = computed(() => `${SPRITE_URL}#${this.name()}`);
}
