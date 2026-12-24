"""T-MOD-09: the request and the progress file between the backend and the download container (ADR 0107), read and
written by both sides in one test, and what the backend does with a progress file that is not what it should be."""

import json
import os
import sys
from pathlib import Path
from typing import Any, get_args

import pytest

from lyrveil.orchestration import download_files
from lyrveil.orchestration.download_files import (
    MAX_PROFILES,
    MAX_PROGRESS_BYTES,
    PROGRESS_FILE,
    REQUEST_FILE,
    DownloadProgress,
    DownloadRequest,
    FailureCode,
    ProfileProgress,
    ProfileState,
    read_progress,
    read_request,
    remove_request,
    write_request,
)
from lyrveil.services.model_downloads import PART_SUFFIX
from lyrveil.tools import models as tool

REQUEST_ID = "0b0b5f0e-9f5c-4a53-8a55-1a6f3f0d2c11"
OTHER_ID = "0b0b5f0e-9f5c-4a53-8a55-1a6f3f0d2c12"
PROFILE = tool.Profile(
    id="some-model",
    kind="text",
    display_name="Some model",
    files=(tool.ModelFile("some-model", "llm/some.gguf", "https://models.example/some.gguf", 1000, "0" * 64),),
    license="Apache-2.0",
    license_url="https://example.org/license",
    min_tier="reduced",
    default_tiers=(),
)


def progress_document(**changes: Any) -> dict[str, Any]:
    entry = {"id": "some-model", "state": "downloading", "done_bytes": 400, "total_bytes": 1000}
    return {
        "schema_version": 1,
        "request_id": REQUEST_ID,
        "state": "running",
        "error": None,
        "profiles": [entry],
    } | changes


def store(root: Path, document: object) -> None:
    (root / PROGRESS_FILE).write_text(json.dumps(document), encoding="utf-8")


def test_the_tool_reads_the_request_that_the_backend_writes(tmp_path: Path) -> None:
    folder = tmp_path / "downloads"
    assert read_request(folder) is None
    request = DownloadRequest(REQUEST_ID, "download", ("some-model", "another-model"), paused=True)
    # The folder is made when it is missing, because Docker cannot start the container without it.
    write_request(folder, request)
    assert read_request(folder) == request
    assert tool.read_request(folder / REQUEST_FILE) == tool.AppRequest(
        REQUEST_ID, tool.ACTION_DOWNLOAD, ("some-model", "another-model")
    )
    write_request(folder, DownloadRequest(OTHER_ID, "discard", ("some-model",)))
    assert tool.read_request(folder / REQUEST_FILE) == tool.AppRequest(OTHER_ID, tool.ACTION_DISCARD, ("some-model",))
    assert [path.name for path in folder.iterdir()] == [REQUEST_FILE]
    remove_request(folder)
    remove_request(folder)
    assert read_request(folder) is None


def test_the_backend_reads_the_progress_that_the_tool_writes(tmp_path: Path) -> None:
    progress = tool.ProgressFile(tmp_path, REQUEST_ID, iter([10.0, 11.5, 11.5, 12.0]).__next__)
    progress.start([PROFILE])
    assert read_progress(tmp_path, REQUEST_ID) == DownloadProgress(
        "running", None, (ProfileProgress("some-model", "waiting", 0),)
    )
    progress.observe(PROFILE.files[0], tool.DOWNLOADING, 400)
    assert read_progress(tmp_path, REQUEST_ID) == DownloadProgress(
        "running", None, (ProfileProgress("some-model", "downloading", 400),)
    )
    # What an earlier start of the container said is not about this one.
    assert read_progress(tmp_path, OTHER_ID) is None
    progress.finish(tool.FAILED, tool.NoSpaceError(5000, 3000))
    assert read_progress(tmp_path, REQUEST_ID) == DownloadProgress(
        "failed", "NO_SPACE", (ProfileProgress("some-model", "failed", 0),), required_bytes=5000, free_bytes=3000
    )


def test_both_sides_know_the_same_names() -> None:
    codes = {value for name, value in vars(tool).items() if name.startswith("CODE_")}
    assert codes == set(get_args(FailureCode))
    assert {tool.WAITING, tool.DOWNLOADING, tool.CHECKING, tool.READY, tool.FAILED} == set(get_args(ProfileState))
    assert {tool.ACTION_DOWNLOAD, tool.ACTION_DISCARD} == set(get_args(download_files.Action))
    assert (tool.PROGRESS_FILE, tool.MAX_REQUEST_PROFILES) == (PROGRESS_FILE, MAX_PROFILES)
    assert (tool.DEFAULT_REQUEST.name, tool.PART_SUFFIX) == (REQUEST_FILE, PART_SUFFIX)


@pytest.mark.parametrize(
    "document",
    [
        [],
        progress_document(schema_version=2),
        progress_document(state="unknown"),
        progress_document(state=["running"]),
        progress_document(profiles={}),
        progress_document(profiles=["some-model"]),
        progress_document(profiles=[{"id": 7, "state": "ready", "done_bytes": 1}]),
        progress_document(profiles=[{"id": "some-model", "state": "<b>", "done_bytes": 1}]),
        progress_document(profiles=[{"id": "some-model", "state": "ready", "done_bytes": -1}]),
        progress_document(profiles=[{"id": "some-model", "state": "ready", "done_bytes": True}]),
        progress_document(profiles=[{"id": "some-model", "state": "ready", "done_bytes": 1e3}]),
        progress_document(profiles=[{"id": "some-model", "state": "ready", "done_bytes": 10**400}]),
        progress_document(profiles=[{"id": "some-model", "state": "ready", "done_bytes": 1}] * (MAX_PROFILES + 1)),
        progress_document(padding="x" * MAX_PROGRESS_BYTES),
    ],
)
def test_a_progress_file_of_another_form_counts_as_none(tmp_path: Path, document: object) -> None:
    store(tmp_path, progress_document())
    assert read_progress(tmp_path, REQUEST_ID) is not None
    store(tmp_path, document)
    assert read_progress(tmp_path, REQUEST_ID) is None


@pytest.mark.parametrize("content", [b"", b"{", b"\xff\xfe", b"[" * 60_000])
def test_a_progress_file_that_is_no_json_counts_as_none(tmp_path: Path, content: bytes) -> None:
    (tmp_path / PROGRESS_FILE).write_bytes(content)
    assert read_progress(tmp_path, REQUEST_ID) is None


def test_a_failure_with_an_unknown_code_is_still_a_failure(tmp_path: Path) -> None:
    store(tmp_path, progress_document(state="failed", error="<script>", required_bytes="5", free_bytes=-1))
    progress = read_progress(tmp_path, REQUEST_ID)
    assert progress is not None
    assert (progress.state, progress.error) == ("failed", "DOWNLOAD_FAILED")
    assert (progress.required_bytes, progress.free_bytes) == (None, None)
    # A code without a failure means nothing.
    store(tmp_path, progress_document(error="NO_SPACE"))
    progress = read_progress(tmp_path, REQUEST_ID)
    assert progress is not None
    assert progress.error is None


@pytest.mark.skipif(sys.platform == "win32", reason="the container's file system has links and pipes")
def test_a_link_a_pipe_or_a_folder_in_the_place_of_the_progress_is_not_read(tmp_path: Path) -> None:
    # The container that has a route out could leave one: a link to a file of the backend, or a pipe that never answers.
    path = tmp_path / PROGRESS_FILE
    (tmp_path / "elsewhere.json").write_text(json.dumps(progress_document()), encoding="utf-8")
    path.symlink_to(tmp_path / "elsewhere.json")
    assert read_progress(tmp_path, REQUEST_ID) is None
    path.unlink()
    if sys.platform != "win32":
        os.mkfifo(path)
    assert read_progress(tmp_path, REQUEST_ID) is None
    path.unlink()
    path.mkdir()
    assert read_progress(tmp_path, REQUEST_ID) is None


@pytest.mark.parametrize(
    "change",
    [
        {"schema_version": 2},
        {"request_id": "REQUEST"},
        {"request_id": None},
        {"action": "remove"},
        {"profiles": "some-model"},
        {"profiles": [1]},
    ],
)
def test_a_request_of_another_form_counts_as_none(tmp_path: Path, change: dict[str, Any]) -> None:
    write_request(tmp_path, DownloadRequest(REQUEST_ID, "download", ("some-model",)))
    path = tmp_path / REQUEST_FILE
    path.write_text(json.dumps(json.loads(path.read_text(encoding="utf-8")) | change), encoding="utf-8")
    assert read_request(tmp_path) is None
