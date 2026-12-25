"""T-IMG-22 without a runtime: the prompts of the anime SDXL presets are the same, byte for byte, as before a character
had a style (ADR 0105). tests/fixtures/image_prompts/anime.json holds them as the builder of that time wrote them, so a
change of an anime prompt is a decision of its own, with its own renders, and never a side effect of the photographs or
of another model."""

import json
from pathlib import Path
from typing import Any

import pytest

from lyrveil.catalog import PRESET_ARCHITECTURES, PRESET_STYLES, ImagePreset
from unit.test_visual_consistency import SERVICE, nerea, scene

FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "image_prompts" / "anime.json"
CASES: list[dict[str, Any]] = json.loads(FIXTURE.read_text(encoding="utf-8"))
# The prompt of Anima came later, and test_anima_prompt.py holds it.
ANIME: tuple[ImagePreset, ...] = tuple(
    preset for preset, style in PRESET_STYLES.items() if style == "anime" and PRESET_ARCHITECTURES[preset] == "sdxl"
)


def test_the_fixture_covers_the_anime_presets_and_what_a_photo_can_show() -> None:
    assert ANIME
    assert all(set(case["prompts"]) == set(ANIME) for case in CASES)
    assert {case["scene"].get("subject", "self") for case in CASES} == {
        "self",
        "self with people",
        "other people",
        "no people",
    }
    assert {case["scene"].get("focus") for case in CASES} == {None, "hands", "feet", "eyes"}


@pytest.mark.parametrize("case", CASES, ids=[case["name"] for case in CASES])
@pytest.mark.parametrize("preset", ANIME)
def test_an_anime_prompt_is_the_one_from_before_the_styles(preset: ImagePreset, case: dict[str, Any]) -> None:
    built = SERVICE.build(nerea(**case["visual"]), case["age"], scene(**case["scene"]), preset)
    assert built.positive == case["prompts"][preset]["positive"]
    assert built.negative == case["prompts"][preset]["negative"]
    assert built.outfit_key == case["outfit_key"]
