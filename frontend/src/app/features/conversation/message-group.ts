// Runs of messages: the first bubble of a run gets the tail toward its sender (docs/frontend.md, screen 2).
import type { Message } from './conversation.model';

type Written = Pick<Message, 'author' | 'character_id'>;

/**
 * Whether a message opens a new run of bubbles: it is the first loaded message, the first under a line across the chat
 * (`underLine`: a new day, or somebody who came or left), or somebody else wrote the message before it (`previous`,
 * undefined for none): two characters of a group are not the same author. Time gaps inside one day do not split a run.
 */
export function startsGroup(previous: Written | undefined, message: Written, underLine: boolean): boolean {
  return (
    underLine ||
    previous === undefined ||
    previous.author !== message.author ||
    (previous.character_id ?? null) !== (message.character_id ?? null)
  );
}
