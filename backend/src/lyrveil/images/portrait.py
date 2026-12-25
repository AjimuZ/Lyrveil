"""The portrait of a new character, drawn without a text model: the fixed scene, the prompt and the ComfyUI graph that
the Forgia personaggi app sends to the image runtime before it writes a character picture (ADR 0073). The backend draws
the card of a character that is not saved yet with the same scene and prompt (ADR 0109). It imports no database code, so
the app can load it from the repository with only pydantic and Pillow."""

from dataclasses import dataclass
from typing import Any

from lyrveil.catalog import ImagePreset
from lyrveil.domain.card import CharacterCard, VisualProfile
from lyrveil.images.settings import DEFAULT_SETTINGS, ImageSettings
from lyrveil.images.visual_consistency import FinalPrompt, ImageScene, VisualConsistencyService
from lyrveil.images.workflows import MAX_SEED, Aspect, build_workflow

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


def portrait_prompt(visual: VisualProfile, age: int, preset: ImagePreset) -> FinalPrompt:
    """Returns the prompts of the portrait of a character that looks like `visual`: PORTRAIT_SCENE through the same
    builder, vocabulary, house style and safety negative as every image of the backend. A tag of the look that no
    picture draws is left out, as in every image (ADR 0103)."""
    return VisualConsistencyService().build(visual, age, PORTRAIT_SCENE, preset)


def portrait(card: CharacterCard, seed: int, settings: ImageSettings | None = None) -> Portrait:
    """Returns the portrait of `card` with `seed`: the prompts of portrait_prompt and the graph of
    ImageSettings.workflow_spec at the settings' quality, square, as an avatar job renders it. `settings` defaults to
    the catalog's default image profile of the card's style at **Alta**, whatever the user chose for the images of the
    backend (ADR 0088, ADR 0104). Raises ValueError for a seed outside 0 to MAX_SEED.
    """
    if not 0 <= seed <= MAX_SEED:
        raise ValueError(f"the seed must be between 0 and {MAX_SEED}")
    chosen = settings or DEFAULT_SETTINGS[card.visual.render_style]
    built = portrait_prompt(card.visual, card.identity.age, chosen.preset)
    workflow = build_workflow(
        chosen.workflow_spec(
            quality=chosen.quality, aspect=PORTRAIT_ASPECT, positive=built.positive, negative=built.negative, seed=seed
        )
    )
    return Portrait(built.positive, built.negative, seed, workflow)
