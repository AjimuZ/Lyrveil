"""T-LOR-08 through the API on a real database (P12.4): a `lorebook_v3` file imports as a world and exports with every
field, and a file that is not a lorebook, or describes a minor, stores nothing."""

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings

API = "/api/v1"


@pytest.fixture
def client(settings: Settings, engine: Engine, tmp_path: Path) -> TestClient:
    upgrade_to_head(engine)
    app = create_app(settings, engine, media_store=MediaStore(tmp_path / "data" / "media"))
    return TestClient(app, base_url="http://localhost:4200", raise_server_exceptions=False)


def entry(keys: list[str], content: str, order: int, **fields: Any) -> dict[str, Any]:
    return {"keys": keys, "content": content, "extensions": {}, "enabled": True, "insertion_order": order, **fields}


def upload_lorebook(client: TestClient, document: object) -> Any:
    content = json.dumps(document).encode("utf-8")
    return client.post(f"{API}/lore/worlds/import", files={"file": ("book.json", content, "application/json")})


LOREBOOK: dict[str, Any] = {
    "spec": "lorebook_v3",
    "data": {
        "name": "Aldara",
        "description": "Un regno di mare.",
        "scan_depth": 6,
        "token_budget": 2048,
        "recursive_scanning": True,
        "extensions": {"tool": {"x": 1}},
        "custom_book_field": "kept",
        "entries": [
            entry(
                ["faro", "lanterna"],
                "@@depth 4\n@@position after_desc\nIl faro di Aldara è spento da un secolo.",
                10,
                case_sensitive=False,
                use_regex=False,
                constant=False,
                name="Il faro",
                priority=5,
                id=7,
                comment="Nota",
                selective=True,
                secondary_keys=["notte"],
                position="after_char",
                unknown_field=[1, 2],
            ),
            entry(
                ["porto"], "Il porto chiude al tramonto.", 20, use_regex=False, selective=False, secondary_keys=["nave"]
            ),
            entry(["/re(gno|ame)/i"], "Il regno ha tre isole.", 30, use_regex=True, id=9),
            entry(["lui"], "Una voce senza chiavi utili.", 40, use_regex=False),
        ],
    },
}


def test_a_lorebook_round_trip_keeps_every_field(client: TestClient) -> None:
    """T-LOR-08: import as a world, then export: every field of the file comes back, and so do the decorators that
    were not applied, as lines at the start of the content."""
    response = upload_lorebook(client, LOREBOOK)
    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["book"]["kind"], body["book"]["name"], body["book"]["token_budget"]) == ("world", "Aldara", None)
    assert body["report"]["entries"] == 4
    assert [(item["index"], item["reason"]) for item in body["report"]["items"]] == [
        (2, "use_regex"),
        (3, "keys_left_out"),
        (3, "no_usable_key"),
    ]

    exported = client.get(f"{API}/lore/books/{body['book']['id']}/export")
    assert exported.status_code == 200, exported.text
    assert exported.headers["content-disposition"] == 'attachment; filename="aldara.lorebook.json"'
    document = exported.json()
    assert document["spec"] == "lorebook_v3"
    original = LOREBOOK["data"]
    for name, value in original.items():
        if name != "entries":
            assert document["data"][name] == value, name
    for source, written in zip(original["entries"], document["data"]["entries"], strict=True):
        for name, value in source.items():
            assert written[name] == value, name

    # The exported file imports again into an equal world.
    again = upload_lorebook(client, document)
    assert again.status_code == 201, again.text
    second = client.get(f"{API}/lore/books/{again.json()['book']['id']}/export").json()
    assert second == document


def test_a_file_that_is_not_a_lorebook_or_describes_a_minor_stores_nothing(client: TestClient, engine: Engine) -> None:
    wrong = upload_lorebook(client, {"spec": "chara_card_v3", "data": {"name": "Aldara"}})
    assert (wrong.status_code, wrong.json()["code"]) == (422, "IMPORT_INVALID")
    document = json.loads(json.dumps(LOREBOOK))
    document["data"]["entries"][1]["content"] = "Una bambina di sette anni abita al porto."
    blocked = upload_lorebook(client, document)
    assert (blocked.status_code, blocked.json()["code"]) == (422, "CONTENT_POLICY_BLOCKED")
    assert "data.entries[1].content" in blocked.json()["detail"]
    assert client.get(f"{API}/lore/worlds").json()["items"] == []
    assert client.get(f"{API}/lore/books/missing/export").status_code == 404
