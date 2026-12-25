"""T-CHR-18 on a migrated database: the portrait of a card that is not saved yet (ADR 0109). It is drawn from the card
in the form, drawn again, kept as the main avatar when the character is created, and removed when nobody keeps it.

The portraits are asked, read, kept and discarded through the API; the jobs run through the harness of test_image_job,
with a fake text runtime and a fake ComfyUI, on the media store that the API serves.
"""

import io
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Connection, Engine, text

from integration.test_image_job import SIZE, Harness, files
from integration.test_image_oom import Harness as OutOfMemoryHarness
from integration.test_visual_profile_job import CARD, FULL_TAGS, OUTFITS, TAGS, look, with_look
from lyrveil.domain.card import CharacterCard
from lyrveil.images.portrait import portrait
from lyrveil.jobs.policy import JobStatus, RequiredMode
from lyrveil.jobs.queue import Job
from lyrveil.jobs.scheduler import read, write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.portraits import PortraitService
from lyrveil.settings import Settings

API = "/api/v1"
CHARACTERS = f"{API}/characters"
PORTRAITS = f"{CHARACTERS}/portraits"
TAGGED = with_look(**FULL_TAGS)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def media_root(tmp_path: Path) -> Path:
    return tmp_path / "data" / "media"


@pytest.fixture
def client(settings: Settings, engine: Engine, media_root: Path) -> TestClient:
    upgrade_to_head(engine)
    app = create_app(settings, engine, media_store=MediaStore(media_root))
    return TestClient(app, base_url="http://localhost:4200", raise_server_exceptions=False)


@pytest.fixture
def harness(client: TestClient, engine: Engine, media_root: Path) -> Harness:
    """The image jobs on the database that `client` has migrated and on its media store."""
    return Harness(engine, MediaStore(media_root), [111, 222])


def ask(client: TestClient, card: dict[str, Any], draft_job_id: str | None = None) -> str:
    """Asks for the portrait of `card` and returns the id of its job."""
    response = client.post(PORTRAITS, json={"card": card, "draft_job_id": draft_job_id})
    assert response.status_code == 202, response.text
    job = response.json()
    assert (job["kind"], job["status"]) == ("image_request", "queued")
    return str(job["id"])


async def draw(harness: Harness) -> Job:
    """Draws the portrait that waits for the image model and returns its finished job."""
    await harness.run_stage(RequiredMode.IMAGE)
    done = await harness.run_stage(RequiredMode.NONE)
    assert done.status is JobStatus.COMPLETED, done.error_detail
    return done


def picture(client: TestClient, job_id: str, size: str = "original") -> Any:
    return client.get(f"/media/portraits/{job_id}/{size}")


def positive(harness: Harness) -> list[str]:
    """The positive prompt of each drawing, in order."""
    return [workflow["3"]["inputs"]["text"] for workflow in harness.comfy.workflows]


def jobs(engine: Engine) -> int:
    def work(connection: Connection) -> int:
        count: int = connection.execute(text("SELECT count(*) FROM generation_jobs")).scalar_one()
        return count

    return read(engine, work)


@pytest.mark.anyio
async def test_a_card_that_is_not_saved_is_drawn_without_the_text_model_and_belongs_to_nobody(
    client: TestClient, harness: Harness
) -> None:
    job_id = ask(client, TAGGED)
    assert harness.job(job_id).stage == "render"
    assert picture(client, job_id).status_code == 404, "it is not drawn yet"

    done = await draw(harness)

    seed = done.payload["seed"]
    assert (done.id, done.result) == (job_id, {"width": SIZE[0], "height": SIZE[1], "seed": seed})
    assert harness.comfy.workflows == [portrait(CharacterCard.model_validate(TAGGED), seed).workflow]
    assert harness.text.calls == []

    original, small = picture(client, job_id), picture(client, job_id, "thumbnail")
    assert (original.status_code, original.headers["content-type"]) == (200, "image/png")
    assert (small.status_code, small.headers["content-type"]) == (200, "image/webp")
    assert original.headers["cache-control"] == small.headers["cache-control"] == "no-store"
    assert Image.open(io.BytesIO(original.content)).size == SIZE

    assert client.get(CHARACTERS).json()["items"] == []
    assert client.get(f"{API}/images").json()["items"] == []
    assert set(harness.events.types()) == {"image.progress"}, "no other screen hears of it"


@pytest.mark.anyio
async def test_the_character_created_with_a_portrait_has_it_as_its_main_avatar(
    client: TestClient, harness: Harness, media_root: Path
) -> None:
    job_id = ask(client, TAGGED)
    seed = (await draw(harness)).payload["seed"]
    shown = picture(client, job_id).content

    response = client.post(CHARACTERS, json=TAGGED, params={"portrait_job_id": job_id})

    assert response.status_code == 201, response.text
    created = response.json()
    assets = client.get(f"{CHARACTERS}/{created['id']}/assets").json()["items"]
    assert [(asset["kind"], asset["source"], asset["is_primary"]) for asset in assets] == [
        ("avatar", "generated", True)
    ]
    assert created["avatar_url"] == assets[0]["thumbnail_url"]
    assert client.get(assets[0]["url"]).content == shown
    (image,) = client.get(f"{API}/images", params={"character_id": created["id"]}).json()["items"]
    drawn = portrait(CharacterCard.model_validate(TAGGED), seed)
    assert (image["purpose"], image["seed"], image["prompt_positive"]) == ("avatar", seed, drawn.positive)

    kept = harness.job(job_id)
    assert (kept.character_id, kept.payload) == (created["id"], {"purpose": "avatar"}), "the job keeps no look"
    assert picture(client, job_id).status_code == 404
    assert harness.media.read_staged(job_id) is None
    twin = client.post(CHARACTERS, json=TAGGED, params={"portrait_job_id": job_id}).json()
    assert twin["avatar_url"] is None, "a portrait belongs to one character"

    assert client.post(f"{CHARACTERS}/{created['id']}/purge").status_code == 204
    assert files(media_root, "images") == files(media_root, "thumbs") == []
    assert client.get(f"{API}/jobs/{job_id}").status_code == 404


@pytest.mark.anyio
async def test_a_look_without_tags_is_translated_once_for_every_portrait_and_for_the_character(
    client: TestClient, harness: Harness
) -> None:
    harness.text.looks = [look()]
    first = ask(client, CARD)
    translated = await harness.run_stage(RequiredMode.LLM)
    assert (translated.id, translated.stage) == (first, "render")
    await draw(harness)

    # The form does not see the tags, so it sends the same card again and names the portrait it comes from.
    second = ask(client, CARD, first)
    assert harness.job(second).stage == "render", "nothing waits any more"
    await draw(harness)

    assert len(harness.text.calls) == 1
    assert positive(harness)[0] == positive(harness)[1]
    assert "brown hair" in positive(harness)[0]
    created = client.post(CHARACTERS, json=CARD, params={"draft_job_id": second, "portrait_job_id": first}).json()
    assert created["tags_job"] is None
    visual = client.get(f"{CHARACTERS}/{created['id']}").json()["card"]["visual"]
    assert (visual["identity_en"], visual["usual_outfit_en"]) == (TAGS, FULL_TAGS["usual_outfit_en"])
    assert visual["outfits"] == OUTFITS
    assert created["avatar_url"] is not None, "the first portrait can be the one that is kept"


@pytest.mark.anyio
async def test_a_text_rewritten_after_the_portrait_waits_for_its_own_tags(client: TestClient, harness: Harness) -> None:
    harness.text.looks = [look()]
    job_id = ask(client, CARD)
    await harness.run_stage(RequiredMode.LLM)
    await draw(harness)
    rewritten = with_look(hair="Capelli neri lunghi.")

    assert harness.job(ask(client, rewritten, job_id)).stage == "prompt", "the next portrait translates it first"
    created = client.post(CHARACTERS, json=rewritten, params={"draft_job_id": job_id}).json()

    assert created["tags_job"]["kind"] == "visual_profile_translate"
    visual = client.get(f"{CHARACTERS}/{created['id']}").json()["card"]["visual"]
    assert visual["identity_en"]["eye_color"] == "brown eyes", "the other texts have theirs already"


@pytest.mark.anyio
async def test_a_look_that_gets_no_tag_is_not_drawn(client: TestClient, harness: Harness) -> None:
    harness.text.looks = ["non è JSON", "non è JSON"]
    job_id = ask(client, CARD)

    failed = await harness.run_stage(RequiredMode.LLM)

    assert (failed.status, failed.error_code) == (JobStatus.FAILED, "STRUCTURED_OUTPUT_INVALID")
    assert "mostrerebbe un'altra persona" in str(failed.error_detail)
    assert harness.comfy.workflows == []
    assert picture(client, job_id).status_code == 404


@pytest.mark.anyio
async def test_a_portrait_that_runs_out_of_memory_twice_is_drawn_with_rapida(
    client: TestClient, engine: Engine, media_root: Path
) -> None:
    harness = OutOfMemoryHarness(engine, MediaStore(media_root), failures=2)
    ask(client, TAGGED)

    await harness.run(RequiredMode.IMAGE)
    second = await harness.render_after_backoff()
    assert (second.payload["quality"], second.payload["fallback_from"]) == ("rapida", "alta")
    await harness.render_after_backoff()
    done = await harness.run(RequiredMode.NONE)

    assert done.status is JobStatus.COMPLETED
    assert harness.graphs() == [("alta", False), ("alta", True), ("rapida", True)]


def test_a_card_that_no_one_could_save_is_not_drawn(client: TestClient, engine: Engine) -> None:
    minor = {**TAGGED, "identity": {"first_name": "Dario", "age": 17}}
    described = with_look(face="Un ragazzino di 15 anni.")
    for card, code in ((minor, "VALIDATION_ERROR"), (described, "CONTENT_POLICY_BLOCKED")):
        refused = client.post(PORTRAITS, json={"card": card})
        assert (refused.status_code, refused.json()["code"]) == (422, code), refused.text
    assert jobs(engine) == 0


@pytest.mark.anyio
async def test_a_discarded_portrait_leaves_neither_its_picture_nor_its_job(
    client: TestClient, harness: Harness
) -> None:
    drawn = ask(client, TAGGED)
    await draw(harness)
    waiting = ask(client, TAGGED)

    for job_id in (drawn, waiting):
        assert client.delete(f"{PORTRAITS}/{job_id}").status_code == 204
        assert client.get(f"{API}/jobs/{job_id}").status_code == 404
        assert client.delete(f"{PORTRAITS}/{job_id}").status_code == 404
    assert picture(client, drawn).status_code == 404
    assert harness.media.read_staged(drawn) is None

    character_id = client.post(CHARACTERS, json=TAGGED).json()["id"]
    avatar = harness.images.request_asset(character_id, "avatar")
    assert client.delete(f"{PORTRAITS}/{avatar.id}").status_code == 404, "this one is the character's"


def test_a_portrait_that_is_being_drawn_is_cancelled(client: TestClient, engine: Engine, harness: Harness) -> None:
    job_id = ask(client, TAGGED)
    write(engine, lambda connection: harness.queue.start(connection, job_id, None, "key"))

    assert client.delete(f"{PORTRAITS}/{job_id}").status_code == 204

    job = client.get(f"{API}/jobs/{job_id}").json()
    assert (job["status"], job["cancel_requested"]) == ("running", True)


@pytest.mark.anyio
async def test_a_portrait_nobody_keeps_goes_after_a_day_and_a_kept_one_stays(
    client: TestClient, engine: Engine, harness: Harness
) -> None:
    kept = ask(client, TAGGED)
    await draw(harness)
    client.post(CHARACTERS, json=TAGGED, params={"portrait_job_id": kept})
    left = ask(client, TAGGED)
    await draw(harness)

    def cleaned_after(hours: int) -> int:
        later = datetime.now(UTC) + timedelta(hours=hours)
        return PortraitService(engine, harness.media, clock=lambda: later).remove_expired()

    assert cleaned_after(23) == 0
    assert picture(client, left).status_code == 200
    assert cleaned_after(25) == 1
    assert picture(client, left).status_code == 404
    assert harness.media.read_staged(left) is None
    assert client.get(f"{API}/jobs/{left}").status_code == 404
    assert harness.job(kept).status is JobStatus.COMPLETED
    assert len(client.get(f"{API}/images").json()["items"]) == 1


@pytest.mark.anyio
async def test_a_character_is_saved_also_when_its_portrait_cannot_be_kept(
    client: TestClient, harness: Harness, media_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_connection: Connection, _image: object) -> bool:
        raise OSError("the disk is full")

    job_id = ask(client, TAGGED)
    await draw(harness)
    with monkeypatch.context() as broken:
        broken.setattr("lyrveil.persistence.images.insert", fail)
        created = client.post(CHARACTERS, json=TAGGED, params={"portrait_job_id": job_id})

    assert (created.status_code, created.json()["avatar_url"]) == (201, None)
    assert picture(client, job_id).status_code == 200, "the portrait can still be used"
    assert client.delete(f"{PORTRAITS}/{job_id}").status_code == 204
    assert files(media_root, "images") == files(media_root, "thumbs") == [], "nor does the cut save leave a file"
    assert client.post(CHARACTERS, json=TAGGED, params={"portrait_job_id": "unknown"}).status_code == 201
