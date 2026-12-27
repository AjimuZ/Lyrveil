"""The members of a group apart from one another (T-GRP-02, T-GRP-03; ADR 0090): each reads the same messages with its
own cursor and keeps its own memories, episodes and relationship, a changed message is weighed for each of them, the
Memory Studio names the member it asks about, and a group follows the characters it is made of in the list and in a
deletion. Then who comes later and who leaves (T-GRP-17, T-GRP-20; ADR 0120). On a real database, with a scripted
in-process text runtime.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.chats import SECOND, add_second_member, write_message
from integration.test_conversations import add_character
from integration.test_memory_invalidation import (
    CAT,
    CAT_EPISODE,
    CHAT,
    START,
    Clock,
    ScriptedRuntime,
    add_messages,
    memory,
    output,
    queued,
    rows,
    run,
    start_chat,
    state,
    trust_up,
    values,
)
from lyrveil.consistency.state import INITIAL_VALUES
from lyrveil.domain.conversations import Conversation
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import Author
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.main import create_app
from lyrveil.memory.window import ExtractionSettings
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.memory_extraction import MemoryExtractionService, queue_extraction_if_due
from lyrveil.services.messages import MessageService
from lyrveil.settings import Settings

API = "/api/v1"
EDITED = "Piccolo ma luminoso. A casa mi aspetta il mio cane Pippo."


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.fixture
def clock() -> Clock:
    return Clock()


class Group:
    """A group of Dario, the first member, and Chiara, with the seeded messages and one extraction job for each."""

    def __init__(self, engine: Engine, clock: Clock) -> None:
        self.engine = engine
        self.conversation_id = start_chat(engine)
        write(engine, lambda connection: add_second_member(connection, self.conversation_id, to_utc_text(START)))
        [[self.first]] = values(engine, "SELECT character_id FROM conversations")
        self.message_ids = add_messages(engine, self.conversation_id, CHAT)
        self.queue = JobQueue(clock=clock)
        self.runtime = ScriptedRuntime()
        self.service = MemoryExtractionService(engine, self.runtime, queue=self.queue, clock=clock)
        self.messages = MessageService(engine, self.queue, clock=clock)
        self.jobs = self.due()

    def due(self) -> list[Job]:
        """Queues the extraction of each member that is due for one."""
        return write(
            self.engine,
            lambda connection: queue_extraction_if_due(
                connection, self.queue, self.conversation_id, ExtractionSettings()
            ),
        )

    async def extract(self, job: Job, answer: str) -> dict[str, Any]:
        self.runtime.script(answer)
        return await run(self.service, job)

    def cursors(self) -> list[tuple[Any, ...]]:
        sql = "SELECT character_id, last_extracted_seq FROM conversation_members ORDER BY position"
        return values(self.engine, sql)

    def remembered(self) -> set[tuple[Any, ...]]:
        """Returns `(member, content, status)` of every memory of the group."""
        return set(values(self.engine, "SELECT character_id, content, status FROM memories"))


@pytest.mark.anyio
async def test_each_member_reads_the_same_messages_and_keeps_its_own(migrated: Engine, clock: Clock) -> None:
    """The two runs of one window never meet: neither shows the other member's memories, stops the other's run or moves
    its cursor, and what builds trust with one says nothing about the other."""
    group = Group(migrated, clock)
    assert [job.character_id for job in group.jobs] == [group.first, SECOND]
    assert group.due() == [], "each member has its job already"

    first = await group.extract(
        group.jobs[0], output([memory()], episodes=[CAT_EPISODE], relationship_events=[trust_up(5)])
    )
    assert first["status"] == "completed"
    assert group.cursors() == [(group.first, 10), (SECOND, 0)]
    second = await group.extract(
        group.jobs[1], output([memory(), CAT], episodes=[CAT_EPISODE], state=state(emotional_state="Incuriosita"))
    )
    assert second["status"] == "completed", "the same window, read for another member, is another run"
    assert group.cursors() == [(group.first, 10), (SECOND, 10)]

    shown = group.runtime.requests[1].prompt.rsplit("Ricordi esistenti:\n", 1)[1]
    assert "Lavora allo Studio Rossi." not in shown, "what the first member remembers is not the second's to correct"
    assert group.remembered() == {
        (group.first, "Lavora allo Studio Rossi.", "active"),
        (SECOND, "Lavora allo Studio Rossi.", "active"),
        (SECOND, CAT["content"], "active"),
    }
    episodes = values(migrated, "SELECT character_id, status FROM episodic_memories")
    assert sorted(episodes) == sorted([(group.first, "active"), (SECOND, "active")])
    states = {row["character_id"]: row for row in rows(migrated, "SELECT * FROM relationship_states")}
    assert states[group.first]["trust"] > INITIAL_VALUES["trust"]
    assert states[group.first]["emotional_state"] is None
    assert (states[SECOND]["trust"], states[SECOND]["emotional_state"]) == (INITIAL_VALUES["trust"], "Incuriosita")
    runs = values(migrated, "SELECT character_id, from_seq, to_seq FROM memory_extraction_runs ORDER BY rowid")
    assert runs == [(group.first, 1, 10), (SECOND, 1, 10)]

    assert (await group.extract(group.jobs[1], output([])))["status"] == "nothing_to_extract"


@pytest.mark.anyio
async def test_an_edit_is_weighed_for_every_member(migrated: Engine, clock: Clock) -> None:
    """Both rested a memory on the message that changed: each loses its own, and each reads the messages around it
    again, without reaching what the other keeps."""
    group = Group(migrated, clock)
    cat = memory(content=CAT["content"], subject="user.pet", value="Briciola", source_seqs=[3])
    for job in group.jobs:
        await group.extract(job, output([cat]))

    group.messages.edit(group.message_ids[2], EDITED)

    assert {status for _, _, status in group.remembered()} == {"invalidated"}
    again = queued(migrated, group.queue, JobKind.MEMORY_REEVALUATION)
    assert [job.character_id for job in again] == [group.first, SECOND]
    dog = memory(content="Ha un cane di nome Pippo.", subject="user.pet", value="Pippo", source_seqs=[3])
    assert (await group.extract(again[0], output([])))["status"] == "completed"
    assert (await group.extract(again[1], output([dog])))["status"] == "completed"
    assert group.remembered() == {
        (group.first, CAT["content"], "invalidated"),
        (SECOND, CAT["content"], "invalidated"),
        (SECOND, "Ha un cane di nome Pippo.", "active"),
    }
    assert group.cursors() == [(group.first, 10), (SECOND, 10)], "a re-evaluation never moves a cursor"


@pytest.mark.anyio
async def test_the_studio_names_the_member_it_asks_about(migrated: Engine, clock: Clock, settings: Settings) -> None:
    group = Group(migrated, clock)
    await group.extract(group.jobs[0], output([], relationship_events=[trust_up(5)]))
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")
    chat = f"{API}/conversations/{group.conversation_id}"

    def written(character_id: str | None) -> tuple[bool, int]:
        asked = {} if character_id is None else {"character_id": character_id}
        state_of = client.get(f"{chat}/relationship", params=asked)
        history = client.get(f"{chat}/relationship/history", params=asked)
        assert (state_of.status_code, history.status_code) == (200, 200), state_of.text
        return state_of.json()["written"], len(history.json()["items"])

    assert written(None) == written(group.first) == (True, 1)
    assert written(SECOND) == (False, 0), "Chiara has read nothing yet"
    assert client.get(f"{chat}/relationship", params={"character_id": "nobody"}).status_code == 404

    body = {"conversation_id": group.conversation_id, "content": "Marta è mancina."}
    assert client.post(f"{API}/memories", json={**body, "character_id": SECOND}).status_code == 201
    assert group.remembered() == {(SECOND, "Marta è mancina.", "active")}
    assert client.post(f"{API}/memories", json={**body, "character_id": SECOND}).status_code == 409
    assert client.post(f"{API}/memories", json=body).status_code == 201, "the first member did not know it"
    assert client.post(f"{API}/memories", json={**body, "character_id": "nobody"}).status_code == 404


def test_everyone_remembers_what_the_user_wrote_and_a_member_what_it_wrote(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    group = Group(migrated, clock)
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")

    def remember(seq: int, content: str, kind: str) -> dict[str, Any]:
        body = {"content": content, "kind": kind}
        response = client.post(f"{API}/messages/{group.message_ids[seq - 1]}/remember", json=body)
        assert response.status_code == 200, response.text
        answer: dict[str, Any] = response.json()
        return answer

    said = remember(3, "Ha un gatto di nome Briciola.", "user_fact")
    assert (said["created"], said["memory"]["character_id"]) == (True, group.first)
    assert remember(3, "Ha un gatto di nome Briciola.", "user_fact")["created"] is False
    promised = remember(4, "Porterà un gioco a Briciola.", "character_fact")
    assert (promised["created"], promised["memory"]["character_id"]) == (True, group.first)
    assert group.remembered() == {
        (group.first, "Ha un gatto di nome Briciola.", "active"),
        (SECOND, "Ha un gatto di nome Briciola.", "active"),
        (group.first, "Porterà un gioco a Briciola.", "active"),
    }


def test_only_who_was_there_remembers_a_message_on_request(migrated: Engine, clock: Clock, settings: Settings) -> None:
    """T-GRP-17: **Ricorda questo** reaches who has left since, and never who came after the message."""
    group = Group(migrated, clock)
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")
    tessa = add_character(migrated, "Tessa")

    def change(connection: Connection) -> str:
        assert conversation_repository.add_member(connection, group.conversation_id, tessa)
        hers = write_message(connection, group.conversation_id, SECOND, "Suono il violino.", to_utc_text(START))
        conversation_repository.remove_member(connection, group.conversation_id, SECOND)
        return hers

    of_chiara = write(migrated, change)
    [after] = add_messages(migrated, group.conversation_id, [(Author.USER, "Parto per Lecco.")])
    for message_id, content, kind in (
        (group.message_ids[2], "Ha un gatto di nome Briciola.", "user_fact"),
        (of_chiara, "Suona il violino.", "character_fact"),
        (after, "Va a Lecco.", "user_fact"),
    ):
        body = {"content": content, "kind": kind}
        assert client.post(f"{API}/messages/{message_id}/remember", json=body).status_code == 200

    assert group.remembered() == {
        (group.first, "Ha un gatto di nome Briciola.", "active"),
        (SECOND, "Ha un gatto di nome Briciola.", "active"),
        (SECOND, "Suona il violino.", "active"),
        (group.first, "Va a Lecco.", "active"),
        (tessa, "Va a Lecco.", "active"),
    }


def test_a_group_is_listed_with_each_member_and_hidden_with_any(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    group = Group(migrated, clock)
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")

    def listed(**query: str) -> list[str]:
        return [item["id"] for item in client.get(f"{API}/conversations", params=query).json()["items"]]

    assert listed() == listed(character_id=group.first) == listed(character_id=SECOND) == [group.conversation_id]
    archive = text("UPDATE characters SET status = 'archived' WHERE id = :id")
    write(migrated, lambda connection: connection.execute(archive, {"id": SECOND}))
    assert listed() == []
    assert listed(character_id=SECOND) == [group.conversation_id]


@pytest.mark.anyio
async def test_a_deleted_character_takes_its_groups_and_leaves_the_other_chats(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    group = Group(migrated, clock)
    for job in group.jobs:
        await group.extract(job, output([memory()], relationship_events=[trust_up(5)]))
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")
    alone = client.post(f"{API}/conversations", json={"character_id": group.first}).json()["id"]
    preview = client.get(f"{API}/characters/{SECOND}/purge-preview").json()
    assert (preview["conversations"], preview["messages"]) == (1, len(CHAT))

    assert client.post(f"{API}/characters/{SECOND}/purge").status_code == 204

    assert values(migrated, "SELECT id FROM conversations") == [(alone,)]
    assert values(migrated, "SELECT conversation_id, character_id FROM conversation_members") == [(alone, group.first)]
    assert values(migrated, "SELECT id FROM characters") == [(group.first,)]
    for table in ("messages", "memories", "relationship_states", "character_state_history", "memory_extraction_runs"):
        assert values(migrated, f"SELECT count(*) FROM {table}") == [(0,)], table


def test_who_comes_later_and_who_leaves_keep_their_place(migrated: Engine, clock: Clock, settings: Settings) -> None:
    group = Group(migrated, clock)
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")
    tessa, nerea = add_character(migrated, "Tessa"), add_character(migrated, "Nerea")
    last = len(CHAT)

    def chat() -> Conversation:
        found = read(migrated, lambda connection: conversation_repository.get(connection, group.conversation_id))
        assert found is not None
        return found

    def add(character_id: str) -> bool:
        return write(
            migrated,
            lambda connection: conversation_repository.add_member(connection, group.conversation_id, character_id),
        )

    def remove(character_id: str) -> None:
        write(
            migrated,
            lambda connection: conversation_repository.remove_member(connection, group.conversation_id, character_id),
        )

    def listed(**query: str) -> list[str]:
        return [item["id"] for item in client.get(f"{API}/conversations", params=query).json()["items"]]

    assert chat().past_members == ()
    assert [add(tessa), add(tessa), add(SECOND)] == [True, False, False]
    assert chat().member_ids == (group.first, SECOND, tessa)
    assert [(m.position, m.joined_seq, m.left_seq) for m in chat().members] == [
        (0, 0, None),
        (1, 0, None),
        (2, last, None),
    ]
    # What was written before she came is not hers to remember.
    assert group.cursors() == [(group.first, 0), (SECOND, 0), (tessa, last)]

    add_messages(migrated, group.conversation_id, [(Author.USER, "Ciao Tessa.")])
    remove(tessa)
    assert chat().member_ids == (group.first, SECOND)
    assert [(m.character_id, m.position, m.left_seq) for m in chat().past_members] == [(tessa, 2, last + 1)]
    assert listed(character_id=tessa) == []
    assert listed(character_id=tessa, include_past="true") == [group.conversation_id]
    archive = text("UPDATE characters SET status = 'archived' WHERE id = :id")
    write(migrated, lambda connection: connection.execute(archive, {"id": tessa}))
    assert listed() == [group.conversation_id], "who left hides the chat no more"

    # Nobody has written since, so the removal is undone. After a message it is final.
    assert add(tessa) is True
    assert (chat().past_members, group.cursors()[2]) == ((), (tessa, last))
    remove(tessa)
    add_messages(migrated, group.conversation_id, [(Author.USER, "Ci siete?")])
    assert add(tessa) is False
    assert [member.left_seq for member in chat().past_members] == [last + 1]
    # Her place stays hers.
    assert add(nerea) is True
    assert [(m.character_id, m.position, m.joined_seq) for m in chat().members][2:] == [(nerea, 3, last + 2)]

    # Her messages would be in the group, so it goes with her.
    preview = client.get(f"{API}/characters/{tessa}/purge-preview").json()
    assert (preview["conversations"], preview["messages"]) == (1, last + 2)
    assert client.post(f"{API}/characters/{tessa}/purge").status_code == 204
    assert values(migrated, "SELECT id FROM conversations") == []


def test_who_was_there_for_no_message_is_not_tied_to_the_group(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """T-GRP-18: a character added by mistake is as if it had never been added, unless the user wrote a memory for it
    in that chat."""
    group = Group(migrated, clock)
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")
    tessa = add_character(migrated, "Tessa")
    members = f"{API}/conversations/{group.conversation_id}/members"

    def purged_with_it() -> tuple[int, int]:
        preview = client.get(f"{API}/characters/{tessa}/purge-preview").json()
        return preview["conversations"], preview["messages"]

    assert client.post(members, json={"character_id": tessa}).status_code == 201
    assert purged_with_it() == (1, len(CHAT))
    assert client.delete(f"{members}/{tessa}").json()["past_members"] == []
    assert purged_with_it() == (0, 0)
    assert group.cursors() == [(group.first, 0), (SECOND, 0)]

    # Nothing says that she was there, so she can come after a message too.
    add_messages(migrated, group.conversation_id, [(Author.USER, "Ci siete?")])
    back = client.post(members, json={"character_id": tessa}).json()["members"][2]
    assert (back["place"], back["joined_seq"], back["left_seq"]) == (2, len(CHAT) + 1, None)

    body = {"content": "Ha una barca a vela.", "kind": "user_fact", "importance": 3, "character_id": tessa}
    created = client.post(f"{API}/memories", json={"conversation_id": group.conversation_id, **body})
    assert created.status_code == 201, created.text
    [past] = client.delete(f"{members}/{tessa}").json()["past_members"]
    assert (past["character_id"], past["joined_seq"], past["left_seq"]) == (tessa, len(CHAT) + 1, len(CHAT) + 1)
    assert purged_with_it() == (1, len(CHAT) + 1), "what the user wrote for her is there"
