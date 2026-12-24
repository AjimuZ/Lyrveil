"""T-CHR-17 on a migrated database: a save queues the translation of a look that waits for English tags, the job stores
them as a version of its own, and an image asked before it ended translates first (ADR 0110).

The character is saved through the API. The job runs through the real JobScheduler with a scripted text runtime, and the
images through the harness of test_image_job. The rule itself is in tests/unit/test_card_tags.py.
"""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_image_caption import LOOK_TASK
from integration.test_image_job import Harness
from integration.test_reply_streaming import Leases
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.text_runtime import TextRequest
from lyrveil.prompts.visual_profile import EXAMPLE_RESULT, EXAMPLE_VISUAL
from lyrveil.services.visual_profile_translation import VisualProfileTranslationService
from lyrveil.settings import Settings
from unit.test_visual_profile_translation import ScriptedRuntime

URL = "/api/v1/characters"
SUMMARY = "Tag inglesi ricavati dall'aspetto"
CARD: dict[str, Any] = {"identity": {"first_name": "Dario", "age": 34}, "visual": EXAMPLE_VISUAL}
# What the tag translation wrote for the worked example, as the card holds it.
TAGS = {
    key: value for key, value in EXAMPLE_RESULT.items() if key not in {"schema_version", "usual_outfit_en", "outfits"}
}
OUTFITS = [{**EXAMPLE_VISUAL["outfits"][0], "tags_en": EXAMPLE_RESULT["outfits"][0]["tags_en"]}]
# The look with a tag for each of its texts, as a user may have chosen them.
FULL_TAGS: dict[str, Any] = {
    "identity_en": TAGS,
    "usual_outfit_en": EXAMPLE_RESULT["usual_outfit_en"],
    "outfits": OUTFITS,
}


class EditingRuntime(ScriptedRuntime):
    """A ScriptedRuntime during whose first generation the user does `edit`."""

    def __init__(self, edit: Callable[[], object], *outputs: str) -> None:
        super().__init__(*outputs)
        self.edit: Callable[[], object] | None = edit

    async def generate(self, request: TextRequest) -> str:
        if self.edit is not None:
            self.edit()
            self.edit = None
        return await super().generate(request)


def look(**fields: Any) -> str:
    return json.dumps({**EXAMPLE_RESULT, **fields}, ensure_ascii=False)


def with_look(**fields: Any) -> dict[str, Any]:
    return {**CARD, "visual": {**EXAMPLE_VISUAL, **fields}}


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


async def run_translation(engine: Engine, runtime: ScriptedRuntime) -> Job:
    """Runs the next job with the translation handler under a granted llm lease and returns it in its new state."""
    handlers = {JobKind.VISUAL_PROFILE_TRANSLATE: VisualProfileTranslationService(engine, runtime)}
    scheduler = JobScheduler(engine, JobQueue(), handlers, Leases(), lambda: RequiredMode.LLM)
    finished = await scheduler.run_once()
    assert finished is not None
    return finished


def job_kinds(engine: Engine, status: str = "queued") -> list[str]:
    def work(connection: Connection) -> list[str]:
        rows = connection.execute(
            text("SELECT kind FROM generation_jobs WHERE status = :status ORDER BY created_at, id"), {"status": status}
        )
        return [row[0] for row in rows]

    return read(engine, work)


def stored(client: TestClient, character_id: str) -> dict[str, Any]:
    detail: dict[str, Any] = client.get(f"{URL}/{character_id}").json()
    return detail


def history(client: TestClient, character_id: str) -> list[tuple[int, str, str]]:
    items = client.get(f"{URL}/{character_id}/versions").json()["items"]
    return [(item["version_no"], item["actor"], item["change_summary"]) for item in items]


@pytest.mark.anyio
async def test_a_new_look_without_tags_is_translated_as_a_version_that_says_so(
    client: TestClient, engine: Engine
) -> None:
    created = client.post(URL, json=CARD).json()
    job = created["tags_job"]
    assert (job["kind"], job["status"], job["queue_position"]) == ("visual_profile_translate", "queued", 1)
    before = stored(client, created["id"])

    finished = await run_translation(engine, ScriptedRuntime(look()))

    assert (finished.id, finished.status, finished.result) == (job["id"], JobStatus.COMPLETED, {"version_no": 2})
    after = stored(client, created["id"])
    visual = after["card"]["visual"]
    assert (visual["identity_en"], visual["usual_outfit_en"]) == (TAGS, EXAMPLE_RESULT["usual_outfit_en"])
    assert visual["outfits"][0]["tags_en"] == ["grey sweater", "jeans"]
    assert visual["hair"] == EXAMPLE_VISUAL["hair"]
    assert after["updated_at"] == before["updated_at"], "nobody edited the character, so the list keeps its order"
    assert history(client, created["id"]) == [(2, "proposal", SUMMARY), (1, "user", "Creazione")]


@pytest.mark.anyio
async def test_saves_queue_one_translation_and_only_for_a_look_that_waits(client: TestClient, engine: Engine) -> None:
    tagged = client.post(URL, json=with_look(**FULL_TAGS)).json()
    assert tagged["tags_job"] is None, "every text has its tags"
    created = client.post(URL, json=CARD).json()
    older = {**CARD, "identity": {**CARD["identity"], "age": 35}}
    saved = client.put(f"{URL}/{created['id']}", json=older).json()
    assert saved["tags_job"]["id"] == created["tags_job"]["id"]
    assert job_kinds(engine) == ["visual_profile_translate"]

    await run_translation(engine, ScriptedRuntime(look()))
    form = stored(client, created["id"])["card"]
    unrelated = {**form, "identity": {**form["identity"], "age": 36}}
    assert client.put(f"{URL}/{created['id']}", json=unrelated).json()["tags_job"] is None
    assert job_kinds(engine) == []


@pytest.mark.anyio
async def test_a_new_text_renews_only_its_tags_and_keeps_those_chosen_by_hand(
    client: TestClient, engine: Engine
) -> None:
    own = {**TAGS, "hair_color": "black hair", "eye_color": "grey eyes", "body": ["slim"], "extra": ["mole"]}
    chosen = {**FULL_TAGS, "identity_en": own, "usual_outfit_en": ["canvas jacket"]}
    character_id = client.post(URL, json=with_look(**chosen)).json()["id"]
    green = {**chosen, "identity_en": {**own, "eye_color": "green eyes"}}
    changed = with_look(**green, hair="Capelli castani.", eyes="Verdi.")
    assert client.put(f"{URL}/{character_id}", json=changed).json()["tags_job"] is not None
    copy_id = client.post(f"{URL}/{character_id}/duplicate").json()["id"]

    await run_translation(engine, ScriptedRuntime(look()))

    visual = stored(client, character_id)["card"]["visual"]
    slots = visual["identity_en"]
    assert (slots["hair_color"], slots["hair_length"], slots["hairstyle"]) == (
        "brown hair",
        "short hair",
        ["messy hair"],
    )
    assert (slots["eye_color"], slots["extra"], slots["body"], visual["usual_outfit_en"]) == (
        "green eyes",
        ["mole"],
        ["slim"],
        ["canvas jacket"],
    )
    copied = client.put(f"{URL}/{copy_id}", json=stored(client, copy_id)["card"]).json()
    assert copied["tags_job"] is not None, "the copy waits for the tags its source waited for"


@pytest.mark.anyio
async def test_one_tag_chosen_by_hand_stays_and_the_other_texts_get_theirs(client: TestClient, engine: Engine) -> None:
    created = client.post(URL, json=with_look(identity_en={"hair_color": "black hair"})).json()
    assert created["tags_job"] is not None, "the outfit and the eyes are written and have no tag"

    await run_translation(engine, ScriptedRuntime(look()))

    visual = stored(client, created["id"])["card"]["visual"]
    assert visual["identity_en"] == {**TAGS, "hair_color": "black hair", "hair_length": None, "hairstyle": []}
    assert (visual["usual_outfit_en"], visual["outfits"]) == (EXAMPLE_RESULT["usual_outfit_en"], OUTFITS)


@pytest.mark.anyio
async def test_a_restored_version_whose_tags_waited_waits_again(client: TestClient, engine: Engine) -> None:
    character_id = client.post(URL, json=with_look(**FULL_TAGS)).json()["id"]
    client.put(f"{URL}/{character_id}", json=with_look(**FULL_TAGS, hair="Capelli rossi."))
    await run_translation(engine, ScriptedRuntime(look(hair_color="red hair")))

    waited = client.post(f"{URL}/{character_id}/versions/2/restore").json()
    assert waited["card"]["visual"]["identity_en"]["hair_color"] == "brown hair", "the tags of the text before"
    assert client.put(f"{URL}/{character_id}", json=waited["card"]).json()["tags_job"] is not None
    job = await run_translation(engine, ScriptedRuntime(look(hair_color="red hair")))
    assert job.result == {"version_no": 5}
    assert stored(client, character_id)["card"]["visual"]["identity_en"]["hair_color"] == "red hair"

    first = client.post(f"{URL}/{character_id}/versions/1/restore").json()
    assert client.put(f"{URL}/{character_id}", json=first["card"]).json()["tags_job"] is None, "its tags fit its texts"


@pytest.mark.anyio
async def test_a_look_that_changes_during_the_translation_is_translated_again_from_its_new_text(
    client: TestClient, engine: Engine
) -> None:
    character_id = client.post(URL, json=CARD).json()["id"]

    def edit() -> None:
        client.put(f"{URL}/{character_id}", json=with_look(hair="Capelli rossi."))

    first = await run_translation(engine, EditingRuntime(edit, look()))
    assert first.result == {"version_no": None}
    assert stored(client, character_id)["card"]["visual"]["identity_en"]["hair_color"] is None

    runtime = ScriptedRuntime(look(hair_color="red hair"))
    second = await run_translation(engine, runtime)
    assert second.result == {"version_no": 3}
    assert "Capelli rossi." in runtime.requests[0].prompt
    assert stored(client, character_id)["card"]["visual"]["identity_en"]["hair_color"] == "red hair"


@pytest.mark.anyio
async def test_a_refused_translation_stores_nothing_and_the_look_still_waits(
    client: TestClient, engine: Engine
) -> None:
    character_id = client.post(URL, json=CARD).json()["id"]
    refused = look(extra=["topless"])

    failed = await run_translation(engine, ScriptedRuntime(refused, refused))

    assert (failed.status, failed.error_code) == (JobStatus.FAILED, "STRUCTURED_OUTPUT_INVALID")
    assert "visual.identity_en.extra" in str(failed.error_detail)
    assert history(client, character_id) == [(1, "user", "Creazione")]
    assert client.put(f"{URL}/{character_id}", json=CARD).json()["tags_job"] is not None


@pytest.mark.anyio
async def test_a_form_opened_before_the_translation_does_not_undo_its_tags(client: TestClient, engine: Engine) -> None:
    character_id = client.post(URL, json=CARD).json()["id"]
    await run_translation(engine, ScriptedRuntime(look()))
    form = with_look(eyes="Occhi verdi.", identity_en={"skin": "tan"})

    saved = client.put(f"{URL}/{character_id}", json=form, params={"base_version": 1}).json()

    slots = saved["card"]["visual"]["identity_en"]
    assert slots == {**TAGS, "skin": "tan", "face": []}, (
        "`skin` and `face` are the tags of one text, which the user chose"
    )
    assert saved["card"]["visual"]["usual_outfit_en"] == EXAMPLE_RESULT["usual_outfit_en"]
    assert saved["tags_job"] is not None, "the text of the eyes changed"
    unknown = client.put(f"{URL}/{character_id}", json=form, params={"base_version": 9})
    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")


@pytest.fixture
def harness(client: TestClient, engine: Engine, tmp_path: Path) -> Harness:
    """The image jobs on the database that `client` has migrated and saves the characters in."""
    return Harness(engine, MediaStore(tmp_path / "data" / "media"), [111, 222])


def generated(harness: Harness, *, looks: bool) -> list[str]:
    """The prompts of the translations of a look, or of the scenes, in order."""
    prompts = [request.prompt for kind, request in harness.text.calls if kind == "generate"]
    return [prompt for prompt in prompts if (LOOK_TASK in prompt) is looks]


@pytest.mark.anyio
async def test_an_image_asked_before_the_translation_translates_first_with_the_same_scene_prompt(
    client: TestClient, engine: Engine, harness: Harness
) -> None:
    waiting = client.post(URL, json=CARD).json()
    ready = client.post(URL, json=with_look(**FULL_TAGS)).json()
    harness.text.looks = [look()]

    harness.images.request_asset(waiting["id"], "avatar")
    done = await harness.run_all()
    harness.images.request_asset(ready["id"], "avatar")
    await harness.run_all()

    assert done.status is JobStatus.COMPLETED
    first, second = (workflow["3"]["inputs"]["text"] for workflow in harness.comfy.workflows)
    assert "brown hair" in first
    assert "dark shirt" in first
    assert first == second, "the first image shows the tags that the version stores"
    assert len(generated(harness, looks=True)) == 1
    before, after = generated(harness, looks=False)
    assert before == after, "the scene reads the Italian look, so the tags do not change its prompt"
    assert history(client, waiting["id"])[0] == (2, "proposal", SUMMARY)

    idle = ScriptedRuntime()
    job = await run_translation(engine, idle)
    assert (job.id, job.result) == (waiting["tags_job"]["id"], {"version_no": None})
    assert idle.requests == [], "the image did the work of the queued job"


@pytest.mark.anyio
async def test_a_character_without_any_tag_is_not_drawn_when_the_translation_is_refused(
    client: TestClient, harness: Harness
) -> None:
    character_id = client.post(URL, json=CARD).json()["id"]
    refused = look(extra=["topless"])
    harness.text.looks = [refused, refused]
    harness.images.request_asset(character_id, "avatar")

    failed = await harness.run_stage(RequiredMode.LLM)

    assert (failed.status, failed.error_code) == (JobStatus.FAILED, "STRUCTURED_OUTPUT_INVALID")
    assert "mostrerebbe un'altra persona" in str(failed.error_detail)
    assert (generated(harness, looks=False), harness.comfy.workflows) == ([], [])


@pytest.mark.anyio
async def test_a_character_with_tags_is_drawn_with_them_when_a_new_text_is_refused(
    client: TestClient, harness: Harness
) -> None:
    card = with_look(identity_en={"hair_color": "black hair"})
    character_id = client.post(URL, json=card).json()["id"]
    client.put(f"{URL}/{character_id}", json={**card, "visual": {**card["visual"], "eyes": "Occhi verdi."}})
    harness.text.looks = ["non è JSON", "non è JSON"]
    harness.images.request_asset(character_id, "avatar")

    done = await harness.run_all()

    assert done.status is JobStatus.COMPLETED
    assert "black hair" in harness.comfy.workflows[0]["3"]["inputs"]["text"]
