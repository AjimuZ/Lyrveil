"""The portrait of a new character, drawn without a text model: the fixed scene, the prompt and the ComfyUI graph that
the Forgia personaggi app sends to the image runtime before it writes a character picture (ADR 0073). It imports no
database code, so the app can load it from the repository with only pydantic and Pillow."""

from dataclasses import dataclass
from typing import Any

from lyrveil.domain.card import CharacterCard
from lyrveil.images.settings import ImageSettings
from lyrveil.images.visual_consistency import ImageScene, VisualConsistencyService
from lyrveil.images.workflows import MAX_SEED, Aspect, WorkflowSpec, build_workflow

# The scene the text model writes for an avatar, "ritratto del personaggio, primo piano del viso, sguardo verso chi
# guarda, sfondo semplice", as the avatars of the showcase characters hold it: a smiling close-up in the usual clothes
# and soft light, with no place.
PORTRAIT_SCENE = ImageScene(
    schema_version=1,
    framing="close-up",
    angle=None,
    expression=["smile", "looking at viewer"],
    pose=[],
    outfit="usual",
    scene_clothing=[],
    location=[],
    time_of_day=None,
    lighting=["soft lighting"],
    objects=[],
    extra_negative=[],
)
# Avatars are square, as `POST /characters/{id}/assets/generate` draws them.
PORTRAIT_ASPECT: Aspect = "square"


@dataclass(frozen=True)
class Portrait:
    """What a portrait sends to ComfyUI: the prompts, the seed and the API-format graph, whose `SaveImage` node writes
    one PNG."""

    positive: str
    negative: str
    seed: int
    workflow: dict[str, Any]


def portrait(card: CharacterCard, seed: int, settings: ImageSettings | None = None) -> Portrait:
    """Returns the portrait of `card` with `seed`: PORTRAIT_SCENE through the same builder, house style and safety
    negative as every image of the backend, at the settings' quality, square. `settings` defaults to the catalog's
    default image profile.

    Raises ValueError for a seed outside 0 to MAX_SEED, and what the builder raises: ContentPolicyBlockedError when a
    tag of the card's look is blocked.
    """
    if not 0 <= seed <= MAX_SEED:
        raise ValueError(f"the seed must be between 0 and {MAX_SEED}")
    chosen = settings or ImageSettings()
    built = VisualConsistencyService().build(card.visual, card.identity.age, PORTRAIT_SCENE, chosen.preset)
    workflow = build_workflow(
        WorkflowSpec(
            preset=chosen.quality,
            aspect=PORTRAIT_ASPECT,
            ckpt_name=chosen.checkpoint_file,
            positive=built.positive,
            negative=built.negative,
            seed=seed,
            steps=chosen.steps,
            cfg=chosen.cfg,
            sampler=chosen.sampler,
            scheduler=chosen.scheduler,
            clip_skip=chosen.clip_skip,
            refine_steps=chosen.refine_steps,
            refine_denoise=chosen.refine_denoise,
        )
    )
    return Portrait(built.positive, built.negative, seed, workflow)
