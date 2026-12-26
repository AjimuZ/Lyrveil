// Screen 1 of docs/frontend.md: the conversation list with search, an archived tab, a filter by world, row menus and
// the new-chat dialog.
import {
  AfterViewInit,
  ChangeDetectionStrategy,
  Component,
  DestroyRef,
  ElementRef,
  Injector,
  OnDestroy,
  OnInit,
  afterNextRender,
  computed,
  effect,
  inject,
  input,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey, Translator } from '../../core/i18n/translator';
import { NARROW_QUERY, matchesMedia, watchMedia } from '../../core/shell/viewport';
import { ObEmptyState } from '../../shared/ui/empty-state';
import { ObIcon } from '../../shared/ui/icon';
import { IconName } from '../../shared/ui/icon-names';
import { LongPressEvent, ObLongPress, afterRelease } from '../../shared/ui/long-press';
import { menuItemAfterKey, placePopover } from '../../shared/ui/popover';
import { ObSkeleton } from '../../shared/ui/skeleton';
import { FirstStartCard } from '../models/first-start-card';
import { ShortcutService } from '../shortcuts/shortcut-service';
import { activityText } from './activity-text';
import { formatActivity } from './activity-time';
import { ChatAvatar } from './chat-avatar';
import { ChatsStore } from './chats-store';
import { Conversation, ConversationStatus, groupMembers, memberOf } from './chats.model';
import { DeleteChatDialog } from './delete-chat-dialog';
import { NewChatDialog } from './new-chat-dialog';
import { WorldFilter } from './world-filter-storage';

interface Tab {
  readonly status: ConversationStatus;
  readonly label: TextKey;
}

type RowAction = 'pin' | 'archive' | 'delete';

/**
 * The list of conversations, the left column of `lyr-chats-layout` (ADR 0057). The title row holds the heading
 * **Chat** (an `h1`, or an `h2` while a chat is open beside it: `headingLevel`; visually hidden on phones, where the
 * shell's app bar shows the brand) and the **+** button; then the search field, the **Attive** / **Archiviate** chips
 * with the **Mondo** select beside them (only for a user who has worlds) and the list "Conversazioni". Each row links
 * to its chat and shows the primary avatar (the initial while it has none), the title, a pin for a pinned chat (with
 * the word **Fissata** for assistive technology), the time of the last activity, a one-line preview of the newest
 * finished message (the user's own prefixed with **Tu:**) or, while the character types, draws or waits in the queue,
 * that hint in lavender, and the unread count. A group shows the pictures of two characters (`lyr-chat-avatar`), and
 * who wrote the message or does the work is named. The open chat's row (`openId`) has `aria-current="page"`. Loading,
 * empty and error states are shown; an empty list says when a world filters it, and **Togli il filtro** brings every
 * chat back.
 *
 * Each row has a menu with pin, archive and delete: a native `popover` inside the row's `li`, opened by **Azioni
 * per…** (revealed by opacity on hover and keyboard focus, never removed from the tab order), by a long press or a
 * right click on the row, or by the context-menu key (`ObLongPress`). Its items are plain buttons with the names the
 * list always had. **Elimina** opens the one confirmation (`lyr-delete-chat-dialog`); the chat is then gone for good,
 * and deleting the open chat closes it.
 *
 * While a model that every chat needs is not there, `lyr-first-start-card` above the rows offers its download.
 *
 * On phones the **+** gives way to a floating **Nuova conversazione** button with the same name, so exactly one of
 * them is shown. The rows follow the event socket while the list exists (`ChatsStore.follow`). Ctrl+K focuses the
 * search field and Ctrl+N opens the new-chat dialog (`ShortcutService.pending`), once no chat is open.
 */
@Component({
  selector: 'lyr-chat-list-screen',
  imports: [
    RouterLink,
    TranslatePipe,
    ChatAvatar,
    DeleteChatDialog,
    FirstStartCard,
    NewChatDialog,
    ObEmptyState,
    ObIcon,
    ObLongPress,
    ObSkeleton,
  ],
  templateUrl: './chat-list-screen.html',
  styleUrl: './chat-list-screen.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class ChatListScreen implements OnInit, AfterViewInit, OnDestroy {
  protected readonly store = inject(ChatsStore);
  private readonly translator = inject(Translator);
  private readonly route = inject(ActivatedRoute);
  private readonly router = inject(Router);
  private readonly newChat = viewChild.required(NewChatDialog);
  private readonly deleteChat = viewChild.required(DeleteChatDialog);
  private readonly searchField = viewChild<ElementRef<HTMLInputElement>>('searchField');
  private readonly worldField = viewChild<ElementRef<HTMLSelectElement>>('worldField');
  private readonly shortcuts = inject(ShortcutService);
  private readonly injector = inject(Injector);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);

  /** The id of the conversation open beside the list, or null. */
  readonly openId = input<string | null>(null);
  /** 1 while the list is the screen, 2 while a conversation (which has the `h1`) is open beside it. */
  readonly headingLevel = input<1 | 2>(1);

  protected readonly tabs: readonly Tab[] = [
    { status: 'active', label: 'chats.tab.active' },
    { status: 'archived', label: 'chats.tab.archived' },
  ];
  /** The worlds to choose from: the chosen one alone while they are not read, so the filter in force always shows. */
  protected readonly worldOptions = computed<readonly WorldFilter[]>(() => {
    const worlds = this.store.worlds();
    const chosen = this.store.world();
    return chosen === null || worlds.some((world) => world.id === chosen.id) ? worlds : [chosen, ...worlds];
  });
  /** The id of the row whose menu is open, or null. */
  protected readonly openMenu = signal<string | null>(null);
  /** Phones show 52 px avatars, wider layouts 60 px (the prototype's rows). */
  private readonly narrow = signal(matchesMedia(NARROW_QUERY));
  protected readonly avatarSize = computed(() => (this.narrow() ? 52 : 60));
  /** Where the next menu that opens is placed: the row after a long press, else its **Azioni per…** button. */
  private menuAnchor: HTMLElement | null = null;

  constructor() {
    inject(DestroyRef).onDestroy(watchMedia(NARROW_QUERY, (matches) => this.narrow.set(matches)));
    // A request is performed once the list is the screen: right away when it already is, after the navigation to
    // `/chats` when a chat was open. Either way it is consumed, so it never fires twice, and the shell, which leaves
    // the focus alone while a request is pending, does not move it to the heading afterwards.
    effect(() => {
      const request = this.shortcuts.pending();
      if (request === null || this.openId() !== null) {
        return;
      }
      untracked(() =>
        afterNextRender(
          () => {
            this.shortcuts.consume();
            if (request === 'search') {
              this.searchField()?.nativeElement.select();
              this.searchField()?.nativeElement.focus();
            } else {
              this.openNewChat();
            }
          },
          { injector: this.injector },
        ),
      );
    });
  }

  ngOnInit(): void {
    void this.store.showTab(this.store.tab());
    void this.store.loadWorlds();
    this.store.follow();
  }

  ngOnDestroy(): void {
    this.store.unfollow();
  }

  ngAfterViewInit(): void {
    // `/chats?scenario=<id>` and `/chats?world=<id>` are where "Inizia conversazione" of a scenario and of a world land:
    // open the picker with it chosen, and drop the parameter so a reload does not open the picker again.
    const query = this.route.snapshot.queryParamMap;
    const scenarioId = query.get('scenario');
    const worldId = query.get('world');
    if (scenarioId !== null || worldId !== null) {
      void this.router.navigate([], {
        relativeTo: this.route,
        queryParams: { scenario: null, world: null },
        queryParamsHandling: 'merge',
        replaceUrl: true,
      });
      void this.newChat().open({ scenarioId, worldId });
    }
  }

  protected openNewChat(): void {
    void this.newChat().open();
  }

  protected menuId(conversation: Conversation): string {
    return `chat-menu-${conversation.id}`;
  }

  /**
   * A long press, a right click or the context-menu key on a row opens its menu under the row. While the pointer is
   * still pressed the menu waits for its release, whose light dismiss would otherwise close it at once.
   */
  protected pressed(menu: HTMLElement, row: HTMLElement, event: LongPressEvent): void {
    const open = (): void => {
      if (!menu.matches(':popover-open')) {
        this.menuAnchor = row;
        menu.showPopover();
      }
    };
    if (event.held) {
      afterRelease(open);
    } else {
      open();
    }
  }

  /** A row menu opened or closed (its button, a long press, Esc or a press outside). */
  protected menuToggled(conversation: Conversation, menu: HTMLElement, button: HTMLElement, event: Event): void {
    if ((event as ToggleEvent).newState === 'open') {
      this.openMenu.set(conversation.id);
      placePopover(menu, this.menuAnchor ?? button, 'end');
      this.menuAnchor = null;
      menu.querySelector<HTMLElement>('button')?.focus();
    } else if (this.openMenu() === conversation.id) {
      this.openMenu.set(null);
    }
  }

  /** Up and Down move between the menu's buttons, Home and End jump to the ends. */
  protected menuKey(menu: HTMLElement, event: KeyboardEvent): void {
    const items = Array.from(menu.querySelectorAll<HTMLElement>('button'));
    const next = menuItemAfterKey(event.key, items.indexOf(document.activeElement as HTMLElement), items.length);
    if (next !== null) {
      event.preventDefault();
      items[next]?.focus();
    }
  }

  protected async run(conversation: Conversation, menu: HTMLElement, action: RowAction): Promise<void> {
    if (menu.matches(':popover-open')) {
      menu.hidePopover();
    }
    if (action === 'pin') {
      await this.store.togglePin(conversation);
    } else if (action === 'archive') {
      await this.store.toggleArchive(conversation);
    } else {
      this.deleteChat().open(conversation);
    }
  }

  /** The confirmation deleted a chat. When it was the chat on screen, the pane returns to the placeholder. */
  protected async chatDeleted(conversation: Conversation): Promise<void> {
    if (conversation.id === this.openId()) {
      await this.router.navigate(['/chats']);
    }
  }

  protected search(event: Event): void {
    this.store.search((event.target as HTMLInputElement).value);
  }

  /** Esc in the search field clears it and hands focus to the first conversation (or nowhere when the list is empty). */
  protected leaveSearch(event: Event): void {
    const field = event.target as HTMLInputElement;
    if (field.value !== '') {
      field.value = '';
      this.store.search('');
    }
    const first = this.host.nativeElement.querySelector<HTMLElement>('a.chat');
    if (first === null) {
      field.blur();
    } else {
      first.focus();
    }
  }

  protected chooseWorld(event: Event): void {
    void this.store.showWorld((event.target as HTMLSelectElement).value || null);
  }

  /** Shows every chat again. The focus moves to the select first, because the button that asked for it goes away. */
  protected clearWorld(): void {
    this.worldField()?.nativeElement.focus();
    void this.store.showWorld(null);
  }

  /** The picture of an empty list: what the user narrowed it with, the search first. */
  protected emptyIcon(): IconName {
    if (this.store.query().trim() !== '') {
      return 'search';
    }
    if (this.store.world() !== null) {
      return 'globe';
    }
    return this.store.tab() === 'archived' ? 'archive' : 'message-square-more';
  }

  /** Why the list is empty: no match for the search, no chat of the world, or no chat in the tab at all. */
  protected emptyMessage(): string {
    const searching = this.store.query().trim() !== '';
    const archived = this.store.tab() === 'archived';
    const world = this.store.world();
    if (world !== null) {
      const key = searching ? 'chats.empty.worldSearch' : archived ? 'chats.empty.worldArchived' : 'chats.empty.world';
      return this.translator.t(key, { name: world.name });
    }
    if (searching) {
      return this.translator.t('chats.empty.search');
    }
    return this.translator.t(archived ? 'chats.empty.archived' : 'chats.empty.active');
  }

  protected time(conversation: Conversation): string {
    return formatActivity(conversation.last_message_at ?? conversation.created_at, new Date(), this.translator.locale());
  }

  /** The names of the characters where the title does not say them; empty when it does. */
  protected whoIsIn(conversation: Conversation): string {
    const members = groupMembers(conversation);
    const names = members.length > 0 ? members.map((member) => member.first_name).join(', ') : conversation.character_name;
    return names === conversation.title ? '' : names;
  }

  /** The one-line preview of the newest finished message: the user's own and those of a group say who wrote them, an image
   * without a caption and a voice message are named. Empty while the chat has no finished message. */
  protected preview(conversation: Conversation): string {
    const last = conversation.last_message;
    if (last === null || last === undefined) {
      return '';
    }
    let text = last.text;
    if (last.voice) {
      text = text === '' ? this.translator.t('conv.voice.message') : this.translator.t('chats.preview.voice', { text });
    } else if (text === '' && last.kind !== 'text') {
      text = this.translator.t('chats.preview.image');
    }
    if (text === '') {
      return '';
    }
    if (last.author === 'user') {
      return this.translator.t('chats.preview.you', { text });
    }
    const author = memberOf(conversation, last.character_id);
    return author === null ? text : this.translator.t('chats.preview.member', { name: author.first_name, text });
  }

  /** What a character of the chat is doing, in words; empty when none is doing anything. */
  protected activity(conversation: Conversation): string {
    const { activity } = conversation;
    if (activity === null || activity === undefined) {
      return '';
    }
    const doing = activity === 'typing' && conversation.recording === true ? 'recording' : activity;
    return activityText(this.translator, doing, memberOf(conversation, conversation.activity_character_id));
  }

  protected unreadLabel(conversation: Conversation): string {
    return this.translator.plural('chats.unread', conversation.unread_count);
  }
}
