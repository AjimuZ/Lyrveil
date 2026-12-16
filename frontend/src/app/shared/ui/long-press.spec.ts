// Behavior of the long-press helper: the 500 ms timer, what cancels it, the context menu and the swallowed click.
import { Component } from '@angular/core';
import { ComponentFixture, TestBed } from '@angular/core/testing';

import { LONG_PRESS_MS, LONG_PRESS_SLOP, LongPressEvent, ObLongPress, afterRelease } from './long-press';
import { find } from './test-dom';

@Component({
  selector: 'lyr-long-press-host',
  imports: [ObLongPress],
  template: `
    <div class="scroller">
      <div class="row" obLongPress (longPress)="presses.push($event)">
        <a class="link" href="#chat" (click)="clicks = clicks + 1">Nerea</a>
      </div>
    </div>
  `,
})
class LongPressHost {
  readonly presses: LongPressEvent[] = [];
  clicks = 0;
}

/** A pointer event; jsdom may lack PointerEvent, and the helper reads only the mouse fields. */
function pointer(type: string, init: MouseEventInit = {}): Event {
  const Constructor = typeof PointerEvent === 'function' ? PointerEvent : MouseEvent;
  return new Constructor(type, { bubbles: true, cancelable: true, button: 0, ...init });
}

describe('obLongPress', () => {
  let fixture: ComponentFixture<LongPressHost>;
  let row: HTMLElement;
  let link: HTMLAnchorElement;

  beforeEach(() => {
    vi.useFakeTimers();
    fixture = TestBed.createComponent(LongPressHost);
    fixture.detectChanges();
    row = find(fixture.nativeElement as HTMLElement, '.row');
    link = find<HTMLAnchorElement>(row, '.link');
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  const presses = (): LongPressEvent[] => fixture.componentInstance.presses;

  it('marks its host and fires once a still press has lasted 500 ms, at the press point', () => {
    expect(row.classList.contains('ob-long-press')).toBe(true);
    link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
    vi.advanceTimersByTime(LONG_PRESS_MS - 1);
    expect(presses()).toEqual([]);
    vi.advanceTimersByTime(1);
    expect(presses()).toEqual([{ x: 40, y: 60, source: 'press', held: true }]);
  });

  it('swallows the click that ends a long press, and only that one', () => {
    link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    link.dispatchEvent(pointer('pointerup'));
    const ending = new MouseEvent('click', { bubbles: true, cancelable: true });
    link.dispatchEvent(ending);
    expect(ending.defaultPrevented).toBe(true);
    expect(fixture.componentInstance.clicks).toBe(0);

    const next = new MouseEvent('click', { bubbles: true, cancelable: true });
    link.dispatchEvent(next);
    expect(fixture.componentInstance.clicks).toBe(1);
  });

  it('swallows the click of a release that comes long after the press fired', () => {
    link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    vi.spyOn(performance, 'now').mockReturnValue(performance.now() + 5_000);
    link.dispatchEvent(pointer('pointerup'));
    const ending = new MouseEvent('click', { bubbles: true, cancelable: true });
    link.dispatchEvent(ending);
    vi.restoreAllMocks();
    expect(ending.defaultPrevented).toBe(true);
    expect(fixture.componentInstance.clicks).toBe(0);
  });

  it('reports a right click as held while its button is still down, as some systems fire the menu on press', () => {
    link.dispatchEvent(pointer('pointerdown', { button: 2, clientX: 70, clientY: 80 }));
    link.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, button: 2, clientX: 70, clientY: 80 }));
    link.dispatchEvent(pointer('pointerup', { button: 2 }));
    expect(presses()).toEqual([{ x: 70, y: 80, source: 'contextmenu', held: true }]);
  });

  it('lets an ordinary click through', () => {
    link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
    vi.advanceTimersByTime(120);
    link.dispatchEvent(pointer('pointerup'));
    link.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    expect(presses()).toEqual([]);
    expect(fixture.componentInstance.clicks).toBe(1);
  });

  it('is cancelled by a move beyond the slop, but not by a small tremble', () => {
    link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
    link.dispatchEvent(pointer('pointermove', { clientX: 40 + LONG_PRESS_SLOP - 2, clientY: 62 }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    expect(presses().length).toBe(1);

    link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
    link.dispatchEvent(pointer('pointermove', { clientX: 40, clientY: 60 + LONG_PRESS_SLOP + 1 }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    expect(presses().length).toBe(1);
  });

  it('is cancelled by a scroll of any container, by a cancelled pointer and by leaving the element', () => {
    for (const stop of [
      () => find(fixture.nativeElement as HTMLElement, '.scroller').dispatchEvent(new Event('scroll')),
      () => link.dispatchEvent(pointer('pointercancel')),
      () => row.dispatchEvent(pointer('pointerleave', { bubbles: false })),
    ]) {
      link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
      vi.advanceTimersByTime(200);
      stop();
      vi.advanceTimersByTime(LONG_PRESS_MS);
    }
    expect(presses()).toEqual([]);
  });

  it('ignores a press with another button', () => {
    link.dispatchEvent(pointer('pointerdown', { button: 1, clientX: 40, clientY: 60 }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    expect(presses()).toEqual([]);
  });

  it('fires at once on a right click, without the browser menu and without swallowing the next click', () => {
    const menu = new MouseEvent('contextmenu', { bubbles: true, cancelable: true, button: 2, clientX: 70, clientY: 80 });
    link.dispatchEvent(menu);
    expect(menu.defaultPrevented).toBe(true);
    expect(presses()).toEqual([{ x: 70, y: 80, source: 'contextmenu', held: false }]);

    link.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }));
    expect(fixture.componentInstance.clicks).toBe(1);
  });

  it('opens from the context-menu key at the center of the element', () => {
    row.getBoundingClientRect = () => DOMRect.fromRect({ x: 10, y: 20, width: 300, height: 60 });
    row.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, button: 0, clientX: 0, clientY: 0 }));
    expect(presses()).toEqual([{ x: 160, y: 50, source: 'keyboard', held: false }]);
  });

  it('counts the context menu that some phones fire after a long touch as the same gesture', () => {
    link.dispatchEvent(pointer('pointerdown', { clientX: 40, clientY: 60 }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    link.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true, cancelable: true, clientX: 40, clientY: 60 }));
    expect(presses().length).toBe(1);
  });
});

describe('afterRelease', () => {
  afterEach(() => {
    vi.useRealTimers();
  });

  it('runs once, in a later task, after the pointer comes up or is cancelled', () => {
    vi.useFakeTimers();
    for (const release of ['pointerup', 'pointercancel']) {
      const target = new EventTarget();
      const run = vi.fn();
      afterRelease(run, target);
      vi.advanceTimersByTime(1_000);
      expect(run).not.toHaveBeenCalled();
      target.dispatchEvent(new Event(release));
      expect(run).not.toHaveBeenCalled();
      vi.advanceTimersByTime(0);
      expect(run).toHaveBeenCalledTimes(1);
      target.dispatchEvent(new Event('pointerup'));
      vi.advanceTimersByTime(0);
      expect(run).toHaveBeenCalledTimes(1);
    }
  });
});

@Component({
  selector: 'lyr-long-press-off-host',
  imports: [ObLongPress],
  template: `<div class="row" [obLongPress]="on" (longPress)="presses.push($event)">Nerea</div>`,
})
class SwitchedOffHost {
  readonly presses: LongPressEvent[] = [];
  on = false;
}

describe('obLongPress switched off', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('runs no timer, keeps the browser menu and drops its class until it is switched on', () => {
    const fixture = TestBed.createComponent(SwitchedOffHost);
    fixture.detectChanges();
    const row = find(fixture.nativeElement as HTMLElement, '.row');
    expect(row.classList.contains('ob-long-press')).toBe(false);

    row.dispatchEvent(pointer('pointerdown', { clientX: 10, clientY: 10 }));
    vi.advanceTimersByTime(LONG_PRESS_MS * 2);
    const menu = new MouseEvent('contextmenu', { bubbles: true, cancelable: true, button: 2, clientX: 10, clientY: 10 });
    row.dispatchEvent(menu);
    expect(menu.defaultPrevented).toBe(false);
    expect(fixture.componentInstance.presses).toEqual([]);

    fixture.componentInstance.on = true;
    fixture.changeDetectorRef.markForCheck();
    fixture.detectChanges();
    expect(row.classList.contains('ob-long-press')).toBe(true);
    row.dispatchEvent(pointer('pointerdown', { clientX: 10, clientY: 10 }));
    vi.advanceTimersByTime(LONG_PRESS_MS);
    expect(fixture.componentInstance.presses.map((press) => press.source)).toEqual(['press']);
  });
});
