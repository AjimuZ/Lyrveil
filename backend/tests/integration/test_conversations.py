"""Checks conversations through the API on a real database: T-MSG-01, T-MSG-11 without search (P02.5d), T-MSG-23,
T-LOR-11 and T-CON-15."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from lyrveil.domain.identifiers import new_id
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.persistence.lore import reply_books
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.lore import LoreService
from lyrveil.services.scenarios import ScenarioService
from lyrveil.settings import Settings

NOW = "2026-11-07T10:00:00.000Z"


def add_character(
    engine: Engine, first_name: str = "Alba", status: str = "active", last_name: str | None = None
) -> str:
    character_id = new_id()
    write(
        engine,
        lambda connection: connection.execute(
            text(
                "INSERT INTO characters (id, first_name, last_name, age, status, created_at, updated_at) "
                "VALUES (:id, :first, :last, 30, :status, :now, :now)"
            ),
            {"id": character_id, "first": first_name, "last": last_name, "status": status, "now": NOW},
        ),
    )
    return character_id


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def create(client: TestClient, character_id: str, **body: object) -> dict[str, object]:
    response = client.post("/api/v1/conversations", json={"character_id": character_id, **body})
    assert response.status_code == 201, response.text
    body_json: dict[str, object] = response.json()
    return body_json


def listed(client: TestClient, **query: str) -> list[str]:
    response = client.get("/api/v1/conversations", params=query)
    assert response.status_code == 200
    return [item["id"] for item in response.json()["items"]]


def test_a_chat_is_created_for_a_character(client: TestClient, engine: Engine) -> None:
    character_id = add_character(engine, "Alba", last_name="Rossi")
    created = create(client, character_id)
    assert created["title"] == "Alba Rossi"
    assert (created["status"], created["pinned"], created["unread_count"]) == ("active", False, 0)
    assert created["effective_language"] == "it"
    assert client.get(f"/api/v1/conversations/{created['id']}").json() == created
    assert listed(client) == [created["id"]]


def test_a_chat_needs_an_existing_active_character(client: TestClient, engine: Engine) -> None:
    archived = add_character(engine, status="archived")
    missing = client.post("/api/v1/conversations", json={"character_id": new_id()})
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")
    refused = client.post("/api/v1/conversations", json={"character_id": archived})
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert listed(client) == []


def test_pinned_chats_come_first_and_archived_ones_leave_the_main_list(client: TestClient, engine: Engine) -> None:
    character_id = add_character(engine)
    first = create(client, character_id)["id"]
    second = create(client, character_id)["id"]
    third = create(client, character_id)["id"]
    # Creation times can tie within a millisecond; the order under test needs distinct activity times.
    for offset, conversation_id in enumerate((first, second, third)):

        def set_time(connection: Connection, offset: int = offset, conversation_id: object = conversation_id) -> None:
            connection.execute(
                text("UPDATE conversations SET created_at = :at WHERE id = :id"),
                {"at": f"2026-11-07T10:00:0{offset}.000Z", "id": conversation_id},
            )

        write(engine, set_time)
    assert listed(client) == [third, second, first]
    pinned = client.patch(f"/api/v1/conversations/{first}", json={"pinned": True}).json()
    assert pinned["pinned"] is True
    assert listed(client) == [first, third, second]
    client.patch(f"/api/v1/conversations/{second}", json={"archived": True})
    assert listed(client) == [first, third]
    assert listed(client, status="archived") == [second]
    client.patch(f"/api/v1/conversations/{second}", json={"archived": False})
    client.patch(f"/api/v1/conversations/{first}", json={"pinned": False})
    assert listed(client) == [third, second, first]


def test_a_patch_changes_only_the_fields_it_names(client: TestClient, engine: Engine) -> None:
    created = create(client, add_character(engine), title="Prima")
    patched = client.patch(
        f"/api/v1/conversations/{created['id']}", json={"language": "en", "shares_memory": True}
    ).json()
    assert (patched["title"], patched["language"], patched["effective_language"]) == ("Prima", "en", "en")
    assert patched["shares_memory"] is True
    reset = client.patch(f"/api/v1/conversations/{created['id']}", json={"title": " ", "language": None}).json()
    assert (reset["title"], reset["effective_language"]) == ("Alba", "it")


def test_a_chat_says_when_its_character_answers_by_voice(client: TestClient, engine: Engine) -> None:
    """T-VOC-10 (ADR 0095): it follows the setting until the user gives it a habit of its own."""
    chat = create(client, add_character(engine))
    path = f"/api/v1/conversations/{chat['id']}"
    assert chat["voice_replies"] == "default"
    for habit in ("sometimes", "never", "mirror", "default"):
        assert client.patch(path, json={"voice_replies": habit}).json()["voice_replies"] == habit
        assert client.get(path).json()["voice_replies"] == habit
    for wrong in ("always", None, True):
        assert client.patch(path, json={"voice_replies": wrong}).status_code == 422
    assert client.patch(path, json={"title": "Altro"}).json()["voice_replies"] == "default"


def test_an_open_chat_tells_the_language_the_user_writes_and_changes_it_only_on_request(
    client: TestClient, engine: Engine
) -> None:
    """T-CON-15: the chat's own language stays until the user sets it, and the list never tells the written one."""
    chat = create(client, add_character(engine), language="en")
    path = f"/api/v1/conversations/{chat['id']}"
    assert chat["written_language"] is None

    def say(content: str) -> None:
        assert client.post(f"{path}/messages", json={"content": content}).status_code == 202

    say("ciao, come stai?")
    say("io oggi sono stato al lavoro fino a tardi, che stanchezza")
    assert client.get(path).json()["written_language"] is None
    say("tu che hai fatto?")

    opened = client.get(path).json()
    assert (opened["written_language"], opened["language"], opened["effective_language"]) == ("it", "en", "en")
    assert client.post(f"{path}/read", json={"up_to_seq": 1}).json()["written_language"] == "it"
    assert client.get("/api/v1/conversations").json()["items"][0]["written_language"] is None

    changed = client.patch(path, json={"language": "it"}).json()
    assert (changed["written_language"], changed["effective_language"]) == ("it", "it")


def chats_that_read(engine: Engine, world_id: str) -> set[str]:
    """Returns the chats in which a reply of some member reads the world, by the function that a reply uses."""
    with engine.connect() as connection:
        members = connection.execute(text("SELECT conversation_id, character_id FROM conversation_members")).all()
        return {
            conversation_id
            for conversation_id, character_id in members
            if any(book.id == world_id for book in reply_books(connection, character_id, conversation_id))
        }


def test_the_list_keeps_the_chats_of_one_world(client: TestClient, engine: Engine) -> None:
    """T-MSG-23 (ADR 0118): linked to the chat, by hand or through its scenario, or to a character of it."""
    lore = LoreService(engine)
    world, other = (lore.create_world({"name": name}).id for name in ("Aldara", "Brume"))
    alba, bruno, carla = (add_character(engine, name) for name in ("Alba", "Bruno", "Carla"))
    scenario = ScenarioService(engine).create({"title": "Sera al porto"}).id
    lore.add_link(world, scenario_id=scenario)
    lore.add_link(world, character_id=bruno)

    def start(character_id: str, **body: object) -> str:
        return str(create(client, character_id, **body)["id"])

    by_hand = start(alba)
    of_bruno = start(bruno)
    group = start(alba, other_character_ids=[bruno])
    from_scenario = start(carla, scenario_id=scenario, title="Il porto di notte")
    elsewhere = start(alba, title="Il porto di giorno")
    link = lore.add_link(world, conversation_id=by_hand)
    lore.add_link(world, conversation_id=of_bruno)  # Also through its character: it is in the list once.
    lore.add_link(other, conversation_id=elsewhere)

    mine = {by_hand, of_bruno, group, from_scenario}
    assert listed(client, world_id=world) == [chat for chat in listed(client) if chat in mine]
    assert chats_that_read(engine, world) == mine, "the filter and the replies follow the same links"
    assert listed(client, world_id=other) == [elsewhere]
    assert listed(client, world_id=new_id()) == []

    # The filters add up.
    assert set(listed(client, q="porto")) == {from_scenario, elsewhere}
    assert listed(client, q="porto", world_id=world) == [from_scenario]
    assert set(listed(client, character_id=alba, world_id=world)) == {by_hand, group}
    client.patch(f"/api/v1/conversations/{by_hand}", json={"archived": True})
    assert listed(client, status="archived", world_id=world) == [by_hand]
    assert set(listed(client, world_id=world)) == {of_bruno, group, from_scenario}

    # An archived world is read by nobody, and still names its chats.
    lore.set_archived(world, True)
    assert chats_that_read(engine, world) == set()
    assert set(listed(client, world_id=world)) == {of_bruno, group, from_scenario}

    lore.delete_link(link.id)
    assert listed(client, status="archived", world_id=world) == []


def test_a_chat_starts_with_the_worlds_that_it_is_given(client: TestClient, engine: Engine) -> None:
    """T-LOR-11 (ADR 0118): each is linked to the chat once, also when its scenario or its character brings it."""
    lore = LoreService(engine)
    aldara, brume, cenere = (lore.create_world({"name": name}).id for name in ("Aldara", "Brume", "Cenere"))
    alba, bruno = add_character(engine, "Alba"), add_character(engine, "Bruno")
    scenario = ScenarioService(engine).create({"title": "Sera al porto"}).id
    lore.add_link(aldara, scenario_id=scenario)
    lore.add_link(cenere, character_id=alba)

    def worlds_of(chat: dict[str, object]) -> list[str]:
        return sorted(link.book_id for link, _ in lore.list_target_links(conversation_id=str(chat["id"])))

    assert worlds_of(create(client, alba)) == []
    assert worlds_of(create(client, alba, world_ids=[brume, brume, cenere])) == sorted([brume, cenere])
    from_scenario = create(client, alba, scenario_id=scenario, world_ids=[aldara, brume])
    assert worlds_of(from_scenario) == sorted([aldara, brume])
    group = create(client, bruno, other_character_ids=[alba], world_ids=[brume])
    assert worlds_of(group) == [brume]
    assert chats_that_read(engine, brume) >= {str(from_scenario["id"]), str(group["id"])}
    assert len(lore.list_links(aldara)) == 2, "the scenario keeps its own link"


def test_a_refused_world_starts_no_chat(client: TestClient, engine: Engine) -> None:
    """T-LOR-11 (ADR 0118): an unknown world, an archived one and the own book of a character."""
    lore = LoreService(engine)
    aldara, archived = (lore.create_world({"name": name}).id for name in ("Aldara", "Brume"))
    lore.set_archived(archived, True)
    alba = add_character(engine)
    scenario = ScenarioService(engine).create({"title": "Sera al porto", "opening_message": "Ci sei?"}).id
    lore.add_link(aldara, scenario_id=scenario)
    refusals = [
        (new_id(), 404, "NOT_FOUND", "Mondo non trovato."),
        (archived, 409, "CONFLICT", "Il mondo è archiviato."),
        (lore.own_book(alba).id, 409, "CONFLICT", "solo i mondi si collegano"),
    ]
    for world_id, status, code, detail in refusals:
        body = {"character_id": alba, "scenario_id": scenario, "world_ids": [aldara, world_id]}
        refused = client.post("/api/v1/conversations", json=body)
        assert (refused.status_code, refused.json()["code"]) == (status, code), detail
        assert detail in refused.json()["detail"]
    assert listed(client) == []
    with engine.connect() as connection:
        for table in ("conversations", "conversation_members", "messages"):
            assert connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one() == 0, table
    assert [link.scenario_id for link in lore.list_links(aldara)] == [scenario], "no link of a chat was left behind"
