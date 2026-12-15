// ob-empty-state: an empty list or screen with an icon tile, one sentence and at most one action.
import { ChangeDetectionStrategy, Component, input } from '@angular/core';

import { IconName } from './icon-names';
import { ObIcon } from './icon';

/**
 * `icon` is a sprite icon drawn at 24 px on a 48 px lavender tile (`message-square-more` for chats and lists, `image`
 * for images). `message` is the sentence; the projected content is the action, usually one `.ob-btn`. The icon is
 * decorative: the sentence says what is empty.
 */
@Component({
  selector: 'ob-empty-state',
  imports: [ObIcon],
  template: `
    <span class="ob-icon-tile ob-icon-tile--lg tile"><ob-icon [name]="icon()" [size]="24" /></span>
    <p class="message">{{ message() }}</p>
    <ng-content />
  `,
  styleUrl: './empty-state.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ObEmptyState {
  readonly icon = input.required<IconName>();
  readonly message = input.required<string>();
}
