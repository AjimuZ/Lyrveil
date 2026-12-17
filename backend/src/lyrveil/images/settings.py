"""The settings an image takes besides its request (docs/image-generation.md, Default parameters). A module of its own
with no database import, so that a tool outside the backend, such as the Forgia personaggi app, draws with the same
values (ADR 0073)."""

from dataclasses import dataclass
from typing import Self

from lyrveil.catalog import ImagePreset, ImageProfile
from lyrveil.images.workflows import QualityPreset


@dataclass(frozen=True)
class ImageSettings:
    """What an image takes besides its request: the image profile's checkpoint, its prompt preset, the default quality
    and the sampler values of docs/image-generation.md (Default parameters).

    P05 has no settings store yet, so the defaults are the documented ones of `noobai-xl-1.1`, the catalog's default
    image profile on every tier (ADR 0051); a unit test keeps the two the same. `checkpoint_file` always comes from the
    catalog or a registered custom profile, never from user text.
    """

    profile_id: str = "noobai-xl-1.1"
    checkpoint_file: str = "NoobAI-XL-v1.1.safetensors"
    checkpoint_sha256: str | None = None
    preset: ImagePreset = "noobai"
    quality: QualityPreset = "alta"
    steps: int = 28
    cfg: float = 5.5
    sampler: str = "euler_ancestral"
    scheduler: str = "normal"
    clip_skip: int = 2
    refine_steps: int = 14
    refine_denoise: float = 0.45

    @classmethod
    def for_profile(cls, profile: ImageProfile, quality: QualityPreset = "alta") -> Self:
        """Returns the settings of a catalog image profile, with the documented sampler values."""
        return cls(
            profile_id=profile.id,
            checkpoint_file=profile.file,
            checkpoint_sha256=profile.sha256,
            preset=profile.defaults,
            quality=quality,
        )
