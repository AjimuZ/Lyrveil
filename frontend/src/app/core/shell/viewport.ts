// Viewport helpers of the responsive layout: breakpoint queries and the height that follows the on-screen keyboard.

// The breakpoints of ADR 0057: phone < 640 <= rail < 1280 <= sidebar, with the chat list beside the conversation from
// 900 px and the details docked from 1440 px. The media queries of the stylesheets use the same widths.

/** Below this width the phone layout applies: bottom navigation, and the conversation takes the whole screen. */
export const NARROW_QUERY = '(max-width: 639.98px)';

/** From here the navigation is on the left: a 72 px icon rail, then the labelled sidebar from SIDEBAR_QUERY. */
export const RAIL_QUERY = '(min-width: 640px)';

/** From here the chat list stays beside the open conversation (P13.7). */
export const LIST_QUERY = '(min-width: 900px)';

/** From here the navigation is the 190 px sidebar with labels and the full status block. */
export const SIDEBAR_QUERY = '(min-width: 1280px)';

/** From here the conversation's details are docked on the right instead of opening as a drawer (P13.8). */
export const DOCK_QUERY = '(min-width: 1440px)';

/**
 * A phone or tablet driven by touch, with an on-screen keyboard: no hover and a coarse pointer. A laptop with a touch
 * screen keeps its mouse and does not match, so its keyboard behavior stays the desktop one.
 */
export const TOUCH_QUERY = '(hover: none) and (pointer: coarse)';

/** The CSS custom property that carries the visible height; `app.scss` sizes the shell with it. */
export const VIEWPORT_HEIGHT_PROPERTY = '--ob-viewport-height';

/** The CSS custom property that carries how far the visible area is scrolled down; `app.scss` places the shell there. */
export const VIEWPORT_TOP_PROPERTY = '--ob-viewport-top';

/** The slice of `MediaQueryList` the helpers use. */
export interface MediaListLike {
  readonly matches: boolean;
  addEventListener(type: 'change', listener: (event: { matches: boolean }) => void): void;
  removeEventListener(type: 'change', listener: (event: { matches: boolean }) => void): void;
}

/** The slice of `window` the helpers use, so a test can pass a fake. */
export interface ViewportHost {
  matchMedia?: (query: string) => MediaListLike;
  visualViewport?: {
    height: number;
    offsetTop?: number;
    addEventListener(type: string, listener: () => void): void;
    removeEventListener(type: string, listener: () => void): void;
  } | null;
}

/**
 * Returns whether `query` matches now. A browser (or test environment) without `matchMedia` answers false, which is
 * the narrow, single-column behavior: the safe one.
 */
export function matchesMedia(query: string, host: ViewportHost = window): boolean {
  return host.matchMedia?.(query).matches ?? false;
}

/**
 * Calls `onChange` with the new answer each time `query` starts or stops matching. Returns the function that stops
 * listening; without `matchMedia` nothing is observed and the function does nothing.
 */
export function watchMedia(query: string, onChange: (matches: boolean) => void, host: ViewportHost = window): () => void {
  const list = host.matchMedia?.(query);
  if (list === undefined) {
    return () => undefined;
  }
  const listener = (event: { matches: boolean }): void => onChange(event.matches);
  list.addEventListener('change', listener);
  return () => list.removeEventListener('change', listener);
}

/**
 * Keeps `--ob-viewport-height` on `root` equal to the height the user can see, and `--ob-viewport-top` equal to how far
 * that visible area is scrolled down the page. On a phone the on-screen keyboard shrinks the visual viewport but not
 * always the layout viewport, so `100dvh` alone would leave the composer under the keyboard; iOS also scrolls the
 * visible area down to the focused field, which would push the shell's header off the top. The shell is fixed at
 * `--ob-viewport-top` with `--ob-viewport-height`, and falls back to 0 and `100dvh` when they are absent
 * (docs/design-system.md, Mobile). Returns the function that stops tracking and removes both properties. Without
 * `visualViewport` nothing is set.
 */
export function followVisualViewport(root: HTMLElement, host: ViewportHost = window): () => void {
  const viewport = host.visualViewport;
  if (viewport === undefined || viewport === null) {
    return () => undefined;
  }
  const update = (): void => {
    root.style.setProperty(VIEWPORT_HEIGHT_PROPERTY, `${Math.round(viewport.height)}px`);
    // A rubber-band overscroll can report a negative offset for a moment; the shell never moves above the page.
    root.style.setProperty(VIEWPORT_TOP_PROPERTY, `${Math.max(0, Math.round(viewport.offsetTop ?? 0))}px`);
  };
  update();
  viewport.addEventListener('resize', update);
  viewport.addEventListener('scroll', update);
  return () => {
    viewport.removeEventListener('resize', update);
    viewport.removeEventListener('scroll', update);
    root.style.removeProperty(VIEWPORT_HEIGHT_PROPERTY);
    root.style.removeProperty(VIEWPORT_TOP_PROPERTY);
  };
}

/**
 * Whether the router URL is a conversation (`/chats/:id`). On the mobile layout the conversation shows no shell
 * chrome: its own header and composer fill the screen, and the bottom navigation is hidden.
 */
export function isConversationUrl(url: string): boolean {
  return /^\/chats\/[^/?#]+/.test(url);
}

/**
 * Whether the router URL is a conversation's details page (`/chats/:id/details`). Below 640 px the details fill the
 * screen there; on wider screens the same URL opens them docked or as a drawer and gives way to `/chats/:id`.
 */
export function isDetailsUrl(url: string): boolean {
  return /^\/chats\/[^/?#]+\/details(?:[?#]|$)/.test(url);
}

/** Whether the router URL is the chat list itself (`/chats`, with or without a query), where phones show the app bar. */
export function isChatListUrl(url: string): boolean {
  return /^\/chats\/?(?:[?#]|$)/.test(url);
}

/**
 * Whether the router URL belongs to the stories: the scenarios or a world. On phones the navigation's **Storie** item
 * stands for both and stays current on either.
 */
export function isStoriesUrl(url: string): boolean {
  return /^\/(?:scenarios|worlds)(?:[/?#]|$)/.test(url);
}
