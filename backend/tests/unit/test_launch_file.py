"""Tests the image runtime's launch file of lyrveil.orchestration.launch_file (ADR 0056): what the backend writes is
the example file's settings and values the image runtime's entrypoint accepts, a missing or unreadable file is
written, and a readable one is never replaced. Also the text runtime's CUDA cache folder (ADR 0067), which is made once
and keeps its files."""

import re
import stat
from pathlib import Path

import pytest

from lyrveil.orchestration.launch_file import (
    DEFAULT_FAST_DISK,
    DEFAULT_RESERVE_VRAM_GB,
    IMAGE_LAUNCH_KEYS,
    NEW_FILE_MODE,
    ensure_cache_folder,
    ensure_image_launch_file,
    read_launch_settings,
    write_image_launch_file,
)

DEFAULTS = {"RESERVE_VRAM_GB": DEFAULT_RESERVE_VRAM_GB, "FAST_DISK": DEFAULT_FAST_DISK}


def find(folder: str, name: str) -> Path:
    """Returns the file in the repository's folder or, in the test image, in /app/<folder>."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[3] / folder / name, here.parents[2] / folder / name):
        if candidate.is_file():
            return candidate
    raise AssertionError(f"{name} is in neither candidate {folder} folder")


def settings_of(text: str) -> dict[str, str]:
    """The KEY=VALUE lines of a launch file, without its comments and blank lines."""
    return dict(line.split("=", 1) for line in text.splitlines() if line and not line.startswith("#"))


def test_the_written_file_holds_the_example_settings_and_nothing_else(tmp_path: Path) -> None:
    path = tmp_path / "runtime" / "image-launch.env"
    write_image_launch_file(path)
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Written by the backend")
    assert text.endswith("\n")
    example = find("config/examples", "image-launch.env").read_text(encoding="utf-8")
    assert settings_of(text) == settings_of(example) == DEFAULTS
    assert tuple(settings_of(text)) == IMAGE_LAUNCH_KEYS
    assert stat.S_IMODE(path.stat().st_mode) == NEW_FILE_MODE
    assert sorted(item.name for item in path.parent.iterdir()) == ["image-launch.env"]


def test_the_image_entrypoint_accepts_every_written_line() -> None:
    # The entrypoint's own pattern, so a change of its allowed values cannot leave the backend writing a refused file.
    entrypoint = find("docker/image", "entrypoint.sh").read_text(encoding="utf-8")
    allowed = dict(re.findall(r"^\s+\[([A-Z_]+)\]='([^']+)'$", entrypoint, flags=re.MULTILINE))
    assert set(allowed) == set(IMAGE_LAUNCH_KEYS)
    assert all(re.fullmatch(allowed[key], value) for key, value in DEFAULTS.items())


def test_the_fast_disk_is_off_until_the_user_writes_it_and_an_older_file_stays_valid() -> None:
    entrypoint = find("docker/image", "entrypoint.sh").read_text(encoding="utf-8")
    assert DEFAULT_FAST_DISK == "0"
    # A file from before the key has no such line, and the backend never rewrites a readable file.
    assert re.search(r"^declare -A ABSENT=\(\[FAST_DISK\]=0\)$", entrypoint, flags=re.MULTILINE)


def test_ensure_writes_a_missing_file_once(tmp_path: Path) -> None:
    path = tmp_path / "runtime" / "image-launch.env"
    assert ensure_image_launch_file(path) is True
    first = path.read_bytes()
    assert ensure_image_launch_file(path) is False
    assert path.read_bytes() == first


def test_ensure_keeps_a_readable_file_the_user_edited(tmp_path: Path) -> None:
    path = tmp_path / "image-launch.env"
    path.write_text("# Mine.\nRESERVE_VRAM_GB=2.5\n", encoding="utf-8")
    path.chmod(0o600)
    assert ensure_image_launch_file(path) is False
    assert path.read_text(encoding="utf-8") == "# Mine.\nRESERVE_VRAM_GB=2.5\n"
    assert read_launch_settings(path, IMAGE_LAUNCH_KEYS) == {"RESERVE_VRAM_GB": "2.5"}


def test_ensure_replaces_an_unreadable_file_and_keeps_its_permissions(tmp_path: Path) -> None:
    path = tmp_path / "image-launch.env"
    path.write_bytes(b"RESERVE_VRAM_GB=\xff\n")
    path.chmod(0o640)
    assert ensure_image_launch_file(path) is True
    assert settings_of(path.read_text(encoding="utf-8")) == DEFAULTS
    assert stat.S_IMODE(path.stat().st_mode) == 0o640


def test_the_cache_folder_is_made_once_with_its_parents_and_keeps_its_files(tmp_path: Path) -> None:
    folder = tmp_path / "cache" / "cuda-llm"
    assert ensure_cache_folder(folder) is True
    assert folder.is_dir()
    (folder / "kernels").write_bytes(b"compiled")
    assert ensure_cache_folder(folder) is False
    assert (folder / "kernels").read_bytes() == b"compiled"


def test_the_cache_folder_raises_when_a_file_is_in_its_place(tmp_path: Path) -> None:
    (tmp_path / "cache").write_text("a file where the folder should be", encoding="utf-8")
    with pytest.raises(NotADirectoryError):
        ensure_cache_folder(tmp_path / "cache" / "cuda-llm")


def test_ensure_raises_and_leaves_nothing_when_the_folder_cannot_be_made(tmp_path: Path) -> None:
    blocker = tmp_path / "runtime"
    blocker.write_text("a file where the folder should be", encoding="utf-8")
    # mkdir(exist_ok=True) refuses a file where the folder should be.
    with pytest.raises(FileExistsError):
        ensure_image_launch_file(blocker / "image-launch.env")
    assert sorted(item.name for item in tmp_path.iterdir()) == ["runtime"]


def test_the_image_keys_skip_the_text_runtime_keys(tmp_path: Path) -> None:
    path = tmp_path / "image-launch.env"
    path.write_text("MODEL_FILE=x.gguf\nRESERVE_VRAM_GB=1\n", encoding="utf-8")
    assert read_launch_settings(path, IMAGE_LAUNCH_KEYS) == {"RESERVE_VRAM_GB": "1"}
    assert read_launch_settings(path) == {"MODEL_FILE": "x.gguf"}
