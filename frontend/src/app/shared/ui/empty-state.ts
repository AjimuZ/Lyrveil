// ob-empty-state: an empty list or screen with a large icon, one sentence and one action.
import { ChangeDetectionStrategy, Component, input } from '@angular/core';

import { IconName } from './icon-names';
import { ObIcon } from './icon';

/**
 * `icon` is a sprite icon drawn at 48 px, the empty-state size (`message-square-more` for chats and lists, `image` for
 * images). `message` is the sentence; the projected content is the action, usually one ob-button.
 */
@Component({
  selector: 'ob-empty-state',
  imports: [ObIcon],
  template: `
    <ob-icon class="icon" [name]="icon()" [size]="48" />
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
