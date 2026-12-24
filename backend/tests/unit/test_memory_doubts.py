"""The doubts the user settles in the Memory Studio, without a database (lyrveil.memory.doubts; T-MEM-26): which
memories in use contradict each other, how they are gathered, and which subjects two kept memories cannot share."""

from dataclasses import replace
from typing import Any

from lyrveil.memory.doubts import DoubtMemory, contradict, find_doubts, subjects_to_clear

_MEMORY = DoubtMemory(
    id="a",
    conversation_id="chat",
    subject_key="user.employer",
    value_text="Studio Rossi",
    durability="lasting",
    status="uncertain",
    conflict_group_id=None,
    language="it",
)


def made(memory_id: str, **changes: Any) -> DoubtMemory:
    return replace(_MEMORY, id=memory_id, **changes)


def gathered(*memories: DoubtMemory) -> list[list[str]]:
    return [[memory.id for memory in doubt] for doubt in find_doubts(memories)]


def test_the_members_of_a_conflict_group_are_one_doubt() -> None:
    """The stated memory an inference contradicts stays active, and is still part of the doubt."""
    stated = made("stated", status="active", subject_key=None, conflict_group_id="g1")
    guess = made("guess", subject_key="user.status", conflict_group_id="g1")
    other = made("other", subject_key=None, conflict_group_id="g2")
    assert gathered(stated, other, guess) == [["stated", "guess"], ["other"]]


def test_a_subject_with_one_value_at_a_time_ties_the_memories_no_group_does() -> None:
    first = made("first", conflict_group_id="g1")
    second = made("second", value_text="Studio Bianchi", conflict_group_id="g1")
    later = made("later", value_text="Verdi & Co", status="active")
    assert gathered(first, second, later) == [["first", "second", "later"]]
    assert not contradict(first, made("same", value_text="studio rossi", status="active")), "the same value"
    assert not contradict(first, replace(later, value_text=None))
    assert not contradict(first, replace(later, subject_key="user.job"))
    assert not contradict(first, replace(later, durability="temporary")), "a temporary fact sits beside a lasting one"


def test_the_other_values_of_a_subject_that_holds_many_are_never_in_the_doubt() -> None:
    """A memory that a locked one of another subject left uncertain is alone: jazz and the sea contradict no sushi, and
    the user who keeps the sushi must not refute them."""
    jazz = made("jazz", subject_key="user.likes", value_text="jazz", status="active")
    sea = made("sea", subject_key="user.likes", value_text="mare", status="active")
    sushi = made("sushi", subject_key="user.likes", value_text="sushi")
    assert gathered(jazz, sea, sushi) == [["sushi"]]


def test_memories_of_two_chats_never_share_a_doubt() -> None:
    here = made("here")
    there = made("there", value_text="Studio Bianchi", conversation_id="other")
    assert gathered(here, there) == [["here"], ["there"]]
    shared = [replace(memory, conversation_id=None) for memory in (here, there)]
    assert gathered(*shared) == [["here"], ["there"]]


def test_a_doubt_holds_an_uncertain_memory_and_is_gathered_through_others() -> None:
    settled = [
        made("one", status="active", conflict_group_id="g1"),
        made("two", status="active", conflict_group_id="g1"),
    ]
    assert gathered(*settled) == []
    chain = [
        made("a", subject_key="user.city", value_text="Roma", conflict_group_id="g1"),
        made("b", subject_key=None, conflict_group_id="g2"),
        made("c", subject_key="user.city", value_text="Milano", conflict_group_id="g2"),
        made("d", subject_key=None, conflict_group_id="g1"),
    ]
    assert gathered(*chain) == [["a", "b", "c", "d"]]
    assert gathered() == []


def test_kept_memories_cannot_share_a_subject_unless_it_holds_one_value_and_they_agree() -> None:
    rossi, bianchi = made("rossi"), made("bianchi", value_text="Studio Bianchi")
    assert subjects_to_clear([rossi, bianchi]) == {"user.employer"}
    assert subjects_to_clear([rossi, replace(bianchi, value_text=None)]) == {"user.employer"}
    assert subjects_to_clear([rossi, replace(bianchi, value_text="studio rossi")]) == frozenset()
    assert subjects_to_clear([rossi, replace(bianchi, subject_key="user.job")]) == frozenset()
    assert subjects_to_clear([replace(rossi, subject_key=None), replace(bianchi, subject_key=None)]) == frozenset()

    home, parents = (made(name, subject_key="user.pet", value_text="Briciola") for name in ("home", "parents"))
    assert subjects_to_clear([home, parents]) == {"user.pet"}, "two facts of one cat, and a prompt would take one"
    assert subjects_to_clear([home]) == frozenset()
