// Placement of native `popover` menus next to the control or point that opens them, and the test that tells the Esc
// and shortcut handlers a popover is open.

/** A box in viewport coordinates, as `getBoundingClientRect()` gives it. A point is a box of no size. */
export interface AnchorBox {
  readonly left: number;
  readonly right: number;
  readonly top: number;
  readonly bottom: number;
}

export interface BoxSize {
  readonly width: number;
  readonly height: number;
}

/** Which edge of the anchor the popover lines up with: its left edge (`start`) or its right edge (`end`). */
export type PopoverAlign = 'start' | 'end';

export interface PopoverPlacement {
  readonly left: number;
  readonly top: number;
  readonly side: 'below' | 'above';
  readonly align: PopoverAlign;
}

/** Space between the anchor and the popover, in CSS pixels. */
export const POPOVER_GAP = 6;
/** The popover never comes closer than this to a viewport edge, in CSS pixels. */
export const VIEWPORT_MARGIN = 8;

/** A point (a long press, a right click) as an anchor. */
export function pointAnchor(x: number, y: number): AnchorBox {
  return { left: x, right: x, top: y, bottom: y };
}

/**
 * The anchor that opens a popover to the right of a left column (the shell's icon rail) instead of under a control in
 * it: a point `POPOVER_GAP` past the column's right edge, so that `popoverPosition` puts the popover's top level with
 * the control's top and its left edge `POPOVER_GAP` past the column.
 */
export function besideColumn(control: AnchorBox, columnRight: number): AnchorBox {
  const x = columnRight + POPOVER_GAP;
  const y = control.top - POPOVER_GAP;
  return { left: x, right: x, top: y, bottom: y };
}

/**
 * Where a popover of `size` goes for `anchor` inside a viewport of `viewport` size. It opens below the anchor; when it
 * does not fit there it flips above, and when it fits on neither side it is pinned inside the bottom margin. Without
 * `align`, an anchor in the right half of the viewport aligns the popover's right edge with its own, so the popover
 * opens toward the middle. The left edge is then clamped to stay inside the margins; a popover wider than the
 * viewport keeps its left edge on the left margin.
 */
export function popoverPosition(anchor: AnchorBox, size: BoxSize, viewport: BoxSize, align?: PopoverAlign): PopoverPlacement {
  const margin = VIEWPORT_MARGIN;
  let top = anchor.bottom + POPOVER_GAP;
  let side: PopoverPlacement['side'] = 'below';
  if (top + size.height > viewport.height - margin) {
    const above = anchor.top - POPOVER_GAP - size.height;
    if (above >= margin) {
      top = above;
      side = 'above';
    } else {
      top = Math.max(margin, viewport.height - margin - size.height);
    }
  }
  const edge = align ?? ((anchor.left + anchor.right) / 2 > viewport.width / 2 ? 'end' : 'start');
  const wanted = edge === 'end' ? anchor.right - size.width : anchor.left;
  const left = Math.min(Math.max(wanted, margin), Math.max(margin, viewport.width - margin - size.width));
  return { left: Math.round(left), top: Math.round(top), side, align: edge };
}

/**
 * Moves an open `popover` element (styled `position: fixed; inset: auto`, as `.ob-menu` and `.ob-popover` are) next to
 * `anchor`, an element or a box. Call it after `showPopover()`, because a closed popover has no size. The popover is
 * first moved to the origin, so the right edge of the viewport does not squeeze its measured width.
 */
export function placePopover(popover: HTMLElement, anchor: Element | AnchorBox, align?: PopoverAlign): PopoverPlacement {
  const box = anchor instanceof Element ? anchor.getBoundingClientRect() : anchor;
  popover.style.left = '0px';
  popover.style.top = '0px';
  // clientWidth leaves out a vertical scrollbar; it is 0 only where there is no layout at all.
  const viewport = { width: document.documentElement.clientWidth || window.innerWidth, height: window.innerHeight };
  const placement = popoverPosition(box, { width: popover.offsetWidth, height: popover.offsetHeight }, viewport, align);
  popover.style.left = `${placement.left}px`;
  popover.style.top = `${placement.top}px`;
  return placement;
}

/**
 * True while a popover is open in `root`. The global shortcuts and the conversation's Esc handler do nothing then:
 * Esc belongs to the popover, which closes itself (`popover="auto"`). A browser that does not know `:popover-open`
 * has no open popover, so the selector error means false.
 */
export function hasOpenPopover(root: Pick<ParentNode, 'querySelector'> = document): boolean {
  try {
    return root.querySelector(':popover-open') !== null;
  } catch {
    return false;
  }
}

/**
 * The menu item to focus after `key` from item `index` of `count` (the WAI-ARIA menu pattern): the arrows move and
 * wrap, Home and End jump to the ends. Null for any other key, or for an empty menu. From no item (`index` -1),
 * ArrowDown goes to the first and ArrowUp to the last.
 */
export function menuItemAfterKey(key: string, index: number, count: number): number | null {
  if (count <= 0) {
    return null;
  }
  switch (key) {
    case 'ArrowDown':
      return index < 0 ? 0 : (index + 1) % count;
    case 'ArrowUp':
      return index < 0 ? count - 1 : (index - 1 + count) % count;
    case 'Home':
      return 0;
    case 'End':
      return count - 1;
    default:
      return null;
  }
}
