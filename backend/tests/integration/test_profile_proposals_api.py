"""T-CON-12 and the second half of T-CON-05: the proposals for the card (ADR 0081) through the routes, over candidates
that the real extraction pipeline wrote, on a real database.

Checks that a proposal changes nothing until the user applies it, that applying writes one version of the card with its
origin and closes the memory, that a refusal of the server leaves the card, the versions and the memory as they were,
and that a proposal the user refuses leaves a tombstone.
"""

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_memory_extraction import Chat, Clock, memory, output
from integration.test_memory_studio_api import character_of
from lyrveil.domain.identifiers import new_id
from lyrveil.jobs.scheduler import read
from lyrveil.main import create_app
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings

API = "/api/v1"
AGE = "Dario ha 40 anni."
BEARD = "Dario porta la barba."
EMPLOYER = "Lavora allo Studio Rossi."
CARD: dict[str, Any] = {
    "identity": {"first_name": "Dario", "last_name": "Venturi", "age": 34, "biography": "È cresciuto a Lecce."},
    "traits": [
        {"category": "fear", "description": "Le altezze.", "locked": True},
        {"category": "main_trait", "description": "Paziente.", "locked": False},
    ],
    "visual": {
        "face": "Viso spigoloso.",
        "hair": "Capelli neri.",
        "identity_en": {"hair_color": "black hair", "face": ["freckles", "dimples", "thick eyebrows"]},
        "locked_fields": ["hair"],
    },
}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(engine: Engine, settings: Settings) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def candidate(content: str, subject: str | None, value: str | None, seq: int = 1) -> dict[str, Any]:
    return memory(kind="identity_candidate", content=content, subject=subject, value=value, source_seqs=[seq])


async def proposing_chat(engine: Engine, clock: Clock, client: TestClient) -> tuple[Chat, str]:
    """Returns a chat whose first window left two proposals, AGE and BEARD, and a fact about the user, with the id of
    its character, whose card is CARD."""
    chat = Chat(engine, clock)
    character_id = character_of(engine, chat.conversation_id)
    saved = client.put(f"{API}/characters/{character_id}", json=CARD)
    assert saved.status_code == 200, saved.text
    await chat.extract(
        output(
            [
                memory(source_seqs=[3]),
                candidate(AGE, "character.age", "40"),
                candidate(BEARD, "character.appearance", "barba", 5),
            ]
        )
    )
    return chat, character_id


def listed(client: TestClient, character_id: str, **query: str) -> dict[str, Any]:
    response = client.get(f"{API}/memories/proposals", params={"character_id": character_id, **query})
    assert response.status_code == 200, response.text
    found: dict[str, Any] = response.json()
    return found


def proposal(client: TestClient, character_id: str, content: str) -> dict[str, Any]:
    [item] = [item for item in listed(client, character_id)["items"] if item["memory"]["content"] == content]
    return dict(item)


def card_of(client: TestClient, character_id: str) -> dict[str, Any]:
    card: dict[str, Any] = client.get(f"{API}/characters/{character_id}").json()["card"]
    return card


def versions_of(client: TestClient, character_id: str) -> list[tuple[int, str]]:
    """Returns `(number, actor)` of each version of the card, newest first."""
    items = client.get(f"{API}/characters/{character_id}/versions").json()["items"]
    return [(item["version_no"], item["actor"]) for item in items]


def apply(client: TestClient, item: dict[str, Any], **change: Any) -> tuple[int, dict[str, Any]]:
    """Applies the proposal as suggested, with the fields of `change` in its place, and returns the status and body."""
    body = {"field": item["field"], "value": item["value"], "photo_tag": item["photo_tag"], "current": "", **change}
    response = client.post(f"{API}/memories/{item['memory']['id']}/apply-to-profile", json=body)
    return response.status_code, response.json()


def written(engine: Engine) -> list[Any]:
    """Returns every row that applying a proposal can change."""

    def load(connection: Connection) -> list[Any]:
        tables = ("characters", "character_versions", "memories", "memory_revisions", "memory_tombstones")
        found: list[Any] = [connection.execute(text(f"SELECT * FROM {table} ORDER BY id")).all() for table in tables]
        for table in ("character_traits", "character_visual_profiles"):
            found.append(connection.execute(text(f"SELECT * FROM {table} ORDER BY character_id, rowid")).all())
        return found

    return read(engine, load)


@pytest.mark.anyio
async def test_a_proposal_is_listed_with_its_suggestion_and_changes_nothing(
    client: TestClient, engine: Engine, clock: Clock
) -> None:
    """T-CON-05, second half: the candidates wait, and the card is the one the user saved."""
    chat, character_id = await proposing_chat(engine, clock, client)
    before = written(engine)

    found = listed(client, character_id)

    suggestions = {
        item["memory"]["content"]: (item["field"], item["value"], item["photo_tag"]) for item in found["items"]
    }
    assert suggestions == {
        AGE: ("identity.age", "40", None),
        BEARD: ("visual.face", "barba", "beard"),
    }, "the fact about the user is no proposal"
    assert [source["seq"] for source in proposal(client, character_id, BEARD)["memory"]["sources"]] == [5]
    fields = {field["path"]: field for field in found["fields"]}
    assert fields["identity.age"] == {"path": "identity.age", "mode": "replace", "current": "34", "locked": False}
    assert fields["visual.hair"] == {
        "path": "visual.hair",
        "mode": "append",
        "current": "Capelli neri.",
        "locked": True,
    }
    assert fields["traits"] == {"path": "traits", "mode": "add", "current": None, "locked": False}
    assert written(engine) == before

    assert len(listed(client, character_id, conversation_id=chat.conversation_id)["items"]) == 2
    assert listed(client, character_id, conversation_id=new_id())["items"] == []
    assert client.get(f"{API}/memories/proposals", params={"character_id": new_id()}).status_code == 404


@pytest.mark.anyio
async def test_applying_writes_one_field_as_a_version_and_closes_the_proposal(
    client: TestClient, engine: Engine, clock: Clock
) -> None:
    """T-CON-12: everything else of the card stays, the version says where it comes from, and the memory keeps its text
    and tells why it closed."""
    _, character_id = await proposing_chat(engine, clock, client)
    before = card_of(client, character_id)
    age, beard = proposal(client, character_id, AGE), proposal(client, character_id, BEARD)

    status, body = apply(client, age, current="34")

    assert (status, body) == (200, {"character_id": character_id, "version_no": 3, "changed": True})
    after = card_of(client, character_id)
    assert after == {**before, "identity": {**before["identity"], "age": 40}}
    assert versions_of(client, character_id) == [(3, "proposal"), (2, "user")]
    assert [item["memory"]["content"] for item in listed(client, character_id)["items"]] == [BEARD]
    closed = client.get(f"{API}/memories/{age['memory']['id']}").json()
    assert (closed["status"], closed["content"], closed["kind"]) == ("superseded", AGE, "identity_candidate")
    assert closed["valid_to"] is not None
    [revision] = client.get(f"{API}/memories/{age['memory']['id']}/revisions").json()["items"]
    assert (revision["version"], revision["actor"], revision["reason"]) == (1, "user", "applied_to_profile")

    status, body = apply(client, beard, value="Viso spigoloso. Porta la barba.", current="Viso spigoloso.")

    assert (status, body["version_no"]) == (200, 4)
    visual = card_of(client, character_id)["visual"]
    assert visual["face"] == "Viso spigoloso. Porta la barba."
    assert visual["identity_en"]["face"] == ["freckles", "dimples", "thick eyebrows", "beard"]
    assert (visual["hair"], visual["identity_en"]["hair_color"]) == ("Capelli neri.", "black hair")
    assert [trait["description"] for trait in card_of(client, character_id)["traits"]] == ["Le altezze.", "Paziente."]
    status, _ = apply(client, beard, current="Viso spigoloso. Porta la barba.")
    assert status == 409, "a closed proposal is not applied twice"
    assert listed(client, character_id)["items"] == []


@pytest.mark.anyio
async def test_a_card_that_already_says_so_keeps_its_version_and_the_proposal_closes(
    client: TestClient, engine: Engine, clock: Clock
) -> None:
    _, character_id = await proposing_chat(engine, clock, client)
    item = proposal(client, character_id, AGE)

    status, body = apply(client, item, value="34", current="34")

    assert (status, body) == (200, {"character_id": character_id, "version_no": 2, "changed": False})
    assert versions_of(client, character_id) == [(2, "user")]
    assert [left["memory"]["content"] for left in listed(client, character_id)["items"]] == [BEARD]


@pytest.mark.anyio
async def test_a_refused_change_leaves_the_card_and_the_proposal_as_they_were(
    client: TestClient, engine: Engine, clock: Clock
) -> None:
    """T-CON-12: the age floor, the content guard, the locks, the length of a tag list, the closed list of fields and a
    card saved while the page was open."""
    _, character_id = await proposing_chat(engine, clock, client)
    age, beard = proposal(client, character_id, AGE), proposal(client, character_id, BEARD)
    face = {"current": "Viso spigoloso."}
    before = written(engine)

    def refused(item: dict[str, Any], **change: Any) -> tuple[int, str]:
        status, body = apply(client, item, **change)
        assert written(engine) == before, change
        return status, body["code"]

    assert refused(age, value="17", current="34") == (422, "VALIDATION_ERROR")
    assert refused(age, value="quaranta", current="34") == (422, "VALIDATION_ERROR")
    assert refused(age, value=" ", current="34") == (422, "VALIDATION_ERROR")
    assert refused(beard, value="Il viso di una bambina.", **face) == (422, "CONTENT_POLICY_BLOCKED")
    assert refused(beard, field="visual.hair", photo_tag=None, current="Capelli neri.") == (409, "CONFLICT")
    assert refused(beard, field="visual.eyes") == (422, "VALIDATION_ERROR"), "a beard is no tag of the eyes"
    assert refused(beard, field="identity.biography", photo_tag=None) == (422, "VALIDATION_ERROR")
    assert refused(beard, current="Viso ovale.") == (409, "CONFLICT"), "the card changed meanwhile"
    [fact] = client.get(f"{API}/memories", params={"character_id": character_id, "kind": "user_fact"}).json()["items"]
    assert fact["content"] == EMPLOYER
    assert refused({**age, "memory": fact}, current="34") == (422, "VALIDATION_ERROR")
    assert refused({**age, "memory": {"id": new_id()}}, current="34") == (404, "NOT_FOUND")

    full = {**CARD, "visual": {**CARD["visual"], "identity_en": {"face": ["freckles", "dimples", "stubble", "goatee"]}}}
    assert client.put(f"{API}/characters/{character_id}", json=full).status_code == 200
    before = written(engine)
    assert refused(beard, **face) == (422, "VALIDATION_ERROR"), "a fifth tag"
    assert apply(client, beard, photo_tag=None, **face)[0] == 200


@pytest.mark.anyio
async def test_ignoring_a_proposal_leaves_a_tombstone_and_the_card_alone(
    client: TestClient, engine: Engine, clock: Clock
) -> None:
    _, character_id = await proposing_chat(engine, clock, client)
    card = card_of(client, character_id)
    item = proposal(client, character_id, AGE)

    assert client.delete(f"{API}/memories/{item['memory']['id']}").status_code == 204

    assert [left["memory"]["content"] for left in listed(client, character_id)["items"]] == [BEARD]
    assert (card_of(client, character_id), versions_of(client, character_id)) == (card, [(2, "user")])
    left = read(
        engine, lambda connection: connection.execute(text("SELECT subject_key FROM memory_tombstones")).scalars().all()
    )
    assert left == ["character.age"]
