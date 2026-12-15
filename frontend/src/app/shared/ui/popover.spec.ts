// Placement of popover menus, the open-popover test and the menu keys.
import {
  POPOVER_GAP,
  VIEWPORT_MARGIN,
  besideColumn,
  hasOpenPopover,
  menuItemAfterKey,
  placePopover,
  pointAnchor,
  popoverPosition,
} from './popover';

const VIEWPORT = { width: 1280, height: 800 };
const MENU = { width: 208, height: 150 };
const box = (left: number, top: number, width = 40, height = 40) => ({
  left,
  right: left + width,
  top,
  bottom: top + height,
});

describe('popoverPosition', () => {
  it('opens below the anchor, lined up with its left edge in the left half of the viewport', () => {
    expect(popoverPosition(box(100, 100), MENU, VIEWPORT)).toEqual({
      left: 100,
      top: 140 + POPOVER_GAP,
      side: 'below',
      align: 'start',
    });
  });

  it('lines up with the right edge of an anchor in the right half, so it opens toward the middle', () => {
    const placement = popoverPosition(box(1000, 100), MENU, VIEWPORT);
    expect(placement.align).toBe('end');
    expect(placement.left).toBe(1040 - MENU.width);
  });

  it('follows an explicit alignment', () => {
    expect(popoverPosition(box(1000, 100), MENU, VIEWPORT, 'start').left).toBe(1000);
    expect(popoverPosition(box(400, 100), MENU, VIEWPORT, 'end').left).toBe(440 - MENU.width);
  });

  it('flips above the anchor when it does not fit below', () => {
    const placement = popoverPosition(box(100, 700), MENU, VIEWPORT);
    expect(placement.side).toBe('above');
    expect(placement.top).toBe(700 - POPOVER_GAP - MENU.height);
  });

  it('is pinned inside the bottom margin when it fits on neither side', () => {
    const tall = { width: 208, height: 700 };
    const placement = popoverPosition(box(100, 300), tall, VIEWPORT);
    expect(placement.top).toBe(VIEWPORT.height - VIEWPORT_MARGIN - tall.height);
    expect(placement.side).toBe('below');
  });

  it('never crosses the side margins, even for a popover wider than the viewport', () => {
    expect(popoverPosition(box(2, 100), MENU, VIEWPORT, 'start').left).toBe(VIEWPORT_MARGIN);
    expect(popoverPosition(box(1270, 100, 8), MENU, VIEWPORT, 'start').left).toBe(VIEWPORT.width - VIEWPORT_MARGIN - MENU.width);
    expect(popoverPosition(box(100, 100), { width: 400, height: 100 }, { width: 390, height: 844 }).left).toBe(VIEWPORT_MARGIN);
  });

  it('takes a point, such as the place of a long press', () => {
    expect(popoverPosition(pointAnchor(200, 300), MENU, VIEWPORT)).toEqual({
      left: 200,
      top: 300 + POPOVER_GAP,
      side: 'below',
      align: 'start',
    });
  });
});

describe('besideColumn', () => {
  it('opens a popover past the column edge, level with the control, instead of over the column', () => {
    const bell = box(14, 70, 44, 44);
    expect(popoverPosition(besideColumn(bell, 72), MENU, VIEWPORT, 'start')).toEqual({
      left: 72 + POPOVER_GAP,
      top: 70,
      side: 'below',
      align: 'start',
    });
  });
});

describe('placePopover', () => {
  it('measures the popover and moves it next to its anchor', () => {
    const popover = document.createElement('div');
    Object.defineProperty(popover, 'offsetWidth', { value: MENU.width });
    Object.defineProperty(popover, 'offsetHeight', { value: MENU.height });
    const anchor = document.createElement('button');
    anchor.getBoundingClientRect = () => DOMRect.fromRect({ x: 50, y: 60, width: 44, height: 44 });

    const placement = placePopover(popover, anchor);
    expect(placement.side).toBe('below');
    expect(popover.style.left).toBe('50px');
    expect(popover.style.top).toBe(`${104 + POPOVER_GAP}px`);
  });
});

describe('hasOpenPopover', () => {
  it('is true while the document holds an open popover', () => {
    const open = { querySelector: (selector: string) => (selector === ':popover-open' ? document.body : null) };
    expect(hasOpenPopover(open)).toBe(true);
    expect(hasOpenPopover({ querySelector: () => null })).toBe(false);
  });

  it('is false in a browser that does not know the selector', () => {
    const old = {
      querySelector: () => {
        throw new SyntaxError("':popover-open' is not a valid selector");
      },
    };
    expect(hasOpenPopover(old)).toBe(false);
  });
});

describe('menuItemAfterKey', () => {
  it('moves with the arrows, wrapping around, and jumps with Home and End', () => {
    expect(menuItemAfterKey('ArrowDown', 0, 3)).toBe(1);
    expect(menuItemAfterKey('ArrowDown', 2, 3)).toBe(0);
    expect(menuItemAfterKey('ArrowUp', 0, 3)).toBe(2);
    expect(menuItemAfterKey('Home', 2, 3)).toBe(0);
    expect(menuItemAfterKey('End', 0, 3)).toBe(2);
  });

  it('enters the menu from no item and ignores other keys and empty menus', () => {
    expect(menuItemAfterKey('ArrowDown', -1, 3)).toBe(0);
    expect(menuItemAfterKey('ArrowUp', -1, 3)).toBe(2);
    expect(menuItemAfterKey('Enter', 0, 3)).toBeNull();
    expect(menuItemAfterKey('ArrowDown', 0, 0)).toBeNull();
  });
});
