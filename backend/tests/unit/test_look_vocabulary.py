"""T-CHR-24, the list of the tags that a picture may propose (ADR 0116): each has its own place in the outputs of the
model, each slot tag is one that the card accepts, each garment is one that a picture draws, in every colour that it can
take, and nothing in the list undresses anybody or makes somebody look younger.

The names and the places come from `selected_tags.csv` of the model, which is not in the repository: the file names its
revision and its hash."""

import copy
import json
import re
from collections.abc import Callable
from typing import Any

import pytest

from lyrveil.consistency.content_guard import find_violation
from lyrveil.consistency.likeness import names_a_person
from lyrveil.domain.card import VisualProfile
from lyrveil.images.look import (
    BODY_GROUPS,
    FIELDS,
    LOOK_VOCABULARY_PATH,
    OUTFIT_SLOT,
    LookVocabularyError,
    entry_words,
    load_look_vocabulary,
    parse_look_vocabulary,
)
from lyrveil.images.safeguards import holds, is_swimwear, is_underwear, names_clothes, undrawable
from lyrveil.images.sanitizer import sanitize_tag
from lyrveil.images.tags import load_vocabulary
from lyrveil.policy.forbidden import PICTURE_MINOR_TAGS, YOUTH_TERMS
from lyrveil.services.card_rules import MAX_FREE_TAG_WORDS, validate_tags

DOCUMENT: dict[str, Any] = json.loads(LOOK_VOCABULARY_PATH.read_text(encoding="utf-8"))
VOCABULARY = load_look_vocabulary()
SECTIONS = ("ratings", "refused", "people", "hiding", "rivals", "look", "garments", "coloured")
# The list of the model has the four ratings, then the general tags, then the names of drawn characters from this place.
FIRST_CHARACTER = 8110
# Taken from the list of the model, from its start to its end: a file that slipped by one place fails here.
KNOWN_PLACES = {
    "general": 0,
    "explicit": 3,
    "1girl": 4,
    "solo": 5,
    "long_hair": 6,
    "shirt": 15,
    "brown_hair": 20,
    "school_uniform": 53,
    "multicolored_hair": 77,
    "glasses": 126,
    "pink_eyes": 162,
    "loli": 273,
    "child": 690,
    "randoseru": 1709,
    "scar_on_cheek": 1791,
    "undercut": 1667,
    "birthmark": 4527,
    "mesugaki": 7110,
    "dress_shoes": 8104,
}
# Words of the model's list that no entry may be read from: clothes that show a body, that dress an adult as a child or
# as an animal, and the body itself.
NEVER_READ = re.compile(
    r"\b(?:school|sailor|serafuku|gym|kindergarten|lolita|maid|bunny|bunnysuit|ears|tail|collar|leash|petite|chibi|"
    r"bikini|swimsuit|leotard|bodysuit|latex|panties|underwear|bra|lingerie|garter|thighhighs|kneehighs|fishnet|corset|"
    r"micro|mini|miniskirt|crop|cropped|tube|off-shoulder|backless|strapless|see-through|torn|open|lift|wet|tight|"
    r"impossible|naked|nude|breasts?|ass|thighs|navel)\b"
)


def all_outfit_tags() -> list[str]:
    """Every tag that the usual outfit can get from a picture: each garment, plain and in each colour of its kind."""
    tags = []
    for entry in VOCABULARY.entries:
        if entry.form is not None:
            colours = [item.colour for item in VOCABULARY.coloured if item.family == entry.family]
            tags += [entry_words(entry, colour)[0] for colour in (None, *colours)]
    return list(dict.fromkeys(tags))


def test_each_entry_has_one_place_in_the_outputs_of_the_model() -> None:
    assert VOCABULARY.outputs == 10861
    places = {item["name"]: item["index"] for section in SECTIONS for item in DOCUMENT[section]}
    assert len(places) == sum(len(DOCUMENT[section]) for section in SECTIONS) == len(set(places.values()))
    for section in SECTIONS:
        order = [item["index"] for item in DOCUMENT[section]]
        assert order == sorted(order), section
    assert {name: places[name] for name in KNOWN_PLACES} == KNOWN_PLACES
    assert [item["index"] for item in DOCUMENT["ratings"]] == [0, 1, 2, 3]


def test_no_name_of_a_drawn_character_is_read() -> None:
    assert max(item["index"] for section in SECTIONS for item in DOCUMENT[section]) < FIRST_CHARACTER


def test_every_slot_tag_is_one_of_the_vocabulary_of_the_card() -> None:
    card = load_vocabulary()
    for slot, groups in VOCABULARY.groups.items():
        if slot != OUTFIT_SLOT:
            proposed = {entry.tag for entry in VOCABULARY.entries if entry.group in groups}
            assert proposed <= card.tags(slot), slot
    face = {entry.tag for entry in VOCABULARY.entries if entry.group in VOCABULARY.groups["face"]}
    assert face == {"freckles", "beard", "stubble", "goatee", "mustache"}
    # The body, the shape of the face, the expression and the style of the picture have no slot here.
    assert {slot for slots in FIELDS.values() for slot in slots} == set(VOCABULARY.groups)


def test_every_garment_is_one_that_a_card_and_a_picture_accept() -> None:
    tags = all_outfit_tags()
    assert {"white shirt", "white t-shirt", "jeans", "black leather jacket"} <= set(tags)
    for tag in tags:
        assert sanitize_tag(tag) == tag
        assert len(tag.split()) <= MAX_FREE_TAG_WORDS, tag
        assert undrawable([tag]) == set(), tag
        assert not is_underwear(tag), tag
        assert not is_swimwear(tag), tag
        assert not names_a_person(tag), tag
    for start in range(0, len(tags), 12):
        outfit = tags[start : start + 12]
        assert validate_tags(VisualProfile(usual_outfit_en=outfit)).usual_outfit_en == outfit


def test_nothing_in_the_list_makes_somebody_look_younger_or_undressed() -> None:
    names = [entry.name for entry in VOCABULARY.entries] + [item.name for item in VOCABULARY.coloured]
    assert [name for name in names if NEVER_READ.search(name.replace("_", " "))] == []
    for entry in VOCABULARY.entries:
        for text in (*entry_words(entry), entry.name.replace("_", " ")):
            assert not holds(text, YOUTH_TERMS), text
            assert find_violation(text) is None, text
            assert undrawable([text]) == set(), text


def test_the_words_of_the_list_are_ready_for_a_sentence() -> None:
    for entry in VOCABULARY.entries:
        for words in (entry.it, entry.en):
            assert words == words.strip() != "", entry.name
            assert not set(words) & set(".,;:_\u2019"), entry.name
        assert entry.it[0].islower(), entry.name
    capitals = {entry.name for entry in VOCABULARY.entries if entry.en[0].isupper()}
    assert capitals == {"t-shirt", "hawaiian_shirt", "japanese_armor"}


def test_a_garment_has_english_words_of_its_own_only_where_the_tag_reads_wrong() -> None:
    for item in DOCUMENT["garments"]:
        assert item.get("en") != item["name"].replace("_", " "), item["name"]
    assert {entry.tag for entry in VOCABULARY.entries if entry.form is not None} == {
        item["name"].replace("_", " ") for item in DOCUMENT["garments"]
    }


def test_no_word_of_an_italian_name_leaves_the_place_of_the_colour_open() -> None:
    """The colour follows the first word of a name before a part of the garment, and the whole name otherwise."""
    before = {"a", "col", "con", "della", "senza"}
    after = {"da", "di"}
    red = next(item.colour for item in VOCABULARY.coloured if item.colour.name == "red")
    for entry in VOCABULARY.entries:
        if entry.form is None:
            continue
        name = entry.it.split()
        links = [word for word in name if word in before | after]
        assert len(links) <= 1, entry.name
        assert not set(name) & {"al", "coi", "dei", "del", "delle", "e", "in", "su"}, entry.name
        place = name.index(links[0]) if set(links) & before else len(name)
        expected = [*name[:place], red.forms[entry.form], *name[place:]]
        assert entry_words(entry, red)[2].split() == expected, entry.name


def test_a_rival_is_a_colour_that_the_card_has_no_word_for() -> None:
    assert {rival.group for rival in VOCABULARY.rivals} == {"hair_color", "eye_color", "skin"}
    assert {"pink_eyes", "white_eyes", "heterochromia"} <= {rival.name for rival in VOCABULARY.rivals}
    assert {"two-tone_hair", "gradient_hair", "streaked_hair"} <= {rival.name for rival in VOCABULARY.rivals}
    card = load_vocabulary()
    for rival in VOCABULARY.rivals:
        assert rival.name.replace("_", " ") not in card.tags(rival.group), rival.name


def test_a_colour_belongs_to_the_garment_of_its_tag() -> None:
    for item in VOCABULARY.coloured:
        kind = "footwear" if item.family == "shoes" else item.family.replace("_", " ")
        words = item.name.replace("_", " ")
        assert words.endswith(f"{item.colour.name} {kind}"), item.name


def test_pupil_clothes_and_missing_clothes_keep_the_outfit_out() -> None:
    hidden = {mark.name for mark in VOCABULARY.hiding if OUTFIT_SLOT in mark.hides}
    assert {"school_uniform", "serafuku", "gakuran", "gym_uniform", "sailor_collar", "school_swimsuit"} <= hidden
    assert {"swimsuit", "bikini", "leotard", "underwear_only", "nude", "topless", "bottomless", "no_pants"} <= hidden


def test_the_file_only_holds_the_places_of_the_signs_of_a_child() -> None:
    assert sorted(item["name"] for item in DOCUMENT["refused"]) == sorted(PICTURE_MINOR_TAGS)
    assert all(set(item) == {"index", "name"} for item in DOCUMENT["refused"])


@pytest.mark.parametrize("sign", PICTURE_MINOR_TAGS)
def test_a_file_that_lost_a_sign_of_a_child_does_not_load(sign: str) -> None:
    document = copy.deepcopy(DOCUMENT)
    document["refused"] = [item for item in document["refused"] if item["name"] != sign]
    with pytest.raises(LookVocabularyError, match="content policy"):
        parse_look_vocabulary(document)


def test_the_body_groups_hold_garments_that_cover() -> None:
    assert set(VOCABULARY.groups[OUTFIT_SLOT]) >= BODY_GROUPS
    for group in BODY_GROUPS:
        plain = [entry for entry in VOCABULARY.by_group[group] if entry.name == entry.family]
        assert any(names_clothes([entry.tag]) for entry in plain), group


def _change(section: str, position: int, **fields: object) -> Callable[[dict[str, Any]], None]:
    def change(document: dict[str, Any]) -> None:
        document[section][position].update(fields)

    return change


@pytest.mark.parametrize(
    "change",
    [
        lambda document: document.update(version=2),
        lambda document: document.pop("look"),
        lambda document: document["model"].pop("outputs"),
        lambda document: document["ratings"].pop(),
        lambda document: document["ratings"].clear(),
        lambda document: document["refused"].clear(),
        lambda document: document["refused"].append({"index": 10860, "name": "petite"}),
        lambda document: document.pop("rivals"),
        lambda document: document["plurals"].pop("scars"),
        lambda document: document["plurals"]["moles"].pop("en"),
        lambda document: document["groups"].pop("skin"),
        lambda document: document["groups"].update(body=["bodies"]),
        lambda document: document["groups"]["skin"].append("eye_color"),
        lambda document: document["groups"]["face"].append("lips"),
        lambda document: document["look"].append(document["look"][0]),
        _change("look", 0, index=10861),
        _change("look", 0, index=True),
        _change("look", 0, index=690),
        _change("look", 0, group="bodies"),
        _change("look", 0, hides=["nothing"]),
        _change("garments", 0, form="neuter"),
        _change("garments", 0, kind_of="toga"),
        _change("garments", 0, kind_of="skirt"),
        _change("garments", 0, kind_of=DOCUMENT["garments"][0]["name"]),
        _change("garments", 0, covers=["glasses"]),
        _change("look", 0, hides=["shirt"]),
        _change("refused", 0, name="petite"),
        _change("ratings", 3, name="general"),
        _change("rivals", 0, group="bodies"),
        _change("coloured", 0, colour="ultraviolet"),
        _change("coloured", 0, garment="toga"),
        _change("hiding", 0, hides=[]),
        _change("people", 0, says="maybe"),
    ],
)
def test_a_file_that_breaks_a_rule_is_refused(change: Callable[[dict[str, Any]], object]) -> None:
    document = copy.deepcopy(DOCUMENT)
    change(document)
    with pytest.raises(LookVocabularyError):
        parse_look_vocabulary(document)
