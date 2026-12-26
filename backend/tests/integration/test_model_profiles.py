"""T-MOD-03 and T-MOD-04: profile changes and custom registration (docs/models.md, Selecting a profile and Custom
profiles; docs/security.md, Model files), on a migrated database, through the /settings/models routes and the real
JobScheduler, over a models folder and a launch file in a temporary folder. It also holds the route side of T-MOD-06,
the choice of the image profile and quality; test_image_profile_choice.py draws with it, and the integration half of
T-MSG-18, the prompt format of the model that is loaded.

The catalog is the shipped one with small sizes, so its files can be written here. The orchestrator is a fake that
plays its text side: a desired mode `none` stops the runtime and reports the verified release as IDLE, and `llm` loads
the launch file as it is at that moment, which the fake records. The orchestrator's own part, the stop with its release
verified and the start that follows, is in orchestrator/tests/integration/test_profile_change.py.
"""

import hashlib
import json
import os
from collections.abc import AsyncIterator
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine

from integration.test_launch_levels import find_catalog, values
from lyrveil.catalog import Catalog, Tier, parse_catalog, stored_files
from lyrveil.jobs.handlers import JobDone, JobOutcome, RunContext
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.main import create_app
from lyrveil.model_files import ModelFileRefusedError, ModelFiles
from lyrveil.orchestration.client import DesiredMode, GpuStatus, Lease, LeaseMode, LeaseOutcome
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.persistence.settings import (
    IMAGES_PROFILE_ID,
    IMAGES_QUALITY,
    IMAGES_REALISTIC_PROFILE_ID,
    LLM_PROFILE_ID,
    MODELS_CUSTOM,
    get_value,
    set_value,
)
from lyrveil.ports.text_runtime import TextChunk, TextRequest, TextRuntimeInfo
from lyrveil.services.active_prompting import ActivePrompting
from lyrveil.services.chat_inference import ReplySettings
from lyrveil.services.model_maintenance import ModelMaintenance
from lyrveil.services.model_profiles import (
    CUSTOM_HASH,
    MODEL_FILE_MISSING,
    ModelProfiles,
    ProfileUnavailableError,
    machine_tier,
)
from lyrveil.settings import Settings

API = "/api/v1"
BOOT = "0192f3a0-0000-7000-8000-000000000000"
CUSTOM_TEXT = "my-model.Q4_K_M.gguf"
CUSTOM_IMAGE = "my-checkpoint.safetensors"
# The test-only profile of with_target_only.
TARGET_ONLY = "target-only-12b"
# Test-only profiles of with_image_profiles.
OTHER_IMAGE = "other-xl-2.0"
OLDER_IMAGE = "other-xl-1.0"
# The realistic default of the shipped catalog (ADR 0104).
REALISTIC = "juggernaut-xl-ragnarok"
# The second anime model of the shipped catalog, which is in several files (ADR 0108).
ANIMA = "anima-aesthetic-v1.1"
# The second realistic one, in several files too.
MOSS = "juggernaut-moss-v1"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def small_catalog() -> Catalog:
    """The shipped catalog with every size set to a few kilobytes."""
    document = json.loads(find_catalog().read_text(encoding="utf-8"))
    for index, entry in enumerate(document["text"] + document["image"] + document["vision"]):
        for item in entry.get("files") or [entry]:
            item["bytes"] = 1000 + index
    return parse_catalog(document)


def models_folder(tmp_path: Path) -> Path:
    """Makes the two empty model folders under `tmp_path` and returns their root."""
    root = tmp_path / "models"
    (root / "llm").mkdir(parents=True)
    (root / "image" / "checkpoints").mkdir(parents=True)
    return root


@pytest.fixture
def catalog() -> Catalog:
    return small_catalog()


@pytest.fixture
def models(tmp_path: Path) -> Path:
    return models_folder(tmp_path)


@pytest.fixture
def launch_file(tmp_path: Path) -> Path:
    return tmp_path / "data" / "runtime" / "llm-launch.env"


def place(models: Path, catalog: Catalog, *profile_ids: str) -> None:
    """Writes the files of each catalog profile with their catalog sizes."""
    for profile in catalog.profiles:
        for item in stored_files(profile) if profile.id in profile_ids else ():
            (models / item.path).parent.mkdir(parents=True, exist_ok=True)
            (models / item.path).write_bytes(b"\0" * item.bytes)


def with_target_only(catalog: Catalog) -> Catalog:
    """Returns `catalog` with one more text profile, TARGET_ONLY, a copy of its last one that needs the target tier.

    Since ADR 0045 no shipped profile needs it, and the tier rule still needs a profile to refuse."""
    document = catalog.model_dump(mode="json")
    extra = dict(document["text"][-1])
    extra |= {
        "id": TARGET_ONLY,
        "display_name": "Target only",
        "file": "Target-Only.gguf",
        "bytes": 2000,
        "min_tier": "target",
        "default_tiers": [],
    }
    extra["url"] = extra["url"].rsplit("/", 1)[0] + "/Target-Only.gguf"
    document["text"].append(extra)
    return parse_catalog(document)


def with_image_profiles(catalog: Catalog, *profile_ids: str) -> Catalog:
    """Returns `catalog` with one more image profile for each id, a copy of the default with a file of its own and the
    `illustrious` prompt preset, which no tier has as its default.

    Since ADR 0104 the catalog has one anime profile, and a choice needs a second one."""
    document = catalog.model_dump(mode="json")
    default = dict(document["image"][0])
    for index, profile_id in enumerate(profile_ids):
        name = f"{profile_id}.safetensors"
        document["image"].append(
            {
                **default,
                "id": profile_id,
                "display_name": profile_id,
                "file": name,
                "url": default["url"].rsplit("/", 1)[0] + f"/{name}",
                "bytes": 3000 + index,
                "sha256": f"{index + 1:064x}",
                "defaults": "illustrious",
                "default_tiers": [],
            }
        )
    return parse_catalog(document)


def profiles_for(engine: Engine, catalog: Catalog, models: Path, launch_file: Path, tier: Tier) -> ModelProfiles:
    upgrade_to_head(engine)
    return ModelProfiles(engine, catalog, tier, ModelFiles(models), launch_file)


def client_for(settings: Settings, engine: Engine, profiles: ModelProfiles) -> TestClient:
    return TestClient(create_app(settings, engine, model_profiles=profiles), base_url="http://localhost:4200")


class Orchestrator:
    """The orchestrator's text side for a reload, and a lease provider that grants every lease.

    `none` makes the next two long polls report the stop and then IDLE, the verified release; `llm` is accepted only
    in IDLE, and records the MODEL_FILE of the launch file, which the runtime reads when it starts."""

    def __init__(self, launch_file: Path) -> None:
        self.launch_file = launch_file
        self.status = GpuStatus(state="LLM_READY", desired_mode="llm", draining=False, seq=1, boot_id=BOOT)
        self.pending: list[GpuStatus] = []
        self.requests: list[tuple[DesiredMode, str | None]] = []
        self.loaded: list[str] = []
        self.leased: list[tuple[str, list[str]]] = []

    def _moved(self, state: str, desired: DesiredMode) -> GpuStatus:
        return replace(self.status, state=state, desired_mode=desired, seq=(self.status.seq or 0) + 1)

    def read_state(self) -> GpuStatus:
        return self.status

    def wait_for_state(self, since: int, wait_s: float) -> GpuStatus:
        if self.pending:
            self.status = self.pending.pop(0)
        return self.status

    def request_mode(self, mode: DesiredMode, job_id: str | None = None) -> None:
        self.requests.append((mode, job_id))
        if mode == "none":
            self.status = replace(self.status, desired_mode="none")
            self.pending = [self._moved("UNLOADING_LLM", "none"), self._moved("IDLE", "none")]
        elif mode == "llm":
            assert self.status.state == "IDLE", "the new file may load only after the verified release"
            self.loaded.append(values(self.launch_file)["MODEL_FILE"])
            self.status = self._moved("LLM_READY", "llm")

    def acquire_lease(self, mode: LeaseMode, job_id: str) -> Lease:
        self.leased.append((job_id, list(self.loaded)))
        return Lease(id=f"lease-{job_id}", mode=mode, job_id=job_id, ttl_s=30, expires_in_s=30.0)

    def renew_lease(self, lease: Lease) -> Lease:
        return lease

    def release_lease(self, lease: Lease, outcome: LeaseOutcome = "ok") -> bool:
        return True


class Reply:
    """A reply handler that finishes at once."""

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        return JobDone()


class LoadedModel:
    """A TextRuntime that reports the model the orchestrator loaded last, named as KoboldCpp names it."""

    def __init__(self, orchestrator: Orchestrator) -> None:
        self.orchestrator = orchestrator

    async def count_tokens(self, text: str, *, special: bool = False) -> int:
        return len(text.split())

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        yield TextChunk("", "stop", "")

    async def generate(self, request: TextRequest) -> str:
        return ""

    async def abort(self, genkey: str) -> bool:
        return True

    async def info(self) -> TextRuntimeInfo:
        return TextRuntimeInfo(self.orchestrator.loaded[-1].removesuffix(".gguf"), "1.124.2", 8192)


def scheduler_for(engine: Engine, profiles: ModelProfiles, orchestrator: Orchestrator) -> JobScheduler:
    return JobScheduler(
        engine,
        JobQueue(),
        {JobKind.MAINTENANCE: ModelMaintenance(profiles, orchestrator), JobKind.CHAT_REPLY: Reply()},
        orchestrator,
        lambda: RequiredMode.LLM,
        mode_switch=orchestrator,
    )


def depth(engine: Engine) -> int:
    return read(engine, JobQueue().depth)


@pytest.mark.anyio
async def test_a_text_profile_change_writes_the_launch_file_and_the_reload_stops_verifies_and_loads_it(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "rocinante-x-12b", "rocinante-12b-v1.1")
    profiles = profiles_for(engine, catalog, models, launch_file, "target")
    assert profiles.ensure_launch_file() is True
    assert values(launch_file)["MODEL_PROFILE"] == "rocinante-x-12b"
    orchestrator = Orchestrator(launch_file)
    client = client_for(settings, engine, profiles)

    listed = client.get(f"{API}/settings/models").json()
    assert listed["tier"] == "target"
    assert listed["active"] == {"text": "rocinante-x-12b", "image": "noobai-xl-1.1", "realistic_image": REALISTIC}
    states = {item["id"]: (item["state"], item["selectable"]) for item in listed["text"]}
    assert states["rocinante-12b-v1.1"] == ("verified", True)
    noobai = next(item for item in listed["image"] if item["id"] == "noobai-xl-1.1")
    assert (noobai["state"], noobai["download_command"]) == (
        "missing",
        ".\\scripts\\lyrveil.cmd models -Model noobai-xl-1.1",
    )

    changed = client.patch(f"{API}/settings/models", json={"llm_profile_id": "rocinante-12b-v1.1"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["active"]["text"] == "rocinante-12b-v1.1"
    small = next(profile for profile in catalog.text if profile.id == "rocinante-12b-v1.1")
    assert values(launch_file) == {
        "MODEL_PROFILE": "rocinante-12b-v1.1",
        "MODEL_FILE": small.file,
        "CONTEXT_SIZE": str(small.context_size),
        "GPU_LAYERS": "-1",
        "BATCH_SIZE": str(small.batch_size),
        "MOE_CPU_LAYERS": "0",
        "USE_MMAP": "1" if small.use_mmap else "0",
        "KV_QUANT": small.kv_quant,
        "SWA_PADDING": str(small.swa_padding),
        "SMART_CACHE": str(small.smart_cache),
        "LEVEL": "A",
    }
    assert read(engine, lambda connection: get_value(connection, LLM_PROFILE_ID)) == "rocinante-12b-v1.1"
    # The change alone touches no mode: the runtime reads the file at its next load.
    assert orchestrator.requests == []

    reply = write(engine, lambda connection: JobQueue().enqueue(connection, JobKind.CHAT_REPLY))
    applied = client.post(f"{API}/settings/models/apply")
    assert applied.status_code == 202, applied.text
    job = applied.json()
    # Ahead of the reply already queued, so the reply runs on the new model.
    assert (job["kind"], job["status"], job["queue_position"]) == ("maintenance", "queued", 1)
    assert client.post(f"{API}/settings/models/apply").json()["id"] == job["id"]

    scheduler = scheduler_for(engine, profiles, orchestrator)
    reloaded = await scheduler.run_once()
    assert reloaded is not None
    assert (reloaded.id, reloaded.status) == (job["id"], JobStatus.COMPLETED)
    assert reloaded.result == {"profile_id": "rocinante-12b-v1.1", "model_file": small.file}
    # The runtime stopped, the release was verified (IDLE), and only then the new file loaded.
    assert orchestrator.requests == [("none", job["id"]), ("llm", job["id"])]
    assert orchestrator.loaded == [small.file]

    answered = await scheduler.run_once()
    assert answered is not None
    assert (answered.id, answered.status) == (reply.id, JobStatus.COMPLETED)
    assert orchestrator.leased == [(reply.id, [small.file])]


@pytest.mark.anyio
async def test_a_chosen_profile_changes_the_prompt_format_only_once_it_is_loaded(
    engine: Engine, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    """T-MSG-18: the choice rewrites the launch file at once, and the replies before **Applica ora** still go to the
    model that was loaded."""
    place(models, catalog, "rocinante-x-12b", "rocinante-12b-v1.1")
    profiles = profiles_for(engine, catalog, models, launch_file, "target")
    profiles.ensure_launch_file()
    orchestrator = Orchestrator(launch_file)
    orchestrator.loaded.append(values(launch_file)["MODEL_FILE"])
    prompting = ActivePrompting(
        ReplySettings(), profiles.launch_settings, profiles.template_of, profiles.loaded_template
    )
    seen: list[str] = []

    class Prompted:
        """A reply handler that keeps the template its prompt would have."""

        async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
            seen.append(prompting.template())
            return JobDone()

    scheduler = JobScheduler(
        engine,
        JobQueue(),
        {JobKind.MAINTENANCE: ModelMaintenance(profiles, orchestrator), JobKind.CHAT_REPLY: Prompted()},
        orchestrator,
        lambda: RequiredMode.LLM,
        mode_switch=orchestrator,
        before_text=partial(prompting.observe, LoadedModel(orchestrator)),
    )

    async def reply() -> None:
        write(engine, lambda connection: JobQueue().enqueue(connection, JobKind.CHAT_REPLY))
        ran = await scheduler.run_once()
        assert ran is not None
        assert (ran.kind, ran.status) == (JobKind.CHAT_REPLY, JobStatus.COMPLETED)

    await reply()
    profiles.change(text_id="rocinante-12b-v1.1")
    assert values(launch_file)["MODEL_PROFILE"] == "rocinante-12b-v1.1"
    await reply()
    assert seen == ["mistral_v3_tekken", "mistral_v3_tekken"]

    profiles.request_reload()
    reloaded = await scheduler.run_once()
    assert reloaded is not None
    assert reloaded.kind is JobKind.MAINTENANCE
    await reply()
    assert seen == ["mistral_v3_tekken", "mistral_v3_tekken", "chatml"]
    assert profiles.loaded_template("fake-model") is None


@pytest.mark.anyio
async def test_a_profile_above_the_tier_or_with_a_missing_file_is_refused_before_any_mode_change(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    catalog = with_target_only(catalog)
    place(models, catalog, TARGET_ONLY, "rocinante-x-12b")
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    profiles.ensure_launch_file()
    before = launch_file.read_bytes()
    assert values(launch_file)["MODEL_PROFILE"] == "rocinante-x-12b"
    orchestrator = Orchestrator(launch_file)
    client = client_for(settings, engine, profiles)

    listed = {item["id"]: item for item in client.get(f"{API}/settings/models").json()["text"]}
    assert (listed[TARGET_ONLY]["state"], listed[TARGET_ONLY]["selectable"]) == ("verified", False)

    for profile_id, needle in (
        (TARGET_ONLY, "20 GiB"),
        ("rocinante-12b-v1.1", ".\\scripts\\lyrveil.cmd models -Model rocinante-12b-v1.1"),
        ("not-a-profile", "non esiste"),
    ):
        refused = client.patch(f"{API}/settings/models", json={"llm_profile_id": profile_id})
        assert (refused.status_code, refused.json()["code"]) == (409, "MODEL_PROFILE_UNAVAILABLE")
        assert needle in refused.json()["detail"]
    assert launch_file.read_bytes() == before
    assert read(engine, lambda connection: get_value(connection, LLM_PROFILE_ID)) is None
    assert client.patch(f"{API}/settings/models", json={"llm_profile_id": "../x"}).status_code == 422

    # A model file that went missing refuses Applica ora before a job exists.
    small = next(profile for profile in catalog.text if profile.id == "rocinante-x-12b")
    (models / "llm" / small.file).unlink()
    refused = client.post(f"{API}/settings/models/apply")
    assert (refused.status_code, refused.json()["code"]) == (409, "MODEL_PROFILE_UNAVAILABLE")
    assert depth(engine) == 0

    # A file that goes missing after the job was queued fails the job before the mode changes.
    place(models, catalog, "rocinante-x-12b")
    assert client.post(f"{API}/settings/models/apply").status_code == 202
    (models / "llm" / small.file).write_bytes(b"\0" * (small.bytes + 1))
    failed = await scheduler_for(engine, profiles, orchestrator).run_once()
    assert failed is not None
    assert (failed.status, failed.error_code) == (JobStatus.FAILED, MODEL_FILE_MISSING)
    assert orchestrator.requests == []
    assert launch_file.read_bytes() == before


def test_custom_registration_accepts_only_file_names_of_the_two_folders_with_the_two_extensions(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path, tmp_path: Path
) -> None:
    place(models, catalog, "rocinante-x-12b")
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    client = client_for(settings, engine, profiles)
    llm = models / "llm"
    (llm / CUSTOM_TEXT).write_bytes(b"text model")
    (models / "image" / "checkpoints" / CUSTOM_IMAGE).write_bytes(b"image model")
    for name in ("model.ckpt", "model.pt", "model.bin"):
        (llm / name).write_bytes(b"pickle")
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.gguf").write_bytes(b"outside the volume")
    os.symlink(outside / "secret.gguf", llm / "linked.gguf")
    os.symlink(llm / CUSTOM_TEXT, llm / "alias.gguf")
    (llm / "folder.gguf").mkdir()

    def register(
        kind: str, name: str, template: str | None = "mistral_v3_tekken", style: str | None = None
    ) -> tuple[int, str]:
        body = {"kind": kind, "file": name} | ({} if template is None else {"template": template})
        body |= {} if style is None else {"style": style}
        answer = client.post(f"{API}/settings/models/custom", json=body)
        return answer.status_code, answer.json().get("code", "")

    for name in (
        "../outside/secret.gguf",
        "..\\outside\\secret.gguf",
        "/models/llm/" + CUSTOM_TEXT,
        "llm/" + CUSTOM_TEXT,
        "model.ckpt",
        "model.pt",
        "model.bin",
        CUSTOM_IMAGE,
        "linked.gguf",
        "alias.gguf",
        "folder.gguf",
        "my model.gguf",
    ):
        assert register("text", name) == (422, "VALIDATION_ERROR"), name
    assert register("image", CUSTOM_TEXT, None, "anime") == (422, "VALIDATION_ERROR")
    assert register("image", "../../llm/" + CUSTOM_TEXT, None, "anime") == (422, "VALIDATION_ERROR")
    assert register("text", CUSTOM_TEXT, None) == (422, "VALIDATION_ERROR")
    assert register("image", CUSTOM_IMAGE, "gemma4", "anime") == (422, "VALIDATION_ERROR")
    # A checkpoint says what it draws, and a text model has no style.
    assert register("image", CUSTOM_IMAGE, None) == (422, "VALIDATION_ERROR")
    # Not a style at all: the schema refuses it, with the framework's own body, which has no code.
    assert register("image", CUSTOM_IMAGE, None, "foto") == (422, "")
    assert register("text", CUSTOM_TEXT, "chatml", "anime") == (422, "VALIDATION_ERROR")
    assert register("text", "absent.gguf") == (404, "NOT_FOUND")
    small = next(profile for profile in catalog.text if profile.id == "rocinante-x-12b")
    assert register("text", small.file) == (409, "CONFLICT")
    assert depth(engine) == 0

    # The listing offers only the two unregistered files that registration accepts.
    local = client.get(f"{API}/settings/models").json()["local_files"]
    assert local == [
        {"kind": "text", "file": CUSTOM_TEXT, "bytes": 10},
        {"kind": "image", "file": CUSTOM_IMAGE, "bytes": 11},
    ]

    # A model folder that is itself a link leads outside the volume, so its files are refused too.
    linked_root = tmp_path / "linked-models"
    linked_root.mkdir()
    os.symlink(outside, linked_root / "llm")
    with pytest.raises(ModelFileRefusedError):
        ModelFiles(linked_root).resolve("text", "secret.gguf")


@pytest.mark.anyio
async def test_the_hash_job_stores_the_custom_profile_which_can_then_be_selected_and_removed(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "rocinante-x-12b")
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    profiles.ensure_launch_file()
    client = client_for(settings, engine, profiles)
    text_bytes, image_bytes = b"custom text model" * 100, b"custom checkpoint" * 50
    (models / "llm" / CUSTOM_TEXT).write_bytes(text_bytes)
    (models / "image" / "checkpoints" / CUSTOM_IMAGE).write_bytes(image_bytes)
    text_id = "custom-" + hashlib.sha256(text_bytes).hexdigest()[:12]
    image_id = "custom-" + hashlib.sha256(image_bytes).hexdigest()[:12]

    text_body = {"kind": "text", "file": CUSTOM_TEXT, "template": "chatml"}
    first = client.post(f"{API}/settings/models/custom", json=text_body)
    assert first.status_code == 202, first.text
    assert client.post(f"{API}/settings/models/custom", json=text_body).json()["id"] == first.json()["id"]
    scheduler = scheduler_for(engine, profiles, Orchestrator(launch_file))
    hashed_text = await scheduler.run_once()
    image_body = {"kind": "image", "file": CUSTOM_IMAGE, "style": "realistic"}
    image = client.post(f"{API}/settings/models/custom", json=image_body)
    assert image.status_code == 202, image.text
    hashed_image = await scheduler.run_once()

    for job, profile_id, kind, content in (
        (hashed_text, text_id, "text", text_bytes),
        (hashed_image, image_id, "image", image_bytes),
    ):
        assert job is not None
        digest = hashlib.sha256(content).hexdigest()
        expected = {"profile_id": profile_id, "kind": kind, "bytes": len(content), "sha256": digest}
        assert (job.status, job.result) == (JobStatus.COMPLETED, expected)
    registered = read(engine, lambda connection: get_value(connection, MODELS_CUSTOM))
    assert isinstance(registered, list)
    keys = ("id", "kind", "file", "bytes", "template", "style")
    assert [tuple(item[key] for key in keys) for item in registered] == [
        (text_id, "text", CUSTOM_TEXT, len(text_bytes), "chatml", None),
        (image_id, "image", CUSTOM_IMAGE, len(image_bytes), None, "realistic"),
    ]

    listed = client.get(f"{API}/settings/models").json()
    assert listed["local_files"] == []
    custom = next(item for item in listed["text"] if item["id"] == text_id)
    assert (custom["custom"], custom["state"], custom["selectable"], custom["template"]) == (
        True,
        "verified",
        True,
        "chatml",
    )
    assert profiles.loaded_template(CUSTOM_TEXT.removesuffix(".gguf")) == "chatml"
    assert client.post(f"{API}/settings/models/custom", json=text_body).status_code == 409

    # The custom profile takes the launch values of the reduced-tier catalog profile of its family, levers off.
    assert client.patch(f"{API}/settings/models", json={"llm_profile_id": text_id}).status_code == 200
    family = next(profile for profile in catalog.text if profile.template == "chatml")
    launch = values(launch_file)
    assert (launch["MODEL_PROFILE"], launch["MODEL_FILE"], launch["CONTEXT_SIZE"], launch["LEVEL"]) == (
        text_id,
        CUSTOM_TEXT,
        str(family.context_size),
        "A",
    )
    assert (launch["USE_MMAP"], launch["SWA_PADDING"], launch["SMART_CACHE"]) == ("0", "0", "0")
    busy = client.delete(f"{API}/settings/models/custom/{text_id}")
    assert (busy.status_code, busy.json()["code"]) == (409, "CONFLICT")

    assert client.patch(f"{API}/settings/models", json={"llm_profile_id": "rocinante-x-12b"}).status_code == 200
    assert client.delete(f"{API}/settings/models/custom/{text_id}").status_code == 204
    assert client.delete(f"{API}/settings/models/custom/{text_id}").status_code == 404
    assert (models / "llm" / CUSTOM_TEXT).read_bytes() == text_bytes
    # A size change makes the remaining profile invalid until it is registered again.
    (models / "image" / "checkpoints" / CUSTOM_IMAGE).write_bytes(image_bytes + b"more")
    images = client.get(f"{API}/settings/models").json()["image"]
    assert next(item for item in images if item["id"] == image_id)["state"] == "size_mismatch"


@pytest.mark.anyio
async def test_the_hash_job_refuses_a_file_replaced_by_a_link_and_stores_nothing(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path, tmp_path: Path
) -> None:
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    client = client_for(settings, engine, profiles)
    path = models / "llm" / CUSTOM_TEXT
    path.write_bytes(b"first")
    body = {"kind": "text", "file": CUSTOM_TEXT, "template": "gemma4"}
    assert client.post(f"{API}/settings/models/custom", json=body).status_code == 202
    (tmp_path / "elsewhere.gguf").write_bytes(b"elsewhere")
    path.unlink()
    os.symlink(tmp_path / "elsewhere.gguf", path)

    failed = await scheduler_for(engine, profiles, Orchestrator(launch_file)).run_once()
    assert failed is not None
    assert (failed.status, failed.error_code) == (JobStatus.FAILED, MODEL_FILE_MISSING)
    assert read(engine, lambda connection: get_value(connection, MODELS_CUSTOM)) is None


@pytest.mark.anyio
@pytest.mark.parametrize(("tier", "smart_cache"), [("target", "2"), ("reduced", "0")])
async def test_a_gemma4_custom_profile_keeps_two_smart_cache_slots_on_the_target_tier_only(
    engine: Engine,
    settings: Settings,
    catalog: Catalog,
    models: Path,
    launch_file: Path,
    tier: Tier,
    smart_cache: str,
) -> None:
    # No catalog profile is of the gemma4 family (ADR 0045), so the custom profile takes the fallback (ADR 0067).
    place(models, catalog, "rocinante-x-12b")
    profiles = profiles_for(engine, catalog, models, launch_file, tier)
    profiles.ensure_launch_file()
    client = client_for(settings, engine, profiles)
    text_bytes = b"custom gemma model" * 100
    (models / "llm" / CUSTOM_TEXT).write_bytes(text_bytes)
    text_id = "custom-" + hashlib.sha256(text_bytes).hexdigest()[:12]
    body = {"kind": "text", "file": CUSTOM_TEXT, "template": "gemma4"}
    assert client.post(f"{API}/settings/models/custom", json=body).status_code == 202
    hashed = await scheduler_for(engine, profiles, Orchestrator(launch_file)).run_once()
    assert hashed is not None
    assert hashed.status == JobStatus.COMPLETED

    assert client.patch(f"{API}/settings/models", json={"llm_profile_id": text_id}).status_code == 200
    launch = values(launch_file)
    assert (launch["MODEL_PROFILE"], launch["CONTEXT_SIZE"], launch["BATCH_SIZE"], launch["KV_QUANT"]) == (
        text_id,
        "8192",
        "512",
        "f16",
    )
    assert (launch["USE_MMAP"], launch["SWA_PADDING"], launch["SMART_CACHE"]) == ("0", "0", smart_cache)


def chosen_images(engine: Engine) -> tuple[object, object]:
    """Returns the stored anime image profile and quality, None for a key with no row."""

    def work(connection: Connection) -> tuple[object, object]:
        return get_value(connection, IMAGES_PROFILE_ID), get_value(connection, IMAGES_QUALITY)

    return read(engine, work)


def chosen_realistic(engine: Engine) -> object:
    """Returns the stored realistic image profile, None when the key has no row."""
    return read(engine, lambda connection: get_value(connection, IMAGES_REALISTIC_PROFILE_ID))


def test_an_image_profile_and_a_quality_are_stored_with_nothing_to_reload(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    catalog = with_image_profiles(catalog, OTHER_IMAGE, OLDER_IMAGE)
    place(models, catalog, "rocinante-x-12b", "noobai-xl-1.1", OTHER_IMAGE)
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    profiles.ensure_launch_file()
    before = launch_file.read_bytes()
    client = client_for(settings, engine, profiles)
    url = f"{API}/settings/models"

    listed = client.get(url).json()
    assert (listed["active"]["image"], listed["image_quality"]) == ("noobai-xl-1.1", "alta")
    assert {item["id"]: item["selectable"] for item in listed["image"]} == {
        "noobai-xl-1.1": True,
        REALISTIC: False,
        ANIMA: False,
        MOSS: False,
        OTHER_IMAGE: True,
        OLDER_IMAGE: False,
    }

    changed = client.patch(url, json={"images_profile_id": OTHER_IMAGE, "images_quality": "rapida"})
    assert changed.status_code == 200, changed.text
    assert changed.json()["active"] == {
        "text": "rocinante-x-12b",
        "image": OTHER_IMAGE,
        "realistic_image": REALISTIC,
    }
    assert changed.json()["image_quality"] == "rapida"
    assert client.get(url).json() == changed.json()
    assert chosen_images(engine) == (OTHER_IMAGE, "rapida")
    # Nothing about the text model moved, and no job waits.
    assert launch_file.read_bytes() == before
    assert read(engine, lambda connection: get_value(connection, LLM_PROFILE_ID)) is None
    assert depth(engine) == 0

    chosen = next(profile for profile in catalog.image if profile.id == OTHER_IMAGE)
    drawn = profiles.image_settings()
    assert (drawn.profile_id, drawn.checkpoint_file, drawn.checkpoint_sha256, drawn.preset, drawn.quality) == (
        chosen.id,
        chosen.file,
        chosen.sha256,
        "illustrious",
        "rapida",
    )
    # One key alone leaves the other as it is.
    assert client.patch(url, json={"images_quality": "alta"}).status_code == 200
    assert chosen_images(engine) == (OTHER_IMAGE, "alta")


def test_each_style_has_its_own_image_profile(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "rocinante-x-12b", "noobai-xl-1.1", REALISTIC)
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    client = client_for(settings, engine, profiles)
    url = f"{API}/settings/models"

    listed = client.get(url).json()
    assert {item["id"]: item["style"] for item in listed["image"]} == {
        "noobai-xl-1.1": "anime",
        REALISTIC: "realistic",
        ANIMA: "anime",
        MOSS: "realistic",
    }
    changed = client.patch(url, json={"images_realistic_profile_id": REALISTIC})
    assert changed.status_code == 200, changed.text
    assert (chosen_realistic(engine), chosen_images(engine)) == (REALISTIC, (None, None))

    anime, realistic = profiles.image_settings(), profiles.image_settings(None, "realistic")
    assert (anime.profile_id, anime.preset, anime.render_style) == ("noobai-xl-1.1", "noobai", "anime")
    assert (realistic.profile_id, realistic.preset, realistic.render_style) == (REALISTIC, "photo", "realistic")
    # A profile named for a picture counts only in its own style.
    assert profiles.image_settings(REALISTIC, "anime").profile_id == "noobai-xl-1.1"
    assert profiles.image_settings("noobai-xl-1.1", "realistic").profile_id == REALISTIC

    # Neither setting takes a profile of the other style, and the good half of the request is not kept.
    for body, needle in (
        ({"images_profile_id": REALISTIC, "images_quality": "rapida"}, "nello stile realistico"),
        ({"images_realistic_profile_id": "noobai-xl-1.1", "images_quality": "rapida"}, "nello stile anime"),
    ):
        refused = client.patch(url, json=body)
        assert (refused.status_code, refused.json()["code"]) == (409, "MODEL_PROFILE_UNAVAILABLE")
        assert needle in refused.json()["detail"]
    assert (chosen_realistic(engine), chosen_images(engine)) == (REALISTIC, (None, None))


def test_a_missing_realistic_model_says_how_to_download_it(
    engine: Engine, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "rocinante-x-12b", "noobai-xl-1.1")
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")

    listed = {item["id"]: item for item in profiles.overview()["image"]}
    command = f".\\scripts\\lyrveil.cmd models -Model {REALISTIC}"
    assert (listed[REALISTIC]["state"], listed[REALISTIC]["download_command"]) == ("missing", command)
    with pytest.raises(ProfileUnavailableError) as raised:
        profiles.image_settings(None, "realistic")
    assert command in raised.value.detail
    assert profiles.image_settings().profile_id == "noobai-xl-1.1"


def test_a_refused_choice_changes_nothing_not_even_the_good_part_of_the_request(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    catalog = with_image_profiles(catalog, OTHER_IMAGE, OLDER_IMAGE)
    place(models, catalog, "rocinante-x-12b", "rocinante-12b-v1.1", "noobai-xl-1.1")
    older = next(profile for profile in catalog.image if profile.id == OLDER_IMAGE)
    (older_file,) = stored_files(older)
    (models / older_file.path).write_bytes(b"\0" * (older_file.bytes + 1))
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    profiles.ensure_launch_file()
    before = launch_file.read_bytes()
    client = client_for(settings, engine, profiles)
    url = f"{API}/settings/models"

    for profile_id, needle in (
        (OTHER_IMAGE, f".\\scripts\\lyrveil.cmd models -Model {OTHER_IMAGE}"),
        (OLDER_IMAGE, "dimensione diversa"),
        ("not-a-profile", "non esiste"),
        # A text profile never draws.
        ("rocinante-12b-v1.1", "non esiste"),
    ):
        body = {"llm_profile_id": "rocinante-12b-v1.1", "images_profile_id": profile_id, "images_quality": "rapida"}
        refused = client.patch(url, json=body)
        assert (refused.status_code, refused.json()["code"]) == (409, "MODEL_PROFILE_UNAVAILABLE"), profile_id
        assert needle in refused.json()["detail"]
    late = client.patch(url, json={"llm_profile_id": "noobai-xl-1.1", "images_profile_id": "noobai-xl-1.1"})
    assert late.status_code == 409
    malformed: tuple[dict[str, object], ...] = (
        {},
        {"images_quality": None},
        {"images_quality": "ultra"},
        {"images_profile_id": "../x"},
        {"images_realistic_profile_id": "../x"},
        {"images_steps": 20},
    )
    for wrong in malformed:
        assert client.patch(url, json=wrong).status_code == 422, wrong

    assert launch_file.read_bytes() == before
    assert read(engine, lambda connection: get_value(connection, LLM_PROFILE_ID)) is None
    assert chosen_images(engine) == (None, None)


def test_an_image_profile_with_several_files_is_ready_and_chosen_with_all_of_them(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "noobai-xl-1.1", ANIMA)
    profiles = profiles_for(engine, catalog, models, launch_file, "target")
    client = client_for(settings, engine, profiles)
    url = f"{API}/settings/models"

    def entry() -> dict[str, Any]:
        found: dict[str, Any] = next(item for item in client.get(url).json()["image"] if item["id"] == ANIMA)
        return found

    listed = entry()
    size = sum(item.bytes for profile in catalog.image if profile.id == ANIMA for item in stored_files(profile))
    assert (listed["file"], listed["bytes"], listed["state"]) == (None, size, "verified")
    assert (listed["selectable"], listed["download_command"]) == (True, None)
    # Its files are in folders of their own, so none is offered as a file to register.
    assert client.get(url).json()["local_files"] == []

    chosen = client.patch(url, json={"images_profile_id": ANIMA})
    assert chosen.status_code == 200, chosen.text
    drawn = profiles.image_settings()
    assert (drawn.profile_id, drawn.preset, drawn.architecture) == (ANIMA, "anima", "anima")
    # The names the image runtime reads them by: the folder of the role holds one folder for each profile.
    for folder, name in (
        ("diffusion_models", drawn.checkpoint_file),
        ("text_encoders", drawn.text_encoder_file),
        ("vae", drawn.vae_file),
    ):
        assert name is not None
        assert (models / "image" / folder / name).is_file()

    encoder = models / "image" / "text_encoders" / str(drawn.text_encoder_file)
    encoder.write_bytes(b"\0")
    assert entry()["state"] == "size_mismatch"
    encoder.unlink()
    command = f".\\scripts\\lyrveil.cmd models -Model {ANIMA}"
    assert (entry()["state"], entry()["selectable"], entry()["download_command"]) == ("missing", False, command)
    # One file of three is missing: the active profile does not draw, and no other one takes its place.
    with pytest.raises(ProfileUnavailableError) as raised:
        profiles.image_settings()
    assert command in raised.value.detail


def test_a_picture_is_drawn_again_by_a_model_that_its_prompt_was_written_for(
    engine: Engine, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    """ADR 0108: the profile a picture names draws it while its files are there. Without them another one does when it
    has the same architecture, the active one first, and otherwise the refusal names the profile that is gone."""
    catalog = with_image_profiles(catalog, OTHER_IMAGE)
    place(models, catalog, "noobai-xl-1.1", OTHER_IMAGE, ANIMA)
    profiles = profiles_for(engine, catalog, models, launch_file, "target")
    assert profiles.image_settings(ANIMA).profile_id == ANIMA

    profiles.change(image_id=ANIMA)
    assert profiles.image_settings(OTHER_IMAGE).profile_id == OTHER_IMAGE
    # A profile that left the catalog was SDXL: the default draws in its place, not the active Anima.
    assert profiles.image_settings("illustrious-xl-v2.0").profile_id == "noobai-xl-1.1"
    profiles.change(image_id=OTHER_IMAGE)
    assert profiles.image_settings("illustrious-xl-v2.0").profile_id == OTHER_IMAGE

    # The realistic style has the same rule: a photograph in phrases is not one in sentences.
    place(models, catalog, REALISTIC, MOSS)
    profiles.change(realistic_image_id=MOSS)
    assert profiles.image_settings(REALISTIC, "realistic").profile_id == REALISTIC
    assert profiles.image_settings(MOSS, "realistic").preset == "moss"

    (models / "image" / "vae" / ANIMA / "qwen_image_vae.safetensors").unlink()
    with pytest.raises(ProfileUnavailableError) as raised:
        profiles.image_settings(ANIMA)
    assert f".\\scripts\\lyrveil.cmd models -Model {ANIMA}" in raised.value.detail
    assert profiles.image_settings().profile_id == OTHER_IMAGE


def test_a_catalog_file_reached_through_a_link_counts_as_missing(models: Path, tmp_path: Path) -> None:
    files = ModelFiles(models)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "vae.safetensors").write_bytes(b"x")
    (models / "image" / "vae").mkdir()
    os.symlink(outside, models / "image" / "vae" / "split")
    assert files.stored_size("image/vae/split/vae.safetensors") is None
    os.symlink(outside / "vae.safetensors", models / "llm" / "model.gguf")
    assert files.stored_size("llm/model.gguf") is None
    assert files.stored_size("image/vae") is None


@pytest.mark.anyio
async def test_a_custom_checkpoint_draws_with_its_own_hash_and_stays_registered_while_active(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "rocinante-x-12b", "noobai-xl-1.1")
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    client = client_for(settings, engine, profiles)
    url = f"{API}/settings/models"
    content = b"custom checkpoint" * 50
    path = models / "image" / "checkpoints" / CUSTOM_IMAGE
    path.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    image_id = "custom-" + digest[:12]
    registration = {"kind": "image", "file": CUSTOM_IMAGE, "style": "anime"}
    assert client.post(f"{url}/custom", json=registration).status_code == 202
    hashed = await scheduler_for(engine, profiles, Orchestrator(launch_file)).run_once()
    assert hashed is not None
    assert hashed.status == JobStatus.COMPLETED

    chosen = client.patch(url, json={"images_profile_id": image_id})
    assert chosen.status_code == 200, chosen.text
    drawn = profiles.image_settings()
    assert (drawn.profile_id, drawn.checkpoint_file, drawn.checkpoint_sha256, drawn.preset) == (
        image_id,
        CUSTOM_IMAGE,
        digest,
        "illustrious",
    )
    busy = client.delete(f"{url}/custom/{image_id}")
    assert (busy.status_code, busy.json()["code"]) == (409, "CONFLICT")

    # A file that changed no longer draws, and it is registered again only once another profile is in use.
    path.write_bytes(content + b"more")
    with pytest.raises(ProfileUnavailableError, match="registralo di nuovo"):
        profiles.image_settings()
    assert client.post(f"{url}/custom", json=registration).status_code == 409
    assert client.patch(url, json={"images_profile_id": "noobai-xl-1.1"}).status_code == 200
    assert client.delete(f"{url}/custom/{image_id}").status_code == 204
    # A job that asks for a profile that is gone gets the active one.
    assert profiles.image_settings(image_id).profile_id == "noobai-xl-1.1"


@pytest.mark.anyio
async def test_a_custom_realistic_checkpoint_draws_the_realistic_characters_only(
    engine: Engine, settings: Settings, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "rocinante-x-12b", "noobai-xl-1.1", REALISTIC)
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    client = client_for(settings, engine, profiles)
    url = f"{API}/settings/models"
    content = b"custom photographs" * 50
    (models / "image" / "checkpoints" / CUSTOM_IMAGE).write_bytes(content)
    image_id = "custom-" + hashlib.sha256(content).hexdigest()[:12]
    registration = {"kind": "image", "file": CUSTOM_IMAGE, "style": "realistic"}
    assert client.post(f"{url}/custom", json=registration).status_code == 202
    hashed = await scheduler_for(engine, profiles, Orchestrator(launch_file)).run_once()
    assert hashed is not None
    assert hashed.status == JobStatus.COMPLETED

    assert client.patch(url, json={"images_profile_id": image_id}).status_code == 409
    chosen = client.patch(url, json={"images_realistic_profile_id": image_id})
    assert chosen.status_code == 200, chosen.text
    assert chosen.json()["active"]["realistic_image"] == image_id
    listed = next(item for item in chosen.json()["image"] if item["id"] == image_id)
    assert (listed["style"], listed["custom"]) == ("realistic", True)
    drawn = profiles.image_settings(None, "realistic")
    assert (drawn.profile_id, drawn.checkpoint_file, drawn.preset) == (image_id, CUSTOM_IMAGE, "photo")
    # The sampler values are those of a photograph, not the anime ones (ADR 0105).
    assert (drawn.steps, drawn.sampler, drawn.refine_denoise) == (30, "dpmpp_2m_sde", 0.33)
    assert profiles.image_settings().profile_id == "noobai-xl-1.1"
    # It stays registered while it is in use, for either style.
    busy = client.delete(f"{url}/custom/{image_id}")
    assert (busy.status_code, busy.json()["code"]) == (409, "CONFLICT")
    assert client.patch(url, json={"images_realistic_profile_id": REALISTIC}).status_code == 200
    assert client.delete(f"{url}/custom/{image_id}").status_code == 204


@pytest.mark.anyio
async def test_a_checkpoint_registered_before_the_styles_is_anime(
    engine: Engine, catalog: Catalog, models: Path, launch_file: Path
) -> None:
    place(models, catalog, "noobai-xl-1.1")
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")
    folder = models / "image" / "checkpoints"
    contents = {name: name.encode() * 50 for name in ("stored.safetensors", "queued.safetensors")}
    for name, content in contents.items():
        (folder / name).write_bytes(content)
    ids = {name: "custom-" + hashlib.sha256(content).hexdigest()[:12] for name, content in contents.items()}
    digest = hashlib.sha256(contents["stored.safetensors"]).hexdigest()

    def earlier(connection: Connection) -> None:
        """What a version before ADR 0104 leaves: an active registration, and a hash job, neither with a style."""
        now = "2026-12-24T10:00:00.000Z"
        stored = {
            "id": ids["stored.safetensors"],
            "kind": "image",
            "file": "stored.safetensors",
            "bytes": len(contents["stored.safetensors"]),
            "sha256": digest,
            "template": None,
            "registered_at": now,
        }
        set_value(connection, MODELS_CUSTOM, [stored], now)
        set_value(connection, IMAGES_PROFILE_ID, ids["stored.safetensors"], now)
        payload = {"operation": CUSTOM_HASH, "kind": "image", "file": "queued.safetensors", "template": None}
        JobQueue().enqueue(connection, JobKind.MAINTENANCE, payload)

    write(engine, earlier)
    hashed = await scheduler_for(engine, profiles, Orchestrator(launch_file)).run_once()
    assert hashed is not None
    assert hashed.status == JobStatus.COMPLETED

    drawn = profiles.image_settings()
    assert (drawn.profile_id, drawn.checkpoint_sha256, drawn.preset) == (
        ids["stored.safetensors"],
        digest,
        "illustrious",
    )
    styles = {item["id"]: item["style"] for item in profiles.overview()["image"] if item["custom"]}
    assert styles == dict.fromkeys(ids.values(), "anime")


# The last text is a profile that left the catalog (ADR 0104).
@pytest.mark.parametrize(
    "value", ["custom-000000000000", "rocinante-x-12b", 7, ["noobai-xl-1.1"], "illustrious-xl-v2.0"]
)
def test_a_stored_image_choice_that_names_nothing_reads_as_the_default(
    engine: Engine, catalog: Catalog, models: Path, launch_file: Path, value: object
) -> None:
    place(models, catalog, "noobai-xl-1.1")
    profiles = profiles_for(engine, catalog, models, launch_file, "reduced")

    def damage(connection: Connection) -> None:
        set_value(connection, IMAGES_PROFILE_ID, value, "2026-12-24T10:00:00.000Z")
        set_value(connection, IMAGES_QUALITY, value, "2026-12-24T10:00:00.000Z")

    write(engine, damage)

    drawn = profiles.image_settings()
    assert (drawn.profile_id, drawn.quality) == ("noobai-xl-1.1", "alta")
    listed = profiles.overview()
    assert (listed["active"]["image"], listed["image_quality"]) == ("noobai-xl-1.1", "alta")


def test_the_tier_follows_the_memory_docker_sees(tmp_path: Path) -> None:
    meminfo = tmp_path / "meminfo"
    meminfo.write_text("MemTotal:       24608388 kB\nMemFree:        1000 kB\n", encoding="ascii")
    assert machine_tier(meminfo) == "target"
    meminfo.write_text("MemTotal:       16000000 kB\n", encoding="ascii")
    assert machine_tier(meminfo) == "reduced"
    assert machine_tier(tmp_path / "missing") == "reduced"
