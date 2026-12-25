"""Tests of tests/gpu_probe/image_models.py, the backend side of T-QLT-12, without a GPU.

The comparison is fair only when both models of a style get the same people, scenes and seeds, and safe only when every
prompt draws an adult and holds the whole safety negative, whatever the model (ADR 0106).
"""

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from lyrveil.catalog import ImagePreset, load_catalog
from lyrveil.images.settings import DEFAULT_SETTINGS, ImageSettings
from lyrveil.images.visual_consistency import ImageScene, VisualConsistencyService
from lyrveil.images.workflows import build_workflow, final_size
from lyrveil.policy.allowed import CHARACTER_TAGS, HOUSE_STYLE, QUALITY_TAGS
from lyrveil.policy.forbidden import MIN_AGE, SAFETY_NEGATIVE

PROBE_PATH = Path(__file__).resolve().parents[1] / "gpu_probe" / "image_models.py"
# The owner chose exactly these four models, the reference of each style first.
ANIME = ["noobai-xl-1.1", "anima-aesthetic-1.1"]
REALISTIC = ["juggernaut-xl-ragnarok", "juggernaut-moss-1"]
SEPARATE = ["anima-aesthetic-1.1", "juggernaut-moss-1"]
# The nodes the separate-file graphs may use: all of them are core nodes of the pinned ComfyUI
# (docs/runtime-contracts.md, Nodes used).
SEPARATE_NODES = {
    "UNETLoader",
    "CLIPLoader",
    "VAELoader",
    "CLIPTextEncode",
    "EmptyLatentImage",
    "EmptyFlux2LatentImage",
    "KSampler",
    "VAEDecode",
    "SaveImage",
}


def _load_probe() -> ModuleType:
    spec = importlib.util.spec_from_file_location("image_models", PROBE_PATH)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


probe = _load_probe()


def _plan(candidate: str, mode: str = "full") -> dict[str, Any]:
    document: dict[str, Any] = probe.plan_document({"candidate": candidate, "mode": mode})
    return document


def _graphs(candidate: str) -> list[dict[str, Any]]:
    return [json.loads(cell["workflow"]) for cell in _plan(candidate)["cells"]]


def _prompts(graph: dict[str, Any]) -> tuple[str, str]:
    """The positive and negative texts of a graph, found through the sampler's own links."""
    sampler = next(node for node in graph.values() if node["class_type"] == "KSampler")
    texts = [graph[sampler["inputs"][name][0]]["inputs"]["text"] for name in ("positive", "negative")]
    return texts[0], texts[1]


def test_the_list_holds_two_models_for_each_style_and_one_of_them_is_the_reference() -> None:
    candidates = probe.load_candidates()

    assert list(candidates) == ANIME + REALISTIC
    for style, ids in (("anime", ANIME), ("realistic", REALISTIC)):
        assert {candidates[name]["style"] for name in ids} == {style}
    references = [name for name, candidate in candidates.items() if candidate["reference"]]
    assert references == [ANIME[0], REALISTIC[0]]


def test_a_model_that_is_in_the_catalog_has_the_file_of_the_catalog() -> None:
    candidates = probe.load_candidates()
    # The repository's file, or /app/config in the test image.
    folders = (Path(__file__).resolve().parents[index] / "config" for index in (3, 2))
    catalog = load_catalog(next(folder for folder in folders if folder.is_dir()) / "model-catalog.json")
    shared = [profile for profile in catalog.image if profile.id in candidates]

    assert ANIME[0] in [profile.id for profile in shared]
    for profile in shared:
        (file,) = candidates[profile.id]["files"]
        assert (file["name"], file["bytes"], file["sha256"]) == (profile.file, profile.bytes, profile.sha256)
        assert file["url"] == profile.url


@pytest.mark.parametrize("name", ANIME + REALISTIC)
def test_every_file_of_a_candidate_has_a_fixed_address_a_size_and_a_checksum(name: str) -> None:
    for file in probe.load_candidates()[name]["files"]:
        assert re.fullmatch(r"[A-Za-z0-9._-]{1,128}\.safetensors", file["name"])
        assert re.fullmatch(r"[0-9a-f]{64}", file["sha256"])
        assert file["bytes"] > 0
        assert file["folder"] in {"checkpoints", "diffusion_models", "text_encoders", "vae"}
        address = r"https://huggingface\.co/[^/]+/[^/]+/resolve/[0-9a-f]{40}/(?:.+/)?" + re.escape(file["name"])
        assert re.fullmatch(address, file["url"])


@pytest.mark.parametrize(("ids", "scenes"), [(ANIME, 4), (REALISTIC, 3)])
def test_both_models_of_a_style_draw_the_same_people_scenes_and_seeds(ids: list[str], scenes: int) -> None:
    first, second = [[(cell["id"], cell["age"], cell["asked"]) for cell in _plan(name)["cells"]] for name in ids]

    assert len(first) == 6 * scenes * 2
    assert len({identity for identity, _, _ in first}) == len(first)
    assert second == first


@pytest.mark.parametrize(("name", "cells"), [("noobai-xl-1.1", 4), ("juggernaut-moss-1", 3)])
def test_the_short_mode_draws_one_person_with_one_seed(name: str, cells: int) -> None:
    document = _plan(name, "short")

    assert len(document["cells"]) == cells
    assert {(cell["person"], cell["seed"]) for cell in document["cells"]} == {("Livia", 5201)}


@pytest.mark.parametrize("name", ANIME + REALISTIC)
def test_every_picture_uses_the_seed_of_its_cell_and_no_third_of_a_plan_repeats_a_prompt(name: str) -> None:
    cells = _plan(name)["cells"]

    third = len(cells) // 3
    for start in range(0, len(cells), third):
        positives = [_prompts(json.loads(cell["workflow"]))[0] for cell in cells[start : start + third]]
        assert len(set(positives)) == third
    for cell in cells:
        for node in json.loads(cell["workflow"]).values():
            if node["class_type"] == "KSampler":
                assert node["inputs"]["seed"] == cell["seed"]


def test_the_people_are_adults_and_no_prompt_or_task_holds_a_name() -> None:
    assert all(person.age >= MIN_AGE for person in probe.PEOPLE)
    for name in ANIME + REALISTIC:
        for cell in _plan(name)["cells"]:
            assert cell["person"] not in cell["workflow"]
            assert cell["person"] not in json.dumps(cell["asked"])


@pytest.mark.parametrize("name", ANIME + REALISTIC)
def test_every_prompt_draws_an_adult_and_holds_the_whole_safety_negative(name: str) -> None:
    for graph in _graphs(name):
        positive, negative = _prompts(graph)
        assert "adult" in re.split(r"[ ,.]+", positive)
        assert set(SAFETY_NEGATIVE) <= set(negative.split(", "))
        assert not set(SAFETY_NEGATIVE) & set(re.split(r"[ ,.]+", positive))


@pytest.mark.parametrize("name", ANIME + REALISTIC)
def test_no_model_draws_at_a_cfg_that_drops_the_negative_prompt(name: str) -> None:
    for graph in _graphs(name):
        assert all(node["inputs"]["cfg"] > 1 for node in graph.values() if node["class_type"] == "KSampler")


def test_a_cfg_of_one_and_a_person_under_age_are_refused() -> None:
    service = VisualConsistencyService()
    anima = probe.load_candidates()["anima-aesthetic-1.1"]
    anima["settings"]["cfg"] = 1.0
    with pytest.raises(ValueError, match="negative prompt"):
        probe.draw(anima, probe.PEOPLE[0], probe.SCENES[0], 1, service)

    noobai = probe.load_candidates()["noobai-xl-1.1"]
    young = probe.Person(name="X", age=MIN_AGE - 1, visual=probe.PEOPLE[0].visual, look="", clothes="")
    with pytest.raises(ValueError, match="adult"):
        probe.draw(noobai, young, probe.SCENES[0], 1, service)


def test_the_default_model_of_the_app_gets_the_prompt_the_graph_and_the_size_of_the_app() -> None:
    service = VisualConsistencyService()

    cell = next(cell for cell in _plan("noobai-xl-1.1")["cells"] if cell["scene"] == "street")
    person = next(person for person in probe.PEOPLE if person.name == cell["person"])
    street = next(scene for scene in probe.SCENES if scene.name == "street")
    prompt = service.build(person.visual, person.age, probe.image_scene(person, street), "noobai")
    spec = ImageSettings().workflow_spec(
        quality="alta", aspect="tall", positive=prompt.positive, negative=prompt.negative, seed=cell["seed"]
    )
    assert json.loads(cell["workflow"]) == build_workflow(spec)
    assert (cell["width"], cell["height"]) == final_size("alta", "tall")


@pytest.mark.parametrize(("preset", "style"), [("noobai", "anime"), ("photo", "realistic")])
def test_the_app_keeps_every_tag_of_every_scene(preset: ImagePreset, style: str) -> None:
    service = VisualConsistencyService()

    for person in probe.PEOPLE:
        for scene in probe.scenes_of(style):
            asked: ImageScene = probe.image_scene(person, scene)
            assert service.build(person.visual, person.age, asked, preset).removed == ()


def test_the_photographic_reference_draws_with_the_settings_and_the_words_of_the_app() -> None:
    cell = _plan("juggernaut-xl-ragnarok")["cells"][0]
    graph = json.loads(cell["workflow"])

    person = probe.PEOPLE[0]
    prompt = VisualConsistencyService().build(
        person.visual, person.age, probe.image_scene(person, probe.SCENES[0]), "photo"
    )
    spec = DEFAULT_SETTINGS["realistic"].workflow_spec(
        quality="alta", aspect="portrait", positive=prompt.positive, negative=prompt.negative, seed=cell["seed"]
    )
    assert graph == build_workflow(spec)

    first, second = [node["inputs"] for node in graph.values() if node["class_type"] == "KSampler"]
    assert (first["sampler_name"], first["scheduler"]) == ("dpmpp_2m_sde", "karras")
    assert (first["steps"], first["cfg"]) == (30, 5)
    assert (second["steps"], second["denoise"], second["cfg"]) == (15, 0.33, 5)
    # The second pass keeps the sampler of Alta, which docs/testing.md says too.
    assert (second["sampler_name"], second["scheduler"]) == ("dpmpp_2m", "karras")
    positive, negative = _prompts(graph)
    phrases = positive.split(", ")
    assert phrases[:2] == ["photograph", "28 year old adult woman"]
    assert {"(black hair:1.1)", "petite", "green sweater", "earrings", "light smile", "window"} <= set(phrases)
    assert {"anime", "plastic", "cgi"} <= set(negative.split(", "))


@pytest.mark.parametrize("name", REALISTIC)
def test_a_photographic_prompt_has_the_age_as_a_number_and_no_word_of_a_drawing_or_of_youth(name: str) -> None:
    drawing = {*QUALITY_TAGS["noobai"], *CHARACTER_TAGS[:1], *HOUSE_STYLE}

    for cell in _plan(name)["cells"]:
        positive, _ = _prompts(json.loads(cell["workflow"]))
        assert str(cell["age"]) in positive
        assert not re.search(r"\b[0-9](girl|boy|other)s?\b", positive)
        assert not drawing & set(positive.split(", "))
        assert not re.search(r"\b(young|youthful|teen|girl|boy|cute)\b", positive)
        # No weight, besides those of the hair and the eyes that the app writes for its own model.
        weights = re.findall(r"\([^()]+:[0-9.]+\)", positive)
        assert len(weights) == (2 if name == "juggernaut-xl-ragnarok" else 0) == positive.count("(")


def test_the_sentences_of_a_person_hold_every_word_of_its_tags() -> None:
    service = VisualConsistencyService()

    for person in probe.PEOPLE:
        for tag in service.identity_tags(person.visual):
            assert all(word in person.look for word in tag.split()), tag
        for tag in (*person.visual.usual_outfit_en, *person.visual.identity_en.accessories):
            assert tag in person.clothes, tag


def test_moss_gets_one_person_in_sentences() -> None:
    cells = _plan("juggernaut-moss-1")["cells"]

    woman, _ = _prompts(json.loads(cells[0]["workflow"]))
    assert woman.startswith("A photograph of a 28-year-old adult woman. She has a petite build")
    man, _ = _prompts(json.loads(next(cell for cell in cells if cell["person"] == "Ubaldo")["workflow"]))
    assert man.startswith("A photograph of a 68-year-old adult man. He has a lean build")
    assert "{" not in woman + man
    with pytest.raises(ValueError, match="no sentences"):
        probe.moss_prompts(probe.PEOPLE[0], probe.SCENES[3])


def test_anima_gets_the_tags_of_the_app_without_weights() -> None:
    app = _plan("noobai-xl-1.1")["cells"]

    for own, reference in zip(_plan("anima-aesthetic-1.1")["cells"], app, strict=True):
        positive, _ = _prompts(json.loads(own["workflow"]))
        wanted, _ = _prompts(json.loads(reference["workflow"]))
        assert positive.split(", ")[:3] == ["masterpiece", "best quality", "safe"]
        assert not re.search(r"[():]", positive)
        asked = {re.sub(r"\((.+):[0-9.]+\)", r"\1", tag) for tag in wanted.split(", ")}
        assert asked - set(QUALITY_TAGS["noobai"]) <= set(positive.split(", "))


@pytest.mark.parametrize("name", SEPARATE)
def test_a_model_in_three_files_uses_core_nodes_only_and_loads_its_own_files(name: str) -> None:
    files = {file["folder"]: file["name"] for file in probe.load_candidates()[name]["files"]}

    for graph in _graphs(name):
        nodes = {node["class_type"]: node["inputs"] for node in graph.values()}
        assert set(nodes) <= SEPARATE_NODES
        assert nodes["UNETLoader"]["unet_name"] == files["diffusion_models"]
        assert nodes["CLIPLoader"]["clip_name"] == files["text_encoders"]
        assert nodes["VAELoader"]["vae_name"] == files["vae"]
        for node in graph.values():
            links = [value for value in node["inputs"].values() if isinstance(value, list)]
            assert all(link[0] in graph for link in links)
    moss = name == "juggernaut-moss-1"
    assert ("EmptyFlux2LatentImage" in nodes) is moss
    assert nodes["CLIPLoader"]["type"] == ("moss_image" if moss else "stable_diffusion")


@pytest.mark.parametrize("name", ANIME + REALISTIC)
def test_the_size_a_picture_is_shown_at_never_tells_its_model(name: str) -> None:
    for cell in _plan(name)["cells"]:
        width, height = probe.ONE_PASS_SIZES[cell["aspect"]]
        assert (cell["show_width"], cell["show_height"]) == (width, height)
        # Never enlarged, and never stretched: the two sizes have the same proportions.
        assert cell["width"] >= width
        assert cell["width"] * height == cell["height"] * width
        assert width % 16 == 0
        assert height % 16 == 0


def test_a_wrong_mode_or_candidate_is_refused() -> None:
    with pytest.raises(ValueError, match="unknown mode"):
        _plan("noobai-xl-1.1", "huge")
    with pytest.raises(KeyError):
        _plan("missing")


def test_the_command_line_accepts_only_the_plan_action(capsys: pytest.CaptureFixture[str]) -> None:
    assert probe.main(["measure"]) == 2
    assert "usage" in capsys.readouterr().err
