// The language whose notice the user dismissed in a chat (ADR 0099), kept per chat in localStorage, so the notice stays
// away on this browser until the user writes in yet another language.

const PREFIX = 'lyrveil.language-notice.';

/** Returns the language code dismissed in the chat, or null when there is none or the browser refuses storage. */
export function loadDismissedLanguage(conversationId: string): string | null {
  try {
    return localStorage.getItem(PREFIX + conversationId);
  } catch {
    return null;
  }
}

/** Keeps the dismissed language of the chat. A browser that refuses storage keeps it until the chat is closed. */
export function saveDismissedLanguage(conversationId: string, language: string): void {
  try {
    localStorage.setItem(PREFIX + conversationId, language);
  } catch {
    // The notice comes back at the next visit; nothing else depends on it.
  }
}

/** Forgets the choice of a chat that no longer exists. */
export function clearDismissedLanguage(conversationId: string): void {
  try {
    localStorage.removeItem(PREFIX + conversationId);
  } catch {
    // A browser that refuses storage has nothing to forget.
  }
}
