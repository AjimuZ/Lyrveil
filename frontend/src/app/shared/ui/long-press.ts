// Long press: opens an element's menu after a 500 ms press that does not move, on a right click, or with the
// context-menu key. iOS has no long-press event, so a pointer timer does the work everywhere.
import { DestroyRef, Directive, ElementRef, booleanAttribute, inject, input, output } from '@angular/core';

/** How long a press must last, in milliseconds. */
export const LONG_PRESS_MS = 500;
/** How far the pointer may move during a press, in CSS pixels, before the press counts as a scroll or a drag. */
export const LONG_PRESS_SLOP = 10;
/** After a long press, the click that ends it is swallowed within this time, so it does not also follow a link. */
const SUPPRESS_CLICK_MS = 900;
/** After the release of a pointer held past a long press, the click that the release makes is swallowed within this. */
const RELEASE_CLICK_MS = 300;
/** Some phones fire `contextmenu` right after a long touch: within this window it is the same gesture, not a new one. */
const SAME_GESTURE_MS = 700;

export interface LongPressEvent {
  /** Where the menu should open, in viewport coordinates: the press point, or the element's center from the keyboard. */
  readonly x: number;
  readonly y: number;
  readonly source: 'press' | 'contextmenu' | 'keyboard';
  /**
   * True while the pointer that made the gesture is still pressed (always for `press`; for a right click on systems
   * that fire `contextmenu` before the button comes up). A `popover="auto"` menu shown now would close again on that
   * pointer's release, which light-dismisses popovers: open it through `afterRelease`.
   */
  readonly held: boolean;
}

/**
 * Runs `run` once the pointer pressed now has come up or been cancelled, in a later task, after the browser has handled
 * that release (and closed what its light dismiss closes).
 */
export function afterRelease(run: () => void, target: Pick<EventTarget, 'addEventListener' | 'removeEventListener'> = window): void {
  const released = (): void => {
    target.removeEventListener('pointerup', released, true);
    target.removeEventListener('pointercancel', released, true);
    setTimeout(run, 0);
  };
  target.addEventListener('pointerup', released, true);
  target.addEventListener('pointercancel', released, true);
}

/**
 * `<li obLongPress (longPress)="openMenu($event)">`. Emits `longPress` once per gesture:
 * - a press with the primary button (finger, pen or mouse) held for LONG_PRESS_MS without moving more than
 *   LONG_PRESS_SLOP pixels; releasing, moving, leaving the element, a cancelled pointer or any scroll cancels it, and
 *   the click that ends a completed press is swallowed, however long the pointer stays down after it fired;
 * - a `contextmenu` event (right click, or the context-menu key with `source: 'keyboard'` at the element's center),
 *   whose browser menu it prevents.
 * The gesture is a shortcut, never the only way: the element must also keep a visible, focusable button that opens the
 * same menu. The host gets the `ob-long-press` class, which turns off the touch callout and text selection on touch
 * screens (styles/components/_layout.scss).
 *
 * `[obLongPress]="false"` switches the gesture off without removing the directive: no timer runs, a right click keeps
 * the browser's own menu, and the class goes. The conversation uses it to keep the long press to phones and touch
 * screens, where it opens the selection bar.
 */
@Directive({
  selector: '[obLongPress]',
  host: {
    '[class.ob-long-press]': 'obLongPress()',
    '(pointerdown)': 'onPointerDown($event)',
    '(pointermove)': 'onPointerMove($event)',
    '(pointerup)': 'cancel()',
    '(pointercancel)': 'cancel()',
    '(pointerleave)': 'cancel()',
    '(contextmenu)': 'onContextMenu($event)',
  },
})
export class ObLongPress {
  /** Whether the gesture is on; the bare attribute means on. */
  readonly obLongPress = input(true, { transform: booleanAttribute });
  readonly longPress = output<LongPressEvent>();

  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef).nativeElement;
  private timer: ReturnType<typeof setTimeout> | null = null;
  private start: { readonly x: number; readonly y: number } | null = null;
  private firedAt = Number.NEGATIVE_INFINITY;
  /** A pointer went down on the host and has not come up anywhere yet. */
  private pressing = false;
  /** A press fired during the current pointer gesture, so the click its release makes must be swallowed. */
  private pressFired = false;
  // The release is watched on the window: the pointer may come up outside the host.
  private readonly onRelease = (): void => {
    this.pressing = false;
    window.removeEventListener('pointerup', this.onRelease, true);
    window.removeEventListener('pointercancel', this.onRelease, true);
    if (this.pressFired) {
      this.pressFired = false;
      this.suppressClickUntil = performance.now() + RELEASE_CLICK_MS;
    }
  };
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
      this.onRelease();
      this.host.removeEventListener('click', this.onClickCapture, true);
    });
  }

  protected onPointerDown(event: PointerEvent): void {
    if (!this.obLongPress()) {
      return;
    }
    if (!this.pressing) {
      this.pressing = true;
      this.pressFired = false;
      window.addEventListener('pointerup', this.onRelease, true);
      window.addEventListener('pointercancel', this.onRelease, true);
    }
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
      this.pressFired = true;
      this.fire({ x: start.x, y: start.y, source: 'press', held: this.pressing });
    }, LONG_PRESS_MS);
  }

  protected onPointerMove(event: PointerEvent): void {
    if (this.start !== null && Math.hypot(event.clientX - this.start.x, event.clientY - this.start.y) > LONG_PRESS_SLOP) {
      this.cancel();
    }
  }

  protected onContextMenu(event: MouseEvent): void {
    if (!this.obLongPress()) {
      return;
    }
    event.preventDefault();
    this.cancel();
    if (performance.now() - this.firedAt < SAME_GESTURE_MS) {
      return;
    }
    // The context-menu key gives no pointer position: Chrome reports (0, 0) with no button pressed.
    const fromKeyboard = event.button !== 2 && event.clientX === 0 && event.clientY === 0;
    if (fromKeyboard) {
      const box = this.host.getBoundingClientRect();
      this.fire({ x: box.left + box.width / 2, y: box.top + box.height / 2, source: 'keyboard', held: false });
    } else {
      this.fire({ x: event.clientX, y: event.clientY, source: 'contextmenu', held: this.pressing });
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
