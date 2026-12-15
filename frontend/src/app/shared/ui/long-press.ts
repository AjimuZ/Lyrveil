// Long press: opens an element's menu after a 500 ms press that does not move, on a right click, or with the
// context-menu key. iOS has no long-press event, so a pointer timer does the work everywhere.
import { DestroyRef, Directive, ElementRef, inject, output } from '@angular/core';

/** How long a press must last, in milliseconds. */
export const LONG_PRESS_MS = 500;
/** How far the pointer may move during a press, in CSS pixels, before the press counts as a scroll or a drag. */
export const LONG_PRESS_SLOP = 10;
/** After a long press, the click that ends it is swallowed within this time, so it does not also follow a link. */
const SUPPRESS_CLICK_MS = 900;
/** Some phones fire `contextmenu` right after a long touch: within this window it is the same gesture, not a new one. */
const SAME_GESTURE_MS = 700;

export interface LongPressEvent {
  /** Where the menu should open, in viewport coordinates: the press point, or the element's center from the keyboard. */
  readonly x: number;
  readonly y: number;
  readonly source: 'press' | 'contextmenu' | 'keyboard';
}

/**
 * `<li obLongPress (longPress)="openMenu($event)">`. Emits `longPress` once per gesture:
 * - a press with the primary button (finger, pen or mouse) held for LONG_PRESS_MS without moving more than
 *   LONG_PRESS_SLOP pixels; releasing, moving, leaving the element, a cancelled pointer or any scroll cancels it, and
 *   the click that ends a completed press is swallowed;
 * - a `contextmenu` event (right click, or the context-menu key with `source: 'keyboard'` at the element's center),
 *   whose browser menu it prevents.
 * The gesture is a shortcut, never the only way: the element must also keep a visible, focusable button that opens the
 * same menu. The host gets the `ob-long-press` class, which turns off the touch callout and text selection on touch
 * screens (styles/components/_layout.scss).
 */
@Directive({
  selector: '[obLongPress]',
  host: {
    class: 'ob-long-press',
    '(pointerdown)': 'onPointerDown($event)',
    '(pointermove)': 'onPointerMove($event)',
    '(pointerup)': 'cancel()',
    '(pointercancel)': 'cancel()',
    '(pointerleave)': 'cancel()',
    '(contextmenu)': 'onContextMenu($event)',
  },
})
export class ObLongPress {
  readonly longPress = output<LongPressEvent>();

  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private start: { readonly x: number; readonly y: number } | null = null;
  private firedAt = Number.NEGATIVE_INFINITY;
  /** Until when the click that ends a completed press is swallowed; only a press sets it, a right click never does. */
  private suppressClickUntil = Number.NEGATIVE_INFINITY;
  private readonly onScroll = (): void => this.cancel();
  // Capture phase on the host: the click is stopped before a link or button inside the host acts on it.
  private readonly onClickCapture = (event: MouseEvent): void => {
    if (performance.now() < this.suppressClickUntil) {
      this.suppressClickUntil = Number.NEGATIVE_INFINITY;
      event.preventDefault();
      event.stopPropagation();
    }
  };

  constructor() {
    this.host.addEventListener('click', this.onClickCapture, true);
    inject(DestroyRef).onDestroy(() => {
      this.cancel();
      this.host.removeEventListener('click', this.onClickCapture, true);
    });
  }

  protected onPointerDown(event: PointerEvent): void {
    if (event.button !== 0) {
      return;
    }
    this.cancel();
    const start = { x: event.clientX, y: event.clientY };
    this.start = start;
    // Scroll events do not bubble: a capturing listener on the document sees the scroll of any container.
    document.addEventListener('scroll', this.onScroll, { capture: true, passive: true });
    this.timer = setTimeout(() => {
      this.cancel();
      this.suppressClickUntil = performance.now() + SUPPRESS_CLICK_MS;
      this.fire({ x: start.x, y: start.y, source: 'press' });
    }, LONG_PRESS_MS);
  }

  protected onPointerMove(event: PointerEvent): void {
    if (this.start !== null && Math.hypot(event.clientX - this.start.x, event.clientY - this.start.y) > LONG_PRESS_SLOP) {
      this.cancel();
    }
  }

  protected onContextMenu(event: MouseEvent): void {
    event.preventDefault();
    this.cancel();
    if (performance.now() - this.firedAt < SAME_GESTURE_MS) {
      return;
    }
    // The context-menu key gives no pointer position: Chrome reports (0, 0) with no button pressed.
    const fromKeyboard = event.button !== 2 && event.clientX === 0 && event.clientY === 0;
    if (fromKeyboard) {
      const box = this.host.getBoundingClientRect();
      this.fire({ x: box.left + box.width / 2, y: box.top + box.height / 2, source: 'keyboard' });
    } else {
      this.fire({ x: event.clientX, y: event.clientY, source: 'contextmenu' });
    }
  }

  /** Stops a press in progress. */
  protected cancel(): void {
    if (this.timer !== null) {
      clearTimeout(this.timer);
      this.timer = null;
    }
    if (this.start !== null) {
      this.start = null;
      document.removeEventListener('scroll', this.onScroll, { capture: true });
    }
  }

  private fire(event: LongPressEvent): void {
    this.firedAt = performance.now();
    this.longPress.emit(event);
  }
}
