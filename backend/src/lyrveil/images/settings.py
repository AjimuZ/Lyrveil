"""The settings an image takes besides its request (docs/image-generation.md, Default parameters). A module of its own
with no database import, so that a tool outside the backend, such as the Forgia personaggi app, draws with the same
values (ADR 0073)."""

from dataclasses import dataclass
from typing import Self

from lyrveil.catalog import ImagePreset, ImageProfile
from lyrveil.images.workflows import Aspect, QualityPreset, WorkflowSpec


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
        are built through it, so the app draws with the same graph and quality as an avatar job (ADR 0073)."""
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
