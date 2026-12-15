// lyr-chats-layout: the parent of the chat routes, which keeps the list beside the open conversation from 900 px.
import { ChangeDetectionStrategy, Component, computed, inject } from '@angular/core';
import { toSignal } from '@angular/core/rxjs-interop';
import { NavigationEnd, Router, RouterOutlet } from '@angular/router';
import { filter, map } from 'rxjs';

import { conversationIdOf } from '../../core/shell/shortcuts';
import { ChatListScreen } from './chat-list-screen';

/**
 * The layout of `/chats` and its children (ADR 0057, Breakpoints): the list (`lyr-chat-list-screen`) and a pane with
 * the child route, which is the placeholder at `/chats` and the conversation at `/chats/:conversationId` (and, until
 * P13.9, at `/chats/:conversationId/details`). From 900 px (`LIST_QUERY`) the two stand side by side; below that one
 * of them fills the screen, the list on `/chats` and the conversation when one is open. The list is not destroyed
 * when a chat opens, so its tab, search and scroll position survive the round trip.
 *
 * Nothing opens a chat by itself: opening one marks its replies read, which only the user may decide. The open chat
 * comes from the router URL; the list marks its row with `aria-current` and, while a chat is open, titles itself with
 * an `h2`, so the screen keeps one `h1` (the conversation's name), which the shell focuses after a navigation.
 */
@Component({
  selector: 'lyr-chats-layout',
  imports: [RouterOutlet, ChatListScreen],
  templateUrl: './chats-layout.html',
  styleUrl: './chats-layout.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatsLayout {
  private readonly router = inject(Router);

  private readonly url = toSignal(
    this.router.events.pipe(
      filter((event): event is NavigationEnd => event instanceof NavigationEnd),
      map((event) => event.urlAfterRedirects),
    ),
    { initialValue: this.router.url },
  );

  /** The id of the conversation the URL opens, or null on the list alone. */
  protected readonly openId = computed(() => conversationIdOf(this.url()));
  protected readonly headingLevel = computed(() => (this.openId() === null ? 1 : 2));
}
