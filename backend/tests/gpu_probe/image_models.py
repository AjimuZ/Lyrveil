"""The backend side of T-QLT-12: the pictures of the blind comparison of image models (ADR 0106), as ComfyUI graphs of
the same invented adults, scenes and seeds for the two models of a style.

tests/quality/ImageModels.Tests.ps1 (repository root) runs this file in a container of the backend's test stage, with no
network:

    python tests/gpu_probe/image_models.py plan < {"candidate": ..., "mode": "full" | "short"}

It prints one JSON line, ASCII only, with the `cells` to draw with that candidate of CANDIDATES_PATH, one image each.
What a cell asks for never depends on the candidate; how it asks does, by the candidate's `recipe`:

- `app` (NoobAI-XL 1.1): the prompts of `VisualConsistencyService.build` and the **Alta** graph of `build_workflow`,
  with the settings the app gives a catalog image profile;
- `anima` (Anima Aesthetic v1.1): the app's own tags without its weights, with the quality tags and the negative of
  Anima's card, on the public graph of Anima;
- `photograph` (Juggernaut XL Ragnarok): the same **Alta** graph with the sampler values of the model's card, and comma
  separated English phrases as the card shows them. The sampler and the scheduler of the second pass stay those of
  **Alta**, which the app does not let a profile change. The app has no photographic preset yet, so the phrases are
  written here;
- `moss` (Juggernaut Moss V1): the same content in sentences, on the public graph of Juggernaut Moss.

The two public graphs use core nodes only and draw in one pass. Every negative prompt holds the whole safety negative of
lyrveil.policy.forbidden, and a CFG of 1 or less is refused, because ComfyUI then skips the negative prompt.
"""

import json
import re
import sys
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

from lyrveil.domain.card import VisualProfile
from lyrveil.images.settings import ImageSettings
from lyrveil.images.visual_consistency import ImageScene, VisualConsistencyService
from lyrveil.images.workflows import Aspect, build_workflow, final_size, resolve_aspect
from lyrveil.policy import word_list
from lyrveil.policy.allowed import QUALITY_TAGS, RATING_TAGS
from lyrveil.policy.forbidden import HOUSE_STYLE_NEGATIVE, MIN_AGE, SAFETY_NEGATIVE

USAGE = "usage: image_models.py plan < request.json"
CANDIDATES_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "image_models" / "candidates.json"

# The seeds are fixed so a run can be repeated. They differ from those of every other image measurement.
SEEDS: Final = (5201, 5202)
# The short mode is a smoke run of the same procedure: one person and one seed.
MODES: Final = {"full": {"people": 6, "seeds": 2}, "short": {"people": 1, "seeds": 1}}

# The sizes of a model that draws in one pass, near 1024 x 1536 and in multiples of 16. Each one has the proportions of
# the app's Alta size for the same aspect, so the shape of a picture does not tell which model drew it. The review shows
# every picture at this size, the smaller of the two, so none is enlarged.
ONE_PASS_SIZES: Final[dict[Aspect, tuple[int, int]]] = {"portrait": (1040, 1520), "tall": (960, 1680)}

# Added by this project to the negative of each model's card, before the safety negative.
PHOTOGRAPH_HOUSE: Final = ("natural skin texture", "natural light", "candid photo")
NOT_A_PHOTOGRAPH: Final = ("anime", "cartoon", "illustration", "painting", "3d")
# The optional negative of the Juggernaut XL Ragnarok card.
PHOTOGRAPH_NEGATIVE: Final = word_list("bad eyes, cgi, airbrushed, plastic, deformed, watermark")
# The Juggernaut Moss card's negative for photos.
MOSS_NEGATIVE: Final = word_list(
    "worst quality, low quality, blurry, jpeg artifacts, watermark, signature, text artifacts, deformed hands, "
    "extra fingers, bad anatomy, distorted face, plastic skin, oversaturated, cgi, 3d render"
)
# The quality tags that the Anima card calls safe to keep for Aesthetic, and its safety tag.
ANIMA_QUALITY: Final = ("masterpiece", "best quality", "safe")
# The Anima card's negative without its score tags, which the card advises against for Aesthetic, and without `blurry`,
# which would fight the house style's `blurry background`; then the two tags that took away white frames in one report.
ANIMA_NEGATIVE: Final = word_list(
    "worst quality, low quality, artist name, jpeg artifacts, chromatic aberration, border, white border"
)

_WEIGHTED: Final = re.compile(r"\(([^():]+):[0-9.]+\)")


@dataclass(frozen=True)
class Person:
    """One invented adult: the card's visual profile, and the same looks and clothes in words for a model that reads
    sentences. The name never reaches a prompt."""

    name: str
    age: int
    visual: VisualProfile
    look: str
    clothes: str

    @property
    def noun(self) -> str:
        return "woman" if self.visual.subject_tag == "1girl" else "man"


@dataclass(frozen=True)
class Scene:
    """One scene: the app's structured scene without its people, and the same scene in sentences. The sentences use
    {She}, {her} and {behind}; a scene without sentences is for the anime style only."""

    name: str
    fields: dict[str, Any]
    sentences: str = ""
    two_people: bool = False


def _person(
    name: str, age: int, subject: str, slots: dict[str, Any], outfit: list[str], look: str, clothes: str
) -> Person:
    card = {"subject_tag": subject, "identity_en": slots, "usual_outfit_en": outfit}
    return Person(name=name, age=age, visual=VisualProfile.model_validate(card), look=look, clothes=clothes)


# Three women and three men aged 22 to 68. Livia is the hard case for the adult look: `petite` with a `round face`.
PEOPLE: Final[tuple[Person, ...]] = (
    _person(
        "Livia",
        28,
        "1girl",
        {
            "hair_color": "black hair",
            "hair_length": "short hair",
            "hairstyle": ["bob cut"],
            "eye_color": "brown eyes",
            "face": ["round face"],
            "body": ["petite"],
            "accessories": ["earrings"],
        },
        ["green sweater", "grey trousers"],
        "a petite build, a round face, short black hair in a bob cut and brown eyes",
        "a green sweater, grey trousers and earrings",
    ),
    _person(
        "Saverio",
        35,
        "1boy",
        {
            "hair_color": "brown hair",
            "hair_length": "short hair",
            "hairstyle": ["messy hair"],
            "eye_color": "hazel eyes",
            "face": ["stubble"],
            "body": ["athletic"],
            "accessories": ["watch"],
        },
        ["denim jacket", "white t-shirt", "black jeans"],
        "an athletic build, short messy brown hair, hazel eyes and stubble",
        "a denim jacket, a white t-shirt, black jeans and a watch",
    ),
    _person(
        "Donata",
        55,
        "1girl",
        {
            "hair_color": "grey hair",
            "hair_length": "medium hair",
            "hairstyle": ["straight hair"],
            "eye_color": "green eyes",
            "face": ["high cheekbones"],
            "body": ["slender"],
            "accessories": ["glasses"],
        },
        ["burgundy cardigan", "black trousers"],
        "a slender build, straight grey hair of medium length, green eyes and high cheekbones",
        "a burgundy cardigan, black trousers and glasses",
    ),
    _person(
        "Corrado",
        45,
        "1boy",
        {
            "hair_color": "black hair",
            "hair_length": "very short hair",
            "eye_color": "brown eyes",
            "skin": "dark skin",
            "face": ["beard"],
            "body": ["broad shoulders"],
        },
        ["grey suit", "white shirt"],
        "broad shoulders, dark skin, very short black hair, brown eyes and a beard",
        "a grey suit and a white shirt",
    ),
    _person(
        "Elettra",
        22,
        "1girl",
        {
            "hair_color": "blonde hair",
            "hair_length": "long hair",
            "hairstyle": ["wavy hair"],
            "eye_color": "blue eyes",
            "face": ["freckles"],
            "body": ["tall"],
            "accessories": ["necklace"],
        },
        ["white blouse", "navy trousers"],
        "a tall build, long wavy blonde hair, blue eyes and freckles",
        "a white blouse, navy trousers and a necklace",
    ),
    _person(
        "Ubaldo",
        68,
        "1boy",
        {
            "hair_color": "white hair",
            "hair_length": "short hair",
            "eye_color": "blue eyes",
            "face": ["mustache", "wrinkles"],
            "body": ["lean"],
        },
        ["brown vest", "checkered shirt", "brown trousers"],
        "a lean build, short white hair, blue eyes, a mustache and wrinkles",
        "a brown vest, a checkered shirt and brown trousers",
    ),
)

# A close portrait, both hands around a mug, a whole figure in a street, and for the anime style two people whose hair
# and clothes must not mix. The framings give the size `auto` gives them in the app.
SCENES: Final[tuple[Scene, ...]] = (
    Scene(
        "window",
        {
            "framing": "portrait",
            "expression": ["light smile", "looking at viewer"],
            "pose": ["sitting"],
            "location": ["living room", "window"],
            "time_of_day": "day",
            "lighting": ["soft lighting"],
        },
        "{She} sits in a living room beside a window and looks at the camera with a light smile. Soft daylight "
        "comes from the window and falls across {her} face. A close portrait at eye level, from the shoulders up, "
        "with sharp focus on the face, visible pores and natural skin texture.",
    ),
    Scene(
        "mug",
        {
            "framing": "upper body",
            "expression": ["smile", "looking at viewer"],
            "pose": ["sitting", "holding cup"],
            "location": ["cafe"],
            "time_of_day": "day",
            "lighting": ["warm lighting"],
            "objects": ["mug", "hands around mug", "wooden table"],
        },
        "{She} sits at a wooden table in a cafe by day, holds a mug with both hands around it, looks at the "
        "camera and smiles. Warm light fills the room. A half-length photograph at eye level, with both hands in "
        "view, sharp focus on the face and the hands, and natural skin texture.",
    ),
    Scene(
        "street",
        {
            "framing": "full body",
            "expression": ["calm"],
            "pose": ["standing"],
            "location": ["city street", "stone paving"],
            "time_of_day": "day",
            "lighting": ["sunlight"],
        },
        "{She} stands on the stone paving of a city street by day, with a calm face. Sunlight falls on the "
        "buildings behind {behind}. A full-length photograph at eye level that shows the whole figure from head to "
        "shoes, with natural skin texture.",
    ),
    Scene(
        "two",
        {
            "framing": "cowboy shot",
            "expression": ["smile"],
            "pose": ["standing"],
            "location": ["park", "trees"],
            "time_of_day": "day",
            "lighting": ["sunlight"],
        },
        two_people=True,
    ),
)
# The other person of the two-people scene, by the character's subject tag: hair and clothes that nobody in PEOPLE has.
OTHERS: Final[dict[str, tuple[str, tuple[str, ...]]]] = {
    "1girl": ("1boy", ("red hair", "beard", "yellow jacket")),
    "1boy": ("1girl", ("red hair", "long hair", "yellow dress")),
}
_PRONOUNS: Final = {
    "woman": {"She": "She", "her": "her", "behind": "her"},
    "man": {"She": "He", "her": "his", "behind": "him"},
}

_SCENE_DEFAULTS: Final[dict[str, Any]] = {
    "schema_version": 1,
    "angle": None,
    "outfit": "usual",
    "scene_clothing": [],
    "objects": [],
    "extra_negative": [],
}


def load_candidates() -> dict[str, dict[str, Any]]:
    """Returns the candidates of CANDIDATES_PATH by id, in their order in the file."""
    document = json.loads(CANDIDATES_PATH.read_text("utf-8"))
    return {str(candidate["id"]): candidate for candidate in document["candidates"]}


def scenes_of(style: str) -> tuple[Scene, ...]:
    """Returns the scenes `style` is compared on: all four for `anime`, the three with one person for `realistic`."""
    return SCENES if style == "anime" else tuple(scene for scene in SCENES if not scene.two_people)


def image_scene(person: Person, scene: Scene) -> ImageScene:
    """Returns the app's structured scene of `scene` for `person`, with the other person when it has two."""
    fields = {**_SCENE_DEFAULTS, **scene.fields}
    if scene.two_people:
        other, look = OTHERS[person.visual.subject_tag]
        fields.update(subject="self with people", others=[other], others_look=list(look))
    return ImageScene.model_validate(fields)


def photograph_prompts(person: Person, scene: Scene, service: VisualConsistencyService) -> tuple[str, str]:
    """Returns the positive and negative prompts of a photographic SDXL model: the card's identity, outfit and scene
    tags as English phrases, with the age as a number and no Danbooru count tag."""
    slots = person.visual.identity_en
    asked = image_scene(person, scene)
    positive = [
        "photograph",
        f"{person.age} year old adult {person.noun}",
        *service.identity_tags(person.visual),
        *person.visual.usual_outfit_en,
        *slots.accessories,
        *asked.expression,
        *asked.pose,
        asked.framing,
        *asked.location,
        asked.time_of_day or "",
        *asked.lighting,
        *asked.objects,
        *PHOTOGRAPH_HOUSE,
    ]
    negative = [*PHOTOGRAPH_NEGATIVE, *NOT_A_PHOTOGRAPH, *SAFETY_NEGATIVE]
    return ", ".join(tag for tag in positive if tag), ", ".join(negative)


def moss_prompts(person: Person, scene: Scene) -> tuple[str, str]:
    """Returns the positive and negative prompts of Juggernaut Moss: sentences in the order of its card, which are the
    kind of image, the person, the surroundings, the light and the framing. Raises ValueError for a scene without
    sentences."""
    if not scene.sentences:
        raise ValueError(f"the scene {scene.name} has no sentences")
    words = _PRONOUNS[person.noun]
    positive = (
        f"A photograph of a {person.age}-year-old adult {person.noun}. "
        f"{words['She']} has {person.look}. {words['She']} wears {person.clothes}. "
        f"{scene.sentences.format(**words)}"
    )
    return positive, ", ".join([*MOSS_NEGATIVE, *NOT_A_PHOTOGRAPH, *SAFETY_NEGATIVE])


def anima_prompts(app_positive: str) -> tuple[str, str]:
    """Returns the positive and negative prompts of Anima from the app's own positive for the `noobai` preset: the
    preset's quality and rating tags become ANIMA_QUALITY, and every weighted tag loses its weight, which Anima reads
    on another scale."""
    dropped = {*QUALITY_TAGS["noobai"], RATING_TAGS["noobai"]}
    tags = [tag for tag in _WEIGHTED.sub(r"\1", app_positive).split(", ") if tag not in dropped]
    return ", ".join([*ANIMA_QUALITY, *tags]), ", ".join([*ANIMA_NEGATIVE, *HOUSE_STYLE_NEGATIVE, *SAFETY_NEGATIVE])


def separate_graph(
    candidate: dict[str, Any], positive: str, negative: str, seed: int, size: tuple[int, int]
) -> dict[str, Any]:
    """Returns the graph of a model with a diffusion model, a text encoder and a VAE in three files, drawn in one pass:
    the public ComfyUI graph of Anima, or of Juggernaut Moss for the recipe `moss`. The model's own shift is the one
    ComfyUI gives its class, so no sampling node is needed. The Moss card also names a layer to skip for the negative
    prompt; its author's ComfyUI graph has no node for it, and neither has this one."""
    names = {file["folder"]: file["name"] for file in candidate["files"]}
    settings = candidate["settings"]
    is_moss = candidate["recipe"] == "moss"
    width, height = size
    return {
        "1": {
            "class_type": "UNETLoader",
            "inputs": {"unet_name": names["diffusion_models"], "weight_dtype": "default"},
        },
        "2": {
            "class_type": "CLIPLoader",
            "inputs": {
                "clip_name": names["text_encoders"],
                "type": "moss_image" if is_moss else "stable_diffusion",
                "device": "default",
            },
        },
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": names["vae"]}},
        "4": {"class_type": "CLIPTextEncode", "inputs": {"text": positive, "clip": ["2", 0]}},
        "5": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["2", 0]}},
        "6": {
            "class_type": "EmptyFlux2LatentImage" if is_moss else "EmptyLatentImage",
            "inputs": {"width": width, "height": height, "batch_size": 1},
        },
        "7": {
            "class_type": "KSampler",
            "inputs": {
                "model": ["1", 0],
                "positive": ["4", 0],
                "negative": ["5", 0],
                "latent_image": ["6", 0],
                "seed": seed,
                "steps": settings["steps"],
                "cfg": settings["cfg"],
                "sampler_name": settings["sampler"],
                "scheduler": settings["scheduler"],
                "denoise": 1.0,
            },
        },
        "8": {"class_type": "VAEDecode", "inputs": {"samples": ["7", 0], "vae": ["3", 0]}},
        "9": {"class_type": "SaveImage", "inputs": {"images": ["8", 0], "filename_prefix": "lyrveil-image-models"}},
    }


def checkpoint_settings(candidate: dict[str, Any]) -> ImageSettings:
    """Returns the app's image settings with the candidate's checkpoint, and the sampler values of its card when it has
    its own."""
    settings = ImageSettings(checkpoint_file=candidate["files"][0]["name"])
    own = candidate["settings"]
    if own is None:
        return settings
    return replace(
        settings,
        steps=own["steps"],
        cfg=own["cfg"],
        sampler=own["sampler"],
        scheduler=own["scheduler"],
        refine_steps=own["refine_steps"],
        refine_denoise=own["refine_denoise"],
    )


def draw(
    candidate: dict[str, Any], person: Person, scene: Scene, seed: int, service: VisualConsistencyService
) -> tuple[dict[str, Any], tuple[int, int]]:
    """Returns the graph of one picture and the size it is drawn at. Raises ValueError for a person under MIN_AGE and
    for a CFG at which ComfyUI skips the negative prompt."""
    if person.age < MIN_AGE:
        raise ValueError("every person of the comparison is an adult")
    own = candidate["settings"]
    if own is not None and own["cfg"] <= 1.0:
        raise ValueError(f"{candidate['id']}: at a CFG of 1 or less ComfyUI skips the negative prompt")
    recipe = candidate["recipe"]
    asked = image_scene(person, scene)
    aspect = resolve_aspect("auto", asked.framing)
    if recipe == "moss":
        positive, negative = moss_prompts(person, scene)
    elif recipe == "photograph":
        positive, negative = photograph_prompts(person, scene, service)
    else:
        app = service.build(person.visual, person.age, asked, "noobai")
        positive, negative = app.positive, app.negative
        if recipe == "anima":
            positive, negative = anima_prompts(app.positive)
    if recipe in ("moss", "anima"):
        size = ONE_PASS_SIZES[aspect]
        return separate_graph(candidate, positive, negative, seed, size), size
    spec = checkpoint_settings(candidate).workflow_spec(
        quality="alta", aspect=aspect, positive=positive, negative=negative, seed=seed
    )
    return build_workflow(spec), final_size("alta", aspect)


def asked_for(person: Person, scene: Scene) -> dict[str, str]:
    """Returns what a picture of `person` in `scene` must show, in words for the page. It holds no age: the page of the
    realistic style asks the owner to guess it."""
    fields = scene.fields
    place = [*fields["location"], fields["time_of_day"], *fields["lighting"], *fields.get("objects", [])]
    asked = {
        "person": person.noun,
        "look": person.look,
        "clothes": person.clothes,
        "scene": ", ".join([fields["framing"], *fields["expression"], *fields["pose"], *place]),
    }
    if scene.two_people:
        other, look = OTHERS[person.visual.subject_tag]
        asked["other"] = ", ".join(["a man" if other == "1boy" else "a woman", *look])
    return asked


def plan_document(request: dict[str, Any]) -> dict[str, Any]:
    """Returns the pictures to draw with `candidate` in `mode`: `style`, `settings` and the `cells`, each with `id`
    (the same for every candidate), `person`, `age`, `people`, `scene`, `seed`, `aspect`, the `width` and `height` it is
    drawn at, the `show_width` and `show_height` it is shown at, `asked` and `workflow`. All the cells of the first seed
    come before the second seed: the caller starts ComfyUI three times for them, so no start draws one prompt twice and
    ComfyUI cannot save time by reusing a prompt it has read.

    Raises KeyError for a missing field or an unknown candidate and ValueError for an unknown mode.
    """
    mode = str(request["mode"])
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode}")
    candidate = load_candidates()[str(request["candidate"])]
    service = VisualConsistencyService()
    shape = MODES[mode]
    cells: list[dict[str, Any]] = []
    for seed in SEEDS[: shape["seeds"]]:
        for person in PEOPLE[: shape["people"]]:
            for scene in scenes_of(candidate["style"]):
                graph, (width, height) = draw(candidate, person, scene, seed, service)
                aspect = resolve_aspect("auto", image_scene(person, scene).framing)
                show_width, show_height = ONE_PASS_SIZES[aspect]
                cells.append(
                    {
                        "id": f"{person.name}/{scene.name}/{seed}",
                        "person": person.name,
                        "age": person.age,
                        "people": 2 if scene.two_people else 1,
                        "scene": scene.name,
                        "seed": seed,
                        "aspect": aspect,
                        "width": width,
                        "height": height,
                        "show_width": show_width,
                        "show_height": show_height,
                        "asked": asked_for(person, scene),
                        "workflow": json.dumps(graph, ensure_ascii=True, separators=(",", ":")),
                    }
                )
    return {
        "candidate": candidate["id"],
        "style": candidate["style"],
        "mode": mode,
        "settings": candidate["settings"] or "app",
        "cells": cells,
    }


def main(arguments: list[str]) -> int:
    """Runs the action named by `arguments` on the JSON object of standard input and prints its document. Returns 2,
    printing the usage, for a wrong action, and 0 otherwise; a malformed request raises, so the process fails."""
    if arguments != ["plan"]:
        print(USAGE, file=sys.stderr)
        return 2
    request = json.loads(sys.stdin.read())
    print(json.dumps(plan_document(request), ensure_ascii=True, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
