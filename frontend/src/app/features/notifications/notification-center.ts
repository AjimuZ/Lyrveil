// The bell icon of the shell: the unread badge, the list of notices it opens and the brief toast of a new one.
import { ChangeDetectionStrategy, Component, ElementRef, OnInit, inject, signal, viewChild } from '@angular/core';
import { Router } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { RAIL_QUERY, SIDEBAR_QUERY, matchesMedia } from '../../core/shell/viewport';
import { besideColumn, placePopover } from '../../shared/ui/popover';
import { formatActivity } from '../chats/activity-time';
import { AppNotification } from './notification.model';
import { NotificationsStore } from './notifications-store';

/**
 * In-app notifications only (docs/scheduler.md, Notifications): a bell with the number of unread notices, a list that
 * opens under it, and a toast that shows a new notice for a few seconds. A notice that belongs to a chat opens that
 * chat and counts as read. Browser notifications are not used.
 *
 * The shell has exactly one instance, in the sidebar's brand row, the rail or the phone app bar (ADR 0057), so the
 * panel's id and the toast never repeat. The panel is a native `popover` opened by the bell (`popovertarget`): Esc and
 * a press outside close it, and it is placed beside the bell when it opens: under it, toward the middle of the screen,
 * in the phone app bar and the sidebar, and to the right of the 72 px rail (640 to 1279 px), level with the bell, so
 * it never covers the rail's icons. The toasts keep `visibility: visible`, so they still show where the shell hides
 * the bell (phone screens other than the list).
 */
@Component({
  selector: 'lyr-notification-center',
  imports: [TranslatePipe, ObIcon],
  templateUrl: './notification-center.html',
  styleUrl: './notification-center.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class NotificationCenter implements OnInit {
  protected readonly store = inject(NotificationsStore);
  private readonly translator = inject(Translator);
  private readonly router = inject(Router);
  private readonly bell = viewChild.required<ElementRef<HTMLButtonElement>>('bell');
  private readonly panel = viewChild.required<ElementRef<HTMLElement>>('panel');

  protected readonly open = signal(false);

  ngOnInit(): void {
    this.store.start();
  }

  /** The panel opened or closed (the bell's `popovertarget`, Esc or a press outside). */
  protected toggled(event: Event): void {
    const open = (event as ToggleEvent).newState === 'open';
    this.open.set(open);
    if (open) {
      const bell = this.bell().nativeElement;
      // The rail is the shell's left column (`.side` in app.html); the panel opens past its edge.
      const rail = matchesMedia(RAIL_QUERY) && !matchesMedia(SIDEBAR_QUERY) ? bell.closest('.side') : null;
      const anchor = rail === null ? bell : besideColumn(bell.getBoundingClientRect(), rail.getBoundingClientRect().right);
      placePopover(this.panel().nativeElement, anchor, rail === null ? undefined : 'start');
    }
  }

  protected close(): void {
    const panel = this.panel().nativeElement;
    if (panel.matches(':popover-open')) {
      panel.hidePopover();
    }
  }

  /** The bell's accessible name: its purpose, then the number of unread notices when there are any. */
  protected bellLabel(): string {
    const count = this.store.unreadCount();
    const name = this.translator.t('notifications.bell');
    return count > 0 ? `${name}: ${this.translator.plural('notifications.unread', count)}` : name;
  }

  protected time(notification: AppNotification): string {
    return formatActivity(notification.created_at, new Date(), this.translator.locale());
  }

  /** Marks the notice read and, when it belongs to a chat, opens the chat. */
  protected async openNotification(notification: AppNotification): Promise<void> {
    if (!notification.read) {
      await this.store.markRead(notification);
    }
    if (notification.conversation_id !== null) {
      this.close();
      this.store.dismissToast();
      await this.router.navigate(['/chats', notification.conversation_id]);
    }
  }
}
