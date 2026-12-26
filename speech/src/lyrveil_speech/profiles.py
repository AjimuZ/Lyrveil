"""The three profiles of the model catalog that the service runs, and whether their files are in the models volume.

The image holds the same config/model-catalog.json that the download command reads, so both agree on the files. A file
counts only when it is a regular file with exactly the catalog's size: the voice engine ends the whole process on a file
it cannot parse, so a half-copied one must never reach it. The SHA-256 is the job of whoever downloads.
"""

import json
import re
import stat
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, get_args

from lyrveil_speech.errors import ModelMissingError

Task = Literal["transcription", "speech", "look"]
TASKS: tuple[Task, ...] = get_args(Task)
State = Literal["ready", "missing"]

DEFAULT_CATALOG = Path("/app/config/model-catalog.json")
DEFAULT_ROOT = Path("/models")
# The list of the catalog that holds the profile of each task. It is also the folder of the files in the models volume,
# `<list>/<profile id>/<file>` (docs/operations.md).
LISTS: Mapping[Task, str] = {"transcription": "speech", "speech": "speech", "look": "vision"}
# The rules of the backend's validator (lyrveil.catalog). Neither name can leave its folder.
_ID = re.compile(r"[a-z0-9][a-z0-9.-]{1,47}")
_FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.(gguf|onnx|bin|json)")


class CatalogError(Exception):
    """The catalog in the image is missing, unreadable or without one of the three profiles. The message says which."""


@dataclass(frozen=True)
class ModelProfile:
    """The model of one task: its identifier and the exact size in bytes of each of its files, by name."""

    id: str
    files: Mapping[str, int]


def load_profiles(path: Path) -> dict[Task, ModelProfile]:
    """Returns the profile of each task from the catalog at path. Raises CatalogError unless each task has
    exactly one, with valid names and sizes."""
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise CatalogError(f"the model catalog {path} cannot be read: {type(error).__name__}") from error
    profiles: dict[Task, ModelProfile] = {}
    for task in TASKS:
        entries = document.get(LISTS[task]) if isinstance(document, dict) else None
        if not isinstance(entries, list):
            raise CatalogError(f"the model catalog {path} has no {LISTS[task]} list")
        # A vision profile names no task: its list is for one only.
        found = [
            entry for entry in entries if isinstance(entry, dict) and (task == "look" or entry.get("task") == task)
        ]
        if len(found) != 1:
            raise CatalogError(f"the model catalog {path} has {len(found)} {task} profiles; exactly one is required")
        profiles[task] = _parse(found[0], task)
    return profiles


def _parse(entry: dict[str, object], task: Task) -> ModelProfile:
    identifier, listed = entry.get("id"), entry.get("files")
    if not isinstance(identifier, str) or not _ID.fullmatch(identifier):
        raise CatalogError(f"the {task} profile has an invalid id")
    if not isinstance(listed, list) or not listed:
        raise CatalogError(f"the {task} profile lists no file")
    files: dict[str, int] = {}
    for item in listed:
        name, size = (item.get("file"), item.get("bytes")) if isinstance(item, dict) else (None, None)
        if not isinstance(name, str) or not _FILE.fullmatch(name) or not isinstance(size, int) or size <= 0:
            raise CatalogError(f"the {task} profile has a file with an invalid name or size")
        files[name] = size
    return ModelProfile(id=identifier, files=files)


class ModelStore:
    """The files of the three profiles under `root`, the models volume. Every method reads the file system and nothing
    else: call it from a worker thread. The answer is read again each time, so a download needs no restart."""

    def __init__(self, root: Path, profiles: Mapping[Task, ModelProfile]) -> None:
        self._root = root
        self._profiles = profiles

    def state(self, task: Task) -> State:
        """Returns "ready" when every file of the task's profile is there with the catalog's size, else "missing"."""
        try:
            self.require(task)
        except ModelMissingError:
            return "missing"
        return "ready"

    def require(self, task: Task) -> dict[str, Path]:
        """Returns the path of each file of the task's profile by name. Raises ModelMissingError when one is missing,
        is not a regular file or has another size."""
        profile = self._profiles[task]
        folder = self._root / LISTS[task] / profile.id
        paths: dict[str, Path] = {}
        for name, size in profile.files.items():
            path = folder / name
            try:
                info = path.lstat()
            except OSError:
                raise ModelMissingError(f"{profile.id}: {name} is missing") from None
            if not stat.S_ISREG(info.st_mode) or info.st_size != size:
                raise ModelMissingError(f"{profile.id}: {name} has another size than the catalog says")
            paths[name] = path
        return paths
