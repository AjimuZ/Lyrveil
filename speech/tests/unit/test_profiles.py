"""The profiles of the shipped catalog that the service runs, and the check of the files in the models volume."""

import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import pytest

from lyrveil_speech.errors import ModelMissingError
from lyrveil_speech.profiles import LISTS, TASKS, CatalogError, ModelProfile, ModelStore, Task, load_profiles
from lyrveil_speech.speech import FILES

CATALOG_NAME = "model-catalog.json"


def shipped_catalog() -> Path:
    """Returns the catalog: next to the component in the repository, or in /app/config in the test image."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[3] / "config" / CATALOG_NAME, here.parents[2] / "config" / CATALOG_NAME):
        if candidate.is_file():
            return candidate
    raise AssertionError(f"{CATALOG_NAME} is in neither candidate folder")


def entry(task: str, **changes: object) -> dict[str, Any]:
    return {"id": f"a-{task}-model", "task": task, "files": [{"file": "model.gguf", "bytes": 5}], **changes}


def vision_entry(**changes: object) -> dict[str, Any]:
    return {"id": "a-vision-model", "files": [{"file": "model.onnx", "bytes": 5}], **changes}


def write_catalog(folder: Path, *entries: dict[str, Any], vision: Sequence[dict[str, Any]] | None = None) -> Path:
    """Writes a catalog with the speech profiles of `entries` and the vision ones of `vision`, or one that is valid."""
    path = folder / CATALOG_NAME
    lists = {"speech": list(entries), "vision": [vision_entry()] if vision is None else list(vision)}
    path.write_text(json.dumps(lists), encoding="utf-8")
    return path


def test_the_shipped_catalog_has_the_files_the_engines_ask_for() -> None:
    profiles = load_profiles(shipped_catalog())
    assert set(profiles) == set(TASKS)
    assert set(profiles["speech"].files) == set(FILES.values())
    # The other two engines take one file: each load_engine unpacks exactly one.
    assert [Path(name).suffix for name in profiles["transcription"].files] == [".gguf"]
    assert [Path(name).suffix for name in profiles["look"].files] == [".onnx"]


def test_each_task_gets_its_profile_with_the_size_of_every_file(tmp_path: Path) -> None:
    files = [{"file": "one.onnx", "bytes": 1}, {"file": "two.bin", "bytes": 2}]
    path = write_catalog(tmp_path, entry("speech", files=files), entry("transcription"))
    assert load_profiles(path) == {
        "transcription": ModelProfile(id="a-transcription-model", files={"model.gguf": 5}),
        "speech": ModelProfile(id="a-speech-model", files={"one.onnx": 1, "two.bin": 2}),
        "look": ModelProfile(id="a-vision-model", files={"model.onnx": 5}),
    }


@pytest.mark.parametrize(
    "entries",
    [
        [entry("speech")],
        [entry("speech"), entry("transcription"), entry("transcription", id="another")],
        [entry("speech"), entry("transcription", id="../llm")],
        [entry("speech"), entry("transcription", files=[])],
        [entry("speech"), entry("transcription", files=[{"file": "../model.gguf", "bytes": 5}])],
        [entry("speech"), entry("transcription", files=[{"file": "model.gguf", "bytes": 0}])],
        [entry("speech"), entry("transcription", files=[{"file": "model.gguf"}])],
    ],
    ids=["one task", "two for a task", "id", "no file", "file name", "size", "no size"],
)
def test_an_invalid_catalog_is_refused(tmp_path: Path, entries: list[dict[str, Any]]) -> None:
    with pytest.raises(CatalogError):
        load_profiles(write_catalog(tmp_path, *entries))


@pytest.mark.parametrize(
    "vision",
    [[], [vision_entry(), vision_entry(id="another")], ["a-vision-model"], [vision_entry(id="../speech")]],
    ids=["none", "two", "no object", "id"],
)
def test_the_catalog_has_exactly_one_vision_profile(tmp_path: Path, vision: list[Any]) -> None:
    with pytest.raises(CatalogError, match="look"):
        load_profiles(write_catalog(tmp_path, entry("speech"), entry("transcription"), vision=vision))


@pytest.mark.parametrize("content", ["", "[]", '{"text": []}', '{"speech": {}}'])
def test_a_file_that_is_no_catalog_is_refused(tmp_path: Path, content: str) -> None:
    path = tmp_path / CATALOG_NAME
    path.write_text(content, encoding="utf-8")
    with pytest.raises(CatalogError, match="catalog"):
        load_profiles(path)


def test_a_missing_catalog_is_refused(tmp_path: Path) -> None:
    with pytest.raises(CatalogError, match="cannot be read"):
        load_profiles(tmp_path / CATALOG_NAME)


@pytest.mark.parametrize("task", TASKS)
def test_a_profile_without_files_is_missing(empty_store: ModelStore, task: Task) -> None:
    assert empty_store.state(task) == "missing"
    with pytest.raises(ModelMissingError):
        empty_store.require(task)


@pytest.mark.parametrize("task", TASKS)
def test_a_complete_profile_is_ready_and_gives_its_paths(
    full_store: ModelStore, profiles: Mapping[Task, ModelProfile], tmp_path: Path, task: Task
) -> None:
    profile = profiles[task]
    assert full_store.state(task) == "ready"
    assert full_store.require(task) == {name: tmp_path / LISTS[task] / profile.id / name for name in profile.files}


def test_a_file_of_another_size_makes_only_its_own_profile_missing(full_store: ModelStore, tmp_path: Path) -> None:
    half_copied = tmp_path / "speech" / "tiny-voice" / FILES["vocoder"]
    half_copied.write_bytes(b"xx")
    assert full_store.state("speech") == "missing"
    assert full_store.state("transcription") == "ready"
    # The answer is read again each time, so a finished download needs no restart.
    half_copied.write_bytes(b"xxxxx")
    assert full_store.state("speech") == "ready"


def test_a_link_and_a_folder_are_no_model_files(full_store: ModelStore, tmp_path: Path) -> None:
    model = tmp_path / "speech" / "tiny-ears" / "model.gguf"
    elsewhere = tmp_path / "elsewhere"
    model.rename(elsewhere)
    os.symlink(elsewhere, model)
    assert full_store.state("transcription") == "missing"
    model.unlink()
    model.mkdir()
    assert full_store.state("transcription") == "missing"
