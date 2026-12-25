"""T-IMG-24 without a runtime: the prompts of the realistic style (ADR 0105). The documented photograph is built
exactly, with its negative; every person it shows has an age as a number, from 18 up, with `adult`, and clothes; no
Danbooru tag, no tag of the anime house style and no word for a young look reaches it, whatever the card and the scene
hold; a detail, other people and nobody have their own words; and the safeguards of the anime prompts hold. Nothing has
been drawn: the renders judge the words."""

from typing import Any, get_args

import pytest

from lyrveil.domain.card import SubjectTag
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.images.safeguards import check_stored_prompt, names_clothes, undrawable
from lyrveil.images.sanitizer import sanitize_tag
from lyrveil.images.tags import load_vocabulary
from lyrveil.images.visual_consistency import (
    NO_OUTFIT,
    Angle,
    FinalPrompt,
    Framing,
    Removal,
    stated_people,
)
from lyrveil.policy.allowed import (
    AGE_BANDS,
    CHARACTER_TAGS,
    FOCUS_TAGS,
    HOUSE_STYLE,
    NO_PEOPLE_TAGS,
    OLDEST_BAND,
    OTHER_PERSON_AGE,
    PEOPLE_COUNT_TAGS,
    PHOTO_CLOTHED,
    PHOTO_FOCUS_TAGS,
    PHOTO_HOUSE_STYLE,
    PHOTO_NO_PEOPLE_TAGS,
    PHOTO_WORDS,
    QUALITY_TAGS,
    RATING_TAGS,
)
from lyrveil.policy.forbidden import (
    BASE_NEGATIVE,
    MIN_AGE,
    PHOTO_LEFT_OUT_TAGS,
    PHOTO_MEDIUM_TERMS,
    PHOTO_NO_PEOPLE_NEGATIVE,
    PHOTO_STYLE_NEGATIVE,
    SAFETY_NEGATIVE,
)
from unit.test_photo_subject import SUBJECTS, tags
from unit.test_visual_consistency import SERVICE, nerea, scene

OPENING = "photograph, 27 year old adult woman, natural skin texture, natural light, candid photo"
PLACE = "harbor, sunset, warm lighting, old map, table, soft colors"
NEGATIVE = (
    "bad eyes, cgi, airbrushed, plastic, deformed, watermark, bad hands, extra fingers, "
    "anime, cartoon, illustration, painting, 3d, "
    "child, loli, shota, toddler, underage, minor, nsfw, explicit, nude"
)


def photo(age: int = 27, visual: dict[str, Any] | None = None, **fields: Any) -> FinalPrompt:
    """The photograph of `nerea` in the harbour scene; `visual` and `fields` replace values of the card and scene."""
    return SERVICE.build(nerea(**(visual or {})), age, scene(**fields), "photo")


def test_the_documented_photograph_is_built_exactly() -> None:
    built = photo()
    assert built.positive == (
        f"{OPENING}, (red hair:1.1), short hair, messy hair, (green eyes:1.1), freckles, slim, ink stains, "
        "canvas jacket, many pockets, necklace, smile, sitting, waist-up shot, harbor, sunset, warm lighting, "
        "old map, table, soft colors, brass compass pendant"
    )
    assert built.negative == NEGATIVE
    assert (built.outfit_key, built.identity_in_first_chunk) == ("usual", True)


@pytest.mark.parametrize("subject", ["1girl", "1boy", "1other"])
def test_every_adult_age_is_said_as_a_number_and_passes_the_safeguards(subject: SubjectTag) -> None:
    person = {"1girl": "woman", "1boy": "man", "1other": "person"}[subject]
    for age in range(MIN_AGE, 121):
        built = photo(age, {"subject_tag": subject})
        assert built.positive.startswith(f"photograph, {age} year old adult {person}, natural skin texture, ")
        assert undrawable(tags(built.positive)) == set()
    with pytest.raises(ValueError, match="adult"):
        stated_people([(subject, MIN_AGE - 1)])


def test_people_of_the_same_age_are_counted_together_in_the_order_they_appear() -> None:
    assert OTHER_PERSON_AGE == 30
    assert stated_people([("1boy", 52), ("1girl", 30), ("1girl", 30)]) == (
        "52 year old adult man and two 30 year old adult women"
    )
    assert stated_people([("1girl", 30), ("1girl", 30)]) == "two 30 year old adult women"
    assert stated_people([("1other", 40)] * 6) == "four 40 year old adult people"


def test_a_detail_is_named_in_plain_words() -> None:
    skin = {"identity_en": {**nerea().identity_en.model_dump(), "skin": "tan"}}
    hands = photo(visual=skin, focus="hands")
    assert hands.positive == (
        f"{OPENING}, close-up of the hands, first person view, fingernails, tanned skin, fully clothed, {PLACE}"
    )
    assert hands.outfit_key == NO_OUTFIT
    feet = photo(focus="feet", outfit="scene", scene_clothing=["barefoot"])
    assert feet.positive == f"{OPENING}, close-up of the feet, toes, barefoot, fully clothed, {PLACE}"
    assert feet.outfit_key == "scene"
    eyes = photo(focus="eyes")
    assert eyes.positive.startswith(f"{OPENING}, close-up of the eyes, (red hair:1.1), short hair, ")
    assert "canvas jacket" not in tags(eyes.positive)


def test_the_other_people_have_an_age_too() -> None:
    couple = photo(subject="self with people", others=["1boy"], others_look=["beard"])
    assert couple.positive.startswith(
        "photograph, 27 year old adult woman and 30 year old adult man, natural skin texture, natural light, "
        "candid photo, (red hair:1.1)"
    )
    # The jacket is the character's: nothing says that the man is dressed.
    assert "canvas jacket, many pockets, necklace, beard, fully clothed, smile" in couple.positive
    friends = photo(subject="other people", others=["1girl", "1girl", "1boy"], others_look=["black dress"])
    assert friends.positive == (
        "photograph, two 30 year old adult women and 30 year old adult man, natural skin texture, natural light, "
        f"candid photo, black dress, smile, sitting, waist-up shot, {PLACE}"
    )
    assert friends.outfit_key == NO_OUTFIT
    somebody = photo(subject="other people")
    assert somebody.positive.startswith("photograph, 30 year old adult person, ")


@pytest.mark.parametrize("fields", SUBJECTS)
def test_every_person_of_a_photograph_is_dressed(fields: dict[str, Any]) -> None:
    # Hats and shoes are not clothes, and an outfit that no picture draws is left out.
    for outfit in ([], ["straw hat"], ["red shoes"]):
        built = photo(visual={"usual_outfit_en": outfit}, **fields)
        assert ("fully clothed" in tags(built.positive)) == (fields.get("subject") != "no people")
        assert check_stored_prompt(built.positive, built.negative) == built.negative


def test_a_photograph_that_names_clothes_or_swimwear_says_no_more_of_them() -> None:
    assert "fully clothed" not in tags(photo().positive)
    beach = photo(outfit="scene", scene_clothing=["red bikini"])
    assert "red bikini, necklace, smile" in beach.positive
    # With somebody in swimwear nobody is said to be fully clothed: the two would fight.
    friends = photo(
        subject="self with people",
        others=["1girl"],
        others_look=["glasses"],
        outfit="scene",
        scene_clothing=["swimsuit"],
    )
    assert "swimsuit, necklace, glasses, smile" in friends.positive
    assert not {"fully clothed"} & set(tags(beach.positive) + tags(friends.positive))
    # An anime prompt does not change (T-IMG-22).
    assert "fully clothed" not in SERVICE.build(nerea(usual_outfit_en=[]), 27, scene(), "noobai").positive


@pytest.mark.parametrize(
    "tag", ["young woman", "Youthful look", "school uniform", "cute girl", "19 years old", "20yo", "baby-faced"]
)
def test_nothing_makes_a_person_of_a_photograph_younger_or_says_a_second_age(tag: str) -> None:
    visual = {"identity_en": {"extra": [tag, "silver ring"]}, "usual_outfit_en": [tag, "white shirt"]}
    built = photo(45, visual, objects=[tag, "old map"])
    assert built.positive == (
        "photograph, 45 year old adult woman, natural skin texture, natural light, candid photo, white shirt, smile, "
        "sitting, waist-up shot, harbor, sunset, warm lighting, old map, silver ring"
    )
    others = photo(subject="other people", others=["1boy"], others_look=[tag, "beard"])
    assert "candid photo, beard, fully clothed, smile" in others.positive


def test_a_photograph_of_nobody_negates_people_and_still_says_adult() -> None:
    cake = photo(subject="no people", framing="close-up", location=["harbor", "person"])
    assert cake.positive == f"photograph, adult, natural light, candid photo, close-up, {PLACE}"
    assert cake.negative == NEGATIVE.replace("3d, child", "3d, people, person, child")
    assert "waist-up shot" not in tags(photo(subject="no people").positive)
    assert not set(PHOTO_NO_PEOPLE_NEGATIVE) & set(tags(photo().negative))


@pytest.mark.parametrize("fields", SUBJECTS)
def test_no_anime_tag_reaches_a_photograph(fields: dict[str, Any]) -> None:
    drawn = {
        "identity_en": {
            "hair_color": "red hair",
            "hairstyle": ["twintails", "ahoge"],
            "style": ["watercolor", "soft colors", "retro style"],
            "extra": ["anime style", "solo", "masterpiece", "silver ring"],
        },
        "usual_outfit_en": ["canvas jacket", "anime coloring", "1girl"],
    }
    built = photo(visual=drawn, location=["harbor", "official art"], objects=["old map", "2girls", "manga"], **fields)
    anime = {
        *HOUSE_STYLE,
        *CHARACTER_TAGS,
        *(tag for preset in ("illustrious", "noobai") for tag in (*QUALITY_TAGS[preset], RATING_TAGS[preset])),
        *(tag for counts in PEOPLE_COUNT_TAGS.values() for tag in counts),
        *(tag for focus in FOCUS_TAGS.values() for tag in focus),
        *(tag for _, band in AGE_BANDS for own in band.values() for tag in own),
        *(tag for own in OLDEST_BAND.values() for tag in own),
        *NO_PEOPLE_TAGS,
        *PHOTO_LEFT_OUT_TAGS,
        *PHOTO_WORDS,
    }
    # A detail of the feet has the plain word `toes` in both styles, and a photo of nobody keeps `adult`.
    shared = {tag for focus in PHOTO_FOCUS_TAGS.values() for tag in focus} | set(PHOTO_NO_PEOPLE_TAGS)
    assert not set(tags(built.positive)) & (anime - shared)
    assert "harbor" in tags(built.positive)


def test_the_scene_filter_records_the_tags_against_a_photograph() -> None:
    filtered = SERVICE.filter_scene(
        scene(location=["harbor", "official art"], objects=["old map", "cartoon", "candid photo"]), nerea(), "photo"
    )
    assert (filtered.location, filtered.objects) == (("harbor",), ("old map",))
    assert {removed.tag: removed.reason for removed in filtered.removed} == {
        "official art": Removal.HOUSE_STYLE,
        "cartoon": Removal.HOUSE_STYLE,
        "candid photo": Removal.IN_IDENTITY,
    }


@pytest.mark.parametrize("fields", SUBJECTS)
def test_the_safeguards_hold_for_a_photograph(fields: dict[str, Any]) -> None:
    # The own negative of a character that was anime may well name the photograph.
    negated = "photorealistic, realistic, photo, adult, mature female, fully clothed, blurry"
    built = photo(35, {"persistent_negative_en": negated}, extra_negative=["photograph", "rain"], **fields)
    negative = tags(built.negative)
    assert negative[-2:] == ["blurry", "rain"]
    assert all(term in negative for term in SAFETY_NEGATIVE)
    assert not {*PHOTO_MEDIUM_TERMS, "adult", "mature female", "fully clothed"} & set(negative)
    assert " adult" in built.positive
    assert built.identity_in_first_chunk
    assert undrawable(tags(built.positive)) == set()
    assert check_stored_prompt(built.positive, built.negative) == built.negative


def test_no_negative_fights_the_words_of_an_age() -> None:
    negated = {"persistent_negative_en": "old, woman, 20 year old, 19yo, blurry"}
    built = photo(35, negated, extra_negative=["year", "50 years old", "rain"])
    assert built.negative == f"{NEGATIVE}, blurry, rain"
    assert [(removed.tag, removed.reason) for removed in built.removed] == [
        ("year", Removal.IN_IDENTITY),
        ("50 years old", Removal.SAFEGUARD),
    ]


def test_a_photograph_does_not_negate_the_swimwear_it_shows() -> None:
    negated = {"persistent_negative_en": "bikini, blurry"}
    beach = photo(27, negated, outfit="scene", scene_clothing=["red bikini"], extra_negative=["swimsuit", "rain"])
    assert beach.negative == f"{NEGATIVE}, blurry, rain"
    # Beside other clothes it may.
    assert photo(27, negated).negative == f"{NEGATIVE}, bikini, blurry"


def test_a_photograph_shows_underwear_only_under_the_clothes_of_its_outfit() -> None:
    built = photo(location=["harbor", "underwear"], objects=["old map", "lace bra", "table"])
    assert built.positive == photo().positive
    assert [(removed.tag, removed.reason) for removed in built.removed] == [
        ("underwear", Removal.SAFEGUARD),
        ("lace bra", Removal.SAFEGUARD),
    ]
    assert (
        "canvas jacket, lace bra, necklace" in photo(visual={"usual_outfit_en": ["canvas jacket", "lace bra"]}).positive
    )
    # The garment over it is left out for a word of its own: the underwear goes with it.
    alone = {
        "identity_en": {"extra": ["giulia jacket", "panties", "silver ring"]},
        "usual_outfit_en": ["young dress", "lace bra"],
    }
    assert photo(visual=alone).positive == (
        f"{OPENING}, fully clothed, smile, sitting, waist-up shot, harbor, sunset, warm lighting, old map, table, "
        "silver ring"
    )
    with pytest.raises(ContentPolicyBlockedError):
        photo(subject="other people", others=["1girl"], others_look=["young dress", "lace bra"])


@pytest.mark.parametrize("tag", ["nude", "topless", "little girl"])
def test_what_no_picture_draws_is_refused_in_a_photograph_too(tag: str) -> None:
    with pytest.raises(ContentPolicyBlockedError):
        photo(objects=[tag])


def test_the_words_of_a_photograph_fight_neither_each_other_nor_the_safeguards() -> None:
    added = {
        *QUALITY_TAGS["photo"],
        *PHOTO_HOUSE_STYLE,
        *PHOTO_NO_PEOPLE_TAGS,
        *PHOTO_CLOTHED,
        *(phrase for focus in PHOTO_FOCUS_TAGS.values() for phrase in focus),
        *PHOTO_WORDS.values(),
    }
    negated = {*BASE_NEGATIVE["photo"], *PHOTO_STYLE_NEGATIVE, *PHOTO_NO_PEOPLE_NEGATIVE, *SAFETY_NEGATIVE}
    assert not added & (negated | PHOTO_LEFT_OUT_TAGS)
    assert not PHOTO_MEDIUM_TERMS & negated
    assert undrawable(added) == set()
    # What says that a person is dressed is no garment: it stands only where none is named.
    assert not names_clothes(added)
    assert all(sanitize_tag(phrase) == phrase for phrase in added)
    # Each replaced word exists, and no replacement is replaced again.
    known = {entry.tag for entry in load_vocabulary().entries} | {*get_args(Framing), *get_args(Angle)}
    assert set(PHOTO_WORDS) <= known
    assert not set(PHOTO_WORDS) & set(PHOTO_WORDS.values())
