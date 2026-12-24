"""T-MOD-06 on a migrated database: the image profile and the quality the user chose reach the next image, and a job
keeps the ones it started with (ADR 0088).

The `image_request` job runs through the real scheduler and ImageGenerationService with a fake text runtime and a fake
ComfyUI, and reads its settings from the real ModelProfiles, over a models folder with a small file for each image
profile: those of the shipped catalog, and a second anime one. The routes that store the choice are in
test_model_profiles.py.
"""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, text

from integration.test_image_job import REQUEST, Harness, conversation_of, scalar
from integration.test_model_profiles import OTHER_IMAGE as OTHER
from integration.test_model_profiles import models_folder, place, profiles_for, small_catalog, with_image_profiles
from lyrveil.catalog import ImageProfile
from lyrveil.jobs.policy import JobStatus, RequiredMode
from lyrveil.jobs.scheduler import read, write
from lyrveil.media.store import MediaStore
from lyrveil.persistence import images as image_repository
from lyrveil.services.model_profiles import MODEL_FILE_MISSING

DEFAULT = "noobai-xl-1.1"
STAGES = (RequiredMode.LLM, RequiredMode.IMAGE, RequiredMode.NONE)


class Choice:
    """The user's choice (`profiles`), the files behind it, and the image job that follows it (`harness`)."""

    def __init__(self, engine: Engine, tmp_path: Path) -> None:
        self.engine = engine
        catalog = with_image_profiles(small_catalog(), OTHER)
        self._images = {profile.id: profile for profile in catalog.image}
        self._folder = models_folder(tmp_path)
        place(self._folder, catalog, *self._images)
        self.profiles = profiles_for(engine, catalog, self._folder, tmp_path / "llm-launch.env", "target")
        media = MediaStore(tmp_path / "data" / "media")
        self.harness = Harness(engine, media, [111, 222, 333], self.profiles.image_settings)

    def profile(self, profile_id: str) -> ImageProfile:
        return self._images[profile_id]

    def remove_file(self, profile_id: str) -> None:
        (self._folder / "image" / "checkpoints" / self._images[profile_id].file).unlink()

    def drawn(self, image_id: str) -> tuple[str, str, str, str]:
        """Returns what the image's row says drew it: profile, checkpoint file, its hash and the quality preset."""

        def work(connection: Connection) -> tuple[str, str, str, str]:
            row = image_repository.get(connection, image_id)
            assert row is not None
            return row["profile_id"], row["checkpoint_file"], row["checkpoint_sha256"], row["quality_preset"]

        return read(self.engine, work)

    def expected(self, profile_id: str, quality: str) -> tuple[str, str, str, str]:
        profile = self.profile(profile_id)
        return profile.id, profile.file, profile.sha256, quality


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def choice(engine: Engine, tmp_path: Path) -> Choice:
    return Choice(engine, tmp_path)


def image_of(result: dict[str, Any] | None) -> str:
    assert result is not None
    return str(result["image_id"])


def graph_of(workflow: dict[str, Any]) -> tuple[str, int]:
    """Returns the checkpoint a submitted workflow names and how many times it samples: two for **Alta**."""
    classes = [node["class_type"] for node in workflow.values()]
    return workflow["1"]["inputs"]["ckpt_name"], classes.count("KSampler")


@pytest.mark.anyio
async def test_the_next_image_is_drawn_with_the_chosen_profile_and_quality(choice: Choice) -> None:
    harness = choice.harness
    conversation_id = conversation_of(choice.engine)
    harness.images.request(conversation_id, REQUEST)
    first = await harness.run_all()
    choice.profiles.change(image_id=OTHER, quality="rapida")
    harness.images.request(conversation_id, "un'altra foto")
    second = await harness.run_all()

    assert choice.drawn(image_of(first.result)) == choice.expected(DEFAULT, "alta")
    assert choice.drawn(image_of(second.result)) == choice.expected(OTHER, "rapida")
    assert [graph_of(workflow) for workflow in harness.comfy.workflows] == [
        (choice.profile(DEFAULT).file, 2),
        (choice.profile(OTHER).file, 1),
    ]
    # The quality tags are those of the profile that draws.
    prompts = [harness.images.get(image_of(job.result))["prompt_positive"] for job in (first, second)]
    assert prompts[0].startswith("masterpiece, best quality, newest")
    assert prompts[1].startswith("masterpiece, best quality, amazing quality")


@pytest.mark.anyio
async def test_a_request_with_its_own_quality_keeps_it_and_an_avatar_follows_the_choice(choice: Choice) -> None:
    harness = choice.harness
    conversation_id = conversation_of(choice.engine)
    choice.profiles.change(quality="rapida")

    harness.images.request(conversation_id, REQUEST, quality="alta")
    explicit = await harness.run_all()
    character_id = str(scalar(choice.engine, "SELECT character_id FROM conversations"))
    harness.images.request_asset(character_id, "avatar")
    avatar = await harness.run_all()

    assert choice.drawn(image_of(explicit.result)) == choice.expected(DEFAULT, "alta")
    assert choice.drawn(image_of(avatar.result)) == choice.expected(DEFAULT, "rapida")


@pytest.mark.anyio
@pytest.mark.parametrize("done", [1, 2], ids=["after the prompt", "after the render"])
async def test_a_change_during_a_drawing_waits_for_the_next_image(choice: Choice, done: int) -> None:
    """The tags, the checkpoint and the row of one image belong to one profile, whenever the choice changes."""
    harness = choice.harness
    conversation_id = conversation_of(choice.engine)
    harness.images.request(conversation_id, REQUEST)
    for mode in STAGES[:done]:
        await harness.run_stage(mode)
    choice.profiles.change(image_id=OTHER, quality="rapida")
    running = [await harness.run_stage(mode) for mode in STAGES[done:]][-1]
    harness.images.request(conversation_id, "un'altra foto")
    following = await harness.run_all()

    assert running.status is JobStatus.COMPLETED
    assert choice.drawn(image_of(running.result)) == choice.expected(DEFAULT, "alta")
    assert graph_of(harness.comfy.workflows[0]) == (choice.profile(DEFAULT).file, 2)
    assert choice.drawn(image_of(following.result)) == choice.expected(OTHER, "rapida")


@pytest.mark.anyio
async def test_a_job_whose_payload_has_no_settings_reads_them_when_it_runs(choice: Choice) -> None:
    """A job an earlier version left between two stages has no `image_settings`: it still ends with its image."""
    harness = choice.harness
    harness.images.request(conversation_of(choice.engine), REQUEST)
    await harness.run_stage(RequiredMode.LLM)
    without = "UPDATE generation_jobs SET payload_json = json_remove(payload_json, '$.image_settings')"
    write(choice.engine, lambda connection: connection.execute(text(without)))

    await harness.run_stage(RequiredMode.IMAGE)
    finished = await harness.run_stage(RequiredMode.NONE)

    assert finished.status is JobStatus.COMPLETED
    assert choice.drawn(image_of(finished.result)) == choice.expected(DEFAULT, "alta")


@pytest.mark.anyio
async def test_a_missing_checkpoint_ends_the_job_before_any_model_works(choice: Choice) -> None:
    harness = choice.harness
    choice.remove_file(DEFAULT)
    sent = harness.images.request(conversation_of(choice.engine), REQUEST)

    failed = await harness.run_stage(RequiredMode.LLM)

    assert (failed.status, failed.stage, failed.error_code) == (JobStatus.FAILED, "prompt", MODEL_FILE_MISSING)
    assert failed.error_detail is not None
    assert f".\\scripts\\lyrveil.cmd models -Model {DEFAULT}" in failed.error_detail
    assert harness.text.calls == []
    assert harness.comfy.workflows == []
    assert ("message.failed", {"message_id": sent.reply.id, "error_code": MODEL_FILE_MISSING}) in harness.events.sent


@pytest.mark.anyio
async def test_a_regeneration_keeps_the_profile_of_its_image_until_the_file_is_gone(choice: Choice) -> None:
    harness = choice.harness
    harness.images.request(conversation_of(choice.engine), REQUEST)
    first = await harness.run_all()
    choice.profiles.change(image_id=OTHER, quality="rapida")

    harness.images.regenerate(image_of(first.result))
    await harness.run_stage(RequiredMode.IMAGE)
    second = await harness.run_stage(RequiredMode.NONE)
    assert choice.drawn(image_of(second.result)) == choice.expected(DEFAULT, "alta")

    # Without its file the active profile draws; the quality stays the image's own.
    choice.remove_file(DEFAULT)
    harness.images.regenerate(image_of(second.result))
    await harness.run_stage(RequiredMode.IMAGE)
    third = await harness.run_stage(RequiredMode.NONE)
    assert choice.drawn(image_of(third.result)) == choice.expected(OTHER, "alta")


@pytest.mark.anyio
async def test_a_picture_of_a_model_that_left_the_catalog_is_drawn_again_with_the_active_one(choice: Choice) -> None:
    """ADR 0104: the picture stays, and its stored prompt is drawn with the model in use."""
    harness = choice.harness
    harness.images.request(conversation_of(choice.engine), REQUEST)
    first = await harness.run_all()
    left = "UPDATE generated_images SET profile_id = 'illustrious-xl-v2.0', checkpoint_file = 'gone.safetensors'"
    write(choice.engine, lambda connection: connection.execute(text(left)))
    before = harness.images.get(image_of(first.result))

    harness.images.regenerate(image_of(first.result))
    await harness.run_stage(RequiredMode.IMAGE)
    second = await harness.run_stage(RequiredMode.NONE)

    assert harness.images.get(image_of(first.result)) == before
    assert choice.drawn(image_of(second.result)) == choice.expected(DEFAULT, "alta")
    assert harness.images.get(image_of(second.result))["prompt_positive"] == before["prompt_positive"]
