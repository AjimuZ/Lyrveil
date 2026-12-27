// Who is in a chat, who was in it, and which names stand beside its title.
import { ChatMember, Conversation, everyoneIn, groupMembers, memberOf, namesBesideTitle } from './chats.model';

const member = (id: string, firstName: string, place: number): ChatMember => ({
  character_id: id,
  first_name: firstName,
  name: `${firstName} Neri`,
  avatar_url: null,
  place,
});
const [ALBA, DARIO, CHIARA] = [member('c1', 'Alba', 0), member('c2', 'Dario', 1), member('c3', 'Chiara', 2)] as const;

const chat = (members: readonly ChatMember[], overrides: Partial<Conversation> = {}): Conversation => ({
  id: 'k1',
  character_id: 'c1',
  character_name: 'Alba Neri',
  members,
  title: members.map((item) => item.first_name).join(', '),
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
  ...overrides,
});

describe('the characters of a chat (T-GRP-21)', () => {
  it('finds who wrote a message also after it left the group, and nobody else in its place', () => {
    const group = chat([ALBA, CHIARA], { past_members: [DARIO] });
    expect(groupMembers(group)).toEqual([ALBA, CHIARA]);
    expect(everyoneIn(group)).toEqual([ALBA, CHIARA, DARIO]);
    expect(memberOf(group, 'c2')).toBe(DARIO);
    expect([memberOf(group, 'c9'), memberOf(group, null)]).toEqual([null, null]);
  });

  it('names nobody in a chat with one character, or with none yet', () => {
    const alone = chat([ALBA]);
    expect([everyoneIn(alone), memberOf(alone, 'c1')]).toEqual([[], null]);
    expect([everyoneIn(null), memberOf(null, 'c1')]).toEqual([[], null]);
  });

  it('gives the names only where the title does not say them', () => {
    expect(namesBesideTitle(chat([ALBA, DARIO, CHIARA]))).toBe('');
    expect(namesBesideTitle(chat([ALBA, DARIO, CHIARA], { title: 'Cena di sabato' }))).toBe('Alba, Dario, Chiara');
    expect(namesBesideTitle(chat([ALBA], { title: 'Alba Neri' }))).toBe('');
    expect(namesBesideTitle(chat([ALBA], { title: 'Cena di sabato' }))).toBe('Alba Neri');
  });
});
