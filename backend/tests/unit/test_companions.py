"""Tests of lyrveil/memory/companions.py: what a member of a group takes from the words of the others (T-GRP-06, guard 7
of docs/memory-engine.md)."""

from typing import Any

import pytest

from lyrveil.domain.memory_extraction import MAX_CONTENT_CHARS, ExtractedMemory
from lyrveil.domain.messages import Author, MessageStatus
from lyrveil.memory.companions import Reader, as_kept_by, concerns
from lyrveil.memory.window import WindowMessage

DARIO = Reader("d", {"d": "Dario", "c": "Chiara"}, "Sara")
IN_THREE = Reader("d", {"d": "Dario", "c": "Chiara", "t": "Tessa"}, "Sara")


def says(member: str | None, content: str, seq: int = 1) -> WindowMessage:
    """Returns a message of `member`, or of the user when it is None."""
    return WindowMessage(
        message_id=f"m{seq}",
        seq=seq,
        author=Author.USER if member is None else Author.CHARACTER,
        status=MessageStatus.COMPLETE,
        deleted=False,
        content=content,
        variant_id=f"v{seq}",
        content_hash=f"h{seq}",
        created_at="2026-11-07T10:00:00.000Z",
        character_id=member,
    )


def item(kind: str, content: str, **fields: Any) -> ExtractedMemory:
    raw: dict[str, Any] = {
        "relation": "new",
        "target_ref": None,
        "kind": kind,
        "content": content,
        "provenance": "stated",
        "durability": "lasting",
        "importance": 3,
        "confidence": "high",
        "source_seqs": [1],
    }
    return ExtractedMemory.model_validate({**raw, **fields})


def told(kept: ExtractedMemory | None) -> tuple[Any, ...]:
    """Returns the fields that make an item a fact of the story."""
    assert kept is not None
    return kept.kind, kept.provenance, kept.relation, kept.target_ref, kept.subject, kept.value


STORY = ("narrative_event", "fictional", "new", None, None, None)


def test_the_members_own_words_and_the_users_stay_as_they_are() -> None:
    own = item("character_fact", "Dario suona il violino.")
    assert as_kept_by(own, [says("d", "Suono il violino.")], DARIO) == own
    assert as_kept_by(own, [says("c", "Suoni?"), says("d", "Il violino.", 2)], DARIO) == own
    work = item("user_fact", "Lavora in un bar.", subject="user.job", value="bar")
    assert as_kept_by(work, [says(None, "Lavoro in un bar.")], DARIO) == work
    assert as_kept_by(work, [says("c", "Che fai?"), says(None, "Lavoro in un bar.", 2)], DARIO) == work
    promise = item("promise", "Dario porta il pane.")
    assert as_kept_by(promise, [says("d", "Porto il pane.")], DARIO) == promise


def test_what_another_member_tells_of_itself_is_a_fact_of_the_story_with_its_name() -> None:
    kept = as_kept_by(
        item("character_fact", "Suona il violino.", subject="character.hobby", value="violino"),
        [says("c", "Suono il violino.")],
        DARIO,
    )
    assert told(kept) == STORY
    assert kept is not None
    assert kept.content == "Chiara: Suona il violino."
    # The question that it answers does not make it the member's own.
    asked = [says(None, "Tu che fai?"), says("c", "Suono il violino.", 2)]
    assert told(as_kept_by(item("character_fact", "Chiara suona il violino."), asked, DARIO)) == STORY
    # What the user says of the other one.
    of_her = as_kept_by(item("character_fact", "Chiara è mancina."), [says(None, "Chiara, sei mancina!")], DARIO)
    assert told(of_her) == STORY
    assert of_her is not None
    assert of_her.content == "Chiara è mancina.", "the name is there already"


def test_the_words_of_another_member_are_not_a_fact_about_the_user() -> None:
    work = item(
        "user_fact", "Lavora in un bar.", relation="update", target_ref="E1", subject="user.employer", value="bar"
    )
    kept = as_kept_by(work, [says("c", "Stasera lavoro al bar.")], DARIO)
    assert told(kept) == STORY, "it touches no memory of the user"
    assert kept is not None
    assert kept.content == "Chiara: Lavora in un bar."
    # She names the user, so it is about the user, and guard 1 makes an inference of it.
    assert as_kept_by(work, [says("c", "Sara lavora al bar.")], DARIO) == work
    tastes = item("user_preference", "Sara ama il mare.")
    assert as_kept_by(tastes, [says("c", "Lei ama il mare.")], DARIO) == tastes


def test_a_change_asked_of_another_member_is_not_a_proposal_for_this_one() -> None:
    blue = item("identity_candidate", "Ha i capelli blu.", subject="character.appearance", value="blu")
    assert as_kept_by(blue, [says(None, "Chiara, da oggi hai i capelli blu.")], DARIO) is None
    assert as_kept_by(blue, [says(None, "Da oggi hai i capelli blu."), says("c", "Mi piace!", 2)], DARIO) is None
    assert as_kept_by(blue, [says("c", "Da oggi ho i capelli blu.")], DARIO) is None
    for asked in ("Dario, da oggi hai i capelli blu.", "Dario e Chiara, capelli blu!", "Da oggi avete i capelli blu."):
        assert as_kept_by(blue, [says(None, asked)], DARIO) == blue


@pytest.mark.parametrize("kind", ["promise", "open_thread", "narrative_event", "decision"])
def test_a_memory_that_names_nobody_gets_the_name_of_who_said_it(kind: str) -> None:
    bread = item(kind, "Porta il pane domenica.")
    kept = as_kept_by(bread, [says("c", "Domenica porto il pane.")], DARIO)
    assert kept is not None
    assert (kept.kind, kept.content) == (kind, "Chiara: Porta il pane domenica.")
    named = item(kind, "Chiara porta il pane a Sara.")
    assert as_kept_by(named, [says("c", "Domenica porto il pane.")], DARIO) == named
    # With two of them nothing tells which one it is about.
    both = [says("c", "Porto il pane."), says("t", "Anch'io.", 2)]
    assert as_kept_by(bread, both, IN_THREE) is None
    assert as_kept_by(named, both, IN_THREE) == named


def test_the_name_keeps_the_text_within_its_limit() -> None:
    kept = as_kept_by(item("promise", "x" * MAX_CONTENT_CHARS), [says("c", "Promesso.")], DARIO)
    assert kept is not None
    assert kept.content.startswith("Chiara: xxx")
    assert len(kept.content) == MAX_CONTENT_CHARS


def test_a_relationship_rests_on_a_word_of_the_two() -> None:
    assert concerns([says(None, "Mi fido di voi.")], DARIO)
    assert concerns([says("c", "Che bello."), says("d", "Ti ringrazio.", 2)], DARIO)
    assert not concerns([says("c", "Mi fido di te."), says("c", "Davvero.", 2)], DARIO)
