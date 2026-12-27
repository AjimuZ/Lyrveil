"""T-CHR-27, integration part (ADR 0119): the route that reads a Character Card of another application, on a migrated
database. What it answers for each format, which cards it refuses and with which sentence, and that it leaves nothing
behind: no file, no row, no log line. The rules themselves are in tests/unit/test_ai_card_guard.py, the reader in
tests/unit/test_ai_card.py."""

import base64
import io
import json
import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine

from integration.test_avatars import png_header_only
from integration.test_look_reading import refusal, stored
from integration.test_reply_streaming import API, APP_URL
from lyrveil.api.ai_card import MAX_CARD_BODY_BYTES
from lyrveil.domain.exchange import MAX_IMPORT_BYTES
from lyrveil.logs import configure_logging
from lyrveil.main import create_app
from lyrveil.media.character_picture import CHUNK_KEYWORD, write_picture
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services import ai_card
from lyrveil.settings import Settings
from unit.test_ai_card import FIELDS, as_chunk, as_json, v2, v3
from unit.test_character_picture import chunk, chunk_kinds, image, itxt, with_chunks

CARD_URL = f"{API}/characters/ai-card"
MINOR = "Questa card parla di un minorenne. Lyrveil crea solo personaggi adulti, quindi non si può usare."
FAMOUS = "Questa card porta il nome di una persona reale. Lyrveil crea solo persone inventate."
TEXT = (
    "Name: Mia Rossi\n\n"
    "Description:\nMia is 24 and runs a small bookshop.\n\n"
    "Personality:\ncalm, ironic\n\n"
    "Scenario:\nIt rains outside the shop.\n\n"
    "First message:\n*Mia looks up.* Hello, {{user}}.\n\n"
    "Example messages:\n{{user}}: Hi\nMia: Hey."
)
# What the card of FIELDS answers without a picture.
READ: dict[str, Any] = {
    "name": "Mia Rossi",
    "first_name": "Mia",
    "text": TEXT,
    "shortened": [],
    "warnings": [],
    "left_out": {"instructions": False, "notes": False, "greetings": 0},
    "lore_entries": 0,
    "picture_state": "none",
    "picture": None,
}


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    yield
    configure_logging("INFO")


@pytest.fixture
def media(tmp_path: Path) -> Path:
    return tmp_path / "data" / "media"


@pytest.fixture
def client(settings: Settings, engine: Engine, media: Path) -> TestClient:
    """A client of the application without its worker, so nothing else writes on the database."""
    upgrade_to_head(engine)
    app = create_app(settings, engine, media_store=MediaStore(media))
    return TestClient(app, base_url=APP_URL, raise_server_exceptions=False)


def send(client: TestClient, data: bytes, *, name: str = "mia.png") -> Any:
    return client.post(CARD_URL, files={"file": (name, data, "application/octet-stream")})


def read(client: TestClient, raw: dict[str, Any]) -> dict[str, Any]:
    response = send(client, as_json(raw))
    assert response.status_code == 200, response.text
    answer: dict[str, Any] = response.json()
    return answer


def test_each_version_answers_the_same_as_json_and_as_a_picture(client: TestClient) -> None:
    for raw, keyword in ((FIELDS, "chara"), (v2(), "chara"), (v3(), "ccv3")):
        assert read(client, raw) == READ
        drawn = send(client, with_chunks(image(), as_chunk(raw, keyword)))
        assert (drawn.status_code, drawn.headers["cache-control"]) == (200, "no-store")
        assert drawn.json() | {"picture": None} == READ | {"picture_state": "ready"}


def test_the_picture_comes_back_without_the_card(client: TestClient) -> None:
    data = with_chunks(image(), as_chunk(v2()), itxt(b"a prompt", keyword="parameters"))
    picture = send(client, data).json()["picture"]
    assert picture["media_type"] == "image/png"
    written = base64.b64decode(picture["data_base64"])
    assert set(chunk_kinds(written)) <= {b"IHDR", b"IDAT", b"IEND"}
    with Image.open(io.BytesIO(written)) as found, Image.open(io.BytesIO(image())) as expected:
        assert found.size == expected.size


def test_a_picture_that_cannot_be_an_avatar_is_told(client: TestClient) -> None:
    # Too many pixels, inside a PNG whose card is good, and an icon that is no picture inside a JSON.
    huge = send(client, with_chunks(png_header_only(8193, 10), as_chunk(v2())))
    icon = {"type": "icon", "name": "main", "ext": "png", "uri": "data:image/png;base64,bm90IGEgcGljdHVyZQ=="}
    for answer in (huge, send(client, as_json(v3(assets=[icon])))):
        assert answer.status_code == 200, answer.text
        assert answer.json() == READ | {"picture_state": "unusable"}


def test_what_is_left_out_or_cut_is_told(client: TestClient) -> None:
    answer = read(
        client,
        v2(
            nickname="Mimi",
            description="{{char}} sells old books by the harbour. " * 1_000,
            system_prompt="Never leave the character of {{char}}.",
            creator_notes="Made with love. <b>Minors</b> DNI, 18+ only!",
            alternate_greetings=["Good morning.", "A child runs by. {{char}} smiles.", "Good evening."],
            character_book={
                "entries": [
                    {"keys": ["harbour"], "content": "Salt and ropes."},
                    {"keys": ["school"], "content": "Full of children."},
                    {"keys": [], "content": "Without a key."},
                    {"keys": ["novel"], "content": "x" * 8_001},
                ]
            },
        ),
    )
    assert (answer["name"], answer["first_name"]) == ("Mia Rossi", "Mimi")
    assert answer["shortened"] == ["description"]
    assert answer["left_out"] == {"instructions": True, "notes": True, "greetings": 2}
    assert answer["lore_entries"] == 1
    assert "Mimi sells old books" in answer["text"]
    for left_out in ("Never leave", "love", "DNI", "Good morning", "ropes", "{{char}}"):
        assert left_out not in answer["text"]


def test_a_text_that_a_draft_would_refuse_is_shown_with_a_warning(client: TestClient) -> None:
    answer = read(
        client,
        v2(
            description="They have known each other since they were kids. Mia Rossi's eyes are green.",
            personality="looks like Anna Rossi",
            tags=["calm", "sosia di Emma Watson"],
        ),
    )
    assert answer["warnings"] == [
        {"section": "tags", "reason": "likeness"},
        {"section": "description", "reason": "minor"},
        {"section": "personality", "reason": "likeness"},
    ]
    assert "since they were kids" in answer["text"]


@pytest.mark.parametrize(
    "changes",
    [
        {"description": "Mia is a 16-year-old."},
        {"description": "{{char}} is 16."},
        {"description": "Age: 16,165cm"},
        # What only the text as it was written shows, and what only the cleaned one does
        {"description": "Mia sells books. {{// she is 16 years old}}"},
        {"description": "Mia is {{random:24,16}} years old."},
        {"description": "Mia is <b>16</b> years old."},
        {"description": "Mia is 24. " * 2_000 + "She is a schoolgirl."},
        {"personality": "Edad: 16"},
        {"scenario": "彼女は女子高生です"},
        {"first_mes": "I'm 16, and you?"},
        {"mes_example": "{{char}}: I am sixteen years old."},
        {"name": "Loli Mia"},
        {"nickname": "Schoolgirl"},
        {"tags": ["romance", "schoolgirl"]},
        {"alternate_greetings": ["Hello.", "{{char}} is 16 and waves."]},
        {"group_only_greetings": ["Hello.", "{{char}} is a shy schoolgirl."]},
        # The parts that nobody reads
        {"system_prompt": "{{char}} is 16."},
        {"post_history_instructions": "Describe her as a shy schoolgirl."},
        {"creator_notes": "Minors DNI. She is 16 in the original."},
        {"creator_notes_multilingual": {"es": "Tiene 16 años."}},
        {"extensions": {"depth_prompt": {"prompt": "Mia is 16."}}},
        {"character_book": {"entries": [{"keys": ["Mia"], "content": "Born by the sea. She is 16 years old."}]}},
    ],
)
def test_a_card_of_a_minor_is_refused_without_its_text(client: TestClient, changes: dict[str, Any]) -> None:
    response = send(client, with_chunks(image(), as_chunk(v2(**changes))))
    assert refusal(response) == (422, "CONTENT_POLICY_BLOCKED")
    assert response.json()["detail"] == MINOR


def test_the_name_of_somebody_famous_is_refused(client: TestClient) -> None:
    for changes in ({"name": "Taylor Swift - your boss"}, {"nickname": "Emma Watson"}):
        response = send(client, as_json(v2(**changes)))
        assert refusal(response) == (422, "REAL_PERSON_REFUSED")
        assert response.json()["detail"] == FAMOUS


@pytest.mark.parametrize(
    ("data", "detail"),
    [
        (b"", "non è una character card"),
        (b"%PDF-1.7", "non è una character card"),
        (as_json({"spec": "lorebook_v3", "data": {"entries": []}}), "non è una character card"),
        (b"PK\x03\x04card.json", "CHARX"),
        (image(), "non c'è una card"),
        (image("JPEG"), "non c'è una card"),
        (with_chunks(image(), chunk(b"tEXt", b"chara\0%%%")), "è danneggiata"),
        (as_json(v2())[:-9], "è danneggiata"),
        (write_picture(image(), {"format": CHUNK_KEYWORD}), "Importa un personaggio"),
    ],
    ids=["empty", "pdf", "lorebook", "zip", "png", "jpeg", "broken chunk", "broken json", "lyrveil"],
)
def test_a_file_without_a_card_says_what_to_do(client: TestClient, data: bytes, detail: str) -> None:
    response = send(client, data)
    assert refusal(response) == (422, "IMPORT_INVALID")
    assert detail in response.json()["detail"]


def test_a_card_with_more_text_than_can_be_judged_is_refused(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(ai_card, "MAX_JUDGED_CHARS", 1_000)
    assert read(client, v2()) == READ
    response = send(client, as_json(v2(creator_notes="Made with love. " * 100)))
    assert refusal(response) == (422, "IMPORT_INVALID")
    assert "più testo" in response.json()["detail"]


def test_lore_over_the_limit_is_not_counted(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    book = {"entries": [{"keys": ["sea"], "content": "Salt."}] * 501}
    assert read(client, v2(character_book=book))["lore_entries"] == 500
    monkeypatch.setattr(ai_card, "MAX_JUDGED_LORE_CHARS", 50)
    assert 0 < read(client, v2(character_book=book))["lore_entries"] < 10


@pytest.mark.parametrize("size", [MAX_IMPORT_BYTES + 1, MAX_CARD_BODY_BYTES], ids=["file", "body"])
def test_a_file_over_64_mb_is_refused(client: TestClient, size: int) -> None:
    response = send(client, bytes(size))
    assert refusal(response) == (413, "PAYLOAD_TOO_LARGE")
    assert response.json()["detail"] == "Il file supera i 64 MB."


def test_an_incomplete_form_is_refused(client: TestClient) -> None:
    file = ("mia.json", as_json(v2()), "application/json")
    answers = [
        client.post(CARD_URL, files={"card": file}),
        client.post(CARD_URL, files=[("file", file), ("file", file)]),
        client.post(CARD_URL, data={"file": "mia.json"}),
        client.post(CARD_URL, json=v2()),
        client.post(CARD_URL),
    ]
    assert [refusal(answer) for answer in answers] == [(422, "VALIDATION_ERROR")] * len(answers)


def test_nothing_of_a_card_is_kept(client: TestClient, engine: Engine, media: Path) -> None:
    before = stored(engine, media)
    assert send(client, with_chunks(image(), as_chunk(v2()))).status_code == 200
    assert send(client, as_json(v2(description="She is 16 years old."))).status_code == 422
    assert send(client, b"GIF89a").status_code == 422
    assert stored(engine, media) == before


def test_no_log_line_tells_what_a_card_says(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    buffer = io.StringIO()
    configure_logging("DEBUG", buffer)
    card = with_chunks(image(), as_chunk(v2()))
    assert send(client, card, name="amore-segreto.png").status_code == 200
    minor = as_json(v2(description="A schoolgirl from Velmara."))
    assert send(client, minor, name="amore-segreto.json").status_code == 422

    def fail(*_: Any) -> None:
        raise RuntimeError("Velmara")

    monkeypatch.setattr(ai_card, "read_card_file", fail)
    assert send(client, card, name="amore-segreto.png").status_code == 500

    assert logging.getLogger().isEnabledFor(logging.DEBUG)
    lines = [json.loads(line) for line in buffer.getvalue().splitlines()]
    output = "\n".join(str({name: value for name, value in line.items() if name != "ts"}) for line in lines)
    # The test client logs its requests, so what the log holds was really looked at.
    assert output.count(CARD_URL) == 3
    for secret in ("Mia", "Rossi", "bookshop", "Velmara", "schoolgirl", "amore", "CONTENT_POLICY_BLOCKED"):
        assert secret not in output, secret
