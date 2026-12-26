// The sound of a message that comes in a chat which is not on screen.
import { DOCUMENT } from '@angular/common';
import { Injectable, Injector, effect, inject, untracked } from '@angular/core';
import { Router } from '@angular/router';

import { SoundEffects } from '../../core/audio/sound-effects';
import { conversationIdOf } from '../../core/shell/shortcuts';
import { TOUCH_QUERY, matchesMedia } from '../../core/shell/viewport';
import { UnreadTotal } from './unread-total';

/** The lock that the pages of one browser compete for, and how long the page that got it keeps the others silent. */
export const ARRIVAL_LOCK = 'lyrveil.arrival';
export const ARRIVAL_HOLD_MS = 2000;
/** A chat with unread replies is heard again only when it was silent for this long: a round of a group is one sound. */
export const ROUND_MS = 30_000;

/**
 * Plays `arrived` when the unread replies of a chat grow. They are counted by the server, so a message that another device
 * is showing is read before the count comes and is not heard here; devices that show other chats are heard, each one as
 * its own user set it. The open chat has its own sounds (`ChatCues`) while the page is visible. The first count is no news,
 * and neither is a chat that comes back from the archive as it had left.
 *
 * A page out of sight is heard on a computer only: a phone in a pocket has no reason to ring for a web page, and stops it
 * soon anyway. Of several pages of one browser only one is heard. The lock for that exists where the page is secure
 * (`localhost` and HTTPS); without it each page plays its own.
 */
@Injectable({ providedIn: 'root' })
export class ArrivalCue {
  private readonly unread = inject(UnreadTotal);
  private readonly sounds = inject(SoundEffects);
  private readonly router = inject(Router);
  private readonly document = inject(DOCUMENT);
  private readonly injector = inject(Injector);

  /** The last known count of each chat, also of one that has left the active ones; null before the first read. */
  private known: ReadonlyMap<string, number> | null = null;
  /** When the unread replies of each chat last grew. */
  private readonly grew = new Map<string, number>();

  /** Starts the sound effects of the page, and listens for the counts that the navigation reads. Called once, by the app. */
  start(): void {
    this.sounds.start();
    effect(
      () => {
        const counts = this.unread.counts();
        if (counts !== null) {
          untracked(() => this.follow(counts));
        }
      },
      { injector: this.injector },
    );
  }

  private follow(counts: ReadonlyMap<string, number>): void {
    const { known } = this;
    this.known = new Map([...(known ?? []), ...counts]);
    if (known === null) {
      return;
    }
    const now = Date.now();
    const news: string[] = [];
    for (const [chat, count] of counts) {
      const before = known.get(chat) ?? 0;
      if (count > before) {
        if (before === 0 || now - (this.grew.get(chat) ?? 0) >= ROUND_MS) {
          news.push(chat);
        }
        this.grew.set(chat, now);
      }
    }
    const hidden = this.document.visibilityState === 'hidden';
    const open = conversationIdOf(this.router.url);
    const heard = news.some((chat) => (hidden ? !matchesMedia(TOUCH_QUERY) : chat !== open));
    // A page that nobody has touched cannot play, and must not keep the others from it.
    if (heard && this.sounds.ready) {
      void this.once(() => this.sounds.play('arrived'));
    }
  }

  /** Runs `play` in one page of the browser, where the pages can agree on one. */
  private async once(play: () => void): Promise<void> {
    const { locks } = (this.document.defaultView?.navigator ?? {}) as { readonly locks?: LockManager };
    if (locks === undefined) {
      play();
      return;
    }
    await locks
      .request(ARRIVAL_LOCK, { ifAvailable: true }, async (lock) => {
        if (lock !== null) {
          play();
          await new Promise((resolve) => setTimeout(resolve, ARRIVAL_HOLD_MS));
        }
      })
      .catch(() => undefined);
  }
}
