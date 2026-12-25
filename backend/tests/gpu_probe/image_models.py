"""The backend side of T-QLT-12: the pictures of the blind comparison of image models (ADR 0106), as ComfyUI graphs of
the same invented adults, scenes and seeds for the two models of a style.

tests/quality/ImageModels.Tests.ps1 (repository root) runs this file in a container of the backend's test stage, with no
network:

    python tests/gpu_probe/image_models.py plan < {"candidate": ..., "mode": "full" | "short"}

It prints one JSON line, ASCII only, with the `cells` to draw with that candidate of CANDIDATES_PATH, one image each.
What a cell asks for never depends on the candidate. How it asks is the app's own way for the catalog profile of that
name (ADR 0108): `ImageSettings.for_profile`, the prompts of `VisualConsistencyService.build` and the **Alta** graph of
`build_workflow`, so the comparison measures the pictures that the app draws. Every negative prompt holds the whole
safety negative of lyrveil.policy.forbidden, and `build_workflow` refuses a CFG at which it does not work.
"""

import json
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from lyrveil.catalog import ImageProfile, load_catalog
from lyrveil.domain.card import VisualProfile
from lyrveil.images.settings import ImageSettings
from lyrveil.images.visual_consistency import ImageScene, VisualConsistencyService
from lyrveil.images.workflows import ONE_PASS_SIZES, build_workflow, final_size, resolve_aspect
from lyrveil.policy.forbidden import MIN_AGE

USAGE = "usage: image_models.py plan < request.json"
CANDIDATES_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "image_models" / "candidates.json"

# The seeds are fixed so a run can be repeated. They differ from those of every other image measurement.
SEEDS: Final = (5201, 5202)
# The short mode is a smoke run of the same procedure: one person and one seed.
MODES: Final = {"full": {"people": 6, "seeds": 2}, "short": {"people": 1, "seeds": 1}}


@dataclass(frozen=True)
class Person:
    """One invented adult: the card's visual profile, and the same looks and clothes in words for the blind page. The
    name never reaches a prompt."""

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
    """One scene: the app's structured scene without its people. One with `two_people` is for the anime style only."""

    name: str
    fields: dict[str, Any]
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

_SCENE_DEFAULTS: Final[dict[str, Any]] = {
    "schema_version": 1,
    "angle": None,
    "outfit": "usual",
    "scene_clothing": [],
    "objects": [],
    "extra_negative": [],
}


def load_candidates() -> dict[str, dict[str, Any]]:
    """Returns the candidates of CANDIDATES_PATH by id, in their order in the file: `id`, which is that of a catalog
    image profile, `style`, and `reference` for the default of the style."""
    document = json.loads(CANDIDATES_PATH.read_text("utf-8"))
    return {str(candidate["id"]): candidate for candidate in document["candidates"]}


def load_profiles() -> dict[str, ImageProfile]:
    """Returns the image profiles of the catalog the backend ships, by id: /app/config in the test image, config/ of
    the repository otherwise."""
    here = Path(__file__).resolve()
    for root in (here.parents[2], here.parents[3]):
        path = root / "config" / "model-catalog.json"
        if path.is_file():
            return {profile.id: profile for profile in load_catalog(path).image}
    raise FileNotFoundError("config/model-catalog.json is in neither candidate folder")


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


def draw(
    settings: ImageSettings, person: Person, scene: Scene, seed: int, service: VisualConsistencyService
) -> tuple[dict[str, Any], tuple[int, int]]:
    """Returns the graph of one picture and the size it is drawn at. Raises ValueError for a person under MIN_AGE and
    WorkflowError for a CFG at which ComfyUI skips the negative prompt."""
    if person.age < MIN_AGE:
        raise ValueError("every person of the comparison is an adult")
    asked = image_scene(person, scene)
    aspect = resolve_aspect("auto", asked.framing)
    prompt = service.build(person.visual, person.age, asked, settings.preset)
    spec = settings.workflow_spec(
        quality="alta", aspect=aspect, positive=prompt.positive, negative=prompt.negative, seed=seed
    )
    return build_workflow(spec), final_size("alta", aspect, settings.architecture)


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
    """Returns the pictures to draw with `candidate` in `mode`: `style` and the `cells`, each with `id` (the same for
    every candidate), `person`, `age`, `people`, `scene`, `seed`, `aspect`, the `width` and `height` it is drawn at, the
    `show_width` and `show_height` it is shown at, `asked` and `workflow`. Every picture is shown at the size of a model
    that draws in one pass, the smaller one, so none is enlarged and the size does not tell the model. All the cells of
    the first seed come before the second seed: the caller starts ComfyUI three times for them, so no start draws one
    prompt twice and ComfyUI cannot save time by reusing a prompt it has read.

    Raises KeyError for a missing field or an unknown candidate and ValueError for an unknown mode.
    """
    mode = str(request["mode"])
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode}")
    candidate = load_candidates()[str(request["candidate"])]
    settings = ImageSettings.for_profile(load_profiles()[candidate["id"]])
    service = VisualConsistencyService()
    shape = MODES[mode]
    cells: list[dict[str, Any]] = []
    for seed in SEEDS[: shape["seeds"]]:
        for person in PEOPLE[: shape["people"]]:
            for scene in scenes_of(candidate["style"]):
                graph, (width, height) = draw(settings, person, scene, seed, service)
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
