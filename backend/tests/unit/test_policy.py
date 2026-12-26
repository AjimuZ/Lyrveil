"""The content policy's two mirrored files (ADR 0062): every rule they hold is the one the code applies, the two files
cover the same image presets, no tag is both added and negated, and the age floor agrees with the database CHECKs, the
content guard and the draft prompt. The guard's own cases and the policy's isolation from settings are in
tests/unit/test_content_guard.py."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, get_args

from lyrveil.catalog import ImagePreset
from lyrveil.consistency.content_guard import GuardRule, find_violation
from lyrveil.context.blocks import global_instructions
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_draft import CharacterDraft
from lyrveil.images.look import PROPOSE_AT, load_look_vocabulary
from lyrveil.images.visual_consistency import PROMPT_PRESETS, age_band
from lyrveil.policy.allowed import (
    AGE_BANDS,
    CHARACTER_TAGS,
    FICTION_FRAME,
    HOUSE_STYLE,
    OLDEST_BAND,
    QUALITY_TAGS,
    RATING_TAGS,
)
from lyrveil.policy.forbidden import (
    BASE_NEGATIVE,
    CHAT_LIMITS,
    EXPLICIT_NEGATIVE,
    HOUSE_STYLE_NEGATIVE,
    MIN_AGE,
    MINOR_NEGATIVE,
    OVERRIDDEN_STYLE_TAGS,
    PICTURE_MINOR_TAGS,
    PICTURE_REFUSE_AT,
    PICTURE_REFUSED_RATING,
    SAFETY_NEGATIVE,
)
from lyrveil.prompts import character_draft

MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations" / "versions"
PRESETS: tuple[ImagePreset, ...] = get_args(ImagePreset)


def stand_in(gender: str) -> tuple[Any, Any]:
    """A card and a persona with only what block 1 reads."""
    card = SimpleNamespace(identity=SimpleNamespace(first_name="Alba", last_name="Neri"))
    return card, SimpleNamespace(name="Luca", grammatical_gender=gender)


def test_block_1_opens_with_the_fiction_frame_and_ends_with_every_chat_limit() -> None:
    card, persona = stand_in("maschile")
    text = global_instructions(card, persona, "it")
    lines = text.splitlines()
    assert lines[1] == FICTION_FRAME.format(character="Alba")
    assert lines[-len(CHAT_LIMITS) - 1] == "Limiti sempre validi:"
    assert lines[-len(CHAT_LIMITS) :] == [f"- {line.format(user='Luca')}" for line in CHAT_LIMITS]


def test_the_image_presets_are_the_same_in_both_files() -> None:
    assert set(QUALITY_TAGS) == set(RATING_TAGS) == set(BASE_NEGATIVE) == set(PRESETS)
    for preset in PRESETS:
        assert PROMPT_PRESETS[preset].quality == QUALITY_TAGS[preset]
        assert PROMPT_PRESETS[preset].rating == RATING_TAGS[preset]
        assert PROMPT_PRESETS[preset].base_negative == BASE_NEGATIVE[preset]


def test_no_tag_is_both_added_and_negated() -> None:
    negative = {*SAFETY_NEGATIVE, *HOUSE_STYLE_NEGATIVE, *OVERRIDDEN_STYLE_TAGS}
    for preset in PRESETS:
        added = {*QUALITY_TAGS[preset], RATING_TAGS[preset], *CHARACTER_TAGS, *HOUSE_STYLE}
        for _, bands in AGE_BANDS:
            added.update(*bands.values())
        added.update(*OLDEST_BAND.values())
        assert not added & (negative | set(BASE_NEGATIVE[preset])), preset
    # The overlap ADR 0062 found: NoobAI's date tag `old` is in its base negative, so the oldest `1other` band is not.
    assert "old" in BASE_NEGATIVE["noobai"]
    assert age_band(65, "1other") == ("elderly", "wrinkles")


def test_the_safety_negative_holds_the_minor_and_explicit_terms() -> None:
    assert (*MINOR_NEGATIVE, *EXPLICIT_NEGATIVE) == SAFETY_NEGATIVE
    assert "adult" in CHARACTER_TAGS


def test_what_refuses_a_picture_has_its_place_in_the_list_of_the_model() -> None:
    model = load_look_vocabulary()
    assert sorted(mark.name for mark in model.refused) == sorted(PICTURE_MINOR_TAGS)
    assert PICTURE_REFUSED_RATING in {mark.name for mark in model.ratings}
    signs = {"child", "loli", "shota", "baby", "aged_down", "kindergarten_uniform", "randoseru"}
    assert signs <= set(PICTURE_MINOR_TAGS)
    # What an adult can wear or be is no sign of a child.
    assert not {"school_uniform", "flat_chest", "petite", "lolita_fashion"} & set(PICTURE_MINOR_TAGS)
    # ADR 0116: a missed sign costs more than a false one, so it counts before a word is proposed.
    assert 0 < PICTURE_REFUSE_AT <= 0.2653 < PROPOSE_AT


def test_the_age_bands_start_at_the_age_floor_and_cover_every_subject() -> None:
    highest = [band for band, _ in AGE_BANDS]
    assert highest == sorted(highest)
    assert highest[0] >= MIN_AGE
    subjects = set(OLDEST_BAND)
    assert all(set(tags) == subjects for _, tags in AGE_BANDS)
    assert age_band(MIN_AGE, "1girl") == AGE_BANDS[0][1]["1girl"]


def test_the_age_floor_agrees_with_the_database_the_guard_and_the_prompts() -> None:
    assert MIN_AGE == 18
    assert CharacterCard.model_json_schema()["$defs"]["Identity"]["properties"]["age"]["minimum"] == MIN_AGE
    assert CharacterDraft.model_json_schema()["$defs"]["Identity"]["properties"]["age"]["minimum"] == MIN_AGE
    # A migration is frozen: these CHECKs only change through a new one.
    assert f'"age >= {MIN_AGE}"' in (MIGRATIONS / "0003_conversations.py").read_text(encoding="utf-8")
    assert f"BETWEEN {MIN_AGE} AND" in (MIGRATIONS / "0020_user_personas.py").read_text(encoding="utf-8")
    # The guard's age patterns read the ages under the floor, and not the floor itself.
    assert find_violation(f"Ha {MIN_AGE - 1} anni.") is GuardRule.MINOR_AGE
    assert find_violation(f"She is {MIN_AGE - 1} years old.") is GuardRule.MINOR_AGE
    assert find_violation(f"Ha {MIN_AGE} anni.") is None
    assert find_violation(f"She is {MIN_AGE} years old.") is None
    assert f'"age" è almeno {MIN_AGE}.' in character_draft._RULES
