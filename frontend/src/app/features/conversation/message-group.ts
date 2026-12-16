// Runs of messages: the first bubble of a run gets the tail toward its sender (docs/frontend.md, screen 2).
import type { MessageAuthor } from './conversation.model';

/**
 * Whether a message opens a new run of bubbles: it is the first loaded message, the first under a day separator
 * (`newDay`), or its author differs from the author of the message before it (`previous`, undefined for none).
 * Time gaps inside one day do not split a run.
 */
export function startsGroup(previous: MessageAuthor | undefined, author: MessageAuthor, newDay: boolean): boolean {
  return newDay || previous === undefined || previous !== author;
}
