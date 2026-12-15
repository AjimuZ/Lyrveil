// The unread total of the main navigation's Chat item: the sum of every active chat's unread replies.
import { Injectable, inject, signal } from '@angular/core';
import { Subscription, firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { DataEventType, EventsSocket } from '../../core/realtime/events-socket';
import { ConversationList } from './chats.model';

/** How long the total waits after an event or a change before it reads again, so a burst costs one request. */
export const UNREAD_DELAY_MS = 300;

/** The events that can change a chat's unread count: a reply that arrives, finishes, fails or is deleted. */
const UNREAD_EVENTS: readonly DataEventType[] = [
  'message.created',
  'message.completed',
  'message.failed',
  'message.deleted',
  'image.completed',
];

/**
 * Holds the number the navigation shows on **Chat**: the sum of `unread_count` over `GET /conversations` (the active
 * chats, which the API does not page). `start`, called by the shell, reads it and keeps it live: an unread event or a
 * resync reads it again after UNREAD_DELAY_MS, once per burst. A view that changes a count itself (marking a chat read,
 * archiving or deleting one) calls `changed`, which does the same and does nothing before `start`, so a store under
 * test never sends a request nobody asked for. A read that a newer one overtook is dropped; a failed read keeps the
 * last total, because the badge is a hint and the list shows each chat's own count.
 */
@Injectable({ providedIn: 'root' })
export class UnreadTotal {
  private readonly api = inject(ApiClient);
  private readonly socket = inject(EventsSocket);
  private latestRead = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;
  private subscriptions: Subscription[] = [];

  private readonly totalState = signal(0);

  /** The unread replies over all active chats; 0 until the first read answers. */
  readonly total = this.totalState.asReadonly();

  /** Reads the total and starts following. Does nothing while already following. */
  start(): void {
    if (this.subscriptions.length > 0) {
      return;
    }
    this.socket.connect();
    this.subscriptions = [
      ...UNREAD_EVENTS.map((type) => this.socket.on(type).subscribe(() => this.readSoon())),
      this.socket.resync$.subscribe(() => this.readSoon()),
    ];
    void this.refresh();
  }

  /** Stops following. The last total stays. */
  stop(): void {
    for (const subscription of this.subscriptions) {
      subscription.unsubscribe();
    }
    this.subscriptions = [];
    clearTimeout(this.timer);
    this.timer = undefined;
  }

  /** A count changed outside the event stream: reads again after UNREAD_DELAY_MS while following, else nothing. */
  changed(): void {
    if (this.subscriptions.length > 0) {
      this.readSoon();
    }
  }

  /** Reads the total now. */
  async refresh(): Promise<void> {
    const ticket = ++this.latestRead;
    try {
      const list = await firstValueFrom(this.api.get<ConversationList>('/conversations'));
      if (ticket === this.latestRead) {
        this.totalState.set(list.items.reduce((sum, chat) => sum + Math.max(0, chat.unread_count), 0));
      }
    } catch {
      // The last total stays; the next event, resync or change reads again.
    }
  }

  private readSoon(): void {
    if (this.timer !== undefined) {
      return;
    }
    this.timer = setTimeout(() => {
      this.timer = undefined;
      void this.refresh();
    }, UNREAD_DELAY_MS);
  }
}
