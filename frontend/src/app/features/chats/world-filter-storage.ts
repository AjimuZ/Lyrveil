// The world that the chat list is filtered by, kept in sessionStorage (docs/frontend.md, Persistence): it survives a
// reload and ends with the browser tab, because a filter still on days later would look like lost chats.

const KEY = 'lyrveil.chat-world';

/** The chosen world. The name is kept beside the id, so the filter can be named before the worlds are read. */
export interface WorldFilter {
  readonly id: string;
  readonly name: string;
}

/** Returns the kept choice, or null when there is none, it is broken or the browser refuses storage. */
export function loadWorldFilter(): WorldFilter | null {
  try {
    const kept: unknown = JSON.parse(sessionStorage.getItem(KEY) ?? 'null');
    if (typeof kept !== 'object' || kept === null) {
      return null;
    }
    const { id, name } = kept as Partial<Record<keyof WorldFilter, unknown>>;
    return typeof id === 'string' && id !== '' && typeof name === 'string' ? { id, name } : null;
  } catch {
    return null;
  }
}

/** Keeps the choice, or forgets it for null. A browser that refuses storage keeps it until the page is closed. */
export function saveWorldFilter(world: WorldFilter | null): void {
  try {
    if (world === null) {
      sessionStorage.removeItem(KEY);
    } else {
      sessionStorage.setItem(KEY, JSON.stringify({ id: world.id, name: world.name }));
    }
  } catch {
    // Only the memory across reloads is lost.
  }
}
