"""The pure retrieval rules of lyrveil.memory.retrieval: BM25 normalization, recency, labels, weights, past intent,
and the facts that several chats hold (T-MEM-25, ADR 0079)."""

import math
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from lyrveil.memory.retrieval import (
    Candidate,
    RetrievalWeights,
    fts_parts,
    has_relative_date,
    is_past_intent,
    label,
    recency_part,
    render_line,
    score_all,
    settle_across_chats,
)
from lyrveil.memory.text import fingerprint

NOW = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)
BASE = Candidate(
    id="m",
    item_type="memory",
    kind="user_fact",
    content="Lavora allo Studio Rossi.",
    subject_key="user.employer",
    provenance="stated",
    durability="lasting",
    status="active",
    importance=3,
    confidence=0.95,
    locked=False,
    conflict_group_id=None,
    language="it",
    updated_at=NOW,
    bm25=None,
)


def test_bm25_is_normalized_within_each_item_type() -> None:
    candidates = [
        replace(BASE, id="a", bm25=1.0),
        replace(BASE, id="b", bm25=2.0),
        replace(BASE, id="c", bm25=3.0),
        replace(BASE, id="none"),
        replace(BASE, id="episode", item_type="episode", kind="episode", bm25=0.001),
    ]
    assert fts_parts(candidates) == {"a": 0.5, "b": 0.75, "c": 1.0, "none": 0.0, "episode": 1.0}


def test_recency_halves_every_half_life_with_a_floor_for_locked_and_important_memories() -> None:
    old = replace(BASE, updated_at=NOW - timedelta(days=60))
    assert recency_part(old, NOW, 30) == pytest.approx(0.25)
    assert recency_part(replace(old, locked=True), NOW, 30) == 0.5
    assert recency_part(replace(old, importance=5), NOW, 30) == 0.5
    assert recency_part(replace(BASE, updated_at=NOW + timedelta(days=1)), NOW, 30) == 1.0


def test_the_score_is_capped_at_one_and_weights_are_normalized() -> None:
    best = replace(BASE, importance=5, confidence=1.0, kind="boundary", bm25=1.0, locked=True)
    (scored,) = score_all(
        [best], topic_stems=frozenset({"rossi"}), now=NOW, previous_ids=frozenset({"m"}), weights=RetrievalWeights()
    )
    assert scored.score == 1.0
    doubled = RetrievalWeights(fts=0.8, importance=0.4, recency=0.3, topic=0.2, kind=0.2, confidence=0.1)
    plain = replace(BASE, bm25=1.0)
    one = score_all([plain], topic_stems=frozenset(), now=NOW, previous_ids=frozenset(), weights=RetrievalWeights())
    two = score_all([plain], topic_stems=frozenset(), now=NOW, previous_ids=frozenset(), weights=doubled)
    assert one[0].score == pytest.approx(two[0].score)
    assert one[0].score == pytest.approx(0.40 + 0.20 * 0.5 + 0.15 + 0.10 * 0.8 + 0.05 * 0.95)
    with pytest.raises(ValueError, match="retrieval weights"):
        RetrievalWeights(fts=0, importance=0, recency=0, topic=0, kind=0, confidence=0).normalized()
    with pytest.raises(ValueError, match="retrieval weights"):
        RetrievalWeights(fts=-1).normalized()
    assert math.isclose(sum(RetrievalWeights().normalized()), 1.0)


def test_labels_follow_the_prompt_rendering_table() -> None:
    assert label(BASE) == "[sicuro]"
    assert label(replace(BASE, provenance="user_confirmed")) == "[sicuro]"
    assert label(replace(BASE, provenance="inferred")) == "[incerto]"
    assert label(replace(BASE, status="uncertain", provenance="fictional")) == "[incerto]"
    assert label(replace(BASE, provenance="fictional")) == "[storia]"
    assert label(replace(BASE, durability="temporary")) == "[per ora]"
    assert label(replace(BASE, status="superseded")) == "[passato]"
    assert label(replace(BASE, item_type="episode", kind="episode")) == "[episodio]"


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Ha un colloquio domani.", True),
        ("LUNEDI parte per Genova.", True),
        ("Ha appena cambiato casa.", True),
        ("La settimana prossima torna sua sorella.", True),
        ("Lavora allo Studio Rossi.", False),
        ("Ama il mare d'inverno.", False),
    ],
)
def test_a_text_that_counts_from_the_day_it_was_said_is_recognized(content: str, expected: bool) -> None:
    """ADR 0078, over `prompts/it/relative_dates.txt`; a language without the list never matches."""
    assert has_relative_date(replace(BASE, content=content)) is expected
    assert not has_relative_date(replace(BASE, content=content, language="en"))


def test_a_line_shows_the_day_only_when_given_one() -> None:
    memory = replace(BASE, content="Ha un colloquio domani.")
    assert render_line(memory) == "- [sicuro] Ha un colloquio domani."
    assert render_line(memory, "sabato 7 novembre") == "- [sicuro] Ha un colloquio domani. (detto sabato 7 novembre)"


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Ti ricordi quando siamo andati al mare?", True),
        ("Prima lavoravo a Genova.", True),
        ("L'anno scorso abitavo a Roma.", True),
        ("UNA VOLTA ho visto un delfino.", True),
        ("Che bella giornata oggi.", False),
    ],
)
def test_past_intent_reads_the_italian_cues(message: str, expected: bool) -> None:
    assert is_past_intent(message, "it-IT") is expected


def test_a_language_without_cues_never_has_past_intent() -> None:
    assert not is_past_intent("Do you remember when we met?", "en")
    assert not is_past_intent("Ti ricordi quando?", None)


HERE = replace(BASE, id="here", conversation_id="here", fingerprint="one", value_text="Rossi", said_at=NOW)
THERE = replace(HERE, id="there", conversation_id="there")


def settled(*candidates: Candidate) -> list[str]:
    """The ids left for a reply in the chat `here`, the same whatever the order of the candidates."""
    left = [candidate.id for candidate in settle_across_chats(candidates, "here")]
    assert sorted(left) == sorted(candidate.id for candidate in settle_across_chats(candidates[::-1], "here"))
    return left


def test_the_candidates_of_one_chat_stay_as_they_are() -> None:
    candidates = [HERE, replace(HERE, id="second", bm25=2.0), replace(HERE, id="third", fingerprint="other")]
    assert settle_across_chats(candidates, "here") == candidates
    assert settle_across_chats([], "here") == []


def test_the_same_words_in_two_chats_leave_the_most_reliable_memory() -> None:
    """T-MEM-25, for a memory of no single-valued subject: the locked one, then a stated one, then the most certain,
    then this chat's."""
    here, there = replace(HERE, subject_key=None), replace(THERE, subject_key=None)
    assert settled(here, there) == ["here"]
    assert settled(here, replace(there, locked=True)) == ["there"]
    assert settled(replace(here, provenance="inferred", confidence=0.6), there) == ["there"]
    assert settled(replace(here, confidence=0.7), there) == ["there"]
    # A date changes nothing here, and other words are another memory.
    assert settled(replace(here, said_at=NOW - timedelta(days=90)), there) == ["here"]
    assert settled(here, replace(there, fingerprint="two")) == ["here", "there"]


def told(chat: str, content: str, days: int, **changes: Any) -> Candidate:
    """What the user said `days` ago in `chat`, about no single-valued subject, with its real fingerprint."""
    said = replace(HERE, id=chat, conversation_id=chat, content=content, fingerprint=fingerprint(content, "it"))
    return replace(said, subject_key=None, value_text=None, said_at=NOW - timedelta(days=days), **changes)


def test_a_sentence_and_its_negation_are_settled_by_what_was_said_last() -> None:
    """T-MEM-25: the fingerprint drops "non", so the two look like one fact, and the surer one must not hide what the
    user said later."""
    no = told("here", "Non mangia la carne.", 1, confidence=0.7)
    yes = told("there", "Mangia la carne.", 60)
    assert no.fingerprint == yes.fingerprint
    assert settled(no, yes) == ["here"]
    assert settled(no, replace(yes, said_at=NOW)) == ["there"]
    assert settled(no, replace(yes, affirmed_at=NOW)) == ["there"]
    assert settled(no, replace(yes, said_at=NOW, provenance="inferred")) == ["here"]
    # Two chats that deny it say the same, and the most certain stays.
    assert settled(no, told("there", "La carne non la mangia.", 60)) == ["there"]
    # What is denied counts, not only that something is.
    dogs = told("here", "Ama i cani ma non i gatti.", 1, confidence=0.7)
    assert settled(dogs, told("there", "Ama i gatti ma non i cani.", 60)) == ["here"]


def test_a_lock_elsewhere_never_hides_a_later_limit() -> None:
    """T-MEM-25: a locked memory and the opposite one said later are both left, and a limit said before gives way."""
    limit = told("here", "Non vuole parlare del suo ex.", 1, kind="boundary")
    locked = told("there", "Vuole parlare del suo ex.", 60, locked=True)
    assert settled(limit, locked) == ["here", "there"]
    assert settled(limit, replace(locked, said_at=NOW)) == ["there"]
    # The same limit, said and locked elsewhere, is still one fact.
    assert settled(limit, told("there", "Non vuole parlare del suo ex.", 60, locked=True)) == ["there"]


def test_the_value_affirmed_last_is_the_one_left() -> None:
    """T-MEM-25, for a subject that holds one value: the affirmation counts before the day it was first said, and the
    winner keeps the best match among those it replaces."""
    old = replace(HERE, bm25=3.0, said_at=NOW - timedelta(days=30))
    new = replace(THERE, fingerprint="two", value_text="Verdi", bm25=1.0)
    (left,) = settle_across_chats([old, new], "here")
    assert (left.id, left.bm25) == ("there", 3.0)
    assert settled(replace(old, affirmed_at=NOW + timedelta(hours=1)), new) == ["here"]
    assert settled(replace(old, said_at=None, updated_at=NOW - timedelta(days=30)), new) == ["there"]
    # The same value told again in a third chat keeps the date of that chat, whoever would win on the words alone.
    again = replace(old, id="again", conversation_id="third", provenance="stated", said_at=NOW + timedelta(days=1))
    assert settled(old, new, again) == ["again"]


def test_a_value_counts_by_what_supports_it_before_its_date() -> None:
    """T-MEM-25: a lock beats a later word, a stated value beats a later inference, and a story told in another chat
    is never taken for what the user said."""
    old = replace(HERE, said_at=NOW - timedelta(days=30))
    new = replace(THERE, fingerprint="two", value_text="Verdi")
    assert settled(replace(old, locked=True), new) == ["here"]
    assert settled(old, replace(new, provenance="inferred", confidence=0.6)) == ["here"]
    assert settled(old, replace(new, provenance="user_confirmed", confidence=1.0)) == ["there"]
    assert settled(old, replace(new, provenance="fictional")) == ["here"]
    # In the chat that tells it, the story holds.
    assert settled(replace(HERE, provenance="fictional"), replace(new, said_at=NOW - timedelta(days=30))) == ["here"]


def test_an_overruled_memory_never_wins_and_never_stays() -> None:
    """T-MEM-26: what the user refuted in another chat goes, also when it is locked or uncertain, and leaves its match
    to the value that takes its place."""
    refuted = replace(THERE, id="refuted", locked=True, bm25=3.0)
    chosen = replace(HERE, id="chosen", fingerprint="two", value_text="Verdi", provenance="user_confirmed")
    assert [left.id for left in settle_across_chats([refuted, chosen], "here")] == ["refuted"], "a lock beats a word"
    (left,) = settle_across_chats([refuted, chosen], "here", frozenset({"refuted"}))
    assert (left.id, left.bm25) == ("chosen", 3.0)
    for alone in (refuted, replace(refuted, subject_key=None), replace(refuted, status="uncertain")):
        for reader in ("here", "there"):
            assert settle_across_chats([alone], reader, frozenset({"refuted"})) == []


def test_a_doubt_and_a_sure_value_are_settled_by_what_was_said_last() -> None:
    """T-MEM-25: a doubt counts from the last thing said in it, so it hides the older sure value of another chat and a
    sure value said later hides the doubt, in both chats. It enters whole or not at all, and a lock comes first."""
    rome = replace(
        HERE,
        id="rome",
        subject_key="user.city",
        value_text="Roma",
        fingerprint="rome",
        status="uncertain",
        conflict_group_id="g",
        said_at=NOW - timedelta(days=10),
    )
    bari = replace(rome, id="bari", value_text="Bari", fingerprint="bari", said_at=NOW - timedelta(days=3))
    old = replace(
        THERE, subject_key="user.city", value_text="Torino", fingerprint="turin", said_at=NOW - timedelta(days=5)
    )
    new = replace(old, said_at=NOW)
    assert settled(rome, bari, old) == ["rome", "bari"]
    assert settled(rome, bari, new) == ["there"]
    assert settled(rome, bari, replace(old, locked=True)) == ["there"]
    # The other side of the doubt has no subject of its own, and follows it.
    moved = replace(bari, id="moved", subject_key=None, value_text=None)
    assert settled(rome, moved, old) == ["rome", "moved"]
    assert settled(rome, moved, new) == ["there"]
    # The same doubt seen from the chat of the sure value.
    theirs = [replace(candidate, conversation_id="there") for candidate in (rome, moved)]
    assert settled(*theirs, replace(old, id="here", conversation_id="here")) == ["rome", "moved"]
    assert settled(*theirs, replace(new, id="here", conversation_id="here")) == ["here"]


def test_the_same_words_in_doubt_and_sure_are_settled_by_what_was_said_last() -> None:
    """T-MEM-25, for a memory of no single-valued subject: a prompt never holds one sentence as certain and in doubt."""
    loves = replace(
        HERE,
        id="loves",
        subject_key=None,
        value_text=None,
        fingerprint="loves",
        status="uncertain",
        conflict_group_id="g",
        said_at=NOW - timedelta(days=10),
    )
    hates = replace(loves, id="hates", fingerprint="hates", said_at=NOW - timedelta(days=3))
    sure = replace(loves, id="there", conversation_id="there", status="active", conflict_group_id=None)
    assert settled(loves, hates, replace(sure, said_at=NOW - timedelta(days=5))) == ["loves", "hates"]
    assert settled(loves, hates, replace(sure, said_at=NOW)) == ["there"]


def test_a_doubt_that_leaves_never_takes_a_fact_with_it() -> None:
    """A memory in doubt that replaced another chat's stays when the rest of its doubt goes: it is all that is left of
    that fact."""
    job = replace(
        HERE,
        id="job",
        subject_key="user.job",
        value_text="cuoco",
        fingerprint="job",
        status="uncertain",
        conflict_group_id="g",
        said_at=NOW - timedelta(days=10),
    )
    employer = replace(job, id="employer", subject_key="user.employer", value_text="Rossi", fingerprint="employer")
    other_job = replace(THERE, subject_key="user.job", value_text="medico", fingerprint="doctor")
    old_employer = replace(
        THERE,
        id="old",
        conversation_id="third",
        value_text="Verdi",
        fingerprint="old",
        said_at=NOW - timedelta(days=60),
    )
    assert settled(job, employer, other_job) == ["there"]
    assert settled(job, employer, other_job, old_employer) == ["employer", "there"]


def test_only_values_in_use_are_compared() -> None:
    """Superseded, temporary and value-less memories, other subjects and episodes of another chat stay."""
    for other in (
        replace(THERE, status="superseded"),
        replace(THERE, fingerprint="two", durability="temporary"),
        replace(THERE, fingerprint="two", value_text=None),
        replace(THERE, fingerprint="two", subject_key="user.pet"),
        replace(THERE, item_type="episode", kind="episode", subject_key=None, fingerprint="", value_text=None),
    ):
        assert settled(HERE, other) == ["here", "there"], other
