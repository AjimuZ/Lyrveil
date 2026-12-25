"""The settings an image takes besides its request (docs/image-generation.md, Default parameters). A module of its own
with no database import, so that a tool outside the backend, such as the Forgia personaggi app, draws with the same
values (ADR 0073)."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from types import MappingProxyType

from lyrveil.catalog import PRESET_STYLES, ImagePreset, ImageProfile
from lyrveil.domain.card import RenderStyle
from lyrveil.images.workflows import Aspect, QualityPreset, WorkflowSpec


def can_draw(profile: ImageProfile) -> bool:
    """Returns whether a graph of lyrveil.images.workflows draws with `profile`: the only one there is loads a single
    checkpoint, so a profile with several files cannot be chosen yet."""
    return profile.files is None


@dataclass(frozen=True)
class ImageSettings:
    """What an image takes besides its request: the image profile's checkpoint, its prompt preset, the default quality
    and the sampler values of docs/image-generation.md (Default parameters).

    The defaults are the documented ones of `noobai-xl-1.1`, the catalog's default anime profile on every tier (ADR
    0051); a unit test keeps the two the same. The sampler values of another preset are in PRESET_SETTINGS, so build the
    settings of a profile with `for_profile` or `for_checkpoint`. The backend's own come from the user's choice, through
    `ModelProfiles.image_settings` (ADR 0088). `checkpoint_file` always comes from the catalog or a registered custom
    profile, never from user text.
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

    @property
    def render_style(self) -> RenderStyle:
        """The style that these settings draw, which is the one of their prompt preset."""
        return PRESET_STYLES[self.preset]

    def workflow_spec(
        self,
        *,
        quality: QualityPreset,
        aspect: Aspect,
        positive: str,
        negative: str,
        seed: int,
        tiled: bool = False,
        steps: int | None = None,
        cfg: float | None = None,
    ) -> WorkflowSpec:
        """Returns the graph of one image drawn with these settings: their checkpoint and sampler values, with `steps`
        and `cfg` when a request gave its own. Every image of the backend and the portrait of the Forgia personaggi app
        are built through it, so the app draws with the graph and quality of an avatar job (ADR 0073) while the user
        keeps the default profile and **Alta** (ADR 0088)."""
        return WorkflowSpec(
            preset=quality,
            aspect=aspect,
            ckpt_name=self.checkpoint_file,
            positive=positive,
            negative=negative,
            seed=seed,
            tiled=tiled,
            steps=self.steps if steps is None else steps,
            cfg=self.cfg if cfg is None else cfg,
            sampler=self.sampler,
            scheduler=self.scheduler,
            clip_skip=self.clip_skip,
            refine_steps=self.refine_steps,
            refine_denoise=self.refine_denoise,
        )

    @staticmethod
    def for_profile(profile: ImageProfile, quality: QualityPreset = "alta") -> "ImageSettings":
        """Returns the settings of a catalog image profile, with the documented sampler values of its preset. Raises
        ValueError for a profile that `can_draw` refuses."""
        if profile.file is None:
            raise ValueError(f"no graph draws with the files of the image profile {profile.id}")
        return ImageSettings.for_checkpoint(
            profile.id, profile.file, profile.sha256, preset=profile.defaults, quality=quality
        )

    @staticmethod
    def for_checkpoint(
        profile_id: str,
        checkpoint_file: str,
        checkpoint_sha256: str | None,
        *,
        preset: ImagePreset,
        quality: QualityPreset = "alta",
    ) -> "ImageSettings":
        """Returns the settings of a checkpoint, from the catalog or registered, that draws with `preset`: the preset's
        sampler values (PRESET_SETTINGS)."""
        return replace(
            PRESET_SETTINGS[preset],
            profile_id=profile_id,
            checkpoint_file=checkpoint_file,
            checkpoint_sha256=checkpoint_sha256,
            quality=quality,
        )


PRESET_SETTINGS: Mapping[ImagePreset, ImageSettings] = MappingProxyType(
    {
        "illustrious": ImageSettings(preset="illustrious"),
        "noobai": ImageSettings(),
        # The settings of the Juggernaut XL Ragnarok card, with the CFG of its portraits for both passes (ADR 0105). The
        # card says nothing about CLIP skip: 2 is the layer SDXL was trained with.
        "photo": ImageSettings(
            preset="photo",
            steps=30,
            cfg=5.0,
            sampler="dpmpp_2m_sde",
            scheduler="karras",
            refine_steps=15,
            refine_denoise=0.33,
        ),
    }
)
"""The documented sampler values of each prompt preset (docs/image-generation.md, First pass and Quality presets). The
checkpoint named in them is a placeholder that for_checkpoint always replaces."""

DEFAULT_SETTINGS: Mapping[RenderStyle, ImageSettings] = MappingProxyType(
    {
        "anime": ImageSettings(),
        "realistic": ImageSettings.for_checkpoint(
            "juggernaut-xl-ragnarok", "juggernautXL_ragnarok.safetensors", None, preset="photo"
        ),
    }
)
"""The settings of the catalog's default profile of each style at **Alta**, for a caller that cannot read the user's
choice (ADR 0104). A unit test keeps them the same as the catalog."""

ImageSettingsSource = ImageSettings | Callable[[str | None, RenderStyle], ImageSettings]
"""Image settings, fixed or read again for each job: `ModelProfiles.image_settings` follows the user's choice. The
callable takes the image profile a job asks for, or None for the active one, and the style of the picture."""


def current_image_settings(source: ImageSettingsSource, profile_id: str | None, style: RenderStyle) -> ImageSettings:
    """Returns the settings `source` gives now for a picture in `style`: what the callable returns for `profile_id`,
    or the fixed value. A fixed value of the other style gives way to DEFAULT_SETTINGS, so a picture is never drawn
    in a style its character does not have."""
    if callable(source):
        return source(profile_id, style)
    return source if source.render_style == style else DEFAULT_SETTINGS[style]
