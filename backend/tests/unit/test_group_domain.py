"""Tests of lyrveil/domain/conversations.py: who is in a chat and who was, and how a group answers while the user chose
nothing (T-GRP-20; ADR 0120)."""

import pytest

from lyrveil.domain.conversations import Conversation, ConversationStatus, GroupReplyMode, Member, MemberKey

DARIO = Member("d", "Dario", "Dario Venturi")
CHIARA = Member("c", "Chiara", "Chiara Riva", position=1, left_seq=8)
TESSA = Member("t", "Tessa", "Tessa", position=2, joined_seq=8)
ILARIO = Member("i", "Ilario", "Ilario", position=3, joined_seq=8, left_seq=12)
NEREA = Member("n", "Nerea", "Nerea", position=4, joined_seq=8, left_seq=8)


def chat(
    members: tuple[Member, ...],
    past: tuple[Member, ...] = (),
    mode: GroupReplyMode | None = None,
    cross_replies: bool | None = None,
) -> Conversation:
    now = "2026-11-07T10:00:00.000Z"
    return Conversation(
        id="chat",
        character_id="d",
        character_name="Dario Venturi",
        title="Faro",
        language=None,
        effective_language="it",
        status=ConversationStatus.ACTIVE,
        pinned_at=None,
        shares_memory=False,
        unread_count=0,
        last_message_at=None,
        created_at=now,
        updated_at=now,
        deleted_at=None,
        members=members,
        past_members=past,
        group_reply_mode=mode,
        group_cross_replies=cross_replies,
    )


@pytest.mark.parametrize(
    ("member", "first", "last", "there"),
    [
        (DARIO, 1, 1, True),
        (CHIARA, 8, 8, True),
        (CHIARA, 9, 20, False),
        (CHIARA, 5, 20, True),
        # The message that a character comes after is not one of its own.
        (TESSA, 8, 8, False),
        (TESSA, 9, 9, True),
        (TESSA, 1, 9, True),
        (ILARIO, 1, 8, False),
        (ILARIO, 9, 12, True),
        (ILARIO, 13, 13, False),
        # It left before anybody wrote, so no range around that moment has it.
        (NEREA, 5, 15, False),
        (NEREA, 8, 9, False),
    ],
)
def test_a_member_is_there_from_the_message_after_it_came_to_the_last_before_it_left(
    member: Member, first: int, last: int, there: bool
) -> None:
    assert member.was_there(first, last) is there


@pytest.mark.parametrize(
    ("member", "asked", "part"),
    [
        (DARIO, (1, 20), (1, 20)),
        (DARIO, (-3, 4), (1, 4)),
        (CHIARA, (3, 20), (3, 8)),
        (TESSA, (3, 20), (9, 20)),
        (ILARIO, (3, 20), (9, 12)),
    ],
)
def test_the_part_of_the_chat_for_which_a_member_was_there(
    member: Member, asked: tuple[int, int], part: tuple[int, int]
) -> None:
    assert member.present_between(*asked) == part


def test_a_member_that_was_not_there_has_no_part_of_the_chat() -> None:
    for member, asked in ((TESSA, (2, 8)), (CHIARA, (9, 12)), (ILARIO, (1, 8)), (ILARIO, (13, 20)), (NEREA, (1, 20))):
        first, last = member.present_between(*asked)
        assert first > last, member.first_name


def test_who_left_is_no_member_and_stays_among_those_who_wrote_and_remember() -> None:
    group = chat((DARIO, TESSA), (CHIARA, ILARIO))
    assert group.is_group
    assert group.member_ids == ("d", "t")
    assert group.default_title == "Dario, Tessa"
    assert [member.first_name for member in group.everyone] == ["Dario", "Chiara", "Tessa", "Ilario"]
    assert group.reader_keys == tuple(MemberKey("chat", member) for member in ("d", "c", "t", "i"))
    assert (group.member("c"), group.member("t"), group.member("nobody")) == (CHIARA, TESSA, None)
    alone = chat((DARIO,))
    assert alone.everyone == alone.members
    assert alone.reader_keys == alone.member_keys


def test_a_group_answers_by_its_size_until_the_user_chooses() -> None:
    pair, three = (DARIO, TESSA), (DARIO, TESSA, Member("n", "Nerea", "Nerea", position=4))
    assert [chat(members).reply_mode for members in ((DARIO,), pair, three)] == ["all", "all", "some"]
    assert [chat(members).cross_replies for members in ((DARIO,), pair, three)] == [False, False, True]
    # Who left is not counted.
    assert chat(pair, (CHIARA, ILARIO)).reply_mode == "all"
    assert (chat(pair, mode="some").reply_mode, chat(three, mode="all").reply_mode) == ("some", "all")
    assert chat(pair, cross_replies=True).cross_replies
    assert not chat(three, cross_replies=False).cross_replies
