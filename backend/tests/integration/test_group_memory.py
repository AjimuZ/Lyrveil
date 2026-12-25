"""What a group leaves in the memory of its members and in its summaries (T-GRP-06; ADR 0090). On a real database, with
a scripted in-process text runtime."""

from typing import Any

import pytest
from sqlalchemy import Connection, Engine, text

from integration.chats import SECOND, add_second_member, write_message
from integration.test_memory_invalidation import (
    START,
    SUMMARY,
    ScriptedRuntime,
    memory,
    output,
    run,
    start_chat,
    trust_up,
    values,
)
from lyrveil.consistency.state import INITIAL_VALUES
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import write
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.memory_extraction import MemoryExtractionService
from lyrveil.services.summaries import SummaryService, queue_resummarize

# Who writes, by the first name that the prompts show, and what.
TALK = (
    ("Utente", "Chi viene al lago domenica?"),
    ("Chiara", "Io no, domenica lavoro al bar."),
    ("Dario", "Io vengo, e porto il violino. Lo suono da anni."),
    ("Utente", "Chiara, da oggi per me hai i capelli blu! Io vengo in autobus, non ho la patente."),
    ("Chiara", "Blu, affare fatto. E mi fido di te, Dario."),
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


class Group:
    """A group of Dario, the first member, and Chiara, that has written TALK."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.conversation_id = start_chat(engine)
        now = to_utc_text(START)
        [[self.first]] = values(engine, "SELECT character_id FROM conversations")
        ids = {"Utente": None, "Dario": self.first, "Chiara": SECOND}

        def fill(connection: Connection) -> None:
            add_second_member(connection, self.conversation_id, now)
            for name, content in TALK:
                write_message(connection, self.conversation_id, ids[name], content, now)

        write(engine, fill)
        self.queue = JobQueue(clock=lambda: START)

    async def extract(self, member: str, answer: str) -> tuple[dict[str, Any], str]:
        """Runs the extraction of `member` with what the model answers, and returns its result and its prompt."""
        runtime = ScriptedRuntime(answer)
        service = MemoryExtractionService(self.engine, runtime, queue=self.queue, clock=lambda: START)

        def enqueue(connection: Connection) -> Any:
            return self.queue.enqueue(
                connection,
                JobKind.MEMORY_EXTRACTION,
                {},
                conversation_id=self.conversation_id,
                character_id=member,
            )

        result = await run(service, write(self.engine, enqueue))
        return result, runtime.requests[0].prompt


def shown_lines() -> list[str]:
    return [f"[{seq}] {name}: {content}" for seq, (name, content) in enumerate(TALK, 1)]


@pytest.mark.anyio
async def test_a_member_keeps_its_own_words_apart_from_those_of_the_others(migrated: Engine) -> None:
    """The model takes Chiara for the user and for Dario, and asks Dario to change in her place: code puts each word
    back under who said it. The user's own fact is stored as always."""
    group = Group(migrated)
    confused = output(
        [
            memory(content="Lavora in un bar.", value="bar", source_seqs=[2]),
            memory(
                kind="identity_candidate",
                content="Ha i capelli blu.",
                subject="character.appearance",
                value="blu",
                source_seqs=[4, 5],
            ),
            memory(kind="character_fact", content="Dario suona il violino.", subject=None, value=None, source_seqs=[3]),
            memory(content="Non ha la patente.", subject="user.license", value="nessuna", source_seqs=[4]),
        ],
        relationship_events=[trust_up(5)],
    )

    result, prompt = await group.extract(group.first, confused)

    assert (result["status"], result["memories_added"], result["dropped_items"]) == ("completed", 3, 2)
    lines = prompt.splitlines()
    assert [line for line in lines if line in shown_lines()] == shown_lines(), "each line has the name of who wrote it"
    assert "Nel gruppo ci sono Utente, Dario e Chiara. Estrai i ricordi di Dario." in lines
    stored = values(
        migrated, "SELECT content, kind, provenance, subject_key, character_id FROM memories ORDER BY rowid"
    )
    assert stored == [
        ("Chiara: Lavora in un bar.", "narrative_event", "fictional", None, group.first),
        ("Dario suona il violino.", "character_fact", "fictional", None, group.first),
        ("Non ha la patente.", "user_fact", "stated", "user.license", group.first),
    ]
    trust = values(migrated, "SELECT trust FROM relationship_states WHERE character_id = :id", id=group.first)
    assert trust in ([], [(INITIAL_VALUES["trust"],)]), "what Chiara says to Dario is not between him and the user"
    assert values(migrated, "SELECT prompt_version FROM memory_extraction_runs") == [("extraction.v5.group.v1",)]


@pytest.mark.anyio
async def test_the_same_change_is_a_proposal_for_the_one_it_was_asked_of(migrated: Engine) -> None:
    group = Group(migrated)
    blue = memory(
        kind="identity_candidate",
        content="Chiara ha i capelli blu.",
        subject="character.appearance",
        value="blu",
        source_seqs=[4],
    )
    violin = memory(kind="character_fact", content="Suona il violino.", subject=None, value=None, source_seqs=[3])

    result, prompt = await group.extract(SECOND, output([blue, violin]))

    assert (result["memories_added"], result["dropped_items"]) == (2, 0)
    assert "e il personaggio Chiara Riva e ne estrai i ricordi di Chiara." in prompt
    assert values(migrated, "SELECT content, kind, character_id FROM memories ORDER BY rowid") == [
        ("Chiara ha i capelli blu.", "identity_candidate", SECOND),
        ("Dario: Suona il violino.", "narrative_event", SECOND),
    ]


@pytest.mark.anyio
async def test_the_one_summary_of_a_group_names_everybody(migrated: Engine) -> None:
    group = Group(migrated)
    job = write(
        migrated, lambda connection: queue_resummarize(connection, group.queue, group.conversation_id, 1, len(TALK))
    )
    assert job is not None
    runtime = ScriptedRuntime(SUMMARY)

    result = await run(SummaryService(migrated, runtime, queue=group.queue, clock=lambda: START), job)

    assert result["status"] == "completed"
    prompt = runtime.requests[0].prompt
    assert "una chat di gruppo tra Utente e i personaggi Dario Venturi e Chiara Riva." in prompt
    assert "Messaggi da riassumere:\n" + "\n".join(shown_lines()) in prompt
    stored = values(migrated, "SELECT prompt_version, from_seq, to_seq FROM conversation_summaries")
    assert stored == [("summary.v1.group.v1", 1, len(TALK))]


@pytest.mark.anyio
async def test_a_chat_with_one_character_keeps_its_prompt_and_its_rule(migrated: Engine) -> None:
    """Without another member nothing is moved: guard 1 alone judges what rests on the character's words."""
    group = Group(migrated)

    def leave_one(connection: Connection) -> None:
        connection.execute(text("DELETE FROM conversation_members WHERE character_id = :id"), {"id": SECOND})

    write(migrated, leave_one)
    result, prompt = await group.extract(group.first, output([memory(content="Suona il violino.", source_seqs=[3])]))

    assert result["memories_added"] == 1
    assert "gruppo" not in prompt.splitlines()[0]
    assert "Regole del gruppo" not in prompt
    assert values(migrated, "SELECT content, kind, provenance FROM memories") == [
        ("Suona il violino.", "user_fact", "inferred")
    ]
    assert values(migrated, "SELECT prompt_version FROM memory_extraction_runs") == [("extraction.v5",)]
