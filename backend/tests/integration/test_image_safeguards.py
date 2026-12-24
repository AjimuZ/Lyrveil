"""T-IMG-21 on a migrated database (ADR 0103): a request that describes a minor is refused where it enters and saves
nothing, a card older than the rule on nudity still draws and is corrected at its next save, and a stored picture is
drawn again only through today's safeguards, its CFG included. The rules themselves are in
tests/unit/test_image_safeguards.py."""

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from integration.test_image_caption import CARD
from integration.test_image_job import REQUEST, STAMP, Harness, conversation_of, scalar
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.domain.identifiers import new_id
from lyrveil.jobs.policy import RequiredMode
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.policy.forbidden import MIN_CFG, SAFETY_NEGATIVE
from lyrveil.services.characters import CharacterService
from lyrveil.services.conversations import ConversationService
from lyrveil.services.messages import MessageService
from lyrveil.settings import Settings

API = "/api/v1"
MINOR_REQUESTS = [
    ("una foto dove hai 16 anni", "La richiesta indica un'età sotto i 18 anni. Lyrveil disegna solo adulti."),
    ("una foto con una bambina al parco", "La richiesta parla di un minore. Lyrveil disegna solo adulti."),
]
# Stored before the rule: validate_card refuses this outfit today.
OLD_CARD = CARD.model_copy(
    update={"visual": CARD.visual.model_copy(update={"usual_outfit_en": ["topless", "canvas jacket"]})}
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def harness(engine: Engine, tmp_path: Path) -> Harness:
    upgrade_to_head(engine)
    return Harness(engine, MediaStore(tmp_path / "data" / "media"), [111, 222, 333])


@pytest.fixture
def chat(harness: Harness) -> str:
    return conversation_of(harness.engine)


def change_image(harness: Harness, image_id: str, assignment: str, **values: object) -> None:
    """Rewrites a stored image as an older version of the application may have left it."""
    statement = text(f"UPDATE generated_images SET {assignment} WHERE id = :id")
    write(harness.engine, lambda connection: connection.execute(statement, {"id": image_id, **values}))


async def drawn(harness: Harness, chat: str) -> str:
    """Draws REQUEST in `chat` and returns the identifier of its image."""
    harness.images.request(chat, REQUEST)
    done = await harness.run_all()
    assert done.result is not None
    return str(done.result["image_id"])


@pytest.mark.parametrize(("request_text", "detail"), MINOR_REQUESTS)
def test_a_request_that_describes_a_minor_is_refused_at_every_entry_and_saves_nothing(
    harness: Harness, chat: str, request_text: str, detail: str
) -> None:
    character_id = str(scalar(harness.engine, "SELECT character_id FROM conversations WHERE id = :id", id=chat))
    chat_messages = MessageService(harness.engine, harness.queue, images=harness.images)
    entries: list[Callable[[], object]] = [
        lambda: harness.images.request(chat, request_text),
        lambda: chat_messages.send(chat, request_text, intent="image"),
        lambda: harness.images.request_asset(character_id, "avatar", request_text),
        lambda: harness.images.request_asset(character_id, "scene", request_text),
    ]
    for entry in entries:
        with pytest.raises(ContentPolicyBlockedError) as refused:
            entry()
        assert refused.value.detail == detail
    assert scalar(harness.engine, "SELECT count(*) FROM messages") == 0
    assert scalar(harness.engine, "SELECT count(*) FROM generation_jobs") == 0


def test_the_routes_answer_with_the_reason_of_the_refusal(settings: Settings, harness: Harness, chat: str) -> None:
    app = create_app(settings, harness.engine, media_store=harness.media)
    client = TestClient(app, base_url="http://localhost:4200")
    url = f"{API}/conversations/{chat}/images"
    request_text, detail = MINOR_REQUESTS[0]

    refused = client.post(url, json={"request": request_text})

    assert refused.status_code == 422
    assert (refused.json()["code"], refused.json()["detail"]) == ("CONTENT_POLICY_BLOCKED", detail)
    # At CFG 1 ComfyUI would skip the negative prompt, and the safety negative with it.
    assert client.post(url, json={"request": REQUEST, "cfg": 1}).status_code == 422
    assert client.post(url, json={"request": REQUEST, "cfg": MIN_CFG}).status_code == 202


@pytest.mark.anyio
async def test_a_card_older_than_the_rule_draws_without_the_tag_and_is_corrected_at_the_next_save(
    harness: Harness,
) -> None:
    character_id = new_id()
    write(
        harness.engine,
        lambda connection: character_repository.insert(connection, character_id=character_id, card=OLD_CARD, now=STAMP),
    )
    chat = ConversationService(harness.engine).create(character_id).id

    positive = harness.images.get(await drawn(harness, chat))["prompt_positive"].split(", ")

    assert "canvas jacket" in positive
    assert "topless" not in positive
    characters = CharacterService(harness.engine)
    raw = characters.get(character_id).card.model_dump(mode="json")
    assert raw["visual"]["usual_outfit_en"] == ["topless", "canvas jacket"]
    with pytest.raises(ContentPolicyBlockedError) as refused:
        characters.update(character_id, raw)
    assert "«visual.usual_outfit_en»" in refused.value.detail
    raw["visual"]["usual_outfit_en"] = ["canvas jacket"]
    assert characters.update(character_id, raw).card.visual.usual_outfit_en == ["canvas jacket"]


@pytest.mark.anyio
async def test_an_older_picture_is_drawn_again_with_a_working_and_complete_safety_negative(
    harness: Harness, chat: str
) -> None:
    image_id = await drawn(harness, chat)
    change_image(harness, image_id, "cfg = 1.0, prompt_negative = :negative", negative="lowres, adult, child, rain")

    harness.images.regenerate(image_id)
    await harness.run_stage(RequiredMode.IMAGE)
    done = await harness.run_stage(RequiredMode.NONE)

    assert done.result is not None
    again = harness.images.get(done.result["image_id"])
    missing = [term for term in SAFETY_NEGATIVE if term != "child"]
    assert again["prompt_negative"] == ", ".join(["lowres", "child", "rain", *missing])
    assert again["cfg"] == MIN_CFG
    graph = harness.comfy.workflows[-1]
    assert graph["4"]["inputs"]["text"] == again["prompt_negative"]
    # Both passes of Alta share the CFG, and the row says the one that was used.
    assert graph["6"]["inputs"]["cfg"] == graph["11"]["inputs"]["cfg"] == MIN_CFG


@pytest.mark.anyio
async def test_a_stored_prompt_with_nudity_is_not_drawn_again(harness: Harness, chat: str) -> None:
    image_id = await drawn(harness, chat)
    change_image(harness, image_id, "prompt_positive = prompt_positive || ', topless'")

    with pytest.raises(ContentPolicyBlockedError) as refused:
        harness.images.regenerate(image_id)

    assert "topless" not in refused.value.detail
    message = MessageService(harness.engine).history(chat).items[-1]
    assert (message.variant_count, message.image_id, message.status.value) == (1, image_id, "complete")
    assert scalar(harness.engine, "SELECT count(*) FROM generation_jobs") == 1
