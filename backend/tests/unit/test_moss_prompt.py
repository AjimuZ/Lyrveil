"""T-MOD-08 without a runtime: the prompts of Juggernaut Moss (ADR 0108). They are the phrases of a photograph, each
once, in short sentences and with no weight; every person is an adult with an age as a number and is dressed, and what a
person looks like or wears names that person; no word for a young look and no name of a person reaches them; and the
safeguards read them as they read tags. Nothing has been drawn: the renders judge the words."""

from typing import Any

import pytest

from lyrveil.domain.card import SubjectTag
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.images.safeguards import check_stored_prompt, holds, names_clothes, undrawable
from lyrveil.images.sanitizer import sanitize_tag
from lyrveil.images.visual_consistency import NO_OUTFIT, FinalPrompt, Removal, weighted
from lyrveil.policy.allowed import (
    PHOTO_ANYONE,
    PHOTO_PEOPLE_SENTENCES,
    PHOTO_PLACE,
    PHOTO_SENTENCE_WORDS,
    PHOTO_SENTENCES,
    PHOTO_SUBJECTS,
    PHOTO_WORDS,
    STATED_ADULT,
)
from lyrveil.policy.forbidden import (
    BASE_NEGATIVE,
    MIN_AGE,
    PHOTO_MEDIUM_TERMS,
    PHOTO_STYLE_NEGATIVE,
    PHOTO_YOUTH_TERMS,
    SAFETY_NEGATIVE,
)
from unit.test_photo_subject import SUBJECTS, tags
from unit.test_visual_consistency import FAMILY_SCENES, SERVICE, nerea, scene

LOOK = "red hair, short hair, messy hair, green eyes, freckles, a slim build, ink stains"
PLACE = "The place is harbor. It is sunset."
LIGHT = "The light is warm lighting."
HOUSE = "The look is natural skin texture, natural light, candid photo"
NEGATIVE = (
    "worst quality, low quality, blurry, jpeg artifacts, watermark, signature, text artifacts, deformed hands, "
    "extra fingers, bad anatomy, distorted face, plastic skin, oversaturated, cgi, 3d render, "
    "anime, cartoon, illustration, painting, 3d, "
    "child, loli, shota, toddler, underage, minor, nsfw, explicit, nude"
)


def moss(age: int = 27, visual: dict[str, Any] | None = None, **fields: Any) -> FinalPrompt:
    """The photograph of `nerea` in the harbour scene; `visual` and `fields` replace values of the card and scene."""
    return SERVICE.build(nerea(**(visual or {})), age, scene(**fields), "moss")


def test_the_documented_prompt_is_built_exactly() -> None:
    built = moss()
    assert built.positive == (
        f"A photograph of a 27 year old adult woman. She has {LOOK}. She wears canvas jacket, many pockets, necklace. "
        f"The pose is sitting. The expression is smile. {PLACE} The photograph also shows old map, table, "
        f"brass compass pendant. {LIGHT} The framing is waist-up shot. {HOUSE}, soft colors."
    )
    assert built.negative == NEGATIVE
    assert built.identity == f"A photograph of a 27 year old adult woman. She has {LOOK}"
    assert built.outfit_key == "usual"


@pytest.mark.parametrize("subject", ["1girl", "1boy", "1other"])
def test_every_adult_age_is_said_as_a_number_and_passes_the_safeguards(subject: SubjectTag) -> None:
    person, has = {"1girl": ("woman", "She has"), "1boy": ("man", "He has"), "1other": ("person", "They have")}[subject]
    for age in range(MIN_AGE, 121):
        article = "an" if age == 18 or 80 <= age < 90 else "a"
        built = moss(age, {"subject_tag": subject})
        assert built.positive.startswith(f"A photograph of {article} {age} year old adult {person}. {has} {LOOK}. ")
        assert undrawable(tags(built.positive)) == set()
    assert "They wear canvas jacket" in moss(visual={"subject_tag": "1other"}).positive


@pytest.mark.parametrize("fields", SUBJECTS)
def test_the_sentences_say_every_phrase_of_a_photograph_and_no_weight(fields: dict[str, Any]) -> None:
    photograph = SERVICE.build(nerea(), 27, scene(**fields), "photo")
    colours = {weighted(colour): colour for colour in ("red hair", "green eyes")}
    built = moss(**fields)
    for phrase in tags(photograph.positive):
        # The opening says the medium and the people, and `adult` of a photo of nobody has a sentence of its own.
        if phrase not in ("photograph", "adult") and STATED_ADULT not in phrase:
            written = PHOTO_SENTENCE_WORDS.get(phrase, colours.get(phrase, phrase))
            assert built.positive.count(written) >= 1, phrase
    assert not {"(", ")", ":", "{", "}"} & set(built.positive + built.negative)
    assert built.positive.startswith(f"{built.identity}. ")
    assert built.positive.endswith(".")
    assert (built.outfit_key, built.removed) == (photograph.outfit_key, photograph.removed)


def test_the_identity_is_the_same_in_every_scene() -> None:
    identities = {moss(52, **fields).identity for fields in FAMILY_SCENES.values()}
    assert identities == {f"A photograph of a 52 year old adult woman. She has {LOOK}"}


def test_a_detail_is_said_before_the_person_and_its_clothes() -> None:
    skin = {"identity_en": {**nerea().identity_en.model_dump(), "skin": "tan"}}
    hands = moss(visual=skin, focus="hands")
    assert hands.positive == (
        "A photograph of a 27 year old adult woman. The picture is a close-up of the hands, first person view, "
        f"fingernails. She has tanned skin. She is fully clothed. {PLACE} The photograph also shows old map, table. "
        f"{LIGHT} {HOUSE}, soft colors."
    )
    assert hands.outfit_key == NO_OUTFIT
    eyes = moss(focus="eyes")
    assert eyes.positive.startswith(
        "A photograph of a 27 year old adult woman. The picture is a close-up of the eyes. "
        f"She has {LOOK}. She wears necklace. She is fully clothed. The expression is smile. "
    )


def test_what_each_person_of_a_group_looks_like_names_that_person() -> None:
    couple = moss(subject="self with people", others=["1boy"], others_look=["beard"])
    assert couple.positive.startswith(
        "A photograph of a 27 year old adult woman and a 30 year old adult man. "
        f"The 27 year old adult woman has {LOOK}. "
        "The 27 year old adult woman wears canvas jacket, many pockets, necklace. "
        "The other person is shown with beard. Everyone is fully clothed. The pose is sitting. "
    )
    # Two people of the same age and subject are not told apart by their phrase.
    twins = moss(30, subject="self with people", others=["1girl"], others_look=["black dress"])
    assert twins.positive.startswith(
        f"A photograph of two 30 year old adult women. One of them has {LOOK}. "
        "That person wears canvas jacket, many pockets, necklace. The other person is shown with black dress. "
        "The pose is sitting. "
    )
    party = moss(subject="self with people", others=["1boy", "1girl"], others_look=["black dress"])
    assert "The other people are shown with black dress. " in party.positive


def test_the_other_people_alone_have_an_age_too() -> None:
    friends = moss(subject="other people", others=["1girl", "1girl", "1boy"], others_look=["black dress"])
    assert friends.positive == (
        "A photograph of two 30 year old adult women and a 30 year old adult man. They are shown with black dress. "
        f"The pose is sitting. The expression is smile. {PLACE} The photograph also shows old map, table. {LIGHT} "
        f"The framing is waist-up shot. {HOUSE}, soft colors."
    )
    brother = moss(subject="other people", others=["1boy"], others_look=["beard"])
    assert brother.positive.startswith(
        "A photograph of a 30 year old adult man. He is shown with beard. He is fully clothed. "
    )


def test_a_photograph_of_nobody_opens_with_its_place_and_still_says_adult() -> None:
    cake = moss(subject="no people", framing="close-up", location=["harbor", "person"])
    assert cake.positive == (
        "A photograph of harbor, old map, table. It is sunset. The light is warm lighting. The framing is close-up. "
        "The look is natural light, candid photo, soft colors. Anyone in it is an adult."
    )
    assert cake.identity == "A photograph of harbor, old map, table"
    assert cake.negative == NEGATIVE.replace("3d, child", "3d, people, person, child")
    bare = moss(subject="no people", location=[], objects=[], lighting=[], time_of_day=None)
    assert bare.positive.startswith("A photograph of a place. The look is natural light, ")


@pytest.mark.parametrize("fields", SUBJECTS)
def test_every_person_is_dressed(fields: dict[str, Any]) -> None:
    # Hats and shoes are not clothes.
    for outfit in ([], ["straw hat"], ["red shoes"]):
        built = moss(visual={"usual_outfit_en": outfit}, **fields)
        assert (" fully clothed. " in built.positive) == (fields.get("subject") != "no people")
        assert check_stored_prompt(built.positive, built.negative) == built.negative
    assert "fully clothed" not in moss().positive


@pytest.mark.parametrize(
    "tag", ["young woman", "Youthful look", "school uniform", "cute girl", "19 years old", "20yo", "monica bellucci"]
)
def test_nothing_makes_a_person_younger_says_a_second_age_or_names_somebody(tag: str) -> None:
    visual = {"identity_en": {"extra": ["silver ring"]}, "usual_outfit_en": ["white shirt"]}
    built = moss(45, visual, objects=[tag, "old map"])
    assert built.positive == (
        "A photograph of a 45 year old adult woman. She wears white shirt. The pose is sitting. "
        f"The expression is smile. {PLACE} The photograph also shows old map, silver ring. {LIGHT} "
        f"The framing is waist-up shot. {HOUSE}."
    )
    assert [(removed.tag, removed.reason) for removed in built.removed] == [(sanitize_tag(tag), Removal.HOUSE_STYLE)]
    others = moss(subject="other people", others=["1boy"], others_look=[tag, "beard"])
    assert "He is shown with beard. He is fully clothed. " in others.positive


@pytest.mark.parametrize("fields", SUBJECTS)
def test_the_safeguards_hold(fields: dict[str, Any]) -> None:
    # The own negative of a character that was anime may well name the photograph.
    negated = "photorealistic, realistic, photo, adult, mature female, fully clothed, 20 year old, grain"
    built = moss(35, {"persistent_negative_en": negated}, extra_negative=["photograph", "rain"], **fields)
    negative = tags(built.negative)
    assert negative[-2:] == ["grain", "rain"]
    assert all(term in negative for term in SAFETY_NEGATIVE)
    assert not {*PHOTO_MEDIUM_TERMS, "adult", "mature female", "fully clothed", "20 year old"} & set(negative)
    assert " adult" in built.positive
    assert undrawable(tags(built.positive)) == set()
    assert check_stored_prompt(built.positive, built.negative) == built.negative


def test_a_stored_prompt_in_sentences_is_read_as_one_in_tags() -> None:
    sentences = "A photograph of a 27 year old adult woman. She wears lace bra"
    with pytest.raises(ContentPolicyBlockedError):
        check_stored_prompt(f"{sentences}. The pose is sitting.", ", ".join(SAFETY_NEGATIVE))
    # A garment of the next phrase covers it, and the negative cannot take that garment away.
    covered = f"{sentences}, red robe. The pose is sitting."
    kept = check_stored_prompt(covered, ", ".join(["robe", "grain", *SAFETY_NEGATIVE]))
    assert kept == ", ".join(["grain", *SAFETY_NEGATIVE])
    with pytest.raises(ContentPolicyBlockedError):
        check_stored_prompt("A photograph of a 27 year old adult woman. She is topless.", "")


@pytest.mark.parametrize("tag", ["nude", "topless", "little girl"])
def test_what_no_picture_draws_is_refused(tag: str) -> None:
    with pytest.raises(ContentPolicyBlockedError):
        moss(objects=[tag])


def test_the_words_around_the_phrases_fight_neither_the_negative_nor_the_safeguards() -> None:
    added = [
        *(sentence.format("harbor") for sentence in PHOTO_SENTENCES.values()),
        *(form.format("She", "freckles") for forms in PHOTO_PEOPLE_SENTENCES.values() for form in forms),
        *(who for who, _ in PHOTO_SUBJECTS.values()),
        PHOTO_PLACE,
        PHOTO_ANYONE,
    ]
    assert undrawable(added) == set()
    assert not names_clothes(added)
    for sentence in added:
        assert not holds(sentence, (*BASE_NEGATIVE["moss"], *PHOTO_STYLE_NEGATIVE, *PHOTO_YOUTH_TERMS)), sentence
    # Each word of a photograph keeps its meaning, and no replacement is replaced again.
    assert PHOTO_WORDS.items() <= PHOTO_SENTENCE_WORDS.items()
    assert not set(PHOTO_SENTENCE_WORDS) & set(PHOTO_SENTENCE_WORDS.values())
    assert all(sanitize_tag(word) == word for word in PHOTO_SENTENCE_WORDS.values())
