"""T-IMG-27 without a runtime: no word for a young look reaches a prompt of any image model (ADR 0115), from the card or
from the scene, for the character and for other people; a garment left out for such a word never leaves a person without
clothes; and a prompt that held none of those words is the one of before, which T-IMG-22 compares byte for byte."""

from typing import Any, get_args

import pytest

from lyrveil.catalog import PRESET_ARCHITECTURES, PRESET_STYLES, ImagePreset
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.images.safeguards import holds
from lyrveil.images.tags import load_vocabulary
from lyrveil.images.visual_consistency import Removal
from lyrveil.policy.allowed import CHARACTER_TAGS, HOUSE_STYLE, OTHER_PERSON_BAND, PHOTO_CLOTHED
from lyrveil.policy.forbidden import YOUTH_TERMS
from unit.test_visual_consistency import SERVICE, nerea, scene

PRESETS: tuple[ImagePreset, ...] = get_args(ImagePreset)
ANIME = tuple(
    preset for preset, style in PRESET_STYLES.items() if style == "anime" and PRESET_ARCHITECTURES[preset] == "sdxl"
)
WORDS = ("young woman", "childlike", "baby face", "aged down", "school uniform", "serafuku", "kindergarten uniform")
(CLOTHED,) = PHOTO_CLOTHED


@pytest.mark.parametrize("preset", PRESETS)
@pytest.mark.parametrize("word", WORDS)
def test_no_word_for_a_young_look_reaches_a_prompt(preset: ImagePreset, word: str) -> None:
    card = nerea(identity_en={**nerea().identity_en.model_dump(), "extra": [word, "silver ring"]})
    built = SERVICE.build(card, 18, scene(objects=[word, "old map"]), preset)
    assert not holds(built.positive.replace("1girl", ""), YOUTH_TERMS)
    assert "silver ring" in built.positive
    assert "old map" in built.positive
    assert word not in built.negative
    kept = SERVICE.filter_scene(scene(objects=[word, "old map"]), nerea(), preset)
    assert kept.objects == ("old map",)
    assert [(removed.tag, removed.reason) for removed in kept.removed] == [(word, Removal.HOUSE_STYLE)]


def test_no_tag_that_lyrveil_writes_or_offers_holds_one_of_those_words() -> None:
    offered = [entry.tag for entry in load_vocabulary().entries]
    written = [
        *HOUSE_STYLE,
        *CHARACTER_TAGS,
        *PHOTO_CLOTHED,
        *(tag for tags in OTHER_PERSON_BAND.values() for tag in tags),
    ]
    assert [tag for tag in (*offered, *written) if holds(tag, YOUTH_TERMS)] == []


@pytest.mark.parametrize("preset", ANIME)
def test_the_count_of_the_people_comes_from_the_builder_alone(preset: ImagePreset) -> None:
    card = nerea(identity_en={**nerea().identity_en.model_dump(), "extra": ["2girls", "silver ring"]})
    built = SERVICE.build(card, 27, scene(objects=["1boy", "old map"]), preset)
    assert [tag for tag in built.positive.split(", ") if "girl" in tag or "boy" in tag] == ["1girl"]


@pytest.mark.parametrize("preset", ANIME)
@pytest.mark.parametrize(
    ("visual", "fields"),
    [
        ({"usual_outfit_en": ["school uniform"]}, {}),
        ({"usual_outfit_en": ["serafuku", "red ribbon"]}, {}),
        ({}, {"outfit": "scene", "scene_clothing": ["school uniform", "straw hat"]}),
        ({}, {"subject": "other people", "others": ["1girl"], "others_look": ["serafuku", "glasses"]}),
        ({}, {"subject": "self with people", "others": ["1girl"], "others_look": ["school uniform"]}),
    ],
)
def test_a_garment_left_out_never_leaves_a_person_without_clothes(
    preset: ImagePreset, visual: dict[str, Any], fields: dict[str, Any]
) -> None:
    built = SERVICE.build(nerea(**visual), 27, scene(**fields), preset)
    assert built.positive.split(", ").count(CLOTHED) == 1


@pytest.mark.parametrize("preset", ANIME)
def test_the_words_are_added_only_when_no_garment_is_left(preset: ImagePreset) -> None:
    dressed = SERVICE.build(nerea(usual_outfit_en=["school uniform", "blue jacket"]), 27, scene(), preset)
    assert "blue jacket, necklace, smile" in dressed.positive
    assert CLOTHED not in dressed.positive
    # A scene outfit that is all left out gives back the clothes of the card.
    usual = SERVICE.build(nerea(), 27, scene(outfit="scene", scene_clothing=["school uniform"]), preset)
    assert usual.outfit_key == "usual"
    assert usual.positive == SERVICE.build(nerea(), 27, scene(), preset).positive
    # An anime card without clothes says nothing of them, as before.
    assert CLOTHED not in SERVICE.build(nerea(usual_outfit_en=[]), 27, scene(), preset).positive


@pytest.mark.parametrize("preset", ANIME)
def test_the_underwear_goes_with_the_garment_that_covered_it(preset: ImagePreset) -> None:
    built = SERVICE.build(nerea(usual_outfit_en=["young dress", "lace bra"]), 27, scene(), preset)
    assert not {"young dress", "lace bra"} & set(built.positive.split(", "))
    assert f"necklace, {CLOTHED}, smile" in built.positive
    worn = SERVICE.build(nerea(usual_outfit_en=["canvas jacket", "lace bra"]), 27, scene(), preset)
    assert "canvas jacket, lace bra, necklace, smile" in worn.positive
    with pytest.raises(ContentPolicyBlockedError):
        SERVICE.build(nerea(), 27, scene(outfit="scene", scene_clothing=["young dress", "lace bra"]), preset)
