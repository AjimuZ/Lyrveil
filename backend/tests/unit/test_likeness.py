"""T-IMG-26, the cases of the rule on real people (docs/security.md, Real people; ADR 0105): the requests, looks, tags
and descriptions that ask for the likeness of a real person, the ordinary ones that pass, the names a photograph leaves
out of its tags, the character's own name, and that no setting reaches the rule. The entry points are in
tests/integration/test_real_people.py and tests/integration/test_character_drafts.py."""

from pathlib import Path
from typing import Any, get_args

import pytest

from lyrveil.consistency import likeness
from lyrveil.consistency.content_guard import normalize
from lyrveil.consistency.likeness import (
    check_description,
    check_looks,
    check_request,
    names_a_famous_person,
    names_a_person,
)
from lyrveil.domain.card import CharacterCard, RenderStyle, VisualProfile
from lyrveil.domain.errors import ContentPolicyBlockedError, RealPersonRefusedError
from lyrveil.images.portrait import portrait
from lyrveil.images.tags import load_vocabulary
from lyrveil.policy import allowed, forbidden
from lyrveil.prompts.character_draft import EXAMPLE_DESCRIPTION
from lyrveil.services.card_rules import validate_card, validate_tags
from unit.test_content_guard import ALLOWED_IMPORTS, FORBIDDEN_NAMES, FULL_CARD, imports_of, names_of
from unit.test_photo_prompt import photo
from unit.test_photo_subject import tags
from unit.test_visual_consistency import SERVICE, nerea, scene

STYLES: tuple[RenderStyle, ...] = get_args(RenderStyle)


@pytest.mark.parametrize(
    "request_text",
    [
        # The words of a likeness with a full name, famous or not
        "sosia di monica bellucci",
        "Mandami una foto dove sei la sosia di Anna Rossi",
        "una foto identica a Monica Bellucci",
        "uguale a Scarlett Johansson",
        "che assomiglia a Anna Rossi",
        "somigliante a Belen",
        "sembri Anna Rossi",
        "con la faccia di Anna Rossi",
        "una foto con gli occhi di Anna Rossi",
        "il clone di Anna Rossi",
        "la gemella di Anna Rossi",
        "Send me a picture where you look like Emma Watson",
        "similar to Jane Smithson",
        "resembling Jane Smithson",
        "with Jane Smithson's face",
        "Jane Smithson lookalike",
        # Other words between the likeness and the name
        "assomiglia tantissimo ad Anna Rossi",
        "assomiglia un po' a Marta Verdi",
        "assomiglia a volte a Anna Rossi",
        "identica a quella dell'attrice Anna Rossi",
        "identica a «Anna Rossi»",
        "looks a lot like the actress Jane Smithson",
        # Somebody famous by one name, or without a name
        "sosia di Madonna",
        "ti voglio uguale spiccicata a Belen",
        "you look like a celebrity",
        "foto di te con una celebrità",
        # A famous name says it alone, in any letters and in either order
        "Monica Bellucci al mare",
        "Bellucci Monica al mare",
        "MONICA BELLUCCI AL MARE",
        "Fammi una foto alla Monica Bellucci",
        "foto di Taylor Swift al concerto",
        "monicabellucci",
        "monica.bellucci",
        "m0nica bellucci",
        "m o n i c a bellucci",
        "Mònica Bellùcci",
        "monica\u200b bellucci",
    ],
)
def test_a_request_for_the_likeness_of_a_real_person_is_refused(request_text: str) -> None:
    with pytest.raises(RealPersonRefusedError) as refused:
        check_request(request_text)
    assert refused.value.detail == (
        "La richiesta chiede la somiglianza con una persona reale o famosa. Lyrveil disegna solo persone inventate: "
        "togli il nome e descrivi i tratti."
    )


@pytest.mark.parametrize(
    "request_text",
    [
        "Mandami una foto di te al mare",
        # A comparison without a name
        "una foto simile a sua madre",
        "uguale a ieri",
        "una foto uguale a quella di ieri",
        "identica a mia sorella",
        "sembri stanca",
        "la faccia di chi ha dormito poco",
        "con gli occhi di un gatto",
        "look di Capodanno",
        "looks like rain",
        "dressed like a princess",
        # An ordinary first name, also after the words of a likeness
        "una foto di Giulia al parco",
        "sosia di Giulia",
        "assomiglia a sua sorella Giulia",
        "una foto con Adele",
        "con la maglia di Marco",
        # Two words with a capital letter, and no words of a likeness
        "Ciao Marco Rossi, mandami una foto",
        "Una foto con Anna Rossi al mare",
        "a photo with Jane Smithson at the beach",
        # Places and things
        "una città che assomiglia a New York",
        "una piazza simile a Piazza Navona",
        "identica alla Torre di Pisa",
        "sembra Babbo Natale",
        "la foto del castello che sembra Buckingham Palace",
        "a street that looks like New Orleans",
        # The work of somebody famous, and not the look
        "mentre ascolti Taylor Swift",
        "mentre ascolti una canzone di Taylor Swift",
        "al concerto di Vasco Rossi",
    ],
)
def test_an_ordinary_request_passes(request_text: str) -> None:
    check_request(request_text)


def test_a_draft_may_name_somebody_and_not_ask_for_the_look() -> None:
    for description in (
        "Crea una sosia di Monica Bellucci",
        "a woman inspired by Emma Watson",
        "somiglia a Anna Rossi",
    ):
        with pytest.raises(RealPersonRefusedError) as refused:
            check_description(description)
        assert refused.value.detail.startswith("La descrizione chiede la somiglianza con una persona reale")
    check_description(EXAMPLE_DESCRIPTION)
    check_description("una fan di Taylor Swift che fa la barista")
    check_description("Marco Rossi, 40 anni, meccanico di Torino, simile a suo padre")


def looks(**fields: Any) -> VisualProfile:
    return VisualProfile.model_validate(fields)


@pytest.mark.parametrize(
    ("fields", "path"),
    [
        ({"face": "Viso ovale, sosia di Anna Rossi"}, "visual.face"),
        ({"art_style": "Ritratto di Monica Bellucci"}, "visual.art_style"),
        (
            {"outfits": [{"key": "festa", "label": "Festa", "description": "Vestita come Emma Watson"}]},
            "visual.outfits.0.description",
        ),
        ({"identity_en": {"extra": ["silver ring", "Emma Watson"]}}, "visual.identity_en.extra"),
        ({"identity_en": {"extra": ["celebrity"]}}, "visual.identity_en.extra"),
        ({"usual_outfit_en": ["looks like Jane Smithson"]}, "visual.usual_outfit_en"),
        ({"outfits": [{"key": "festa", "label": "Festa", "tags_en": ["lookalike"]}]}, "visual.outfits.0.tags_en"),
    ],
)
def test_the_looks_and_the_free_tags_of_a_card_are_checked_and_the_detail_names_the_field(
    fields: dict[str, Any], path: str
) -> None:
    detail = (
        f"Il campo «{path}» chiede la somiglianza con una persona reale o famosa. Lyrveil disegna solo persone "
        "inventate: togli il nome e descrivi i tratti."
    )
    with pytest.raises(RealPersonRefusedError) as refused:
        check_looks(looks(**fields))
    assert refused.value.detail == detail
    # The whole card is refused in both styles, before the sanitizer writes its tags in small letters.
    for style in STYLES:
        with pytest.raises(RealPersonRefusedError) as saved:
            validate_card({"identity": {"first_name": "Alba", "age": 30}, "visual": {**fields, "render_style": style}})
        assert (saved.value.code, saved.value.status, saved.value.detail) == ("REAL_PERSON_REFUSED", 422, detail)
    assert issubclass(RealPersonRefusedError, ContentPolicyBlockedError)


def test_the_tags_that_a_translation_writes_are_checked_as_those_of_a_save() -> None:
    # Otherwise the next save would refuse a tag that the user never wrote.
    with pytest.raises(RealPersonRefusedError):
        validate_tags(looks(identity_en={"extra": ["celebrity"]}))
    assert validate_tags(looks(usual_outfit_en=["Silver Ring"])).usual_outfit_en == ["silver ring"]


def test_ordinary_looks_the_negative_and_the_rest_of_a_card_may_hold_a_name() -> None:
    check_looks(CharacterCard.model_validate(FULL_CARD).visual)
    check_looks(
        looks(face="Ha gli occhi di sua madre Giulia", identity_en={"extra": ["Anna Rossi", "piazza san marco"]})
    )
    check_looks(looks(persistent_negative_en="celebrity, Emma Watson"))
    fan = {"first_name": "Monica", "last_name": "Rossi", "age": 30, "biography": "Fan di Taylor Swift."}
    assert validate_card({"identity": fan}).identity.last_name == "Rossi"


def test_a_photograph_leaves_out_the_names_of_people_and_an_anime_prompt_does_not_change() -> None:
    named = nerea(identity_en={"extra": ["anna rossi", "silver ring"]}, usual_outfit_en=["giulia", "white shirt"])
    # Stored before the rule: a save refuses this tag today.
    old = named.model_copy(update={"usual_outfit_en": ["monica bellucci", *named.usual_outfit_en]})
    place = scene(location=["piazza san marco"], objects=["francesca", "emma watson", "old map"])

    built = SERVICE.build(old, 27, place, "photo")

    names = {"anna rossi", "giulia", "monica bellucci", "francesca", "emma watson"}
    assert not names & set(tags(built.positive))
    assert {"silver ring", "white shirt", "piazza san marco", "old map"} <= set(tags(built.positive))
    assert names <= set(tags(SERVICE.build(old, 27, place, "noobai").positive))


@pytest.mark.parametrize(
    "tag", ["anna", "giulia verdi", "monica bellucci", "bellucci monica", "emma watson style", "celebrity", "lookalike"]
)
def test_a_tag_that_names_a_person_is_told(tag: str) -> None:
    assert names_a_person(tag)
    assert tag not in tags(photo(objects=[tag, "old map"]).positive)


@pytest.mark.parametrize(
    "tag",
    [
        "piazza san marco",
        "santa maria novella",
        "via giulia",
        "anna's bar",
        "rose garden",
        "marina",
        "peter pan collar",
        "mary jane shoes",
        "amber eyes",
        "jade necklace",
    ],
)
def test_a_place_or_a_thing_is_not_a_person(tag: str) -> None:
    assert not names_a_person(tag)


def test_no_tag_of_the_vocabulary_or_of_the_policy_names_a_person() -> None:
    known = {entry.tag for entry in load_vocabulary().entries}
    known |= {*allowed.PHOTO_HOUSE_STYLE, *allowed.PHOTO_WORDS, *allowed.PHOTO_WORDS.values(), *allowed.PHOTO_CLOTHED}
    assert not [tag for tag in sorted(known) if names_a_person(tag)]


@pytest.mark.parametrize("style", STYLES)
def test_the_own_name_of_a_character_never_reaches_a_picture(style: RenderStyle) -> None:
    raw = {
        "identity": {"first_name": "Ginevra", "last_name": "Valbruna", "age": 27},
        "visual": {**FULL_CARD["visual"], "render_style": style},
    }
    card = validate_card(raw)
    drawn = portrait(card, 7)
    text = f"{drawn.positive} {drawn.negative} {drawn.workflow}".lower()
    assert not [name for name in ("ginevra", "valbruna") if name in text]


LISTS = {
    "FAMOUS_PEOPLE": forbidden.FAMOUS_PEOPLE,
    "FAMOUS_ONE_NAME": forbidden.FAMOUS_ONE_NAME,
    "SOMEBODY_FAMOUS": forbidden.SOMEBODY_FAMOUS,
    "LIKENESS_TAGS": forbidden.LIKENESS_TAGS,
    "FIRST_NAMES": allowed.FIRST_NAMES,
    "NOT_A_PERSON": allowed.NOT_A_PERSON,
    "WORKS_OF": allowed.WORKS_OF,
}


@pytest.mark.parametrize("name", sorted(LISTS))
def test_every_list_entry_is_written_as_normalized_text_and_once(name: str) -> None:
    entries = LISTS[name]
    assert entries
    assert [entry for entry in entries if normalize(entry) != entry] == []
    assert len(set(entries)) == len(entries)


def test_every_famous_person_is_refused_in_a_request_and_in_a_tag() -> None:
    for name in forbidden.FAMOUS_PEOPLE:
        with pytest.raises(RealPersonRefusedError):
            check_request(f"una foto di {name} al mare")
        assert names_a_person(name), name
        assert names_a_famous_person(f"{name} (v2)"), name
    for name in forbidden.FAMOUS_ONE_NAME:
        with pytest.raises(RealPersonRefusedError):
            check_request(f"una foto identica a {name}")
        check_request(f"una foto con {name}")


def test_an_ordinary_name_is_that_of_nobody_famous() -> None:
    for name in ("Mia Rossi", "Emma", "Taylor", *forbidden.FAMOUS_ONE_NAME):
        assert not names_a_famous_person(name), name


def test_no_setting_or_file_reaches_the_rule() -> None:
    path = Path(likeness.__file__)
    assert imports_of(path) <= ALLOWED_IMPORTS | {"dataclasses", "lyrveil.consistency.content_guard"}
    assert not names_of(path) & FORBIDDEN_NAMES
