"""T-MEM-27, the pure rules of a proposal for the card (lyrveil.services.proposal_rules; ADR 0081): the field, the value
and the photo tag suggested for a memory, and the change of one field of the card."""

from typing import Any

import pytest

from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_diff import diff_cards
from lyrveil.domain.card_locks import PROTECTED_SLOTS
from lyrveil.domain.errors import ConflictError, ValidationFailedError
from lyrveil.images.tags import load_vocabulary
from lyrveil.services.card_rules import validate_card
from lyrveil.services.proposal_rules import (
    MAX_SLOT_TAGS,
    PROPOSAL_FIELDS,
    Suggestion,
    change_field,
    current_text,
    is_locked,
    suggest,
)

VOCABULARY = load_vocabulary()
LOOK = "character.appearance"


def suggested(subject: str | None, value: str | None, content: str, language: str = "it") -> Suggestion:
    return suggest(subject, value, content, language, VOCABULARY)


@pytest.mark.parametrize(
    ("subject", "value", "content", "field", "text"),
    [
        ("character.name", "Viola", "Tessa si chiama Viola.", "identity.first_name", "Viola"),
        ("character.name", None, "Tessa cambia nome.", "identity.first_name", ""),
        ("character.last_name", "Moravi", "Il cognome è Moravi.", "identity.last_name", "Moravi"),
        ("character.job", "cartografo", "Dario fa il cartografo da 20 anni.", "identity.occupation", "cartografo"),
        ("character.city", None, "Dario vive a Lecce.", "identity.setting", "Dario vive a Lecce."),
        ("character.personality", "allegra", "Tessa è più allegra.", "traits", "Tessa è più allegra."),
        ("character.trait", "robusta", "Tessa è robusta.", "traits", "Tessa è robusta."),
    ],
)
def test_the_subject_names_the_field(subject: str, value: str | None, content: str, field: str, text: str) -> None:
    assert suggested(subject, value, content) == Suggestion(field, text)


@pytest.mark.parametrize(
    ("subject", "value", "content", "language", "age"),
    [
        ("character.age", "40", "Dario dice di avere 40 anni.", "it", "40"),
        ("character.age", "trentacinque", "Dario ha trentacinque anni.", "it", "35"),
        ("character.age", "trent'anni", "Tessa ha trent'anni.", "it", "30"),
        ("character.eta", None, "Tessa ha vent\N{RIGHT SINGLE QUOTATION MARK}anni.", "it", "20"),
        (None, "40 anni", "Dario cambia età.", "it", "40"),
        (None, None, "Tessa ha trent'anni.", "it", "30"),
        (None, None, "Dario is 40 years old.", "en", "40"),
        # An age the text does not state clearly, or that a card never has, is left to the user.
        ("character.age", None, "Tessa ha trent'anni, non ventitré.", "it", ""),
        ("character.age", "16", "Dario ha 16 anni.", "it", ""),
        ("character.age", "thirty", "Dario is thirty.", "en", ""),
    ],
)
def test_an_age_is_read_in_digits_and_in_italian_words(
    subject: str | None, value: str | None, content: str, language: str, age: str
) -> None:
    assert suggested(subject, value, content, language) == Suggestion("identity.age", age)


@pytest.mark.parametrize(
    ("subject", "value", "content", "field", "tag"),
    [
        (LOOK, "barba", "Bruno porta la barba.", "visual.face", "beard"),
        (LOOK, "Occhiali", "Dario porta gli occhiali.", "visual.accessories", "glasses"),
        (LOOK, "tatuaggio", "Dario ha un tatuaggio.", "visual.distinctive_marks", "tattoo"),
        (LOOK, "capelli rossi", "Tessa ha i capelli rossi.", "visual.hair", "red hair"),
        ("character.hair_color", "viola", "Tessa ha i capelli viola.", "visual.hair", "purple hair"),
        ("character.capelli", "rossi", "Tessa ha i capelli rossi.", "visual.hair", "red hair"),
    ],
)
def test_a_value_the_vocabulary_knows_names_the_visual_field_and_its_photo_tag(
    subject: str, value: str, content: str, field: str, tag: str
) -> None:
    assert suggested(subject, value, content) == Suggestion(field, value, tag)


def test_a_single_word_is_a_hair_color_only_when_the_subject_is_the_hair() -> None:
    """A character that the user wants to call Viola must not get purple hair."""
    assert suggested(None, "Viola", "Tessa si chiama Viola.") == Suggestion(None, "Viola")
    assert suggested(LOOK, "rossi", "Tessa ha i capelli rossi.") == Suggestion(None, "rossi")


@pytest.mark.parametrize(
    "content",
    [
        "Bruno non porta più la barba.",
        "Bruno è senza barba.",
        "Bruno has no beard.",
        "Bruno si è rasato la barba.",
        "Bruno si è tolto la barba.",
        "Bruno shaved his beard.",
    ],
)
def test_what_the_character_no_longer_has_never_becomes_a_photo_tag(content: str) -> None:
    assert suggested(LOOK, "barba", content) == Suggestion("visual.face", content)


@pytest.mark.parametrize(
    ("value", "content", "field", "tag"),
    [
        ("capelli corti", "Tessa si è tagliata i capelli corti.", "visual.hair", "short hair"),
        ("rasato ai lati", "Bruno ha i capelli rasati ai lati.", "visual.hair", "undercut"),
        ("magro", "Dario ha perso peso e ora è magro.", "visual.body", "slim"),
        ("barba", "Bruno si è lasciato crescere la barba.", "visual.face", "beard"),
    ],
)
def test_a_cut_of_the_hair_or_a_lost_weight_keeps_the_photo_tag(value: str, content: str, field: str, tag: str) -> None:
    assert suggested(LOOK, value, content) == Suggestion(field, value, tag)


def test_a_subject_about_the_looks_names_the_field_without_a_tag() -> None:
    content = "Bruno porta la barba lunga e curata."
    assert suggested("character.beard", "lunga e curata", content) == Suggestion("visual.face", content)


@pytest.mark.parametrize(
    ("subject", "value", "content"),
    [
        (None, None, "Dario è un pirata."),
        ("character", None, "Dario è un pirata."),
        ("character.weight", "60", "Dario pesa 60 chili."),
        (None, None, "Dario ha lavorato 20 anni a Parigi."),
    ],
)
def test_a_text_no_rule_recognizes_gets_no_field(subject: str | None, value: str | None, content: str) -> None:
    assert suggested(subject, value, content) == Suggestion(None, value or content)


def test_every_suggestion_can_be_applied() -> None:
    """Each tag of the card's categories, but the style, leads to a field that takes that tag."""
    taken = {slot for name, slots in PROTECTED_SLOTS.items() if f"visual.{name}" in PROPOSAL_FIELDS for slot in slots}
    for entry in VOCABULARY.entries:
        if entry.category in taken:
            found = suggested("character.hair", entry.tag, "x")
            assert found.field is not None
            assert found.photo_tag == entry.tag
            change_field(CARD, found.field, found.value, found.photo_tag, current_text(CARD, found.field), VOCABULARY)


def card(**visual: Any) -> CharacterCard:
    return validate_card(
        {
            "identity": {"first_name": "Tessa", "age": 23, "biography": "Prepara pozioni."},
            "traits": [
                {"category": "fear", "description": "Le tempeste.", "locked": True},
                {"category": "main_trait", "description": "Allegra."},
            ],
            "visual": {"face": "Viso rotondo.", "identity_en": {"hair_color": "black hair"}, **visual},
        }
    )


CARD = card()


def applied(
    before: CharacterCard, field: str, value: str, tag: str | None = None, current: str | None = None
) -> dict[str, Any]:
    """Applies the proposal as the page would and returns what changed, by path."""
    seen = current_text(before, field) if current is None else current
    after = validate_card(change_field(before, field, value, tag, seen, VOCABULARY))
    return {change.field: change.after for change in diff_cards(before, after)}


def test_only_the_chosen_field_changes() -> None:
    assert applied(CARD, "identity.first_name", " Viola ") == {"identity.first_name": "Viola"}
    assert applied(CARD, "identity.age", "30") == {"identity.age": 30}
    assert applied(CARD, "visual.face", "Viso rotondo. Con la barba.") == {"visual.face": "Viso rotondo. Con la barba."}
    assert applied(CARD, "identity.age", "23") == {}
    assert card() == CARD, "the card given is never changed"


def test_a_new_trait_goes_last_unlocked_and_is_not_repeated() -> None:
    [traits] = applied(CARD, "traits", "Più prudente.").values()
    assert [(trait["description"], trait["locked"]) for trait in traits] == [
        ("Le tempeste.", True),
        ("Allegra.", False),
        ("Più prudente.", False),
    ]
    assert applied(CARD, "traits", "Allegra.") == {}


def test_a_photo_tag_replaces_a_single_slot_and_joins_a_list() -> None:
    red = applied(CARD, "visual.hair", "Capelli rossi.", "red hair")
    assert red == {"visual.hair": "Capelli rossi.", "visual.identity_en.hair_color": "red hair"}
    bearded = card(identity_en={"face": ["freckles"]})
    assert applied(bearded, "visual.face", "Barba.", "beard")["visual.identity_en.face"] == ["freckles", "beard"]
    assert "visual.identity_en.face" not in applied(bearded, "visual.face", "Lentiggini.", "freckles")


@pytest.mark.parametrize(
    ("field", "value", "tag"),
    [
        ("identity.biography", "Una nuova vita.", None),
        ("visual.art_style", "Acquerello.", None),
        ("visual.locked_fields", "hair", None),
        ("", "x", None),
        ("identity.first_name", "  ", None),
        ("identity.first_name", "Viola", "purple hair"),
        ("visual.eyes", "Barba.", "beard"),
        ("visual.face", "Barba.", "barba"),
        ("traits", "Allegra.", "beard"),
    ],
)
def test_a_field_a_value_or_a_tag_out_of_the_rules_is_refused(field: str, value: str, tag: str | None) -> None:
    seen = current_text(CARD, field) if field in PROPOSAL_FIELDS else None
    with pytest.raises(ValidationFailedError):
        change_field(CARD, field, value, tag, seen, VOCABULARY)


def test_a_full_list_of_tags_refuses_one_more() -> None:
    full = card(identity_en={"face": ["freckles", "dimples", "round face", "full lips"]})
    assert len(full.visual.identity_en.face) == MAX_SLOT_TAGS
    with pytest.raises(ValidationFailedError):
        applied(full, "visual.face", "Barba.", "beard")
    assert applied(full, "visual.face", "Barba.") == {"visual.face": "Barba."}


def test_a_locked_field_and_a_card_that_changed_are_refused() -> None:
    locked = card(locked_fields=["face"])
    assert is_locked(locked, "visual.face")
    assert not is_locked(locked, "visual.hair")
    assert not is_locked(locked, "traits")
    with pytest.raises(ConflictError):
        applied(locked, "visual.face", "Barba.")
    with pytest.raises(ConflictError):
        applied(CARD, "visual.face", "Viso ovale. Con la barba.", current="Viso ovale.")


def test_every_field_of_the_list_exists_in_the_card() -> None:
    texts = {field: current_text(CARD, field) for field in PROPOSAL_FIELDS}
    assert (texts["identity.age"], texts["identity.last_name"], texts["traits"]) == ("23", "", None)
    assert texts["visual.face"] == "Viso rotondo."
    assert all(field == "traits" or isinstance(text, str) for field, text in texts.items())
