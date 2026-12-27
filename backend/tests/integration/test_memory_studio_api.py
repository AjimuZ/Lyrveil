"""The Memory Studio routes (P04.9a) over memories, episodes, summaries and the relationship state that the real
extraction pipeline wrote, on a real database: the list with its filters and pages, one memory with its sources and
history, lock, confirm, edit (T-MEM-08), delete, a labeled contradiction (T-MEM-11), what is left of it when one side is
deleted and the user's choice in it (T-MEM-26), a manual memory, **Ricorda questo** on a message (T-MEM-34), and the
episodes, checkpoints, state and change log with their sources.
"""

import json
from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_memory_extraction import START, VALID, Chat, Clock, add_message, memory, output, start_chat
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import Author
from lyrveil.jobs.scheduler import read, write
from lyrveil.main import create_app
from lyrveil.persistence import summaries
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings

API = "/api/v1"
EMPLOYER = "Lavora allo Studio Rossi."
BIANCHI = "Lavora allo Studio Bianchi."
VERDI = "Lavora da Verdi & Co."
RETIRED = "È in pensione."
CAT = "Ha un gatto di nome Briciola."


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


def client_for(settings: Settings, engine: Engine) -> TestClient:
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def character_of(engine: Engine, conversation_id: str) -> str:
    return read(
        engine,
        lambda connection: str(
            connection.execute(
                text("SELECT character_id FROM conversations WHERE id = :id"), {"id": conversation_id}
            ).scalar_one()
        ),
    )


def memories_of(client: TestClient, character_id: str, **query: Any) -> list[dict[str, Any]]:
    response = client.get(f"{API}/memories", params={"character_id": character_id, **query})
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def by_content(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    return {item["content"]: item for item in items}


async def next_window(chat: Chat, clock: Clock, content: str, **fields: Any) -> None:
    """Runs the chat's next window, a minute later, with one memory said in the user's new message."""
    clock.now += timedelta(minutes=1)
    await chat.extract(
        output([memory(content=content, source_seqs=[len(chat.message_ids) + 1], **fields)]),
        (Author.USER, "Forse lavoro altrove, non ne sono più sicura."),
        (Author.CHARACTER, "Non ti seguo più."),
    )


async def chat_in_doubt(engine: Engine, clock: Clock) -> Chat:
    """Returns a chat whose second window contradicts the first: EMPLOYER and BIANCHI are both `uncertain` in one
    conflict group, EMPLOYER at version 2."""
    chat = Chat(engine, clock)
    await chat.extract(output([memory()]))
    await next_window(chat, clock, BIANCHI, relation="contradiction", target_ref="E1", value="Studio Bianchi")
    return chat


def revisions_of(client: TestClient, memory_id: str) -> list[tuple[int, str, str]]:
    """Returns `(version, actor, reason)` of each revision of the memory, newest first."""
    items = client.get(f"{API}/memories/{memory_id}/revisions").json()["items"]
    return [(item["version"], item["actor"], item["reason"]) for item in items]


def doubts_of(client: TestClient, character_id: str, **query: Any) -> list[dict[str, Any]]:
    response = client.get(f"{API}/memories/conflicts", params={"character_id": character_id, **query})
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def resolve(client: TestClient, memory: dict[str, Any], keep: list[str], refute: list[str]) -> int:
    """Settles the doubt of `memory` and returns the status of the answer."""
    response = client.post(f"{API}/memories/{memory['id']}/resolve", json={"keep": keep, "refute": refute})
    status: int = response.status_code
    return status


def remember(client: TestClient, message_id: str, content: str, kind: str = "user_fact") -> dict[str, Any]:
    """**Ricorda questo** on the message: returns the answer, `created` with the memory."""
    response = client.post(f"{API}/messages/{message_id}/remember", json={"content": content, "kind": kind})
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def written(engine: Engine) -> list[Any]:
    """Returns every row that settling a doubt or remembering a message can change."""

    def load(connection: Connection) -> list[Any]:
        tables = ("memories", "memory_revisions", "memory_tombstones")
        return [connection.execute(text(f"SELECT * FROM {table} ORDER BY id")).all() for table in tables]

    return read(engine, load)


@pytest.mark.anyio
async def test_the_list_filters_pages_and_shows_one_memory_with_its_source_and_history(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    chat = Chat(migrated, clock)
    await chat.extract(VALID)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)

    found = by_content(memories_of(client, character_id))
    assert set(found) == {EMPLOYER, CAT, "Questa settimana è molto stanca."}
    employer, cat = found[EMPLOYER], found[CAT]
    assert (employer["provenance"], employer["confidence"], employer["source_count"]) == ("stated", 0.95, 1)
    assert (cat["provenance"], cat["confidence"], cat["source_count"]) == ("inferred", 0.6, 2)
    assert by_content(memories_of(client, character_id, provenance="inferred")).keys() == {CAT}
    assert by_content(memories_of(client, character_id, q="Briciola")).keys() == {CAT}
    assert memories_of(client, character_id, q="e") == [], "text with no searchable word matches nothing"
    assert memories_of(client, character_id, status="superseded") == []
    assert memories_of(client, character_id, conversation_id=new_id()) == []
    first = client.get(f"{API}/memories", params={"character_id": character_id, "limit": 2}).json()
    rest = client.get(f"{API}/memories", params={"character_id": character_id, "cursor": first["next_cursor"]}).json()
    assert (len(first["items"]), len(rest["items"]), rest["next_cursor"]) == (2, 1, None)
    assert {item["id"] for item in first["items"] + rest["items"]} == {item["id"] for item in found.values()}
    assert client.get(f"{API}/memories", params={"character_id": character_id, "cursor": "x"}).status_code == 422
    assert client.get(f"{API}/memories", params={"character_id": new_id()}).status_code == 404

    detail = client.get(f"{API}/memories/{employer['id']}").json()
    [source] = detail["sources"]
    assert (source["message_id"], source["seq"], source["author"], source["valid"]) == (
        chat.message_ids[0],
        1,
        "user",
        True,
    )
    assert source["excerpt"].startswith("Ciao! Oggi ho iniziato")
    assert detail["conflict"] == []

    locked = client.post(f"{API}/memories/{employer['id']}/lock").json()
    assert (locked["locked"], locked["version"]) == (True, 1), "a lock writes no revision"
    assert by_content(memories_of(client, character_id, locked=True)).keys() == {EMPLOYER}
    assert client.post(f"{API}/memories/{employer['id']}/unlock").json()["locked"] is False

    edited = client.patch(
        f"{API}/memories/{employer['id']}", json={"content": "Lavora da Verdi & Co.", "importance": 5}
    ).json()
    assert (edited["content"], edited["version"], edited["importance"]) == ("Lavora da Verdi & Co.", 2, 5)
    [revision] = client.get(f"{API}/memories/{employer['id']}/revisions").json()["items"]
    assert (revision["version"], revision["actor"], revision["reason"], revision["content"]) == (
        1,
        "user",
        "edit",
        EMPLOYER,
    ), "T-MEM-08: an edit shows a new revision with the text it replaced"
    assert client.patch(f"{API}/memories/{employer['id']}", json={"content": CAT}).status_code == 409
    assert client.patch(f"{API}/memories/{employer['id']}", json={"importance": 9}).status_code == 422

    confirmed = client.post(f"{API}/memories/{cat['id']}/confirm").json()
    assert (confirmed["provenance"], confirmed["confidence"], confirmed["version"]) == ("user_confirmed", 1.0, 2)
    [confirm] = client.get(f"{API}/memories/{cat['id']}/revisions").json()["items"]
    assert (confirm["reason"], confirm["provenance"], confirm["confidence"]) == ("confirm", "inferred", 0.6)
    assert client.post(f"{API}/memories/{cat['id']}/confirm").json()["version"] == 2, "confirming twice changes nothing"

    assert client.delete(f"{API}/memories/{cat['id']}").status_code == 204
    assert client.get(f"{API}/memories/{cat['id']}").status_code == 404
    assert client.delete(f"{API}/memories/{cat['id']}").status_code == 404
    assert CAT not in by_content(memories_of(client, character_id))


@pytest.mark.anyio
async def test_an_unresolved_contradiction_is_labeled_in_both_memories(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """T-MEM-11: both memories are `uncertain` in one conflict group, each lists the other, and the history says why."""
    chat = Chat(migrated, clock)
    await chat.extract(output([memory()]))
    await chat.extract(
        output(
            [
                memory(
                    relation="contradiction",
                    target_ref="E1",
                    content="Lavora allo Studio Bianchi.",
                    value="Studio Bianchi",
                    source_seqs=[11],
                )
            ]
        ),
        (Author.USER, "Mi ha preso lo Studio Bianchi, credo. O era Rossi?"),
        (Author.CHARACTER, "Non ti seguo più."),
    )
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)

    doubtful = by_content(memories_of(client, character_id, status="uncertain"))
    rossi, bianchi = doubtful[EMPLOYER], doubtful["Lavora allo Studio Bianchi."]
    assert rossi["conflict_group_id"] is not None
    assert rossi["conflict_group_id"] == bianchi["conflict_group_id"]
    assert [peer["id"] for peer in client.get(f"{API}/memories/{rossi['id']}").json()["conflict"]] == [bianchi["id"]]
    assert [peer["id"] for peer in client.get(f"{API}/memories/{bianchi['id']}").json()["conflict"]] == [rossi["id"]]
    [revision] = client.get(f"{API}/memories/{rossi['id']}/revisions").json()["items"]
    assert (revision["reason"], revision["actor"], revision["status"]) == ("contradiction", "extraction", "active")


@pytest.mark.anyio
async def test_deleting_one_side_of_a_contradiction_frees_the_other(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """The last memory of a conflict group is no longer contradicted, so it is in use without doubt again."""
    chat = await chat_in_doubt(migrated, clock)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    found = by_content(memories_of(client, character_id))

    assert client.delete(f"{API}/memories/{found[BIANCHI]['id']}").status_code == 204

    [rossi] = memories_of(client, character_id)
    assert (rossi["content"], rossi["status"], rossi["conflict_group_id"]) == (EMPLOYER, "active", None)
    assert (rossi["subject_key"], rossi["provenance"], rossi["version"]) == ("user.employer", "stated", 3)
    assert revisions_of(client, rossi["id"]) == [
        (2, "consistency", "conflict_cleared"),
        (1, "extraction", "contradiction"),
    ]


@pytest.mark.anyio
async def test_deleting_a_memory_leaves_the_others_in_doubt_when_they_still_are(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """Two memories left in the group still contradict each other, a locked one is never changed, and one whose
    subject has another value in use would break guard 3."""
    chat = await chat_in_doubt(migrated, clock)
    await next_window(chat, clock, VERDI, relation="contradiction", target_ref="E1", value="Verdi & Co")
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    found = by_content(memories_of(client, character_id, status="uncertain"))
    assert found.keys() == {EMPLOYER, BIANCHI, VERDI}

    assert client.delete(f"{API}/memories/{found[VERDI]['id']}").status_code == 204
    assert by_content(memories_of(client, character_id, status="uncertain")).keys() == {EMPLOYER, BIANCHI}

    client.post(f"{API}/memories/{found[EMPLOYER]['id']}/lock")
    before = revisions_of(client, found[EMPLOYER]["id"])
    assert client.delete(f"{API}/memories/{found[BIANCHI]['id']}").status_code == 204
    [rossi] = memories_of(client, character_id)
    assert (rossi["status"], rossi["conflict_group_id"] is not None) == ("uncertain", True)
    assert revisions_of(client, rossi["id"]) == before

    other = await chat_in_doubt(migrated, clock)
    await next_window(other, clock, VERDI, value="Verdi & Co")
    character_id = character_of(migrated, other.conversation_id)
    found = by_content(memories_of(client, character_id))
    assert (found[VERDI]["status"], found[EMPLOYER]["status"]) == ("active", "uncertain")
    assert client.delete(f"{API}/memories/{found[BIANCHI]['id']}").status_code == 204
    assert by_content(memories_of(client, character_id))[EMPLOYER]["status"] == "uncertain"


@pytest.mark.anyio
async def test_the_user_keeps_one_side_of_a_contradiction(migrated: Engine, clock: Clock, settings: Settings) -> None:
    """T-MEM-26: the doubt shows both memories with their sources; the kept one becomes confirmed and in use, the
    other `contradicted` with its text, and each has one more revision by the user."""
    chat = await chat_in_doubt(migrated, clock)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)

    [doubt] = doubts_of(client, character_id)
    assert doubt["conversation_id"] == chat.conversation_id
    rossi, bianchi = doubt["memories"]
    assert (rossi["content"], bianchi["content"]) == (EMPLOYER, BIANCHI)
    assert [[source["seq"] for source in memory["sources"]] for memory in doubt["memories"]] == [[1], [11]]
    assert resolve(client, rossi, keep=[bianchi["id"]], refute=[rossi["id"]]) == 204

    settled = by_content(memories_of(client, character_id))
    kept, refuted = settled[BIANCHI], settled[EMPLOYER]
    assert (kept["status"], kept["provenance"], kept["confidence"]) == ("active", "user_confirmed", 1.0)
    assert (kept["conflict_group_id"], kept["subject_key"], kept["value_text"]) == (
        None,
        "user.employer",
        "Studio Bianchi",
    )
    assert (refuted["status"], refuted["conflict_group_id"], refuted["provenance"]) == ("contradicted", None, "stated")
    assert refuted["valid_to"] is not None
    assert revisions_of(client, kept["id"]) == [(1, "user", "resolve_kept")]
    assert revisions_of(client, refuted["id"]) == [
        (2, "user", "resolve_refuted"),
        (1, "extraction", "contradiction"),
    ]
    assert doubts_of(client, character_id) == []


@pytest.mark.anyio
async def test_the_user_keeps_every_memory_of_a_doubt(migrated: Engine, clock: Clock, settings: Settings) -> None:
    """T-MEM-26, both true: memories with two values of one subject lose the subject, which would let only one of
    them into a prompt, and their index follows; memories of different subjects keep theirs."""
    chat = await chat_in_doubt(migrated, clock)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    [doubt] = doubts_of(client, character_id)
    ids = [memory["id"] for memory in doubt["memories"]]
    assert len(memories_of(client, character_id, q="employer")) == 2, "the subject is searchable"

    assert resolve(client, doubt["memories"][0], keep=ids, refute=[]) == 204

    settled = memories_of(client, character_id)
    assert {memory["id"] for memory in settled} == set(ids)
    assert {(memory["status"], memory["subject_key"], memory["value_text"]) for memory in settled} == {
        ("active", None, None)
    }
    assert memories_of(client, character_id, q="employer") == []
    assert by_content(memories_of(client, character_id, q="bianchi")).keys() == {BIANCHI}
    history = client.get(f"{API}/memories/{ids[0]}/revisions").json()["items"]
    assert (history[0]["subject"], history[0]["value"]) == ("user.employer", "Studio Rossi")

    other = Chat(migrated, clock)
    await other.extract(output([memory()]))
    fields = {"subject": "user.status", "value": "in pensione"}
    await next_window(other, clock, RETIRED, relation="contradiction", target_ref="E1", **fields)
    character_id = character_of(migrated, other.conversation_id)
    [doubt] = doubts_of(client, character_id)
    assert resolve(client, doubt["memories"][0], keep=[item["id"] for item in doubt["memories"]], refute=[]) == 204
    subjects = {item["content"]: item["subject_key"] for item in memories_of(client, character_id, status="active")}
    assert subjects == {EMPLOYER: "user.employer", RETIRED: "user.status"}


@pytest.mark.anyio
async def test_no_memory_of_a_doubt_is_true(migrated: Engine, clock: Clock, settings: Settings) -> None:
    """T-MEM-26: a choice that keeps nothing refutes every memory of the doubt, and none is left in use."""
    chat = await chat_in_doubt(migrated, clock)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    [doubt] = doubts_of(client, character_id)

    ids = [memory["id"] for memory in doubt["memories"]]
    assert resolve(client, doubt["memories"][0], keep=[], refute=ids) == 204

    settled = memories_of(client, character_id)
    assert {memory["id"] for memory in settled} == set(ids)
    assert {(memory["status"], memory["conflict_group_id"]) for memory in settled} == {("contradicted", None)}
    assert doubts_of(client, character_id) == []


@pytest.mark.anyio
@pytest.mark.parametrize("true_one", [EMPLOYER, BIANCHI])
async def test_a_doubt_with_a_locked_memory_can_be_settled_either_way(
    migrated: Engine, clock: Clock, settings: Settings, true_one: str
) -> None:
    """T-MEM-26: a locked memory joins no conflict group, but the doubt shows it beside the one it left uncertain, and
    the user may refute it, since a lock only stops automation."""
    chat = Chat(migrated, clock)
    await chat.extract(output([memory()]))
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    [locked] = memories_of(client, character_id)
    client.post(f"{API}/memories/{locked['id']}/lock")
    await next_window(chat, clock, BIANCHI, relation="contradiction", target_ref="E1", value="Studio Bianchi")

    [doubt] = doubts_of(client, character_id)
    rossi, bianchi = doubt["memories"]
    assert (rossi["status"], rossi["locked"], rossi["conflict_group_id"]) == ("active", True, None)
    assert (bianchi["status"], bianchi["needs_review"], bianchi["conflict_group_id"]) == ("uncertain", True, None)
    keep = [memory["id"] for memory in doubt["memories"] if memory["content"] == true_one]
    refute = [memory["id"] for memory in doubt["memories"] if memory["content"] != true_one]
    assert resolve(client, bianchi, keep, refute) == 204

    settled = by_content(memories_of(client, character_id))
    assert {content: memory["status"] for content, memory in settled.items()} == {
        EMPLOYER: "active" if true_one == EMPLOYER else "contradicted",
        BIANCHI: "active" if true_one == BIANCHI else "contradicted",
    }
    assert settled[EMPLOYER]["locked"] is True
    assert settled[BIANCHI]["needs_review"] is False
    assert doubts_of(client, character_id) == []


@pytest.mark.anyio
@pytest.mark.parametrize("true", [True, False])
async def test_a_memory_alone_in_doubt_is_accepted_or_refuted(
    migrated: Engine, clock: Clock, settings: Settings, true: bool
) -> None:
    """T-MEM-26: nothing tells which locked memory an uncertain one of another subject contradicts, so it is alone in
    its doubt, also without the locked memory that has another value of its own subject, and the choice changes it
    only."""
    chat = Chat(migrated, clock)
    await chat.extract(output([memory()]))
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    [locked] = memories_of(client, character_id)
    client.post(f"{API}/memories/{locked['id']}/lock")
    fields = {"subject": "user.status", "value": "in pensione"}
    await next_window(chat, clock, RETIRED, relation="contradiction", target_ref="E1", **fields)
    body = {"conversation_id": chat.conversation_id, "content": "È iscritta a teatro.", "kind": "user_fact"}
    unrelated = client.post(f"{API}/memories", json=body).json()["id"]
    client.patch(f"{API}/memories/{unrelated}", json={"subject": "user.status", "value": "iscritta a teatro"})
    client.post(f"{API}/memories/{unrelated}/lock")

    [doubt] = doubts_of(client, character_id)
    [retired] = doubt["memories"]
    assert retired["content"] == RETIRED
    ids = [retired["id"]]
    assert resolve(client, retired, keep=ids if true else [], refute=[] if true else ids) == 204

    settled = by_content(memories_of(client, character_id))
    assert (settled[RETIRED]["status"], settled[RETIRED]["needs_review"]) == (
        "active" if true else "contradicted",
        False,
    )
    assert (settled[EMPLOYER]["status"], settled[EMPLOYER]["version"]) == ("active", 1)
    assert (settled[body["content"]]["status"], settled[body["content"]]["subject_key"]) == ("active", "user.status")
    assert doubts_of(client, character_id) == []


@pytest.mark.anyio
async def test_a_choice_on_an_old_page_or_with_a_bad_body_writes_nothing(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """T-MEM-26: the choice names every memory of the doubt as it is now, or it is refused whole."""
    chat = await chat_in_doubt(migrated, clock)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    [shown] = doubts_of(client, character_id)
    rossi, bianchi = shown["memories"]
    await next_window(chat, clock, VERDI, relation="contradiction", target_ref="E1", value="Verdi & Co")
    before = written(migrated)

    assert resolve(client, rossi, keep=[rossi["id"]], refute=[bianchi["id"]]) == 409, "a third memory arrived"
    assert resolve(client, rossi, keep=[rossi["id"]], refute=[]) == 409, "one memory is not named"
    assert resolve(client, rossi, keep=[], refute=[]) == 422
    assert resolve(client, rossi, keep=[rossi["id"]], refute=[rossi["id"], bianchi["id"]]) == 422
    assert resolve(client, {"id": new_id()}, keep=[rossi["id"]], refute=[bianchi["id"]]) == 404
    note = {"keep": [rossi["id"]], "refute": [bianchi["id"]], "note": "x"}
    assert client.post(f"{API}/memories/{rossi['id']}/resolve", json=note).status_code == 422
    assert written(migrated) == before

    [doubt] = doubts_of(client, character_id)
    ids = [memory["id"] for memory in doubt["memories"]]
    assert len(ids) == 3
    assert resolve(client, rossi, keep=ids[:1], refute=ids[1:]) == 204
    after = written(migrated)
    assert resolve(client, rossi, keep=ids[:1], refute=ids[1:]) == 409, "already settled"
    assert written(migrated) == after


@pytest.mark.anyio
async def test_the_doubts_are_those_of_the_character_and_of_the_chosen_chat(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    chat = await chat_in_doubt(migrated, clock)
    other = await chat_in_doubt(migrated, clock)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)

    [doubt] = doubts_of(client, character_id)
    assert doubts_of(client, character_id, conversation_id=chat.conversation_id) == [doubt]
    assert doubts_of(client, character_id, conversation_id=other.conversation_id) == []
    assert client.get(f"{API}/memories/conflicts", params={"character_id": new_id()}).status_code == 404

    candidate = "UPDATE memories SET kind = 'identity_candidate' WHERE id = :id"
    write(migrated, lambda connection: connection.execute(text(candidate), {"id": doubt["memories"][1]["id"]}))
    [left] = doubts_of(client, character_id)
    assert [memory["content"] for memory in left["memories"]] == [EMPLOYER], "a proposal contradicts nothing"


@pytest.mark.anyio
async def test_episodes_the_relationship_and_summaries_show_their_sources(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    chat = Chat(migrated, clock)
    named = json.loads(VALID)
    named["state"]["current_topic"] = "il nuovo lavoro"
    await chat.extract(json.dumps(named, ensure_ascii=False))
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)

    episodes = client.get(f"{API}/episodes", params={"character_id": character_id}).json()["items"]
    [episode] = episodes
    assert (episode["title"], episode["participants"], episode["importance"]) == (
        "Primo giorno allo Studio Rossi",
        ["Utente", "Dario"],
        3,
    )
    assert [source["seq"] for source in episode["sources"]] == [1, 2]
    found = client.get(f"{API}/episodes", params={"character_id": character_id, "q": "giorno"}).json()["items"]
    assert [item["title"] for item in found] == [episode["title"]]
    assert client.get(f"{API}/episodes", params={"character_id": character_id, "q": "gatto"}).json()["items"] == []
    assert client.get(f"{API}/episodes", params={"character_id": new_id()}).status_code == 404

    state = client.get(f"{API}/conversations/{chat.conversation_id}/relationship").json()
    assert state["written"] is True
    assert (state["values"]["trust"], state["bands"]["trust"]) == (22, "è prudente con te")
    assert state["current_topic"] == "il nuovo lavoro", "read from the run, not from the state row"
    assert state["description"] == ("vi siete appena conosciuti, è prudente con te, parla poco di sé, nessuna tensione")
    assert [event["title"] for event in state["recent_events"]] == [episode["title"]]
    assert set(state["values"]) == {"familiarity", "trust", "confidence", "tension"}
    [change] = client.get(f"{API}/conversations/{chat.conversation_id}/relationship/history").json()["items"]
    assert (change["event_kind"], change["dimension"], change["reason"], change["status"]) == (
        "relationship_change",
        "trust",
        "Si confida.",
        "applied",
    )
    assert [source["seq"] for source in change["sources"]] == [5]

    checkpoint = summaries.NewCheckpoint(
        id=new_id(),
        conversation_id=chat.conversation_id,
        level=0,
        from_seq=1,
        to_seq=10,
        version=1,
        content={"events": ["Ha iniziato un nuovo lavoro."], "source_seqs": [1, 3]},
        text="Dario e l'utente parlano del nuovo lavoro.",
        source_hash="hash",
        prompt_version="summary.v1",
        token_count=12,
    )
    write(migrated, lambda connection: summaries.insert_checkpoint(connection, checkpoint, "2026-11-07T10:00:00.000Z"))
    [summary] = client.get(f"{API}/conversations/{chat.conversation_id}/summaries").json()["items"]
    assert (summary["from_seq"], summary["to_seq"], summary["version"], summary["status"]) == (1, 10, 1, "active")
    assert summary["content"]["source_seqs"] == [1, 3]

    for path in ("summaries", "relationship", "relationship/history"):
        assert client.get(f"{API}/conversations/{new_id()}/{path}").status_code == 404


def test_a_conversation_with_no_run_has_an_empty_state_and_a_manual_memory_can_be_written(
    migrated: Engine, settings: Settings
) -> None:
    conversation_id = start_chat(migrated)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, conversation_id)

    state = client.get(f"{API}/conversations/{conversation_id}/relationship").json()
    assert (state["written"], state["description"], state["recent_events"]) == (False, "", [])
    assert client.get(f"{API}/conversations/{conversation_id}/relationship/history").json() == {"items": []}

    body = {
        "conversation_id": conversation_id,
        "content": "  Ama il caffè amaro. ",
        "kind": "user_preference",
        "importance": 5,
    }
    created = client.post(f"{API}/memories", json=body)
    assert created.status_code == 201, created.text
    made = created.json()
    assert (made["provenance"], made["confidence"], made["status"], made["sources"]) == (
        "user_confirmed",
        1.0,
        "active",
        [],
    )
    assert (made["content"], made["kind"], made["importance"]) == ("Ama il caffè amaro.", "user_preference", 5)
    assert (made["conversation_id"], made["durability"], made["locked"]) == (conversation_id, "lasting", False)
    assert [item["id"] for item in memories_of(client, character_id, q="caffè")] == [made["id"]]
    assert client.post(f"{API}/memories", json=body).status_code == 409
    assert client.post(f"{API}/memories", json={**body, "conversation_id": new_id()}).status_code == 404
    assert client.post(f"{API}/memories", json={**body, "content": "  "}).status_code == 422
    assert client.post(f"{API}/memories", json={**body, "content": "x" * 281}).status_code == 422
    proposal = {**body, "content": "Ha i capelli rossi.", "kind": "identity_candidate"}
    assert client.post(f"{API}/memories", json=proposal).status_code == 422, "only an extraction proposes a change"
    assert client.post(f"{API}/memories", json={**body, "content": "Ama il tè.", "importance": 6}).status_code == 422
    assert [item["id"] for item in memories_of(client, character_id)] == [made["id"]]


def test_remembering_a_message_writes_a_memory_by_hand(migrated: Engine, settings: Settings) -> None:
    """T-MEM-34: the memory is certain, lasting and important, rests on no message, and is found at once."""
    conversation_id = start_chat(migrated)
    message_id = add_message(migrated, conversation_id, Author.USER, "Domani ho un esame. Sono allergica alle noci!")
    client = client_for(settings, migrated)
    character_id = character_of(migrated, conversation_id)

    answer = remember(client, message_id, "  Marta è allergica\n alle   noci. ")

    made = answer["memory"]
    assert (answer["created"], made["content"], made["kind"]) == (True, "Marta è allergica alle noci.", "user_fact")
    assert (made["provenance"], made["confidence"], made["status"]) == ("user_confirmed", 1.0, "active")
    assert (made["durability"], made["importance"], made["conversation_id"]) == ("lasting", 4, conversation_id)
    assert (made["subject_key"], made["sources"], made["version"]) == (None, [], 1)
    assert [item["id"] for item in memories_of(client, character_id, q="noci")] == [made["id"]]
    assert made["valid_from"] != to_utc_text(START), "a fact holds from when the user wrote it"

    exam = remember(client, message_id, "Marta domani ha un esame.", "narrative_event")["memory"]
    assert exam["valid_from"] == to_utc_text(START), "a relative day is read from the day of the message"


@pytest.mark.anyio
async def test_remembering_what_is_known_makes_that_memory_certain_once(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """T-MEM-34: the same words never make a second memory. The one in use becomes a memory by hand, which stays when
    its message goes, and asking again writes nothing."""
    chat = Chat(migrated, clock)
    await chat.extract(VALID)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    tired = by_content(memories_of(client, character_id))["Questa settimana è molto stanca."]
    assert (tired["durability"], tired["provenance"]) == ("temporary", "stated")
    read_from = memories_of(client, character_id, message_id=chat.message_ids[4])
    assert [item["id"] for item in read_from] == [tired["id"]], "what the message has already given"
    assert memories_of(client, character_id, message_id=chat.message_ids[8]) == []

    answer = remember(client, chat.message_ids[4], "questa settimana è molto stanca")

    known = answer["memory"]
    assert (answer["created"], known["id"], known["content"]) == (False, tired["id"], tired["content"])
    assert (known["provenance"], known["confidence"], known["durability"]) == ("user_confirmed", 1.0, "lasting")
    assert (known["expires_at"], known["importance"], known["version"], known["sources"]) == (None, 4, 2, [])
    assert known["valid_from"] == tired["valid_from"], "«questa settimana» is still that week"
    assert revisions_of(client, tired["id"]) == [(1, "user", "confirm")]

    before = written(migrated)
    assert remember(client, chat.message_ids[4], tired["content"])["created"] is False
    assert written(migrated) == before
    assert client.delete(f"{API}/messages/{chat.message_ids[4]}").status_code == 204
    in_use = by_content(memories_of(client, character_id, status="active"))
    assert in_use[tired["content"]]["id"] == tired["id"]
    assert len(memories_of(client, character_id)) == 3


@pytest.mark.anyio
async def test_a_memory_in_doubt_stays_in_doubt_until_the_user_chooses(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """T-MEM-34: only `resolve` settles a contradiction, because it is a choice between two memories."""
    chat = await chat_in_doubt(migrated, clock)
    client = client_for(settings, migrated)
    before = written(migrated)

    answer = remember(client, chat.message_ids[0], EMPLOYER)

    assert (answer["created"], answer["memory"]["status"]) == (False, "uncertain")
    assert [peer["content"] for peer in answer["memory"]["conflict"]] == [BIANCHI]
    assert written(migrated) == before


@pytest.mark.anyio
async def test_what_cannot_be_remembered_writes_nothing(migrated: Engine, clock: Clock, settings: Settings) -> None:
    """T-MEM-34: a message without a finished text, a fact about the user in a message of the character, also one that
    is known, a text that denies a memory with its same words, a proposal for the card and a text about a minor are
    refused."""
    chat = Chat(migrated, clock)
    red_hair = memory(kind="identity_candidate", content="Ha i capelli rossi.", subject=None, value=None)
    vegan = memory(content="Non mangia la carne.", subject=None, value=None)
    await chat.extract(output([vegan, red_hair]))
    client = client_for(settings, migrated)
    mine, reply = chat.message_ids[0], chat.message_ids[1]
    going, failed, gone = (
        add_message(migrated, chat.conversation_id, Author.CHARACTER, "Ti aspetto al lago.") for _ in range(3)
    )

    def change(connection: Connection) -> None:
        set_ = "UPDATE messages SET"
        connection.execute(text(f"{set_} status = 'streaming' WHERE id = :id"), {"id": going})
        connection.execute(text(f"{set_} status = 'failed' WHERE id = :id"), {"id": failed})
        connection.execute(text(f"{set_} deleted_at = :now WHERE id = :id"), {"id": gone, "now": to_utc_text(START)})

    write(migrated, change)
    before = written(migrated)

    def refused(message_id: str, content: str, kind: str = "character_fact") -> tuple[int, str]:
        body = {"content": content, "kind": kind}
        response = client.post(f"{API}/messages/{message_id}/remember", json=body)
        return response.status_code, response.json()["code"]

    lake = "Dario ama il lago."
    assert [refused(message_id, lake)[0] for message_id in (going, failed, gone, new_id())] == [409, 409, 404, 404]
    assert [refused(reply, lake, kind)[0] for kind in ("user_fact", "user_preference", "boundary")] == [422] * 3
    assert refused(mine, lake, "identity_candidate")[0] == 422
    assert [refused(mine, content)[0] for content in ("  \n ", "x" * 281)] == [422, 422]
    assert refused(mine, "Mangia la carne.", "user_fact")[0] == 409
    assert refused(mine, "Ha i capelli rossi.")[0] == 409
    assert [refused(mine, "Non mangia la carne.")[0], refused(reply, "Non mangia la carne.", "decision")[0]] == [
        409
    ] * 2
    for minor in ("Marta è una ragazza di 15 anni.", "Marta\n15 anni\nserve ai tavoli della locanda"):
        assert refused(mine, minor) == (422, "CONTENT_POLICY_BLOCKED")
    assert written(migrated) == before

    assert remember(client, reply, lake, "character_fact")["created"] is True


@pytest.mark.anyio
async def test_messages_already_written_never_change_what_the_user_asked_to_remember(
    migrated: Engine, clock: Clock, settings: Settings
) -> None:
    """T-MEM-34: the reading of the chat comes later and reads older messages. The same fact adds nothing, one that
    contradicts it is history, and a deleted memory does not come back from a message nobody had read yet."""
    chat = Chat(migrated, clock)
    client = client_for(settings, migrated)
    character_id = character_of(migrated, chat.conversation_id)
    remembered = remember(client, chat.message_ids[0], EMPLOYER)["memory"]

    await chat.extract(output([memory(importance=5)]))
    await next_window(chat, clock, VERDI, relation="update", target_ref="E1", value="Verdi & Co")

    [kept] = memories_of(client, character_id, status=["active", "uncertain"])
    assert (kept["id"], kept["version"], kept["status"]) == (remembered["id"], 1, "active")
    assert (kept["importance"], kept["source_count"], kept["updated_at"]) == (4, 0, remembered["updated_at"])
    assert by_content(memories_of(client, character_id))[VERDI]["status"] == "superseded"

    clock.now += timedelta(minutes=1)
    unread = add_message(migrated, chat.conversation_id, Author.USER, "Lavoro sempre allo Studio Rossi.", clock.now)
    assert client.delete(f"{API}/memories/{remembered['id']}").status_code == 204
    chat.message_ids.append(unread)
    seq = len(chat.message_ids)

    result = await chat.extract(output([memory(source_seqs=[seq])]), (Author.CHARACTER, "Lo so."))

    assert (result["memories_added"], memories_of(client, character_id, status="active")) == (0, [])
