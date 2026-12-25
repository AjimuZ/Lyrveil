"""ModelProfiles: the active text profile and its launch file, the reload request, the image profile and quality of the
next image, and custom profile registration.

docs/models.md (Selecting a profile, Custom profiles) and docs/security.md (Model files):

- A text profile change is checked first: the profile must exist, run on the machine's tier and have its file in the
  models volume with the expected size. A refusal (`MODEL_PROFILE_UNAVAILABLE`) changes nothing: no setting, no launch
  file, no mode. An accepted change stores `llm.profile_id` and writes the whole launch file at level A in the same
  transaction; the text runtime reads it at its next load.
- An image profile change is checked the same way and stores the profile only: ComfyUI loads the checkpoint each
  workflow names, so the next image job uses it and nothing is reloaded. Each style has its own choice (ADR 0104):
  `images.profile_id` for the anime characters, `images.realistic_profile_id` for the realistic ones, and a profile of
  the other style is refused. `images.quality` is the quality of an image whose request names none (ADR 0088).
- **Applica ora** queues a `maintenance` job, `model_reload`, ahead of replies (lyrveil.services.model_maintenance). It
  runs once the running job ends, so it waits for the running reply.
- A custom file is registered by name only (lyrveil.model_files). The `custom_model_hash` maintenance job hashes it
  and stores it in `models.custom` as `custom-<first 12 hex characters of its SHA-256>`.

Every method blocks on the database or the file system: call it from a worker thread.
"""

import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any, Literal, cast, get_args

from sqlalchemy import Connection, Engine, text

from lyrveil.catalog import (
    CUSTOM_IMAGE_PRESETS,
    TIERS,
    Catalog,
    CatalogProfile,
    ImageArchitecture,
    ImageProfile,
    TextProfile,
    TextTemplate,
    Tier,
    stored_files,
)
from lyrveil.domain.card import RenderStyle
from lyrveil.domain.errors import ConflictError, DomainError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.images.settings import ImageSettings
from lyrveil.images.workflows import QualityPreset
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.model_files import (
    FOLDERS,
    ModelFileMissingError,
    ModelFileRefusedError,
    ModelFiles,
    ModelKind,
)
from lyrveil.orchestration.launch_file import LaunchValues, catalog_values, read_launch_settings, write_launch_file
from lyrveil.persistence.settings import (
    IMAGES_PROFILE_ID,
    IMAGES_QUALITY,
    IMAGES_REALISTIC_PROFILE_ID,
    LLM_PROFILE_ID,
    MODELS_CUSTOM,
    get_value,
    set_value,
)

# ADR 0027 and scripts/lib/Models.psm1: the memory Docker sees from which the machine is on the target tier.
TARGET_TIER_BYTES = 20 * 1024**3
MEMINFO = Path("/proc/meminfo")
CUSTOM_PREFIX = "custom-"
# The payload `operation` of the two maintenance jobs this module queues.
RELOAD = "model_reload"
CUSTOM_HASH = "custom_model_hash"
# Ahead of replies (priority 10), so the work queued behind a reload runs on the new model.
RELOAD_PRIORITY = 5
# docs/api.md (Errors): what a ProfileUnavailableError becomes when a job meets it.
MODEL_FILE_MISSING = "MODEL_FILE_MISSING"
# The values a custom text profile takes when the catalog has no reduced-tier profile of its family.
_CUSTOM_FALLBACK = LaunchValues(
    profile_id="custom-000000000000",
    model_file="custom.gguf",
    context_size=8192,
    batch_size=512,
    use_mmap=False,
    kv_quant="f16",
    swa_padding=0,
    smart_cache=0,
)
# On the target tier the fallback keeps two SmartCache slots: measured with a gemma4 custom model on the reference
# machine, the first reply after a structured task reread 58 % fewer tokens at the median (32 to 83 % over three
# replies), and the runtime's peak RAM stayed 11 GiB
# below the memory Docker sees (ADR 0067, rule of docs/gpu-orchestration.md). The reduced tier keeps 0.
_CUSTOM_FALLBACK_TARGET_SMART_CACHE = 2
_TEMPLATES: tuple[str, ...] = get_args(TextTemplate)
_QUALITIES: tuple[str, ...] = get_args(QualityPreset)
_STYLES: tuple[RenderStyle, ...] = get_args(RenderStyle)
# The setting that holds the active image profile of each style (ADR 0104).
_IMAGE_KEYS: Mapping[RenderStyle, str] = MappingProxyType(
    {"anime": IMAGES_PROFILE_ID, "realistic": IMAGES_REALISTIC_PROFILE_ID}
)
_STYLE_NAMES: Mapping[RenderStyle, str] = MappingProxyType({"anime": "anime", "realistic": "realistico"})

FileState = Literal["verified", "size_mismatch", "missing"]

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def machine_tier(meminfo: Path = MEMINFO) -> Tier:
    """Returns the hardware tier of the memory the Docker VM has, read from `MemTotal` of `meminfo`: `target` from
    TARGET_TIER_BYTES, `reduced` below it and, as the scripts assume, when the file cannot be read."""
    try:
        for line in meminfo.read_text(encoding="ascii").splitlines():
            if line.startswith("MemTotal:"):
                return "target" if int(line.split()[1]) * 1024 >= TARGET_TIER_BYTES else "reduced"
    except (OSError, ValueError, IndexError):
        pass
    return "reduced"


def download_command(profile_id: str) -> str:
    """Returns the command that downloads a catalog profile's file (docs/operations.md, Model downloads)."""
    return f".\\scripts\\lyrveil.cmd models -Model {profile_id}"


def catalog_state(files: ModelFiles, profile: CatalogProfile) -> FileState:
    """Returns the state of every file of `profile` together: `size_mismatch` when one has another size, else `missing`
    when one is not there."""
    sizes = [(files.stored_size(item.path), item.bytes) for item in stored_files(profile)]
    if any(size not in (None, expected) for size, expected in sizes):
        return "size_mismatch"
    return "missing" if any(size is None for size, _ in sizes) else "verified"


class ProfileUnavailableError(DomainError):
    """The profile does not exist, needs a larger hardware tier, or its file is missing or of another size (409
    `MODEL_PROFILE_UNAVAILABLE`). `detail` names the command that fixes it, when one does. Nothing was changed."""

    code = "MODEL_PROFILE_UNAVAILABLE"
    status = 409


@dataclass(frozen=True)
class CustomProfile:
    """One entry of `models.custom`. `template` is the family the user chose for a text file, None for an image, and
    `style` what the user said an image checkpoint draws, None for a text file. `bytes` is the size the file was hashed
    at: another size makes the profile unusable until it is registered again."""

    id: str
    kind: ModelKind
    file: str
    bytes: int
    sha256: str
    template: TextTemplate | None
    style: RenderStyle | None
    registered_at: str

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "file": self.file,
            "bytes": self.bytes,
            "sha256": self.sha256,
            "template": self.template,
            "style": self.style,
            "registered_at": self.registered_at,
        }

    @classmethod
    def from_json(cls, value: object) -> "CustomProfile | None":
        """Returns the entry stored as `value`, or None when it is not of the form `to_json` writes. A checkpoint
        registered before the styles has none, and is anime (ADR 0104)."""
        if not isinstance(value, dict):
            return None
        profile_id, kind, name = value.get("id"), value.get("kind"), value.get("file")
        size, digest, template, at = (value.get(key) for key in ("bytes", "sha256", "template", "registered_at"))
        style = value.get("style")
        if kind == "image" and style is None:
            style = "anime"
        if (
            not isinstance(profile_id, str)
            or not isinstance(digest, str)
            or len(digest) != 64
            or profile_id != CUSTOM_PREFIX + digest[:12]
            or kind not in FOLDERS
            or not isinstance(name, str)
            or isinstance(size, bool)
            or not isinstance(size, int)
            or not isinstance(at, str)
            or (kind == "text" and template not in _TEMPLATES)
            or (kind == "image" and template is not None)
            or (kind == "text" and style is not None)
            or (kind == "image" and style not in _STYLES)
        ):
            return None
        return cls(
            id=profile_id,
            kind=cast(ModelKind, kind),
            file=name,
            bytes=size,
            sha256=digest,
            template=cast(TextTemplate | None, template),
            style=cast(RenderStyle | None, style),
            registered_at=at,
        )


@dataclass(frozen=True)
class ReloadTarget:
    """What a reload loads: the profile and the model file the launch file names, present with the expected size."""

    profile_id: str
    model_file: str


class ModelProfiles:
    """The model settings of the application over `engine`, the validated `catalog`, the machine's `tier`, the models
    volume seen through `files`, and the text runtime's `launch_file` in the data volume."""

    def __init__(
        self,
        engine: Engine,
        catalog: Catalog,
        tier: Tier,
        files: ModelFiles,
        launch_file: Path,
        *,
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._catalog = catalog
        self._tier = tier
        self._files = files
        self._launch_file = launch_file
        self._queue = queue or JobQueue()
        self._clock = clock
        self._text = {profile.id: profile for profile in catalog.text}
        self._image = {profile.id: profile for profile in catalog.image}

    @property
    def tier(self) -> Tier:
        return self._tier

    # Reading.

    def customs(self, connection: Connection) -> list[CustomProfile]:
        """Returns the registered custom profiles, in registration order. An entry not of the stored form is left
        out."""
        stored = get_value(connection, MODELS_CUSTOM)
        if not isinstance(stored, list):
            return []
        found = (CustomProfile.from_json(item) for item in stored)
        return [profile for profile in found if profile is not None]

    def active_text_id(self, connection: Connection) -> str:
        """Returns the stored `llm.profile_id` when it names a catalog text profile or a registered custom text
        profile, and otherwise the default text profile of the tier."""
        stored = get_value(connection, LLM_PROFILE_ID)
        if isinstance(stored, str) and (
            stored in self._text or any(item.id == stored and item.kind == "text" for item in self.customs(connection))
        ):
            return stored
        return self._catalog.default_text(self._tier).id

    def active_image_id(self, connection: Connection, style: RenderStyle = "anime") -> str:
        """Returns the stored image profile of `style` when it names a catalog image profile or a registered custom
        checkpoint of that style, and otherwise the default image profile of the style."""
        stored = get_value(connection, _IMAGE_KEYS[style])
        if isinstance(stored, str) and self._image_style(connection, stored) == style:
            return stored
        return self._catalog.default_image(self._tier, style).id

    def _active_ids(self, connection: Connection, kind: ModelKind) -> set[str]:
        """The profiles of `kind` in use: one for text, one of each style for images."""
        if kind == "text":
            return {self.active_text_id(connection)}
        return {self.active_image_id(connection, style) for style in _STYLES}

    def _image_style(self, connection: Connection, profile_id: str) -> RenderStyle | None:
        """The style of a catalog or registered custom image profile, or None for any other id."""
        profile = self._image.get(profile_id)
        if profile is not None:
            return profile.style
        return next(
            (item.style for item in self.customs(connection) if item.id == profile_id and item.kind == "image"), None
        )

    def _catalog_profile(self, kind: ModelKind, profile_id: str) -> TextProfile | ImageProfile | None:
        return self._text.get(profile_id) if kind == "text" else self._image.get(profile_id)

    def image_quality(self, connection: Connection) -> QualityPreset:
        """Returns the stored `images.quality`, or `alta` when there is none or it names no preset."""
        stored = get_value(connection, IMAGES_QUALITY)
        return cast(QualityPreset, stored) if stored in _QUALITIES else "alta"

    def launch_settings(self) -> dict[str, str] | None:
        """Returns the KEY=VALUE values of the launch file, or None when it is missing or unreadable."""
        return read_launch_settings(self._launch_file)

    def template_of(self, profile_id: str) -> TextTemplate | None:
        """Returns the template family of a catalog or registered custom text profile, or None for any other id."""
        profile = self._text.get(profile_id)
        if profile is not None:
            return profile.template
        return next(
            (
                item.template
                for item in read(self._engine, self.customs)
                if item.id == profile_id and item.kind == "text"
            ),
            None,
        )

    def loaded_template(self, model: str) -> TextTemplate | None:
        """Returns the template family of the catalog or registered custom text profile whose file the text runtime
        reports as `model`, the file name without its extension, or None when no profile has that file. Of two entries
        of one file name, which a file replaced while its profile was active leaves, the newest counts."""
        name = f"{model}.gguf"
        catalog = next((profile.template for profile in self._catalog.text if profile.file == name), None)
        if catalog is not None:
            return catalog
        customs = [item for item in read(self._engine, self.customs) if item.kind == "text" and item.file == name]
        return customs[-1].template if customs else None

    def text_name(self, profile_id: str) -> str | None:
        """Returns the display name of a catalog or registered custom text profile, or None for any other id."""
        profile = self._text.get(profile_id)
        if profile is not None:
            return profile.display_name
        return next(
            (item.file for item in read(self._engine, self.customs) if item.id == profile_id and item.kind == "text"),
            None,
        )

    def overview(self) -> dict[str, Any]:
        """Returns what GET /settings/models answers: the tier, the active text profile and the active image profile of
        each style, the image quality, every catalog and custom profile with its local state, the unregistered files of
        the two model folders, and the launch file's values (None when it is missing)."""

        def work(connection: Connection) -> dict[str, Any]:
            customs = self.customs(connection)
            registered = {(item.kind, item.file) for item in customs}
            # The files of a profile that has several are in folders of their own, which `listing` does not read.
            catalog_files = {("text", profile.file) for profile in self._catalog.text} | {
                ("image", profile.file) for profile in self._catalog.image if profile.file is not None
            }
            local = [
                {"kind": item.kind, "file": item.name, "bytes": item.size}
                for kind in FOLDERS
                for item in self._files.listing(kind)
                if (kind, item.name) not in registered | catalog_files
            ]
            return {
                "tier": self._tier,
                "active": {
                    "text": self.active_text_id(connection),
                    "image": self.active_image_id(connection),
                    "realistic_image": self.active_image_id(connection, "realistic"),
                },
                "image_quality": self.image_quality(connection),
                "text": [self._text_entry(profile) for profile in self._catalog.text]
                + [self._custom_entry(item) for item in customs if item.kind == "text"],
                "image": [self._image_entry(profile) for profile in self._catalog.image]
                + [self._custom_entry(item) for item in customs if item.kind == "image"],
                "local_files": local,
                "launch": read_launch_settings(self._launch_file),
            }

        return read(self._engine, work)

    def _state(self, kind: ModelKind, name: str, expected: int) -> FileState:
        size = self._files.size(kind, name)
        if size is None:
            return "missing"
        return "verified" if size == expected else "size_mismatch"

    def _catalog_state(self, profile: TextProfile | ImageProfile) -> FileState:
        return catalog_state(self._files, profile)

    def _text_entry(self, profile: TextProfile) -> dict[str, Any]:
        return {
            **self._catalog_entry(profile),
            "template": profile.template,
            "quality_evidence": profile.quality_evidence,
        }

    def _image_entry(self, profile: ImageProfile) -> dict[str, Any]:
        return {**self._catalog_entry(profile), "style": profile.style}

    def _catalog_entry(self, profile: TextProfile | ImageProfile) -> dict[str, Any]:
        state = self._catalog_state(profile)
        return {
            "id": profile.id,
            "display_name": profile.display_name,
            # None for a profile with several files, whose sizes `bytes` adds up.
            "file": profile.file,
            "bytes": sum(item.bytes for item in stored_files(profile)),
            "license": profile.license,
            "license_url": profile.license_url,
            "min_tier": profile.min_tier or TIERS[0],
            "custom": False,
            "state": state,
            "selectable": self._tier in profile.runs_on and state == "verified",
            "download_command": None if state == "verified" else download_command(profile.id),
        }

    def _custom_entry(self, item: CustomProfile) -> dict[str, Any]:
        state = self._state(item.kind, item.file, item.bytes)
        entry: dict[str, Any] = {
            "id": item.id,
            "display_name": item.file,
            "file": item.file,
            "bytes": item.bytes,
            "sha256": item.sha256,
            "license": None,
            "license_url": None,
            "min_tier": TIERS[0],
            "custom": True,
            "state": state,
            "selectable": state == "verified",
            "download_command": None,
        }
        if item.kind == "text":
            entry |= {"template": item.template, "quality_evidence": None}
        else:
            entry["style"] = item.style
        return entry

    # The choice of a profile, and the text profile's launch file.

    def _launch_values(self, connection: Connection, profile_id: str) -> LaunchValues:
        """Returns the level-A launch values of a catalog or custom text profile, without looking at its file.
        Raises ProfileUnavailableError for an identifier that names neither."""
        profile = self._text.get(profile_id)
        if profile is not None:
            return catalog_values(profile)
        custom = next((item for item in self.customs(connection) if item.id == profile_id), None)
        if custom is None or custom.kind != "text":
            raise ProfileUnavailableError(f"Il profilo {profile_id} non esiste.")
        base = next(
            (item for item in self._catalog.text if item.template == custom.template and TIERS[0] in item.runs_on),
            None,
        )
        if base is None:
            fallback = replace(_CUSTOM_FALLBACK, profile_id=custom.id, model_file=custom.file)
            if self._tier == "target":
                return replace(fallback, smart_cache=_CUSTOM_FALLBACK_TARGET_SMART_CACHE)
            return fallback
        return catalog_values(base, profile_id=custom.id, model_file=custom.file)

    def _check_available(self, connection: Connection, kind: ModelKind, profile_id: str) -> None:
        """Raises ProfileUnavailableError unless `profile_id` is a profile of `kind` that runs on the tier and whose
        file is present with the expected size."""
        profile = self._catalog_profile(kind, profile_id)
        if profile is not None:
            if self._tier not in profile.runs_on:
                raise ProfileUnavailableError(
                    f"Il profilo {profile_id} richiede una macchina con almeno 20 GiB di memoria per Docker."
                )
            state = self._catalog_state(profile)
            if state == "missing":
                raise ProfileUnavailableError(
                    f"Il file del profilo {profile_id} non c'è. Scaricalo in Modelli AI, oppure con "
                    f"{download_command(profile_id)}"
                )
            if state == "size_mismatch":
                raise ProfileUnavailableError(
                    f"Il file del profilo {profile_id} ha una dimensione diversa da quella attesa. Scaricalo di nuovo "
                    f"in Modelli AI, oppure con {download_command(profile_id)}"
                )
            return
        custom = next((item for item in self.customs(connection) if item.id == profile_id), None)
        if custom is None or custom.kind != kind:
            raise ProfileUnavailableError(f"Il profilo {profile_id} non esiste.")
        state = self._state(kind, custom.file, custom.bytes)
        if state == "missing":
            raise ProfileUnavailableError(
                f"Il file {custom.file} non c'è. Importalo con .\\scripts\\lyrveil.cmd import-model <file>"
            )
        if state == "size_mismatch":
            raise ProfileUnavailableError(f"Il file {custom.file} è cambiato: registralo di nuovo.")

    def _check_image(self, connection: Connection, profile_id: str, style: RenderStyle) -> None:
        """Raises ProfileUnavailableError unless `profile_id` is an image profile of `style` that _check_available
        accepts."""
        found = self._image_style(connection, profile_id)
        if found is not None and found != style:
            raise ProfileUnavailableError(
                f"Il profilo {profile_id} disegna nello stile {_STYLE_NAMES[found]}, non nello stile "
                f"{_STYLE_NAMES[style]}."
            )
        self._check_available(connection, "image", profile_id)

    def change(
        self,
        *,
        text_id: str | None = None,
        image_id: str | None = None,
        realistic_image_id: str | None = None,
        quality: QualityPreset | None = None,
    ) -> None:
        """Stores the choices given, all or none, in one transaction. `text_id` becomes the active text profile and
        writes the launch file at level A; selecting the active one again returns it to level A. `image_id` becomes the
        active profile of the anime images, `realistic_image_id` that of the realistic ones and `quality` the default
        quality of both; the image jobs that start from now on use them.

        Raises ProfileUnavailableError, changing nothing, when a profile does not exist, is of the other kind or of the
        other style, needs a larger tier, or its file is missing or of another size; OSError when the launch file
        cannot be written, and then nothing is stored either.
        """
        images: tuple[tuple[RenderStyle, str | None], ...] = (("anime", image_id), ("realistic", realistic_image_id))

        def work(connection: Connection) -> None:
            now = to_utc_text(self._clock())
            if text_id is not None:
                self._check_available(connection, "text", text_id)
            for style, chosen_id in images:
                if chosen_id is not None:
                    self._check_image(connection, chosen_id, style)
                    set_value(connection, _IMAGE_KEYS[style], chosen_id, now)
            if quality is not None:
                set_value(connection, IMAGES_QUALITY, quality, now)
            if text_id is not None:
                values = self._launch_values(connection, text_id)
                set_value(connection, LLM_PROFILE_ID, text_id, now)
                # Last, because the file does not go back with the transaction.
                write_launch_file(self._launch_file, values)

        write(self._engine, work)
        for chosen in (text_id, image_id, realistic_image_id, quality):
            if chosen is not None:
                logger.info("model_profile_selected", state=chosen)

    def image_settings(self, profile_id: str | None = None, style: RenderStyle = "anime") -> ImageSettings:
        """Returns the settings an image job in `style` draws with (ImageSettingsSource): the model files and the preset
        of the profile `profile_id` when it still exists with its files and draws that style, and otherwise of the
        profile that takes its place (_drawing_id), with the chosen quality. A custom checkpoint gets the preset of its
        style in CUSTOM_IMAGE_PRESETS, with its sampler values (docs/image-generation.md, Visual PromptBuilder).

        Raises ProfileUnavailableError when the profile that has to draw misses a file or has one of another size: a
        profile of the other style never takes its place (ADR 0104).
        """

        def work(connection: Connection) -> ImageSettings:
            chosen = self._drawing_id(connection, profile_id, style)
            quality = self.image_quality(connection)
            profile = self._image.get(chosen)
            if profile is not None:
                return ImageSettings.for_profile(profile, quality)
            custom = next(item for item in self.customs(connection) if item.id == chosen)
            return ImageSettings.for_checkpoint(
                custom.id, custom.file, custom.sha256, preset=CUSTOM_IMAGE_PRESETS[style], quality=quality
            )

        return read(self._engine, work)

    def _drawing_id(self, connection: Connection, profile_id: str | None, style: RenderStyle) -> str:
        """Returns the image profile that draws for a job in `style`: the active one when the job names none, the one it
        names while _draws accepts it, and otherwise one that can draw a prompt written for it, which is one of the same
        architecture (ADR 0108): the active one, or else the default of the style. When neither is, the named profile
        itself is the one that is missing. Raises ProfileUnavailableError as _check_image does."""
        active = self.active_image_id(connection, style)
        if profile_id is None:
            chosen = active
        elif self._draws(connection, profile_id, style):
            return profile_id
        else:
            wanted = self._architecture(profile_id)
            others = (active, self._catalog.default_image(self._tier, style).id)
            chosen = next((other for other in others if self._architecture(other) == wanted), profile_id)
        self._check_image(connection, chosen, style)
        return chosen

    def _architecture(self, profile_id: str) -> ImageArchitecture:
        """The architecture of an image profile. A custom checkpoint is SDXL, and so was every profile that has left
        the catalog."""
        profile = self._image.get(profile_id)
        return "sdxl" if profile is None else profile.architecture

    def _draws(self, connection: Connection, profile_id: str, style: RenderStyle) -> bool:
        """Whether `profile_id` is an image profile of `style` with its files in place."""
        try:
            self._check_image(connection, profile_id, style)
        except ProfileUnavailableError:
            return False
        return True

    def ensure_launch_file(self) -> bool:
        """Writes the launch file of the active text profile when none exists, and returns whether it wrote one. The
        file is written even when the profile's file is missing: the text runtime then reports the missing model."""
        if read_launch_settings(self._launch_file) is not None:
            return False
        values = read(self._engine, lambda connection: self._launch_values(connection, self.active_text_id(connection)))
        write_launch_file(self._launch_file, values)
        logger.info("launch_file_written", state=values.profile_id)
        return True

    def reload_target(self) -> ReloadTarget:
        """Returns what a reload loads, after checking, before any mode change, that the launch file names a known
        text profile whose file is present with the expected size. Writes the launch file first when it is missing.

        Raises ProfileUnavailableError when that check fails, and OSError when a missing launch file cannot be written.
        """
        self.ensure_launch_file()
        settings = read_launch_settings(self._launch_file) or {}
        profile_id, model_file = settings.get("MODEL_PROFILE", ""), settings.get("MODEL_FILE", "")

        def work(connection: Connection) -> int | None:
            profile = self._text.get(profile_id)
            if profile is not None:
                return profile.bytes
            custom = next((item for item in self.customs(connection) if item.id == profile_id), None)
            return None if custom is None or custom.kind != "text" else custom.bytes

        expected = read(self._engine, work)
        if expected is None:
            raise ProfileUnavailableError("Il file di avvio del modello di testo non nomina un profilo noto.")
        if self._files.size("text", model_file) != expected:
            command = (
                download_command(profile_id)
                if profile_id in self._text
                else ".\\scripts\\lyrveil.cmd import-model <file>"
            )
            raise ProfileUnavailableError(
                f"Il file {model_file} del profilo {profile_id} manca o ha una dimensione diversa da quella attesa. "
                f"Usa {command}"
            )
        return ReloadTarget(profile_id=profile_id, model_file=model_file)

    def request_reload(self) -> Job:
        """Queues the `model_reload` job of **Applica ora** and returns it, or returns the one already queued.

        Raises ProfileUnavailableError, queuing nothing, when `reload_target` refuses, and QueueFullError when the
        queue is full."""
        self.reload_target()
        return write(self._engine, lambda connection: self._enqueue_once(connection, {"operation": RELOAD}, True))

    def _enqueue_once(self, connection: Connection, payload: dict[str, Any], ahead: bool) -> Job:
        """Returns the queued maintenance job with this payload, or queues one, ahead of replies when `ahead`."""
        found = connection.execute(
            text(
                "SELECT id FROM generation_jobs WHERE kind = :kind AND status = 'queued' AND payload_json = :payload "
                "ORDER BY created_at LIMIT 1"
            ),
            {
                "kind": JobKind.MAINTENANCE.value,
                "payload": json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
            },
        ).scalar()
        if found is not None:
            existing = self._queue.get(connection, found)
            if existing is not None:
                return existing
        return self._queue.enqueue(
            connection, JobKind.MAINTENANCE, payload, priority=RELOAD_PRIORITY if ahead else None
        )

    # Custom profiles.

    def register_custom(
        self, kind: ModelKind, name: str, template: TextTemplate | None, style: RenderStyle | None = None
    ) -> Job:
        """Queues the hash job that registers the file `name` of the folder of `kind`, and returns it, or the same job
        already queued.

        Raises ValidationFailedError unless a text file comes with a template family and no style, and an image with a
        style and no family, and for a name, an extension, a link or a non-regular file lyrveil.model_files refuses;
        NotFoundError when the file is not in the folder; ConflictError for a catalog file, or one already registered
        at its current size or registered and active. Nothing is queued then.
        """
        if (kind == "text") != (template is not None) or (kind == "image") != (style is not None):
            raise ValidationFailedError(
                "Per un file .gguf scegli la famiglia del modello, per un checkpoint lo stile dei disegni."
            )
        try:
            size = self._files.resolve(kind, name).stat().st_size
        except ModelFileRefusedError as error:
            raise ValidationFailedError(str(error)) from None
        except ModelFileMissingError as error:
            raise NotFoundError(str(error)) from None
        catalog = self._catalog.text if kind == "text" else self._catalog.image
        if any(profile.file == name for profile in catalog):
            raise ConflictError(f"{name} è il file di un profilo del catalogo.")

        def work(connection: Connection) -> Job:
            active = self._active_ids(connection, kind)
            for item in self.customs(connection):
                if item.kind == kind and item.file == name:
                    if item.id in active:
                        raise ConflictError(f"{name} è il file del profilo attivo: scegli prima un altro profilo.")
                    if item.bytes == size:
                        raise ConflictError(f"{name} è già registrato come {item.id}.")
            payload = {"operation": CUSTOM_HASH, "kind": kind, "file": name, "template": template, "style": style}
            return self._enqueue_once(connection, payload, False)

        job = write(self._engine, work)
        logger.info("custom_model_queued", job_id=job.id)
        return job

    def store_hashed(
        self, kind: ModelKind, name: str, template: TextTemplate | None, style: RenderStyle | None
    ) -> CustomProfile:
        """Hashes the file `name` of `kind` and stores it in `models.custom`, then returns the stored profile.

        An entry of the same content (the same identifier) is kept as it is and returned. An older entry of the same
        file, registered at another size, is replaced unless it is the active profile. Raises ModelFileRefusedError and
        ModelFileMissingError as ModelFiles.sha256 does; then nothing is stored. Idempotent: running it again stores
        nothing new."""
        digest, size = self._files.sha256(kind, name)
        profile = CustomProfile(
            id=CUSTOM_PREFIX + digest[:12],
            kind=kind,
            file=name,
            bytes=size,
            sha256=digest,
            template=template,
            style=style,
            registered_at=to_utc_text(self._clock()),
        )

        def work(connection: Connection) -> CustomProfile:
            customs = self.customs(connection)
            same = next((item for item in customs if item.id == profile.id), None)
            if same is not None:
                return same
            active = self._active_ids(connection, kind)
            kept = [item for item in customs if item.id in active or not (item.kind == kind and item.file == name)]
            set_value(connection, MODELS_CUSTOM, _stored([*kept, profile]), profile.registered_at)
            return profile

        stored = write(self._engine, work)
        logger.info("custom_model_registered", state=stored.id)
        return stored

    def unregister_custom(self, profile_id: str) -> None:
        """Removes the registration `profile_id`, never its file. Raises NotFoundError for an unknown identifier and
        ConflictError while it is the active text profile or the active image profile of a style."""

        def work(connection: Connection) -> None:
            customs = self.customs(connection)
            if not any(item.id == profile_id for item in customs):
                raise NotFoundError("Profilo non trovato.")
            if profile_id in self._active_ids(connection, "text") | self._active_ids(connection, "image"):
                raise ConflictError("Il profilo è in uso: scegli prima un altro profilo.")
            rest = [item for item in customs if item.id != profile_id]
            set_value(connection, MODELS_CUSTOM, _stored(rest), to_utc_text(self._clock()))

        write(self._engine, work)
        logger.info("custom_model_removed", state=profile_id)


def _stored(profiles: Sequence[CustomProfile]) -> list[dict[str, Any]]:
    return [profile.to_json() for profile in profiles]
