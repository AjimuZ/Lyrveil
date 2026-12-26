"""T-CHR-29, integration part (ADR 0119): the route that fills a character's own book with the lore of a card, on a
migrated database. What enters the book and what is counted as left out, that a keyword wakes an entry and nothing else
does, that a book with entries is never touched, and that a refused file leaves nothing behind. Which entries can be
used is in tests/unit/test_ai_card_lore.py."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from integration.test_ai_card import FAMOUS, MINOR, read
from integration.test_look_reading import refusal, stored
from integration.test_lore_api import add_character
from integration.test_reply_streaming import API, APP_URL
from lyrveil.api.ai_card import MAX_CARD_BODY_BYTES
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings
from unit.test_ai_card import as_chunk, as_json, v2
from unit.test_character_picture import image, with_chunks

HAS_ENTRIES = "Il personaggio ha già delle voci di lore: aggiungi le nuove a mano."
NO_LORE = "In questa card non ci sono voci di lore."
NO_USABLE_LORE = "Nessuna voce di lore di questa card si può usare."
BOOK: dict[str, Any] = {
    "name": "Harbour",
    "scan_depth": 9,
    "entries": [
        {"keys": ["harbour"], "content": "{{char}} knows every ship.", "constant": True, "insertion_order": 20},
        {"keys": ["storm"], "content": "The storms last for days.", "name": "Storms", "insertion_order": 10},
        {"keys": ["/rain|wind/i"], "content": "Rain.", "use_regex": True, "insertion_order": 30},
        {"keys": [], "content": "Nothing wakes this one.", "constant": True},
        {"keys": ["school"], "content": "Full of children."},
    ],
}
CARD = v2(character_book=BOOK)


@pytest.fixture
def media(tmp_path: Path) -> Path:
    return tmp_path / "data" / "media"


@pytest.fixture
def client(settings: Settings, engine: Engine, media: Path) -> TestClient:
    upgrade_to_head(engine)
    app = create_app(settings, engine, media_store=MediaStore(media))
    return TestClient(app, base_url=APP_URL, raise_server_exceptions=False)


def new_character(engine: Engine, first_name: str = "Mia", last_name: str = "", language: str = "en") -> str:
    character_id = add_character(engine, first_name)
    statement = "UPDATE characters SET last_name = :last_name, primary_language = :language WHERE id = :id"
    values = {"last_name": last_name, "language": language, "id": character_id}
    write(engine, lambda connection: connection.execute(text(statement), values))
    return character_id


def send(client: TestClient, character_id: str, data: bytes) -> Any:
    url = f"{API}/characters/{character_id}/lore/import"
    return client.post(url, files={"file": ("mia.png", data, "application/octet-stream")})


def entries_of(client: TestClient, book_id: str) -> list[dict[str, Any]]:
    response = client.get(f"{API}/lore/books/{book_id}/entries")
    assert response.status_code == 200, response.text
    items: list[dict[str, Any]] = response.json()["items"]
    return items


@pytest.mark.parametrize("data", [as_json(CARD), with_chunks(image(), as_chunk(CARD))], ids=["json", "png"])
def test_the_lore_of_a_card_fills_the_own_book(client: TestClient, engine: Engine, media: Path, data: bytes) -> None:
    character_id = new_character(engine)
    before, files = stored(engine, media)
    response = send(client, character_id, data)
    assert response.status_code == 201, response.text
    book, report = response.json()["book"], response.json()["report"]
    assert report == {"entries": 3, "disabled": 1, "left_out": 2}
    # The number that the reading of the card told.
    assert read(client, CARD)["lore_entries"] == report["entries"] == book["entry_count"]
    # The book is the one that opening the lore of the character makes, not that of the card.
    assert (book["kind"], book["character_id"], book["name"]) == ("character", character_id, "Mia")
    assert (book["scan_depth"], book["token_budget"], book["description"]) == (4, None, "")
    assert client.get(f"{API}/characters/{character_id}/lore").json() == book

    found = entries_of(client, book["id"])
    assert [(one["title"], one["content"], one["keys"], one["enabled"]) for one in found] == [
        ("Storms", "The storms last for days.", ["storm"], True),
        ("", "{{char}} knows every ship.", ["harbour"], True),
        ("", "Rain.", ["/rain|wind/i"], False),
    ]
    assert not any(one["constant"] for one in found)
    # Nothing else is kept: no job, no asset, no file.
    after, files_after = stored(engine, media)
    assert after == before | {"lore_books": before["lore_books"] + 1, "lore_entries": before["lore_entries"] + 3}
    assert files_after == files


def test_only_its_keyword_wakes_an_entry_in_the_language_of_the_character(client: TestClient, engine: Engine) -> None:
    book = send(client, new_character(engine), as_json(CARD)).json()["book"]

    def active(said: str) -> list[str]:
        response = client.post(f"{API}/lore/books/{book['id']}/match", json={"text": said})
        return [item["matched_key"] for item in response.json()["items"] if item["active"]]

    assert active("How was your day?") == []
    # The plural says that the keys were stemmed in English, the language of the character.
    assert active("I saw two storms from the harbour") == ["storm", "harbour"]


def test_a_book_that_was_only_opened_keeps_its_settings(client: TestClient, engine: Engine) -> None:
    character_id = new_character(engine)
    empty = client.get(f"{API}/characters/{character_id}/lore").json()
    settings = {"name": "Il porto", "description": "Le mie note", "scan_depth": 7, "token_budget": 300}
    assert client.put(f"{API}/lore/books/{empty['id']}", json=settings).status_code == 200
    book = send(client, character_id, as_json(CARD)).json()["book"]
    assert {name: book[name] for name in settings} == settings
    assert (book["id"], book["entry_count"]) == (empty["id"], 3)


def test_a_book_with_entries_is_never_touched(client: TestClient, engine: Engine) -> None:
    character_id = new_character(engine)
    book = client.get(f"{API}/characters/{character_id}/lore").json()
    typed = client.post(f"{API}/lore/books/{book['id']}/entries", json={"content": "La mia voce.", "keys": ["faro"]})
    assert typed.status_code == 201, typed.text
    # A file that holds no card is not even read: the reason that comes first is the one to act on.
    for data in (as_json(CARD), b"%PDF-1.7"):
        response = send(client, character_id, data)
        assert refusal(response) == (409, "CONFLICT")
        assert response.json()["detail"] == HAS_ENTRIES
    assert entries_of(client, book["id"]) == [typed.json()]


def test_an_unknown_character_is_not_found(client: TestClient) -> None:
    assert refusal(send(client, "missing", as_json(CARD))) == (404, "NOT_FOUND")


@pytest.mark.parametrize(
    ("raw", "code", "detail"),
    [
        (v2(), "IMPORT_INVALID", NO_LORE),
        (v2(character_book={"entries": [{"keys": ["sea"], "content": " "}]}), "IMPORT_INVALID", NO_LORE),
        (v2(character_book={"entries": BOOK["entries"][3:]}), "IMPORT_INVALID", NO_USABLE_LORE),
        ({"spec": "lorebook_v3", "data": BOOK}, "IMPORT_INVALID", "non è una character card"),
        # What the reading of the card refuses gives no lore either.
        (v2(character_book=BOOK, description="{{char}} is 16."), "CONTENT_POLICY_BLOCKED", MINOR),
        (v2(character_book=BOOK, creator_notes="She is 16."), "CONTENT_POLICY_BLOCKED", MINOR),
        (v2(character_book=BOOK, name="Taylor Swift"), "REAL_PERSON_REFUSED", FAMOUS),
        (
            v2(character_book={"entries": [*BOOK["entries"], {"keys": ["Mia"], "content": "Mia is 16."}]}),
            "CONTENT_POLICY_BLOCKED",
            MINOR,
        ),
        (
            v2(character_book={"entries": [*BOOK["entries"], {"keys": ["Lia"], "content": "Lia Conti is 16."}]}),
            "CONTENT_POLICY_BLOCKED",
            MINOR,
        ),
    ],
)
def test_a_refused_file_leaves_nothing_behind(
    client: TestClient, engine: Engine, media: Path, raw: dict[str, Any], code: str, detail: str
) -> None:
    # The last card has an adult Mia and says the age of a Lia, which is how the user called the new character.
    character_id = new_character(engine, "Lia", "Conti")
    before = stored(engine, media)
    response = send(client, character_id, as_json(raw))
    assert refusal(response) == (422, code)
    assert detail in response.json()["detail"]
    assert stored(engine, media) == before


def test_a_body_that_is_too_large_or_incomplete_is_refused(client: TestClient, engine: Engine) -> None:
    character_id = new_character(engine)
    assert refusal(send(client, character_id, bytes(MAX_CARD_BODY_BYTES))) == (413, "PAYLOAD_TOO_LARGE")
    response = client.post(f"{API}/characters/{character_id}/lore/import", files={"card": ("mia.json", b"{}")})
    assert refusal(response) == (422, "VALIDATION_ERROR")
