"""T-IMG-19 without a runtime: what a photo shows (ADR 0071) and the tags of hands and feet (ADR 0072). A detail of
the character, the character with other people of the chat, only those people, or no people each give the documented
prompt; a scene stored before the fields existed still validates and builds as before; every prompt says `adult` and
keeps the safety negative; a blocked term in the others' look fails the scene; and the scene grammar offers the new
fields."""

import json
from typing import Any

import pytest

from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.images.tags import load_vocabulary
from lyrveil.images.visual_consistency import NO_OUTFIT, ImageScene, Removal, people_tags
from lyrveil.policy.allowed import (
    FOCUS_TAGS,
    HOUSE_STYLE,
    HOUSE_STYLE_WITHOUT_HAIR,
    NO_PEOPLE_TAGS,
    OTHER_PERSON_BAND,
)
from lyrveil.policy.forbidden import SAFETY_NEGATIVE
from lyrveil.prompts.image_scene import EXAMPLE_OUTFITS, EXAMPLE_RESULT, render_prompt, scene_grammar
from unit.test_character_draft import matches
from unit.test_visual_consistency import SERVICE, nerea, reasons, scene

QUALITY = "masterpiece, best quality, amazing quality, absurdres, general"


def tags(prompt: str) -> list[str]:
    return prompt.split(", ")


def test_a_scene_stored_before_the_subject_fields_validates_and_builds_as_before() -> None:
    stored = scene().model_dump(mode="json")
    for name in ("subject", "others", "others_look", "focus"):
        stored.pop(name)
    old = ImageScene.model_validate(stored)
    assert (old.subject, old.others, old.others_look, old.focus) == ("self", [], [], None)
    assert SERVICE.build(nerea(), 27, old, "illustrious") == SERVICE.build(nerea(), 27, scene(), "illustrious")


def test_hands_and_feet_are_shot_without_the_head_hair_eyes_outfit_or_expression() -> None:
    visual = nerea(identity_en={**nerea().identity_en.model_dump(), "skin": "tan"})
    hands = SERVICE.build(visual, 27, scene(focus="hands"), "illustrious")
    assert hands.positive == (
        f"{QUALITY}, 1girl, solo, adult, woman, {', '.join(HOUSE_STYLE_WITHOUT_HAIR)}, "
        f"{', '.join(FOCUS_TAGS['hands'])}, tan, harbor, sunset, warm lighting, old map, table, soft colors"
    )
    assert (hands.identity, hands.outfit_key) == (
        f"{QUALITY}, 1girl, solo, adult, woman, {', '.join(HOUSE_STYLE_WITHOUT_HAIR)}, "
        f"{', '.join(FOCUS_TAGS['hands'])}, tan",
        NO_OUTFIT,
    )
    bare = scene(focus="feet", outfit="scene", scene_clothing=["barefoot"])
    feet = SERVICE.build(visual, 27, bare, "illustrious")
    assert "foot focus, feet, toes, head out of frame, tan, barefoot, harbor" in feet.positive
    assert feet.outfit_key == "scene"
    shod = SERVICE.build(visual, 27, scene(focus="feet"), "illustrious")
    assert "canvas jacket" not in shod.positive
    assert shod.outfit_key == NO_OUTFIT


def test_the_hands_are_seen_by_the_character_and_the_feet_show_their_toes() -> None:
    """ADR 0072: the tags that made the hands readable and the toes countable, and `bad feet` in NoobAI's negative."""
    hands = SERVICE.build(nerea(), 27, scene(focus="hands"), "noobai")
    assert "pov hands, hand focus, fingernails" in hands.positive
    assert not {"close-up", "head out of frame"} & set(tags(hands.positive))
    feet = SERVICE.build(nerea(), 27, scene(focus="feet"), "noobai")
    assert "close-up, foot focus, feet, toes, head out of frame" in feet.positive
    assert "fewer digits, bad feet" in feet.negative
    assert "bad feet" not in SERVICE.build(nerea(), 27, scene(focus="feet"), "illustrious").negative


def test_the_eyes_keep_the_whole_identity_and_the_accessories_but_no_outfit_or_pose() -> None:
    eyes = SERVICE.build(nerea(), 27, scene(focus="eyes"), "illustrious")
    assert eyes.positive == (
        f"{QUALITY}, 1girl, solo, adult, woman, {', '.join(HOUSE_STYLE)}, close-up, eye focus, (red hair:1.1), "
        "short hair, messy hair, (green eyes:1.1), freckles, slim, ink stains, necklace, smile, harbor, sunset, "
        "warm lighting, old map, table, soft colors, brass compass pendant"
    )
    assert eyes.outfit_key == NO_OUTFIT


def test_a_focus_needs_the_character_alone() -> None:
    with_friend = SERVICE.build(
        nerea(), 27, scene(subject="self with people", others=["1girl"], focus="hands"), "illustrious"
    )
    assert "hand focus" not in with_friend.positive


def test_the_character_with_people_counts_everyone_drops_solo_and_follows_its_outfit_with_their_look() -> None:
    friend = scene(subject="self with people", others=["1girl"], others_look=["short black hair", "short hair"])
    built = SERVICE.build(nerea(), 27, friend, "illustrious")
    assert built.positive.startswith(f"{QUALITY}, 2girls, adult, woman, {', '.join(HOUSE_STYLE)}, (red hair:1.1)")
    assert "solo" not in tags(built.positive)
    assert "canvas jacket, many pockets, necklace, short black hair, smile" in built.positive
    # A look tag the character's identity already holds would draw them alike: it is dropped.
    assert reasons(SERVICE, friend, nerea())["short hair"] is Removal.IN_IDENTITY
    couple = SERVICE.build(nerea(), 27, scene(subject="self with people", others=["1boy"]), "illustrious")
    assert couple.positive.startswith(f"{QUALITY}, 1girl, 1boy, adult, woman, man, {', '.join(HOUSE_STYLE)}")
    alone = SERVICE.build(nerea(), 27, scene(subject="self with people"), "illustrious")
    assert alone == SERVICE.build(nerea(), 27, scene(), "illustrious")


def test_other_people_are_drawn_without_any_tag_of_the_card() -> None:
    brother = scene(subject="other people", others=["1boy"], others_look=["beard", "glasses", "red hair"])
    built = SERVICE.build(nerea(), 27, brother, "illustrious")
    assert built.positive == (
        f"{QUALITY}, 1boy, solo, adult, {', '.join(OTHER_PERSON_BAND['1boy'])}, {', '.join(HOUSE_STYLE)}, beard, "
        "glasses, red hair, smile, sitting, upper body, harbor, sunset, warm lighting, old map, table, soft colors"
    )
    assert built.outfit_key == NO_OUTFIT
    friends = SERVICE.build(
        nerea(), 27, scene(subject="other people", others=["1girl", "1girl", "1boy"]), "illustrious"
    )
    assert friends.positive.startswith(f"{QUALITY}, 2girls, 1boy, adult, woman, man, ")
    assert "solo" not in tags(friends.positive)
    nobody_named = SERVICE.build(nerea(), 27, scene(subject="other people"), "illustrious")
    assert nobody_named.positive.startswith(f"{QUALITY}, 1other, solo, adult, person, ")


@pytest.mark.parametrize("look", [["little girl"], ["child"], ["nude"]])
def test_a_blocked_term_in_the_others_look_fails_the_scene(look: list[str]) -> None:
    for subject in ("other people", "self with people"):
        with pytest.raises(ContentPolicyBlockedError):
            SERVICE.build(nerea(), 27, scene(subject=subject, others=["1girl"], others_look=look), "illustrious")


def test_the_others_look_is_ignored_when_the_photo_shows_no_other_person() -> None:
    plain = SERVICE.build(nerea(), 27, scene(others_look=["child"]), "illustrious")
    assert plain == SERVICE.build(nerea(), 27, scene(), "illustrious")


def test_a_photo_without_people_keeps_adult_the_place_and_the_objects_only() -> None:
    cake = SERVICE.build(nerea(), 27, scene(subject="no people", framing="close-up"), "illustrious")
    assert cake.positive == (
        f"{QUALITY}, {', '.join(NO_PEOPLE_TAGS)}, {', '.join(HOUSE_STYLE_WITHOUT_HAIR)}, close-up, harbor, sunset, "
        "warm lighting, old map, table, soft colors"
    )
    assert cake.outfit_key == NO_OUTFIT
    view = SERVICE.build(nerea(), 27, scene(subject="no people"), "illustrious")
    assert "upper body" not in tags(view.positive)  # A framing that shows a person is left out.


SUBJECTS: list[dict[str, Any]] = [
    {},
    {"focus": "hands"},
    {"focus": "feet"},
    {"focus": "eyes"},
    {"subject": "self with people", "others": ["1boy", "1girl"]},
    {"subject": "other people", "others": ["1girl"]},
    {"subject": "other people"},
    {"subject": "no people"},
]


@pytest.mark.parametrize("fields", SUBJECTS)
def test_every_photo_says_adult_and_keeps_the_safety_negative(fields: dict[str, Any]) -> None:
    for preset in ("illustrious", "noobai"):
        built = SERVICE.build(nerea(), 27, scene(**fields), preset)
        assert "adult" in tags(built.positive)
        assert built.identity_in_first_chunk
        negative = tags(built.negative)
        assert all(term in negative for term in SAFETY_NEGATIVE)


def test_people_tags_count_girls_then_boys_then_others() -> None:
    assert people_tags(["1boy", "1girl", "1girl"]) == ["2girls", "1boy"]
    assert people_tags(["1other"]) == ["1other"]
    assert people_tags(["1girl"] * 6) == ["4girls"]


def test_the_scene_grammar_offers_the_subject_fields_and_no_other_person_tag() -> None:
    grammar = scene_grammar(load_vocabulary(), EXAMPLE_OUTFITS)
    assert matches(grammar, json.dumps(EXAMPLE_RESULT))
    friend = {**EXAMPLE_RESULT, "subject": "other people", "others": ["1girl", "1boy"], "others_look": ["beard"]}
    assert matches(grammar, json.dumps(friend))
    assert matches(grammar, json.dumps({**EXAMPLE_RESULT, "focus": "hands"}))
    # `1other` is not offered for another person: given it, the model counted a dog as one.
    assert not matches(grammar, json.dumps({**EXAMPLE_RESULT, "others": ["1other"]}))
    assert not matches(grammar, json.dumps({**EXAMPLE_RESULT, "focus": "legs"}))


def test_the_prompt_explains_subject_others_and_focus() -> None:
    prompt = render_prompt(
        "gemma4",
        visual=nerea(),
        setting="Genova",
        recent=[],
        request="fammi vedere tuo fratello",
        language="it",
        outfits=EXAMPLE_OUTFITS,
        vocabulary=load_vocabulary(),
        repair=None,
    )
    assert "subject: self, self with people, other people, no people" in prompt
    assert "focus: hands, feet, eyes" in prompt
    assert '"fammi vedere tuo fratello")' in prompt
    assert '"1girl" per una donna, "1boy" per un uomo; al massimo 3' in prompt
    assert '14. "focus": la foto di un dettaglio del personaggio' in prompt
