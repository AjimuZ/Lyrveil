"""T-CHR-15 through the API on a real database: the character picture (ADR 0073). The export with `format=png` is the
primary avatar with the card inside; importing it creates a new character whose primary avatar is the picture and
queues no drawing; a picture is refused when it holds no character, a primary avatar in its document, a minor or a
broken PNG; a character without a primary avatar cannot be exported as a picture."""

import io
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine

from integration.test_character_exchange import CARD, CHARACTERS, assets_of, picture, queued_jobs, upload
from lyrveil.main import create_app
from lyrveil.media.character_picture import read_picture, write_picture
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings
from unit.test_character_picture import itxt, with_chunks


@pytest.fixture
def client(settings: Settings, engine: Engine, tmp_path: Path) -> TestClient:
    upgrade_to_head(engine)
    app = create_app(settings, engine, media_store=MediaStore(tmp_path / "data" / "media"))
    return TestClient(app, base_url="http://localhost:4200", raise_server_exceptions=False)


def create_with_avatar(client: TestClient) -> str:
    response = client.post(CHARACTERS, json=CARD)
    assert response.status_code == 201, response.text
    character_id = str(response.json()["id"])
    upload(client, character_id, picture("PNG", (200, 40, 40)), "image/png")
    upload(client, character_id, picture("JPEG", (10, 120, 200)), "image/jpeg", kind="reference")
    return character_id


def export_png(client: TestClient, character_id: str, include_assets: bool = True) -> Any:
    return client.get(f"{CHARACTERS}/{character_id}/export", params={"format": "png", "include_assets": include_assets})


def import_png(client: TestClient, data: bytes) -> Any:
    return client.post(f"{CHARACTERS}/import", files={"file": ("nerea.lyrveil.png", data, "image/png")})


def test_a_picture_round_trip_keeps_the_card_and_makes_the_picture_the_avatar(
    client: TestClient, engine: Engine
) -> None:
    source = create_with_avatar(client)
    response = export_png(client, source)
    assert response.status_code == 200, response.text
    assert response.headers["content-type"] == "image/png"
    assert response.headers["content-disposition"] == 'attachment; filename="nerea.lyrveil.png"'
    document = json.loads(read_picture(response.content).document)
    assert [asset["kind"] for asset in document["assets"]] == ["reference"]
    assert Image.open(io.BytesIO(response.content)).size == (64, 48)

    imported = import_png(client, response.content)

    assert imported.status_code == 201, imported.text
    body = imported.json()
    assert (body["assets_imported"], body["assets_without_data"], body["avatar_job"]) == (2, 0, None)
    assert queued_jobs(engine) == []
    new_id = body["character"]["id"]
    assert client.get(f"{CHARACTERS}/{new_id}").json()["card"] == client.get(f"{CHARACTERS}/{source}").json()["card"]
    copied = assets_of(client, new_id)
    assert sorted((item["kind"], item["is_primary"]) for item in copied) == [("avatar", True), ("reference", False)]
    avatar = next(item for item in copied if item["is_primary"])
    assert avatar["media_type"] == "image/png"


def test_a_picture_written_outside_lyrveil_imports(client: TestClient) -> None:
    """What the Forgia personaggi app writes: a JPEG turned into a picture with a document that lists no asset."""
    document = {
        "format": "lyrveil.character",
        "format_version": 1,
        "exported_at": "2026-12-17T10:00:00Z",
        "generator": {"app": "forgia-personaggi", "version": "1"},
        "character": CARD,
        "assets": [],
    }
    imported = import_png(client, write_picture(picture("JPEG", (90, 90, 90)), document))
    assert imported.status_code == 201, imported.text
    assert imported.json()["avatar_job"] is None
    items = assets_of(client, imported.json()["character"]["id"])
    assert [(item["kind"], item["is_primary"]) for item in items] == [("avatar", True)]


def test_a_character_without_a_primary_avatar_is_not_exported_as_a_picture(client: TestClient) -> None:
    response = client.post(CHARACTERS, json=CARD)
    character_id = response.json()["id"]
    refused = export_png(client, character_id)
    assert refused.status_code == 409
    assert "avatar principale" in refused.json()["detail"]
    assert client.get(f"{CHARACTERS}/{character_id}/export", params={"format": "gif"}).status_code == 422


def mutated(client: TestClient, change: dict[str, Any]) -> bytes:
    source = create_with_avatar(client)
    read = read_picture(export_png(client, source).content)
    document = json.loads(read.document)
    document.update(change)
    return write_picture(read.image, document)


def test_a_picture_that_flags_another_primary_avatar_is_refused(client: TestClient) -> None:
    flagged = {"assets": [{"kind": "avatar", "is_primary": True, "media_type": "image/png", "sha256": "0" * 64}]}
    before = len(client.get(CHARACTERS).json()["items"])
    refused = import_png(client, mutated(client, flagged))
    assert refused.status_code == 422
    assert refused.json()["code"] == "IMPORT_INVALID"
    assert len(client.get(CHARACTERS).json()["items"]) == before + 1  # only the source


def test_a_picture_with_a_minor_or_without_a_character_is_refused(client: TestClient) -> None:
    minor = mutated(client, {"character": {**CARD, "identity": {**CARD["identity"], "age": 16}}})
    assert import_png(client, minor).status_code == 422
    plain = picture("PNG", (1, 2, 3))
    refused = import_png(client, plain)
    assert refused.status_code == 422
    assert "non contiene un personaggio" in refused.json()["detail"]
    assert import_png(client, plain[:30]).status_code == 422
    broken = import_png(client, with_chunks(plain, itxt(b"{")))
    assert (broken.json()["code"], broken.json()["detail"]) == ("IMPORT_INVALID", "Il file non è un JSON valido.")
