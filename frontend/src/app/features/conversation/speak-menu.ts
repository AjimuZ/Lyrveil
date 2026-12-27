// lyr-speak-menu: Fai parlare, the button of the composer of a group and its menu of who can write now.
import { ChangeDetectionStrategy, Component, ElementRef, computed, inject, output, signal, viewChild } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { ObAvatar } from '../../shared/ui/avatar';
import { ObIcon } from '../../shared/ui/icon';
import { menuItemAfterKey, placePopover } from '../../shared/ui/popover';
import { ConversationStore, isActive } from './conversation-store';
import { MAX_ROUND_REPLIES, Message } from './conversation.model';

/** Whether `message` is one of the replies that the server counts against `MAX_ROUND_REPLIES`. */
function counts(message: Message): boolean {
  return message.author === 'character' && (isActive(message) || (message.status !== 'failed' && message.content !== ''));
}

/**
 * **Fai parlare qualcuno** (ADR 0120): a button that opens a menu in a native popover, with the characters that are in the
 * group. A line above them says what a choice does or, when nobody can write now, why: the chat is archived, the user has
 * written nothing yet, or `MAX_ROUND_REPLIES` messages of theirs already follow the user's newest one. One that is
 * already answering says so. All of them stay in the menu then, and do nothing.
 *
 * No answer of the server says who can write, because that changes with every message: these are its rules, read from the
 * messages on screen, and its refusal has the last word. `picked` fires once the menu has closed, with the id of the
 * character; the parent asks for the reply.
 */
@Component({
  selector: 'lyr-speak-menu',
  imports: [TranslatePipe, ObAvatar, ObIcon],
  template: `
    <button
      #trigger
      type="button"
      class="ob-icon-btn ob-icon-btn--ghost ob-icon-btn--md trigger"
      aria-haspopup="menu"
      popovertarget="speak-menu"
      [attr.aria-label]="'conv.speak.button' | t"
      [attr.aria-expanded]="open()"
    >
      <ob-icon name="users-round" [size]="22" />
    </button>
    <div #panel class="ob-menu" popover id="speak-menu" (toggle)="toggled($event)">
      <p class="hint" id="speak-hint">{{ (refusal() ?? 'conv.speak.hint') | t }}</p>
      <div
        role="menu"
        tabindex="-1"
        aria-describedby="speak-hint"
        [attr.aria-label]="'conv.speak.button' | t"
        (keydown)="menuKey($event)"
      >
        @for (item of items(); track item.id) {
          <button
            type="button"
            class="ob-menu__item"
            role="menuitem"
            tabindex="-1"
            [attr.aria-disabled]="item.blocked ? 'true' : null"
            (click)="pick(item)"
          >
            <ob-avatar [name]="item.name" [src]="item.avatarUrl" [size]="28" />
            <span class="name">{{ item.name }}</span>
            @if (item.busy) {
              <span class="busy">{{ 'conv.speak.busy' | t }}</span>
            }
          </button>
        }
      </div>
    </div>
  `,
  styleUrl: './speak-menu.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class SpeakMenu {
  readonly picked = output<string>();

  private readonly store = inject(ConversationStore);
  private readonly trigger = viewChild.required<ElementRef<HTMLButtonElement>>('trigger');
  private readonly panel = viewChild.required<ElementRef<HTMLElement>>('panel');
  protected readonly open = signal(false);

  /** Why no character can write now, or null. */
  protected readonly refusal = computed<TextKey | null>(() => {
    if (this.store.conversation()?.status !== 'active') {
      return 'conv.speak.archived';
    }
    const messages = this.store.messages();
    const answered = messages.filter((message) => message.author === 'user' && message.status !== 'failed').at(-1)?.seq ?? 0;
    if (answered === 0 && !this.store.hasOlder()) {
      return 'conv.speak.unwritten';
    }
    const written = messages.filter((message) => message.seq > answered && counts(message)).length;
    return written >= MAX_ROUND_REPLIES ? 'conv.speak.full' : null;
  });

  /** The characters of the group. While a photo of a character is drawn, that one can still write. */
  protected readonly items = computed(() => {
    const refused = this.refusal() !== null;
    const messages = this.store.messages();
    const transcribing = messages.some((message) => message.author === 'user' && isActive(message));
    return this.store.characters().map(({ id, name, avatarUrl }) => {
      const reply = messages.find((message) => message.character_id === id && message.kind === 'text' && isActive(message));
      // Everybody waits for the words of a recording, and those that they do not call leave. A choice keeps one there.
      const undecided =
        transcribing && reply?.status === 'queued' && reply.variant_count < 2 && !this.store.askedReplies().has(reply.id);
      const busy = this.store.asking().has(id) || (reply !== undefined && !undecided);
      return { id, name, avatarUrl, busy, blocked: refused || busy };
    });
  });

  /** The menu opened or closed: on open it is placed next to its button and its first item takes the focus. */
  protected toggled(event: Event): void {
    const open = (event as ToggleEvent).newState === 'open';
    this.open.set(open);
    if (open) {
      placePopover(this.panel().nativeElement, this.trigger().nativeElement);
      this.buttons()[0]?.focus();
    }
  }

  /** Up and Down move between the items, Home and End jump to the ends; Tab leaves and closes the menu. */
  protected menuKey(event: KeyboardEvent): void {
    if (event.key === 'Tab') {
      this.close();
      return;
    }
    const buttons = this.buttons();
    const next = menuItemAfterKey(event.key, buttons.indexOf(document.activeElement as HTMLElement), buttons.length);
    if (next !== null) {
      event.preventDefault();
      buttons[next]?.focus();
    }
  }

  protected pick(item: { readonly id: string; readonly blocked: boolean }): void {
    if (!item.blocked) {
      this.close();
      this.picked.emit(item.id);
    }
  }

  private close(): void {
    const panel = this.panel().nativeElement;
    if (panel.matches(':popover-open')) {
      panel.hidePopover();
    }
  }

  private buttons(): HTMLElement[] {
    return Array.from(this.panel().nativeElement.querySelectorAll<HTMLElement>('[role="menuitem"]'));
  }
}
