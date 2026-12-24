// State of the find bar of one conversation: its text, the messages the server found, and the current one among them.
import { DestroyRef, Injectable, computed, effect, inject, signal, untracked } from '@angular/core';
import { firstValueFrom } from 'rxjs';

import { ApiClient } from '../../core/api/api-client';
import { ConversationStore } from './conversation-store';
import { MessageSearch } from './conversation.model';

/** How long typing rests before the chat is searched, and how long after a change of its messages it is searched again. */
export const FIND_DELAY_MS = 250;

const NONE: readonly number[] = [];

/**
 * Holds what the find bar shows (ADR 0087). Provide it on the screen, beside the `ConversationStore` whose chat it
 * searches. The server finds the messages, so those that are not loaded count too, and answers with their `seq`, which
 * is what `matches` and `current` hold; the screen brings the current one into view.
 *
 * The search is repeated when the messages of the chat change (one sent, finished, edited or deleted), with the old
 * answer shown until the new one arrives. The reader stays on the message where they are: `current` changes then only
 * when that message no longer matches, and moves to the match before it.
 *
 * An answer for a text that was changed since is dropped. The typed text goes to the server and nowhere else.
 */
@Injectable()
export class ChatFindStore {
  private readonly api = inject(ApiClient);
  private readonly conversation = inject(ConversationStore);
  private readonly chatId = computed(() => this.conversation.conversation()?.id ?? null);
  private latest = 0;
  private timer: ReturnType<typeof setTimeout> | undefined;

  private readonly openState = signal(false);
  private readonly queryState = signal('');
  /** The answer for the text in the field, or null while there is none. */
  private readonly matchesState = signal<readonly number[] | null>(null);
  private readonly failedState = signal(false);
  /** The `seq` the reader is at. Infinity stands for the newest match: a chat is read from the bottom. */
  private readonly place = signal(Infinity);
  private readonly stepsState = signal(0);
  private readonly wanted = computed(() => this.queryState().trim());

  readonly open = this.openState.asReadonly();
  readonly query = this.queryState.asReadonly();
  /** The `seq` of every message that matches, ascending; empty while no answer is there. */
  readonly matches = computed(() => this.matchesState() ?? NONE);
  readonly matchSet = computed<ReadonlySet<number>>(() => new Set(this.matches()));
  /** The 1-based place of the current match, or 0 when there is none. */
  readonly position = computed(() => {
    const matches = this.matches();
    const place = this.place();
    return matches.length === 0 ? 0 : Math.max(1, matches.filter((seq) => seq <= place).length);
  });
  /** The `seq` of the current match, or null. */
  readonly current = computed(() => this.matches()[this.position() - 1] ?? null);
  /** Counts the steps, so that a step onto the same match, the only one, still scrolls back to it. */
  readonly steps = this.stepsState.asReadonly();
  /** The last search failed, or the chat could not be opened. */
  readonly failed = computed(() => this.wanted() !== '' && (this.failedState() || this.conversation.error() !== null));
  /** A text was typed and its answer is not here yet. */
  readonly searching = computed(() => this.wanted() !== '' && this.matchesState() === null && !this.failed());

  constructor() {
    // The chat may still be opening when the text is typed: its id then starts the search. A search that already waits
    // covers the change and is not put off, or the events of a busy chat could hold it back for as long as they last.
    effect(() => {
      this.chatId();
      this.conversation.messages();
      untracked(() => {
        if (this.timer === undefined) {
          this.askSoon();
        }
      });
    });
    inject(DestroyRef).onDestroy(() => this.forget());
  }

  /** Opens the bar, or leaves it as it is when it is open. */
  show(): void {
    this.openState.set(true);
  }

  /** Closes the bar and forgets its text and its answer. */
  close(): void {
    this.forget();
    this.openState.set(false);
    this.queryState.set('');
  }

  /** Records the text and searches once typing rests. The old answer goes at once: no step runs through another text's. */
  type(text: string): void {
    this.forget();
    this.queryState.set(text);
    this.askSoon();
  }

  /** Moves to the next (1) or previous (-1) match, wrapping around the ends; after a failed search, searches again. */
  step(delta: -1 | 1): void {
    if (this.failed()) {
      this.failedState.set(false);
      void this.ask();
      return;
    }
    const matches = this.matches();
    const target = matches[(this.position() - 1 + delta + matches.length) % matches.length];
    if (target !== undefined) {
      this.place.set(target);
      this.stepsState.update((steps) => steps + 1);
    }
  }

  /** Drops the answer, the place among the matches and any search under way. */
  private forget(): void {
    this.stopWaiting();
    this.latest += 1;
    this.matchesState.set(null);
    this.failedState.set(false);
    this.place.set(Infinity);
  }

  private askSoon(): void {
    if (this.wanted() !== '') {
      this.timer = setTimeout(() => void this.ask(), FIND_DELAY_MS);
    }
  }

  private stopWaiting(): void {
    clearTimeout(this.timer);
    this.timer = undefined;
  }

  private async ask(): Promise<void> {
    this.stopWaiting();
    const id = this.chatId();
    if (id === null) {
      return;
    }
    const ticket = ++this.latest;
    try {
      const answer = await firstValueFrom(this.api.get<MessageSearch>(`/conversations/${id}/search`, { q: this.wanted() }));
      if (ticket === this.latest) {
        this.matchesState.set(answer.seqs);
        this.failedState.set(false);
        // The newest match, or the one before a match that is gone, becomes the place, so later messages do not move it.
        this.place.set(this.current() ?? Infinity);
      }
    } catch {
      if (ticket === this.latest) {
        this.matchesState.set(null);
        this.failedState.set(true);
      }
    }
  }
}
