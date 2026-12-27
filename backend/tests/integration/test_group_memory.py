"""What a group leaves in the memory of its members and in its summaries (T-GRP-06; ADR 0090), and that nobody ever
remembers what was written before it came or after it left (T-GRP-17; ADR 0120). On a real database, with a scripted
in-process text runtime."""

import re
from collections.abc import Sequence
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, text

from integration.chats import SECOND, add_second_member, write_message
from integration.chats import Group as Chat
from integration.test_conversations import add_character
from integration.test_memory_invalidation import (
    START,
    SUMMARY,
    ScriptedRuntime,
    memory,
    output,
    queued,
    run,
    start_chat,
    trust_up,
    values,
)
from integration.test_reply_streaming import FakeRuntime, worker_for
from lyrveil.consistency.state import INITIAL_VALUES
from lyrveil.domain.conversations import MemberKey
from lyrveil.domain.errors import ConflictError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.events.hub import EventHub
from lyrveil.jobs.policy import JobKind, JobStatus
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.memory.window import ExtractionSettings
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import memory_extraction as extraction_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.conversations import ConversationService
from lyrveil.services.job_control import JobControlService
from lyrveil.services.memory_extraction import MemoryExtractionService, idle_flush_due, queue_extraction_if_due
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
async def test_a_summary_names_who_was_there_for_its_messages(migrated: Engine) -> None:
    group = Group(migrated)
    tessa = add_character(migrated, "Tessa")

    def change(connection: Connection) -> None:
        assert conversation_repository.add_member(connection, group.conversation_id, tessa)
        conversation_repository.remove_member(connection, group.conversation_id, SECOND)
        write_message(connection, group.conversation_id, tessa, "Ciao, sono Tessa.", to_utc_text(START))

    write(migrated, change)

    async def shown(first: int, last: int) -> str:
        """Summarizes the range and returns the prompt."""
        job = write(migrated, lambda c: queue_resummarize(c, group.queue, group.conversation_id, first, last))
        assert job is not None
        runtime = ScriptedRuntime(SUMMARY.replace("[1, 3]", f"[{first}]"))
        await run(SummaryService(migrated, runtime, queue=group.queue, clock=lambda: START), job)
        return runtime.requests[0].prompt

    before, after = await shown(1, len(TALK)), await shown(len(TALK) + 1, len(TALK) + 1)
    assert "tra Utente e i personaggi Dario Venturi e Chiara Riva." in before
    assert "Messaggi da riassumere:\n" + "\n".join(shown_lines()) in before
    assert "Tessa" not in before
    assert "Tessa: Ciao, sono Tessa." in after
    assert "Chiara" not in after


def _drop_jobs(connection: Connection) -> None:
    connection.execute(text("DELETE FROM generation_jobs"))


class Changing:
    """A group of Dario, Chiara and those who come later, where the user and Dario write in turn: every odd message is
    the user's. Nobody has a job until a test asks."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.chat = Chat(engine, JobQueue(clock=lambda: START))
        self.runtime = ScriptedRuntime()
        self.service = MemoryExtractionService(engine, self.runtime, queue=self.chat.queue, clock=lambda: START)
        self.ids: list[str] = []
        self.edits = 0

    @property
    def id(self) -> str:
        return self.chat.conversation_id

    def talk(self, count: int) -> None:
        def work(connection: Connection) -> None:
            for _ in range(count):
                seq = len(self.ids) + 1
                member = None if seq % 2 else self.chat.first
                self.ids.append(write_message(connection, self.id, member, f"Riga {seq}.", to_utc_text(START)))

        write(self.engine, work)

    def leave(self, member: str) -> None:
        write(self.engine, lambda connection: conversation_repository.remove_member(connection, self.id, member))

    def read_up_to(self, seq: int, *members: str) -> None:
        """Moves the cursors as extractions that found nothing would."""

        def work(connection: Connection) -> None:
            for member in members:
                extraction_repository.advance_cursor(connection, MemberKey(self.id, member), seq)

        write(self.engine, work)

    def edit(self, seq: int) -> list[tuple[str, int, int]]:
        """Changes the message and returns who weighs it again, with the range that each reads."""
        self.edits += 1
        self.chat.messages.edit(self.ids[seq - 1], f"Riga {seq}, versione corretta {self.edits}.")
        return self.weighed_again()

    async def write_again(self, seq: int, content: str) -> list[tuple[str, int, int]]:
        """Does what the user's request of a new version of the message does, to the end, and returns who weighs it
        again, as `edit`."""
        self.chat.messages.regenerate(self.ids[seq - 1])
        runtime = FakeRuntime(lambda _current: content, lambda _prompt: "")
        _, worker = worker_for(self.engine, runtime, EventHub("boot"), queue=self.chat.queue)
        finished = await worker.run_once()
        assert finished is not None
        assert finished.status is JobStatus.COMPLETED
        assert self.chat.shown()[-1] == ("Dario", content)
        return self.weighed_again()

    def weighed_again(self) -> list[tuple[str, int, int]]:
        """Returns who has a re-evaluation, with the range that each reads. No job is left."""
        jobs = queued(self.engine, self.chat.queue, JobKind.MEMORY_REEVALUATION)
        write(self.engine, _drop_jobs)
        return [(self.chat.names[job.character_id], job.payload["from_seq"], job.payload["to_seq"]) for job in jobs]

    def left_seq(self, member: str) -> int | None:
        """Returns the number of the last message that a member of the group, now or before, was there for."""
        chat = read(self.engine, lambda connection: conversation_repository.get(connection, self.id))
        assert chat is not None
        found = chat.member(member)
        assert found is not None
        return found.left_seq

    def due(self) -> list[str]:
        """Returns the names of those that have enough to read while nobody has a job."""

        def work(connection: Connection) -> list[str]:
            _drop_jobs(connection)
            jobs = queue_extraction_if_due(connection, self.chat.queue, self.id, ExtractionSettings())
            _drop_jobs(connection)
            return [self.chat.names[job.character_id] for job in jobs]

        return write(self.engine, work)

    async def reads(
        self, member: str, between: tuple[int, int] | None = None, found: Sequence[dict[str, Any]] = ()
    ) -> tuple[str, list[int]]:
        """Runs the extraction of the member, or the re-evaluation of a range, where the model finds the memories
        `found`, and returns its status and the numbers of the messages that the prompt showed. No job is left."""
        kind = JobKind.MEMORY_EXTRACTION if between is None else JobKind.MEMORY_REEVALUATION
        payload = {} if between is None else {"from_seq": between[0], "to_seq": between[1]}
        job = write(
            self.engine,
            lambda connection: self.chat.queue.enqueue(
                connection, kind, payload, conversation_id=self.id, character_id=member
            ),
        )
        asked = len(self.runtime.requests)
        self.runtime.outputs = [output(list(found))]
        result = await run(self.service, job)
        write(self.engine, _drop_jobs)
        prompts = [request.prompt for request in self.runtime.requests[asked:]]
        return result["status"], [int(seq) for prompt in prompts for seq in re.findall(r"Riga (\d+)", prompt)]


@pytest.mark.anyio
async def test_who_comes_later_never_reads_what_was_written_before(migrated: Engine) -> None:
    group = Changing(migrated)
    group.talk(50)
    tessa = group.chat.join("Tessa")
    group.read_up_to(50, group.chat.first, SECOND)

    assert group.edit(5) == [("Dario", 1, 11), ("Chiara", 1, 11)], "she was not there for it"
    # A job that is there anyway reads nothing for her.
    assert await group.reads(tessa, (1, 11)) == ("nothing_to_extract", [])
    assert values(migrated, "SELECT count(*) FROM memory_extraction_runs") == [(0,)]

    group.talk(10)
    # Neither the messages to read nor those shown before them for context go back beyond her coming.
    assert await group.reads(tessa) == ("completed", list(range(51, 61)))
    assert group.edit(52) == [("Tessa", 51, 58)], "the others have not read it yet"
    group.read_up_to(60, group.chat.first, SECOND)
    assert group.edit(52) == [("Dario", 46, 58), ("Chiara", 46, 58), ("Tessa", 51, 58)]
    assert await group.reads(tessa, (46, 58)) == ("completed", list(range(51, 59)))


@pytest.mark.anyio
async def test_who_left_reads_up_to_its_last_message_and_no_further(migrated: Engine) -> None:
    """It still learns what it was there for, then nothing asks for it again, however long the chat goes on."""
    group = Changing(migrated)
    tessa = group.chat.join("Tessa")
    group.talk(20)
    group.read_up_to(8, group.chat.first, SECOND, tessa)
    group.leave(SECOND)
    group.talk(20)

    assert group.due() == ["Dario", "Chiara", "Tessa"]
    assert await group.reads(SECOND) == ("completed", list(range(7, 21)))
    assert await group.reads(SECOND) == ("nothing_to_extract", [])
    assert group.due() == ["Dario", "Tessa"]
    group.read_up_to(40, group.chat.first, tessa)
    later = START + timedelta(hours=1)
    assert read(migrated, lambda connection: idle_flush_due(connection, ExtractionSettings(), later)) is None

    # What it understood of an older message is weighed again, and only that.
    assert group.edit(18) == [("Dario", 12, 24), ("Chiara", 12, 20), ("Tessa", 12, 24)]
    assert await group.reads(SECOND, (12, 24)) == ("completed", list(range(10, 21))), "two more, for context"
    assert group.edit(25) == [("Dario", 19, 31), ("Tessa", 19, 31)]


@pytest.mark.anyio
@pytest.mark.parametrize("unread", [1, 2, 3])
async def test_who_left_reads_its_last_messages_however_few(migrated: Engine, unread: int) -> None:
    """The goodbye is among them, and no other message will ever come for it. The others wait for more."""
    group = Changing(migrated)
    group.talk(10)
    group.read_up_to(10 - unread, group.chat.first, SECOND)
    later = START + timedelta(hours=1)

    def asked_when_quiet() -> MemberKey | None:
        return read(migrated, lambda connection: idle_flush_due(connection, ExtractionSettings(), later))

    assert asked_when_quiet() is None
    group.leave(SECOND)
    assert asked_when_quiet() == MemberKey(group.id, SECOND)
    # Two more are shown for context.
    assert await group.reads(SECOND) == ("completed", list(range(9 - unread, 11)))
    assert asked_when_quiet() is None


@pytest.mark.anyio
async def test_who_left_never_reads_a_version_written_after_it_left(migrated: Engine) -> None:
    """The new version has the number of a message that it was there for, so it left before that message. What rested on
    the words that the chat no longer shows is lost for it as for the others."""
    group = Changing(migrated)
    tessa = group.chat.join("Tessa")
    group.talk(4)
    kept = memory(kind="narrative_event", content="Scrive la riga quattro.", subject=None, value=None, source_seqs=[4])
    assert await group.reads(SECOND, found=[kept]) == ("completed", [1, 2, 3, 4])
    group.read_up_to(4, group.chat.first, tessa)
    group.leave(SECOND)

    assert await group.write_again(4, "Riga 40.") == [("Dario", 1, 4), ("Tessa", 1, 4)]
    assert group.left_seq(SECOND) == 3
    assert values(migrated, "SELECT status, character_id FROM memories") == [("invalidated", SECOND)]
    # A job that is there anyway reads the rest of what it was there for.
    assert await group.reads(SECOND) == ("nothing_to_extract", [])
    assert await group.reads(SECOND, (1, 4)) == ("completed", [1, 2, 3])

    # The version that it had read, shown again, is not given back to it, and the removal stays.
    older, _ = group.chat.messages.variants(group.ids[3])
    group.chat.messages.activate_variant(group.ids[3], older.id)
    assert group.weighed_again() == [("Dario", 1, 4), ("Tessa", 1, 4)]
    with pytest.raises(ConflictError, match="Ha già fatto parte di questo gruppo"):
        ConversationService(migrated).add_member(group.id, SECOND)


@pytest.mark.anyio
async def test_who_left_reads_what_is_before_a_version_written_after_it_left(migrated: Engine) -> None:
    group = Changing(migrated)
    group.chat.join("Tessa")
    group.talk(5)
    group.read_up_to(2, SECOND)
    group.leave(SECOND)
    # Nobody sees the last message any more, so the one before it can be written again.
    group.chat.messages.delete(group.ids[4])

    assert await group.write_again(4, "Riga 40.") == []
    assert group.left_seq(SECOND) == 3
    assert await group.reads(SECOND) == ("completed", [1, 2, 3]), "two more, for context"
    assert await group.reads(SECOND) == ("nothing_to_extract", [])


def test_who_was_there_for_a_later_message_keeps_its_place(migrated: Engine) -> None:
    group = Changing(migrated)
    group.talk(4)
    group.leave(SECOND)

    def left_after(seq: int) -> int | None:
        """Returns where Chiara left once the message is written again."""
        write(migrated, lambda connection: conversation_repository.leave_before(connection, group.id, seq))
        return group.left_seq(SECOND)

    assert left_after(5) == 4
    assert left_after(2) == 4, "the chat still shows two later messages that she was there for"
    assert left_after(4) == 3
    assert group.left_seq(group.chat.first) is None


def test_a_new_version_stopped_before_its_first_words_changes_nothing_for_who_left(migrated: Engine) -> None:
    """The chat shows the words that it was there for, so it weighs them again and the removal can be undone."""
    group = Changing(migrated)
    group.chat.join("Tessa")
    group.talk(4)
    group.read_up_to(4, SECOND)
    group.leave(SECOND)
    asked = group.chat.messages.regenerate(group.ids[3])
    JobControlService(migrated).cancel(asked.job.id)

    assert group.chat.shown()[-1] == ("Dario", "Riga 4.")
    assert group.left_seq(SECOND) == 4
    assert group.weighed_again() == [("Chiara", 1, 4)], "the others have not read it yet"
    ConversationService(migrated).add_member(group.id, SECOND)
    assert group.left_seq(SECOND) is None


@pytest.mark.anyio
@pytest.mark.parametrize("remembers", [False, True])
async def test_who_was_there_only_for_a_message_written_again(migrated: Engine, remembers: bool) -> None:
    """It was there for nothing that the chat still shows. It leaves a trace only when it has read something there."""
    group = Changing(migrated)
    group.talk(1)
    tessa = group.chat.join("Tessa")
    group.talk(1)
    if remembers:
        assert await group.reads(tessa) == ("completed", [2])
    group.leave(tessa)
    await group.write_again(2, "Riga 20.")

    chat = ConversationService(migrated).get(group.id)
    past = [(member.first_name, member.joined_seq, member.left_seq) for member in chat.past_members]
    assert past == ([("Tessa", 1, 1)] if remembers else [])
    assert await group.reads(tessa) == ("nothing_to_extract", [])
    assert await group.reads(tessa, (1, 2)) == ("nothing_to_extract", [])


@pytest.mark.anyio
async def test_each_window_names_the_group_as_it_was(migrated: Engine) -> None:
    group = Changing(migrated)
    group.talk(12)
    tessa = group.chat.join("Tessa")
    group.leave(SECOND)
    group.talk(12)

    for _ in range(2):
        assert (await group.reads(group.chat.first))[0] == "completed"
    assert (await group.reads(tessa))[0] == "completed"

    # The last such line, after those of the examples.
    first, second, hers = [
        [line for line in request.prompt.splitlines() if line.startswith("Nel gruppo ci sono ")][-1]
        for request in group.runtime.requests
    ]
    assert first == "Nel gruppo ci sono Utente, Dario e Chiara. Estrai i ricordi di Dario."
    # The two messages before the window, shown for context, are from when Chiara was there.
    assert second == "Nel gruppo ci sono Utente, Dario, Chiara e Tessa. Estrai i ricordi di Dario."
    assert hers == "Nel gruppo ci sono Utente, Tessa e Dario. Estrai i ricordi di Tessa."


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
