"""T-IMG-06 to T-IMG-09, and T-CON-14 on the photos the jobs store, on a migrated database: the `image_request` job
through the real scheduler, with a fake text runtime and a fake ComfyUI. The stages are `prompt` (llm), `render` (image)
and `persist` (none); the test moves the GPU mode between the runs as the orchestrator would.
"""

import io
import json
from collections.abc import AsyncIterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Connection, Engine, text

from integration.test_context_builder import add_message
from integration.test_image_caption import CARD
from integration.test_image_caption import ImageRuntime as FakeText
from integration.test_proactive_messages import ENABLED, NOW, add_running_event, decision, run, service, set_proactive
from integration.test_proactive_messages import FakeRuntime as ProactiveText
from integration.test_reply_streaming import Leases
from lyrveil.domain.card import CharacterCard, SeedPolicy
from lyrveil.domain.errors import ValidationFailedError
from lyrveil.domain.identifiers import from_utc_text, new_id, to_utc_text
from lyrveil.domain.messages import Author, MessageStatus
from lyrveil.images.portrait import portrait
from lyrveil.images.settings import ImageSettingsSource
from lyrveil.jobs.handlers import JobFailedError, RunContext
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.image_runtime import (
    ImageEvent,
    ImageOutput,
    ImageProgress,
    ImageRequest,
    ImageRuntimeInfo,
    ImageRuntimeUnavailableError,
    RenderFinished,
)
from lyrveil.prompts.image_scene import EXAMPLE_RESULT
from lyrveil.services.chat_inference import load_context_request
from lyrveil.services.conversations import ConversationService
from lyrveil.services.image_generation import ImageGenerationService
from lyrveil.services.images import ImageService
from lyrveil.services.messages import MessageService
from lyrveil.settings import Settings

STAMP = "2026-11-07T10:00:00.000Z"
REQUEST = "una foto di te seduta al porto"
CAPTION = "Eccola, il porto al tramonto."
SIZE = (128, 192)
# The photo lines of block 4 (ADR 0083) for the example scene and the usual outfit of CARD, which has only tags.
PHOTO_START = "Nella foto che hai mandato a Utente"
PHOTO_SHOWN = "ti si vede così. Luogo: harbor, pier. Abiti: canvas jacket."
PHOTO_RECENT = (
    f"{PHOTO_START} poco fa {PHOTO_SHOWN}",
    "Vale finché i messaggi o l'ora non dicono che sei altrove o che hai cambiato abiti. Se ne parli, usa parole tue.",
)
PHOTO_LATER = (
    f"{PHOTO_START} qualche ora fa ti si vede così. Abiti: canvas jacket.",
    "Vale finché i messaggi o l'ora non dicono che hai cambiato abiti. Se ne parli, usa parole tue.",
)


def png() -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", SIZE, (30, 90, 160)).save(buffer, "PNG")
    return buffer.getvalue()


class FakeComfy:
    """An ImageRuntime that renders `png()` for every workflow. `workflows` records each one submitted; once `off` is
    set, every call fails as a stopped container would."""

    def __init__(self) -> None:
        self.workflows: list[dict[str, Any]] = []
        self.off = False

    async def render(self, request: ImageRequest) -> AsyncIterator[ImageEvent]:
        if self.off:
            raise ImageRuntimeUnavailableError("ComfyUI did not answer")
        self.workflows.append(request.workflow)
        yield ImageProgress("loading")
        yield ImageProgress("sampling", 14, 28)
        yield RenderFinished("success", (ImageOutput("lyrveil_00001_.png", "", "output"),))

    async def download(self, image: ImageOutput) -> bytes:
        if self.off:
            raise ImageRuntimeUnavailableError("ComfyUI did not answer")
        return png()

    async def interrupt(self) -> bool:
        return True

    async def info(self) -> ImageRuntimeInfo:
        if self.off:
            raise ImageRuntimeUnavailableError("ComfyUI did not answer")
        return ImageRuntimeInfo(version="0.3.77", devices=())


class Events:
    """An EventPublisher that records `(type, data)` in order."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, Mapping[str, Any]]] = []

    def publish(self, event_type: str, data: Mapping[str, Any]) -> int:
        self.sent.append((event_type, data))
        return len(self.sent)

    def types(self) -> list[str]:
        return [kind for kind, _ in self.sent]


class Harness:
    """The service, the scheduler whose GPU mode the test sets, and the stores they share. `settings` are the image
    settings, by default those of the default profile."""

    def __init__(
        self, engine: Engine, media: MediaStore, seeds: list[int], settings: ImageSettingsSource | None = None
    ) -> None:
        self.engine = engine
        self.media = media
        self.text = FakeText(CAPTION)
        self.comfy = FakeComfy()
        self.events = Events()
        self.mode = RequiredMode.LLM
        self.queue = JobQueue()
        self.service = ImageGenerationService(
            engine,
            self.text,
            self.comfy,
            media,
            self.events,
            settings,
            seed_source=lambda: seeds.pop(0),
        )
        self.scheduler = JobScheduler(
            engine, self.queue, {JobKind.IMAGE_REQUEST: self.service}, Leases(), lambda: self.mode
        )
        self.images = ImageService(engine, media, self.queue, seed_source=lambda: seeds.pop(0))

    async def run_stage(self, mode: RequiredMode) -> Job:
        self.mode = mode
        job = await self.scheduler.run_once()
        assert job is not None
        return job

    async def run_all(self) -> Job:
        """Runs `prompt`, `render` and `persist` in turn and returns the job after the last run."""
        await self.run_stage(RequiredMode.LLM)
        await self.run_stage(RequiredMode.IMAGE)
        return await self.run_stage(RequiredMode.NONE)

    def job(self, job_id: str) -> Job:
        found = read(self.engine, lambda connection: self.queue.get(connection, job_id))
        assert found is not None
        return found


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def media_root(tmp_path: Path) -> Path:
    return tmp_path / "data" / "media"


@pytest.fixture
def harness(engine: Engine, media_root: Path) -> Harness:
    upgrade_to_head(engine)
    return Harness(engine, MediaStore(media_root), [111, 222, 333])


def conversation_of(engine: Engine, card: CharacterCard = CARD) -> str:
    character_id = new_id()
    write(engine, lambda c: character_repository.insert(c, character_id=character_id, card=card, now=STAMP))
    return ConversationService(engine).create(character_id).id


def scalar(engine: Engine, sql: str, **params: object) -> Any:
    def work(connection: Connection) -> Any:
        return connection.execute(text(sql), params).scalar_one()

    return read(engine, work)


def files(root: Path, folder: str) -> list[Path]:
    return sorted(path for path in (root / folder).rglob("*") if path.is_file())


@pytest.mark.anyio
async def test_the_image_appears_as_a_message_with_its_metadata(harness: Harness) -> None:
    conversation_id = conversation_of(harness.engine)
    sent = harness.images.request(conversation_id, REQUEST)
    assert (sent.reply.kind, sent.reply.status, sent.reply.content) == ("image", MessageStatus.QUEUED, "")
    assert sent.job.kind == "image_request"

    done = await harness.run_all()
    assert (done.status, done.stage) == (JobStatus.COMPLETED, "persist")

    messages = MessageService(harness.engine).history(conversation_id).items
    assert [(m.author.value, m.kind, m.status) for m in messages] == [
        ("user", "text", MessageStatus.COMPLETE),
        ("character", "mixed", MessageStatus.COMPLETE),
    ]
    reply = messages[1]
    assert reply.content == CAPTION
    assert reply.image_id is not None
    assert done.result == {"image_id": reply.image_id, "message_id": reply.id}

    metadata = harness.images.get(reply.image_id)
    assert (metadata["width"], metadata["height"], metadata["media_type"]) == (*SIZE, "image/png")
    assert (metadata["user_request"], metadata["purpose"], metadata["message_id"]) == (REQUEST, "chat", reply.id)
    # The framing of the example scene is "upper body", so `auto` resolves to portrait; Alta is the default preset.
    assert (metadata["aspect"], metadata["quality_preset"], metadata["seed"]) == ("portrait", "alta", 111)
    assert metadata["prompt_positive"].startswith("masterpiece, best quality")
    assert metadata["scene"]["framing"] == "upper body"
    assert (metadata["profile_id"], metadata["workflow_id"], metadata["comfyui_version"]) == (
        "noobai-xl-1.1",
        "sdxl_hires.v1.json",
        "0.3.77",
    )
    assert "workflow_json" not in metadata
    # The row remembers the style that drew it (ADR 0104).
    assert scalar(harness.engine, "SELECT render_style FROM generated_images") == "anime"
    # The workflow that was submitted carries the seed and the prompt the row records.
    submitted = harness.comfy.workflows[0]
    assert submitted["6"]["inputs"]["seed"] == 111
    assert submitted["3"]["inputs"]["text"] == metadata["prompt_positive"]

    types = harness.events.types()
    assert types.index("image.completed") < types.index("message.completed")
    assert [data["phase"] for kind, data in harness.events.sent if kind == "image.progress"] == [
        "prompt",
        "loading",
        "sampling",
        "saving",
    ]
    completed = next(data for kind, data in harness.events.sent if kind == "image.completed")
    assert (completed["message_id"], completed["image"]["id"]) == (reply.id, reply.image_id)
    assert harness.media.read_staged(done.id) is None


def without_prompts(graph: dict[str, Any]) -> dict[str, Any]:
    """`graph` with the text of each CLIPTextEncode node replaced by a mark: what a render varies but the prompts."""
    return {
        key: {**node, "inputs": {**node["inputs"], "text": "<prompt>"}}
        if node["class_type"] == "CLIPTextEncode"
        else node
        for key, node in graph.items()
    }


@pytest.mark.anyio
async def test_an_avatar_job_renders_the_graph_of_the_forgia_portrait(harness: Harness) -> None:
    """ADR 0073: the Forgia personaggi app draws with the rules and the quality of an avatar job. For the same card and
    seed, the graph the job submits is the portrait's but for the positive prompt, whose scene the text model writes
    here and PORTRAIT_SCENE fixes there; the negative prompt, with the safety terms, is the same."""
    character_id = new_id()
    write(harness.engine, lambda c: character_repository.insert(c, character_id=character_id, card=CARD, now=STAMP))
    harness.images.request_asset(character_id, "avatar", seed=4321)

    done = await harness.run_all()
    assert done.status == JobStatus.COMPLETED
    submitted = harness.comfy.workflows[0]
    drawn = portrait(CARD, 4321)
    assert without_prompts(submitted) == without_prompts(drawn.workflow)
    assert submitted["4"]["inputs"]["text"] == drawn.negative
    assert submitted["3"]["inputs"]["text"] != drawn.positive


def scene_prompts(harness: Harness) -> list[str]:
    """The scene prompt of each image so far, in order: the prompt of every `generate` call of the text runtime."""
    return [request.prompt for kind, request in harness.text.calls if kind == "generate"]


@pytest.mark.anyio
async def test_the_next_scene_reads_the_caption_and_the_chat_previous_live_photo(harness: Harness) -> None:
    """ADR 0070: the scene of a photo reads its caption and the newest earlier photo of the chat that still shows."""
    conversation_id = conversation_of(harness.engine)
    harness.images.request(conversation_id, REQUEST)
    first = await harness.run_all()
    harness.images.request(conversation_id, "un'altra foto")
    second = await harness.run_all()

    before, after = scene_prompts(harness)
    assert f"Messaggio che accompagna l'immagine: {CAPTION}" in before
    assert "Ultima foto di questa chat" not in before
    previous = (
        'Ultima foto di questa chat, mandata adesso:\n{"outfit":"usual","scene_clothing":[],'
        '"location":["harbor","pier"],"time_of_day":"sunset"}'
    )
    assert previous in after

    assert first.result is not None
    assert second.result is not None
    harness.images.delete(first.result["image_id"])
    harness.images.delete(second.result["image_id"])
    harness.images.request(conversation_id, "una foto nuova")
    await harness.run_all()
    assert "Ultima foto di questa chat" not in scene_prompts(harness)[2]


def photo_lines_of(harness: Harness, conversation_id: str, *, minutes: int = 5, before: int = 1000) -> tuple[str, ...]:
    """The photo lines of the reply at seq `before`, written `minutes` after the newest image of the database."""
    made_at = from_utc_text(scalar(harness.engine, "SELECT max(created_at) FROM generated_images"))
    now = made_at + timedelta(minutes=minutes)

    def load(connection: Connection) -> tuple[str, ...]:
        wanted = load_context_request(connection, conversation_id, before, now=now, zone=ZoneInfo("Europe/Rome"))
        assert wanted is not None
        return tuple(wanted.photo)

    return read(harness.engine, load)


@pytest.mark.anyio
async def test_a_reply_knows_the_last_photo_of_the_character_until_it_is_old_or_gone(harness: Harness) -> None:
    """T-CON-14 (ADR 0083): the place for an hour and the clothes for six, only in this chat and after the photo, and
    nothing once the image is deleted."""
    conversation_id = conversation_of(harness.engine)
    sent = harness.images.request(conversation_id, REQUEST)
    done = await harness.run_all()

    assert photo_lines_of(harness, conversation_id) == PHOTO_RECENT
    assert photo_lines_of(harness, conversation_id, minutes=70) == PHOTO_LATER
    assert photo_lines_of(harness, conversation_id, minutes=361) == ()
    assert photo_lines_of(harness, conversation_id, before=sent.reply.seq) == ()

    character_id = scalar(harness.engine, "SELECT character_id FROM conversations WHERE id = :id", id=conversation_id)
    other = ConversationService(harness.engine).create(character_id).id
    MessageService(harness.engine).send(other, "Ciao, come stai?")
    assert photo_lines_of(harness, other) == ()

    write(
        harness.engine,
        lambda connection: settings_repository.set_flag(connection, settings_repository.CHAT_REAL_TIME, False, STAMP),
    )
    assert photo_lines_of(harness, conversation_id) == (
        f"{PHOTO_START} {PHOTO_SHOWN}",
        "Vale finché i messaggi non dicono che sei altrove o che hai cambiato abiti. Se ne parli, usa parole tue.",
    )

    assert done.result is not None
    harness.images.delete(done.result["image_id"])
    assert photo_lines_of(harness, conversation_id) == ()


@pytest.mark.anyio
async def test_a_deleted_message_takes_its_photo_out_of_the_prompt(harness: Harness) -> None:
    """T-CON-14: the image stays in the gallery, but the chat no longer shows it."""
    conversation_id = conversation_of(harness.engine)
    sent = harness.images.request(conversation_id, REQUEST)
    await harness.run_all()
    MessageService(harness.engine).delete(sent.reply.id)
    assert photo_lines_of(harness, conversation_id) == ()


@pytest.mark.anyio
async def test_a_photo_of_something_else_leaves_the_last_photo_of_the_character(harness: Harness) -> None:
    """T-CON-14: a photo of no people, and one of the bare feet, whose outfit is a scene's, do not say where the
    character is; the photo before them still does."""
    conversation_id = conversation_of(harness.engine)
    harness.images.request(conversation_id, REQUEST)
    await harness.run_all()
    for scene in (
        {"subject": "no people", "location": ["kitchen"], "objects": ["cake"]},
        {"focus": "feet", "outfit": "scene", "scene_clothing": ["barefoot"], "location": ["beach"]},
    ):
        harness.text.scene = json.dumps({**EXAMPLE_RESULT, **scene})
        harness.images.request(conversation_id, "un'altra foto")
        await harness.run_all()

    keys = "SELECT group_concat(outfit_key) FROM (SELECT outfit_key FROM generated_images ORDER BY rowid)"
    assert scalar(harness.engine, keys) == "usual,none,scene"
    assert photo_lines_of(harness, conversation_id) == PHOTO_RECENT


@pytest.mark.anyio
async def test_a_regenerated_photo_tells_the_same_and_an_avatar_tells_nothing(harness: Harness) -> None:
    """T-CON-14: a new variant draws the same scene; while it is drawn the message shows no photo. An avatar belongs to
    no message."""
    conversation_id = conversation_of(harness.engine)
    character_id = scalar(harness.engine, "SELECT character_id FROM conversations WHERE id = :id", id=conversation_id)
    add_message(harness.engine, conversation_id, Author.USER, "Ciao")
    harness.images.request_asset(character_id, "avatar")
    await harness.run_all()
    assert photo_lines_of(harness, conversation_id) == ()

    harness.images.request(conversation_id, REQUEST)
    done = await harness.run_all()
    assert done.result is not None
    harness.images.regenerate(done.result["image_id"])
    assert photo_lines_of(harness, conversation_id) == ()
    await harness.run_stage(RequiredMode.IMAGE)
    await harness.run_stage(RequiredMode.NONE)
    assert photo_lines_of(harness, conversation_id) == PHOTO_RECENT


async def draw_again_after(harness: Harness, conversation_id: str, hours: int) -> None:
    """Sends a photo, moves the messages `hours` back and draws the photo again now."""
    harness.images.request(conversation_id, REQUEST)
    done = await harness.run_all()
    assert done.result is not None
    stamp = to_utc_text(datetime.now(UTC) - timedelta(hours=hours))
    write(harness.engine, lambda c: c.execute(text("UPDATE messages SET created_at = :stamp"), {"stamp": stamp}))
    harness.images.regenerate(done.result["image_id"])
    await harness.run_stage(RequiredMode.IMAGE)
    await harness.run_stage(RequiredMode.NONE)


@pytest.mark.anyio
@pytest.mark.parametrize(("hours", "told"), [(2, PHOTO_LATER), (9, ())])
async def test_a_photo_drawn_again_hours_later_is_as_old_as_its_message(
    harness: Harness, hours: int, told: tuple[str, ...]
) -> None:
    """T-CON-14: the new image is minutes old, but the photo was sent hours ago, so its place is not told again."""
    conversation_id = conversation_of(harness.engine)
    await draw_again_after(harness, conversation_id, hours)
    assert photo_lines_of(harness, conversation_id) == told


@pytest.mark.anyio
@pytest.mark.parametrize(("hours", "start"), [(2, "Ultima foto di questa chat, mandata 2 ore fa:"), (9, "")])
async def test_the_next_scene_counts_the_hours_since_the_message_of_the_photo(
    harness: Harness, hours: int, start: str
) -> None:
    """ADR 0070: a photo drawn again now, but sent hours ago, is not a recent one for the next photo."""
    conversation_id = conversation_of(harness.engine)
    await draw_again_after(harness, conversation_id, hours)
    harness.images.request(conversation_id, "un'altra foto")
    await harness.run_all()

    after = scene_prompts(harness)[1]
    assert start in after
    assert ("Ultima foto di questa chat" in after) == bool(start)


@pytest.mark.anyio
async def test_the_caption_of_the_next_photo_does_not_read_the_photo_lines(harness: Harness) -> None:
    """T-CON-14: the request may ask for another place, and the scene follows the caption (ADR 0070)."""
    conversation_id = conversation_of(harness.engine)
    harness.images.request(conversation_id, REQUEST)
    await harness.run_all()
    assert photo_lines_of(harness, conversation_id) == PHOTO_RECENT
    harness.images.request(conversation_id, "mandami una foto al parco")
    await harness.run_all()

    captions = [request.prompt for kind, request in harness.text.calls if kind == "stream"]
    assert len(captions) == 2
    assert all("Stai per mandare a Utente un'immagine" in prompt for prompt in captions)
    assert all(PHOTO_START not in prompt for prompt in captions)


@pytest.mark.anyio
async def test_a_proactive_message_reads_the_photo_lines_and_its_decision_does_not(harness: Harness) -> None:
    """T-CON-14: the message is written like a reply; the prompt that decides whether to write stays as it was."""
    conversation_id = conversation_of(harness.engine)
    harness.images.request(conversation_id, REQUEST)
    await harness.run_all()

    def prepare(connection: Connection) -> None:
        sent = to_utc_text(NOW - timedelta(minutes=5))
        connection.execute(text("UPDATE messages SET created_at = :sent"), {"sent": sent})
        settings_repository.set_value(connection, settings_repository.PROACTIVE_ENABLED, True, to_utc_text(NOW))

    write(harness.engine, prepare)
    set_proactive(harness.engine, conversation_id, ENABLED)
    _, job = add_running_event(harness.engine, conversation_id)
    runtime = ProactiveText([decision(True)], ["Ciao Utente, ti penso. Come stai?"])
    await run(service(harness.engine, runtime), job)

    assert PHOTO_RECENT[0] in runtime.requests[0].prompt
    assert PHOTO_START not in runtime.decision_requests[0].prompt


@pytest.mark.anyio
async def test_persistence_is_idempotent_for_a_job_that_restarts(harness: Harness, media_root: Path) -> None:
    conversation_id = conversation_of(harness.engine)
    sent = harness.images.request(conversation_id, REQUEST)
    await harness.run_stage(RequiredMode.LLM)
    await harness.run_stage(RequiredMode.IMAGE)
    persisting = harness.job(sent.job.id)
    assert persisting.stage == "persist"
    context = RunContext(lease=None, genkey="g")

    first = await harness.service(persisting, context)
    second = await harness.service(persisting, context)  # A restart ran the stage again after its commit.

    assert first == second
    assert scalar(harness.engine, "SELECT count(*) FROM generated_images") == 1
    assert [path.suffix for path in files(media_root, "images")] == [".png"]
    assert [path.suffix for path in files(media_root, "thumbs")] == [".webp"]
    assert scalar(harness.engine, "SELECT count(*) FROM message_variants WHERE image_id IS NOT NULL") == 1
    assert scalar(harness.engine, "SELECT status FROM messages WHERE id = :id", id=sent.reply.id) == "complete"


@pytest.mark.anyio
async def test_a_staged_file_that_is_not_an_image_leaves_no_image_and_fails_the_message(
    harness: Harness, media_root: Path
) -> None:
    conversation_id = conversation_of(harness.engine)
    sent = harness.images.request(conversation_id, REQUEST)
    await harness.run_stage(RequiredMode.LLM)
    await harness.run_stage(RequiredMode.IMAGE)
    persisting = harness.job(sent.job.id)
    harness.media.stage_job_file(persisting.id, b"not an image")

    with pytest.raises(JobFailedError) as failure:
        await harness.service(persisting, RunContext(lease=None, genkey="g"))

    assert (failure.value.code, failure.value.retryable) == ("INTERNAL", False)
    assert scalar(harness.engine, "SELECT count(*) FROM generated_images") == 0
    assert files(media_root, "images") == []
    assert files(media_root, "thumbs") == []
    assert scalar(harness.engine, "SELECT status FROM messages WHERE id = :id", id=sent.reply.id) == "failed"
    variant_status = scalar(
        harness.engine, "SELECT status FROM message_variants WHERE id = :id", id=sent.reply.active_variant_id
    )
    assert variant_status == "failed"
    assert ("message.failed", {"message_id": sent.reply.id, "error_code": "INTERNAL"}) in harness.events.sent
    assert harness.media.read_staged(persisting.id) is None


@pytest.mark.anyio
async def test_images_load_with_comfyui_off(harness: Harness, settings: Settings) -> None:
    conversation_id = conversation_of(harness.engine)
    harness.images.request(conversation_id, REQUEST)
    done = await harness.run_all()
    assert done.result is not None
    image_id = done.result["image_id"]

    harness.comfy.off = True
    app = create_app(settings, harness.engine, media_store=harness.media)
    client = TestClient(app, base_url="http://localhost:4200", raise_server_exceptions=False)

    original = client.get(f"/media/images/{image_id}/original")
    assert (original.status_code, original.headers["content-type"]) == (200, "image/png")
    with Image.open(io.BytesIO(original.content)) as image:
        assert image.size == SIZE
    thumbnail = client.get(f"/media/images/{image_id}/thumbnail")
    assert (thumbnail.status_code, thumbnail.headers["content-type"]) == (200, "image/webp")
    with Image.open(io.BytesIO(thumbnail.content)) as image:
        assert max(image.size) <= 512

    metadata = client.get(f"/api/v1/images/{image_id}")
    assert metadata.status_code == 200
    assert metadata.json()["url"] == f"/media/images/{image_id}/original"
    listed = client.get(f"/api/v1/conversations/{conversation_id}/messages")
    assert [item["image_id"] for item in listed.json()["items"]] == [None, image_id]
    assert client.get("/media/images/unknown/original").status_code == 404


@pytest.mark.anyio
async def test_regeneration_adds_a_variant_with_a_new_seed_and_skips_the_prompt(harness: Harness) -> None:
    conversation_id = conversation_of(harness.engine)
    harness.images.request(conversation_id, REQUEST)
    first = await harness.run_all()
    assert first.result is not None
    original = harness.images.get(first.result["image_id"])
    text_calls = len(harness.text.calls)

    regeneration = harness.images.regenerate(original["id"])
    job = harness.job(regeneration.job.id)
    assert (job.stage, job.required_mode) == ("render", RequiredMode.IMAGE)
    assert regeneration.message.status is MessageStatus.QUEUED
    assert regeneration.message.active_variant_id == regeneration.variant_id

    await harness.run_stage(RequiredMode.IMAGE)
    done = await harness.run_stage(RequiredMode.NONE)
    assert done.status is JobStatus.COMPLETED
    assert len(harness.text.calls) == text_calls

    messages = MessageService(harness.engine).history(conversation_id).items
    message = messages[-1]
    assert (message.variant_count, message.status, message.content) == (2, MessageStatus.COMPLETE, CAPTION)
    assert message.active_variant_id == regeneration.variant_id
    assert message.image_id is not None
    assert message.image_id != original["id"]
    renewed = harness.images.get(message.image_id)
    assert (renewed["prompt_positive"], renewed["scene"], renewed["aspect"]) == (
        original["prompt_positive"],
        original["scene"],
        original["aspect"],
    )
    assert renewed["seed"] == 222
    assert original["seed"] == 111
    # The first variant keeps its image, so the arrows still switch between the two.
    assert scalar(harness.engine, "SELECT count(*) FROM generated_images") == 2
    variants = MessageService(harness.engine).variants(message.id)
    assert [variant.content for variant in variants] == [CAPTION, CAPTION]

    kept = harness.images.regenerate(message.image_id, keep_seed=True)
    await harness.run_stage(RequiredMode.IMAGE)
    await harness.run_stage(RequiredMode.NONE)
    assert kept.message.variant_count == 3
    third = MessageService(harness.engine).history(conversation_id).items[-1]
    assert third.image_id is not None
    assert harness.images.get(third.image_id)["seed"] == 222


def with_seeds(policy: SeedPolicy, base_seed: int) -> CharacterCard:
    look = CARD.visual.model_copy(update={"seed_policy": policy, "base_seed": base_seed})
    return CARD.model_copy(update={"visual": look})


async def seeds_of(harness: Harness, conversation_id: str, given: tuple[int | None, ...]) -> list[int]:
    """Draws a photo in the chat for each of `given`, the seed of its request, and returns the seeds they used."""
    used: list[int] = []
    for seed in given:
        harness.images.request(conversation_id, REQUEST, seed=seed)
        done = await harness.run_all()
        assert done.result is not None
        used.append(harness.images.get(done.result["image_id"])["seed"])
    return used


@pytest.mark.anyio
@pytest.mark.parametrize(("policy", "expected"), [("fixed", [7, 9, 7]), ("base_offset", [7, 9, 9])])
async def test_a_photo_takes_the_seed_of_the_card_and_drawing_it_again_a_new_one(
    harness: Harness, policy: SeedPolicy, expected: list[int]
) -> None:
    """T-CHR-21: the seed of the request wins over the card, and **Rigenera** gives another picture all the same."""
    conversation_id = conversation_of(harness.engine, with_seeds(policy, 7))
    assert await seeds_of(harness, conversation_id, (None, 9, None)) == expected

    last = MessageService(harness.engine).history(conversation_id).items[-1]
    assert last.image_id is not None
    harness.images.regenerate(last.image_id)
    await harness.run_stage(RequiredMode.IMAGE)
    await harness.run_stage(RequiredMode.NONE)
    again = MessageService(harness.engine).history(conversation_id).items[-1]
    assert again.image_id is not None
    assert harness.images.get(again.image_id)["seed"] == 111


@pytest.mark.anyio
async def test_two_photos_queued_together_do_not_share_a_seed_of_the_series(harness: Harness) -> None:
    """T-CHR-21: the second prompt is written before the first photo is stored."""
    conversation_id = conversation_of(harness.engine, with_seeds("base_offset", 7))
    jobs = [harness.images.request(conversation_id, REQUEST).job.id for _ in range(2)]
    for _ in jobs:
        await harness.run_stage(RequiredMode.LLM)
    assert [harness.job(job_id).payload["seed"] for job_id in jobs] == [7, 8]


@pytest.mark.anyio
async def test_an_avatar_is_drawn_with_a_new_seed_whatever_the_card_says(harness: Harness) -> None:
    """T-CHR-21: **Un altro avatar** has to show another one, while a picture of the gallery follows the card."""
    character_id = new_id()
    card = with_seeds("fixed", 7)
    write(harness.engine, lambda c: character_repository.insert(c, character_id=character_id, card=card, now=STAMP))
    used = []
    for purpose in ("avatar", "profile"):
        harness.images.request_asset(character_id, purpose)
        done = await harness.run_all()
        assert done.result is not None
        used.append(harness.images.get(done.result["image_id"])["seed"])
    assert used == [111, 7]


def test_a_refused_request_saves_nothing(harness: Harness) -> None:
    conversation_id = conversation_of(harness.engine)
    images = harness.images
    with pytest.raises(ValidationFailedError):
        images.request(conversation_id, "   ")
    with pytest.raises(ValidationFailedError):
        images.request(conversation_id, REQUEST, aspect="tiny")
    with pytest.raises(ValidationFailedError):
        images.request(conversation_id, REQUEST, quality="ultra")
    with pytest.raises(ValidationFailedError):
        images.request(conversation_id, REQUEST, seed=-1)
    with pytest.raises(ValidationFailedError):
        images.request(conversation_id, REQUEST, outfit="gala")
    assert scalar(harness.engine, "SELECT count(*) FROM messages") == 0
    assert scalar(harness.engine, "SELECT count(*) FROM generation_jobs") == 0
