// Places the tooltip of a control of the icon rail beside it, outside the rail's scroll box, and lets Escape dismiss it.
import { DestroyRef, Directive, ElementRef, inject, signal } from '@angular/core';

/** Space between the control's right edge and its tooltip, in CSS pixels. */
export const RAIL_TIP_GAP = 12;

/**
 * Put on a rail control whose tooltip is a `position: fixed` child that reads `--tip-x` and `--tip-y` (the nav link's
 * `.label`, the status cluster's `.tip`). The rail scrolls on short windows, and a scroll box clips anything absolutely
 * placed inside it, so on pointer entry and on focus this directive writes `--tip-x` (the control's right edge plus
 * RAIL_TIP_GAP) and `--tip-y` (its vertical center) on the host, in viewport pixels. While the host is hovered or
 * focused, a scroll of any container (the rail's own column on a short window) places the tooltip again, so a shown
 * tooltip stays beside its control.
 *
 * WCAG 1.4.13: Escape anywhere marks a hovered or focused host with `data-tip-off`, and the stylesheet hides the
 * tooltip of a marked host. The mark stays until the host is neither hovered nor focused, so the tooltip does not come
 * back while the pointer or the focus is still on it. Being hoverable is the stylesheet's job: the tooltip is a child of
 * the host, so hovering it keeps the host hovered, and a `::before` bridges the gap.
 *
 * Showing the tooltip is the stylesheet's job too (hover where a pointer can hover, and `:focus-visible`), and its
 * text is the control's accessible name or part of it, so nothing depends on the tooltip being seen.
 */
@Directive({
  selector: '[lyrRailTip]',
  host: {
    '[attr.data-tip-off]': "off() ? '' : null",
    '(pointerenter)': 'enter()',
    '(pointerleave)': 'leave()',
    '(focusin)': 'focus()',
    '(focusout)': 'blur()',
    '(document:keydown.escape)': 'dismiss()',
  },
})
export class RailTip {
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private hovered = false;
  private focused = false;
  private following = false;
  // Scroll events do not bubble: a capturing listener on the document sees the scroll of any container.
  private readonly onScroll = (): void => this.place();

  constructor() {
    inject(DestroyRef).onDestroy(() => this.unfollow());
  }

  /** Whether Escape has hidden the tooltip since the pointer or the focus came. */
  readonly off = signal(false);

  place(): void {
    const box = this.host.getBoundingClientRect();
    this.host.style.setProperty('--tip-x', `${Math.round(box.right + RAIL_TIP_GAP)}px`);
    this.host.style.setProperty('--tip-y', `${Math.round(box.top + box.height / 2)}px`);
  }

  enter(): void {
    this.hovered = true;
    this.place();
    this.follow();
  }

  leave(): void {
    this.hovered = false;
    this.settle();
  }

  focus(): void {
    this.focused = true;
    this.place();
    this.follow();
  }

  blur(): void {
    this.focused = false;
    this.settle();
  }

  /** Escape hides the tooltip on screen; a popover or a dialog that also closes on that Escape is not affected. */
  dismiss(): void {
    if (this.hovered || this.focused) {
      this.off.set(true);
    }
  }

  private settle(): void {
    if (!this.hovered && !this.focused) {
      this.off.set(false);
      this.unfollow();
    }
  }

  private follow(): void {
    if (!this.following) {
      this.following = true;
      document.addEventListener('scroll', this.onScroll, { capture: true, passive: true });
    }
  }

  private unfollow(): void {
    if (this.following) {
      this.following = false;
      document.removeEventListener('scroll', this.onScroll, { capture: true });
    }
  }
}
