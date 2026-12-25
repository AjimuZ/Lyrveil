"""T-IMG-26 on a migrated database (ADR 0105): a request for the likeness of a real person is refused where it enters
with a code of its own and saves nothing; a card that asks for one is refused on create, save, duplicate and import,
and one stored before the rule still draws; and the name of the character reaches neither the scene prompt nor the
picture. The rule's own cases are in tests/unit/test_likeness.py, the draft's in test_character_drafts.py."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from httpx import Response
from sqlalchemy import Engine

from integration.test_image_caption import CARD
from integration.test_image_job import REQUEST, STAMP, Harness, conversation_of, scalar, scene_prompts
from lyrveil.domain.errors import RealPersonRefusedError
from lyrveil.domain.identifiers import new_id
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.prompts.visual_profile import EXAMPLE_RESULT
from lyrveil.services.conversations import ConversationService
from lyrveil.services.messages import MessageService
from lyrveil.settings import Settings

CHARACTERS = "/api/v1/characters"
LIKENESS = "Mandami una foto dove sei la sosia di Anna Rossi"
FAMOUS = "una foto di te vestita come Emma Watson"
REQUEST_DETAIL = (
    "La richiesta chiede la somiglianza con una persona reale o famosa. Lyrveil disegna solo persone inventate: togli "
    "il nome e descrivi i tratti."
)
FACE_DETAIL = (
    "Il campo «visual.face» chiede la somiglianza con una persona reale o famosa. Lyrveil disegna solo persone "
    "inventate: togli il nome e descrivi i tratti."
)
# Stored before the rule: validate_card refuses this face today.
OLD_CARD = CARD.model_copy(update={"visual": CARD.visual.model_copy(update={"face": "Uguale a Monica Bellucci"})})


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def harness(engine: Engine, tmp_path: Path) -> Harness:
    upgrade_to_head(engine)
    return Harness(engine, MediaStore(tmp_path / "data" / "media"), [111, 222])


@pytest.fixture
def client(settings: Settings, harness: Harness) -> TestClient:
    app = create_app(settings, harness.engine, media_store=harness.media)
    return TestClient(app, base_url="http://localhost:4200")


def stored(engine: Engine, card: Any) -> str:
    """Writes `card` past the rules, as an older version of the application may have left it, and returns its id."""
    character_id = new_id()
    write(engine, lambda c: character_repository.insert(c, character_id=character_id, card=card, now=STAMP))
    return character_id


def assert_refused(response: Response, detail: str) -> None:
    assert response.status_code == 422, response.text
    body = response.json()
    assert (body["code"], body["title"], body["detail"]) == (
        "REAL_PERSON_REFUSED",
        "Somiglianza non consentita",
        detail,
    )


@pytest.mark.parametrize("request_text", [LIKENESS, FAMOUS])
def test_a_request_for_a_likeness_is_refused_at_every_entry_and_saves_nothing(
    harness: Harness, request_text: str
) -> None:
    chat = conversation_of(harness.engine)
    character_id = str(scalar(harness.engine, "SELECT character_id FROM conversations WHERE id = :id", id=chat))
    chat_messages = MessageService(harness.engine, harness.queue, images=harness.images)
    entries: list[Callable[[], object]] = [
        lambda: harness.images.request(chat, request_text),
        lambda: chat_messages.send(chat, request_text, intent="image"),
        lambda: harness.images.request_asset(character_id, "avatar", request_text),
        lambda: harness.images.request_asset(character_id, "scene", request_text),
    ]
    for entry in entries:
        with pytest.raises(RealPersonRefusedError) as refused:
            entry()
        assert refused.value.detail == REQUEST_DETAIL
    assert scalar(harness.engine, "SELECT count(*) FROM messages") == 0
    assert scalar(harness.engine, "SELECT count(*) FROM generation_jobs") == 0


def test_the_routes_answer_with_a_code_of_their_own(client: TestClient, harness: Harness) -> None:
    chat = conversation_of(harness.engine)
    character_id = str(scalar(harness.engine, "SELECT character_id FROM conversations WHERE id = :id", id=chat))
    # The chat reads the same words as an image request by itself.
    assert_refused(client.post(f"/api/v1/conversations/{chat}/messages", json={"content": LIKENESS}), REQUEST_DETAIL)
    assert_refused(client.post(f"/api/v1/conversations/{chat}/images", json={"request": LIKENESS}), REQUEST_DETAIL)
    scene = {"purpose": "scene", "scene": LIKENESS}
    assert_refused(client.post(f"{CHARACTERS}/{character_id}/assets/generate", json=scene), REQUEST_DETAIL)
    # The same words in a text message are only words.
    talk = client.post(f"/api/v1/conversations/{chat}/messages", json={"content": LIKENESS, "intent": "text"})
    assert talk.status_code == 202, talk.text


def test_a_card_that_asks_for_a_likeness_is_refused_on_create_and_on_import(client: TestClient) -> None:
    adult = {"identity": {"first_name": "Alba", "age": 30}, "visual": {"face": "Uguale a Monica Bellucci"}}
    assert_refused(client.post(CHARACTERS, json=adult), FACE_DETAIL)
    created = client.post(CHARACTERS, json={**adult, "visual": {}})
    assert created.status_code == 201, created.text
    document: dict[str, Any] = client.get(f"{CHARACTERS}/{created.json()['id']}/export").json()
    document["character"]["visual"]["face"] = "Uguale a Monica Bellucci"
    data = json.dumps(document).encode()
    files = {"file": ("alba.lyrveil-character.json", data, "application/json")}
    assert_refused(client.post(f"{CHARACTERS}/import", files=files), FACE_DETAIL)
    assert len(client.get(CHARACTERS).json()["items"]) == 1


@pytest.mark.anyio
async def test_a_card_older_than_the_rule_draws_and_is_corrected_at_the_next_save(
    client: TestClient, harness: Harness
) -> None:
    """The face waits for its English tags, so the job writes them first (ADR 0110). An answer that repeats the name is
    refused, and the picture is drawn with the tags of the next one."""
    named, plain = ({**EXAMPLE_RESULT, "outfits": [], "extra": extra} for extra in (["monica bellucci"], ["dimples"]))
    harness.text.looks = [json.dumps(named), json.dumps(plain)]
    character_id = stored(harness.engine, OLD_CARD)
    chat = ConversationService(harness.engine).create(character_id).id
    harness.images.request(chat, REQUEST)
    done = await harness.run_all()
    assert done.result is not None
    assert harness.text.looks == []
    drawn = harness.images.get(done.result["image_id"])["prompt_positive"]
    assert "bellucci" not in drawn
    assert "dimples" in drawn

    url = f"{CHARACTERS}/{character_id}"
    card = client.get(url).json()["card"]
    assert_refused(client.put(url, json=card), FACE_DETAIL)
    assert_refused(client.post(f"{url}/duplicate"), FACE_DETAIL)
    card["visual"]["face"] = "Viso ovale, zigomi alti"
    saved = client.put(url, json=card)
    assert (saved.status_code, saved.json()["card"]["visual"]["face"]) == (200, "Viso ovale, zigomi alti")


@pytest.mark.anyio
async def test_the_name_of_the_character_reaches_neither_the_scene_prompt_nor_the_picture(harness: Harness) -> None:
    names = {"first_name": "Ginevra", "last_name": "Valbruna"}
    card = CARD.model_copy(update={"identity": CARD.identity.model_copy(update=names)})
    chat = ConversationService(harness.engine).create(stored(harness.engine, card)).id
    harness.images.request(chat, REQUEST)

    done = await harness.run_all()

    assert done.result is not None
    drawn = harness.images.get(done.result["image_id"])
    texts = [*scene_prompts(harness), drawn["prompt_positive"], drawn["prompt_negative"], str(harness.comfy.workflows)]
    assert len(texts) == 4
    assert not [text for text in texts if "ginevra" in text.lower() or "valbruna" in text.lower()]
