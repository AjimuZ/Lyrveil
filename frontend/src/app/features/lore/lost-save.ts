// A save that the server would store twice when it is repeated, and whose answer can be lost after it was stored.
import { toApiError } from '../../core/api/api-error';

/** The answer of a save, or what a save without an answer may have stored. */
export type SaveOutcome<Saved, Found> = { readonly saved: Saved } | { readonly found: Found };

/**
 * Sends saves of one kind, one at a time. When one gets no answer (`NETWORK`), it looks for what may have been stored:
 * at once, and again before the next save when nothing was found, because the server cannot tell a repeated save from a
 * new one. What it finds is for the user to judge, so the save after that is sent.
 */
export class LostSave<Found> {
  private search: (() => Promise<Found | null>) | null = null;

  /**
   * Sends `save`, unless an earlier one without an answer may have been stored. `find` looks for what this one may store
   * and resolves with null when it is not there. Rejects as `save` does. When the search for the earlier one fails,
   * nobody can tell whether it was stored: `save` is not sent, and the failure is the one of the search.
   */
  async send<Saved>(
    save: () => Promise<Saved>,
    find: () => Promise<Found | null>,
  ): Promise<SaveOutcome<Saved, Found>> {
    if (this.search !== null) {
      const found = await this.search();
      this.search = null;
      if (found !== null) {
        return { found };
      }
    }
    try {
      return { saved: await save() };
    } catch (failure) {
      if (toApiError(failure).code !== 'NETWORK') {
        throw failure;
      }
      const found = await find().catch(() => null);
      if (found === null) {
        this.search = find;
        throw failure;
      }
      return { found };
    }
  }

  /** Forgets a save without an answer: the next one is about something else. */
  forget(): void {
    this.search = null;
  }
}
