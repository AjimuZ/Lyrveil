// The lines of who came and who left (T-GRP-21): which there are, after which message, and in which order.
import { ChatMember, Conversation } from '../chats/chats.model';
import { memberChanges } from './group-history';

const member = (name: string, place: number, joined: number, left: number | null = null): ChatMember => ({
  character_id: name.toLowerCase(),
  first_name: name,
  name: `${name} Neri`,
  avatar_url: null,
  place,
  joined_seq: joined,
  left_seq: left,
});

const chat = (members: readonly ChatMember[], past: readonly ChatMember[] = []): Conversation => ({
  id: 'k1',
  character_id: 'alba',
  character_name: 'Alba Neri',
  members,
  past_members: past,
  title: 'Gruppo',
  language: null,
  effective_language: 'it',
  status: 'active',
  pinned: false,
  pinned_at: null,
  shares_memory: false,
  debug_mode: false,
  unread_count: 0,
  last_message_at: null,
  created_at: '2026-12-27T10:00:00.000Z',
  updated_at: '2026-12-27T10:00:00.000Z',
});

const lines = (conversation: Conversation | null): readonly string[] =>
  memberChanges(conversation).map(({ seq, joined, name }) => `${seq} ${joined ? '+' : '-'}${name}`);

describe('memberChanges (T-GRP-21)', () => {
  it('tells nothing of who was there from the start, of a chat with one character, and of no chat', () => {
    const without: ChatMember = { character_id: 'dario', first_name: 'Dario', name: 'Dario Neri', avatar_url: null };
    expect(lines(chat([member('Alba', 0, 0), without]))).toEqual([]);
    expect([lines(chat([member('Alba', 0, 0)])), lines(null)]).toEqual([[], []]);
  });

  it('tells who came and who left in the order of the messages', () => {
    const past = [member('Dario', 1, 0, 8), member('Gino', 4, 8, 12)];
    const present = [member('Alba', 0, 0), member('Tessa', 3, 8), member('Chiara', 2, 8)];
    expect(lines(chat(present, past))).toEqual(['8 -Dario', '8 +Chiara', '8 +Tessa', '8 +Gino', '12 -Gino']);
    const keys = memberChanges(chat(present, past)).map(({ key }) => key);
    expect(new Set(keys).size).toBe(keys.length);
  });

  it('tells nothing of who came and left while nobody wrote', () => {
    expect(lines(chat([member('Alba', 0, 0), member('Dario', 1, 0)], [member('Gino', 2, 5, 5)]))).toEqual([]);
    // Nor of a change before the first message: nobody was there to see it.
    expect(lines(chat([member('Alba', 0, 0), member('Dario', 1, 0)], [member('Chiara', 2, 0, 0)]))).toEqual([]);
  });
});
