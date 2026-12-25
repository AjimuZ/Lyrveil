// Root component: the brand with the notification bell, the main navigation, the line of an open model download, the
// status block and the outlet of the routed screens.
import { ChangeDetectionStrategy, Component, DestroyRef, Injector, afterNextRender, computed, inject } from '@angular/core';
import { takeUntilDestroyed, toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

import { LanPairing } from './core/lan/lan-pairing';
import { LanPairingScreen } from './core/lan/lan-pairing-screen';
import { Announcer } from './core/shell/announcer';
import { AppMenu } from './core/shell/app-menu';
import { BrandMark } from './core/shell/brand-mark';
import { DownloadStatus } from './core/shell/download-status';
import { focusMainHeading, pathOf } from './core/shell/focus';
import { MainNav } from './core/shell/main-nav';
import { StatusBlock } from './core/shell/status-block';
import { followVisualViewport, isChatListUrl, isConversationUrl } from './core/shell/viewport';
import { TranslatePipe } from './core/i18n/translate-pipe';
import { NotificationCenter } from './features/notifications/notification-center';
import { ShortcutHelp } from './features/shortcuts/shortcut-help';
import { ShortcutService } from './features/shortcuts/shortcut-service';

/**
 * The shell of ADR 0057 (Breakpoints, Navigation). From 640 px a left column holds the brand with the bell, the main
 * navigation (`lyr-main-nav`) and the status block (`lyr-status-block`): a 72 px icon rail up to 1279 px, a 190 px
 * sidebar with labels from 1280 px. Under 640 px the navigation is a bottom bar; the chat list adds an app bar with the
 * brand, the bell and the menu `lyr-app-menu`, other screens bring their own header, and a conversation takes the whole
 * screen (`immersive`) with neither bar. While models are downloaded, `lyr-download-status` stands between the navigation
 * and the status block, or above the bottom bar.
 * The bell is one `lyr-notification-center`, placed by the stylesheet. The shell
 * is as tall as the visible viewport, so the screens scroll inside it and the composer stays above the on-screen
 * keyboard.
 *
 * It also owns what is shared by every screen for keyboard and assistive technology use: a skip link, the global
 * shortcuts (`ShortcutService`) with their help dialog, the polite live region that `Announcer` feeds, and the move of
 * focus to the main heading when the path changes. On the home network an unpaired device gets the pairing screen
 * (`lyr-lan-pairing-screen`) in place of all of this (ADR 0053).
 */
@Component({
  selector: 'lyr-root',
  imports: [
    RouterOutlet,
    TranslatePipe,
    AppMenu,
    BrandMark,
    DownloadStatus,
    MainNav,
    NotificationCenter,
    StatusBlock,
    ShortcutHelp,
    LanPairingScreen,
  ],
  templateUrl: './app.html',
  styleUrl: './app.scss',
  host: { '(document:keydown)': 'shortcuts.handle($event)' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class App {
  private readonly router = inject(Router);
  private readonly injector = inject(Injector);
  protected readonly shortcuts = inject(ShortcutService);
  protected readonly announcer = inject(Announcer);
  protected readonly lanPairing = inject(LanPairing);

  protected readonly url = toSignal(
    this.router.events.pipe(
      filter((event): event is NavigationEnd => event instanceof NavigationEnd),
      map((event) => event.urlAfterRedirects),
    ),
    { initialValue: this.router.url },
  );

  /** True on a conversation: below 640 px the shell hides its header and navigation there. */
  protected readonly immersive = computed(() => isConversationUrl(this.url()));

  /** True on the chat list: below 640 px the shell shows its app bar there only. */
  protected readonly chatList = computed(() => isChatListUrl(this.url()));

  constructor() {
    const stop = followVisualViewport(document.documentElement);
    inject(DestroyRef).onDestroy(stop);

    // A route change moves focus to the new screen's heading, so a keyboard or screen reader user starts at the top of
    // it instead of on a link that no longer exists. The first navigation is left alone (the page just loaded), as is
    // a change of query string only, and a pending Ctrl+K or Ctrl+N request, which puts focus somewhere better itself.
    let lastPath: string | null = null;
    this.router.events
      .pipe(
        filter((event): event is NavigationEnd => event instanceof NavigationEnd),
        takeUntilDestroyed(),
      )
      .subscribe((event) => {
        const path = pathOf(event.urlAfterRedirects);
        const moved = lastPath !== null && path !== lastPath;
        lastPath = path;
        if (moved && this.shortcuts.pending() === null) {
          afterNextRender(() => focusMainHeading(), { injector: this.injector });
        }
      });
  }

  /** The skip link: it jumps to the screen's heading instead of following its `#content` href. */
  protected skipToContent(event: Event): void {
    event.preventDefault();
    focusMainHeading();
  }
}
