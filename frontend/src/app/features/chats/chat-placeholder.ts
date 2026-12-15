// lyr-chat-placeholder: the pane beside the chat list while no conversation is open (900 px and wider).
import { ChangeDetectionStrategy, Component } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { ObIcon } from '../../shared/ui/icon';

/**
 * The child route `''` of `/chats` (ADR 0057): the chat wallpaper, dimmed, with a short hint on an opaque card. It has
 * no heading (the list beside it holds the screen's `h1`) and no button: **Nuova conversazione** is the list's, and a
 * chat opens only when the user picks one, because opening it marks its replies read. Under 900 px the layout hides
 * this pane and shows the list alone.
 *
 * The wallpaper is `src/assets/images/wallpaper-wide.webp`, a local NoobAI-XL 1.1 render (docs/licensing.md, Graphic
 * assets), referenced by a relative `url()` so the build copies it under a content-hashed name.
 */
@Component({
  selector: 'lyr-chat-placeholder',
  imports: [TranslatePipe, ObIcon],
  templateUrl: './chat-placeholder.html',
  styleUrl: './chat-placeholder.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatPlaceholder {}
