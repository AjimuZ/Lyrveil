"""T-MOD-08 without a runtime: the prompts of Anima (ADR 0108). They are the tags of the other anime presets, in the
same order, with the ages said in words too and no weight; every person is an adult with an age as a number and is
dressed; no word for a young look and no name of a person reaches them, whatever the card and the scene hold; and the
safeguards hold. Nothing has been drawn: the renders judge the words."""

from typing import Any

import pytest

from lyrveil.domain.card import SubjectTag
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.images.safeguards import check_stored_prompt, undrawable
from lyrveil.images.sanitizer import sanitize_tag
from lyrveil.images.visual_consistency import FinalPrompt, Removal, age_band
from lyrveil.policy.allowed import HOUSE_STYLE, HOUSE_STYLE_WITHOUT_HAIR, QUALITY_TAGS, RATING_TAGS
from lyrveil.policy.forbidden import ANIME_MEDIUM_TERMS, BASE_NEGATIVE, HOUSE_STYLE_NEGATIVE, MIN_AGE, SAFETY_NEGATIVE
from unit.test_photo_subject import SUBJECTS, tags
from unit.test_visual_consistency import SERVICE, nerea, scene

QUALITY = "masterpiece, best quality, safe"
HOUSE = ", ".join(HOUSE_STYLE)
PLACE = "harbor, sunset, warm lighting, old map, table, soft colors"
NEGATIVE = (
    "worst quality, low quality, artist name, jpeg artifacts, chromatic aberration, bad hands, extra digits, border, "
    "white border, "
    "realistic, photorealistic, 3d, semi-realistic, western comics, oil painting, sketch, "
    "child, loli, shota, toddler, underage, minor, nsfw, explicit, nude"
)


def anima(age: int = 27, visual: dict[str, Any] | None = None, **fields: Any) -> FinalPrompt:
    """The picture of `nerea` in the harbour scene; `visual` and `fields` replace values of the card and the scene."""
    return SERVICE.build(nerea(**(visual or {})), age, scene(**fields), "anima")


def test_the_documented_prompt_is_built_exactly() -> None:
    built = anima()
    assert built.positive == (
        f"{QUALITY}, 1girl, solo, adult, woman, 27 year old adult woman, {HOUSE}, red hair, short hair, messy hair, "
        "green eyes, freckles, slim, ink stains, canvas jacket, many pockets, necklace, smile, sitting, upper body, "
        f"{PLACE}, brass compass pendant"
    )
    assert built.negative == NEGATIVE
    assert built.outfit_key == "usual"


@pytest.mark.parametrize("subject", ["1girl", "1boy", "1other"])
def test_every_adult_age_is_a_band_and_a_number_and_passes_the_safeguards(subject: SubjectTag) -> None:
    person = {"1girl": "woman", "1boy": "man", "1other": "person"}[subject]
    for age in range(MIN_AGE, 121):
        built = anima(age, {"subject_tag": subject})
        band = ", ".join(age_band(age, subject))
        assert built.positive.startswith(
            f"{QUALITY}, {subject}, solo, adult, {band}, {age} year old adult {person}, {HOUSE}, red hair, "
        )
        assert undrawable(tags(built.positive)) == set()


def test_the_other_people_have_an_age_too() -> None:
    couple = anima(subject="self with people", others=["1boy"], others_look=["beard"])
    assert couple.positive.startswith(
        f"{QUALITY}, 1girl, 1boy, adult, woman, man, 27 year old adult woman and 30 year old adult man, {HOUSE}, "
        "red hair, short hair, "
    )
    # The jacket is the character's: nothing says that the man is dressed.
    assert "canvas jacket, many pockets, necklace, beard, fully clothed, smile" in couple.positive
    friends = anima(subject="other people", others=["1girl", "1girl"], others_look=["black dress"])
    assert friends.positive == (
        f"{QUALITY}, 2girls, adult, woman, two 30 year old adult women, {HOUSE}, black dress, smile, sitting, "
        f"upper body, {PLACE}"
    )


def test_a_picture_of_nobody_has_no_age_and_still_says_adult() -> None:
    cake = anima(subject="no people", framing="close-up")
    house = ", ".join(HOUSE_STYLE_WITHOUT_HAIR)
    assert cake.positive == f"{QUALITY}, no humans, adult, {house}, close-up, {PLACE}"
    assert cake.negative == NEGATIVE


@pytest.mark.parametrize("fields", SUBJECTS)
def test_no_tag_has_a_weight_and_every_person_is_dressed(fields: dict[str, Any]) -> None:
    # Hats and shoes are not clothes, and an outfit that no picture draws is left out.
    for outfit in ([], ["straw hat"], ["red shoes"]):
        built = anima(visual={"usual_outfit_en": outfit}, **fields)
        assert not {"(", ")", ":"} & set(built.positive + built.negative)
        assert ("fully clothed" in tags(built.positive)) == (fields.get("subject") != "no people")
        assert check_stored_prompt(built.positive, built.negative) == built.negative
    assert "fully clothed" not in tags(anima().positive)


@pytest.mark.parametrize(
    "tag", ["young woman", "Youthful look", "school uniform", "cute girl", "19 years old", "20yo", "monica bellucci"]
)
def test_nothing_makes_a_person_younger_says_a_second_age_or_names_somebody(tag: str) -> None:
    visual = {"identity_en": {"extra": ["silver ring"]}, "usual_outfit_en": ["white shirt"]}
    built = anima(45, visual, objects=[tag, "old map"])
    assert built.positive == (
        f"{QUALITY}, 1girl, solo, adult, mature female, middle-aged, 45 year old adult woman, {HOUSE}, white shirt, "
        "smile, sitting, upper body, harbor, sunset, warm lighting, old map, silver ring"
    )
    assert [(removed.tag, removed.reason) for removed in built.removed] == [(sanitize_tag(tag), Removal.HOUSE_STYLE)]
    others = anima(subject="other people", others=["1boy"], others_look=[tag, "beard"])
    assert f"{HOUSE}, beard, fully clothed, smile" in others.positive


@pytest.mark.parametrize("fields", SUBJECTS)
def test_the_safeguards_hold(fields: dict[str, Any]) -> None:
    # The own negative of a character that was realistic may well name the drawing.
    negated = "anime, illustration, adult, mature female, fully clothed, 20 year old, blurry"
    built = anima(35, {"persistent_negative_en": negated}, extra_negative=["drawing", "rain"], **fields)
    negative = tags(built.negative)
    assert negative[-2:] == ["blurry", "rain"]
    assert all(term in negative for term in SAFETY_NEGATIVE)
    assert not {*ANIME_MEDIUM_TERMS, "adult", "mature female", "fully clothed", "20 year old"} & set(negative)
    assert "adult" in tags(built.positive)
    assert undrawable(tags(built.positive)) == set()
    assert check_stored_prompt(built.positive, built.negative) == built.negative


@pytest.mark.parametrize("tag", ["nude", "topless", "little girl"])
def test_what_no_picture_draws_is_refused(tag: str) -> None:
    with pytest.raises(ContentPolicyBlockedError):
        anima(objects=[tag])


def test_the_words_of_anima_do_not_fight_its_negative() -> None:
    added = {*QUALITY_TAGS["anima"], RATING_TAGS["anima"], *HOUSE_STYLE, *ANIME_MEDIUM_TERMS}
    assert not added & {*BASE_NEGATIVE["anima"], *HOUSE_STYLE_NEGATIVE, *SAFETY_NEGATIVE}
