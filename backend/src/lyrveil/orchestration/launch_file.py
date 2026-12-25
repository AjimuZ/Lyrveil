"""Writes and reads the whole launch files of the two runtimes in the data volume's runtime/ folder.

docs/configuration.md (Launch files) lists the keys and their allowed values.

- runtime/llm-launch.env, for the active text profile: docs/models.md (Selecting a profile) says which keys a profile
  sets. Every key is written, in the order of the example file config/examples/llm-launch.env, at level A, so a profile
  change is also the user's way back to level A after a lowering (LaunchLevels).
- runtime/image-launch.env, with the default of its two keys (ADR 0056). It does not depend on the image profile: every
  workflow names its checkpoint, which ComfyUI loads on demand, so a profile change never rewrites it.

Each runtime reads its file only when it starts: a new file applies at its next load. A whole file replaces the old one
in one rename, so a runtime never reads half a file. A lowering by LaunchLevels that runs at the same moment as a text
profile change can be lost; the new profile then starts at level A, which is what a profile change asks for.
"""

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

from lyrveil.catalog import TextProfile

# The keys of docs/configuration.md, in the order the example file and this module write them.
LAUNCH_KEYS = (
    "MODEL_PROFILE",
    "MODEL_FILE",
    "CONTEXT_SIZE",
    "GPU_LAYERS",
    "BATCH_SIZE",
    "MOE_CPU_LAYERS",
    "USE_MMAP",
    "KV_QUANT",
    "SWA_PADDING",
    "SMART_CACHE",
    "LEVEL",
)
# The keys of runtime/image-launch.env and the defaults the backend writes: ComfyUI's --reserve-vram, in GB, which the
# image runtime's entrypoint accepts from 0 to 4 in steps of 0.5, and its --fast-disk, 1 to pass it. No setting changes
# them yet. A file from before FAST_DISK has only the first key, and the entrypoint reads the missing one as 0.
IMAGE_LAUNCH_KEYS = ("RESERVE_VRAM_GB", "FAST_DISK")
DEFAULT_RESERVE_VRAM_GB = "1.5"
DEFAULT_FAST_DISK = "0"
# The permissions of a new file: the backend writes it, and a runtime, another container, reads it.
NEW_FILE_MODE = 0o644
_LINE = re.compile(r"^(?P<key>[A-Z_]+)=(?P<value>.*)$")


@dataclass(frozen=True)
class LaunchValues:
    """The values of one launch file. `profile_id` and `model_file` were checked by the caller: a catalog profile or a
    registered custom profile, and a file name of the text model folder."""

    profile_id: str
    model_file: str
    context_size: int
    batch_size: int
    use_mmap: bool
    kv_quant: str
    swa_padding: int
    smart_cache: int
    moe_cpu_layers: int = 0
    gpu_layers: int = -1
    level: str = "A"

    def lines(self) -> list[str]:
        """Returns the KEY=VALUE lines of the file, one per key of LAUNCH_KEYS, in that order."""
        values = {
            "MODEL_PROFILE": self.profile_id,
            "MODEL_FILE": self.model_file,
            "CONTEXT_SIZE": str(self.context_size),
            "GPU_LAYERS": str(self.gpu_layers),
            "BATCH_SIZE": str(self.batch_size),
            "MOE_CPU_LAYERS": str(self.moe_cpu_layers),
            "USE_MMAP": "1" if self.use_mmap else "0",
            "KV_QUANT": self.kv_quant,
            "SWA_PADDING": str(self.swa_padding),
            "SMART_CACHE": str(self.smart_cache),
            "LEVEL": self.level,
        }
        return [f"{key}={values[key]}" for key in LAUNCH_KEYS]


def catalog_values(
    profile: TextProfile, *, profile_id: str | None = None, model_file: str | None = None
) -> LaunchValues:
    """Returns the level-A values of `profile`. With `profile_id` and `model_file`, the values are those of a custom
    profile that borrows `profile`'s context, batch and cache type, with every lever of docs/models.md off."""
    if profile_id is None:
        return LaunchValues(
            profile_id=profile.id,
            model_file=profile.file,
            context_size=profile.context_size,
            batch_size=profile.batch_size,
            use_mmap=profile.use_mmap,
            kv_quant=profile.kv_quant,
            swa_padding=profile.swa_padding,
            smart_cache=profile.smart_cache,
        )
    if model_file is None:
        raise ValueError("a custom profile needs its model file")
    return LaunchValues(
        profile_id=profile_id,
        model_file=model_file,
        context_size=profile.context_size,
        batch_size=profile.batch_size,
        use_mmap=False,
        kv_quant=profile.kv_quant,
        swa_padding=0,
        smart_cache=0,
    )


def _replace_file(path: Path, lines: list[str]) -> None:
    """Replaces the file at `path` with `lines`, one per line, creating its folder when needed. A file that exists
    keeps its permissions; a new one gets NEW_FILE_MODE. Raises OSError when it cannot be written, leaving the old file
    as it was and no temporary file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        mode = stat.S_IMODE(path.stat().st_mode)
    except FileNotFoundError:
        mode = NEW_FILE_MODE
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.chmod(temporary, mode)
        os.replace(temporary, path)
    except OSError:
        temporary.unlink(missing_ok=True)
        raise


def write_launch_file(path: Path, values: LaunchValues) -> None:
    """Replaces the text runtime's file at `path` with `values`, after a comment line naming the profile, as
    _replace_file does. Raises OSError when it cannot be written, leaving the old file as it was."""
    header = f"# Written by the backend for the text profile {values.profile_id} (docs/configuration.md)."
    _replace_file(path, [header, *values.lines()])


def read_launch_settings(path: Path, keys: tuple[str, ...] = LAUNCH_KEYS) -> dict[str, str] | None:
    """Returns the KEY=VALUE lines of the file whose key is in `keys`, the text runtime's by default, or None when the
    file is missing or unreadable. Comments and other lines are skipped; a repeated key keeps its last value."""
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    settings: dict[str, str] = {}
    for line in lines:
        match = _LINE.match(line)
        if match is not None and match["key"] in keys:
            settings[match["key"]] = match["value"]
    return settings


def write_image_launch_file(path: Path) -> None:
    """Replaces the image runtime's file at `path` with the default of each key, after a comment line, as
    _replace_file does. Raises OSError when it cannot be written, leaving the old file as it was."""
    header = "# Written by the backend with the defaults of docs/configuration.md. Each workflow names its checkpoint."
    _replace_file(path, [header, f"RESERVE_VRAM_GB={DEFAULT_RESERVE_VRAM_GB}", f"FAST_DISK={DEFAULT_FAST_DISK}"])


def ensure_cache_folder(path: Path) -> bool:
    """Makes the folder at `path` exist and returns whether it made it. Docker refuses to start a container whose
    volume subpath is missing, so the text runtime's CUDA kernel cache (cache/cuda-llm, ADR 0067) must exist before
    the orchestrator loads it. Files already inside are kept. Raises OSError when the folder cannot be made."""
    if path.is_dir():
        return False
    path.mkdir(parents=True, exist_ok=True)
    return True


def ensure_image_launch_file(path: Path) -> bool:
    """Writes the image runtime's file at `path` when it is missing or unreadable, and returns whether it wrote one. A
    readable file is kept as it is, also one the user edited: the image runtime reports an invalid one at its start
    (RUNTIME_CONFIG_INVALID). Raises OSError when a missing file cannot be written."""
    if read_launch_settings(path, IMAGE_LAUNCH_KEYS) is not None:
        return False
    write_image_launch_file(path)
    return True
