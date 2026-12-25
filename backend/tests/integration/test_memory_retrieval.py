"""T-MEM-05, T-MEM-15, T-MEM-22, T-MEM-24, T-MEM-25, T-CON-01, T-CON-02 and T-PSN-07: FtsMemoryRetriever on a
migrated database.

Checks the ranking and its score parts, the token budget, the maximum of items and the caps per kind, the subject and
conflict-group rules, the statuses each query may see, what a doubt the user settled leaves in the prompt (T-MEM-26),
the episodes, the isolation of characters and conversations with shared memory only on opt-in, the pool of the chats
that share theirs and the facts that several of them hold (ADR 0079), what the user asks to remember after a choice in
another chat (T-MEM-34), the profile of the user and what it takes away from the recalled memories (T-MEM-31, ADR 0097),
the user's own words under a memory (T-MEM-32, ADR 0098), the use counters, and recall at 8 on the synthetic set of
`tests/fixtures/memory_retrieval/evaluation.json`.
"""

import json
import math
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import Connection, Engine, text

from integration.chats import add_second_member
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.personas import ChatPersona
from lyrveil.jobs.scheduler import read, write
from lyrveil.memory.profile import ProfileFact
from lyrveil.memory.retrieval import MAX_EPISODES, MAX_PER_KIND, estimate_tokens, is_past_intent
from lyrveil.memory.text import fingerprint
from lyrveil.persistence.memory_index import index_episode, index_memory
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.memory_retriever import RetrievalQuery, RetrievalResult
from lyrveil.services.memories import MemoryEdit, MemoryService
from lyrveil.services.memory_retrieval import FtsMemoryRetriever, user_profile
from lyrveil.services.memory_studio import MemoryStudioService

NOW = datetime(2026, 11, 7, 10, 0, tzinfo=UTC)
EVALUATION = Path(__file__).resolve().parents[1] / "fixtures" / "memory_retrieval" / "evaluation.json"
RECALL_TARGET = 0.8


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


def add_character(connection: Connection) -> str:
    character_id = new_id()
    connection.execute(
        text(
            "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES (:id, 'Alba', 30, :now, :now)"
        ),
        {"id": character_id, "now": to_utc_text(NOW)},
    )
    return character_id


def add_persona(connection: Connection, name: str) -> str:
    persona_id = new_id()
    connection.execute(
        text(
            "INSERT INTO user_personas (id, name, grammatical_gender, is_default, status, created_at, updated_at) "
            "VALUES (:id, :name, 'non_indicato', 0, 'active', :now, :now)"
        ),
        {"id": persona_id, "name": name, "now": to_utc_text(NOW)},
    )
    return persona_id


def add_chat(
    connection: Connection, character_id: str, *, shares_memory: bool = False, persona_id: str | None = None
) -> str:
    conversation_id = new_id()
    connection.execute(
        text(
            "INSERT INTO conversations (id, character_id, title, language, shares_memory, persona_id, created_at, "
            "updated_at) VALUES (:id, :character_id, 'Chat', 'it', :shares, :persona, :now, :now)"
        ),
        {
            "id": conversation_id,
            "character_id": character_id,
            "shares": int(shares_memory),
            "persona": persona_id,
            "now": to_utc_text(NOW),
        },
    )
    return conversation_id


def add_memory(
    connection: Connection,
    character_id: str,
    conversation_id: str | None,
    content: str,
    *,
    kind: str = "user_fact",
    subject: str | None = None,
    value: str | None = None,
    status: str = "active",
    importance: int = 3,
    provenance: str = "stated",
    durability: str = "lasting",
    expires_at: datetime | None = None,
    locked: bool = False,
    conflict_group_id: str | None = None,
    updated_at: datetime = NOW,
    said_at: datetime | None = None,
    persona_id: str | None = None,
) -> str:
    """Inserts and indexes a memory (shared when `conversation_id` is None, then with `persona_id`) and returns its
    id. `said_at` is its `valid_from`."""
    memory_id = new_id()
    connection.execute(
        text(
            "INSERT INTO memories (id, character_id, scope, conversation_id, kind, content, subject_key, value_text, "
            "provenance, durability, status, importance, confidence, locked, valid_from, expires_at, "
            "conflict_group_id, fingerprint, language, persona_id, created_at, updated_at) VALUES (:id, "
            ":character_id, :scope, :conversation_id, :kind, :content, :subject, :value, :provenance, :durability, "
            ":status, :importance, :confidence, :locked, :said, :expires_at, :group, :fingerprint, 'it', :persona, "
            ":updated, :updated)"
        ),
        {
            "persona": persona_id,
            "id": memory_id,
            "character_id": character_id,
            "scope": "shared" if conversation_id is None else "conversation",
            "conversation_id": conversation_id,
            "kind": kind,
            "content": content,
            "subject": subject,
            "value": value,
            "said": None if said_at is None else to_utc_text(said_at),
            "provenance": provenance,
            "durability": durability,
            "status": status,
            "importance": importance,
            "confidence": 0.6 if provenance == "inferred" else 0.95,
            "locked": int(locked),
            "expires_at": None if expires_at is None else to_utc_text(expires_at),
            "group": conflict_group_id,
            "fingerprint": fingerprint(content, "it"),
            "updated": to_utc_text(updated_at),
        },
    )
    index_memory(connection, memory_id, content, subject, "it")
    return memory_id


def add_episode(
    connection: Connection,
    character_id: str,
    conversation_id: str,
    title: str,
    description: str,
    *,
    importance: int = 3,
    updated_at: datetime = NOW,
) -> str:
    episode_id = new_id()
    connection.execute(
        text(
            "INSERT INTO episodic_memories (id, character_id, conversation_id, title, description, occurred_at, "
            "importance, fingerprint, created_at, updated_at) VALUES (:id, :character_id, :conversation_id, :title, "
            ":description, :updated, :importance, :fingerprint, :updated, :updated)"
        ),
        {
            "id": episode_id,
            "character_id": character_id,
            "conversation_id": conversation_id,
            "title": title,
            "description": description,
            "importance": importance,
            "fingerprint": fingerprint(f"{title} {description}", "it"),
            "updated": to_utc_text(updated_at),
        },
    )
    index_episode(connection, episode_id, title, description, "it")
    return episode_id


def add_source(
    connection: Connection, conversation_id: str, memory_id: str, seq: int, at: datetime, author: str = "user"
) -> None:
    """Stores a message that `author` wrote at `at` as one more source of the memory, as a repetition does."""
    params = {
        "message": new_id(),
        "variant": new_id(),
        "conversation": conversation_id,
        "memory": memory_id,
        "seq": seq,
        "author": author,
        "at": to_utc_text(at),
    }
    for sql in (
        "INSERT INTO messages (id, conversation_id, seq, author, status, created_at) "
        "VALUES (:message, :conversation, :seq, :author, 'complete', :at)",
        "INSERT INTO message_variants (id, message_id, variant_no, content_hash, source, status, created_at) "
        "VALUES (:variant, :message, 1, 'h', 'user', 'complete', :at)",
        "INSERT INTO memory_sources (memory_id, message_id, variant_id, content_hash) "
        "VALUES (:memory, :message, :variant, 'h')",
    ):
        connection.execute(text(sql), params)


def add_words(connection: Connection, conversation_id: str, seq: int, at: datetime, words: str, *cited_by: str) -> str:
    """Stores a message that the user wrote at `at` as a source of each memory of `cited_by`, and returns its id."""
    message_id, variant_id = new_id(), new_id()
    params = {
        "message": message_id,
        "variant": variant_id,
        "conversation": conversation_id,
        "seq": seq,
        "content": words,
        "hash": f"hash of message {seq}",
        "at": to_utc_text(at),
    }
    connection.execute(
        text(
            "INSERT INTO messages (id, conversation_id, seq, author, status, content, active_variant_id, created_at) "
            "VALUES (:message, :conversation, :seq, 'user', 'complete', :content, :variant, :at)"
        ),
        params,
    )
    connection.execute(
        text(
            "INSERT INTO message_variants (id, message_id, variant_no, content, content_hash, source, status, "
            "created_at) VALUES (:variant, :message, 1, :content, :hash, 'user', 'complete', :at)"
        ),
        params,
    )
    for memory_id in cited_by:
        connection.execute(
            text(
                "INSERT INTO memory_sources (memory_id, message_id, variant_id, content_hash) "
                "VALUES (:memory, :message, :variant, :hash)"
            ),
            {**params, "memory": memory_id},
        )
    return message_id


def set_chat(connection: Connection, conversation_id: str, **columns: Any) -> None:
    assignments = ", ".join(f"{name} = :{name}" for name in columns)
    connection.execute(
        text(f"UPDATE conversations SET {assignments} WHERE id = :id"), {**columns, "id": conversation_id}
    )


def query(character_id: str, conversation_id: str, words: str, **overrides: Any) -> RetrievalQuery:
    fields: dict[str, Any] = {
        "character_id": character_id,
        "conversation_id": conversation_id,
        "text": words,
        "topic": None,
        "language": "it",
        "token_budget": 900,
        "now": NOW,
        "include_shared": False,
        "past_intent": False,
        "previous_ids": frozenset(),
        **overrides,
    }
    return RetrievalQuery(**fields)


def ids(result: RetrievalResult) -> list[str]:
    return [item.id for item in result.items]


def flat_cost(line: str) -> int:
    return 10


def test_ranking_follows_the_weighted_score_and_keeps_its_parts(migrated: Engine) -> None:
    """T-MEM-05, ranking: a closer, more important and more recent match comes first, a standing memory joins without
    a match, and an unrelated memory is no candidate."""

    def seed(connection: Connection) -> tuple[str, str, list[str]]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        made = [
            add_memory(connection, character, chat, "Lavora come infermiera all'ospedale San Carlo.", importance=4),
            add_memory(
                connection,
                character,
                chat,
                "Ha visitato l'ospedale da bambina.",
                importance=1,
                updated_at=NOW - timedelta(days=200),
            ),
            add_memory(connection, character, chat, "Si chiama Giulia.", locked=True),
            add_memory(connection, character, chat, "Ama il mare d'inverno."),
        ]
        return character, chat, made

    character, chat, (nurse, visit, name, sea) = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    result = retriever.retrieve_relevant_memories(query(character, chat, "Oggi in ospedale, che fatica"))
    assert ids(result) == [nurse, visit, name]
    assert sea not in ids(result)
    assert result.candidate_count == 3
    first, second, third = result.items
    assert first.score > second.score > third.score
    # Two matches: the shorter text has the higher BM25, so the parts are 0.5 and 1.0; the standing one has none.
    assert (first.parts.fts, second.parts.fts, third.parts.fts) == (0.5, 1.0, 0.0)
    assert second.parts.recency == pytest.approx(math.exp(-math.log(2) * 200 / 30))
    assert third.parts.recency == 1.0
    assert third.parts.locked_bonus == 0.10
    for item in result.items:
        parts = item.parts
        weighted = 0.40 * parts.fts + 0.20 * parts.importance + 0.15 * parts.recency
        weighted += 0.10 * parts.topic + 0.10 * parts.kind + 0.05 * parts.confidence
        expected = weighted * parts.status_factor + parts.locked_bonus + parts.previous_bonus
        assert item.score == pytest.approx(min(1.0, expected))
    assert first.label == "[sicuro]"
    assert first.line == "- [sicuro] Lavora come infermiera all'ospedale San Carlo."
    assert result.token_cost == sum(item.token_cost for item in result.items)


def test_the_topic_and_the_previous_selection_raise_the_score(migrated: Engine) -> None:
    """T-MEM-05, ranking: of two equal matches, the one that shares the topic, then the one used for the previous
    reply, comes first; the bonus for the previous reply is exactly 0.05."""

    def seed(connection: Connection) -> tuple[str, str, str, str]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        sicily = add_memory(connection, character, chat, "Ama il mare di Sicilia.")
        sardinia = add_memory(connection, character, chat, "Ama il mare di Sardegna.")
        return character, chat, sicily, sardinia

    character, chat, sicily, sardinia = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    plain = retriever.retrieve_relevant_memories(query(character, chat, "il mare"))
    assert plain.items[0].score == plain.items[1].score
    by_topic = retriever.retrieve_relevant_memories(query(character, chat, "il mare", topic="vacanze in Sardegna"))
    assert ids(by_topic)[0] == sardinia
    assert by_topic.items[0].parts.topic == pytest.approx(0.5)
    again = retriever.retrieve_relevant_memories(query(character, chat, "il mare", previous_ids=frozenset({sicily})))
    assert ids(again) == [sicily, sardinia]
    assert again.items[0].score - again.items[1].score == pytest.approx(0.05)


def test_the_token_budget_the_maximum_and_the_caps_per_kind_bound_the_selection(migrated: Engine) -> None:
    """T-MEM-05, budget and maximum: items enter while their cost fits; never more than `max_items`, six of one kind
    or three episodes."""

    def seed(connection: Connection) -> tuple[str, str]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        for number in range(10):
            add_memory(connection, character, chat, f"Il gatto numero {number} dorme sul divano.")
        for number in range(3):
            add_memory(connection, character, chat, f"Il gatto {number} ama la pioggia.", kind="user_preference")
        for number in range(5):
            add_episode(connection, character, chat, f"Il gatto in fuga {number}", f"È scappato {number} volte.")
        return character, chat

    character, chat = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated, token_cost=flat_cost)
    wide = retriever.retrieve_relevant_memories(query(character, chat, "gatto", token_budget=10_000))
    kinds = [item.kind for item in wide.items]
    assert kinds.count("user_fact") == MAX_PER_KIND
    assert kinds.count("user_preference") == 3
    assert kinds.count("episode") == MAX_EPISODES
    assert len(wide.items) == 12
    assert wide.candidate_count == 18
    assert [item.score for item in wide.items] == sorted((item.score for item in wide.items), reverse=True)

    tight = retriever.retrieve_relevant_memories(query(character, chat, "gatto", token_budget=35))
    assert len(tight.items) == 3
    assert tight.token_cost == 30
    assert ids(tight) == ids(wide)[:3]
    assert len(retriever.retrieve_relevant_memories(query(character, chat, "gatto", max_items=4)).items) == 4
    assert retriever.retrieve_relevant_memories(query(character, chat, "gatto", token_budget=0)).items == ()
    # The default cost prices each rendered line from its length.
    estimating = FtsMemoryRetriever(migrated)
    estimated = estimating.retrieve_relevant_memories(query(character, chat, "gatto", token_budget=40))
    assert 0 < estimated.token_cost <= 40
    assert all(item.token_cost == -(-len(item.line) // 3) + 1 for item in estimated.items)


def test_one_memory_per_subject_and_a_conflict_group_stays_whole(migrated: Engine) -> None:
    """T-MEM-05, selection: the best memory of a subject wins; both sides of a conflict enter together, labeled
    uncertain, even when the query reaches one of them, or neither enters."""

    def seed(connection: Connection) -> tuple[str, str, list[str]]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        group = new_id()
        made = [
            add_memory(
                connection,
                character,
                chat,
                "Il suo gatto si chiama Briciola.",
                subject="user.pet",
                importance=4,
            ),
            add_memory(
                connection,
                character,
                chat,
                "Il suo gatto è nero.",
                subject="user.pet",
                importance=2,
                updated_at=NOW - timedelta(days=300),
            ),
            add_memory(
                connection,
                character,
                chat,
                "Vive a Roma.",
                subject="user.city",
                status="uncertain",
                conflict_group_id=group,
            ),
            add_memory(
                connection,
                character,
                chat,
                "Vive a Milano.",
                subject="user.city",
                status="uncertain",
                conflict_group_id=group,
            ),
        ]
        return character, chat, made

    character, chat, (briciola, black, rome, milan) = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated, token_cost=flat_cost)
    pets = retriever.retrieve_relevant_memories(query(character, chat, "il gatto"))
    assert ids(pets) == [briciola]
    assert black not in ids(pets)

    cities = retriever.retrieve_relevant_memories(query(character, chat, "Roma"))
    assert ids(cities)[0] == rome
    assert set(ids(cities)[:2]) == {rome, milan}
    assert [item.label for item in cities.items[:2]] == ["[incerto]", "[incerto]"]
    assert cities.items[1].parts.fts == 0.0

    # The group costs 20, so it does not fit a budget of 15, and neither side is shown alone.
    small = retriever.retrieve_relevant_memories(query(character, chat, "Roma gatto", token_budget=15))
    assert ids(small) == [briciola]


@pytest.mark.parametrize("both_true", [False, True])
def test_a_settled_doubt_reaches_the_prompt_as_certain(migrated: Engine, both_true: bool) -> None:
    """T-MEM-26: the kept memory is no longer labeled uncertain and the refuted one is never selected; when the user
    keeps both, both are selected although they had one subject."""

    def seed(connection: Connection) -> tuple[str, str, str, str]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        group = new_id()
        rome, milan = (
            add_memory(
                connection,
                character,
                chat,
                content,
                subject="user.city",
                status="uncertain",
                conflict_group_id=group,
            )
            for content in ("Vive a Roma.", "Vive a Milano.")
        )
        return character, chat, rome, milan

    character, chat, rome, milan = write(migrated, seed)
    keep, refute = ([rome, milan], []) if both_true else ([rome], [milan])
    MemoryStudioService(migrated).resolve(rome, keep, refute)

    found = FtsMemoryRetriever(migrated, token_cost=flat_cost).retrieve_relevant_memories(
        query(character, chat, "vive a Roma o a Milano")
    )

    assert set(ids(found)) == set(keep)
    assert {item.label for item in found.items} == {"[sicuro]"}


def test_two_true_facts_about_one_pet_both_reach_the_prompt(migrated: Engine) -> None:
    """T-MEM-26: memories with the same subject and the same value can still say two things. The prompt held both while
    they were in doubt, so it holds both once the user says that they are true."""

    def seed(connection: Connection) -> tuple[str, str, list[str]]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        group = new_id()
        made = [
            add_memory(
                connection,
                character,
                chat,
                content,
                subject="user.pet",
                value="Briciola",
                status="uncertain",
                conflict_group_id=group,
            )
            for content in ("Briciola vive con lei.", "Briciola vive dai suoi genitori.")
        ]
        return character, chat, made

    character, chat, made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated, token_cost=flat_cost)

    def labels() -> dict[str, str]:
        found = retriever.retrieve_relevant_memories(query(character, chat, "Dove vive Briciola?"))
        return {item.id: item.label for item in found.items}

    assert labels() == dict.fromkeys(made, "[incerto]")
    MemoryStudioService(migrated).resolve(made[0], keep=made, refute=[])
    assert labels() == dict.fromkeys(made, "[sicuro]")


def test_statuses_expiry_and_identity_candidates_are_filtered_before_ranking(migrated: Engine) -> None:
    """T-MEM-05, candidates: only active and uncertain memories in use are seen; superseded ones join under past
    intent, labeled `[passato]`, beside the current fact of their subject. A proposal for the card is never one, and
    neither is one the user applied, which is superseded too (T-CON-12)."""

    def seed(connection: Connection) -> tuple[str, str, dict[str, str]]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        made = {
            "current": add_memory(connection, character, chat, "Lavora da Verdi & Co.", subject="user.employer"),
            "past": add_memory(
                connection, character, chat, "Lavorava allo Studio Rossi.", subject="user.employer", status="superseded"
            ),
            "temporary": add_memory(
                connection,
                character,
                chat,
                "Questa settimana lavora da casa.",
                durability="temporary",
                expires_at=NOW + timedelta(days=2),
            ),
            "inferred": add_memory(connection, character, chat, "Forse lavora troppo.", provenance="inferred"),
            "story": add_memory(
                connection,
                character,
                chat,
                "Avete trovato un lavoro da pirati.",
                kind="narrative_event",
                provenance="fictional",
            ),
            "elapsed": add_memory(
                connection,
                character,
                chat,
                "Oggi lavora fino a tardi.",
                durability="temporary",
                expires_at=NOW - timedelta(minutes=1),
            ),
            "contradicted": add_memory(connection, character, chat, "Lavora in banca.", status="contradicted"),
            "invalidated": add_memory(connection, character, chat, "Lavora al porto.", status="invalidated"),
            "expired": add_memory(connection, character, chat, "Lavora di notte.", status="expired"),
            "candidate": add_memory(
                connection, character, chat, "Lavora come pittore.", kind="identity_candidate", importance=5
            ),
            "applied": add_memory(
                connection, character, chat, "Lavora in un faro.", kind="identity_candidate", status="superseded"
            ),
        }
        return character, chat, made

    character, chat, made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    now_result = retriever.retrieve_relevant_memories(query(character, chat, "il lavoro"))
    labels = {item.id: item.label for item in now_result.items}
    assert labels == {
        made["current"]: "[sicuro]",
        made["temporary"]: "[per ora]",
        made["inferred"]: "[incerto]",
        made["story"]: "[storia]",
    }

    past_text = "Ti ricordi quando lavoravo?"
    assert is_past_intent(past_text, "it")
    past_result = retriever.retrieve_relevant_memories(query(character, chat, past_text, past_intent=True))
    past_labels = {item.id: item.label for item in past_result.items}
    assert past_labels[made["past"]] == "[passato]"
    assert past_labels[made["current"]] == "[sicuro]"
    past_item = next(item for item in past_result.items if item.id == made["past"])
    assert past_item.parts.status_factor == 0.7
    for hidden in ("elapsed", "contradicted", "invalidated", "expired", "candidate", "applied"):
        assert made[hidden] not in past_labels, hidden


def test_episodes_are_labeled_and_text_without_words_finds_standing_memories(migrated: Engine) -> None:
    """T-MEM-05: an episode shows its title and description; a query with only stop words or FTS syntax is
    harmless and leaves the standing memories."""

    def seed(connection: Connection) -> tuple[str, str, str, str]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        episode = add_episode(
            connection, character, chat, "La notte al faro", "Siete rimasti svegli a parlare del suo trasloco."
        )
        boundary = add_memory(connection, character, chat, "Non vuole parlare del suo ex.", kind="boundary")
        return character, chat, episode, boundary

    character, chat, episode, boundary = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    result = retriever.retrieve_relevant_memories(query(character, chat, "Ti ricordi il faro?"))
    item = next(item for item in result.items if item.id == episode)
    assert item.item_type == "episode"
    assert item.line == "- [episodio] La notte al faro: Siete rimasti svegli a parlare del suo trasloco."
    assert boundary in ids(result)
    for words in ("", "il la di", 'faro" OR NOT *', "content_stem:faro"):
        found = retriever.retrieve_relevant_memories(query(character, chat, words))
        assert boundary in ids(found), words
    assert ids(retriever.retrieve_relevant_memories(query(character, chat, "il la di"))) == [boundary]


def test_a_memory_that_counts_from_the_day_it_was_said_shows_it_in_the_query_zone(migrated: Engine) -> None:
    """ADR 0078: only the texts with a relative date show a day, the one of their newest source message in the zone of
    the query; without a zone, as while real time is off, none does. A memory of unknown origin stays undated."""
    said = NOW - timedelta(days=21)

    def seed(connection: Connection) -> tuple[str, str]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        interview = add_memory(connection, character, chat, "Ha un colloquio domani.", locked=True)
        work = add_memory(connection, character, chat, "Lavora in un colorificio.", locked=True)
        connection.execute(
            text("UPDATE memories SET valid_from = :said WHERE id IN (:interview, :work)"),
            {"said": to_utc_text(said), "interview": interview, "work": work},
        )
        add_memory(connection, character, chat, "Parte per Genova sabato.", locked=True)
        add_episode(connection, character, chat, "Il faro", "Ieri siete saliti sul faro.", updated_at=said)
        return character, chat

    character, chat = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    plain = retriever.retrieve_relevant_memories(query(character, chat, "Andiamo al faro?"))
    dated = retriever.retrieve_relevant_memories(
        query(character, chat, "Andiamo al faro?", zone=ZoneInfo("Europe/Rome"))
    )
    assert {item.line for item in plain.items} == {
        "- [sicuro] Ha un colloquio domani.",
        "- [sicuro] Lavora in un colorificio.",
        "- [sicuro] Parte per Genova sabato.",
        "- [episodio] Il faro: Ieri siete saliti sul faro.",
    }
    assert {item.line for item in dated.items} == {
        "- [sicuro] Ha un colloquio domani. (detto sabato 17 ottobre)",
        "- [sicuro] Lavora in un colorificio.",
        "- [sicuro] Parte per Genova sabato.",
        "- [episodio] Il faro: Ieri siete saliti sul faro. (detto sabato 17 ottobre)",
    }


def test_conversations_are_isolated_and_shared_memory_needs_the_opt_in(migrated: Engine) -> None:
    """T-MEM-15 and T-CON-02: two chats of one character never see each other's memories, standing or matched; the
    shared scope is read only when the query asks for it and the conversation has `shares_memory = 1`."""

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        made = {
            "character": character,
            "first": add_chat(connection, character),
            "second": add_chat(connection, character),
            "sharing": add_chat(connection, character, shares_memory=True),
        }
        made["own"] = add_memory(connection, character, made["first"], "Ha un cane di nome Fido.")
        made["standing"] = add_memory(connection, character, made["first"], "Odia le sorprese.", importance=5)
        made["shared"] = add_memory(connection, character, None, "Il cane Fido ha dieci anni.")
        return made

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def found(chat: str, *, include_shared: bool) -> list[str]:
        result = retriever.retrieve_relevant_memories(
            query(made["character"], made[chat], "Come sta Fido? Una sorpresa!", include_shared=include_shared)
        )
        return ids(result)

    assert set(found("first", include_shared=False)) == {made["own"], made["standing"]}
    assert found("second", include_shared=False) == []
    # The query's flag alone is not enough: the second chat has not opted in.
    assert found("second", include_shared=True) == []
    assert found("sharing", include_shared=False) == []
    assert found("sharing", include_shared=True) == [made["shared"]]


def test_shared_memories_are_read_by_persona(migrated: Engine) -> None:
    """T-PSN-05: with `shares_memory`, a conversation reads the shared memories of its own persona, never another's."""

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        marco, anna = add_persona(connection, "Marco"), add_persona(connection, "Anna")
        return {
            "character": character,
            "marco_chat": add_chat(connection, character, shares_memory=True, persona_id=marco),
            "anna_chat": add_chat(connection, character, shares_memory=True, persona_id=anna),
            "marco_memory": add_memory(connection, character, None, "Il cane Fido ha dieci anni.", persona_id=marco),
            "anna_memory": add_memory(connection, character, None, "Il cane Fido ama il mare.", persona_id=anna),
        }

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    for chat, memory in (("marco_chat", "marco_memory"), ("anna_chat", "anna_memory")):
        result = retriever.retrieve_relevant_memories(
            query(made["character"], made[chat], "Come sta Fido?", include_shared=True)
        )
        assert ids(result) == [made[memory]]


def test_a_fact_told_to_one_character_never_reaches_another(migrated: Engine) -> None:
    """T-CON-01: character B's retrieval finds nothing of character A, even with A's conversation id, A's shared
    scope, a standing memory and the exact words."""

    def seed(connection: Connection) -> dict[str, str]:
        first, second = add_character(connection), add_character(connection)
        made = {
            "a": first,
            "b": second,
            "a_chat": add_chat(connection, first, shares_memory=True),
            "b_chat": add_chat(connection, second, shares_memory=True),
        }
        add_memory(connection, first, made["a_chat"], "Si è trasferita a Lisbona.", importance=5, locked=True)
        add_memory(connection, first, None, "Ama Lisbona e il fado.")
        add_episode(connection, first, made["a_chat"], "Lisbona", "Il primo giorno a Lisbona.")
        return made

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    words = "Lisbona fado trasferita"
    for conversation in ("b_chat", "a_chat"):
        result = retriever.retrieve_relevant_memories(
            query(made["b"], made[conversation], words, include_shared=True, past_intent=True)
        )
        assert result.items == ()
        assert result.candidate_count == 0
    own = retriever.retrieve_relevant_memories(query(made["a"], made["a_chat"], words, include_shared=True))
    assert len(own.items) == 3


def test_chats_that_share_their_memories_read_each_others(migrated: Engine) -> None:
    """T-MEM-24 and ADR 0079: two chats that both share read each other's memories, standing ones and episodes, each
    with the chat it comes from. One chat that shares alone reads nothing and gives nothing, an archived chat stays in
    the pool, and a deleted one or one that stops sharing leaves it at once."""

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        made = {
            "character": character,
            "first": add_chat(connection, character, shares_memory=True),
            "second": add_chat(connection, character, shares_memory=True),
            "private": add_chat(connection, character),
        }
        made["dog"] = add_memory(connection, character, made["first"], "Ha un cane di nome Fido.")
        made["rule"] = add_memory(connection, character, made["first"], "Odia le sorprese.", importance=5)
        made["walk"] = add_episode(connection, character, made["first"], "Il bosco", "Fido si è perso nel bosco.")
        made["secret"] = add_memory(connection, character, made["private"], "Fido russa di notte.", importance=5)
        return made

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def found(chat: str, *, include_shared: bool = True) -> RetrievalResult:
        return retriever.retrieve_relevant_memories(
            query(made["character"], made[chat], "Come sta Fido?", include_shared=include_shared)
        )

    pooled = {made["dog"], made["rule"], made["walk"]}
    assert set(ids(found("first"))) == pooled
    assert set(ids(found("second"))) == pooled
    assert {item.conversation_id for item in found("second").items} == {made["first"]}
    assert ids(found("second", include_shared=False)) == []
    # A wrong flag of the caller opens nothing: the private chat keeps its own and gives none.
    assert ids(found("private")) == [made["secret"]]

    write(migrated, lambda connection: set_chat(connection, made["first"], status="archived"))
    assert set(ids(found("second"))) == pooled
    write(migrated, lambda connection: set_chat(connection, made["first"], status="active", shares_memory=0))
    assert ids(found("second")) == []
    write(
        migrated,
        lambda connection: set_chat(
            connection, made["first"], status="deleted", shares_memory=1, deleted_at=to_utc_text(NOW)
        ),
    )
    assert ids(found("second")) == []


def test_a_pool_never_crosses_a_persona_or_a_character(migrated: Engine) -> None:
    """T-PSN-07: every chat shares its memories, and still each reads only those of its own character and persona. Two
    chats stored without a persona form a pool of their own."""
    cities = {
        "marco_one": "Lisbona",
        "marco_two": "Torino",
        "anna": "Genova",
        "bare_one": "Napoli",
        "bare_two": "Trieste",
        "other_character": "Palermo",
    }

    def seed(connection: Connection) -> tuple[dict[str, str], dict[str, str], dict[str, set[str]]]:
        alba, other = add_character(connection), add_character(connection)
        marco, anna = add_persona(connection, "Marco"), add_persona(connection, "Anna")
        owners = {
            "marco_one": (alba, marco),
            "marco_two": (alba, marco),
            "anna": (alba, anna),
            "bare_one": (alba, None),
            "bare_two": (alba, None),
            "other_character": (other, marco),
        }
        chats: dict[str, str] = {}
        made: dict[str, set[str]] = {}
        for key, (character, persona) in owners.items():
            chats[key] = add_chat(connection, character, shares_memory=True, persona_id=persona)
            made[key] = {
                add_memory(connection, character, chats[key], f"Il cane Fido vive a {cities[key]}.", importance=5),
                add_episode(connection, character, chats[key], cities[key], "Fido corre sul molo."),
            }
        return {key: character for key, (character, _) in owners.items()}, chats, made

    characters, chats, made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    for pool in (("marco_one", "marco_two"), ("anna",), ("bare_one", "bare_two"), ("other_character",)):
        expected = set().union(*(made[key] for key in pool))
        for key in pool:
            result = retriever.retrieve_relevant_memories(
                query(characters[key], chats[key], "Dove corre Fido?", include_shared=True, past_intent=True)
            )
            assert set(ids(result)) == expected, key
            assert result.candidate_count == len(expected), key


def test_a_group_shares_with_the_other_chats_of_each_member_apart(migrated: Engine) -> None:
    """A group is a chat of each of its members (ADR 0090): Chiara finds there what she remembers from her own chat,
    and finds in her own chat what she remembers of the group. What the other member remembers of the same messages
    never reaches her, neither in the group nor outside."""

    def seed(connection: Connection) -> dict[str, str]:
        alba = add_character(connection)
        group = add_chat(connection, alba, shares_memory=True)
        chiara = add_second_member(connection, group, to_utc_text(NOW))
        apart = add_chat(connection, chiara, shares_memory=True)
        return {
            "alba": alba,
            "chiara": chiara,
            "group": group,
            "apart": apart,
            "of_alba": add_memory(connection, alba, group, "Suona la chitarra con gli amici."),
            "of_chiara": add_memory(connection, chiara, group, "Suona la chitarra da sola."),
            "told_apart": add_memory(connection, chiara, apart, "Ha comprato una chitarra rossa."),
        }

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def found(member: str, chat: str, *, include_shared: bool = True) -> set[str]:
        asked = query(made[member], made[chat], "La mia chitarra", include_shared=include_shared)
        return set(ids(retriever.retrieve_relevant_memories(asked)))

    hers = {made["of_chiara"], made["told_apart"]}
    assert found("chiara", "group") == found("chiara", "apart") == hers
    assert found("alba", "group") == {made["of_alba"]}
    assert found("chiara", "group", include_shared=False) == {made["of_chiara"]}
    assert found("alba", "apart") == set(), "Alba is not in Chiara's own chat"


def test_a_fact_that_several_chats_hold_enters_once(migrated: Engine) -> None:
    """T-MEM-25: the same words in two chats of the pool give one item, the stated one and not the inferred echo, in
    both chats. Both rows stay in use, and without sharing each chat reads its own."""

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        stated = add_memory(
            connection, character, first, "Ha un gatto di nome Briciola.", updated_at=NOW - timedelta(days=40)
        )
        echo = add_memory(connection, character, second, "Ha un gatto di nome Briciola.", provenance="inferred")
        return {"character": character, "first": first, "second": second, "stated": stated, "echo": echo}

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def found(chat: str, *, include_shared: bool) -> RetrievalResult:
        return retriever.retrieve_relevant_memories(
            query(made["character"], made[chat], "Come sta Briciola?", include_shared=include_shared)
        )

    for chat in ("first", "second"):
        result = found(chat, include_shared=True)
        assert [(item.id, item.label) for item in result.items] == [(made["stated"], "[sicuro]")], chat
        assert result.candidate_count == 1
    assert ids(found("second", include_shared=False)) == [made["echo"]]
    with migrated.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM memories WHERE status = 'active'")).scalar_one() == 2


def test_the_value_told_last_wins_over_the_chats(migrated: Engine) -> None:
    """T-MEM-25: of the user's jobs in two chats of the pool the one told last enters, even when only the old one
    matches the question. Saying the old one again, or editing the other by hand, makes it the last word; a character
    that repeats it does not, nor does a new importance."""

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        old = add_memory(
            connection,
            character,
            first,
            "Lavora come cuoco.",
            subject="user.job",
            value="cuoco",
            said_at=NOW - timedelta(days=30),
        )
        new = add_memory(
            connection,
            character,
            second,
            "Fa la giornalista a Torino.",
            subject="user.job",
            value="giornalista",
            said_at=NOW - timedelta(days=2),
            updated_at=NOW - timedelta(days=2),
        )
        return {"character": character, "first": first, "second": second, "old": old, "new": new}

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def found(chat: str, *, include_shared: bool = True) -> RetrievalResult:
        return retriever.retrieve_relevant_memories(
            query(made["character"], made[chat], "Com'è il mestiere di cuoco?", include_shared=include_shared)
        )

    def both() -> list[list[str]]:
        return [ids(found("first")), ids(found("second"))]

    assert both() == [[made["new"]], [made["new"]]]
    # The value that enters takes the match of the one it replaces.
    assert found("first").items[0].parts.fts == 1.0
    assert ids(found("first", include_shared=False)) == [made["old"]]

    write(
        migrated,
        lambda connection: add_source(
            connection, made["first"], made["old"], 1, NOW - timedelta(hours=3), author="character"
        ),
    )
    assert both() == [[made["new"]], [made["new"]]]
    write(
        migrated,
        lambda connection: add_source(connection, made["first"], made["old"], 2, NOW - timedelta(hours=2)),
    )
    assert both() == [[made["old"]], [made["old"]]]
    # How much a memory counts says nothing about its truth: changing the importance is not the last word.
    editor = MemoryService(migrated, lambda: NOW - timedelta(hours=1))
    editor.edit(made["new"], MemoryEdit(content="Fa la giornalista a Torino.", importance=5))
    assert both() == [[made["old"]], [made["old"]]]
    editor.edit(made["new"], MemoryEdit(content="Fa la giornalista a Milano."))
    assert both() == [[made["new"]], [made["new"]]]


def test_a_conflict_of_another_chat_enters_whole_or_not_at_all(migrated: Engine) -> None:
    """T-MEM-25: two uncertain values of one chat reach the other chats of the pool together, both `[incerto]`, and
    neither when only one fits the budget."""

    def seed(connection: Connection) -> tuple[str, str, set[str]]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        group = new_id()
        members = {
            add_memory(
                connection,
                character,
                first,
                content,
                subject="user.city",
                value=value,
                status="uncertain",
                conflict_group_id=group,
            )
            for content, value in (("Vive a Roma.", "Roma"), ("Si è trasferita a Bari.", "Bari"))
        }
        return character, second, members

    character, chat, members = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated, token_cost=flat_cost)
    whole = retriever.retrieve_relevant_memories(
        query(character, chat, "Com'è Roma?", include_shared=True, token_budget=20)
    )
    assert set(ids(whole)) == members
    assert {item.label for item in whole.items} == {"[incerto]"}
    short = retriever.retrieve_relevant_memories(
        query(character, chat, "Com'è Roma?", include_shared=True, token_budget=19)
    )
    assert short.items == ()


def test_a_fact_refuted_in_one_chat_stays_out_of_every_chat_that_shares(migrated: Engine) -> None:
    """T-MEM-26 with ADR 0079: the same words learned in another chat of the pool reach neither chat after the user
    marked them as not true, until the user says them again. A chat that does not share keeps its own."""
    words = "Ha un cane di nome Fido."

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        made = {
            "character": character,
            "first": add_chat(connection, character, shares_memory=True),
            "second": add_chat(connection, character, shares_memory=True),
            "private": add_chat(connection, character),
        }
        doubt: dict[str, Any] = {"status": "uncertain", "conflict_group_id": new_id()}
        made["refuted"] = add_memory(connection, character, made["first"], words, **doubt)
        made["kept"] = add_memory(connection, character, made["first"], "Non ha cani.", **doubt)
        said_at = NOW - timedelta(days=2)
        made["copy"] = add_memory(connection, character, made["second"], words, said_at=said_at, locked=True)
        made["own"] = add_memory(connection, character, made["private"], words, said_at=said_at)
        return made

    made = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def found(chat: str) -> set[str]:
        result = retriever.retrieve_relevant_memories(
            query(made["character"], made[chat], "Come sta Fido? Ha un cane?", include_shared=True)
        )
        return set(ids(result))

    assert found("first") == found("second") == {made["copy"]}, "a lock elsewhere settles the doubt"
    MemoryStudioService(migrated, lambda: NOW).resolve(made["kept"], keep=[made["kept"]], refute=[made["refuted"]])
    assert found("first") == found("second") == {made["kept"]}
    assert found("private") == {made["own"]}

    later = NOW + timedelta(hours=1)
    write(migrated, lambda connection: add_source(connection, made["second"], made["copy"], 1, later))
    assert found("first") == found("second") == {made["kept"], made["copy"]}


def test_a_message_remembered_after_a_choice_elsewhere_is_the_last_word(migrated: Engine) -> None:
    """T-MEM-34 with ADR 0079: "domenica" keeps the day of its message, which is older than the choice of another chat,
    but the user asked to remember it after that choice, so it enters the prompts of both."""
    words = "Domenica va al lago."

    def seed(connection: Connection) -> tuple[str, str, str, str, str]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        doubt = add_memory(connection, character, first, words, status="uncertain")
        said = add_memory(connection, character, second, "Ama il lago d'inverno.", kind="user_preference")
        add_source(connection, second, said, 1, NOW - timedelta(days=2))
        message = connection.execute(
            text("SELECT message_id FROM memory_sources WHERE memory_id = :id"), {"id": said}
        ).scalar_one()
        connection.execute(text("UPDATE messages SET content = :words WHERE id = :id"), {"words": words, "id": message})
        return character, first, second, doubt, str(message)

    character, first, second, doubt, message = write(migrated, seed)
    MemoryStudioService(migrated, lambda: NOW).resolve(doubt, keep=[], refute=[doubt])
    studio = MemoryStudioService(migrated, lambda: NOW + timedelta(hours=1))
    remembered, created = studio.remember(message, words, "narrative_event")

    assert (created, remembered["valid_from"]) == (True, to_utc_text(NOW - timedelta(days=2)))
    for chat in (first, second):
        result = FtsMemoryRetriever(migrated).retrieve_relevant_memories(
            query(character, chat, "Che fa domenica?", include_shared=True)
        )
        assert ids(result) == [remembered["id"]], chat


def test_the_opposite_of_a_refuted_fact_stays(migrated: Engine) -> None:
    """T-MEM-26 with ADR 0079: "Ama il jazz" and "Non ama il jazz" have one fingerprint, so refuting the first in a chat
    must not take the second away from the pool."""

    def seed(connection: Connection) -> tuple[str, str, str, str, str]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        said_at = NOW - timedelta(days=9)
        doubt = add_memory(connection, character, first, "Ama il jazz.", status="uncertain", said_at=said_at)
        opposite = add_memory(connection, character, second, "Non ama il jazz.", said_at=said_at)
        return character, first, second, doubt, opposite

    character, first, second, doubt, opposite = write(migrated, seed)
    MemoryStudioService(migrated, lambda: NOW).resolve(doubt, keep=[], refute=[doubt])
    for chat in (first, second):
        result = FtsMemoryRetriever(migrated).retrieve_relevant_memories(
            query(character, chat, "Il jazz?", include_shared=True)
        )
        assert ids(result) == [opposite], chat


@pytest.mark.parametrize("both_true", [False, True])
def test_a_choice_about_the_city_beats_the_older_city_of_another_chat(migrated: Engine, both_true: bool) -> None:
    """T-MEM-26 with ADR 0079: the refuted city stays out also when another chat holds it in other words and locked, and
    a question about it finds the true one. When the user keeps both cities, which then have no subject, the older city
    of another chat is still no longer certain beside them."""

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        made = {
            "character": character,
            "first": add_chat(connection, character, shares_memory=True),
            "second": add_chat(connection, character, shares_memory=True),
        }
        city: dict[str, Any] = {"subject": "user.city", "status": "uncertain", "conflict_group_id": new_id()}
        made["rome"] = add_memory(connection, character, made["first"], "Vive a Roma.", value="Roma", **city)
        made["milan"] = add_memory(connection, character, made["first"], "Vive a Milano.", value="Milano", **city)
        add_memory(
            connection,
            character,
            made["second"],
            "Abita a Torino, in centro." if both_true else "Abita a Roma, in centro.",
            subject="user.city",
            value="Torino" if both_true else "roma",
            locked=not both_true,
            said_at=NOW - timedelta(days=30),
        )
        return made

    made = write(migrated, seed)
    keep, refute = ([made["rome"], made["milan"]], []) if both_true else ([made["milan"]], [made["rome"]])
    MemoryStudioService(migrated, lambda: NOW).resolve(made["rome"], keep, refute)
    retriever = FtsMemoryRetriever(migrated)
    for chat in ("first", "second"):
        for words, expected in (
            ("Dove vive? Abita in centro?", set(keep)),
            ("Com'è Roma?", {made["rome"] if both_true else made["milan"]}),
        ):
            result = retriever.retrieve_relevant_memories(
                query(made["character"], made[chat], words, include_shared=True)
            )
            assert set(ids(result)) == expected, (chat, words)
            assert {item.label for item in result.items} == {"[sicuro]"}


def test_what_a_chat_says_is_never_replaced_by_its_older_opposite(migrated: Engine) -> None:
    """T-MEM-25: "Mangia" in one chat and "Non mangia" said later in another give the later one in both, and saying the
    first again makes it the last word."""

    def seed(connection: Connection) -> tuple[str, str, str, str, str]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        yes = add_memory(connection, character, first, "Mangia la carne.", said_at=NOW - timedelta(days=60))
        no = add_memory(connection, character, second, "Non mangia la carne.", said_at=NOW - timedelta(days=2))
        return character, first, second, yes, no

    character, first, second, yes, no = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def both() -> list[list[str]]:
        questions = [query(character, chat, "Stasera carne?", include_shared=True) for chat in (first, second)]
        return [ids(retriever.retrieve_relevant_memories(question)) for question in questions]

    assert both() == [[no], [no]]
    write(migrated, lambda connection: add_source(connection, first, yes, 1, NOW - timedelta(days=1)))
    assert both() == [[yes], [yes]]


def test_a_doubt_and_an_older_sure_value_of_another_chat(migrated: Engine) -> None:
    """T-MEM-25: the city the user said last is in doubt in one chat, so neither chat reads the older sure one of the
    other. When the user says that one again, both read it as certain."""

    def seed(connection: Connection) -> tuple[str, str, str, str, set[str]]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        sure = add_memory(
            connection,
            character,
            first,
            "Vive a Roma.",
            subject="user.city",
            value="Roma",
            said_at=NOW - timedelta(days=60),
        )
        group = new_id()
        doubt = {
            add_memory(
                connection,
                character,
                second,
                content,
                subject="user.city",
                value=value,
                status="uncertain",
                conflict_group_id=group,
                said_at=NOW - timedelta(days=days),
            )
            for content, value, days in (("Vive a Roma.", "Roma", 90), ("Si è trasferita a Bari.", "Bari", 3))
        }
        return character, first, second, sure, doubt

    character, first, second, sure, doubt = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)

    def found(chat: str) -> dict[str, str]:
        result = retriever.retrieve_relevant_memories(
            query(character, chat, "Ti ricordi dove vivo?", include_shared=True)
        )
        return {item.id: item.label for item in result.items}

    for chat in (first, second):
        assert found(chat) == dict.fromkeys(doubt, "[incerto]")
    write(migrated, lambda connection: add_source(connection, first, sure, 1, NOW - timedelta(days=1)))
    for chat in (first, second):
        assert found(chat) == {sure: "[sicuro]"}


@pytest.mark.parametrize(
    ("words", "doubt_days", "sure_days", "sure_wins"),
    [("Com'è Roma d'estate?", 40, 2, True), ("Com'è Torino d'estate?", 2, 40, False)],
)
def test_a_value_the_question_does_not_name_settles_a_doubt(
    migrated: Engine, words: str, doubt_days: int, sure_days: int, sure_wins: bool
) -> None:
    """T-MEM-25: the question reaches only the older side. The newer one is found through the subject, and a doubt
    found this way comes whole, with the memory that has no subject."""

    def seed(connection: Connection) -> tuple[str, str, set[str], set[str]]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        group = new_id()
        doubt = {
            add_memory(
                connection,
                character,
                first,
                content,
                subject=subject,
                value=value,
                status="uncertain",
                conflict_group_id=group,
                said_at=NOW - timedelta(days=doubt_days),
            )
            for content, subject, value in (
                ("Vive a Roma.", "user.city", "Roma"),
                ("Si è trasferita a Bari.", None, None),
            )
        }
        sure = add_memory(
            connection,
            character,
            second,
            "Abita a Torino.",
            subject="user.city",
            value="Torino",
            said_at=NOW - timedelta(days=sure_days),
        )
        return character, second, doubt, {sure}

    character, chat, doubt, sure = write(migrated, seed)
    result = FtsMemoryRetriever(migrated).retrieve_relevant_memories(query(character, chat, words, include_shared=True))
    assert set(ids(result)) == (sure if sure_wins else doubt)


def test_a_large_pool_never_hides_the_standing_memories_of_the_chat(migrated: Engine) -> None:
    """T-MEM-24: the 16 standing candidates start from the chat's own, so a boundary said here is always weighed."""

    def seed(connection: Connection) -> tuple[str, str, str]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        for number in range(20):
            add_memory(connection, character, first, f"Il gatto numero {number} dorme.", importance=5, locked=True)
        boundary = add_memory(
            connection,
            character,
            second,
            "Non vuole parlare del suo ex.",
            kind="boundary",
            importance=1,
            updated_at=NOW - timedelta(days=300),
        )
        return character, second, boundary

    character, chat, boundary = write(migrated, seed)
    result = FtsMemoryRetriever(migrated).retrieve_relevant_memories(
        query(character, chat, "il la di", include_shared=True)
    )
    assert boundary in ids(result)
    assert result.candidate_count == 16
    assert len(result.items) == MAX_PER_KIND + 1


def profile(
    engine: Engine, character_id: str, conversation_id: str, *, include_shared: bool = True
) -> tuple[ProfileFact, ...]:
    return read(
        engine,
        lambda connection: user_profile(
            connection,
            character_id=character_id,
            conversation_id=conversation_id,
            include_shared=include_shared,
            persona=ChatPersona("Marco"),
            now=NOW,
        ),
    )


def test_the_profile_holds_what_the_chats_of_one_persona_and_character_share(migrated: Engine) -> None:
    """T-MEM-31: the profile has the scope of the recalled memories (ADR 0079), and each fact names its chat."""

    def seed(connection: Connection) -> tuple[dict[str, str], str]:
        alba, other = add_character(connection), add_character(connection)
        marco, anna = add_persona(connection, "Marco"), add_persona(connection, "Anna")
        chats = {
            "first": add_chat(connection, alba, shares_memory=True, persona_id=marco),
            "second": add_chat(connection, alba, shares_memory=True, persona_id=marco),
            "private": add_chat(connection, alba, persona_id=marco),
            "anna": add_chat(connection, alba, shares_memory=True, persona_id=anna),
        }
        elsewhere = add_chat(connection, other, shares_memory=True, persona_id=marco)
        for chat, content in (("first", "Vive a Torino."), ("second", "Ha un cane."), ("private", "È celiaca.")):
            add_memory(connection, alba, chats[chat], content)
        add_memory(connection, alba, chats["anna"], "Vive a Genova.")
        add_memory(connection, other, elsewhere, "Lavora come cuoco.")
        return chats, alba

    chats, alba = write(migrated, seed)

    def told(chat: str, *, include_shared: bool = True) -> set[tuple[str, str | None]]:
        facts = profile(migrated, alba, chats[chat], include_shared=include_shared)
        return {(fact.content, fact.conversation_id) for fact in facts}

    both = {("Vive a Torino.", chats["first"]), ("Ha un cane.", chats["second"])}
    assert told("first") == told("second") == both
    assert told("first", include_shared=False) == {("Vive a Torino.", chats["first"])}
    assert told("private") == {("È celiaca.", chats["private"])}, "a wrong flag of the caller opens nothing"
    assert told("anna") == {("Vive a Genova.", chats["anna"])}


def test_the_profile_follows_a_correction_and_drops_a_contested_or_a_flagged_fact(migrated: Engine) -> None:
    """T-MEM-31: the city told last is the one of every chat that shares, a refuted one leaves all of them, a doubt
    holds both cities back, and a locked fact whose message changed waits for the user."""

    def seed(connection: Connection) -> dict[str, str]:
        character = add_character(connection)
        made = {
            "character": character,
            "first": add_chat(connection, character, shares_memory=True),
            "second": add_chat(connection, character, shares_memory=True),
        }
        for key, chat, city, days in (("turin", "first", "Torino", 30), ("milan", "second", "Milano", 2)):
            made[key] = add_memory(
                connection,
                character,
                made[chat],
                f"Vive a {city}.",
                subject="user.city",
                value=city,
                said_at=NOW - timedelta(days=days),
            )
        made["dog"] = add_memory(connection, character, made["first"], "Ha un cane.", subject="user.pet", locked=True)
        return made

    made = write(migrated, seed)

    def both() -> list[set[str]]:
        return [{fact.id for fact in profile(migrated, made["character"], made[chat])} for chat in ("first", "second")]

    assert both() == [{made["milan"], made["dog"]}] * 2
    assert {fact.id for fact in profile(migrated, made["character"], made["first"], include_shared=False)} == {
        made["turin"],
        made["dog"],
    }

    def change(sql: str, **params: str) -> None:
        write(migrated, lambda connection: connection.execute(text(sql), params))

    change("UPDATE memories SET needs_review = 1 WHERE id = :id", id=made["dog"])
    assert both() == [{made["milan"]}] * 2
    change("UPDATE memories SET status = 'superseded' WHERE id = :id", id=made["milan"])
    assert both() == [{made["turin"]}] * 2

    def contest(connection: Connection) -> str:
        return add_memory(
            connection,
            made["character"],
            made["first"],
            "Vive a Roma.",
            subject="user.city",
            value="Roma",
            status="uncertain",
        )

    write(migrated, contest)
    assert both() == [set(), set()]


def test_what_the_profile_holds_is_not_recalled_and_brings_no_older_value_back(migrated: Engine) -> None:
    """T-MEM-31: a memory of the profile leaves its place among the recalled ones to another, and the older city that
    it replaces in another chat stays out too."""

    def seed(connection: Connection) -> tuple[str, str, str, str]:
        character = add_character(connection)
        first = add_chat(connection, character, shares_memory=True)
        second = add_chat(connection, character, shares_memory=True)
        for chat, city, days in ((first, "Torino", 30), (second, "Milano", 2)):
            add_memory(
                connection,
                character,
                chat,
                f"Vive a {city}.",
                subject="user.city",
                value=city,
                said_at=NOW - timedelta(days=days),
            )
        tram = add_memory(connection, character, first, "Prende il tram che vive nei suoi ricordi.")
        return character, first, second, tram

    character, first, _, tram = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    words = "Dove vive? Torino o Milano?"
    known = frozenset(fact.id for fact in profile(migrated, character, first))
    assert len(known) == 1
    without = retriever.retrieve_relevant_memories(query(character, first, words, include_shared=True))
    assert set(ids(without)) == {*known, tram}
    result = retriever.retrieve_relevant_memories(query(character, first, words, include_shared=True, known_ids=known))
    assert ids(result) == [tram]
    assert result.candidate_count == 1
    weak = {item.id: item.parts.fts for item in without.items}[tram]
    assert result.items[0].parts.fts == weak < 1.0, "a weak match is still weak beside a fact the prompt already holds"


QUARREL = "Ha litigato con sua sorella per la casa della nonna."
QUARREL_WORDS = "Ieri ho litigato con mia sorella per la casa della nonna. Non ci parliamo più! E tu che fai?"
QUARREL_QUOTE = (
    "  Parole di Anna, mercoledì 28 ottobre: «Ieri ho litigato con mia sorella per la casa della nonna. "
    "Non ci parliamo più!»"
)


def quarrel(connection: Connection, **memory: Any) -> dict[str, str]:
    """A chat with a memory and the message of 28 October, seq 5, that it comes from."""
    character = add_character(connection)
    chat = add_chat(connection, character)
    known = add_memory(connection, character, chat, QUARREL, **memory)
    said = add_words(connection, chat, 5, NOW - timedelta(days=10), QUARREL_WORDS, known)
    return {"character": character, "chat": chat, "memory": known, "message": said}


def about_the_sister(
    engine: Engine,
    character_id: str,
    chat: str,
    words: str = "Ho sentito mia sorella per la casa della nonna",
    **overrides: Any,
) -> RetrievalResult:
    fields: dict[str, Any] = {"quotes_before": 40, "user_name": "Anna", "zone": ZoneInfo("Europe/Rome"), **overrides}
    return FtsMemoryRetriever(engine).retrieve_relevant_memories(query(character_id, chat, words, **fields))


def test_a_recalled_memory_brings_the_words_the_user_wrote_and_their_day(migrated: Engine) -> None:
    """T-MEM-32: the words stand in the tokens that the memories leave, and never when the history can hold the message,
    when the memory is not of this query, or when no day can be told."""
    made = write(migrated, quarrel)
    character, chat = made["character"], made["chat"]
    result = about_the_sister(migrated, character, chat)
    [item] = result.items
    assert item.line == f"- [sicuro] {QUARREL}"
    assert item.quote == QUARREL_QUOTE
    assert result.token_cost == item.token_cost == estimate_tokens(item.line) + estimate_tokens(QUARREL_QUOTE)

    exact = about_the_sister(migrated, character, chat, token_budget=item.token_cost)
    assert exact.items[0].quote == QUARREL_QUOTE
    tight = about_the_sister(migrated, character, chat, token_budget=item.token_cost - 1)
    assert [(kept.id, kept.quote) for kept in tight.items] == [(made["memory"], "")], "words never cost a memory"
    assert tight.token_cost == estimate_tokens(item.line)

    for unquoted in ({"quotes_before": 5}, {"quotes_before": 0}, {"zone": None}):
        [plain] = about_the_sister(migrated, character, chat, **unquoted).items
        assert plain.quote == "", unquoted
    [one_word] = about_the_sister(migrated, character, chat, "Hai visto la mia casa?").items
    assert (one_word.id, one_word.parts.fts, one_word.quote) == (made["memory"], 1.0, ""), "one word is not a topic"


def test_two_memories_at_most_bring_words_and_a_message_is_quoted_once(migrated: Engine) -> None:
    """T-MEM-32: the best memories come first; one that the message does not match brings no words although it is in
    every prompt, and neither does a promise."""

    def seed(connection: Connection) -> tuple[str, str, dict[str, str]]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        made = {
            "first": add_memory(connection, character, chat, QUARREL, importance=5),
            "same": add_memory(
                connection, character, chat, "La casa della nonna è contesa con la sorella.", importance=4
            ),
            "promise": add_memory(
                connection, character, chat, "Vuole la casa della nonna, non della sorella.", kind="promise"
            ),
            "standing": add_memory(connection, character, chat, "Ha paura dei cani.", locked=True),
        }
        said = NOW - timedelta(days=10)
        add_words(connection, chat, 5, said, QUARREL_WORDS, made["first"], made["same"])
        add_words(connection, chat, 7, said, "Voglio la casa della nonna e mia sorella no.", made["promise"])
        add_words(connection, chat, 9, said, "Ho paura dei cani da quando uno mi ha morso al parco.", made["standing"])
        return character, chat, made

    character, chat, made = write(migrated, seed)
    result = about_the_sister(migrated, character, chat)
    assert set(ids(result)) == set(made.values())
    assert [item.id for item in result.items if item.quote] == [made["first"]]

    def more(connection: Connection) -> list[str]:
        added = []
        for number, place in enumerate(("al mare", "in montagna", "al lago")):
            content = f"La casa della nonna {place} è della sorella."
            added.append(add_memory(connection, character, chat, content, kind="user_preference", importance=5))
            words = f"A mia sorella piace la casa della nonna {place}, ci andava ogni estate."
            add_words(connection, chat, 11 + number, NOW - timedelta(days=5), words, added[-1])
        return added

    write(migrated, more)
    assert sum(bool(item.quote) for item in about_the_sister(migrated, character, chat).items) == 2


def _delete_message(engine: Engine, made: dict[str, str]) -> None:
    _change(engine, "UPDATE messages SET deleted_at = created_at WHERE id = :message", made)


def _edit_message(engine: Engine, made: dict[str, str]) -> None:
    _change(
        engine, "UPDATE messages SET active_variant_id = 'a newer one', content = 'Altro' WHERE id = :message", made
    )


def _rewrite_memory(engine: Engine, made: dict[str, str]) -> None:
    changed = MemoryEdit(content="Ha litigato con sua sorella per la casa della zia.")
    MemoryService(engine, lambda: NOW).edit(made["memory"], changed)


def _sibling(**memory: Any) -> Callable[[Engine, dict[str, str]], None]:
    """Another memory learned from the same message."""

    def change(engine: Engine, made: dict[str, str]) -> None:
        def work(connection: Connection) -> None:
            made["other"] = add_memory(connection, made["character"], made["chat"], "Vive a Pisa.", **memory)
            connection.execute(
                text(
                    "INSERT INTO memory_sources (memory_id, message_id, variant_id, content_hash) "
                    "SELECT :other, message_id, variant_id, content_hash FROM memory_sources WHERE memory_id = :memory"
                ),
                made,
            )

        write(engine, work)

    return change


def _delete_sibling(engine: Engine, made: dict[str, str]) -> None:
    _sibling()(engine, made)
    MemoryService(engine, lambda: NOW).delete(made["other"])


def _change(engine: Engine, sql: str, made: dict[str, str]) -> None:
    write(engine, lambda connection: connection.execute(text(sql), made))


@pytest.mark.parametrize(
    "change",
    [
        _delete_message,
        _edit_message,
        _rewrite_memory,
        _delete_sibling,
        _sibling(status="superseded"),
        _sibling(status="contradicted"),
        _sibling(status="uncertain"),
        _sibling(kind="identity_candidate"),
        _sibling(provenance="fictional"),
        _sibling(durability="temporary", expires_at=NOW - timedelta(days=1)),
    ],
    ids=[
        "deleted message",
        "edited message",
        "memory the user rewrote",
        "a memory of the message was deleted",
        "one was replaced",
        "one was refuted",
        "one is in doubt",
        "one asks to change the character",
        "one is of the story",
        "one has expired",
    ],
)
def test_words_that_no_longer_hold_are_not_quoted(
    migrated: Engine, change: Callable[[Engine, dict[str, str]], None]
) -> None:
    """T-MEM-32: the memory is still recalled, alone."""
    made = write(migrated, quarrel)
    assert about_the_sister(migrated, made["character"], made["chat"]).items[0].quote
    change(migrated, made)
    found = {item.id: item.quote for item in about_the_sister(migrated, made["character"], made["chat"]).items}
    assert found[made["memory"]] == ""


def test_the_words_of_a_voice_note_are_quoted_once_the_user_corrected_them(migrated: Engine) -> None:
    """T-MEM-32 with ADR 0094: a transcript can hold a wrong word, which a quotation would give to the user."""
    made = write(migrated, quarrel)
    _change(
        migrated,
        "INSERT INTO voice_clips (id, message_id, variant_id, conversation_id, character_id, source, status, "
        "file_path, created_at, updated_at) SELECT 'clip', id, active_variant_id, :chat, :character, 'recorded', "
        "'ready', 'voice/clip.wav', created_at, created_at FROM messages WHERE id = :message",
        made,
    )
    [item] = about_the_sister(migrated, made["character"], made["chat"]).items
    assert (item.id, item.quote) == (made["memory"], "")
    _change(migrated, "UPDATE messages SET edited_at = created_at WHERE id = :message", made)
    assert about_the_sister(migrated, made["character"], made["chat"]).items[0].quote == QUARREL_QUOTE


def test_only_a_sure_memory_about_the_user_brings_words(migrated: Engine) -> None:
    """T-MEM-32: not a guess, a memory in a contradiction, one that waits for a review, a limit or a scene of the
    story."""
    without: tuple[dict[str, Any], ...] = (
        {"provenance": "inferred"},
        {"conflict_group_id": "g"},
        {"kind": "boundary"},
        {"kind": "narrative_event"},
    )
    for memory in without:
        made = write(migrated, partial(quarrel, **memory))
        [item] = about_the_sister(migrated, made["character"], made["chat"]).items
        assert item.quote == "", memory
    made = write(migrated, lambda connection: quarrel(connection, locked=True))
    assert about_the_sister(migrated, made["character"], made["chat"]).items[0].quote == QUARREL_QUOTE
    _change(migrated, "UPDATE memories SET needs_review = 1 WHERE id = :memory", made)
    assert about_the_sister(migrated, made["character"], made["chat"]).items[0].quote == ""


def test_a_message_that_gave_a_fact_of_the_profile_is_not_quoted(migrated: Engine) -> None:
    """T-MEM-32 with T-MEM-31: the prompt would say that fact twice."""
    made = write(migrated, quarrel)
    _sibling()(migrated, made)
    assert about_the_sister(migrated, made["character"], made["chat"]).items[0].quote == QUARREL_QUOTE
    [item] = about_the_sister(migrated, made["character"], made["chat"], known_ids=frozenset({made["other"]})).items
    assert (item.id, item.quote) == (made["memory"], "")


def test_the_words_of_another_chat_are_never_quoted(migrated: Engine) -> None:
    """T-MEM-32 with ADR 0079: a chat that shares gives its memories and not its messages. While another chat shares
    with this one, a message that gave two memories is not quoted, because that chat may have replaced the other."""
    made = write(migrated, quarrel)
    character, chat = made["character"], made["chat"]

    def share(connection: Connection) -> str:
        set_chat(connection, chat, shares_memory=1)
        return add_chat(connection, character, shares_memory=True)

    second = write(migrated, share)
    [item] = about_the_sister(migrated, character, second, include_shared=True).items
    assert (item.id, item.conversation_id, item.quote) == (made["memory"], chat, "")
    assert about_the_sister(migrated, character, chat, include_shared=True).items[0].quote == QUARREL_QUOTE

    _sibling()(migrated, made)
    assert about_the_sister(migrated, character, chat, include_shared=True).items[0].quote == ""
    write(migrated, lambda connection: set_chat(connection, second, shares_memory=0))
    assert about_the_sister(migrated, character, chat, include_shared=True).items[0].quote == QUARREL_QUOTE


def use_counters(connection: Connection) -> tuple[Any, ...]:
    return tuple(connection.execute(text("SELECT use_count, last_used_at, updated_at FROM memories")).one())


def test_recording_use_counts_each_memory_once_and_keeps_its_recency(migrated: Engine) -> None:
    """Selection step 5: after the reply, `use_count` and `last_used_at` change and `updated_at` does not."""

    def seed(connection: Connection) -> tuple[str, str]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        add_memory(connection, character, chat, "Ama il mare.", updated_at=NOW - timedelta(days=3))
        add_episode(connection, character, chat, "Il mare", "Una giornata al mare.")
        return character, chat

    character, chat = write(migrated, seed)
    retriever = FtsMemoryRetriever(migrated)
    result = retriever.retrieve_relevant_memories(query(character, chat, "mare"))
    assert len(result.items) == 2
    later = NOW + timedelta(minutes=5)
    assert retriever.record_use([*ids(result), *ids(result)], later) == 1
    row = read(migrated, use_counters)
    assert row == (1, to_utc_text(later), to_utc_text(NOW - timedelta(days=3)))
    assert retriever.record_use([], later) == 0


Loaded = list[tuple[str, str, list[dict[str, Any]], dict[str, str]]]


def load_evaluation(connection: Connection) -> Loaded:
    """Stores the evaluation set, one character and conversation each, and returns for each conversation its
    character, its id, its questions and the stored id of each fixture key."""
    data = json.loads(EVALUATION.read_text(encoding="utf-8"))
    now = datetime.fromisoformat(data["now"])
    loaded: Loaded = []
    for conversation in data["conversations"]:
        character = add_character(connection)
        chat = add_chat(connection, character)
        keys: dict[str, str] = {}
        for memory in conversation["memories"]:
            keys[memory["key"]] = add_memory(
                connection,
                character,
                chat,
                memory["content"],
                kind=memory["kind"],
                subject=memory.get("subject"),
                status=memory.get("status", "active"),
                importance=memory["importance"],
                updated_at=now - timedelta(days=memory["days_ago"]),
            )
        for episode in conversation["episodes"]:
            keys[episode["key"]] = add_episode(
                connection,
                character,
                chat,
                episode["title"],
                episode["description"],
                importance=episode["importance"],
                updated_at=now - timedelta(days=episode["days_ago"]),
            )
        loaded.append((character, chat, conversation["questions"], keys))
    return loaded


def test_recall_at_eight_reaches_the_target_on_the_synthetic_set(migrated: Engine) -> None:
    """T-MEM-22: on 3 conversations and 60 questions, at least 80 % of the relevant items are among the first 8
    selected, with past intent read from each message as a reply would."""
    loaded = write(migrated, load_evaluation)
    retriever = FtsMemoryRetriever(migrated)
    relevant = found = questions = 0
    missed: list[str] = []
    for character, chat, items, keys in loaded:
        for question in items:
            questions += 1
            result = retriever.retrieve_relevant_memories(
                query(
                    character,
                    chat,
                    question["text"],
                    past_intent=is_past_intent(question["text"], "it"),
                    max_items=8,
                )
            )
            top = set(ids(result)[:8])
            for key in question["relevant"]:
                relevant += 1
                if keys[key] in top:
                    found += 1
                else:
                    missed.append(f"{question['text']} -> {key}")
    recall = found / relevant
    print(f"T-MEM-22 recall at 8: {found}/{relevant} = {recall:.3f}; missed: {missed}")
    assert questions == 60
    assert recall >= RECALL_TARGET, missed
