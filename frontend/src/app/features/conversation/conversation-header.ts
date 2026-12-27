// lyr-conversation-header: the open chat's header, its "Altre azioni" menu and the phone selection bar.
import {
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  Injector,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  output,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { Router, RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { Translator } from '../../core/i18n/translator';
import { Announcer } from '../../core/shell/announcer';
import { LIST_QUERY, NARROW_QUERY, matchesMedia, watchMedia } from '../../core/shell/viewport';
import { ObIcon } from '../../shared/ui/icon';
import { ObPill } from '../../shared/ui/pill';
import { menuItemAfterKey, placePopover } from '../../shared/ui/popover';
import { activityText } from '../chats/activity-text';
import { ChatAvatar } from '../chats/chat-avatar';
import { chatName, namesBesideTitle } from '../chats/chats.model';
import { DeleteChatDialog } from '../chats/delete-chat-dialog';
import { DownloadChatDialog } from '../chats/download-chat-dialog';
import { ConversationStore } from './conversation-store';
import { PickedDirection, RegenerateMenu } from './regenerate-menu';

/** Which actions the selected message offers; the selection bar draws only those. */
export interface SelectionTools {
  readonly copy: boolean;
  readonly listen: boolean;
  readonly edit: boolean;
  readonly regenerate: boolean;
  readonly why: boolean;
  readonly remember: boolean;
  readonly delete: boolean;
}

export type SelectionAction = keyof SelectionTools;

/** Up to how many characters the menu has the profile and the memory of each. With more it would fill a phone. */
const LISTED = 2;

/**
 * The header of the open chat, after the prototype's (`partials/conversation.html`, ADR 0057):
 * - **Torna alle conversazioni** (`arrow-left`) only below 900 px, where the list is not beside the chat;
 * - the avatar and the name (the screen's `h1`), and under them a status line that says **Sta scrivendo…**, **Sta
 *   registrando un vocale…**, **Sta disegnando…** or **In coda** during activity only. The line stays mounted as a
 *   `role="status"` region and takes no room while it is empty, so the name stands alone, centered. A group has its
 *   title for a name and two pictures (`lyr-chat-avatar`), and the line says who writes or draws. While nobody does, a
 *   line outside the region has the names that the title does not say, or how many they are from three on. While the
 *   debug mode of the chat is on, a small **Debug** pill ("Modalità debug attiva" for assistive technology) follows
 *   the name;
 * - on phones the avatar and the name form one link, **Dettagli di ‹nome›**, to `/chats/:id/details`;
 * - **Cerca nella chat** (`search`) emits `find`; **Dettagli** (`panel-right`, from 640 px) emits `togglePanel` and
 *   reports `panelShown` as `aria-expanded`;
 * - **Altre azioni** (`ellipsis-vertical`), a WAI-ARIA menu in a native popover: **Apri il profilo**, **Memoria** (the
 *   Memory Studio), both for each character in a group of two, or **Personaggi del gruppo** in a larger one, which
 *   emits `openPeople`, **Fissa in alto** or **Rimuovi dalla cima**, **Archivia** or **Ripristina dall'archivio**,
 *   **Non scrivermi per primo** while the character may write first in this chat (R-SAF-05), which stops it at once,
 *   **Scarica la chat**, which first says what the file holds (`lyr-download-chat-dialog`), and **Elimina la chat**,
 *   which opens the one confirmation (`lyr-delete-chat-dialog`) and, once the chat is deleted for good, returns to
 *   `/chats`.
 *
 * While `selection` is set (a long press on a message, on phones and touch screens) the bar gives way to the selection
 * bar: **Chiudi la selezione**, then the selected message's actions as icons with their usual names (**Copia**,
 * **Ascolta**, **Modifica**, **Rigenera** with its menu of directions, **Perché questa risposta**, **Ricorda questo**,
 * **Elimina**).
 * Opening it moves the focus to its close button, and `focusSelection` moves it there again after a touch release.
 * Under 640 px the bar also steps aside while the find bar is open (`finding`), which then stands in the app bar's place.
 */
@Component({
  selector: 'lyr-conversation-header',
  imports: [RouterLink, TranslatePipe, ChatAvatar, DeleteChatDialog, DownloadChatDialog, ObIcon, ObPill, RegenerateMenu],
  templateUrl: './conversation-header.html',
  styleUrl: './conversation-header.scss',
  host: { '[class.finding]': 'finding()' },
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ConversationHeader {
  /** Whether the details are shown, for the `aria-expanded` of **Dettagli**. */
  readonly panelShown = input(false);
  /** Whether the find bar is open, for the `aria-expanded` of **Cerca nella chat**. */
  readonly finding = input(false);
  /** The actions of the selected message, or null while nothing is selected. */
  readonly selection = input<SelectionTools | null>(null);

  readonly find = output();
  readonly togglePanel = output();
  /** **Personaggi del gruppo**: the details, which are about one of them at a time. */
  readonly openPeople = output();
  readonly selectionAction = output<SelectionAction>();
  /** A direction for a new version of the selected reply (`lyr-regenerate-menu`). */
  readonly selectionDirection = output<PickedDirection>();
  readonly selectionClosed = output();

  protected readonly store = inject(ConversationStore);
  private readonly router = inject(Router);
  private readonly translator = inject(Translator);
  private readonly announcer = inject(Announcer);
  private readonly injector = inject(Injector);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private readonly trigger = viewChild<ElementRef<HTMLButtonElement>>('trigger');
  private readonly menu = viewChild<ElementRef<HTMLElement>>('menu');
  private readonly closeSelection = viewChild<ElementRef<HTMLButtonElement>>('closeSelection');
  private readonly searchButton = viewChild<ElementRef<HTMLButtonElement>>('search');
  private readonly deleteChat = viewChild.required(DeleteChatDialog);
  private readonly downloadChat = viewChild.required(DownloadChatDialog);

  /** The list stands beside the chat (900 px and up), so the back link is not needed. */
  protected readonly listBeside = signal(matchesMedia(LIST_QUERY));
  protected readonly narrow = signal(matchesMedia(NARROW_QUERY));
  protected readonly menuOpen = signal(false);

  protected readonly name = computed(() => chatName(this.store.conversation()));
  /** What is going on in the chat, in words; empty while nothing is. */
  protected readonly status = computed(() => {
    const member = this.store.busyMember();
    if (this.store.typing()) {
      return activityText(this.translator, this.store.recording() ? 'recording' : 'typing', member);
    }
    if (this.store.drawing()) {
      return activityText(this.translator, 'drawing', member);
    }
    return this.store.queued() ? activityText(this.translator, 'queued', member) : '';
  });
  /** The group has more characters than the menu lists one by one. */
  protected readonly many = computed(() => this.store.group().length > LISTED);
  /** Who is in the group while the status is empty: the names, or their number when the title is made of them. */
  protected readonly people = computed(() => {
    const chat = this.store.conversation();
    const count = this.store.group().length;
    if (chat === null || count === 0 || this.status() !== '') {
      return '';
    }
    return namesBesideTitle(chat) || (this.many() ? this.translator.t('conv.group.count', { count }) : '');
  });

  constructor() {
    const destroy = inject(DestroyRef);
    destroy.onDestroy(watchMedia(LIST_QUERY, (matches) => this.listBeside.set(matches)));
    destroy.onDestroy(watchMedia(NARROW_QUERY, (matches) => this.narrow.set(matches)));
    // The selection bar takes the focus when it opens; when it closes from inside, the focus goes to the search
    // button, so it never falls to the page.
    let selecting = false;
    effect(() => {
      const now = this.selection() !== null;
      untracked(() => {
        if (now && !selecting) {
          afterNextRender(() => this.closeSelection()?.nativeElement.focus(), { injector: this.injector });
        } else if (!now && selecting) {
          afterNextRender(
            () => {
              if (document.activeElement === null || document.activeElement === document.body) {
                this.searchButton()?.nativeElement.focus();
              }
            },
            { injector: this.injector },
          );
        }
        selecting = now;
      });
    });
  }

  /**
   * Moves the focus back to **Chiudi la selezione** while the selection bar is open and the focus is outside the header,
   * as after a touch long press, whose release can leave the focus on the page.
   */
  focusSelection(): void {
    const close = this.closeSelection()?.nativeElement;
    if (this.selection() !== null && close !== undefined && !this.host.contains(document.activeElement)) {
      close.focus();
    }
  }

  /** The menu opened or closed: on open it is placed under its button and its first item takes the focus. */
  protected toggled(event: Event): void {
    const open = (event as ToggleEvent).newState === 'open';
    this.menuOpen.set(open);
    const menu = this.menu()?.nativeElement;
    const trigger = this.trigger()?.nativeElement;
    if (open && menu !== undefined && trigger !== undefined) {
      placePopover(menu, trigger, 'end');
      this.items()[0]?.focus();
    }
  }

  /** Up and Down move between the items, Home and End jump to the ends; Tab leaves and closes the menu. */
  protected menuKey(event: KeyboardEvent): void {
    if (event.key === 'Tab') {
      this.closeMenu();
      return;
    }
    const items = this.items();
    const next = menuItemAfterKey(event.key, items.indexOf(document.activeElement as HTMLElement), items.length);
    if (next !== null) {
      event.preventDefault();
      items[next]?.focus();
    }
  }

  protected closeMenu(): void {
    const menu = this.menu()?.nativeElement;
    if (menu?.matches(':popover-open')) {
      menu.hidePopover();
    }
  }

  protected showPeople(): void {
    this.closeMenu();
    this.openPeople.emit();
  }

  protected async pin(): Promise<void> {
    this.closeMenu();
    await this.store.togglePin();
  }

  protected async archive(): Promise<void> {
    this.closeMenu();
    await this.store.toggleArchive();
  }

  /**
   * **Non scrivermi per primo**: the character stops writing first in this chat. The item leaves the menu with the switch,
   * so the live region says it is done; a failure shows in the screen's banner.
   */
  protected async stopProactive(): Promise<void> {
    this.closeMenu();
    if (await this.store.stopProactive()) {
      this.announcer.announce(this.translator.t('conv.menu.proactiveOffDone'));
    }
  }

  /** **Scarica la chat**: says what the file holds before it is downloaded. */
  protected download(): void {
    this.closeMenu();
    const conversation = this.store.conversation();
    if (conversation !== null) {
      this.downloadChat().open(conversation);
    }
  }

  /** **Elimina la chat**: asks once before the chat is deleted for good. */
  protected remove(): void {
    this.closeMenu();
    const conversation = this.store.conversation();
    if (conversation !== null) {
      this.deleteChat().open(conversation);
    }
  }

  /** The chat is gone: the screen returns to the list. */
  protected async chatDeleted(): Promise<void> {
    await this.router.navigate(['/chats']);
  }

  private items(): HTMLElement[] {
    return Array.from(this.menu()?.nativeElement.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? []);
  }
}
