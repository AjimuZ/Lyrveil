"""Validates config/model-catalog.json and resolves the default profile of each hardware tier. The speech profiles and
the vision profile have no default and no tier: they are downloaded only on request (ADR 0092, ADR 0116)."""

import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from types import MappingProxyType
from typing import Any, Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from lyrveil.domain.card import RenderStyle
from lyrveil.model_files import FOLDERS

SCHEMA_VERSION = 1
# Hardware tiers in increasing order of the memory they need (ADR 0027).
TIERS: tuple[Literal["reduced"], Literal["target"]] = ("reduced", "target")
Tier = Literal["reduced", "target"]
# No catalog profile uses `gemma4` since ADR 0045; it stays for the custom profiles that name it (docs/prompting.md).
TextTemplate = Literal["gemma4", "mistral_v3_tekken", "chatml"]
# A template fixed when a service is built, or read again for each job so it follows the loaded text model
# (`ActivePrompting.template`, ADR 0055).
TemplateSource = TextTemplate | Callable[[], TextTemplate]


def current_template(source: TemplateSource) -> TextTemplate:
    """Returns the template `source` gives now: the value itself, or what the callable returns."""
    return source() if callable(source) else source


# Sampler and image presets are defined in code, so a catalog cannot carry arbitrary parameters (docs/models.md).
# The `gemma4` preset left with the Gemma 4 profiles (ADR 0045): custom profiles always get `generic`.
SamplerPreset = Literal["nemo", "generic"]
# No catalog profile uses `illustrious` since ADR 0104; it stays the preset of the custom anime checkpoints, whose
# prompts do not change.
ImagePreset = Literal["illustrious", "noobai", "photo", "anima", "moss"]
# The style each image preset draws (ADR 0104). It is the style of a profile, and a picture is stored with the style of
# the preset that drew it.
PRESET_STYLES: Mapping[ImagePreset, RenderStyle] = MappingProxyType(
    {"illustrious": "anime", "noobai": "anime", "photo": "realistic", "anima": "anime", "moss": "realistic"}
)
# The network an image model is. Each one has its own graph (lyrveil.images.workflows), and `sdxl` is the only one that
# is a single checkpoint: the others are one file for each role.
ImageArchitecture = Literal["sdxl", "anima", "moss_image"]
# The architecture that each image preset is written for: a prompt of one is never drawn by another (ADR 0108).
PRESET_ARCHITECTURES: Mapping[ImagePreset, ImageArchitecture] = MappingProxyType(
    {"illustrious": "sdxl", "noobai": "sdxl", "photo": "sdxl", "anima": "anima", "moss": "moss_image"}
)
# The preset of a custom checkpoint, from the style the user gave it at its registration.
CUSTOM_IMAGE_PRESETS: Mapping[RenderStyle, ImagePreset] = MappingProxyType(
    {"anime": "illustrious", "realistic": "photo"}
)
# The preset of every custom profile, whatever its template family (docs/prompting.md, Sampler presets).
CUSTOM_SAMPLER_PRESET: SamplerPreset = "generic"
# What a speech profile does: a recording into text, or text into a voice.
SpeechTask = Literal["transcription", "speech"]
SPEECH_TASKS: tuple[SpeechTask, ...] = get_args(SpeechTask)
# What each file of an image model without a single checkpoint is.
ImageRole = Literal["diffusion_model", "text_encoder", "vae"]
IMAGE_ROLES: tuple[ImageRole, ...] = get_args(ImageRole)
# The folder of each role in the models volume, and of the speech and the vision profiles. A profile has a folder of its
# own in each, so two models can use the same file name. compose.yaml mounts the three image folders where ComfyUI looks
# for them, and it then knows a file as `<profile id>/<file>` (docs/runtime-contracts.md, ComfyUI).
IMAGE_ROLE_FOLDERS: Mapping[ImageRole, str] = MappingProxyType(
    {"diffusion_model": "image/diffusion_models", "text_encoder": "image/text_encoders", "vae": "image/vae"}
)
SPEECH_FOLDER = "speech"
VISION_FOLDER = "vision"

ID_PATTERN = r"^[a-z0-9][a-z0-9.-]{1,47}$"
_FILE_STEM = r"[A-Za-z0-9._-]{1,128}"
_URL = re.compile(
    r"^https://huggingface\.co/(?P<owner>[A-Za-z0-9._-]+)/(?P<repo>[A-Za-z0-9._-]+)"
    r"/resolve/(?P<revision>[0-9a-f]{40})/(?P<folder>(?:[A-Za-z0-9._-]+/)*)(?P<file>[A-Za-z0-9._-]+)$"
)
# The files of a speech profile: a GGUF, or the ONNX graphs of a voice model with their tables.
_SPEECH_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.(gguf|onnx|bin|json)$")
# The file of the vision profile: one ONNX graph that holds its weights.
_VISION_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.onnx$")
# A file of an image profile that has several.
_IMAGE_FILE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.safetensors$")
_EVIDENCE_ROOT = PurePosixPath("docs/verification")
_EVIDENCE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")

_LICENSE_URL = re.compile(r"^https://[^\s/]+(/\S*)?$")
_DOT_NAMES = {".", ".."}


class CatalogError(Exception):
    """The catalog is missing, unreadable or breaks a rule. The message lists every problem found."""


def _check_pinned_url(url: str, file: str) -> None:
    """Raises ValueError unless url names `file` in a public repository at a revision that cannot move."""
    match = _URL.match(url)
    if match is None:
        raise ValueError(
            "url must be https://huggingface.co/<owner>/<repo>/resolve/<40-hex revision>/<file>, with the folders of"
            " the file before it; a branch or tag name is refused because it can move"
        )
    if {match["owner"], match["repo"], *match["folder"].split("/")} & _DOT_NAMES:
        raise ValueError("url has an invalid repository or folder name")
    if match["file"] != file:
        raise ValueError(f"url names the file {match['file']!r}, not {file!r}")


class _Licensed(BaseModel):
    """Fields shared by every profile. Strict, frozen, and closed: an unknown field is an error."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    id: str = Field(pattern=ID_PATTERN)
    display_name: str = Field(min_length=1, max_length=80)
    license: str = Field(min_length=1)
    license_url: str

    @field_validator("license_url")
    @classmethod
    def _license_url_is_https(cls, value: str) -> str:
        if not _LICENSE_URL.match(value):
            raise ValueError("must be an https:// URL")
        return value


def _check_model_file(file: str, url: str, extension: str) -> None:
    """Raises ValueError unless `file` is a name with `extension` and `url` pins that file."""
    if not re.fullmatch(rf"{_FILE_STEM}\.{extension}", file):
        raise ValueError(f"file {file!r} must match {_FILE_STEM}.{extension}")
    _check_pinned_url(url, file)


class _Profile(_Licensed):
    """Fields shared by the text and the image profiles: the tiers that run them and those they are the default of."""

    # Absent when the profile runs on every tier, as for every image profile.
    min_tier: Tier | None = None
    # The tiers on which this profile is the default; empty for a profile that is never one.
    default_tiers: list[Tier] = Field(default_factory=list)

    @field_validator("default_tiers")
    @classmethod
    def _tiers_are_distinct(cls, value: list[Tier]) -> list[Tier]:
        if len(set(value)) != len(value):
            raise ValueError("must list each tier once")
        return value

    @property
    def runs_on(self) -> tuple[Tier, ...]:
        """The tiers that run this profile: its minimum tier and every tier above it."""
        return ("target",) if self.min_tier == "target" else ("reduced", "target")


class TextProfile(_Profile):
    """A GGUF model of the text runtime, with the launch values and presets that profile needs."""

    file: str
    url: str
    bytes: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    template: TextTemplate
    context_size: Literal[4096, 6144, 8192, 12288, 16384, 24576]
    moe: bool
    vram_required_mib: int = Field(gt=0)
    vram_preferred_mib: int = Field(gt=0)
    sampler: SamplerPreset
    use_mmap: bool
    kv_quant: Literal["f16", "q8_0"]
    batch_size: Literal[128, 256, 512, 1024, 2048]
    swa_padding: Literal[0, 1024, 2048]
    smart_cache: Literal[0, 2]
    # A path under docs/verification/ once a quality protocol has been run for the profile (ADR 0034).
    quality_evidence: str | None

    @model_validator(mode="after")
    def _file_and_url_agree(self) -> Self:
        _check_model_file(self.file, self.url, "gguf")
        return self

    @field_validator("quality_evidence")
    @classmethod
    def _evidence_is_under_verification(cls, value: str | None) -> str | None:
        if value is None:
            return value
        path = PurePosixPath(value)
        inside = path.parts[: len(_EVIDENCE_ROOT.parts)] == _EVIDENCE_ROOT.parts
        names = path.parts[len(_EVIDENCE_ROOT.parts) :]
        if (
            path.is_absolute()
            or "\\" in value
            or not inside
            or not names
            or not path.name.endswith(".md")
            or not all(_EVIDENCE_NAME.match(part) for part in names)
        ):
            raise ValueError("must be null or a Markdown path under docs/verification/")
        return value

    @model_validator(mode="after")
    def _levers_fit_the_profile(self) -> Self:
        # SWA padding serves only the sliding-window attention of the `gemma4` family, which no shipped profile uses.
        if self.swa_padding > 0 and self.template != "gemma4":
            raise ValueError("swa_padding above 0 is allowed only for a gemma4 profile")
        if self.smart_cache > 0 and self.min_tier != "target":
            raise ValueError("smart_cache 2 is allowed only for a target-tier profile")
        if self.vram_preferred_mib < self.vram_required_mib:
            raise ValueError("vram_preferred_mib must not be below vram_required_mib")
        return self


class _PinnedFile(BaseModel):
    """One file of a profile that lists several, at its pinned revision."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    file: str
    url: str
    bytes: int = Field(gt=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ImageFile(_PinnedFile):
    """One file of an image profile without a single checkpoint, in the folder of its role."""

    role: ImageRole

    @model_validator(mode="after")
    def _file_and_url_agree(self) -> Self:
        if not _IMAGE_FILE.fullmatch(self.file):
            raise ValueError(f"file {self.file!r} must match {_IMAGE_FILE.pattern}")
        _check_pinned_url(self.url, self.file)
        return self


class ImageProfile(_Profile):
    """A model of the image runtime: one SDXL checkpoint, with `file`, `url`, `bytes` and `sha256` as a text profile
    has them, or `files`, one for each role. The fields of the other form are None."""

    file: str | None = None
    url: str | None = None
    bytes: int | None = Field(default=None, gt=0)
    sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    files: list[ImageFile] | None = None
    architecture: ImageArchitecture
    # What the network predicts: noise for an SDXL checkpoint, the flow between noise and picture for the others.
    prediction: Literal["epsilon", "flow"]
    defaults: ImagePreset
    # True on the one realistic profile that is used while the user has chosen none. It is no tier's default, because
    # setup downloads those and a realistic model comes only when the user asks for it (ADR 0104).
    realistic_default: bool = False

    @property
    def style(self) -> RenderStyle:
        """The style this profile draws, which is the one of its prompt preset."""
        return PRESET_STYLES[self.defaults]

    @model_validator(mode="after")
    def _defaults_fit_the_style(self) -> Self:
        if self.style == "realistic" and self.default_tiers:
            raise ValueError("a realistic profile must list no default tier, because setup downloads those profiles")
        if self.realistic_default and self.style != "realistic":
            raise ValueError("realistic_default is allowed only for a realistic profile")
        return self

    @model_validator(mode="after")
    def _one_checkpoint_or_one_file_for_each_role(self) -> Self:
        given = [name for name in ("file", "url", "bytes", "sha256") if getattr(self, name) is not None]
        if self.files is not None:
            if given:
                raise ValueError(f"a profile with files has no {given[0]} of its own")
            if sorted(item.role for item in self.files) != sorted(IMAGE_ROLES):
                raise ValueError(f"files must hold exactly one file for each of {', '.join(IMAGE_ROLES)}")
        elif self.file is None or self.url is None or len(given) != 4:
            raise ValueError("a profile needs file, url, bytes and sha256, or files")
        else:
            _check_model_file(self.file, self.url, "safetensors")
        return self

    @model_validator(mode="after")
    def _a_graph_draws_with_it(self) -> Self:
        if self.architecture != PRESET_ARCHITECTURES[self.defaults]:
            raise ValueError(
                f"defaults {self.defaults} needs the architecture {PRESET_ARCHITECTURES[self.defaults]}, not "
                f"{self.architecture}"
            )
        is_checkpoint = self.architecture == "sdxl"
        if is_checkpoint == (self.files is not None):
            raise ValueError(f"the architecture {self.architecture} needs {'one file' if is_checkpoint else 'files'}")
        if self.prediction != ("epsilon" if is_checkpoint else "flow"):
            raise ValueError(f"the architecture {self.architecture} has no graph for the prediction {self.prediction}")
        return self


class SpeechFile(_PinnedFile):
    """One file of a speech profile, at its pinned revision."""

    @model_validator(mode="after")
    def _file_and_url_agree(self) -> Self:
        if not _SPEECH_FILE.fullmatch(self.file):
            raise ValueError(f"file {self.file!r} must match {_SPEECH_FILE.pattern}")
        _check_pinned_url(self.url, self.file)
        return self


class SpeechProfile(_Licensed):
    """A model of the speech runtime, one or more files in `speech/<id>/` of the models volume. It has no tier and is
    no tier's default, because it is optional and runs on the processor (ADR 0092)."""

    task: SpeechTask
    files: list[SpeechFile] = Field(min_length=1)

    @model_validator(mode="after")
    def _file_names_are_distinct(self) -> Self:
        names = [item.file for item in self.files]
        if len(set(names)) != len(names):
            raise ValueError("files must have distinct names")
        return self


class VisionFile(_PinnedFile):
    """The file of a vision profile, at its pinned revision."""

    @model_validator(mode="after")
    def _file_and_url_agree(self) -> Self:
        if not _VISION_FILE.fullmatch(self.file):
            raise ValueError(f"file {self.file!r} must match {_VISION_FILE.pattern}")
        _check_pinned_url(self.url, self.file)
        return self


class VisionProfile(_Licensed):
    """The model that reads the look of a character in a picture (ADR 0116), one file in `vision/<id>/` of the models
    volume. The speech runtime runs it on the processor, so like a speech profile it is optional and has no tier."""

    files: list[VisionFile] = Field(min_length=1, max_length=1)


CatalogProfile = TextProfile | ImageProfile | SpeechProfile | VisionProfile


@dataclass(frozen=True)
class StoredFile:
    """One file of a catalog profile as the models volume holds it: its path under the root of the volume, its size in
    bytes and its SHA-256."""

    path: str
    bytes: int
    sha256: str


def stored_files(profile: CatalogProfile) -> tuple[StoredFile, ...]:
    """Returns every file of `profile`, where the download tool puts it (lyrveil.tools.models). A profile is usable
    only when all of them are there."""
    if isinstance(profile, TextProfile):
        return (StoredFile(f"{FOLDERS['text']}/{profile.file}", profile.bytes, profile.sha256),)
    if isinstance(profile, SpeechProfile | VisionProfile):
        folder = f"{SPEECH_FOLDER if isinstance(profile, SpeechProfile) else VISION_FOLDER}/{profile.id}"
        return tuple(StoredFile(f"{folder}/{item.file}", item.bytes, item.sha256) for item in profile.files)
    if profile.files is not None:
        return tuple(
            StoredFile(f"{IMAGE_ROLE_FOLDERS[item.role]}/{profile.id}/{item.file}", item.bytes, item.sha256)
            for item in profile.files
        )
    # The validator let the profile through, so the three are there.
    assert profile.file is not None
    assert profile.bytes is not None
    assert profile.sha256 is not None
    return (StoredFile(f"{FOLDERS['image']}/{profile.file}", profile.bytes, profile.sha256),)


class Catalog(BaseModel):
    """The whole catalog: unique identifiers, exactly one default text and anime image profile for each tier, exactly
    one realistic default image profile, exactly one speech profile for each task, and exactly one vision profile."""

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    schema_version: Literal[1]
    text: list[TextProfile]
    image: list[ImageProfile]
    speech: list[SpeechProfile]
    vision: list[VisionProfile]

    @model_validator(mode="after")
    def _identifiers_and_defaults(self) -> Self:
        identifiers = [profile.id for profile in self.profiles]
        repeated = sorted({name for name in identifiers if identifiers.count(name) > 1})
        if repeated:
            raise ValueError(f"identifiers must be unique; repeated: {', '.join(repeated)}")
        for kind, profiles in (("text", self.text), ("image", self.image)):
            for tier in TIERS:
                defaults = [profile.id for profile in profiles if tier in profile.default_tiers]
                if len(defaults) != 1:
                    raise ValueError(
                        f"the {tier} tier needs exactly one default {kind} profile, found {len(defaults)}"
                        + (f": {', '.join(defaults)}" if defaults else "")
                    )
        for profile in (*self.text, *self.image):
            for tier in profile.default_tiers:
                if tier not in profile.runs_on:
                    raise ValueError(f"{profile.id} is the {tier} default but needs the {profile.min_tier} tier")
        realistic = [profile.id for profile in self.image if profile.realistic_default]
        if len(realistic) != 1:
            raise ValueError(
                f"the image list needs exactly one realistic default profile, found {len(realistic)}"
                + (f": {', '.join(realistic)}" if realistic else "")
            )
        for task in SPEECH_TASKS:
            found = [profile.id for profile in self.speech if profile.task == task]
            if len(found) != 1:
                raise ValueError(
                    f"the speech list needs exactly one {task} profile, found {len(found)}"
                    + (f": {', '.join(found)}" if found else "")
                )
        if len(self.vision) != 1:
            raise ValueError(f"the vision list needs exactly one profile, found {len(self.vision)}")
        return self

    @property
    def profiles(self) -> tuple[CatalogProfile, ...]:
        """Every profile: the text ones, the image ones, the speech ones, then the vision one, each in file order."""
        return (*self.text, *self.image, *self.speech, *self.vision)

    def default_text(self, tier: Tier) -> TextProfile:
        """Returns the default text profile of tier. Exactly one exists, because validation requires it."""
        return next(profile for profile in self.text if tier in profile.default_tiers)

    def default_image(self, tier: Tier, style: RenderStyle = "anime") -> ImageProfile:
        """Returns the default image profile of `style`: that of `tier` for anime, and the same one on every tier for
        realistic. Exactly one exists, because validation requires it."""
        if style == "realistic":
            return next(profile for profile in self.image if profile.realistic_default)
        return next(profile for profile in self.image if tier in profile.default_tiers)


def parse_catalog(document: Any) -> Catalog:
    """Returns the validated catalog of a decoded JSON document. Raises CatalogError listing every problem."""
    try:
        return Catalog.model_validate(document)
    except ValidationError as error:
        problems = []
        for item in error.errors(include_url=False, include_input=False):
            location = ".".join(str(part) for part in item["loc"])
            problems.append(f"{location}: {item['msg']}" if location else item["msg"])
        raise CatalogError("The model catalog is invalid:\n  " + "\n  ".join(problems)) from None


def load_catalog(path: Path) -> Catalog:
    """Reads and validates the catalog file at path. Raises CatalogError when it is missing, unreadable or invalid."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        raise CatalogError(f"The model catalog {path} could not be read: {error}") from error
    try:
        document = json.loads(text)
    except ValueError as error:
        raise CatalogError(f"The model catalog {path} is not valid JSON: {error}") from error
    return parse_catalog(document)


def custom_sampler_preset(_template: TextTemplate) -> SamplerPreset:
    """Returns the sampler preset of a custom text profile: always `generic`, whatever the template family."""
    return CUSTOM_SAMPLER_PRESET
