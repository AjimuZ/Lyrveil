"""Checks the lore routes of docs/api.md and the copy of a scenario's links at a conversation's start (P12.1b).

Covers the API half of T-LOR-04 (an invalid entry is refused with its field and limit) and the link part of T-LOR-02: a
link has exactly one target, and a conversation that starts from a scenario keeps its own copy of the scenario's links.
It also holds the `lore.updated` half of T-MSG-24: every change of a world or of a link is announced once; T-LOR-12: the
books of a chat with the reasons, which are the books that a reply reads; the route of a copy (T-LOR-13); and the saving
half of T-LOR-15: a world with its entries, and several entries at once, are stored together or not at all.
"""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from lyrveil.domain.identifiers import new_id
from lyrveil.jobs.scheduler import read, write
from lyrveil.main import create_app
from lyrveil.persistence.conversations import remove_member
from lyrveil.persistence.lore import reply_books
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings

NOW = "2026-11-27T10:00:00.000Z"
API = "/api/v1"
MINOR_TEXT = "Una bambina di sette anni abita al faro."


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def add_character(engine: Engine, first_name: str = "Alba") -> str:
    character_id = new_id()
    write(
        engine,
        lambda connection: connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, status, created_at, updated_at) "
                "VALUES (:id, :name, 30, 'active', :now, :now)"
            ),
            {"id": character_id, "name": first_name, "now": NOW},
        ),
    )
    return character_id


def make_world(client: TestClient, name: str = "Aldara", **body: object) -> dict[str, Any]:
    response = client.post(f"{API}/lore/worlds", json={"name": name, **body})
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def make_scenario(client: TestClient) -> dict[str, Any]:
    response = client.post(f"{API}/scenarios", json={"title": "Sera al faro"})
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def links_of(client: TestClient, book_id: str) -> list[dict[str, Any]]:
    response = client.get(f"{API}/lore/books/{book_id}/links")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def test_a_world_is_created_read_listed_replaced_and_deleted(client: TestClient) -> None:
    world = make_world(client, "Aldara", description="Un regno di mare.")
    assert (world["kind"], world["character_id"], world["scan_depth"], world["token_budget"]) == (
        "world",
        None,
        4,
        None,
    )
    assert (world["status"], world["entry_count"]) == ("active", 0)
    assert client.get(f"{API}/lore/books/{world['id']}").json() == world
    other = make_world(client, "Brume")
    assert [item["name"] for item in client.get(f"{API}/lore/worlds").json()["items"]] == ["Aldara", "Brume"]
    assert [item["id"] for item in client.get(f"{API}/lore/worlds", params={"q": "MARE"}).json()["items"]] == [
        world["id"]
    ]
    assert client.get(f"{API}/lore/worlds", params={"status": "archived"}).json() == {"items": []}

    replaced = client.put(f"{API}/lore/books/{world['id']}", json={"name": "Aldara II", "scan_depth": 20})
    assert replaced.status_code == 200
    assert (replaced.json()["name"], replaced.json()["scan_depth"], replaced.json()["description"]) == (
        "Aldara II",
        20,
        "",
    )

    assert client.delete(f"{API}/lore/books/{other['id']}").status_code == 204
    assert client.get(f"{API}/lore/books/{other['id']}").status_code == 404


def test_a_world_is_archived_and_restored_and_an_own_book_is_not(client: TestClient, engine: Engine) -> None:
    world = make_world(client)
    archived = client.post(f"{API}/lore/books/{world['id']}/archive")
    assert (archived.status_code, archived.json()["status"]) == (200, "archived")
    assert client.get(f"{API}/lore/worlds").json() == {"items": []}
    assert [item["id"] for item in client.get(f"{API}/lore/worlds", params={"status": "archived"}).json()["items"]] == [
        world["id"]
    ]
    restored = client.post(f"{API}/lore/books/{world['id']}/unarchive")
    assert (restored.status_code, restored.json()["status"]) == (200, "active")

    own = client.get(f"{API}/characters/{add_character(engine)}/lore").json()
    refused = client.post(f"{API}/lore/books/{own['id']}/archive")
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    missing = client.post(f"{API}/lore/books/{new_id()}/archive")
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")


def test_a_world_refuses_a_blank_name_a_value_out_of_range_and_a_minor(client: TestClient) -> None:
    for body in ({"name": "  "}, {"description": "senza nome"}, {"name": "Mondo", "scan_depth": 21}):
        refused = client.post(f"{API}/lore/worlds", json=body)
        assert (refused.status_code, refused.json()["code"]) == (422, "VALIDATION_ERROR"), body
    budget = client.post(f"{API}/lore/worlds", json={"name": "Mondo", "token_budget": 49})
    assert (budget.status_code, "50" in budget.json()["detail"]) == (422, True)
    for body in ({"name": "Il regno delle bambine"}, {"name": "Mondo", "description": MINOR_TEXT}):
        minor = client.post(f"{API}/lore/worlds", json=body)
        assert (minor.status_code, minor.json()["code"]) == (422, "CONTENT_POLICY_BLOCKED"), body
    assert client.get(f"{API}/lore/worlds").json() == {"items": []}


def test_unknown_books_entries_and_links_answer_404(client: TestClient) -> None:
    missing = new_id()
    calls = [
        ("GET", f"/lore/books/{missing}", None),
        ("PUT", f"/lore/books/{missing}", {"name": "x"}),
        ("DELETE", f"/lore/books/{missing}", None),
        ("GET", f"/characters/{missing}/lore", None),
        ("GET", f"/lore/books/{missing}/entries", None),
        ("POST", f"/lore/books/{missing}/entries", {"content": "x"}),
        ("POST", f"/lore/books/{missing}/entries/batch", {"entries": [{"content": "x"}]}),
        ("GET", f"/lore/entries/{missing}", None),
        ("PUT", f"/lore/entries/{missing}", {"content": "x"}),
        ("DELETE", f"/lore/entries/{missing}", None),
        ("GET", f"/lore/books/{missing}/links", None),
        ("POST", f"/lore/books/{missing}/links", {"character_id": missing}),
        ("DELETE", f"/lore/links/{missing}", None),
    ]
    for method, path, body in calls:
        response = client.request(method, f"{API}{path}", json=body)
        assert (response.status_code, response.json()["code"]) == (404, "NOT_FOUND"), (method, path)


def test_the_own_book_is_created_empty_on_first_use_and_cannot_be_deleted(client: TestClient, engine: Engine) -> None:
    character_id = add_character(engine, "Alba")
    first = client.get(f"{API}/characters/{character_id}/lore")
    assert first.status_code == 200
    book = first.json()
    assert (book["kind"], book["character_id"], book["name"]) == ("character", character_id, "Alba")
    assert (book["entry_count"], book["scan_depth"], book["status"]) == (0, 4, "active")
    assert client.get(f"{API}/characters/{character_id}/lore").json() == book

    refused = client.delete(f"{API}/lore/books/{book['id']}")
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert client.get(f"{API}/lore/books/{book['id']}").status_code == 200
    assert client.get(f"{API}/lore/worlds").json() == {"items": []}


def test_an_entry_is_created_read_filtered_replaced_and_deleted(client: TestClient) -> None:
    world = make_world(client)
    created = client.post(
        f"{API}/lore/books/{world['id']}/entries",
        json={"title": "Il faro", "content": "Un faro bianco sulla scogliera.", "keys": ["faro", "scogliera"]},
    )
    assert created.status_code == 201, created.text
    entry = created.json()
    assert (entry["keys"], entry["enabled"], entry["priority"], entry["insertion_order"]) == (
        ["faro", "scogliera"],
        True,
        0,
        100,
    )
    assert entry["never_inserted"] is False
    off_body = {"content": "Una nota di porto.", "enabled": False, "insertion_order": 200}
    off = client.post(f"{API}/lore/books/{world['id']}/entries", json=off_body).json()

    assert client.get(f"{API}/lore/entries/{entry['id']}").json() == entry
    assert client.get(f"{API}/lore/books/{world['id']}").json()["entry_count"] == 2
    listed = client.get(f"{API}/lore/books/{world['id']}/entries")
    assert [item["id"] for item in listed.json()["items"]] == [entry["id"], off["id"]]
    enabled = client.get(f"{API}/lore/books/{world['id']}/entries", params={"enabled": "true"})
    assert [item["id"] for item in enabled.json()["items"]] == [entry["id"]]
    found = client.get(f"{API}/lore/books/{world['id']}/entries", params={"q": "SCOGLIERA"})
    assert [item["id"] for item in found.json()["items"]] == [entry["id"]]

    replaced = client.put(f"{API}/lore/entries/{entry['id']}", json={"content": "Spento.", "keys": ["notte"]})
    assert replaced.status_code == 200
    assert (replaced.json()["title"], replaced.json()["keys"]) == ("", ["notte"])

    assert client.delete(f"{API}/lore/entries/{entry['id']}").status_code == 204
    assert client.get(f"{API}/lore/entries/{entry['id']}").status_code == 404


def test_an_invalid_entry_is_refused_with_its_field_and_limit_and_nothing_is_stored(client: TestClient) -> None:
    world = make_world(client)
    path = f"{API}/lore/books/{world['id']}/entries"
    refused: list[tuple[dict[str, Any], str, str]] = [
        ({"content": "  "}, "contenuto", ""),
        ({"content": "x" * 8001}, "contenuto", "8000"),
        ({"content": "x", "title": "t" * 81}, "titolo", "80"),
        ({"content": "x", "note": "n" * 501}, "nota", "500"),
        ({"content": "x", "keys": [f"chiave{index}" for index in range(17)]}, "parole chiave", "16"),
        ({"content": "x", "keys": ["k" * 61]}, "parole chiave", "60"),
        ({"content": "x", "keys": ["lui"]}, "lui", ""),
        ({"content": "x", "priority": "alta"}, "priorità", "1000000"),
    ]
    for body, field, limit in refused:
        response = client.post(path, json=body)
        assert (response.status_code, response.json()["code"]) == (422, "VALIDATION_ERROR"), body
        assert field in response.json()["detail"], body
        assert limit in response.json()["detail"], body
    for field in ("title", "content"):
        body = {"content": "x", "title": "y", field: MINOR_TEXT}
        minor = client.post(path, json=body)
        assert (minor.status_code, minor.json()["code"]) == (422, "CONTENT_POLICY_BLOCKED"), field
    assert client.get(path).json() == {"items": []}


FIRST = {"title": "Il faro", "content": "Un faro bianco.", "keys": ["faro"]}
SECOND = {"title": "Il porto", "content": "Un porto di pietra.", "keys": ["porto", "molo"]}
# Refused entries, with the code of the answer and what its detail names.
REFUSED_ENTRIES: list[tuple[dict[str, Any], str, str]] = [
    ({**SECOND, "content": " "}, "VALIDATION_ERROR", "contenuto"),
    ({**SECOND, "keys": ["lui"]}, "VALIDATION_ERROR", "lui"),
    ({**SECOND, "title": "t" * 81}, "VALIDATION_ERROR", "titolo"),
    ({**SECOND, "content": MINOR_TEXT}, "CONTENT_POLICY_BLOCKED", "contenuto"),
]


def entries_of(client: TestClient, book_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = client.get(f"{API}/lore/books/{book_id}/entries").json()["items"]
    return items


def test_a_world_is_created_with_its_entries_or_not_at_all(client: TestClient) -> None:
    """T-LOR-15 (ADR 0118): the save of a proposal that the user corrected."""
    world = make_world(client, "Aldara", description="Un regno di mare.", entries=[FIRST, SECOND])
    assert world["entry_count"] == 2
    stored = entries_of(client, world["id"])
    assert [{name: entry[name] for name in FIRST} for entry in stored] == [FIRST, SECOND]
    assert client.get(f"{API}/lore/books/{world['id']}").json() == world

    for entry, code, named in REFUSED_ENTRIES:
        refused = client.post(f"{API}/lore/worlds", json={"name": "Brume", "entries": [FIRST, entry]})
        assert (refused.status_code, refused.json()["code"]) == (422, code), entry
        assert refused.json()["detail"].startswith("Voce 2: "), entry
        assert named in refused.json()["detail"], entry
    for entries in ([FIRST] * 51, [{**FIRST, "colore": "blu"}], "Il faro"):
        assert client.post(f"{API}/lore/worlds", json={"name": "Brume", "entries": entries}).status_code == 422
    changed = client.put(f"{API}/lore/books/{world['id']}", json={"name": "Aldara", "entries": [FIRST]})
    assert changed.status_code == 422, "a PUT of the world never touches its entries"
    assert [item["id"] for item in client.get(f"{API}/lore/worlds").json()["items"]] == [world["id"]]
    assert entries_of(client, world["id"]) == stored


def test_several_entries_are_added_together_or_not_at_all(client: TestClient, engine: Engine) -> None:
    """T-LOR-15 (ADR 0118)."""
    world = make_world(client, entries=[FIRST])
    batch = f"{API}/lore/books/{world['id']}/entries/batch"
    third = {"title": "", "content": "Una nave ferma.", "keys": ["nave"]}
    added = client.post(batch, json={"entries": [SECOND, third]})
    assert added.status_code == 201, added.text
    stored = entries_of(client, world["id"])
    assert [entry["content"] for entry in stored] == [FIRST["content"], SECOND["content"], third["content"]]
    assert added.json()["items"] == stored[1:]

    for entry, code, named in REFUSED_ENTRIES:
        refused = client.post(batch, json={"entries": [third, entry]})
        assert (refused.status_code, refused.json()["code"]) == (422, code), entry
        assert refused.json()["detail"].startswith("Voce 2: "), entry
        assert named in refused.json()["detail"], entry
    for entries in ([], [FIRST] * 51):
        assert client.post(batch, json={"entries": entries}).status_code == 422
    assert entries_of(client, world["id"]) == stored

    # An own book takes several entries too, with the keys in the language of its character.
    own = client.get(f"{API}/characters/{add_character(engine)}/lore").json()["id"]
    assert client.post(f"{API}/lore/books/{own}/entries/batch", json={"entries": [FIRST]}).status_code == 201


def test_several_entries_that_would_fill_a_world_over_its_limit_are_all_refused(client: TestClient) -> None:
    """T-LOR-15: 499 entries take one more and not two."""
    many = [{"content": f"Un fatto, il numero {number}."} for number in range(50)]
    world = make_world(client, entries=many)
    batch = f"{API}/lore/books/{world['id']}/entries/batch"
    for _ in range(8):
        assert client.post(batch, json={"entries": many}).status_code == 201
    assert client.post(batch, json={"entries": many[1:]}).status_code == 201
    refused = client.post(batch, json={"entries": [FIRST, SECOND]})
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert client.get(f"{API}/lore/books/{world['id']}").json()["entry_count"] == 499
    assert client.post(batch, json={"entries": [FIRST]}).status_code == 201


def test_a_link_has_exactly_one_target_and_only_a_world_is_linked(client: TestClient, engine: Engine) -> None:
    world = make_world(client)
    path = f"{API}/lore/books/{world['id']}/links"
    character_id = add_character(engine)
    scenario = make_scenario(client)
    conversation = client.post(f"{API}/conversations", json={"character_id": character_id}).json()

    targets = [{"character_id": character_id}, {"scenario_id": scenario["id"]}, {"conversation_id": conversation["id"]}]
    for target in targets:
        created = client.post(path, json=target)
        assert created.status_code == 201, created.text
        link = created.json()
        assert link["book_id"] == world["id"]
        assert {key: link[key] for key in target} == target
        assert sum(link[key] is not None for key in ("character_id", "scenario_id", "conversation_id")) == 1
    assert len(links_of(client, world["id"])) == 3

    for body in ({}, {"character_id": character_id, "scenario_id": scenario["id"]}):
        both = client.post(path, json=body)
        assert (both.status_code, both.json()["code"]) == (422, "VALIDATION_ERROR"), body
    duplicate = client.post(path, json={"character_id": character_id})
    assert (duplicate.status_code, duplicate.json()["code"]) == (409, "CONFLICT")
    for target in ({"character_id": new_id()}, {"scenario_id": new_id()}, {"conversation_id": new_id()}):
        unknown = client.post(path, json=target)
        assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND"), target

    own = client.get(f"{API}/characters/{character_id}/lore").json()
    refused = client.post(f"{API}/lore/books/{own['id']}/links", json={"character_id": character_id})
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert links_of(client, own["id"]) == []
    assert len(links_of(client, world["id"])) == 3


def test_a_deleted_link_leaves_the_world_and_its_target(client: TestClient, engine: Engine) -> None:
    world = make_world(client)
    character_id = add_character(engine)
    link = client.post(f"{API}/lore/books/{world['id']}/links", json={"character_id": character_id}).json()
    assert client.delete(f"{API}/lore/links/{link['id']}").status_code == 204
    assert client.delete(f"{API}/lore/links/{link['id']}").status_code == 404
    assert links_of(client, world["id"]) == []
    assert client.get(f"{API}/lore/books/{world['id']}").status_code == 200
    assert client.post(f"{API}/lore/books/{world['id']}/links", json={"character_id": character_id}).status_code == 201


def test_the_worlds_linked_to_a_target_are_listed_with_their_name_and_status(
    client: TestClient, engine: Engine
) -> None:
    first = make_world(client, "Aldara")
    second = make_world(client, "Brume")
    character_id = add_character(engine)
    other_character_id = add_character(engine, "Bruno")
    for world in (first, second):
        assert (
            client.post(f"{API}/lore/books/{world['id']}/links", json={"character_id": character_id}).status_code == 201
        )
    assert client.post(f"{API}/lore/books/{second['id']}/archive").status_code == 200

    listed = client.get(f"{API}/lore/links", params={"character_id": character_id})
    assert listed.status_code == 200, listed.text
    assert [(item["book_id"], item["book_name"], item["book_status"]) for item in listed.json()["items"]] == [
        (first["id"], "Aldara", "active"),
        (second["id"], "Brume", "archived"),
    ]
    assert client.get(f"{API}/lore/links", params={"character_id": other_character_id}).json() == {"items": []}

    # A removed link leaves the list at once, so the target's next reply no longer reads that world.
    link_id = listed.json()["items"][0]["id"]
    assert client.delete(f"{API}/lore/links/{link_id}").status_code == 204
    after = client.get(f"{API}/lore/links", params={"character_id": character_id}).json()["items"]
    assert [item["book_id"] for item in after] == [second["id"]]

    for params in ({}, {"character_id": character_id, "scenario_id": new_id()}):
        refused = client.get(f"{API}/lore/links", params=params)
        assert (refused.status_code, refused.json()["code"]) == (422, "VALIDATION_ERROR"), params
    unknown = client.get(f"{API}/lore/links", params={"scenario_id": new_id()})
    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")


def books_of(client: TestClient, conversation_id: str) -> list[dict[str, Any]]:
    response = client.get(f"{API}/conversations/{conversation_id}/lore")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


def link(client: TestClient, book_id: str, **target: str) -> str:
    response = client.post(f"{API}/lore/books/{book_id}/links", json=target)
    assert response.status_code == 201, response.text
    link_id: str = response.json()["id"]
    return link_id


def test_the_books_of_a_chat_are_listed_with_the_reasons_that_a_reply_reads_them(
    client: TestClient, engine: Engine
) -> None:
    """T-LOR-12 (ADR 0118): one row for each book, whatever the number of its reasons, and no book is created."""
    alba, bruno = add_character(engine, "Alba"), add_character(engine, "Bruno")
    zefiro, brume, aldara, cenere, elsewhere = (
        make_world(client, name)["id"] for name in ("Zefiro", "Brume", "aldara", "Cenere", "Dorsale")
    )
    chat = client.post(f"{API}/conversations", json={"character_id": alba, "world_ids": [zefiro, brume]}).json()["id"]
    brume_of_chat, zefiro_of_chat = (links_of(client, world)[0]["id"] for world in (brume, zefiro))
    brume_of_alba = link(client, brume, character_id=alba)
    aldara_of_alba = link(client, aldara, character_id=alba)
    cenere_of_alba = link(client, cenere, character_id=alba)
    link(client, elsewhere, character_id=bruno)
    assert client.post(f"{API}/lore/books/{cenere}/archive").status_code == 200
    entry = {"content": "Le Brume coprono la valle.", "keys": ["brume"]}
    assert client.post(f"{API}/lore/books/{brume}/entries", json=entry).status_code == 201

    of_chat = {"kind": "conversation", "character_id": None, "character_name": None}
    of_alba = {"kind": "character", "character_id": alba, "character_name": "Alba"}
    listed = books_of(client, chat)
    assert listed[1] == {
        "book_id": brume,
        "kind": "world",
        "name": "Brume",
        "status": "active",
        "entry_count": 1,
        "read": True,
        "reasons": [{**of_chat, "link_id": brume_of_chat}, {**of_alba, "link_id": brume_of_alba}],
    }
    assert [(item["book_id"], item["read"], item["reasons"]) for item in listed] == [
        (aldara, True, [{**of_alba, "link_id": aldara_of_alba}]),
        (brume, True, listed[1]["reasons"]),
        (cenere, False, [{**of_alba, "link_id": cenere_of_alba}]),
        (zefiro, True, [{**of_chat, "link_id": zefiro_of_chat}]),
    ]
    own_books = text("SELECT count(*) FROM lore_books WHERE kind = 'character'")
    assert read(engine, lambda connection: connection.execute(own_books).scalar_one()) == 0

    # An own book is one of them from its first entry.
    own = client.get(f"{API}/characters/{alba}/lore").json()["id"]
    assert len(books_of(client, chat)) == 4
    assert client.post(f"{API}/lore/books/{own}/entries", json=entry).status_code == 201
    last = books_of(client, chat)[-1]
    assert (last["book_id"], last["kind"], last["entry_count"], last["read"]) == (own, "character", 1, True)
    assert last["reasons"] == [{"kind": "own", "link_id": None, "character_id": alba, "character_name": "Alba"}]

    # Without the link of the chat, Brume is read because of the character.
    assert client.delete(f"{API}/lore/links/{brume_of_chat}").status_code == 204
    assert books_of(client, chat)[1]["reasons"] == [{**of_alba, "link_id": brume_of_alba}]
    assert client.delete(f"{API}/conversations/{chat}").status_code == 204
    for unknown in (chat, new_id()):
        missing = client.get(f"{API}/conversations/{unknown}/lore")
        assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")


def test_the_books_of_a_group_are_those_that_each_character_reads(client: TestClient, engine: Engine) -> None:
    """T-LOR-12 (ADR 0118): the reasons say who reads a book, as the replies of each character do."""
    dario, chiara = add_character(engine, "Dario"), add_character(engine, "Chiara")
    aldara, brume, cenere, dorsale = (
        make_world(client, name)["id"] for name in ("Aldara", "Brume", "Cenere", "Dorsale")
    )
    body = {"character_id": dario, "other_character_ids": [chiara], "world_ids": [aldara]}
    group = client.post(f"{API}/conversations", json=body).json()["id"]
    link(client, brume, character_id=chiara)
    link(client, cenere, character_id=chiara)
    link(client, cenere, character_id=dario)
    link(client, dorsale, character_id=dario)
    assert client.post(f"{API}/lore/books/{dorsale}/archive").status_code == 200
    for member in (chiara, dario):
        own = client.get(f"{API}/characters/{member}/lore").json()["id"]
        entry = {"content": "Ha paura dei temporali.", "constant": True}
        assert client.post(f"{API}/lore/books/{own}/entries", json=entry).status_code == 201

    listed = books_of(client, group)
    assert [(item["name"], [reason["character_name"] for reason in item["reasons"]]) for item in listed] == [
        ("Aldara", [None]),
        ("Brume", ["Chiara"]),
        ("Cenere", ["Dario", "Chiara"]),
        ("Dorsale", ["Dario"]),
        ("Dario", ["Dario"]),
        ("Chiara", ["Chiara"]),
    ]

    def books_of_a_reply(member: str) -> set[str]:
        return read(engine, lambda connection: {book.id for book in reply_books(connection, member, group)})

    for member in (dario, chiara):
        shown = {
            item["book_id"]
            for item in listed
            if item["read"] and any(reason["character_id"] in (None, member) for reason in item["reasons"])
        }
        assert shown == books_of_a_reply(member)

    # A character that left takes along the worlds that it alone brought (ADR 0120).
    write(engine, lambda connection: remove_member(connection, group, chiara))
    left = books_of(client, group)
    assert [(item["name"], [reason["character_name"] for reason in item["reasons"]]) for item in left] == [
        ("Aldara", [None]),
        ("Cenere", ["Dario"]),
        ("Dorsale", ["Dario"]),
        ("Dario", ["Dario"]),
    ]
    for world, chats in ((aldara, [group]), (brume, []), (cenere, [group])):
        rows = client.get(f"{API}/conversations", params={"world_id": world}).json()["items"]
        assert [row["id"] for row in rows] == chats


def test_a_conversation_copies_its_scenarios_links_and_later_scenario_changes_do_not_reach_it(
    client: TestClient, engine: Engine
) -> None:
    character_id = add_character(engine)
    scenario = make_scenario(client)
    kept = make_world(client, "Aldara")
    removed = make_world(client, "Brume")
    added = make_world(client, "Cenere")
    scenario_links = {
        world["id"]: client.post(f"{API}/lore/books/{world['id']}/links", json={"scenario_id": scenario["id"]}).json()
        for world in (kept, removed)
    }

    started = client.post(f"{API}/conversations", json={"character_id": character_id, "scenario_id": scenario["id"]})
    assert started.status_code == 201, started.text
    conversation_id = started.json()["id"]
    for world in (kept, removed):
        copies = [link for link in links_of(client, world["id"]) if link["conversation_id"] is not None]
        assert [link["conversation_id"] for link in copies] == [conversation_id]
        assert copies[0]["id"] != scenario_links[world["id"]]["id"]
        assert (copies[0]["scenario_id"], copies[0]["character_id"]) == (None, None)

    assert client.delete(f"{API}/lore/links/{scenario_links[removed['id']]['id']}").status_code == 204
    assert client.post(f"{API}/lore/books/{added['id']}/links", json={"scenario_id": scenario["id"]}).status_code == 201

    def conversation_worlds(conversation: str) -> list[str]:
        return sorted(
            world["id"]
            for world in (kept, removed, added)
            if any(link["conversation_id"] == conversation for link in links_of(client, world["id"]))
        )

    assert conversation_worlds(conversation_id) == sorted([kept["id"], removed["id"]])
    later = client.post(f"{API}/conversations", json={"character_id": character_id, "scenario_id": scenario["id"]})
    assert conversation_worlds(later.json()["id"]) == sorted([kept["id"], added["id"]])

    plain = client.post(f"{API}/conversations", json={"character_id": character_id}).json()
    assert conversation_worlds(plain["id"]) == []


def test_deleting_a_scenario_keeps_the_links_its_conversations_copied(client: TestClient, engine: Engine) -> None:
    character_id = add_character(engine)
    scenario = make_scenario(client)
    world = make_world(client)
    client.post(f"{API}/lore/books/{world['id']}/links", json={"scenario_id": scenario["id"]})
    conversation = client.post(
        f"{API}/conversations", json={"character_id": character_id, "scenario_id": scenario["id"]}
    ).json()
    assert client.delete(f"{API}/scenarios/{scenario['id']}").status_code == 204
    assert [link["conversation_id"] for link in links_of(client, world["id"])] == [conversation["id"]]


def test_the_copy_of_a_world_is_a_new_active_world_and_an_own_book_has_none(client: TestClient, engine: Engine) -> None:
    """T-LOR-13 (ADR 0118): the route; `test_lore.py` compares the entries."""
    world = make_world(client, "Aldara", description="Un regno di mare.", scan_depth=6, token_budget=300)
    book = f"{API}/lore/books/{world['id']}"
    assert client.post(f"{book}/entries", json={"content": "Un faro.", "keys": ["faro"]}).status_code == 201
    assert client.post(f"{book}/links", json={"character_id": add_character(engine)}).status_code == 201

    response = client.post(f"{book}/duplicate")
    assert response.status_code == 201, response.text
    copy = response.json()
    changed = {name: copy[name] for name in ("id", "created_at", "updated_at")}
    assert copy == {**world, **changed, "name": "Aldara (copia)", "entry_count": 1}
    assert copy["id"] != world["id"]
    assert [item["id"] for item in client.get(f"{API}/lore/worlds").json()["items"]] == [world["id"], copy["id"]]
    assert (len(links_of(client, world["id"])), links_of(client, copy["id"])) == (1, [])

    own = client.get(f"{API}/characters/{add_character(engine)}/lore").json()["id"]
    refused = client.post(f"{API}/lore/books/{own}/duplicate")
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    missing = client.post(f"{API}/lore/books/{new_id()}/duplicate")
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")


def test_every_change_of_a_world_or_a_link_is_announced_once_and_a_refused_one_never(
    settings: Settings, engine: Engine
) -> None:
    """T-MSG-24: the open pages read the worlds again, so each event names the book and follows a stored change."""
    upgrade_to_head(engine)
    app = create_app(settings, engine)
    client = TestClient(app, base_url="http://localhost:4200")
    character_id = add_character(engine)

    def announced() -> list[tuple[str, Any]]:
        events = app.state.events.missed(0, app.state.boot_id)
        assert events is not None
        return [(event.type, event.data) for event in events]

    world = make_world(client)
    book = f"{API}/lore/books/{world['id']}"
    file = json.dumps({"spec": "lorebook_v3", "data": {"name": "Brume", "extensions": {}, "entries": []}})
    imported = client.post(
        f"{API}/lore/worlds/import", files={"file": ("brume.json", file.encode(), "application/json")}
    )
    assert imported.status_code == 201, imported.text
    assert client.put(book, json={"name": "Aldara II"}).status_code == 200
    link = client.post(f"{book}/links", json={"character_id": character_id})
    assert link.status_code == 201
    assert client.delete(f"{API}/lore/links/{link.json()['id']}").status_code == 204
    assert client.post(f"{book}/archive").status_code == 200
    assert client.post(f"{book}/unarchive").status_code == 200
    copied = client.post(f"{book}/duplicate")
    assert copied.status_code == 201, copied.text
    # An entry changes neither the list of the worlds nor which chats read one.
    assert client.post(f"{book}/entries", json={"content": "Il faro di Aldara."}).status_code == 201
    several = client.post(f"{book}/entries/batch", json={"entries": [{"content": "Il porto di Aldara."}]})
    assert several.status_code == 201
    assert client.delete(book).status_code == 204

    ids = [world["id"], imported.json()["book"]["id"], *[world["id"]] * 5, copied.json()["id"], world["id"]]
    assert announced() == [("lore.updated", {"book_id": book_id}) for book_id in ids]

    refused = [
        client.post(f"{API}/lore/worlds", json={"name": " "}),
        client.post(f"{API}/lore/worlds", json={"name": "Brume", "entries": [{"content": " "}]}),
        client.post(f"{API}/lore/worlds/import", files={"file": ("rotto.json", b"{", "application/json")}),
        client.put(book, json={"name": "Aldara"}),
        client.post(f"{book}/archive"),
        client.post(f"{book}/unarchive"),
        client.post(f"{book}/duplicate"),
        client.post(f"{book}/links", json={"character_id": character_id}),
        client.delete(book),
        client.delete(f"{API}/lore/links/{link.json()['id']}"),
    ]
    assert [response.status_code for response in refused] == [422, 422, 422, *[404] * 7]
    assert len(announced()) == len(ids)


def test_match_answers_each_entry_with_its_key_or_its_reason(client: TestClient) -> None:
    world = make_world(client)
    ids = {}
    for name, body in {
        "lupo": {"title": "Lupo", "content": "Un lupo.", "keys": ["lupo"]},
        "sogno": {"content": "Un faro.", "keys": ["faro"], "exclude_keys": ["sogno"]},
        "spento": {"content": "Spento.", "keys": ["faro"], "enabled": False},
        "sempre": {"content": "Sempre.", "constant": True},
        "nave": {"content": "Una nave.", "keys": ["nave"]},
    }.items():
        response = client.post(f"{API}/lore/books/{world['id']}/entries", json=body)
        assert response.status_code == 201, response.text
        ids[name] = response.json()["id"]

    response = client.post(
        f"{API}/lore/books/{world['id']}/match", json={"text": "Nel sogno vidi i lupi e un faro.", "language": "it"}
    )

    assert response.status_code == 200, response.text
    found = {item["entry_id"]: item for item in response.json()["items"]}
    assert len(found) == 5
    assert (found[ids["lupo"]]["active"], found[ids["lupo"]]["matched_key"]) == (True, "lupo")
    assert (found[ids["sogno"]]["reason"], found[ids["sogno"]]["excluded_key"]) == ("excluded", "sogno")
    assert found[ids["spento"]]["reason"] == "disabled"
    assert found[ids["sempre"]]["reason"] == "constant"
    assert found[ids["nave"]]["reason"] == "no_key_matched"


def test_match_refuses_a_missing_text_and_an_unknown_book(client: TestClient) -> None:
    world = make_world(client)
    url = f"{API}/lore/books/{world['id']}/match"

    assert client.post(url, json={"language": "it"}).status_code == 422
    assert client.post(url, json={"text": "x" * 20_001}).status_code == 422
    assert client.post(f"{API}/lore/books/{new_id()}/match", json={"text": "x"}).status_code == 404
