// Who came to a group and who left it while it was written: where the messages say so.
import { Conversation, everyoneIn } from '../chats/chats.model';

/** A character that came or left. */
export interface MemberChange {
  readonly key: string;
  /** The number of the last message before it. Its line stands before the first message with a higher number. */
  readonly seq: number;
  readonly joined: boolean;
  /** The first name of the character. */
  readonly name: string;
}

/**
 * The changes of a group in the order of its messages, and none for a chat with one character (ADR 0120). Who was there
 * from the start did not come, and who left before anybody wrote was never there. The server stores no time and no order
 * between two messages: who left is told first, then who came, each in the order of the characters.
 */
export function memberChanges(chat: Conversation | null): readonly MemberChange[] {
  const changes = everyoneIn(chat).flatMap((member) => {
    const { character_id: id, first_name: name, joined_seq: came = 0, left_seq: left = null, place = 0 } = member;
    if (left !== null && left <= came) {
      return [];
    }
    return [
      ...(came > 0 ? [{ key: `joined-${id}`, seq: came, joined: true, name, place }] : []),
      ...(left === null ? [] : [{ key: `left-${id}`, seq: left, joined: false, name, place }]),
    ];
  });
  return changes
    .sort((a, b) => a.seq - b.seq || Number(a.joined) - Number(b.joined) || a.place - b.place)
    .map(({ key, seq, joined, name }) => ({ key, seq, joined, name }));
}
