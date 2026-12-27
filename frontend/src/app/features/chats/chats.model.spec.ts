// Who is in a chat, who was in it, how a group answers by itself, and which names stand beside a title or are taken.
import {
  ChatMember,
  Conversation,
  automaticAnswers,
  everyoneIn,
  groupMembers,
  memberOf,
  namesBesideTitle,
  namesOfPersona,
} from './chats.model';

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

  it('lets everybody answer in a group of two, and two at a time who can answer each other from three on', () => {
    expect(automaticAnswers(2)).toEqual({ mode: 'all', cross: false });
    expect([automaticAnswers(3), automaticAnswers(6)]).toEqual([
      { mode: 'some', cross: true },
      { mode: 'some', cross: true },
    ]);
  });

  it('takes the whole name of the user and its first word', () => {
    expect(namesOfPersona(' Bea  Riva ')).toEqual(['Bea  Riva', 'Bea']);
    expect([namesOfPersona('Bea'), namesOfPersona(' '), namesOfPersona(null)]).toEqual([['Bea'], [], []]);
  });
});
