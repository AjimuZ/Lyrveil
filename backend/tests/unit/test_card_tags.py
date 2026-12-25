"""T-CHR-17, the rule of ADR 0110 without a database: which look fields wait for English tags, what a save and a
translation record, and which tags a save made from an older version keeps. T-CHR-18: the tags a portrait wrote reach
the card in the form."""

from typing import Any

import pytest

from lyrveil.domain.card import VisualProfile
from lyrveil.domain.card_tags import (
    DraftedLook,
    PastLook,
    copy_tags,
    fields_to_translate,
    keep_newer_tags,
    record_after_replacement,
    record_after_save,
    record_after_translation,
    record_of_edited_draft,
    record_of_present_tags,
    record_of_version,
    with_drafted_tags,
    without_tags,
)

LOOK_FIELDS = ["hair", "eyes", "face", "body", "distinctive_marks", "accessories", "art_style", "clothing"]
TAGGED = VisualProfile.model_validate(
    {
        "hair": "Capelli rossi corti.",
        "eyes": "Occhi verdi.",
        "identity_en": {"hair_color": "red hair", "eye_color": "green eyes"},
        "usual_outfit_en": ["canvas jacket"],
    }
)


def edited(look: VisualProfile, *, tags: dict[str, Any] | None = None, **fields: Any) -> VisualProfile:
    """`look` with other fields, and with `tags` in its identity slots when given."""
    raw = {**look.model_dump(), **fields}
    return VisualProfile.model_validate({**raw, "identity_en": {**raw["identity_en"], **(tags or {})}})


def waiting_after_save(before: VisualProfile, after: VisualProfile) -> list[str]:
    return fields_to_translate(after, record_after_save(None, before, after))


def test_a_written_look_without_any_tag_waits_whole_except_what_it_locks() -> None:
    look = VisualProfile.model_validate(
        {"hair": "Capelli rossi.", "outfits": [{"key": "gala", "label": "Gala"}], "locked_fields": ["eyes", "clothing"]}
    )
    unlocked = [field for field in LOOK_FIELDS if field not in {"eyes", "clothing"}]
    assert fields_to_translate(look, None) == [*unlocked, "outfits.gala", "extra"]
    assert fields_to_translate(VisualProfile(), None) == []
    assert fields_to_translate(VisualProfile(hair="Capelli rossi.", locked_fields=["hair"]), None) == []


def test_a_card_with_tags_and_no_record_keeps_them_and_its_texts_without_any_wait_once() -> None:
    assert fields_to_translate(TAGGED, None) == []
    marked = edited(TAGGED, distinctive_marks="Un neo sul collo.")
    fields = fields_to_translate(marked, None)
    assert fields == ["distinctive_marks", "extra"]
    record = record_after_translation(None, marked, marked, fields)
    assert fields_to_translate(marked, record) == [], "the model found no tag for the text, so it is not asked again"


def test_a_save_that_changes_a_text_makes_only_that_field_wait() -> None:
    assert waiting_after_save(TAGGED, edited(TAGGED, hair="Capelli neri.")) == ["hair", "extra"]
    assert waiting_after_save(TAGGED, edited(TAGGED, persistent_negative_en="hat")) == []


def test_tags_chosen_by_hand_are_not_translated_over() -> None:
    chosen = edited(TAGGED, hair="Capelli neri.", tags={"hair_color": "black hair"})
    assert waiting_after_save(TAGGED, chosen) == []
    emptied = edited(TAGGED, tags={"hair_color": None})
    assert waiting_after_save(TAGGED, emptied) == [], "the text did not change, so the empty slot is a choice"


def test_a_new_text_with_its_tags_emptied_waits() -> None:
    dropped = edited(TAGGED, hair="Capelli neri.", tags={"hair_color": None})
    assert waiting_after_save(TAGGED, dropped) == ["hair", "extra"]


def test_a_look_saved_with_no_tag_at_all_waits_for_all_of_them() -> None:
    assert waiting_after_save(TAGGED, without_tags(TAGGED)) == [*LOOK_FIELDS, "extra"]


def test_an_emptied_text_waits_to_lose_its_tags_and_leaves_the_free_tags_alone() -> None:
    assert waiting_after_save(TAGGED, edited(TAGGED, hair="")) == ["hair"]


def test_a_locked_text_waits_only_once_it_is_unlocked() -> None:
    locked = edited(TAGGED, hair="Capelli neri.", locked_fields=["hair"])
    record = record_after_save(None, TAGGED, locked)
    assert fields_to_translate(locked, record) == []
    unlocked = edited(locked, locked_fields=[])
    assert fields_to_translate(unlocked, record_after_save(record, locked, unlocked)) == ["hair", "extra"]


def test_a_new_outfit_waits_and_a_new_label_of_a_described_one_does_not() -> None:
    gala = {"key": "gala", "label": "Gala", "description": "Abito blu.", "tags_en": ["blue dress"]}
    before = edited(TAGGED, outfits=[gala])
    after = edited(TAGGED, outfits=[{**gala, "label": "Serata"}, {"key": "mare", "label": "Costume da bagno"}])
    assert waiting_after_save(before, after) == ["outfits.mare", "extra"]


def test_a_translated_look_does_not_wait_again_even_when_it_got_no_tag() -> None:
    look = VisualProfile(hair="Capelli indescrivibili.")
    fields = fields_to_translate(look, None)
    assert fields_to_translate(look, record_after_translation(None, look, look, fields)) == []


def test_the_free_tags_are_rewritten_only_while_a_translation_wrote_them() -> None:
    fields = ["hair", "extra"]
    asked = edited(TAGGED, hair="Capelli neri, una ciocca bianca.")
    source = edited(without_tags(asked), tags={"hair_color": "black hair", "extra": ["white streak"]})
    translated = copy_tags(source, asked, fields)
    assert translated.identity_en.eye_color == "green eyes"
    record = record_after_translation(record_after_save(None, TAGGED, asked), asked, translated, fields)
    assert fields_to_translate(translated, record) == []

    eyes = edited(translated, eyes="Occhi grigi.")
    assert fields_to_translate(eyes, record_after_save(record, translated, eyes)) == ["eyes", "extra"]
    mine = edited(eyes, tags={"extra": ["mole on neck"]})
    assert fields_to_translate(mine, record_after_save(record, translated, mine)) == ["eyes"]


BLACK_HAIR = edited(TAGGED, hair="Capelli neri.")
TRANSLATED = edited(BLACK_HAIR, tags={"hair_color": "black hair"})


@pytest.mark.parametrize(
    ("history", "waiting"),
    [
        pytest.param([PastLook(TAGGED), PastLook(BLACK_HAIR)], ["hair", "extra"], id="the new text still waited"),
        pytest.param([PastLook(TAGGED), PastLook(BLACK_HAIR), PastLook(TRANSLATED, translated=True)], [], id="tagged"),
        pytest.param([PastLook(TAGGED), PastLook(TRANSLATED)], [], id="tags chosen with the text"),
        pytest.param(
            [
                PastLook(TAGGED),
                PastLook(BLACK_HAIR),
                PastLook(TRANSLATED, translated=True),
                PastLook(BLACK_HAIR, restored=True),
            ],
            ["hair", "extra"],
            id="a restore of a version that waited",
        ),
        pytest.param(
            [PastLook(BLACK_HAIR), PastLook(TAGGED), PastLook(BLACK_HAIR, restored=True)],
            [],
            id="a restore of one that did not",
        ),
    ],
)
def test_the_record_of_a_version_is_followed_through_the_history(history: list[PastLook], waiting: list[str]) -> None:
    last = len(history) - 1
    assert fields_to_translate(history[last].visual, record_of_version(history, last)) == waiting


def test_the_first_version_of_a_draft_waited_for_the_texts_rewritten_before_the_save() -> None:
    saved = edited(BLACK_HAIR, eyes="", tags={"extra": ["red streak"]})
    tagged = edited(saved, tags={"hair_color": "black hair", "eye_color": None, "extra": []})
    history = [PastLook(saved), PastLook(tagged, translated=True)]
    assert fields_to_translate(saved, record_of_version(history, 0)) == ["hair", "eyes", "extra"]


def test_a_restore_brings_back_the_tags_with_the_text_they_were_made_for() -> None:
    history = [PastLook(TAGGED), PastLook(BLACK_HAIR), PastLook(TRANSLATED, translated=True)]
    record = record_of_version(history, 2)
    for position, waiting in ((0, []), (1, ["hair", "extra"]), (2, [])):
        look = history[position].visual
        restored = record_after_replacement(record, TRANSLATED, look, record_of_version(history, position))
        assert fields_to_translate(look, restored) == waiting


# The assisted draft changed the hair of TAGGED and gave it new tags.
DRAFTED = DraftedLook(TRANSLATED, record_of_present_tags(TRANSLATED))
GREY_HAIR = edited(TRANSLATED, hair="Capelli grigi.")


@pytest.mark.parametrize(
    ("saved", "waiting"),
    [
        pytest.param(TRANSLATED, [], id="the draft as it came"),
        pytest.param(GREY_HAIR, ["hair", "extra"], id="a text rewritten after the draft"),
        pytest.param(edited(GREY_HAIR, tags={"hair_color": "grey hair"}), [], id="rewritten with tags of its own"),
        pytest.param(TAGGED, [], id="put back as it was stored"),
    ],
)
def test_a_draft_over_a_stored_look_does_not_choose_its_tags_for_a_text_rewritten_since(
    saved: VisualProfile, waiting: list[str]
) -> None:
    record = record_after_replacement(None, TAGGED, saved, record_of_edited_draft(DRAFTED, saved))
    assert fields_to_translate(saved, record) == waiting


def test_a_draft_does_not_settle_a_stored_text_that_still_waits() -> None:
    stored = record_after_save(None, TAGGED, BLACK_HAIR)
    drafted = DraftedLook(BLACK_HAIR, record_of_present_tags(BLACK_HAIR))
    saved = edited(BLACK_HAIR, tags={"eye_color": "grey eyes"})
    record = record_after_replacement(stored, BLACK_HAIR, saved, record_of_edited_draft(drafted, saved))
    assert fields_to_translate(saved, record) == ["hair", "extra"]


def test_a_version_saved_from_a_draft_waited_for_the_text_rewritten_before_the_save() -> None:
    tagged = edited(GREY_HAIR, tags={"hair_color": "grey hair"})
    history = [PastLook(TAGGED), PastLook(GREY_HAIR), PastLook(tagged, translated=True)]
    assert fields_to_translate(GREY_HAIR, record_of_version(history, 1)) == ["hair", "extra"]
    assert fields_to_translate(tagged, record_of_version(history, 2)) == []


@pytest.mark.parametrize(
    ("sent_color", "stored_color"),
    [(None, "red hair"), ("blonde hair", "blonde hair")],
)
def test_a_save_from_an_older_version_keeps_newer_tags_unless_the_user_chose_others(
    sent_color: str | None, stored_color: str
) -> None:
    base = VisualProfile(hair="Capelli rossi.")
    current = edited(base, tags={"hair_color": "red hair"}, usual_outfit_en=["white shirt"])
    sent = edited(base, eyes="Occhi verdi.", tags={"hair_color": sent_color})
    merged = keep_newer_tags(base, current, sent)
    assert (merged.eyes, merged.identity_en.hair_color, merged.usual_outfit_en) == (
        "Occhi verdi.",
        stored_color,
        ["white shirt"],
    )


def test_a_retry_over_an_unsaved_card_fills_only_the_texts_without_tags() -> None:
    look = edited(TAGGED, face="Lentiggini.")
    assert fields_to_translate(look, record_of_present_tags(look)) == ["face", "extra"]


def test_a_card_takes_the_tags_its_portrait_wrote_and_keeps_those_the_user_chose_since() -> None:
    form = VisualProfile.model_validate({"hair": "Capelli rossi corti.", "eyes": "Occhi verdi."})
    fields = fields_to_translate(form, None)
    record = record_after_translation(None, form, TAGGED, fields)
    drawn = DraftedLook(TAGGED, record, before=form)

    assert with_drafted_tags(drawn, form) == TAGGED
    chosen = with_drafted_tags(drawn, edited(form, tags={"eye_color": "blue eyes"}, hair="Capelli neri."))
    assert (chosen.hair, chosen.identity_en.hair_color) == ("Capelli neri.", "red hair")
    assert chosen.identity_en.eye_color == "blue eyes"
    assert fields_to_translate(chosen, record_of_edited_draft(drawn, chosen)) == ["hair", "extra"]


def test_the_card_of_a_draft_already_holds_its_tags() -> None:
    drafted = DraftedLook(TAGGED, record_of_present_tags(TAGGED))
    cleared = without_tags(TAGGED)
    assert with_drafted_tags(drafted, cleared) == cleared, "the user took them away"
