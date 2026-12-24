"""Tests the model download tool of docs/operations.md (Model downloads) with scripted HTTP answers and no network."""

import ast
import email.message
import hashlib
import io
import json
import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from lyrveil.tools import models as models_tool
from lyrveil.tools.models import (
    EXIT_DECLINED,
    EXIT_INVALID_FILE,
    CatalogError,
    Context,
    DownloadError,
    MismatchError,
    ModelFile,
    default_profiles,
    download_file,
    follow_https_redirects,
    load_catalog,
    load_records,
    run,
)

# Larger than two read chunks of 1 MiB, so a transfer needs several reads.
CONTENT = bytes(range(256)) * 9000
OTHER = b"checkpoint" * 1000


class FakeResponse:
    """An HTTP answer with the attributes the tool reads: status, headers, read() and the context manager."""

    def __init__(self, status: int, body: bytes, headers: dict[str, str]) -> None:
        self.status = status
        self.headers = headers
        self._body = io.BytesIO(body)

    def read(self, size: int) -> bytes:
        return self._body.read(size)

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *_: object) -> None:
        return None


def serve(content: bytes) -> Callable[[urllib.request.Request], FakeResponse]:
    def fetch(_request: urllib.request.Request) -> FakeResponse:
        return FakeResponse(200, content, {"Content-Length": str(len(content))})

    return fetch


def no_network() -> Callable[[urllib.request.Request], Any]:
    raise AssertionError("no request was expected")


def no_sleep(_seconds: float) -> None:
    raise AssertionError("no retry was expected")


def make_file(content: bytes = CONTENT, *, size: int | None = None, sha256: str | None = None) -> ModelFile:
    return ModelFile(
        label="test-model",
        relative_path="llm/model.gguf",
        url="https://models.example/model.gguf",
        size=len(content) if size is None else size,
        sha256=hashlib.sha256(content).hexdigest() if sha256 is None else sha256,
    )


def redirect(url: str, location: str) -> urllib.error.HTTPError:
    headers = email.message.Message()
    headers["Location"] = location
    return urllib.error.HTTPError(url, 302, "Found", headers, io.BytesIO(b""))


def catalog_entry(profile_id: str, file_name: str, content: bytes, **fields: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": profile_id,
        "display_name": profile_id,
        "file": file_name,
        "url": f"https://models.example/{file_name}",
        "bytes": len(content),
        "sha256": hashlib.sha256(content).hexdigest(),
        "license": "Apache-2.0",
        "license_url": "https://example.org/license",
        "min_tier": "reduced",
        "default_tiers": ["reduced", "target"],
    }
    entry.update(fields)
    return entry


def speech_entry(profile_id: str, task: str, files: dict[str, bytes], **fields: Any) -> dict[str, Any]:
    entry: dict[str, Any] = {
        "id": profile_id,
        "display_name": profile_id,
        "task": task,
        "license": "Voice-License",
        "license_url": "https://example.org/voice",
        "files": [
            {
                "file": name,
                "url": f"https://models.example/{name}",
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            for name, content in files.items()
        ],
    }
    entry.update(fields)
    return entry


def image_files_entry(profile_id: str, files: dict[str, tuple[str, bytes]], **fields: Any) -> dict[str, Any]:
    """An image profile with several files: a (name, content) for each role."""
    entry = catalog_entry(profile_id, "", b"", default_tiers=[], **fields)
    for name in ("file", "url", "bytes", "sha256"):
        del entry[name]
    entry["files"] = [
        {
            "role": role,
            "file": name,
            "url": f"https://models.example/split/{name}",
            "bytes": len(content),
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        for role, (name, content) in files.items()
    ]
    return entry


def write_catalog(
    path: Path, text: list[dict[str, Any]], image: list[dict[str, Any]], speech: list[dict[str, Any]] | None = None
) -> Path:
    document: dict[str, Any] = {"schema_version": 1, "text": text, "image": image}
    if speech is not None:
        document["speech"] = speech
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


@pytest.fixture
def context(tmp_path: Path) -> Context:
    root = tmp_path / "models"
    root.mkdir()
    catalog = write_catalog(
        tmp_path / "catalog.json",
        [catalog_entry("text-model", "text.gguf", CONTENT)],
        [catalog_entry("image-model", "image.safetensors", OTHER)],
    )
    return Context(root=root, catalog_path=catalog, fetch_factory=no_network, sleep=no_sleep)


# The files of the two speech profiles of `speech_context`, by name.
SPEECH_FILES = {"words.gguf": b"w" * 5000, "graph.onnx": b"g" * 7000, "voice.bin": b"v" * 300, "tts.json": b"{}"}


@pytest.fixture
def speech_context(context: Context) -> Context:
    """The catalog of `context` with a transcription profile of one file and a speech profile of three."""
    words, *voice = SPEECH_FILES
    write_catalog(
        context.catalog_path,
        [catalog_entry("text-model", "text.gguf", CONTENT)],
        [catalog_entry("image-model", "image.safetensors", OTHER)],
        [
            speech_entry("words-model", "transcription", {words: SPEECH_FILES[words]}),
            speech_entry("voice-model", "speech", {name: SPEECH_FILES[name] for name in voice}),
        ],
    )
    return context


def answering(context: Context, files: dict[str, bytes], requested: list[str]) -> Context:
    """Returns context with a server that has `files` by the last part of their URL, and notes each name asked for."""

    def fetch(request: urllib.request.Request) -> FakeResponse:
        name = request.full_url.rsplit("/", 1)[1]
        requested.append(name)
        return FakeResponse(200, files[name], {"Content-Length": str(len(files[name]))})

    return Context(root=context.root, catalog_path=context.catalog_path, fetch_factory=lambda: fetch, sleep=no_sleep)


def test_an_interrupted_download_resumes_with_a_range_request(tmp_path: Path) -> None:
    half = len(CONTENT) // 2
    ranges: list[str | None] = []

    def fetch(request: urllib.request.Request) -> FakeResponse:
        ranges.append(request.get_header("Range"))
        if len(ranges) == 1:
            # The connection closes after half of the announced body.
            return FakeResponse(200, CONTENT[:half], {"Content-Length": str(len(CONTENT))})
        headers = {"Content-Length": str(len(CONTENT) - half), "Content-Range": f"bytes {half}-{len(CONTENT) - 1}/*"}
        return FakeResponse(206, CONTENT[half:], headers)

    delays: list[float] = []
    download_file(make_file(), tmp_path, fetch, sleep=delays.append)

    assert ranges == [None, f"bytes={half}-"]
    assert delays == [5.0]
    assert (tmp_path / "llm" / "model.gguf").read_bytes() == CONTENT
    assert not (tmp_path / "llm" / "model.gguf.part").exists()


def test_a_part_file_left_by_an_interruption_is_resumed(tmp_path: Path) -> None:
    part = tmp_path / "llm" / "model.gguf.part"
    part.parent.mkdir(parents=True)
    part.write_bytes(CONTENT[:1000])

    def fetch(request: urllib.request.Request) -> FakeResponse:
        assert request.get_header("Range") == "bytes=1000-"
        headers = {"Content-Length": str(len(CONTENT) - 1000), "Content-Range": f"bytes 1000-{len(CONTENT) - 1}/*"}
        return FakeResponse(206, CONTENT[1000:], headers)

    download_file(make_file(), tmp_path, fetch, sleep=no_sleep)
    assert (tmp_path / "llm" / "model.gguf").read_bytes() == CONTENT


@pytest.mark.parametrize(
    "file",
    [
        make_file(sha256="0" * 64),
        make_file(size=len(CONTENT) + 10),
        make_file(size=len(CONTENT) - 10),
    ],
    ids=["hash", "larger-size", "smaller-size"],
)
def test_a_size_or_hash_mismatch_keeps_nothing(tmp_path: Path, file: ModelFile) -> None:
    with pytest.raises(MismatchError) as caught:
        download_file(file, tmp_path, serve(CONTENT), sleep=no_sleep)
    assert caught.value.status == EXIT_INVALID_FILE
    assert list((tmp_path / "llm").iterdir()) == []


def test_exhausted_retries_fail_and_delete_the_part_file(tmp_path: Path) -> None:
    calls: list[int] = []

    def fetch(_request: urllib.request.Request) -> FakeResponse:
        calls.append(1)
        if len(calls) == 1:
            return FakeResponse(200, CONTENT[:10], {"Content-Length": str(len(CONTENT))})
        raise urllib.error.URLError(ConnectionRefusedError("refused"))

    delays: list[float] = []
    with pytest.raises(DownloadError, match="Gave up after 5 retries"):
        download_file(make_file(), tmp_path, fetch, sleep=delays.append)
    assert len(calls) == 6
    assert delays == [5.0] * 5
    assert list((tmp_path / "llm").iterdir()) == []


def test_redirects_are_followed_only_to_https() -> None:
    opened: list[str] = []

    def open_once(request: urllib.request.Request) -> FakeResponse:
        opened.append(request.full_url)
        if request.full_url == "https://a.example/file":
            raise redirect(request.full_url, "https://b.example/file")
        raise redirect(request.full_url, "http://c.example/file")

    with pytest.raises(DownloadError, match="only HTTPS"):
        follow_https_redirects(open_once, urllib.request.Request("https://a.example/file"))
    assert opened == ["https://a.example/file", "https://b.example/file"]


def test_a_redirect_keeps_the_range_header() -> None:
    seen: list[tuple[str, str | None]] = []
    answer = FakeResponse(206, b"", {})

    def open_once(request: urllib.request.Request) -> FakeResponse:
        seen.append((request.full_url, request.get_header("Range")))
        if len(seen) == 1:
            raise redirect(request.full_url, "/resolved/file")
        return answer

    request = urllib.request.Request("https://a.example/file", headers={"Range": "bytes=5-"})
    assert follow_https_redirects(open_once, request) is answer
    assert seen == [("https://a.example/file", "bytes=5-"), ("https://a.example/resolved/file", "bytes=5-")]


def test_a_plain_http_url_is_refused_before_any_request() -> None:
    def open_once(_request: urllib.request.Request) -> FakeResponse:
        raise AssertionError("no request was expected")

    with pytest.raises(DownloadError, match="only HTTPS"):
        follow_https_redirects(open_once, urllib.request.Request("http://a.example/file"))


def test_no_download_starts_without_license_acceptance(context: Context, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["download", "--tier", "target"], context) == EXIT_DECLINED
    assert "licenses" in capsys.readouterr().err
    assert list(context.root.iterdir()) == []


def test_the_defaults_are_downloaded_once_then_skipped(context: Context, capsys: pytest.CaptureFixture[str]) -> None:
    files = {"text.gguf": CONTENT, "image.safetensors": OTHER}

    def fetch(request: urllib.request.Request) -> FakeResponse:
        content = files[request.full_url.rsplit("/", 1)[1]]
        return FakeResponse(200, content, {"Content-Length": str(len(content))})

    downloading = Context(root=context.root, catalog_path=context.catalog_path, fetch_factory=lambda: fetch)
    assert run(["download", "--tier", "target", "--accept-licenses"], downloading) == 0
    assert (context.root / "llm" / "text.gguf").read_bytes() == CONTENT
    assert (context.root / "image" / "checkpoints" / "image.safetensors").read_bytes() == OTHER
    assert set(load_records(context.root)) == {"llm/text.gguf", "image/checkpoints/image.safetensors"}
    capsys.readouterr()

    # The second run opens no connection: both files are recorded in .verified.json with their size and time.
    assert run(["download", "--tier", "target", "--accept-licenses"], context) == 0
    assert capsys.readouterr().out.count("present and verified, skipped") == 2


def test_verify_reports_a_changed_file_and_forgets_it(context: Context, capsys: pytest.CaptureFixture[str]) -> None:
    text = context.root / "llm" / "text.gguf"
    text.parent.mkdir(parents=True)
    text.write_bytes(CONTENT)
    assert run(["verify"], context) == 0
    assert "llm/text.gguf" in load_records(context.root)

    text.write_bytes(bytes(reversed(CONTENT)))
    assert run(["verify"], context) == EXIT_INVALID_FILE
    assert "differs from the catalog" in capsys.readouterr().err
    assert load_records(context.root) == {}
    assert text.exists()


def test_plan_reports_states_and_defaults(context: Context, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["plan", "--tier", "reduced", "--model", "image-model"], context) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["defaults"] == ["text-model", "image-model"]
    assert [(item["id"], item["state"], item["file"]) for item in plan["profiles"]] == [
        ("image-model", "missing", "image/checkpoints/image.safetensors")
    ]


def test_remove_deletes_the_file_and_its_record(context: Context) -> None:
    text = context.root / "llm" / "text.gguf"
    text.parent.mkdir(parents=True)
    text.write_bytes(CONTENT)
    assert run(["verify"], context) == 0
    assert run(["remove", "text-model"], context) == 0
    assert not text.exists()
    assert load_records(context.root) == {}


def test_the_speech_profiles_are_downloaded_only_when_asked(
    speech_context: Context, capsys: pytest.CaptureFixture[str]
) -> None:
    # The defaults of a tier stay the text and the image model, and nothing else is requested.
    asked: list[str] = []
    everything = {"text.gguf": CONTENT, "image.safetensors": OTHER, **SPEECH_FILES}
    context = answering(speech_context, everything, asked)
    assert run(["download", "--tier", "target", "--accept-licenses"], context) == 0
    assert asked == ["text.gguf", "image.safetensors"]
    assert not (context.root / "speech").exists()

    asked.clear()
    assert run(["download", "--tier", "target", "--speech"], context) == EXIT_DECLINED
    assert asked == []
    assert run(["download", "--tier", "target", "--speech", "--accept-licenses"], context) == 0
    assert asked == list(SPEECH_FILES)
    assert (context.root / "speech/words-model/words.gguf").read_bytes() == SPEECH_FILES["words.gguf"]
    assert (context.root / "speech/voice-model/voice.bin").read_bytes() == SPEECH_FILES["voice.bin"]
    assert {name for name in load_records(context.root) if name.startswith("speech/")} == {
        "speech/words-model/words.gguf",
        "speech/voice-model/graph.onnx",
        "speech/voice-model/voice.bin",
        "speech/voice-model/tts.json",
    }

    asked.clear()
    assert run(["download", "--tier", "target", "--all", "--accept-licenses"], context) == 0
    assert asked == []


def test_a_speech_profile_downloads_only_the_files_it_lacks(
    speech_context: Context, capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []
    context = answering(speech_context, SPEECH_FILES, asked)
    present = context.root / "speech/voice-model/graph.onnx"
    present.parent.mkdir(parents=True)
    present.write_bytes(SPEECH_FILES["graph.onnx"])

    def state() -> str:
        capsys.readouterr()
        assert run(["plan", "--tier", "target", "--model", "voice-model"], context) == 0
        (item,) = json.loads(capsys.readouterr().out)["profiles"]
        assert (item["file"], item["bytes"], item["license"]) == ("speech/voice-model", 7302, "Voice-License")
        return str(item["state"])

    assert state() == "incomplete"
    assert run(["download", "--tier", "target", "--model", "voice-model", "--accept-licenses"], context) == 0
    assert asked == ["voice.bin", "tts.json"]
    assert state() == "verified"

    present.write_bytes(b"short")
    assert state() == "wrong_size"
    present.write_bytes(b"x" * len(SPEECH_FILES["graph.onnx"]))
    # A time of its own, because two writes within one clock tick of the file system would share theirs.
    os.utime(present, ns=(1, 1))
    assert state() == "unverified"


def test_remove_deletes_every_file_of_a_speech_profile(speech_context: Context) -> None:
    context = answering(speech_context, SPEECH_FILES, [])
    assert run(["download", "--tier", "target", "--speech", "--accept-licenses"], context) == 0
    folder = context.root / "speech" / "voice-model"
    (folder / "graph.onnx.part").write_bytes(b"x")
    assert run(["remove", "voice-model"], context) == 0
    assert not folder.exists()
    assert set(load_records(context.root)) == {"speech/words-model/words.gguf"}


# An image profile without a single checkpoint. Two of its files have the same name, in the folders of their roles.
SPLIT_FILES = {
    "diffusion_model": ("model.safetensors", b"d" * 9000),
    "text_encoder": ("encoder.safetensors", b"t" * 4000),
    "vae": ("model.safetensors", b"d" * 9000),
}


@pytest.fixture
def split_context(context: Context) -> Context:
    """The catalog of `context` with one more image profile, of three files."""
    write_catalog(
        context.catalog_path,
        [catalog_entry("text-model", "text.gguf", CONTENT)],
        [catalog_entry("image-model", "image.safetensors", OTHER), image_files_entry("split-model", SPLIT_FILES)],
    )
    return context


def test_an_image_profile_with_several_files_is_downloaded_file_by_file(
    split_context: Context, capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []
    context = answering(split_context, dict(SPLIT_FILES.values()), asked)
    paths = {
        role: context.root / folder / "split-model" / SPLIT_FILES[role][0]
        for role, folder in models_tool.IMAGE_ROLE_FOLDERS.items()
    }

    def state() -> str:
        capsys.readouterr()
        assert run(["plan", "--tier", "target", "--model", "split-model"], context) == 0
        plan = json.loads(capsys.readouterr().out)
        assert plan["defaults"] == ["text-model", "image-model"]
        (item,) = plan["profiles"]
        assert (item["kind"], item["bytes"]) == ("image", 22000)
        assert item["file"] == (
            "image/diffusion_models/split-model, image/text_encoders/split-model, image/vae/split-model"
        )
        return str(item["state"])

    assert state() == "missing"
    assert run(["download", "--tier", "target", "--model", "split-model", "--accept-licenses"], context) == 0
    assert asked == [name for name, _ in SPLIT_FILES.values()]
    assert {role: path.read_bytes() for role, path in paths.items()} == {
        role: content for role, (_, content) in SPLIT_FILES.items()
    }
    assert len(load_records(context.root)) == 3
    assert state() == "verified"

    paths["vae"].unlink()
    assert state() == "incomplete"
    asked.clear()
    assert run(["download", "--tier", "target", "--model", "split-model", "--accept-licenses"], context) == 0
    assert asked == ["model.safetensors"]

    paths["vae"].write_bytes(b"short")
    assert state() == "wrong_size"
    assert run(["verify"], context) == EXIT_INVALID_FILE
    assert run(["remove", "split-model"], context) == 0
    assert load_records(context.root) == {}
    # ComfyUI cannot list its models again when a folder that it has read is gone.
    assert all(path.parent.is_dir() and not list(path.parent.iterdir()) for path in paths.values())


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"files": []}, "files"),
        ({"file": "model.safetensors"}, "not both"),
        ({"role": "lora"}, "role must be one of"),
        ({"role": "vae"}, "one file for each of"),
        ({"name": "../model.safetensors"}, "does not match"),
        ({"name": "model.ckpt"}, "does not match"),
        ({"name": ".model.safetensors"}, "does not match"),
    ],
)
def test_the_catalog_refuses_an_invalid_list_of_image_files(
    tmp_path: Path, change: dict[str, Any], message: str
) -> None:
    entry = image_files_entry("split-model", SPLIT_FILES)
    entry |= {key: value for key, value in change.items() if key in ("file", "files")}
    if "role" in change:
        entry["files"][0]["role"] = change["role"]
    if "name" in change:
        entry["files"][0]["file"] = change["name"]
    with pytest.raises(CatalogError, match=message):
        load_catalog(write_catalog(tmp_path / "catalog.json", [], [entry]))


def test_the_plan_never_names_a_speech_profile_as_a_default(
    speech_context: Context, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(["plan", "--tier", "target", "--speech"], speech_context) == 0
    plan = json.loads(capsys.readouterr().out)
    assert plan["defaults"] == ["text-model", "image-model"]
    assert [(item["id"], item["kind"], item["state"], item["above_tier"]) for item in plan["profiles"]] == [
        ("words-model", "speech", "missing", False),
        ("voice-model", "speech", "missing", False),
    ]
    assert run(["list", "--tier", "target"], speech_context) == 0
    assert "Voice-License (optional)" in capsys.readouterr().out


def test_a_catalog_without_speech_profiles_says_so(context: Context, capsys: pytest.CaptureFixture[str]) -> None:
    assert run(["plan", "--tier", "target", "--speech"], context) == 1
    assert "no speech profile" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"task": "cloning"}, "task"),
        ({"files": []}, "files"),
        ({"files": ["voice.bin"]}, "files"),
        ({"files": [{"file": "../voice.bin"}]}, "does not match"),
        ({"files": [{"file": "voice.pt"}]}, "does not match"),
        ({"files": [{"file": "voice.bin", "url": "http://models.example/voice.bin"}]}, "https"),
    ],
)
def test_the_catalog_refuses_invalid_speech_entries(tmp_path: Path, fields: dict[str, Any], message: str) -> None:
    entry = speech_entry("voice-model", "speech", {"voice.bin": b"v"}, **fields)
    with pytest.raises(CatalogError, match=message):
        load_catalog(write_catalog(tmp_path / "catalog.json", [], [], [entry]))


def test_a_file_named_twice_in_a_speech_profile_is_refused(tmp_path: Path) -> None:
    entry = speech_entry("voice-model", "speech", {"voice.bin": b"v"})
    entry["files"] *= 2
    with pytest.raises(CatalogError, match="twice"):
        load_catalog(write_catalog(tmp_path / "catalog.json", [], [], [entry]))


def test_an_unknown_profile_or_option_exits_1(context: Context) -> None:
    assert run(["plan", "--tier", "target", "--model", "nope"], context) == 1
    assert run(["download", "--tier", "target", "--model", "text-model", "--all"], context) == 1
    assert run(["download", "--tier", "target", "--speech", "--all"], context) == 1


def test_the_tool_imports_only_the_standard_library() -> None:
    # The download container is the only one with a route out, so no third-party package may run in it.
    source = Path(models_tool.__file__).read_text(encoding="utf-8")
    imported: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            imported.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            assert node.level == 0, "the tool must not import other lyrveil modules"
            imported.add((node.module or "").split(".")[0])
    assert imported - sys.stdlib_module_names == set()


@pytest.mark.parametrize(
    ("fields", "message"),
    [
        ({"url": "http://models.example/text.gguf"}, "https"),
        ({"sha256": "ABC"}, "sha256"),
        ({"file": "text.safetensors"}, "file"),
        ({"bytes": True}, "bytes"),
        ({"default_tiers": ["huge"]}, "default_tiers"),
    ],
)
def test_the_catalog_refuses_invalid_entries(tmp_path: Path, fields: dict[str, Any], message: str) -> None:
    entry = catalog_entry("text-model", "text.gguf", CONTENT, **fields)
    path = write_catalog(tmp_path / "catalog.json", [entry], [])
    with pytest.raises(CatalogError, match=message):
        load_catalog(path)


def test_each_tier_needs_exactly_one_default_per_kind(tmp_path: Path) -> None:
    path = write_catalog(
        tmp_path / "catalog.json",
        [
            catalog_entry("small", "small.gguf", CONTENT, default_tiers=["reduced"]),
            catalog_entry("large", "large.gguf", CONTENT, default_tiers=["target"], min_tier="target"),
        ],
        [catalog_entry("image-model", "image.safetensors", OTHER)],
    )
    profiles = load_catalog(path)
    assert [profile.id for profile in default_profiles(profiles, "target")] == ["large", "image-model"]
    assert [profile.id for profile in default_profiles(profiles, "reduced")] == ["small", "image-model"]
    with pytest.raises(CatalogError, match="0 default text profiles"):
        default_profiles(profiles[:1], "target")
