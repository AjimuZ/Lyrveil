"""The two files between the backend and the container that downloads models (ADR 0107): the request that the backend
writes in the data volume, and the progress that the container writes in the models volume.

docs/operations.md (Downloads from the app) has both formats; `lyrveil.tools.models` is the other side. The container
has a route to the Internet, so its file is input from outside: at most MAX_PROGRESS_BYTES of a regular file are read,
every value has its type and its range checked, and a file that breaks a rule counts as no file.
"""

import json
import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, cast, get_args

SCHEMA_VERSION = 1
REQUEST_FILE = "request.json"
PROGRESS_FILE = ".download.json"
MAX_PROGRESS_BYTES = 64 * 1024
# The most profiles of one request, which the tool refuses to exceed.
MAX_PROFILES = 16

Action = Literal["download", "discard"]
RunState = Literal["running", "completed", "failed", "discarded"]
ProfileState = Literal["waiting", "downloading", "checking", "ready", "failed"]
FailureCode = Literal[
    "NO_INTERNET",
    "SERVER_ERROR",
    "REDIRECT_REFUSED",
    "CERTIFICATE_REFUSED",
    "WRONG_FILE",
    "NO_SPACE",
    "UNKNOWN_PROFILE",
    "BUSY",
    "DOWNLOAD_FAILED",
]
_ACTIONS: tuple[str, ...] = get_args(Action)
_RUN_STATES: tuple[str, ...] = get_args(RunState)
_PROFILE_STATES: tuple[str, ...] = get_args(ProfileState)
_FAILURE_CODES: tuple[str, ...] = get_args(FailureCode)
_REQUEST_ID = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# Never follow a link, and never wait for the writer of a pipe that stands in the place of the file. Windows, where only
# tests run, has neither flag.
_READ_FLAGS = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)


@dataclass(frozen=True)
class DownloadRequest:
    """What the container is asked, and the record of the open download. `id` is new for each start of the container
    and names the progress of that start. `paused` is for the backend alone: the tool ignores it."""

    id: str
    action: Action
    profile_ids: tuple[str, ...]
    paused: bool = False


@dataclass(frozen=True)
class ProfileProgress:
    """How far one profile is. `done_bytes` is not negative, and may exceed the size the catalog gives."""

    id: str
    state: ProfileState
    done_bytes: int


@dataclass(frozen=True)
class DownloadProgress:
    """The last word of the container about one request. `error` is there when `state` is `failed`. `required_bytes` and
    `free_bytes` come with NO_SPACE when the tool saw it before the first byte. `profiles` is empty when the tool never
    began: an identifier that it does not know, or another command at work on the models."""

    state: RunState
    error: FailureCode | None
    profiles: tuple[ProfileProgress, ...]
    required_bytes: int | None = None
    free_bytes: int | None = None


def read_request(folder: Path) -> DownloadRequest | None:
    """Returns the request in `folder`, or None when there is none or it is not of the form `write_request` writes."""
    try:
        document = json.loads((folder / REQUEST_FILE).read_bytes())
    except (OSError, ValueError, RecursionError):
        return None
    if not isinstance(document, dict) or document.get("schema_version") != SCHEMA_VERSION:
        return None
    request_id, action, listed = (document.get(key) for key in ("request_id", "action", "profiles"))
    if (
        not isinstance(request_id, str)
        or not _REQUEST_ID.fullmatch(request_id)
        or action not in _ACTIONS
        or not isinstance(listed, list)
        or not all(isinstance(item, str) for item in listed)
    ):
        return None
    return DownloadRequest(request_id, cast(Action, action), tuple(listed), document.get("paused") is True)


def write_request(folder: Path, request: DownloadRequest) -> None:
    """Replaces the request in `folder` with `request` in one rename, creating the folder when needed: Docker refuses to
    start the container without it. Raises OSError when it cannot be written, leaving the old one as it was."""
    folder.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": SCHEMA_VERSION,
        "request_id": request.id,
        "action": request.action,
        "profiles": list(request.profile_ids),
        "paused": request.paused,
    }
    temporary = folder / f".{REQUEST_FILE}.tmp"
    try:
        temporary.write_text(json.dumps(document) + "\n", encoding="utf-8")
        os.replace(temporary, folder / REQUEST_FILE)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def remove_request(folder: Path) -> None:
    """Deletes the request in `folder`, if there is one. Raises OSError when it cannot."""
    (folder / REQUEST_FILE).unlink(missing_ok=True)


def _count(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2**63 else None


def _profile_progress(value: object) -> ProfileProgress | None:
    if not isinstance(value, dict):
        return None
    profile_id, state, done = value.get("id"), value.get("state"), _count(value.get("done_bytes"))
    if not isinstance(profile_id, str) or state not in _PROFILE_STATES or done is None:
        return None
    return ProfileProgress(profile_id, cast(ProfileState, state), done)


def _progress_document(root: Path) -> dict[str, Any] | None:
    try:
        descriptor = os.open(root / PROGRESS_FILE, _READ_FLAGS)
        try:
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                return None
            with os.fdopen(descriptor, "rb", closefd=False) as source:
                raw = source.read(MAX_PROGRESS_BYTES + 1)
        finally:
            os.close(descriptor)
        document = json.loads(raw) if len(raw) <= MAX_PROGRESS_BYTES else None
    except (OSError, ValueError, RecursionError):
        return None
    return document if isinstance(document, dict) else None


def read_progress(root: Path, request_id: str) -> DownloadProgress | None:
    """Returns what the container last wrote under `root`, the models volume, about the request `request_id`. Returns
    None when it wrote nothing about it yet, or something that is not of the documented form."""
    document = _progress_document(root)
    if (
        document is None
        or document.get("schema_version") != SCHEMA_VERSION
        or document.get("request_id") != request_id
        or document.get("state") not in _RUN_STATES
        or not isinstance(document.get("profiles"), list)
        or len(document["profiles"]) > MAX_PROFILES
    ):
        return None
    profiles = [_profile_progress(item) for item in document["profiles"]]
    if any(item is None for item in profiles):
        return None
    state, error = cast(RunState, document["state"]), document.get("error")
    return DownloadProgress(
        state=state,
        # A failure without a code that is known here is still a failure.
        error=None if state != "failed" else cast(FailureCode, error) if error in _FAILURE_CODES else "DOWNLOAD_FAILED",
        profiles=tuple(item for item in profiles if item is not None),
        required_bytes=_count(document.get("required_bytes")),
        free_bytes=_count(document.get("free_bytes")),
    )
