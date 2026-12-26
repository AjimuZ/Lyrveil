"""Downloads, verifies, lists and removes the model files of the catalog in the models volume.

`scripts\\lyrveil.cmd models` runs this module in the one-shot `lyrveil-models` service (docs/operations.md, Model
downloads), and the app runs it in the `lyrveil-downloader` container, with the command `requested` (ADR 0107). No other
container has a route out for a download, and both mount nothing private, so the module imports the standard library
only: none of the backend's dependencies runs next to an Internet connection.

Commands, each returning an exit status of docs/operations.md (Scripts):

    plan --tier TIER [CHOICE]                     JSON of the chosen profiles, licenses and local state
    download --tier TIER [CHOICE] --accept-licenses
    list --tier TIER                              the catalog with sizes, licenses and local state
    verify                                        recomputes the SHA-256 of every present file
    remove ID                                     deletes the files of one profile
    requested                                     does what the app's request file asks, and writes how far it is

CHOICE is one of --model ID (repeatable), --speech, --vision and --all. Without it, the chosen profiles are the default
text and image profiles of TIER: the speech profiles and the vision profile are optional and come only with one of these
options (ADR 0092, ADR 0116). Their files are in the folder `speech/<id>/` or `vision/<id>/` of the volume; each one is
downloaded, checked and recorded by itself. Statuses: 0 success, 1 any other failure, 2 not enough free space, 4 a file
whose size or SHA-256 differs from the catalog, 5 licenses not accepted. Human-readable lines go to standard output,
failures to standard error; `plan` prints only its JSON to standard output, so the caller can parse it.

`download`, `verify`, `remove` and `requested` hold one lock on the volume, so the command and the app never work on the
files at the same time. The kernel ends it with the process, so a crash leaves nothing to clean.
"""

import argparse
import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from http.client import HTTPException
from pathlib import Path
from typing import Any, NoReturn

if sys.platform != "win32":
    import fcntl

EXIT_OK = 0
EXIT_FAILURE = 1
EXIT_NO_SPACE = 2
EXIT_INVALID_FILE = 4
EXIT_DECLINED = 5

DEFAULT_CATALOG = Path("/app/config/model-catalog.json")
DEFAULT_ROOT = Path("/models")
# Both variables exist for tests/docker/compose.models-test.yaml: a test catalog, and the CA of the local test server,
# which then replaces the system trust store. compose.yaml sets neither.
CATALOG_ENV = "LYRVEIL_MODEL_CATALOG"
CA_FILE_ENV = "LYRVEIL_MODELS_CA_FILE"

VERIFIED_FILE = ".verified.json"
# Held with flock while a command changes the volume. The empty file stays: deleting it would let two processes lock two
# files of the same name.
LOCK_FILE = ".lock"
# How far the app's download is, replaced as a whole while it runs. Only `requested` writes it, and only the backend
# (lyrveil.services.model_downloads), which mounts the volume read-only, reads it.
PROGRESS_FILE = ".download.json"
PROGRESS_INTERVAL_SECONDS = 1.0
# The app's request, in the only folder of the data volume that the download container sees.
DEFAULT_REQUEST = Path("/run/lyrveil/request.json")
MAX_REQUEST_BYTES = 16 * 1024
MAX_REQUEST_PROFILES = 16
ACTION_DOWNLOAD = "download"
ACTION_DISCARD = "discard"
PART_SUFFIX = ".part"
KIND_FOLDERS = {"text": "llm", "image": "image/checkpoints"}
KIND_EXTENSIONS = {"text": ".gguf", "image": ".safetensors"}
# The folder of each file of an image profile that has several, by role (lyrveil.catalog). The profile has a folder of
# its own in each.
IMAGE_ROLE_FOLDERS = {
    "diffusion_model": "image/diffusion_models",
    "text_encoder": "image/text_encoders",
    "vae": "image/vae",
}
# The last two lists of the catalog. Their profiles are optional: never a tier's default, on every tier, and each with a
# folder of its own under the name of its list.
SPEECH = "speech"
VISION = "vision"
OPTIONAL_KINDS = (SPEECH, VISION)
SPEECH_TASKS = ("transcription", "speech")
# Hardware tiers in increasing order of the memory they need (ADR 0027).
TIERS = ("reduced", "target")

RETRIES = 5
RETRY_DELAY_SECONDS = 5.0
TIMEOUT_SECONDS = 60.0
CHUNK_BYTES = 1 << 20
PROGRESS_STEP_PERCENT = 10
USER_AGENT = "lyrveil-models/1"
# Statuses after which the same request can succeed later; any other error status ends the download at once.
RETRY_STATUSES = frozenset({408, 429, 500, 502, 503, 504})
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
MAX_REDIRECTS = 10

STATE_MISSING = "missing"
STATE_VERIFIED = "verified"
STATE_UNVERIFIED = "unverified"
STATE_WRONG_SIZE = "wrong_size"
STATE_INCOMPLETE = "incomplete"
STATE_TEXT = {
    STATE_MISSING: "missing",
    STATE_INCOMPLETE: "some files missing",
    STATE_VERIFIED: "present, verified",
    STATE_UNVERIFIED: "present, not verified",
    STATE_WRONG_SIZE: "present, wrong size",
}

# What the progress file says of a file, and of a profile.
WAITING = "waiting"
DOWNLOADING = "downloading"
CHECKING = "checking"
READY = "ready"
FAILED = "failed"

# Why the app's download ended without the files. The backend has a text for each one.
CODE_NO_INTERNET = "NO_INTERNET"
CODE_SERVER_ERROR = "SERVER_ERROR"
CODE_REDIRECT_REFUSED = "REDIRECT_REFUSED"
CODE_CERTIFICATE_REFUSED = "CERTIFICATE_REFUSED"
CODE_WRONG_FILE = "WRONG_FILE"
CODE_NO_SPACE = "NO_SPACE"
CODE_UNKNOWN_PROFILE = "UNKNOWN_PROFILE"
CODE_BUSY = "BUSY"
CODE_FAILED = "DOWNLOAD_FAILED"

_REQUEST_ID = re.compile(r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")
_ID = re.compile(r"^[a-z0-9][a-z0-9.-]{1,47}$")
_FILE = re.compile(r"^[A-Za-z0-9._-]{1,128}\.(gguf|safetensors)$")
_OPTIONAL_FILES = {
    SPEECH: re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.(gguf|onnx|bin|json)$"),
    VISION: re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.onnx$"),
}
_IMAGE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.safetensors$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CONTENT_RANGE = re.compile(r"^bytes (\d+)-(\d+)/(\d+|\*)$")


class ToolError(Exception):
    """A failure reported with its message on standard error; `status` is the exit status it maps to, and `code` what
    the progress file says to the app."""

    status = EXIT_FAILURE
    code = CODE_FAILED


class CatalogError(ToolError):
    """The catalog is missing, unreadable or breaks a rule this tool depends on."""


class UnknownProfileError(ToolError):
    """An identifier is not in the catalog."""

    code = CODE_UNKNOWN_PROFILE


class BusyError(ToolError):
    """Another process holds the lock of the models volume."""

    code = CODE_BUSY


class NoSpaceError(ToolError):
    """The files to fetch need `required` bytes and the volume has `free`. Nothing was downloaded."""

    status = EXIT_NO_SPACE
    code = CODE_NO_SPACE

    def __init__(self, required: int, free: int) -> None:
        super().__init__(f"Not enough free space: {_gb(required - free)} more is needed. Nothing was downloaded.")
        self.required = required
        self.free = free


class DownloadError(ToolError):
    """A download failed in a way that is not a mismatch: a refused redirect, an HTTP error, retries exhausted."""

    def __init__(self, message: str, code: str = CODE_SERVER_ERROR) -> None:
        super().__init__(message)
        self.code = code


class ConnectionLostError(DownloadError):
    """Every retry ended before the whole file arrived."""


class MismatchError(ToolError):
    """A file's size or SHA-256 differs from the catalog."""

    status = EXIT_INVALID_FILE
    code = CODE_WRONG_FILE


class _InterruptedError(Exception):
    """A transfer stopped in a way that a later request can resume: a dropped connection, a timeout, a 5xx status."""

    def __init__(self, message: str, code: str = CODE_NO_INTERNET) -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class ModelFile:
    """One file to download. `label` names it in messages, `relative_path` is its path under the volume root, and
    `size` is its exact number of bytes."""

    label: str
    relative_path: str
    url: str
    size: int
    sha256: str


@dataclass(frozen=True)
class Profile:
    """One catalog entry, reduced to what downloads need. A text or image profile has one file, `llm/<file>` or
    `image/checkpoints/<file>`; an image profile can instead have one for each role, `<role folder>/<id>/<file>`; a
    speech profile has one or more, `speech/<id>/<file>`, and a vision profile has one, `vision/<id>/<file>`."""

    id: str
    kind: str
    display_name: str
    files: tuple[ModelFile, ...]
    license: str
    license_url: str
    min_tier: str
    default_tiers: tuple[str, ...]

    @property
    def size(self) -> int:
        """The bytes of all its files together."""
        return sum(item.size for item in self.files)

    @property
    def location(self) -> str:
        """Where the profile is under the volume root: the path of its file, or its folders when it has several."""
        if len(self.files) == 1:
            return self.files[0].relative_path
        return ", ".join(dict.fromkeys(file.relative_path.rsplit("/", 1)[0] for file in self.files))


@dataclass(frozen=True)
class Record:
    """What `/models/.verified.json` remembers of a file whose SHA-256 matched the catalog."""

    size: int
    mtime_ns: int
    sha256: str


Fetch = Callable[[urllib.request.Request], Any]
# Told what a download does: the file, WAITING, DOWNLOADING, CHECKING or READY, and the bytes of it that are there.
Observe = Callable[[ModelFile, str, int], None]


def _nobody(_file: ModelFile, _state: str, _done: int) -> None:
    """The Observe of the command, which prints its own lines."""


@dataclass(frozen=True)
class Context:
    """Where a command works: the volume root, the catalog, how it opens URLs and waits between retries, and the app's
    request file with the clock that spaces the writes of the progress."""

    root: Path
    catalog_path: Path
    fetch_factory: Callable[[], Fetch]
    sleep: Callable[[float], None] = field(default=time.sleep)
    retry_delay: float = RETRY_DELAY_SECONDS
    request_path: Path = DEFAULT_REQUEST
    clock: Callable[[], float] = field(default=time.monotonic)


def _out(message: str) -> None:
    print(message, flush=True)


def _err(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def _gb(size: int) -> str:
    return f"{size / 1e9:.2f} GB"


def _text_field(entry: dict[str, Any], where: str, name: str, default: str | None = None) -> str:
    value = entry.get(name, default)
    if not isinstance(value, str) or not value:
        raise CatalogError(f"Catalog entry {where}: {name} must be a non-empty string.")
    return value


def _parse_file(entry: dict[str, Any], where: str, folder: str, label: str) -> ModelFile:
    """Returns the file that `file`, `url`, `bytes` and `sha256` of entry describe, in folder. The caller has checked
    the name. Raises CatalogError naming the field that is wrong."""
    url = _text_field(entry, where, "url")
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise CatalogError(f"Catalog entry {where}: url must be an https:// URL.")
    size = entry.get("bytes")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise CatalogError(f"Catalog entry {where}: bytes must be a positive integer.")
    digest = _text_field(entry, where, "sha256")
    if not _SHA256.match(digest):
        raise CatalogError(f"Catalog entry {where}: sha256 must be 64 lowercase hexadecimal characters.")
    return ModelFile(label=label, relative_path=f"{folder}/{entry['file']}", url=url, size=size, sha256=digest)


def _parse_head(kind: str, index: int, entry: object) -> tuple[dict[str, Any], str, str]:
    # The entry as an object, its identifier, and the name that messages give it.
    where = f"{kind}[{index}]"
    if not isinstance(entry, dict):
        raise CatalogError(f"Catalog entry {where} is not an object.")
    profile_id = _text_field(entry, where, "id")
    if not _ID.match(profile_id):
        raise CatalogError(f"Catalog entry {where}: id {profile_id!r} does not match {_ID.pattern}.")
    return entry, profile_id, f"{kind} {profile_id}"


def _parse_listed_files(
    entry: dict[str, Any],
    where: str,
    profile_id: str,
    pattern: re.Pattern[str],
    folder_of: Callable[[dict[str, Any]], str],
) -> tuple[ModelFile, ...]:
    """Returns the files that `files` of entry lists, each in the folder that folder_of gives for its item. Raises
    CatalogError when the list is empty, or one of its items has a name off pattern, an invalid field or the path of
    another."""
    listed = entry.get("files")
    if not isinstance(listed, list) or not listed or not all(isinstance(value, dict) for value in listed):
        raise CatalogError(f"Catalog entry {where}: files must be a list of one or more objects.")
    files: list[ModelFile] = []
    for value in listed:
        name = _text_field(value, where, "file")
        if not pattern.fullmatch(name):
            raise CatalogError(f"Catalog entry {where}: file {name!r} does not match {pattern.pattern}.")
        label = profile_id if len(listed) == 1 else f"{profile_id} ({name})"
        files.append(_parse_file(value, where, folder_of(value), label))
    if len({file.relative_path for file in files}) != len(files):
        raise CatalogError(f"Catalog entry {where}: files lists the same name twice.")
    return tuple(files)


def _parse_image_files(entry: dict[str, Any], where: str, profile_id: str) -> tuple[ModelFile, ...]:
    # The files of an image profile without a single checkpoint: exactly one for each role.
    def folder_of(value: dict[str, Any]) -> str:
        role = _text_field(value, where, "role")
        if role not in IMAGE_ROLE_FOLDERS:
            raise CatalogError(f"Catalog entry {where}: role must be one of {', '.join(IMAGE_ROLE_FOLDERS)}.")
        return f"{IMAGE_ROLE_FOLDERS[role]}/{profile_id}"

    if entry.get("file") is not None:
        raise CatalogError(f"Catalog entry {where}: a profile has file or files, not both.")
    files = _parse_listed_files(entry, where, profile_id, _IMAGE_FILE, folder_of)
    if sorted(value["role"] for value in entry["files"]) != sorted(IMAGE_ROLE_FOLDERS):
        raise CatalogError(f"Catalog entry {where}: files needs one file for each of {', '.join(IMAGE_ROLE_FOLDERS)}.")
    return files


def _parse_profile(kind: str, index: int, item: object) -> Profile:
    """Returns the text or image profile of one catalog entry. Raises CatalogError naming the entry and the field that
    is wrong.

    Fields this tool does not use are ignored; the backend's validator (lyrveil.catalog) checks the whole entry.
    """
    entry, profile_id, where = _parse_head(kind, index, item)
    if kind == "image" and entry.get("files") is not None:
        files = _parse_image_files(entry, where, profile_id)
    else:
        name = _text_field(entry, where, "file")
        if not _FILE.match(name) or not name.endswith(KIND_EXTENSIONS[kind]):
            raise CatalogError(f"Catalog entry {where}: file {name!r} is not a valid {KIND_EXTENSIONS[kind]} name.")
        files = (_parse_file(entry, where, KIND_FOLDERS[kind], profile_id),)
    min_tier = _text_field(entry, where, "min_tier", "reduced")
    if min_tier not in TIERS:
        raise CatalogError(f"Catalog entry {where}: min_tier must be one of {', '.join(TIERS)}.")
    default_tiers = entry.get("default_tiers", [])
    if (
        not isinstance(default_tiers, list)
        or any(tier not in TIERS for tier in default_tiers)
        or len(set(default_tiers)) != len(default_tiers)
    ):
        raise CatalogError(f"Catalog entry {where}: default_tiers must list distinct tiers among {', '.join(TIERS)}.")
    return Profile(
        id=profile_id,
        kind=kind,
        display_name=_text_field(entry, where, "display_name", profile_id),
        files=files,
        license=_text_field(entry, where, "license"),
        license_url=_text_field(entry, where, "license_url"),
        min_tier=min_tier,
        default_tiers=tuple(default_tiers),
    )


def _parse_optional_profile(kind: str, index: int, item: object) -> Profile:
    """Returns the profile of one catalog entry of an optional kind, with all its files in `<kind>/<id>/`. It runs on
    every tier and is the default of none. Raises CatalogError like _parse_profile."""
    entry, profile_id, where = _parse_head(kind, index, item)
    if kind == SPEECH and entry.get("task") not in SPEECH_TASKS:
        raise CatalogError(f"Catalog entry {where}: task must be one of {', '.join(SPEECH_TASKS)}.")
    files = _parse_listed_files(entry, where, profile_id, _OPTIONAL_FILES[kind], lambda _value: f"{kind}/{profile_id}")
    if kind == VISION and len(files) != 1:
        raise CatalogError(f"Catalog entry {where}: files must hold exactly one file.")
    return Profile(
        id=profile_id,
        kind=kind,
        display_name=_text_field(entry, where, "display_name", profile_id),
        files=files,
        license=_text_field(entry, where, "license"),
        license_url=_text_field(entry, where, "license_url"),
        min_tier=TIERS[0],
        default_tiers=(),
    )


def load_catalog(path: Path) -> list[Profile]:
    """Returns the text profiles, then the image, the speech and the vision profiles of the catalog at path, in file
    order. A catalog without one of the lists has no profile of that kind.

    Raises CatalogError when the file is missing or unreadable, is not JSON with `schema_version` 1, or holds an
    invalid entry or a repeated identifier.
    """
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CatalogError(
            f"The model catalog {path} is not in the image. Rebuild the backend image with .\\setup.cmd -Rebuild."
        ) from None
    except OSError as error:
        raise CatalogError(f"The model catalog {path} could not be read: {error}") from error
    try:
        document = json.loads(text)
    except ValueError as error:
        raise CatalogError(f"The model catalog {path} is not valid JSON: {error}") from error
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise CatalogError(f"The model catalog {path} must be a JSON object with schema_version 1.")
    profiles: list[Profile] = []
    seen: set[str] = set()
    for kind in (*KIND_FOLDERS, *OPTIONAL_KINDS):
        entries = document.get(kind, [])
        if not isinstance(entries, list):
            raise CatalogError(f"The model catalog {path}: {kind} must be a list.")
        parse = _parse_optional_profile if kind in OPTIONAL_KINDS else _parse_profile
        for index, entry in enumerate(entries):
            profile = parse(kind, index, entry)
            if profile.id in seen:
                raise CatalogError(f"The model catalog {path} lists the profile {profile.id} twice.")
            seen.add(profile.id)
            profiles.append(profile)
    return profiles


def default_profiles(profiles: Sequence[Profile], tier: str) -> list[Profile]:
    """Returns the default text profile, then the default image profile, of tier.

    Raises CatalogError unless exactly one profile of each kind lists tier in `default_tiers`.
    """
    chosen: list[Profile] = []
    for kind in KIND_FOLDERS:
        matches = [profile for profile in profiles if profile.kind == kind and tier in profile.default_tiers]
        if len(matches) != 1:
            raise CatalogError(
                f"The catalog has {len(matches)} default {kind} profiles for the {tier} tier; exactly one is required."
            )
        chosen.append(matches[0])
    return chosen


def select_profiles(
    profiles: Sequence[Profile], tier: str, model_ids: Sequence[str], every: bool, kind: str | None = None
) -> list[Profile]:
    """Returns the profiles a command works on: model_ids in the given order without repeats, else every profile of the
    optional kind when one is given, else every profile allowed on tier, the optional ones included, when every is set,
    else the defaults of tier. Raises UnknownProfileError for an unknown identifier, and ToolError when the catalog has
    no profile of kind."""
    if model_ids:
        by_id = {profile.id: profile for profile in profiles}
        unknown = [model_id for model_id in model_ids if model_id not in by_id]
        if unknown:
            raise UnknownProfileError(
                f"Unknown profile {', '.join(unknown)}. scripts\\lyrveil.cmd models -List shows the catalog."
            )
        return [by_id[model_id] for model_id in dict.fromkeys(model_ids)]
    if kind is not None:
        chosen = [profile for profile in profiles if profile.kind == kind]
        if not chosen:
            raise ToolError(f"The catalog has no {kind} profile.")
        return chosen
    if every:
        return [profile for profile in profiles if TIERS.index(profile.min_tier) <= TIERS.index(tier)]
    return default_profiles(profiles, tier)


def load_records(root: Path) -> dict[str, Record]:
    """Returns the records of `.verified.json` under root, keyed by relative path.

    A missing, unreadable or damaged file, or a damaged entry, yields no record for it: that only costs a new hash,
    and never lets a file count as verified.
    """
    try:
        document = json.loads((root / VERIFIED_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    files = document.get("files") if isinstance(document, dict) else None
    if not isinstance(files, dict):
        return {}
    records: dict[str, Record] = {}
    for name, value in files.items():
        if not isinstance(value, dict):
            continue
        size, mtime_ns, digest = value.get("bytes"), value.get("mtime_ns"), value.get("sha256")
        if isinstance(size, int) and isinstance(mtime_ns, int) and isinstance(digest, str):
            records[str(name)] = Record(size=size, mtime_ns=mtime_ns, sha256=digest)
    return records


def save_records(root: Path, records: dict[str, Record]) -> None:
    """Replaces `.verified.json` under root with records, atomically, so a crash leaves the old or the new file."""
    document = {
        "schema_version": 1,
        "files": {
            name: {"bytes": record.size, "mtime_ns": record.mtime_ns, "sha256": record.sha256}
            for name, record in sorted(records.items())
        },
    }
    temporary = root / f"{VERIFIED_FILE}.tmp"
    temporary.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, root / VERIFIED_FILE)


def _remember(root: Path, file: ModelFile, records: dict[str, Record]) -> None:
    # Called only after the file's SHA-256 matched the catalog.
    info = (root / file.relative_path).stat()
    records[file.relative_path] = Record(size=info.st_size, mtime_ns=info.st_mtime_ns, sha256=file.sha256)


def file_state(root: Path, file: ModelFile, records: dict[str, Record]) -> str:
    """Returns the state of file under root without reading its content.

    STATE_VERIFIED only when a record holds the file's current size and modification time and the catalog's size and
    SHA-256; STATE_UNVERIFIED when the size is right but no such record exists; STATE_WRONG_SIZE or STATE_MISSING
    otherwise.
    """
    try:
        info = (root / file.relative_path).stat()
    except FileNotFoundError:
        return STATE_MISSING
    if info.st_size != file.size:
        return STATE_WRONG_SIZE
    expected = Record(size=file.size, mtime_ns=info.st_mtime_ns, sha256=file.sha256)
    return STATE_VERIFIED if records.get(file.relative_path) == expected else STATE_UNVERIFIED


def profile_state(root: Path, profile: Profile, records: dict[str, Record]) -> str:
    """Returns the state of profile's files together, without reading their content: the state they all share, else
    STATE_WRONG_SIZE when one has the wrong size, STATE_INCOMPLETE when one is missing, or STATE_UNVERIFIED."""
    states = {file_state(root, file, records) for file in profile.files}
    if len(states) == 1:
        return states.pop()
    if STATE_WRONG_SIZE in states:
        return STATE_WRONG_SIZE
    return STATE_INCOMPLETE if STATE_MISSING in states else STATE_UNVERIFIED


def sha256_of(path: Path, alive: Callable[[], None] = lambda: None) -> str:
    """Returns the SHA-256 of the file at path as lowercase hexadecimal. Calls alive after each CHUNK_BYTES, because a
    model takes many seconds."""
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(CHUNK_BYTES):
            digest.update(chunk)
            alive()
    return digest.hexdigest()


@contextlib.contextmanager
def volume_lock(root: Path) -> Iterator[None]:
    """Holds the lock of the models volume at root, or raises BusyError at once when another process has it. The
    containers share one kernel, so it works between them, and the kernel releases it when a process dies."""
    with (root / LOCK_FILE).open("a") as handle:
        if sys.platform != "win32":
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise BusyError(
                    "Another download, check or removal is working on the models, from the app or from this command."
                    " Wait for it, or pause it in the app, then try again."
                ) from None
        yield


def follow_https_redirects(open_once: Fetch, request: urllib.request.Request) -> Any:
    """Opens request with open_once and follows up to MAX_REDIRECTS redirects itself, each only to an HTTPS URL.

    open_once must not follow redirects: it raises urllib.error.HTTPError for a 3xx answer. Every request keeps the
    headers of the first one, Range included. Returns the first answer that is not a redirect. Raises DownloadError,
    before any connection to it, for a URL that is not HTTPS, and when the redirects do not end.
    """
    url = request.full_url
    headers = dict(request.header_items())
    for _ in range(MAX_REDIRECTS + 1):
        if urllib.parse.urlsplit(url).scheme.lower() != "https":
            raise DownloadError(f"Refused {url}: only HTTPS is allowed, also after a redirect.", CODE_REDIRECT_REFUSED)
        try:
            return open_once(urllib.request.Request(url, headers=headers))
        except urllib.error.HTTPError as error:
            location = error.headers.get("Location") if error.code in REDIRECT_STATUSES else None
            if not location:
                raise
            error.close()
            url = urllib.parse.urljoin(url, str(location))
    raise DownloadError(f"More than {MAX_REDIRECTS} redirects for {request.full_url}.", CODE_REDIRECT_REFUSED)


def build_fetch(ca_file: str | None) -> Fetch:
    """Returns a function that opens a request over HTTPS only, with certificate and host name verification.

    The opener has no handler for http, ftp, file or data URLs and none for redirects: follow_https_redirects follows
    them, only to HTTPS. ca_file, for tests, replaces the system trust store with one CA. Proxies come from the usual
    environment variables.
    """
    context = ssl.create_default_context(cafile=ca_file)
    opener = urllib.request.OpenerDirector()
    handlers: list[urllib.request.BaseHandler] = [
        urllib.request.ProxyHandler(),
        urllib.request.HTTPSHandler(context=context),
        urllib.request.HTTPDefaultErrorHandler(),
        urllib.request.HTTPErrorProcessor(),
        urllib.request.UnknownHandler(),
    ]
    for handler in handlers:
        opener.add_handler(handler)

    def open_once(request: urllib.request.Request) -> Any:
        return opener.open(request, timeout=TIMEOUT_SECONDS)

    return lambda request: follow_https_redirects(open_once, request)


def _range_start(value: str | None) -> int | None:
    match = _CONTENT_RANGE.match(value or "")
    return int(match.group(1)) if match else None


def _part_size(part: Path) -> int:
    try:
        return part.stat().st_size
    except FileNotFoundError:
        return 0


class _Progress:
    """Prints a line each time a download crosses another PROGRESS_STEP_PERCENT of its size."""

    def __init__(self, file: ModelFile, done: int) -> None:
        self._file = file
        self._next = (done * 100 // file.size) // PROGRESS_STEP_PERCENT * PROGRESS_STEP_PERCENT
        self._next += PROGRESS_STEP_PERCENT

    def update(self, done: int) -> None:
        percent = done * 100 // self._file.size
        if percent >= self._next:
            _out(f"  {self._file.label}: {percent}% of {_gb(self._file.size)}")
            self._next = percent // PROGRESS_STEP_PERCENT * PROGRESS_STEP_PERCENT + PROGRESS_STEP_PERCENT


def _open(file: ModelFile, request: urllib.request.Request, fetch: Fetch, part: Path, offset: int) -> Any:
    # Opens request and sorts its failures into resumable (_InterruptedError) and final (DownloadError) ones.
    try:
        return fetch(request)
    except urllib.error.HTTPError as error:
        error.close()
        if error.code == 416 and offset > 0:
            part.unlink(missing_ok=True)
            raise _InterruptedError(
                f"the server refused to resume at byte {offset}, so it starts again", CODE_SERVER_ERROR
            ) from error
        if error.code in RETRY_STATUSES:
            raise _InterruptedError(f"HTTP {error.code}", CODE_SERVER_ERROR) from error
        raise DownloadError(f"{file.label}: the server answered HTTP {error.code} for {file.url}.") from error
    except urllib.error.URLError as error:
        if isinstance(error.reason, ssl.SSLCertVerificationError):
            raise DownloadError(
                f"{file.label}: the TLS certificate could not be verified: {error.reason}.", CODE_CERTIFICATE_REFUSED
            ) from error
        raise _InterruptedError(str(error.reason)) from error
    except (HTTPException, OSError) as error:
        raise _InterruptedError(str(error) or type(error).__name__) from error


def _transfer_once(file: ModelFile, part: Path, fetch: Fetch, observe: Observe) -> None:
    """Appends the rest of file to part with one request, resuming at part's size with a Range header.

    Returns when the server sent the whole body it announced. Raises _InterruptedError when a retry can resume,
    MismatchError when the server sends more than the catalog's size, and DownloadError when it answers in a way a
    retry cannot fix. A server that ignores the range and answers 200 restarts the file from its first byte.
    """
    offset = _part_size(part)
    if offset > file.size:
        part.unlink()
        offset = 0
    if offset == file.size:
        return
    request = urllib.request.Request(file.url, headers={"User-Agent": USER_AGENT, "Accept-Encoding": "identity"})
    if offset > 0:
        request.add_header("Range", f"bytes={offset}-")
    response = _open(file, request, fetch, part, offset)
    with response:
        status = int(response.status)
        if status == 206:
            start = _range_start(response.headers.get("Content-Range"))
            if start != offset:
                # It would answer the same to the next request for the rest, so that one asks for the whole file.
                part.unlink(missing_ok=True)
                raise _InterruptedError(
                    f"the server resumed at byte {start}, not at byte {offset}, so it starts again", CODE_SERVER_ERROR
                )
            mode = "ab"
        elif status == 200:
            offset, mode = 0, "wb"
        else:
            raise DownloadError(f"{file.label}: unexpected HTTP status {status} for {file.url}.")
        length = response.headers.get("Content-Length")
        announced = int(length) if length and length.isdigit() else None
        received = 0
        progress = _Progress(file, offset)
        with part.open(mode) as sink:
            while True:
                try:
                    chunk = response.read(CHUNK_BYTES)
                except (HTTPException, OSError) as error:
                    raise _InterruptedError(str(error) or type(error).__name__) from error
                if not chunk:
                    break
                if offset + received + len(chunk) > file.size:
                    raise MismatchError(f"{file.label}: the server sent more than the catalog's {file.size} bytes.")
                sink.write(chunk)
                received += len(chunk)
                progress.update(offset + received)
                observe(file, DOWNLOADING, offset + received)
    # http.client returns an empty read when the connection closes early, so the announced length is checked here.
    if announced is not None and received < announced:
        raise _InterruptedError(f"the connection closed at byte {offset + received} of {file.size}")


def _digest(path: Path, file: ModelFile, observe: Observe) -> str:
    # The SHA-256 of path, which holds the content of file, while observe hears that it is being checked.
    return sha256_of(path, lambda: observe(file, CHECKING, file.size))


def download_file(
    file: ModelFile,
    root: Path,
    fetch: Fetch,
    *,
    sleep: Callable[[float], None] = time.sleep,
    retries: int = RETRIES,
    retry_delay: float = RETRY_DELAY_SECONDS,
    observe: Observe = _nobody,
) -> None:
    """Downloads file into `<file>.part` under root, checks it, and moves it to its final name, telling observe.

    On return the file is at its final path with the catalog's size and SHA-256; an older file there is replaced in one
    rename. An interrupted transfer is resumed with a Range request up to `retries` times, `retry_delay` seconds apart.
    Raises MismatchError (status 4) when the size or SHA-256 differ, ConnectionLostError when the retries are over, and
    DownloadError or OSError for other failures. A mismatch and a failure of the volume, such as a full disk, delete the
    `.part` file. Whatever the server or the network did leaves it, as a signal does, and the next run resumes from it:
    no byte of it was wrong, and it can be gigabytes.
    """
    final = root / file.relative_path
    part = final.with_name(final.name + PART_SUFFIX)
    final.parent.mkdir(parents=True, exist_ok=True)
    try:
        attempt = 0
        while True:
            try:
                _transfer_once(file, part, fetch, observe)
                break
            except _InterruptedError as error:
                if attempt >= retries:
                    raise ConnectionLostError(
                        f"{file.label}: {error}. Gave up after {retries} retries. The next download goes on from byte"
                        f" {_part_size(part)}.",
                        error.code,
                    ) from error
                attempt += 1
                _out(
                    f"  {file.label}: {error}. Retry {attempt} of {retries} in {retry_delay:g} s,"
                    f" resuming at byte {_part_size(part)}."
                )
                sleep(retry_delay)
        size = _part_size(part)
        if size != file.size:
            raise MismatchError(f"{file.label}: the file has {size} bytes, the catalog says {file.size}.")
        _out(f"  {file.label}: checking SHA-256")
        digest = _digest(part, file, observe)
        if digest != file.sha256:
            raise MismatchError(f"{file.label}: SHA-256 {digest} differs from the catalog's {file.sha256}.")
        # The final name says that the content was checked, so it must not reach the disk before the content.
        with part.open("r+b") as written:
            os.fsync(written.fileno())
        os.replace(part, final)
    except (MismatchError, OSError):
        # _transfer_once turns the failures of the connection into errors of its own, so an OSError is of the volume.
        part.unlink(missing_ok=True)
        raise


def _part_path(root: Path, file: ModelFile) -> Path:
    return root / f"{file.relative_path}{PART_SUFFIX}"


def _partial_bytes(root: Path, profile: Profile) -> int:
    # What unfinished downloads left of the profile's files.
    return sum(_part_size(_part_path(root, file)) for file in profile.files)


def _profile_json(profile: Profile, tier: str, state: str, partial_bytes: int) -> dict[str, Any]:
    return {
        "id": profile.id,
        "kind": profile.kind,
        "display_name": profile.display_name,
        "file": profile.location,
        "bytes": profile.size,
        "license": profile.license,
        "license_url": profile.license_url,
        "min_tier": profile.min_tier,
        "above_tier": TIERS.index(profile.min_tier) > TIERS.index(tier),
        "state": state,
        "partial_bytes": partial_bytes,
    }


def command_plan(args: argparse.Namespace, context: Context) -> int:
    """Prints, as one JSON object, the tier, the identifiers of its default profiles and the chosen profiles with their
    licenses and states. Reads only, and opens no connection."""
    profiles = load_catalog(context.catalog_path)
    chosen = select_profiles(profiles, args.tier, args.model, args.all, args.kind)
    records = load_records(context.root)
    states = [profile_state(context.root, profile, records) for profile in chosen]
    document = {
        "tier": args.tier,
        "defaults": [profile.id for profile in default_profiles(profiles, args.tier)],
        "profiles": [
            _profile_json(profile, args.tier, state, _partial_bytes(context.root, profile))
            for profile, state in zip(chosen, states, strict=True)
        ],
    }
    print(json.dumps(document), flush=True)
    return EXIT_OK


def command_download(args: argparse.Namespace, context: Context) -> int:
    """Downloads the files of the chosen profiles that are not verified yet, after the licenses were accepted, as
    download_profiles does. Returns 5, changing nothing, when they were not."""
    if not args.accept_licenses:
        _err("No model was downloaded: the licenses of the chosen profiles were not accepted (docs/licensing.md).")
        return EXIT_DECLINED
    profiles = load_catalog(context.catalog_path)
    chosen = select_profiles(profiles, args.tier, args.model, args.all, args.kind)
    with volume_lock(context.root):
        download_profiles(chosen, context)
    return EXIT_OK


def download_profiles(chosen: Sequence[Profile], context: Context, observe: Observe = _nobody) -> None:
    """Downloads the files of the chosen profiles that are not verified yet, in order, telling observe. The caller
    holds the lock of the volume.

    A present file of the right size is hashed first and kept when it matches. Raises NoSpaceError, before any
    download, when the files to fetch need more space than the volume has free, and what download_file raises at the
    first file that fails. Each verified file is recorded in `.verified.json` at once, so a later run skips it.
    """
    root = context.root
    records = load_records(root)
    pending: list[ModelFile] = []
    for file in (file for profile in chosen for file in profile.files):
        state = file_state(root, file, records)
        if state == STATE_VERIFIED:
            _out(f"  {file.label}: present and verified, skipped")
            observe(file, READY, file.size)
            continue
        if state == STATE_UNVERIFIED:
            _out(f"  {file.label}: present, checking SHA-256")
            if _digest(root / file.relative_path, file, observe) == file.sha256:
                _remember(root, file, records)
                save_records(root, records)
                _out(f"  {file.label}: verified, skipped")
                observe(file, READY, file.size)
                continue
            _out(f"  {file.label}: SHA-256 differs from the catalog, downloading it again")
        observe(file, WAITING, min(_part_size(_part_path(root, file)), file.size))
        pending.append(file)
    if not pending:
        _out("Every chosen model file is present and verified.")
        return

    required = sum(file.size - min(_part_size(_part_path(root, file)), file.size) for file in pending)
    free = shutil.disk_usage(root).free
    _out(f"Space required: {_gb(required)}. Free in the models volume: {_gb(free)}.")
    if required > free:
        raise NoSpaceError(required, free)

    fetch = context.fetch_factory()
    for file in pending:
        _out(f"Downloading {file.label} ({_gb(file.size)}) to {file.relative_path}")
        observe(file, DOWNLOADING, min(_part_size(_part_path(root, file)), file.size))
        download_file(file, root, fetch, sleep=context.sleep, retry_delay=context.retry_delay, observe=observe)
        _remember(root, file, records)
        save_records(root, records)
        _out(f"  {file.label}: downloaded and verified")
        observe(file, READY, file.size)
    _out("Downloads complete.")


def command_list(args: argparse.Namespace, context: Context) -> int:
    """Prints every catalog profile with its kind, size, local state and license, and marks the defaults of the tier
    and the profiles above it. Reads only."""
    profiles = load_catalog(context.catalog_path)
    records = load_records(context.root)
    _out(f"Model catalog {context.catalog_path}, {args.tier} tier:")
    for profile in profiles:
        notes = []
        if args.tier in profile.default_tiers:
            notes.append("default")
        if TIERS.index(profile.min_tier) > TIERS.index(args.tier):
            notes.append(f"needs the {profile.min_tier} tier")
        if profile.kind in OPTIONAL_KINDS:
            notes.append("optional")
        if partial := _partial_bytes(context.root, profile):
            notes.append(f"{_gb(partial)} of an unfinished download")
        state = STATE_TEXT[profile_state(context.root, profile, records)]
        note = f" ({', '.join(notes)})" if notes else ""
        _out(f"  {profile.id:<26} {profile.kind:<6} {_gb(profile.size):>9}  {state:<22} {profile.license}{note}")
    return EXIT_OK


def command_verify(_args: argparse.Namespace, context: Context) -> int:
    """Recomputes the SHA-256 of every present catalog file and rewrites `.verified.json` with the results.

    Returns 4 when any present file differs from the catalog; that file loses its record and is kept for the user to
    replace. Missing files are reported and lose their records, but are no failure.
    """
    profiles = load_catalog(context.catalog_path)
    with volume_lock(context.root):
        return _verify(profiles, context.root)


def _verify(profiles: Sequence[Profile], root: Path) -> int:
    records = load_records(root)
    failures = 0
    present = 0
    listed = [(profile.id, file) for profile in profiles for file in profile.files]
    for profile_id, file in listed:
        path = root / file.relative_path
        if not path.is_file():
            records.pop(file.relative_path, None)
            continue
        present += 1
        _out(f"  {file.label}: checking SHA-256 of {file.relative_path}")
        if path.stat().st_size == file.size and sha256_of(path) == file.sha256:
            _remember(root, file, records)
            _out(f"  {file.label}: verified")
        else:
            records.pop(file.relative_path, None)
            failures += 1
            _err(
                f"FAILURE  {file.label}: {file.relative_path} differs from the catalog. Download it again with"
                f" scripts\\lyrveil.cmd models -Model {profile_id}"
            )
    save_records(root, records)
    if present == 0:
        _out("No model file of the catalog is present.")
    return EXIT_INVALID_FILE if failures else EXIT_OK


def command_remove(args: argparse.Namespace, context: Context) -> int:
    """Deletes the files of one profile, and their `.part` files, and forgets their records. The caller decides whether
    the profile may be removed; this command does not ask. A profile with no file succeeds and changes nothing."""
    profiles = load_catalog(context.catalog_path)
    (profile,) = select_profiles(profiles, TIERS[-1], [args.profile], every=False)
    with volume_lock(context.root):
        removed = _delete_files(context.root, profile)
    _out(f"{profile.id}: {profile.location} deleted" if removed else f"{profile.id}: no file to delete")
    return EXIT_OK


def _delete_files(root: Path, profile: Profile) -> bool:
    """Deletes the files of profile, finished or not, forgets their records, and returns whether there was one. The
    caller holds the lock of the volume."""
    records = load_records(root)
    removed = False
    for file in profile.files:
        for path in (root / file.relative_path, _part_path(root, file)):
            if path.is_file():
                path.unlink()
                removed = True
        if records.pop(file.relative_path, None) is not None:
            save_records(root, records)
    if profile.kind in OPTIONAL_KINDS:
        # The folder is this profile's own. It stays when it holds a file the catalog does not name. The folders of an
        # image profile always stay: ComfyUI cannot list its models again when a folder that it has read is gone.
        with contextlib.suppress(OSError):
            (root / profile.kind / profile.id).rmdir()
    return removed


@dataclass(frozen=True)
class AppRequest:
    """What the app asks: ACTION_DOWNLOAD, or ACTION_DISCARD for what an unfinished download left, of some profiles of
    the catalog. `id` names the request in the progress file."""

    id: str
    action: str
    profile_ids: tuple[str, ...]


def read_request(path: Path) -> AppRequest:
    """Returns the app's request at path. Raises ToolError when it is missing, unreadable, longer than
    MAX_REQUEST_BYTES or not of the documented form (ADR 0107). It can carry nothing but identifiers: every address,
    path, size and hash comes from the catalog of the image."""
    try:
        with path.open("rb") as source:
            raw = source.read(MAX_REQUEST_BYTES + 1)
        document = json.loads(raw) if len(raw) <= MAX_REQUEST_BYTES else None
    except (OSError, ValueError, RecursionError):
        document = None
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise ToolError("There is no valid request of the app.")
    request_id, action, listed = (document.get(name) for name in ("request_id", "action", "profiles"))
    if (
        not isinstance(request_id, str)
        or not _REQUEST_ID.fullmatch(request_id)
        or action not in (ACTION_DOWNLOAD, ACTION_DISCARD)
        or not isinstance(listed, list)
        or not 1 <= len(listed) <= MAX_REQUEST_PROFILES
        or not all(isinstance(item, str) and _ID.fullmatch(item) for item in listed)
    ):
        raise ToolError("The request of the app is not valid.")
    return AppRequest(id=request_id, action=action, profile_ids=tuple(listed))


class ProgressFile:
    """How far the request request_id is, in PROGRESS_FILE under root: written whole at the start, then at most once in
    PROGRESS_INTERVAL_SECONDS of clock, and at the end. It holds identifiers, byte counts and codes, nothing else."""

    def __init__(self, root: Path, request_id: str, clock: Callable[[], float]) -> None:
        self._root = root
        self._request_id = request_id
        self._clock = clock
        self._profiles: tuple[Profile, ...] = ()
        # The state and the bytes of each file, by path.
        self._files: dict[str, tuple[str, int]] = {}
        self._written_at = 0.0

    def start(self, profiles: Sequence[Profile]) -> None:
        """Says that the work on profiles began."""
        self._profiles = tuple(profiles)
        self._files = {file.relative_path: (WAITING, 0) for profile in profiles for file in profile.files}
        self._write("running")

    def observe(self, file: ModelFile, state: str, done: int) -> None:
        """Notes the state of file: an Observe."""
        self._files[file.relative_path] = (state, done)
        if self._clock() - self._written_at >= PROGRESS_INTERVAL_SECONDS:
            self._write("running")

    def finish(self, state: str, error: ToolError | None = None) -> None:
        """Writes the last state of the request, with the code of error."""
        if error is not None:
            # A file that was not the right one is deleted, so what is there counts, not what arrived.
            for file in (file for profile in self._profiles for file in profile.files):
                last, _ = self._files[file.relative_path]
                if last != READY:
                    self._files[file.relative_path] = (last, _part_size(_part_path(self._root, file)))
        self._write(state, error)

    def _profile(self, profile: Profile, failed: bool) -> dict[str, Any]:
        files = [self._files[file.relative_path] for file in profile.files]
        states = {state for state, _ in files}
        if states == {READY}:
            state = READY
        elif CHECKING in states:
            state = CHECKING
        else:
            state = WAITING if states == {WAITING} else DOWNLOADING
        if failed and state in (CHECKING, DOWNLOADING):
            state = FAILED
        return {
            "id": profile.id,
            "state": state,
            "done_bytes": sum(done for _, done in files),
            "total_bytes": profile.size,
        }

    def _write(self, state: str, error: ToolError | None = None) -> None:
        document: dict[str, Any] = {
            "schema_version": 1,
            "request_id": self._request_id,
            "state": state,
            "error": None if error is None else error.code,
            "profiles": [self._profile(profile, error is not None) for profile in self._profiles],
        }
        if isinstance(error, NoSpaceError):
            document |= {"required_bytes": error.required, "free_bytes": error.free}
        temporary = self._root / f"{PROGRESS_FILE}.tmp"
        temporary.write_text(json.dumps(document) + "\n", encoding="utf-8")
        os.replace(temporary, self._root / PROGRESS_FILE)
        self._written_at = self._clock()


def discard_profile(root: Path, profile: Profile) -> None:
    """Deletes what an unfinished download of profile left: the `.part` files, and of a profile with several files that
    is not whole also the finished ones, which are of no use alone. A whole profile stays. The caller holds the lock."""
    for file in profile.files:
        _part_path(root, file).unlink(missing_ok=True)
    whole = {STATE_VERIFIED, STATE_UNVERIFIED}
    if len(profile.files) > 1 and profile_state(root, profile, load_records(root)) not in whole:
        _delete_files(root, profile)


def command_requested(_args: argparse.Namespace, context: Context) -> int:
    """Does what the app's request file asks, and writes how far it is in the progress file (ADR 0107).

    The app accepted the licenses with the user before it wrote the request. A stop of the container can come at any
    moment: the `.part` file stays, and the next request resumes it. Every other end is in the progress file, with the
    code of the failure, except a request that cannot be read, which has no identifier to answer to.
    """
    request = read_request(context.request_path)
    progress = ProgressFile(context.root, request.id, context.clock)
    try:
        chosen = select_profiles(load_catalog(context.catalog_path), TIERS[-1], request.profile_ids, every=False)
        with volume_lock(context.root):
            progress.start(chosen)
            if request.action == ACTION_DISCARD:
                for profile in chosen:
                    discard_profile(context.root, profile)
            else:
                download_profiles(chosen, context, progress.observe)
    except (ToolError, OSError) as error:
        failure = error if isinstance(error, ToolError) else _storage_failure(error)
        # Without room for this small file the app sees a container that ended early, and offers to go on.
        with contextlib.suppress(OSError):
            progress.finish(FAILED, failure)
        raise failure from None
    progress.finish("discarded" if request.action == ACTION_DISCARD else "completed")
    return EXIT_OK


def _storage_failure(error: OSError) -> ToolError:
    failure = ToolError(f"The models volume could not be used: {error.strerror or type(error).__name__}.")
    if error.errno == errno.ENOSPC:
        failure.code = CODE_NO_SPACE
    return failure


class _Parser(argparse.ArgumentParser):
    # argparse exits with 2 on a usage error, which docs/operations.md reserves for a failed preflight.
    def error(self, message: str) -> NoReturn:
        raise ToolError(f"{self.prog}: {message}")


def _parser() -> _Parser:
    parser = _Parser(prog="lyrveil.tools.models", description="Model files of the catalog in the models volume.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, handler in (("plan", command_plan), ("download", command_download)):
        command = commands.add_parser(name)
        command.add_argument("--tier", choices=TIERS, required=True)
        choice = command.add_mutually_exclusive_group()
        choice.add_argument("--model", action="append", default=[], metavar="ID")
        choice.add_argument("--all", action="store_true")
        for kind in OPTIONAL_KINDS:
            choice.add_argument(f"--{kind}", dest="kind", action="store_const", const=kind)
        if name == "download":
            command.add_argument("--accept-licenses", action="store_true")
        command.set_defaults(handler=handler)
    listing = commands.add_parser("list")
    listing.add_argument("--tier", choices=TIERS, required=True)
    listing.set_defaults(handler=command_list)
    commands.add_parser("verify").set_defaults(handler=command_verify)
    removal = commands.add_parser("remove")
    removal.add_argument("profile", metavar="ID")
    removal.set_defaults(handler=command_remove)
    commands.add_parser("requested").set_defaults(handler=command_requested)
    return parser


def run(argv: Sequence[str], context: Context) -> int:
    """Runs the command in argv and returns its exit status. A ToolError is printed as a FAILURE line."""
    try:
        args = _parser().parse_args(list(argv))
        handler: Callable[[argparse.Namespace, Context], int] = args.handler
        return handler(args, context)
    except ToolError as error:
        _err(f"FAILURE  {error}")
        return error.status


def main() -> int:
    """Runs the command of the process arguments on `/models`, with the catalog of the image."""
    catalog = Path(os.environ.get(CATALOG_ENV) or DEFAULT_CATALOG)
    ca_file = os.environ.get(CA_FILE_ENV) or None
    context = Context(root=DEFAULT_ROOT, catalog_path=catalog, fetch_factory=lambda: build_fetch(ca_file))
    return run(sys.argv[1:], context)


if __name__ == "__main__":
    sys.exit(main())
