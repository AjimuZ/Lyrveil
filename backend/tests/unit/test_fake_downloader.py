"""tests/fakes/fake_downloader.py against the files that the backend writes and reads (ADR 0107): the end-to-end tests
prove something about a download only while the fake speaks like the real tool."""

import json
from pathlib import Path
from typing import Any

import pytest

from fakes.fake_downloader import FakeDownloader, catalog_files
from lyrveil.catalog import load_catalog, stored_files
from lyrveil.orchestration.download_files import (
    DownloadProgress,
    DownloadRequest,
    read_progress,
    remove_request,
    write_request,
)

FIRST = "11111111-1111-4111-8111-111111111111"
SECOND = "22222222-2222-4222-8222-222222222222"
SIZE = 90


def shipped_catalog() -> Path:
    """Returns the catalog of the repository or, in the test image, of /app/config."""
    here = Path(__file__).resolve()
    candidates = [parent / "config" / "model-catalog.json" for parent in (here.parents[3], here.parents[2])]
    return next(path for path in candidates if path.is_file())


class Stack:
    """The fake over folders of the test, with files of SIZE bytes and three ticks for a profile. `ticks` holds what the
    backend reads at each tick, and `during` runs there with the number of the tick."""

    def __init__(self, root: Path) -> None:
        self.catalog: dict[str, Any] = json.loads(shipped_catalog().read_text(encoding="utf-8"))
        for profile in (item for kind in ("text", "image", "speech", "vision") for item in self.catalog[kind]):
            for item in profile.get("files") or [profile]:
                item["bytes"] = SIZE
        self.folder, self.models = root / "downloads", root / "models"
        self.models.mkdir()
        self.ticks: list[DownloadProgress | None] = []
        self.current = FIRST
        self.stop_at: int | None = None
        self.fake = FakeDownloader(self.catalog, self.folder / "request.json", self.models, ticks=3, sleep=self._tick)

    def _tick(self) -> None:
        self.ticks.append(read_progress(self.models, self.current))
        if len(self.ticks) == self.stop_at:
            write_request(self.folder, DownloadRequest(self.current, "download", self.wanted, paused=True))

    @property
    def wanted(self) -> tuple[str, ...]:
        return (self.catalog["text"][0]["id"], self.catalog["speech"][0]["id"])

    def ask(self, request_id: str, action: Any = "download") -> DownloadProgress:
        """Writes a request, lets the fake answer it and returns its last word."""
        self.current = request_id
        write_request(self.folder, DownloadRequest(request_id, action, self.wanted))
        self.fake.run_once()
        told = read_progress(self.models, request_id)
        assert told is not None
        return told

    def names(self) -> list[str]:
        return sorted(path.relative_to(self.models).as_posix() for path in self.models.rglob("*") if path.is_file())


@pytest.fixture
def stack(tmp_path: Path) -> Stack:
    return Stack(tmp_path)


def test_every_file_of_the_catalog_is_where_the_backend_looks_for_it() -> None:
    path = shipped_catalog()
    expected = {
        profile.id: [(item.path, item.bytes) for item in stored_files(profile)]
        for profile in load_catalog(path).profiles
    }
    assert catalog_files(json.loads(path.read_text(encoding="utf-8"))) == expected


def test_a_download_grows_its_files_and_completes_once(stack: Stack) -> None:
    told = stack.ask(FIRST)
    assert told.state == "completed"
    assert [(item.state, item.done_bytes) for item in told.profiles] == [("ready", SIZE), ("ready", SIZE)]
    text = [progress.profiles[0].done_bytes for progress in stack.ticks[:3] if progress is not None]
    assert text == [30, 60, 90]
    assert not [name for name in stack.names() if name.endswith(".part")]
    seen = len(stack.ticks)
    stack.fake.run_once()
    assert len(stack.ticks) == seen


def test_a_pause_keeps_what_arrived_and_a_new_request_goes_on_from_there(stack: Stack) -> None:
    stack.stop_at = 2
    assert stack.ask(FIRST).state == "running"
    assert [name for name in stack.names() if name.endswith(".part")]
    stack.fake.run_once()
    assert len(stack.ticks) == 2

    stack.stop_at = None
    assert stack.ask(SECOND).state == "completed"
    first = stack.ticks[2]
    assert first is not None
    assert first.profiles[0].done_bytes == SIZE


def test_a_cancelled_download_leaves_no_file(stack: Stack) -> None:
    stack.stop_at = 2
    stack.ask(FIRST)
    assert stack.ask(SECOND, "discard").state == "discarded"
    assert stack.names() == [".download.json"]
    remove_request(stack.folder)
    stack.fake.run_once()
    assert stack.names() == [".download.json"]
