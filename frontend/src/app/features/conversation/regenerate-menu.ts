// lyr-regenerate-menu: the button beside "Rigenera" and its menu of directions for the new version of a reply.
import { ChangeDetectionStrategy, Component, ElementRef, booleanAttribute, input, output, signal, viewChild } from '@angular/core';

import { TranslatePipe } from '../../core/i18n/translate-pipe';
import { TextKey } from '../../core/i18n/translator';
import { ObIcon } from '../../shared/ui/icon';
import { menuItemAfterKey, placePopover } from '../../shared/ui/popover';
import { DirectionChoice } from './conversation.model';

/** What the menu picks: a ready direction, or `own` for one the user writes. */
export type PickedDirection = DirectionChoice | 'own';

/** The ready directions in menu order. */
const CHOICES: readonly { readonly choice: DirectionChoice; readonly label: TextKey }[] = [
  { choice: 'shorter', label: 'conv.direction.shorter' },
  { choice: 'longer', label: 'conv.direction.longer' },
  { choice: 'sweeter', label: 'conv.direction.sweeter' },
  { choice: 'ironic', label: 'conv.direction.ironic' },
  { choice: 'new_topic', label: 'conv.direction.newTopic' },
];

let nextMenuId = 0;

/**
 * **Rigenera con un'indicazione** (ADR 0101): a button that opens a WAI-ARIA menu in a native popover, with **Più breve**,
 * **Più lunga**, **Più dolce**, **Più ironica**, **Cambia argomento** and **Scrivi un'indicazione…**. `picked` fires once
 * the menu has closed; the parent asks for the new version. It stands beside **Rigenera**, which stays one tap: in the
 * tools of the latest reply (`compact`, 32 px) and in the selection bar of phones and touch screens.
 */
@Component({
  selector: 'lyr-regenerate-menu',
  imports: [TranslatePipe, ObIcon],
  template: `
    <button
      #trigger
      type="button"
      class="ob-icon-btn ob-icon-btn--ghost"
      [class.ob-icon-btn--xs]="compact()"
      aria-haspopup="menu"
      [attr.popovertarget]="menuId"
      [attr.aria-label]="'conv.direction.label' | t"
      [attr.aria-expanded]="open()"
    >
      <ob-icon name="chevron-down" [size]="compact() ? 16 : 20" />
    </button>
    <div
      #menu
      class="ob-menu"
      popover
      role="menu"
      tabindex="-1"
      [id]="menuId"
      [attr.aria-label]="'conv.direction.label' | t"
      (toggle)="toggled($event)"
      (keydown)="menuKey($event)"
    >
      @for (item of choices; track item.choice) {
        <button type="button" class="ob-menu__item" role="menuitem" tabindex="-1" (click)="pick(item.choice)">{{ item.label | t }}</button>
      }
      <div class="ob-menu__sep" role="separator"></div>
      <button type="button" class="ob-menu__item" role="menuitem" tabindex="-1" (click)="pick('own')">
        {{ 'conv.direction.own' | t }}
      </button>
    </div>
  `,
  styleUrl: './regenerate-menu.scss',
  changeDetection: ChangeDetectionStrategy.OnPush,
})
export class RegenerateMenu {
  readonly compact = input(false, { transform: booleanAttribute });
  readonly picked = output<PickedDirection>();

  protected readonly choices = CHOICES;
  /** Two menus of one message can be on the page together, so each has an id of its own. */
  protected readonly menuId = `regenerate-menu-${nextMenuId++}`;
  protected readonly open = signal(false);
  private readonly trigger = viewChild.required<ElementRef<HTMLButtonElement>>('trigger');
  private readonly menu = viewChild.required<ElementRef<HTMLElement>>('menu');

  /** The menu opened or closed: on open it is placed next to its button and its first item takes the focus. */
  protected toggled(event: Event): void {
    const open = (event as ToggleEvent).newState === 'open';
    this.open.set(open);
    if (open) {
      placePopover(this.menu().nativeElement, this.trigger().nativeElement);
      this.items()[0]?.focus();
    }
  }

  /** Up and Down move between the items, Home and End jump to the ends; Tab leaves and closes the menu. */
  protected menuKey(event: KeyboardEvent): void {
    if (event.key === 'Tab') {
      this.close();
      return;
    }
    const items = this.items();
    const next = menuItemAfterKey(event.key, items.indexOf(document.activeElement as HTMLElement), items.length);
    if (next !== null) {
      event.preventDefault();
      items[next]?.focus();
    }
  }

  protected pick(direction: PickedDirection): void {
    this.close();
    this.picked.emit(direction);
  }

  private close(): void {
    const menu = this.menu().nativeElement;
    if (menu.matches(':popover-open')) {
      menu.hidePopover();
    }
  }

  private items(): HTMLElement[] {
    return Array.from(this.menu().nativeElement.querySelectorAll<HTMLElement>('[role="menuitem"]'));
  }
}
