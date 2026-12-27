// lyr-details-worlds: the books that the replies of a chat read and why, with the worlds of this chat alone to change.
import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { merge } from 'rxjs';

import { ApiError, toApiError } from '../../../core/api/api-error';
import { TranslatePipe } from '../../../core/i18n/translate-pipe';
import { Translator } from '../../../core/i18n/translator';
import { EventsSocket } from '../../../core/realtime/events-socket';
import { ObIcon } from '../../../shared/ui/icon';
import { LoreLinks } from '../../lore/lore-links';
import { ChatBook, ChatBookReason, LoreBook } from '../../lore/lore.model';

/**
 * **Mondi di questa chat** (ADR 0118): every book that a reply of the chat reads, once, with each reason it is there: a
 * link of this chat, the profile of one of its characters, or the own book of one. An archived world says that nobody
 * reads it. **Scollega** removes only the link of this chat, so a world that a character brings stays, and the way to
 * change that one is its profile. **Collega** adds a link of this chat; in a group it also offers a world that only
 * some of the characters bring, because a link of the chat makes everyone read it.
 *
 * The list is read again after a change here, when `people` changes, after `lore.updated` and after a resync. A failed
 * read or change shows the server's reason and keeps the list as it was.
 */
@Component({
  selector: 'lyr-details-worlds',
  imports: [TranslatePipe, RouterLink, ObIcon],
  templateUrl: './details-worlds.html',
  styleUrl: './details-worlds.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class DetailsWorlds {
  private readonly links = inject(LoreLinks);
  private readonly translator = inject(Translator);
  private readonly injector = inject(Injector);
  private readonly title = viewChild.required<ElementRef<HTMLElement>>('title');
  private latestLoad = 0;

  readonly chatId = input.required<string>();
  /** Whether the chat is a group. */
  readonly group = input(false);
  /** The characters that are in the chat, as one key: each brings the worlds of its profile and its own book. */
  readonly people = input('');

  protected readonly books = signal<readonly ChatBook[]>([]);
  protected readonly worlds = signal<readonly LoreBook[]>([]);
  protected readonly loading = signal(true);
  protected readonly error = signal<ApiError | null>(null);
  protected readonly busy = signal(false);
  /** The id of the world chosen in the picker, or an empty string. */
  protected readonly chosen = signal('');

  /** The active worlds that a link of this chat would add for someone. */
  protected readonly available = computed(() => {
    const books = this.group() ? this.books().filter((book) => this.ownLink(book) !== null) : this.books();
    const taken = new Set(books.map((book) => book.book_id));
    return this.worlds().filter((world) => !taken.has(world.id));
  });

  constructor() {
    let shown: string | null = null;
    effect(() => {
      const chat = this.chatId();
      this.people();
      untracked(() => {
        if (chat !== shown) {
          shown = chat;
          this.books.set([]);
          this.chosen.set('');
          this.error.set(null);
        }
        void this.load();
      });
    });
    const socket = inject(EventsSocket);
    merge(socket.on('lore.updated'), socket.resync$)
      .pipe(takeUntilDestroyed())
      .subscribe(() => void this.load());
  }

  /** The id of the link between the book and this chat, or null when the book is there only because of a character. */
  protected ownLink(book: ChatBook): string | null {
    return book.reasons.find((reason) => reason.kind === 'conversation')?.link_id ?? null;
  }

  /** The characters whose profile brings the world. */
  protected profiles(book: ChatBook): readonly ChatBookReason[] {
    return book.reasons.filter((reason) => reason.kind === 'character');
  }

  /** The page of the book: the editor of the world, or the own book of the character. */
  protected pageOf(book: ChatBook): readonly string[] {
    const owner = book.reasons.find((reason) => reason.kind === 'own')?.character_id;
    return owner ? ['/characters', owner, 'lore'] : ['/worlds', book.book_id];
  }

  protected nameOf(book: ChatBook): string {
    const own = book.reasons.find((reason) => reason.kind === 'own');
    return own === undefined
      ? book.name
      : this.translator.t('conv.details.worlds.own', { name: own.character_name ?? book.name });
  }

  /** Why the book is there and how many entries it has, on one line. */
  protected factsOf(book: ChatBook): string {
    const reasons = book.reasons.flatMap((reason) => {
      switch (reason.kind) {
        case 'conversation':
          return [this.translator.t('conv.details.worlds.fromChat')];
        case 'character':
          return [this.translator.t('conv.details.worlds.fromCharacter', { name: reason.character_name ?? '' })];
        case 'own':
          return [];
      }
    });
    return [...reasons, this.translator.plural('worlds.entries', book.entry_count)].join(' · ');
  }

  protected pick(event: Event): void {
    this.chosen.set((event.target as HTMLSelectElement).value);
  }

  protected async add(): Promise<void> {
    const world = this.chosen();
    if (world !== '') {
      await this.change(() => this.links.add(world, 'conversation', this.chatId()));
    }
  }

  protected async remove(linkId: string): Promise<void> {
    await this.change(() => this.links.remove(linkId));
  }

  /** Runs one change at a time and reads the list again. */
  private async change(work: () => Promise<unknown>): Promise<void> {
    if (this.busy()) {
      return;
    }
    this.busy.set(true);
    this.error.set(null);
    try {
      await work();
      await this.load();
    } catch (failure) {
      this.error.set(toApiError(failure));
    } finally {
      this.busy.set(false);
      this.keepFocus();
    }
  }

  /** Moves the focus to the title when the control that had it went away, so the keyboard keeps its place. */
  private keepFocus(): void {
    afterNextRender(
      () => {
        if (document.activeElement === null || document.activeElement === document.body) {
          this.title().nativeElement.focus({ preventScroll: true });
        }
      },
      { injector: this.injector },
    );
  }

  /** Reads the books of the chat and the active worlds; a read that a newer one overtook is dropped. */
  private async load(): Promise<void> {
    const ticket = ++this.latestLoad;
    this.loading.set(true);
    try {
      const [books, worlds] = await Promise.all([this.links.ofChat(this.chatId()), this.links.activeWorlds()]);
      if (ticket === this.latestLoad) {
        this.books.set(books);
        this.worlds.set(worlds);
        this.error.set(null);
        if (!this.available().some((world) => world.id === this.chosen())) {
          this.chosen.set('');
        }
      }
    } catch (failure) {
      if (ticket === this.latestLoad) {
        this.error.set(toApiError(failure));
      }
    } finally {
      if (ticket === this.latestLoad) {
        this.loading.set(false);
      }
    }
  }
}
