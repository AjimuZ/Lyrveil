"""T-MOD-09, the backend side: the download of catalog models from the app (ADR 0107), through the routes on a migrated
database, over a models folder and a request folder in a temporary folder.

A fake plays the control API and the container behind it: it only says whether it runs, and the test writes the
progress file in its place. The two files have their own tests in tests/unit/test_download_files.py, the tool in
tests/unit/test_models_tool.py, the orchestrator's part in orchestrator/tests, and the real container in
tests/docker/Models.Tests.ps1.
"""

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from integration.test_model_profiles import TARGET_ONLY, models_folder, place, small_catalog, with_target_only
from lyrveil.catalog import Catalog, Tier, stored_files
from lyrveil.jobs.scheduler import read
from lyrveil.main import create_app
from lyrveil.model_files import ModelFiles
from lyrveil.orchestration.client import DownloaderMissingError, DownloaderState, OrchestratorUnavailableError
from lyrveil.orchestration.download_files import PROGRESS_FILE, REQUEST_FILE
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.persistence.settings import MODELS_ACCEPTED_LICENSES, get_value
from lyrveil.services import model_downloads
from lyrveil.services.model_downloads import SPACE_RESERVE_BYTES, ModelDownloads, ModelDownloadWatcher
from lyrveil.settings import Settings

URL = "/api/v1/settings/models/download"
GIGABYTE = 1024**3
UNAVAILABLE = OrchestratorUnavailableError("the control API did not answer")
MISSING = DownloaderMissingError("there is no download container")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@dataclass
class Ticks:
    """The time of a test, in seconds that only the test lets pass."""

    seconds: float = 100.0

    def __call__(self) -> float:
        return self.seconds


@dataclass
class FakeContainer:
    """The control API and the download container. `failures` holds what a call raises, by its name, and `last_word`
    is run by a stop, as the real container may finish while it is being stopped."""

    models: Path
    folder: Path
    running: bool = False
    exit_code: int | None = None
    calls: list[str] = field(default_factory=list)
    failures: dict[str, Exception] = field(default_factory=dict)
    last_word: Callable[[], None] | None = None

    def _called(self, name: str) -> None:
        self.calls.append(name)
        if name in self.failures:
            raise self.failures[name]

    def downloader(self) -> DownloaderState:
        self._called("status")
        return DownloaderState(self.running, None if self.running else self.exit_code)

    def start_downloader(self) -> None:
        self._called("start")
        self.running = True

    def stop_downloader(self) -> None:
        self._called("stop")
        if self.running and self.last_word is not None:
            self.last_word()
        if self.running:
            self.end(143)

    def recover(self) -> bool:
        self._called("recover")
        return True

    def end(self, exit_code: int) -> None:
        self.running, self.exit_code = False, exit_code

    def request(self) -> dict[str, Any]:
        document: dict[str, Any] = json.loads((self.folder / REQUEST_FILE).read_text(encoding="utf-8"))
        return document

    def tell(self, state: str, *profiles: tuple[str, int], error: str | None = None, **more: Any) -> None:
        """Writes the progress of the present request, with the state and the bytes of each profile in its order."""
        request = self.request()
        document = {
            "schema_version": 1,
            "request_id": request["request_id"],
            "state": state,
            "error": error,
            "profiles": [
                {"id": profile_id, "state": told, "done_bytes": done, "total_bytes": 0}
                for profile_id, (told, done) in zip(request["profiles"], profiles, strict=False)
            ],
        } | more
        (self.models / PROGRESS_FILE).write_text(json.dumps(document), encoding="utf-8")


@dataclass
class App:
    """The application with its downloads on fakes. `text` and `image` are the default profiles of the machine."""

    client: TestClient
    downloads: ModelDownloads
    container: FakeContainer
    ticks: Ticks
    catalog: Catalog
    models: Path
    again: Callable[[], ModelDownloads]

    @property
    def text(self) -> str:
        return self.catalog.default_text("target").id

    @property
    def image(self) -> str:
        return self.catalog.default_image("target").id

    def size(self, profile_id: str) -> int:
        return sum(
            item.bytes
            for profile in self.catalog.profiles
            if profile.id == profile_id
            for item in stored_files(profile)
        )

    def start(self, *profile_ids: str) -> dict[str, Any]:
        answer = self.client.post(URL, json={"profiles": list(profile_ids), "accept_licenses": True})
        assert answer.status_code == 202, answer.text
        return self.open()

    def open(self) -> dict[str, Any]:
        """Returns the open download as the route tells it, or an empty document when there is none."""
        download: dict[str, Any] = self.client.get(URL).json()["download"] or {}
        return download

    def look(self, seconds: float = 0.0) -> dict[str, Any]:
        """Lets the time pass, looks as the watcher does, and returns what it then tells the screens."""
        self.ticks.seconds += seconds
        return self.downloads.look() or {}

    def entry(self, profile_id: str) -> dict[str, Any]:
        profiles: list[dict[str, Any]] = self.client.get(URL).json()["profiles"]
        return next(item for item in profiles if item["id"] == profile_id)

    def refused(self, method: str, path: str = "", **arguments: Any) -> tuple[int, str]:
        answer = self.client.request(method, URL + path, **arguments)
        assert answer.json()["detail"]
        return answer.status_code, answer.json()["code"]


def make_app(
    tmp_path: Path, settings: Settings, engine: Engine, catalog: Catalog, tier: Tier = "target", loaded: str = ""
) -> App:
    """Builds an App whose text runtime was started for the profile `loaded`."""
    upgrade_to_head(engine)
    models, folder, ticks = models_folder(tmp_path), tmp_path / "data" / "downloads", Ticks()
    container = FakeContainer(models, folder)

    def build() -> ModelDownloads:
        return ModelDownloads(
            engine,
            catalog,
            tier,
            models,
            container,
            folder,
            launch_settings=lambda: {"MODEL_PROFILE": loaded} if loaded else None,
            needed=lambda _connection: {catalog.default_text(tier).id, catalog.default_image(tier).id, "custom-0123"},
            clock=lambda: datetime(2026, 12, 24, 10, 0, tzinfo=UTC),
            timer=ticks,
        )

    downloads = build()
    client = TestClient(create_app(settings, engine, model_downloads=downloads), base_url="http://localhost:4200")
    return App(client, downloads, container, ticks, catalog, models, build)


@pytest.fixture
def app(tmp_path: Path, settings: Settings, engine: Engine, monkeypatch: pytest.MonkeyPatch) -> App:
    monkeypatch.setattr(ModelFiles, "free_bytes", lambda _self: 100 * GIGABYTE)
    return make_app(tmp_path, settings, engine, small_catalog())


def test_the_overview_lists_every_catalog_profile_with_what_is_there(app: App) -> None:
    place(app.models, app.catalog, app.text)
    path = next(stored_files(profile)[0].path for profile in app.catalog.image if profile.id == app.image)
    (app.models / f"{path}.part").parent.mkdir(parents=True, exist_ok=True)
    (app.models / f"{path}.part").write_bytes(b"\0" * 40)
    answer = app.client.get(URL).json()
    assert sorted(answer) == ["available_bytes", "download", "profiles"]
    assert answer["download"] is None
    # The chats are on the same disk, so a download does not use the last gigabyte.
    assert answer["available_bytes"] == 100 * GIGABYTE - SPACE_RESERVE_BYTES
    assert [item["id"] for item in answer["profiles"]] == [profile.id for profile in app.catalog.profiles]
    text, image = app.entry(app.text), app.entry(app.image)
    assert (text["kind"], text["state"], text["present_bytes"]) == ("text", "verified", text["bytes"])
    assert (image["kind"], image["state"], image["present_bytes"], image["bytes"]) == (
        "image",
        "missing",
        40,
        app.size(app.image),
    )
    assert (text["default"], image["default"], image["runs_here"], image["license_accepted_on"]) == (
        True,
        True,
        True,
        None,
    )
    # One text model, and one image model of each style.
    defaults = [app.text, app.image, app.catalog.default_image("target", "realistic").id]
    assert sorted(item["id"] for item in answer["profiles"] if item["default"]) == sorted(defaults)
    speech = [item for item in answer["profiles"] if item["kind"] == "speech"]
    assert [(item["default"], item["runs_here"]) for item in speech] == [(False, True)] * len(app.catalog.speech)
    # Only a speech model says what it is for: the page explains the two apart.
    assert [item["task"] for item in speech] == [profile.task for profile in app.catalog.speech]
    # The model that reads pictures is optional too, and has no task (T-MOD-11).
    (reader,) = (item for item in answer["profiles"] if item["kind"] == "vision")
    assert (reader["id"], reader["task"], reader["state"]) == ("wd-swinv2-tagger-v3", None, "missing")
    assert (reader["default"], reader["runs_here"], reader["needed"]) == (False, True, False)
    assert (text["task"], image["task"]) == (None, None)
    # What a new chat uses, present or not. A chosen custom file is not of the catalog, so nothing stands for it.
    assert [item["id"] for item in answer["profiles"] if item["needed"]] == [app.text, app.image]
    assert app.container.calls == []


def test_only_a_catalog_profile_that_is_not_there_and_whose_license_is_accepted_starts(
    tmp_path: Path, settings: Settings, engine: Engine
) -> None:
    app = make_app(tmp_path, settings, engine, with_target_only(small_catalog()), tier="reduced")
    ready = app.catalog.default_text("reduced").id
    place(app.models, app.catalog, ready)
    missing = app.catalog.default_image("reduced").id

    def refused(**body: Any) -> tuple[int, str]:
        return app.refused("POST", json=body)

    assert refused(profiles=["no-such-model"], accept_licenses=True) == (404, "NOT_FOUND")
    assert refused(profiles=[missing, "no-such-model"], accept_licenses=True) == (404, "NOT_FOUND")
    assert refused(profiles=[missing]) == (422, "LICENSE_NOT_ACCEPTED")
    assert refused(profiles=[missing], accept_licenses=False) == (422, "LICENSE_NOT_ACCEPTED")
    assert refused(profiles=[TARGET_ONLY], accept_licenses=True) == (409, "MODEL_PROFILE_UNAVAILABLE")
    assert refused(profiles=[ready], accept_licenses=True) == (409, "CONFLICT")
    # The body has room for identifiers alone: no address, no path, no size.
    for body in (
        {"profiles": [], "accept_licenses": True},
        {"profiles": [missing] * 17, "accept_licenses": True},
        {"profiles": ["../../etc/passwd"], "accept_licenses": True},
        {"profiles": ["https://models.example/x.gguf"], "accept_licenses": True},
        {"profiles": [missing], "accept_licenses": True, "url": "https://models.example/x.gguf"},
    ):
        assert app.client.post(URL, json=body).status_code == 422
    assert app.container.calls == []
    assert not (app.container.folder / REQUEST_FILE).exists()
    assert read(engine, lambda connection: get_value(connection, MODELS_ACCEPTED_LICENSES)) is None


def test_the_vision_model_is_downloaded_like_any_other_also_on_a_small_machine(
    tmp_path: Path, settings: Settings, engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """T-MOD-11: its request names the identifier alone, its license is recorded, and once its file is there the
    download is over."""
    monkeypatch.setattr(ModelFiles, "free_bytes", lambda _self: 100 * GIGABYTE)
    app = make_app(tmp_path, settings, engine, small_catalog(), tier="reduced")
    (profile,) = app.catalog.vision
    refusal = app.refused("POST", json={"profiles": [profile.id], "accept_licenses": False})
    assert refusal == (422, "LICENSE_NOT_ACCEPTED")
    download = app.start(profile.id)
    assert [(item["id"], item["total_bytes"]) for item in download["profiles"]] == [
        (profile.id, profile.files[0].bytes)
    ]
    assert app.container.request()["profiles"] == [profile.id]
    assert app.entry(profile.id)["license_accepted_on"] == "2026-12-24"
    place(app.models, app.catalog, profile.id)
    app.container.tell("completed", ("ready", profile.files[0].bytes))
    assert app.look(1)["state"] == "completed"
    assert app.entry(profile.id)["state"] == "verified"


def test_a_start_asks_for_what_is_missing_and_records_the_license(app: App, engine: Engine) -> None:
    place(app.models, app.catalog, app.text)
    download = app.start(app.image, app.text, app.image)
    assert (download["state"], download["error"]) == ("starting", None)
    assert [(item["id"], item["state"], item["done_bytes"]) for item in download["profiles"]] == [
        (app.image, "waiting", 0)
    ]
    request = app.container.request()
    assert request == {
        "schema_version": 1,
        "request_id": request["request_id"],
        "action": "download",
        "profiles": [app.image],
        "paused": False,
    }
    # A container that still runs would not read the new request, so it is stopped first.
    assert app.container.calls == ["stop", "start"]
    profile = next(profile for profile in app.catalog.image if profile.id == app.image)
    assert read(engine, lambda connection: get_value(connection, MODELS_ACCEPTED_LICENSES)) == [
        {
            "profile_id": app.image,
            "license": profile.license,
            "license_url": profile.license_url,
            "accepted_on": "2026-12-24",
        }
    ]
    assert app.entry(app.image)["license_accepted_on"] == "2026-12-24"
    assert app.entry(app.text)["license_accepted_on"] is None


def test_the_progress_the_speed_and_the_time_left_follow_the_container(app: App) -> None:
    app.start(app.image, app.text)
    total = app.size(app.image) + app.size(app.text)
    app.container.tell("running", ("downloading", 100), ("waiting", 0))
    first = app.look(1)
    assert (first["state"], first["done_bytes"], first["total_bytes"]) == ("downloading", 100, total)
    assert (first["bytes_per_second"], first["seconds_left"]) == (None, None)
    app.container.tell("running", ("downloading", 200), ("waiting", 0))
    app.look(2)
    app.container.tell("running", ("downloading", 300), ("waiting", 0))
    third = app.look(2)
    assert (third["bytes_per_second"], third["seconds_left"]) == (50, (total - 300) // 50)
    assert app.open() == third
    # A container that writes is a container that runs: nobody asked.
    assert "status" not in app.container.calls
    # The connection hangs. The container still runs, so the download is not interrupted, but it has no speed.
    stalled = app.look(12)
    assert app.container.calls[-1] == "status"
    assert (stalled["state"], stalled["bytes_per_second"], stalled["seconds_left"]) == ("downloading", None, None)
    # The end of a file is no speed either, and more bytes than the file has are not shown.
    app.container.tell("running", ("ready", 10**12), ("checking", 0))
    checked = app.look(1)
    assert (checked["state"], checked["done_bytes"], checked["bytes_per_second"]) == (
        "checking",
        app.size(app.image),
        None,
    )


def test_a_second_download_waits_for_the_first(app: App) -> None:
    app.start(app.image)
    body = {"profiles": [app.text], "accept_licenses": True}
    assert app.refused("POST", json=body) == (409, "DOWNLOAD_OPEN")
    assert app.client.post(f"{URL}/pause").status_code == 202
    assert app.refused("POST", json=body) == (409, "DOWNLOAD_OPEN")
    assert app.container.request()["profiles"] == [app.image]


def test_a_pause_keeps_what_arrived_and_a_resume_goes_on(app: App) -> None:
    app.start(app.image)
    app.container.tell("running", ("downloading", 300))
    app.look(1)
    first = app.container.request()["request_id"]
    # Going on with a download that is at work changes nothing.
    assert app.client.post(f"{URL}/resume").json()["download"]["state"] == "downloading"
    assert app.container.calls == ["stop", "start"]

    paused = app.client.post(f"{URL}/pause").json()["download"]
    assert (paused["state"], paused["done_bytes"], paused["bytes_per_second"]) == ("paused", 300, None)
    assert (app.container.running, app.downloads.settled) == (False, True)
    assert (app.container.request()["paused"], app.container.request()["request_id"]) == (True, first)
    app.client.post(f"{URL}/pause")
    assert app.container.calls == ["stop", "start", "stop"]

    assert app.client.post(f"{URL}/resume").json()["download"]["state"] == "starting"
    assert app.container.calls == ["stop", "start", "stop", "stop", "start"]
    request = app.container.request()
    assert (request["paused"], request["profiles"], request["action"]) == (False, [app.image], "download")
    # A new identifier, so the last word of the first start is not taken for one of this start.
    assert request["request_id"] != first
    assert not app.downloads.settled


def test_a_download_that_ends_while_it_is_paused_is_complete(app: App) -> None:
    app.start(app.image)
    size = app.size(app.image)
    app.container.last_word = lambda: app.container.tell("completed", ("ready", size))
    assert app.client.post(f"{URL}/pause").json()["download"] is None
    assert not (app.container.folder / REQUEST_FILE).exists()
    assert app.look()["state"] == "completed"


def test_a_container_that_stops_alone_interrupts_the_download_until_the_user_goes_on(app: App) -> None:
    app.start(app.image)
    app.container.tell("running", ("downloading", 300))
    app.look(1)
    app.container.end(255)
    # The last word is recent, so the end is noticed a few seconds later.
    assert app.look(1)["state"] == "downloading"
    interrupted = app.look(3)
    assert (interrupted["state"], interrupted["done_bytes"], interrupted["error"]) == ("interrupted", 300, None)
    assert app.downloads.settled
    assert "start" not in app.container.calls[2:]
    assert app.client.post(f"{URL}/resume").json()["download"]["state"] == "starting"
    assert app.container.running


@pytest.mark.parametrize(
    ("running", "paused", "state"),
    [(True, False, "downloading"), (False, False, "interrupted"), (False, True, "paused")],
)
def test_a_restart_of_the_backend_finds_the_download_as_it_is(
    app: App, running: bool, paused: bool, state: str
) -> None:
    app.start(app.image)
    app.container.tell("running", ("downloading", 300))
    if paused:
        app.client.post(f"{URL}/pause")
    app.container.running = running
    calls = list(app.container.calls)
    found = app.again()
    # Until somebody asked, nobody knows whether the container runs.
    assert found.view is not None
    assert found.view["state"] == ("paused" if paused else "starting")
    looked = found.look()
    assert looked is not None
    assert (looked["state"], looked["done_bytes"]) == (state, 300)
    # A download never starts by itself.
    assert app.container.calls == calls + ([] if paused else ["status"])


def test_a_restart_finds_a_download_that_ended_meanwhile(app: App) -> None:
    app.start(app.image)
    app.container.tell("completed", ("ready", app.size(app.image)))
    app.container.end(0)
    found = app.again()
    looked = found.look()
    assert looked is not None
    assert looked["state"] == "completed"
    assert found.overview()["download"] is None
    assert app.again().view is None


def test_a_stored_request_forgets_a_profile_that_left_the_catalog(app: App) -> None:
    app.start(app.image)
    path = app.container.folder / REQUEST_FILE
    request = app.container.request()
    path.write_text(json.dumps(request | {"profiles": ["gone-model", app.image]}), encoding="utf-8")
    view = app.again().view
    assert view is not None
    assert [item["id"] for item in view["profiles"]] == [app.image]
    path.write_text(json.dumps(request | {"profiles": ["gone-model"]}), encoding="utf-8")
    assert app.again().view is None


@pytest.mark.parametrize("code", sorted(model_downloads._DETAILS))
def test_a_failure_says_why_in_italian_and_can_be_tried_again(app: App, code: str) -> None:
    app.start(app.image)
    # The tool never began for an unknown identifier or a volume that is busy, so it names no profile.
    began = () if code in ("UNKNOWN_PROFILE", "BUSY") else (("failed", 120),)
    app.container.tell("failed", *began, error=code)
    app.container.end(1)
    failed = app.look(1)
    assert (failed["state"], failed["done_bytes"]) == ("failed", 120 if began else 0)
    assert failed["error"] == {"code": code, "detail": model_downloads._DETAILS[code]}  # type: ignore[index]
    assert app.downloads.settled
    # Pausing what does not run changes nothing, and going on starts it again.
    assert app.client.post(f"{URL}/pause").json()["download"]["state"] == "failed"
    assert app.client.post(f"{URL}/resume").json()["download"]["error"] is None
    assert app.container.running


def test_a_full_disk_says_how_much_is_missing(app: App) -> None:
    app.start(app.image)
    app.container.tell(
        "failed", ("waiting", 0), error="NO_SPACE", required_bytes=6 * GIGABYTE, free_bytes=GIGABYTE * 3 // 2
    )
    assert app.look()["error"]["detail"] == (
        "Servono ancora 6,0 GB, ma nel disco di Docker sono liberi 1,5 GB. Libera spazio e riprova."
    )


@pytest.mark.parametrize(
    ("exit_code", "code"), [(1, "DOWNLOAD_FAILED"), (2, "NO_SPACE"), (4, "WRONG_FILE"), (137, None), (143, None)]
)
def test_the_exit_status_speaks_for_a_container_that_could_not(app: App, exit_code: int, code: str | None) -> None:
    app.start(app.image)
    app.container.end(exit_code)
    ended = app.look(3)
    if code is None:
        assert (ended["state"], ended["error"]) == ("interrupted", None)
    else:
        assert (ended["state"], ended["error"]["code"]) == ("failed", code)


@pytest.mark.parametrize("same", [True, False])
def test_a_finished_download_closes_and_wakes_the_text_runtime_that_waited_for_it(
    tmp_path: Path, settings: Settings, engine: Engine, same: bool
) -> None:
    catalog = small_catalog()
    text, image = catalog.default_text("target").id, catalog.default_image("target").id
    app = make_app(tmp_path, settings, engine, catalog, loaded=text)
    chosen = text if same else image
    app.start(chosen)
    place(app.models, app.catalog, chosen)
    app.container.tell("completed", ("ready", app.size(chosen)))
    app.container.failures["recover"] = UNAVAILABLE
    completed = app.look(1)
    assert (completed["state"], completed["done_bytes"]) == ("completed", app.size(chosen))
    assert app.container.calls == ["stop", "start", *(["recover"] if same else [])]
    assert app.open() == {}
    assert app.entry(chosen)["state"] == "verified"
    assert not (app.container.folder / REQUEST_FILE).exists()
    # The end is told once more only when something else happens, and the next download can start.
    assert app.look() == completed
    assert app.start(image if same else text)["state"] == "starting"


@pytest.mark.parametrize("end", ["discarded", "failed", "gone"])
def test_a_cancel_has_the_container_delete_what_is_left_and_always_ends(app: App, end: str) -> None:
    app.start(app.image)
    app.container.tell("running", ("downloading", 300))
    app.look(1)
    first = app.container.request()["request_id"]
    assert app.client.delete(URL).json()["download"]["state"] == "cancelling"
    request = app.container.request()
    assert (request["action"], request["profiles"]) == ("discard", [app.image])
    assert request["request_id"] != first
    # While it is cancelled there is nothing to pause or to go on with, and a second cancel is the same one.
    assert app.refused("POST", "/pause") == (409, "CONFLICT")
    assert app.refused("POST", "/resume") == (409, "CONFLICT")
    calls = list(app.container.calls)
    assert app.client.delete(URL).status_code == 202
    assert app.container.calls == calls
    if end == "gone":
        app.container.end(137)
    else:
        app.container.tell(end, error="BUSY" if end == "failed" else None)
    assert app.look(3)["state"] == "cancelled"
    assert app.open() == {}
    assert not (app.container.folder / REQUEST_FILE).exists()


@pytest.mark.parametrize(("method", "path"), [("POST", "/pause"), ("POST", "/resume"), ("DELETE", "")])
def test_there_is_nothing_to_command_without_a_download(app: App, method: str, path: str) -> None:
    assert app.refused(method, path) == (409, "CONFLICT")
    assert app.container.calls == []


@pytest.mark.parametrize("call", ["stop", "start"])
def test_an_installation_without_the_container_is_told_to_run_setup(app: App, call: str) -> None:
    app.container.failures[call] = MISSING
    answer = app.client.post(URL, json={"profiles": [app.image], "accept_licenses": True})
    assert (answer.status_code, answer.json()["code"]) == (409, "DOWNLOADER_MISSING")
    assert "setup.cmd" in answer.json()["detail"]
    assert app.open() == {}
    assert not (app.container.folder / REQUEST_FILE).exists()

    # The container is lost later: a resume leaves the download paused, and a cancel still closes it.
    app.container.failures.clear()
    app.start(app.image)
    app.client.post(f"{URL}/pause")
    before = app.container.request()
    app.container.failures[call] = MISSING
    assert app.refused("POST", "/resume") == (409, "DOWNLOADER_MISSING")
    assert (app.open()["state"], app.container.request()) == ("paused", before)
    assert app.client.delete(URL).json()["download"] is None
    assert not (app.container.folder / REQUEST_FILE).exists()


def test_an_orchestrator_that_does_not_answer_leaves_a_state_the_user_can_leave(app: App) -> None:
    body = {"profiles": [app.image], "accept_licenses": True}
    app.container.failures["stop"] = UNAVAILABLE
    assert app.refused("POST", json=body) == (503, "ORCHESTRATOR_UNAVAILABLE")
    assert app.open() == {}
    # The start got no answer, so nobody knows whether Docker did it: the download is open and the next look asks. The
    # container did not start, so its exit status is that of an earlier download and says nothing about this one.
    app.container.exit_code = 4
    app.container.failures = {"start": UNAVAILABLE, "status": UNAVAILABLE}
    assert app.refused("POST", json=body) == (503, "ORCHESTRATOR_UNAVAILABLE")
    assert app.look()["state"] == "starting"
    app.container.failures.clear()
    interrupted = app.look(3)
    assert (interrupted["state"], interrupted["error"]) == ("interrupted", None)
    assert app.client.post(f"{URL}/resume").json()["download"]["state"] == "starting"
    # A pause that could not stop the container is no pause.
    app.container.failures["stop"] = UNAVAILABLE
    assert app.refused("POST", "/pause") == (503, "ORCHESTRATOR_UNAVAILABLE")
    assert app.container.request()["paused"] is False


def test_a_download_without_room_is_refused_with_the_numbers(app: App, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(model_downloads, "_size", lambda _profile: 6 * GIGABYTE)
    monkeypatch.setattr(ModelFiles, "free_bytes", lambda _self: 5 * GIGABYTE + SPACE_RESERVE_BYTES)
    body = {"profiles": [app.image], "accept_licenses": True}
    answer = app.client.post(URL, json=body)
    assert (answer.status_code, answer.json()["code"]) == (409, "INSUFFICIENT_SPACE")
    assert answer.json()["detail"].startswith("Servono 6,0 GB, ma nel disco di Docker Lyrveil può usarne 5,0 GB.")
    assert app.container.calls == []
    monkeypatch.setattr(ModelFiles, "free_bytes", lambda _self: 6 * GIGABYTE + SPACE_RESERVE_BYTES)
    assert app.client.post(URL, json=body).status_code == 202

    # The disk filled up during a pause: the download stays paused, and starts again once there is room.
    app.client.post(f"{URL}/pause")
    calls = list(app.container.calls)
    monkeypatch.setattr(ModelFiles, "free_bytes", lambda _self: 6 * GIGABYTE)
    assert app.refused("POST", "/resume") == (409, "INSUFFICIENT_SPACE")
    assert (app.open()["state"], app.container.calls) == ("paused", calls)
    monkeypatch.setattr(ModelFiles, "free_bytes", lambda _self: 7 * GIGABYTE)
    assert app.client.post(f"{URL}/resume").json()["download"]["state"] == "starting"


class Events:
    """Keeps the downloads that the watcher published."""

    def __init__(self) -> None:
        self.sent: list[dict[str, Any] | None] = []

    def publish(self, event_type: str, data: Mapping[str, Any]) -> int:
        assert (event_type, list(data)) == ("model.download", ["download"])
        self.sent.append(data["download"])
        return len(self.sent)


@pytest.mark.anyio
async def test_the_watcher_tells_a_new_state_at_once_and_the_numbers_less_often(app: App) -> None:
    events = Events()
    watcher = ModelDownloadWatcher(app.downloads, events, publish_interval_s=2.0, timer=app.ticks)
    await watcher.watch_once()
    assert events.sent == []
    app.downloads.start([app.image], True)
    await watcher.watch_once()
    app.container.tell("running", ("downloading", 100))
    await watcher.watch_once()
    for done in (200, 300, 400):
        app.ticks.seconds += 1
        app.container.tell("running", ("downloading", done))
        await watcher.watch_once()
    app.container.tell("completed", ("ready", app.size(app.image)))
    for _ in range(3):
        await watcher.watch_once()
    told = [(view["state"], view["done_bytes"]) for view in events.sent if view is not None]
    assert told == [("starting", 0), ("downloading", 100), ("downloading", 300), ("completed", app.size(app.image))]


@pytest.mark.anyio
async def test_the_watcher_tells_the_end_that_a_command_found(app: App) -> None:
    events = Events()
    watcher = ModelDownloadWatcher(app.downloads, events, timer=app.ticks)
    app.downloads.start([app.image], True)
    await watcher.watch_once()
    app.container.failures["stop"] = MISSING
    app.downloads.cancel()
    await watcher.watch_once()
    assert [view and view["state"] for view in events.sent] == ["starting", "cancelled"]


def test_the_application_watches_a_download_while_it_runs(app: App) -> None:
    with app.client:
        app.start(app.image)
        app.container.tell("completed", ("ready", app.size(app.image)))
        deadline = time.monotonic() + 30
        while app.container.folder.joinpath(REQUEST_FILE).exists():
            assert time.monotonic() < deadline, "nobody looked at the download"
            time.sleep(0.05)
    assert app.open() == {}
