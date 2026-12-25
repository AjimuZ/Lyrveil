"""T-MOD-06, T-MOD-08, T-IMG-23 and T-IMG-25 on a migrated database: the image profile and the quality the user chose
reach the next image, a job keeps the ones it started with (ADR 0088), each style draws with its own profile, also when
a picture is drawn again (ADR 0104), and a model in several files is one of them (ADR 0108).

The `image_request` job runs through the real scheduler and ImageGenerationService with a fake text runtime and a fake
ComfyUI, and reads its settings from the real ModelProfiles, over a models folder with a small file for each image
profile: those of the shipped catalog, and a second anime one. The routes that store the choice are in
test_model_profiles.py.
"""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, Engine, text

from integration.test_image_caption import CARD
from integration.test_image_job import REQUEST, STAMP, Harness, conversation_of, scalar
from integration.test_model_profiles import (
    ANIMA,
    MOSS,
    REALISTIC,
    models_folder,
    place,
    profiles_for,
    small_catalog,
    with_image_profiles,
)
from integration.test_model_profiles import OTHER_IMAGE as OTHER
from lyrveil.catalog import ImageProfile, stored_files
from lyrveil.domain.identifiers import new_id
from lyrveil.jobs.policy import JobStatus, RequiredMode
from lyrveil.jobs.queue import Job
from lyrveil.jobs.scheduler import read, write
from lyrveil.media.store import MediaStore
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import images as image_repository
from lyrveil.services.conversations import ConversationService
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
        for item in stored_files(self._images[profile_id]):
            (self._folder / item.path).unlink()

    def drawn(self, image_id: str) -> tuple[str, str, str, str]:
        """Returns what the image's row says drew it: profile, checkpoint file, its hash and the quality preset."""

        def work(connection: Connection) -> tuple[str, str, str, str]:
            row = image_repository.get(connection, image_id)
            assert row is not None
            return row["profile_id"], row["checkpoint_file"], row["checkpoint_sha256"], row["quality_preset"]

        return read(self.engine, work)

    def expected(self, profile_id: str, quality: str) -> tuple[str, str, str, str]:
        profile = self.profile(profile_id)
        if profile.files is not None:
            model = next(item for item in profile.files if item.role == "diffusion_model")
            return profile.id, f"{profile.id}/{model.file}", model.sha256, quality
        assert profile.file is not None
        assert profile.sha256 is not None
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


def realistic_conversation(engine: Engine) -> str:
    """Starts a chat with a second character, CARD in the realistic style, and returns its id."""
    card = CARD.model_copy(update={"visual": CARD.visual.model_copy(update={"render_style": "realistic"})})
    character_id = new_id()
    write(engine, lambda c: character_repository.insert(c, character_id=character_id, card=card, now=STAMP))
    return ConversationService(engine).create(character_id).id


async def finish_all(harness: Harness) -> list[Job]:
    """Runs every queued image job as the GPU modes allow, all the text stages first, and returns the jobs that ended,
    in order."""
    ended = []
    for mode in (RequiredMode.LLM, RequiredMode.IMAGE):
        harness.mode = mode
        while (job := await harness.scheduler.run_once()) is not None:
            if job.status is not JobStatus.QUEUED:
                ended.append(job)
    return ended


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


@pytest.mark.anyio
async def test_two_styles_in_one_queue_draw_with_two_checkpoints(choice: Choice) -> None:
    """T-IMG-23: each picture uses the model of its character's style, whatever the other jobs of the queue use."""
    harness = choice.harness
    anime = harness.images.request(conversation_of(choice.engine), REQUEST)
    realistic = harness.images.request(realistic_conversation(choice.engine), REQUEST)

    ended = {job.id: job for job in await finish_all(harness)}

    assert choice.drawn(image_of(ended[anime.job.id].result)) == choice.expected(DEFAULT, "alta")
    assert choice.drawn(image_of(ended[realistic.job.id].result)) == choice.expected(REALISTIC, "alta")
    drawn = {graph_of(workflow)[0] for workflow in harness.comfy.workflows}
    assert len(harness.comfy.workflows) == 2
    assert drawn == {choice.profile(DEFAULT).file, choice.profile(REALISTIC).file}
    styles = "SELECT group_concat(render_style) FROM (SELECT render_style FROM generated_images ORDER BY render_style)"
    assert scalar(choice.engine, styles) == "anime,realistic"


@pytest.mark.anyio
async def test_a_missing_realistic_model_stops_the_picture_and_never_draws_an_anime_one(choice: Choice) -> None:
    """T-IMG-23: the job fails before any model works, with the command that downloads the model."""
    harness = choice.harness
    choice.remove_file(REALISTIC)
    sent = harness.images.request(realistic_conversation(choice.engine), REQUEST)

    failed = await harness.run_stage(RequiredMode.LLM)

    assert (failed.status, failed.stage, failed.error_code) == (JobStatus.FAILED, "prompt", MODEL_FILE_MISSING)
    assert failed.error_detail is not None
    assert f".\\scripts\\lyrveil.cmd models -Model {REALISTIC}" in failed.error_detail
    assert harness.text.calls == []
    assert harness.comfy.workflows == []
    assert ("message.failed", {"message_id": sent.reply.id, "error_code": MODEL_FILE_MISSING}) in harness.events.sent
    # The anime characters draw as before.
    harness.images.request(conversation_of(choice.engine), REQUEST)
    drawn = await harness.run_all()
    assert choice.drawn(image_of(drawn.result)) == choice.expected(DEFAULT, "alta")


@pytest.mark.anyio
async def test_a_picture_is_drawn_again_in_its_own_style_only(choice: Choice) -> None:
    """T-IMG-25: the style is that of the picture, also after its character changed style, and a missing model stops
    the drawing instead of crossing to the other style."""
    harness = choice.harness
    harness.images.request(realistic_conversation(choice.engine), REQUEST)
    first = await harness.run_all()
    to_anime = "UPDATE character_visual_profiles SET render_style = 'anime'"
    write(choice.engine, lambda connection: connection.execute(text(to_anime)))

    harness.images.regenerate(image_of(first.result))
    await harness.run_stage(RequiredMode.IMAGE)
    second = await harness.run_stage(RequiredMode.NONE)
    assert choice.drawn(image_of(second.result)) == choice.expected(REALISTIC, "alta")
    again = "SELECT render_style FROM generated_images WHERE id = :id"
    assert scalar(choice.engine, again, id=image_of(second.result)) == "realistic"

    choice.remove_file(REALISTIC)
    harness.images.regenerate(image_of(second.result))
    failed = await harness.run_stage(RequiredMode.IMAGE)
    assert (failed.status, failed.stage, failed.error_code) == (JobStatus.FAILED, "render", MODEL_FILE_MISSING)
    assert len(harness.comfy.workflows) == 2


def loaded_by(workflow: dict[str, Any]) -> list[str]:
    """Returns the model files that a submitted workflow loads, in the order of its nodes."""
    inputs = ("ckpt_name", "unet_name", "clip_name", "vae_name")
    return [node["inputs"][name] for node in workflow.values() for name in inputs if name in node["inputs"]]


@pytest.mark.anyio
async def test_a_model_in_several_files_draws_a_photo_and_an_avatar(choice: Choice) -> None:
    """T-MOD-08: the prompt, the graph and the row are those of the model."""
    harness = choice.harness
    choice.profiles.change(image_id=ANIMA)
    harness.images.request(conversation_of(choice.engine), REQUEST)
    photo = await harness.run_all()
    character_id = str(scalar(choice.engine, "SELECT character_id FROM conversations"))
    harness.images.request_asset(character_id, "avatar")
    avatar = await harness.run_all()

    model, encoder, vae = (item.file for item in choice.profile(ANIMA).files or [])
    for job in (photo, avatar):
        assert choice.drawn(image_of(job.result)) == choice.expected(ANIMA, "alta")
        stored = harness.images.get(image_of(job.result))
        assert stored["workflow_id"] == "anima.v1.json"
        # One pass: there is no second one to describe.
        assert (stored["hires_denoise"], stored["hires_scale"], stored["hires_steps"]) == (None, None, None)
        assert stored["prompt_positive"].startswith("masterpiece, best quality, safe, 1girl, solo, adult, woman, ")
        assert "27 year old adult woman" in stored["prompt_positive"]
    assert [loaded_by(workflow) for workflow in harness.comfy.workflows] == [
        [f"{ANIMA}/{model}", f"{ANIMA}/{encoder}", f"{ANIMA}/{vae}"]
    ] * 2
    sizes = [
        (workflow["6"]["inputs"]["width"], workflow["6"]["inputs"]["height"]) for workflow in harness.comfy.workflows
    ]
    assert sizes == [(1040, 1520), (1248, 1248)]


@pytest.mark.anyio
async def test_juggernaut_moss_draws_a_photo_of_a_realistic_character(choice: Choice) -> None:
    """T-MOD-08: the anime profile does not change, and Rigenera draws the same sentences with the same model."""
    harness = choice.harness
    choice.profiles.change(realistic_image_id=MOSS)
    harness.images.request(realistic_conversation(choice.engine), REQUEST)
    first = await harness.run_all()
    choice.profiles.change(realistic_image_id=REALISTIC)
    harness.images.regenerate(image_of(first.result))
    await harness.run_stage(RequiredMode.IMAGE)
    second = await harness.run_stage(RequiredMode.NONE)

    prompts = set()
    for job in (first, second):
        assert choice.drawn(image_of(job.result)) == choice.expected(MOSS, "alta")
        stored = harness.images.get(image_of(job.result))
        assert stored["workflow_id"] == "moss_image.v1.json"
        prompts.add((stored["prompt_positive"], stored["prompt_negative"]))
    ((positive, negative),) = prompts
    assert positive.startswith("A photograph of a 27 year old adult woman. She has ")
    assert "child" in negative.split(", ")
    files = [f"{MOSS}/{item.file}" for item in choice.profile(MOSS).files or []]
    assert [loaded_by(workflow) for workflow in harness.comfy.workflows] == [files, files]
    harness.images.request(conversation_of(choice.engine), REQUEST)
    assert choice.drawn(image_of((await harness.run_all()).result)) == choice.expected(DEFAULT, "alta")


@pytest.mark.anyio
async def test_one_queue_draws_with_one_file_then_with_several_and_back(choice: Choice) -> None:
    harness = choice.harness
    waiting = []
    for profile_id in (DEFAULT, ANIMA, OTHER):
        choice.profiles.change(image_id=profile_id)
        sent = harness.images.request(conversation_of(choice.engine), REQUEST)
        await harness.run_stage(RequiredMode.LLM)
        waiting.append((sent.job.id, profile_id))

    ended = {job.id: job for job in await finish_all(harness)}

    assert {job.status for job in ended.values()} == {JobStatus.COMPLETED}
    for job_id, profile_id in waiting:
        assert choice.drawn(image_of(ended[job_id].result)) == choice.expected(profile_id, "alta")
    assert sorted(len(loaded_by(workflow)) for workflow in harness.comfy.workflows) == [1, 1, 3]


@pytest.mark.anyio
async def test_a_picture_of_anima_is_drawn_again_by_anima_or_by_nothing(choice: Choice) -> None:
    """ADR 0108: its prompt is not one of an SDXL checkpoint, so none takes its place."""
    harness = choice.harness
    choice.profiles.change(image_id=ANIMA)
    harness.images.request(conversation_of(choice.engine), REQUEST)
    first = await harness.run_all()
    choice.profiles.change(image_id=DEFAULT, quality="rapida")

    harness.images.regenerate(image_of(first.result))
    await harness.run_stage(RequiredMode.IMAGE)
    second = await harness.run_stage(RequiredMode.NONE)
    assert choice.drawn(image_of(second.result)) == choice.expected(ANIMA, "alta")
    before, after = (harness.images.get(image_of(job.result)) for job in (first, second))
    assert (after["prompt_positive"], after["workflow_id"]) == (before["prompt_positive"], "anima.v1.json")

    choice.remove_file(ANIMA)
    harness.images.regenerate(image_of(second.result))
    failed = await harness.run_stage(RequiredMode.IMAGE)
    assert (failed.status, failed.stage, failed.error_code) == (JobStatus.FAILED, "render", MODEL_FILE_MISSING)
    assert failed.error_detail is not None
    assert f".\\scripts\\lyrveil.cmd models -Model {ANIMA}" in failed.error_detail
    assert len(harness.comfy.workflows) == 2


@pytest.mark.anyio
async def test_a_picture_of_a_checkpoint_never_goes_to_the_active_anima(choice: Choice) -> None:
    harness = choice.harness
    choice.profiles.change(image_id=OTHER)
    harness.images.request(conversation_of(choice.engine), REQUEST)
    first = await harness.run_all()
    choice.profiles.change(image_id=ANIMA)
    choice.remove_file(OTHER)

    harness.images.regenerate(image_of(first.result))
    await harness.run_stage(RequiredMode.IMAGE)
    second = await harness.run_stage(RequiredMode.NONE)

    assert choice.drawn(image_of(second.result)) == choice.expected(DEFAULT, "alta")
