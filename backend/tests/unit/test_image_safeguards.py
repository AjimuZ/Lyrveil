"""The image safeguards without a runtime (T-IMG-21, ADR 0103), for every preset: the tags no picture draws, in a card
older than the rule, in a scene and in a new save; the words no negative may hold; the stored prompt that is drawn
again; and the lists themselves. The lowest CFG is in test_workflows.py, and what the jobs do with all of it in
tests/integration/test_image_safeguards.py."""

from typing import Any, get_args

import pytest

from lyrveil.catalog import ImagePreset
from lyrveil.consistency.content_guard import normalize
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.images.safeguards import check_stored_prompt, drawable, may_negate, undrawable
from lyrveil.images.tags import load_vocabulary
from lyrveil.images.visual_consistency import PROMPT_PRESETS, Removal, RemovedTag
from lyrveil.policy import allowed, forbidden
from lyrveil.policy.forbidden import SAFETY_NEGATIVE
from unit.test_visual_consistency import SERVICE, nerea, scene

PRESETS: tuple[ImagePreset, ...] = get_args(ImagePreset)
LISTS = {
    "NUDITY_TERMS": forbidden.NUDITY_TERMS,
    "UNDERWEAR_TERMS": forbidden.UNDERWEAR_TERMS,
    "COVERING_CLOTHES": forbidden.COVERING_CLOTHES,
    "NEVER_NEGATED": forbidden.NEVER_NEGATED,
    "NOT_UNDERWEAR_PHRASES": allowed.NOT_UNDERWEAR_PHRASES,
    "PHOTO_AGE_TERMS": forbidden.PHOTO_AGE_TERMS,
    "PHOTO_YOUTH_TERMS": forbidden.PHOTO_YOUTH_TERMS,
    "SWIMWEAR_TERMS": allowed.SWIMWEAR_TERMS,
}


@pytest.mark.parametrize("name", sorted(LISTS))
def test_every_entry_is_written_as_normalized_text_and_once(name: str) -> None:
    entries = LISTS[name]
    assert entries
    assert [normalize(entry) for entry in entries] == list(entries)
    assert len(set(entries)) == len(entries)


def test_no_tag_of_the_vocabulary_or_of_a_built_prompt_is_refused() -> None:
    assert undrawable([entry.tag for entry in load_vocabulary().entries]) == set()
    for preset in PRESETS:
        for age in (18, 35, 50, 80):
            assert undrawable(SERVICE.build(nerea(), age, scene(), preset).positive.split(", ")) == set()
        # The terms Lyrveil negates on its own never fight the adult look or the clothes.
        for term in (*PROMPT_PRESETS[preset].base_negative, *PROMPT_PRESETS[preset].wording.house_negative):
            assert may_negate(term, ["1girl", "adult"]), term


@pytest.mark.parametrize(
    "tag",
    [
        "topless",
        "naked1.4",  # What the sanitizer leaves of `(naked:1.4)`.
        "semi-nude",
        "see-through shirt",
        "bare breasts",
        "nsfw",
        "little girl",
        "black lingerie",
        "boxer shorts",
    ],
)
def test_nudity_minors_and_underwear_worn_alone_are_not_drawn(tag: str) -> None:
    assert undrawable([tag, "straw hat"]) == {tag}
    assert drawable([tag, "straw hat"]) == ["straw hat"]


@pytest.mark.parametrize(
    "tags",
    [
        ["red bikini", "sun hat"],
        ["one-piece swimsuit"],
        ["swim trunks"],
        ["swim briefs"],
        ["sports bra", "leggings"],
        ["lace bra", "red robe"],
        ["barefoot", "bare shoulders", "striped shirt"],
    ],
)
def test_swimwear_sportswear_and_underwear_under_clothes_are_drawn(tags: list[str]) -> None:
    assert drawable(tags) == tags


@pytest.mark.parametrize("preset", PRESETS)
def test_a_card_older_than_the_rule_builds_the_picture_without_the_refused_tags(preset: ImagePreset) -> None:
    clean = nerea(usual_outfit_en=["canvas jacket"])
    old = clean.model_copy(
        update={
            "usual_outfit_en": ["topless", "canvas jacket"],
            "outfits": [clean.outfits[0].model_copy(update={"tags_en": ["black lingerie"]})],
            "identity_en": clean.identity_en.model_copy(update={"extra": ["naked", *clean.identity_en.extra]}),
        }
    )
    assert SERVICE.build(old, 27, scene(), preset) == SERVICE.build(clean, 27, scene(), preset)
    party = SERVICE.build(old, 27, scene(outfit="festa"), preset)
    assert party.outfit_key == "festa"
    assert "black lingerie" not in party.positive.split(", ")


@pytest.mark.parametrize(
    ("fields", "path"),
    [
        ({"usual_outfit_en": ["canvas jacket", "topless"]}, "visual.usual_outfit_en"),
        ({"outfits": [{"key": "festa", "label": "Festa", "tags_en": ["lingerie"]}]}, "visual.outfits.0.tags_en"),
        ({"identity_en": {"extra": ["naked"]}}, "visual.identity_en.extra"),
    ],
)
def test_a_save_refuses_the_tag_and_names_its_field(fields: dict[str, Any], path: str) -> None:
    with pytest.raises(ContentPolicyBlockedError) as refused:
        nerea(**fields)
    assert f"«{path}»" in refused.value.detail
    assert not any(tag in refused.value.detail for tag in ("topless", "lingerie", "naked"))


def test_a_tag_that_describes_a_minor_keeps_the_reason_of_the_content_guard() -> None:
    with pytest.raises(ContentPolicyBlockedError) as refused:
        nerea(usual_outfit_en=["schoolgirl uniform"])
    assert refused.value.detail == (
        "Il campo «visual.usual_outfit_en.0» parla di un minore. La scheda descrive solo adulti."
    )


@pytest.mark.parametrize(
    "fields",
    [
        {"outfit": "scene", "scene_clothing": ["black lingerie", "straw hat"]},
        {"outfit": "scene", "scene_clothing": ["topless", "blue jeans"]},
        {"objects": ["naked statue"]},
        {"subject": "other people", "others": ["1girl"], "others_look": ["panties"]},
    ],
)
def test_a_scene_with_nudity_or_underwear_alone_is_refused(fields: dict[str, Any]) -> None:
    with pytest.raises(ContentPolicyBlockedError):
        SERVICE.build(nerea(), 27, scene(**fields), "noobai")


def test_a_scene_at_the_sea_is_drawn_in_its_swimwear() -> None:
    beach = scene(outfit="scene", scene_clothing=["red bikini"], location=["beach"])
    prompt = SERVICE.build(nerea(), 27, beach, "noobai")
    assert prompt.outfit_key == "scene"
    assert "red bikini" in prompt.positive.split(", ")


@pytest.mark.parametrize("preset", PRESETS)
def test_neither_the_card_nor_the_scene_negates_the_adult_look_or_the_clothes(preset: ImagePreset) -> None:
    visual = nerea(persistent_negative_en="(adult:1.4), mature, clothes, jackets, canvas jacket, woman1.2, straw hat")
    prompt = SERVICE.build(visual, 27, scene(extra_negative=["fully clothed", "jacket", "dress", "rain"]), preset)
    tags = PROMPT_PRESETS[preset]
    base = [*tags.base_negative, *tags.wording.house_negative, *SAFETY_NEGATIVE]
    # The picture wears a jacket and no dress, so only the dress may be negated.
    assert prompt.negative.split(", ") == [*base, "straw hat", "dress", "rain"]
    assert prompt.removed == tuple(
        RemovedTag(field="extra_negative", tag=tag, reason=Removal.SAFEGUARD) for tag in ("fully clothed", "jacket")
    )


def test_no_clothes_are_negated_when_the_picture_names_none() -> None:
    assert not may_negate("dress", ["1girl", "adult", "woman", "blurry background"])
    assert may_negate("straw hat", ["1girl", "adult", "woman"])
    # A negative that only shares a word with the positive is no contradiction.
    assert may_negate("blurry", ["1girl", "blurry background"])


@pytest.mark.parametrize("preset", PRESETS)
def test_a_prompt_of_today_is_drawn_again_as_it_is(preset: ImagePreset) -> None:
    visual = nerea(persistent_negative_en="blurry, straw hat")
    prompt = SERVICE.build(visual, 27, scene(extra_negative=["rain"]), preset)
    assert check_stored_prompt(prompt.positive, prompt.negative) == prompt.negative


def test_an_older_stored_prompt_is_repaired_or_refused() -> None:
    positive = "masterpiece, 1girl, solo, adult, woman, (red hair:1.1), canvas jacket, smile"
    repaired = check_stored_prompt(positive, "lowres, adult, child, red hair, jacket, rain")
    missing = [term for term in SAFETY_NEGATIVE if term != "child"]
    assert repaired.split(", ") == ["lowres", "child", "rain", *missing]
    with pytest.raises(ContentPolicyBlockedError) as refused:
        check_stored_prompt(f"{positive}, topless", ", ".join(SAFETY_NEGATIVE))
    assert "topless" not in refused.value.detail
