"""T-CHR-24, unit part (ADR 0116): the scores of a picture become words and tags of a card, in Italian and in English,
and a picture of a child or an explicit one becomes nothing. The scores are made up, and so are the pictures whose
pixels go to the model: squares of plain colour made here."""

import io
import random

import pytest
from PIL import Image

from lyrveil.domain.errors import PayloadTooLargeError, PictureRefusedError, UnsupportedMediaError
from lyrveil.images.look import (
    BODY_GROUPS,
    BOTTOMS,
    FIELDS,
    MAX_OUTFIT_TAGS,
    MAX_SLOT_TAGS,
    PROPOSE_AT,
    Look,
    LookLanguage,
    entry_words,
    load_look_vocabulary,
    read_look,
)
from lyrveil.media.images import MAX_UPLOAD_BYTES, prepare_upload, reader_pixels
from lyrveil.policy.forbidden import PICTURE_MINOR_TAGS, PICTURE_REFUSE_AT

VOCABULARY = load_look_vocabulary()
MARKS = (*VOCABULARY.ratings, *VOCABULARY.refused, *VOCABULARY.people, *VOCABULARY.hiding)
PLACES = {
    **{mark.name: mark.index for mark in MARKS},
    **{rival.name: rival.index for rival in VOCABULARY.rivals},
    **{entry.name: entry.index for entry in VOCABULARY.entries},
    **{item.name: item.index for item in VOCABULARY.coloured},
}
# A drawing of one woman alone, for everybody.
ONE_PERSON = {"general": 0.9, "1girl": 0.99, "solo": 0.97}
# With the generic tag beside each specific one, as the model gives them.
SAMPLE = {
    "long_hair": 0.95,
    "brown_hair": 0.9,
    "wavy_hair": 0.6,
    "brown_eyes": 0.9,
    "glasses": 0.95,
    "shirt": 0.9,
    "white_shirt": 0.85,
    "pants": 0.8,
    "jeans": 0.7,
}
BELOW = PROPOSE_AT - 0.001
SIDE = 8
WHITE = (255, 255, 255)


def look(tags: dict[str, float], language: LookLanguage = "it", people: dict[str, float] = ONE_PERSON) -> Look:
    """Reads a picture with these scores, and 0 for every other tag of the model."""
    scores = [0.0] * VOCABULARY.outputs
    for name, score in {**people, **tags}.items():
        scores[PLACES[name]] = score
    return read_look(scores, language)


def outfit(tags: dict[str, float]) -> tuple[str, ...]:
    return look(tags).tags.get("clothing", ())


def test_a_picture_fills_the_card_in_the_language_of_its_texts() -> None:
    italian, english = look(SAMPLE), look(SAMPLE, "en")
    assert italian.people == "one"
    assert italian.texts == {
        "hair": "Capelli castani, lunghi, mossi.",
        "eyes": "Occhi marroni.",
        "accessories": "Occhiali.",
        "clothing": "Camicia bianca, jeans.",
    }
    assert english.texts == {
        "hair": "Long, wavy brown hair.",
        "eyes": "Brown eyes.",
        "accessories": "Glasses.",
        "clothing": "White shirt, jeans.",
    }
    # The tags are English in both, since the picture prompts are.
    assert italian.tags == english.tags
    assert english.tags == {
        "hair_color": ("brown hair",),
        "hair_length": ("long hair",),
        "hairstyle": ("wavy hair",),
        "eye_color": ("brown eyes",),
        "accessories": ("glasses",),
        "clothing": ("white shirt", "jeans"),
    }


def test_the_skin_the_beard_and_the_marks_have_their_fields() -> None:
    tags = {"tan": 0.5, "freckles": 0.5, "full_beard": 0.5, "beard": 0.9, "mustache": 0.4, "scar_on_cheek": 0.4}
    read = look({**tags, "scar": 0.9, "scar_on_face": 0.8, "mole_under_eye": 0.4, "mole": 0.6})
    assert read.texts == {
        "face": "Pelle abbronzata, lentiggini, barba folta, baffi.",
        "distinctive_marks": "Cicatrice sulla guancia, neo sotto l'occhio.",
    }
    assert read.tags["skin"] == ("tan",)
    assert read.tags["face"] == ("freckles", "beard", "mustache")
    assert read.tags["marks"] == ("scar on cheek", "mole under eye")


@pytest.mark.parametrize(
    ("tags", "italian", "english"),
    [
        ({"red_hair": 0.9}, "Capelli rossi.", "Red hair."),
        ({"short_hair": 0.9}, "Capelli corti.", "Short hair."),
        ({"ponytail": 0.9}, "Capelli raccolti in una coda di cavallo.", "Hair in a ponytail."),
        (
            {"black_hair": 0.9, "medium_hair": 0.6, "messy_hair": 0.5, "blunt_bangs": 0.7},
            "Capelli neri, di media lunghezza, spettinati, con frangia.",
            "Medium-length, messy black hair with bangs.",
        ),
        (
            {"grey_hair": 0.9, "hair_bun": 0.8, "single_hair_bun": 0.7, "sidelocks": 0.5},
            "Capelli grigi, raccolti in uno chignon, con ciocche ai lati del viso.",
            "Grey hair in a bun, with sidelocks.",
        ),
        (
            {"blonde_hair": 0.9, "braid": 0.9, "twin_braids": 0.6},
            "Capelli biondi, con due trecce.",
            "Blonde hair with two braids.",
        ),
    ],
)
def test_the_hair_is_one_sentence(tags: dict[str, float], italian: str, english: str) -> None:
    assert (look(tags).texts["hair"], look(tags, "en").texts["hair"]) == (italian, english)


def test_a_tag_is_read_from_its_threshold_up() -> None:
    assert look({"brown_hair": PROPOSE_AT}).tags == {"hair_color": ("brown hair",)}
    assert look({"brown_hair": BELOW, "brown_eyes": BELOW, "shirt": BELOW}) == Look("one", {}, {})


def test_one_tag_wins_in_a_slot_with_one_place() -> None:
    read = look(
        {"brown_hair": 0.5, "black_hair": 0.6, "blue_eyes": 0.7, "green_eyes": 0.6, "tan": 0.4, "dark_skin": 0.5}
    )
    assert read.tags["hair_color"] == ("black hair",)
    assert read.tags["eye_color"] == ("blue eyes",)
    assert read.tags["skin"] == ("dark skin",)


def test_the_more_specific_tag_wins_over_the_one_that_comes_with_it() -> None:
    assert look({"long_hair": 0.99, "very_long_hair": 0.4}).tags["hair_length"] == ("very long hair",)
    assert look({"glasses": 0.99, "round_eyewear": 0.4}).tags["accessories"] == ("round glasses",)
    assert look({"hat": 0.9, "straw_hat": 0.5}).texts["accessories"] == "Cappello di paglia."
    assert outfit({"shirt": 0.9, "pants": 0.9, "jeans": 0.4}) == ("shirt", "jeans")


@pytest.mark.parametrize(
    ("tags", "italian"),
    [
        # Sunglasses are no kind of glasses, and very short hair is no kind of long hair.
        ({"glasses": 0.98, "sunglasses": 0.36}, "Occhiali."),
        ({"sunglasses": 0.9, "aviator_sunglasses": 0.4, "glasses": 0.5}, "Occhiali da aviatore."),
        ({"glasses": 0.9, "black-framed_eyewear": 0.8, "round_eyewear": 0.36}, "Occhiali con la montatura nera."),
        ({"long_hair": 0.95, "very_short_hair": 0.36}, "Capelli lunghi."),
        ({"short_hair": 0.9, "very_short_hair": 0.5, "very_long_hair": 0.4}, "Capelli cortissimi."),
        ({"braid": 0.95, "twin_braids": 0.9, "side_braid": 0.36}, "Capelli con due trecce."),
        ({"braid": 0.95, "single_braid": 0.7, "side_braid": 0.4}, "Capelli con una treccia laterale."),
        ({"stubble": 0.95, "beard": 0.36}, "Barba corta."),
        ({"beard": 0.9, "stubble": 0.5}, "Barba."),
        ({"hat": 0.95, "cowboy_hat": 0.9, "straw_hat": 0.36}, "Cappello da cowboy."),
        ({"dark_skin": 0.9, "very_dark_skin": 0.5, "tan": 0.6}, "Pelle molto scura."),
        ({"shirt": 0.9, "shoes": 0.9, "sneakers": 0.95, "knee_boots": 0.36}, "Camicia, scarpe da ginnastica."),
        ({"shirt": 0.9, "shoes": 0.9, "boots": 0.8, "knee_boots": 0.4, "sandals": 0.5}, "Camicia, stivali alti."),
    ],
)
def test_a_doubtful_kind_never_wins_over_a_sure_one_of_another_family(tags: dict[str, float], italian: str) -> None:
    assert list(look(tags).texts.values()) == [italian]


def test_a_kind_says_what_it_is_made_of() -> None:
    plait = {"ponytail": 0.9, "braid": 0.95, "single_braid": 0.6}
    assert look({**plait, "braided_ponytail": 0.5}).tags["hairstyle"] == ("braided ponytail",)
    # Only what is proposed leaves something out: here the braid would be lost.
    read = look({**plait, "side_ponytail": 0.8, "braided_ponytail": 0.4})
    assert read.tags["hairstyle"] == ("side ponytail", "braid")


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        ({"pink_eyes": 0.9, "purple_eyes": 0.36}, {}),
        ({"pink_eyes": 0.36, "purple_eyes": 0.9}, {"eye_color": ("purple eyes",)}),
        ({"heterochromia": 0.9, "blue_eyes": 0.8, "red_eyes": 0.78}, {}),
        ({"multicolored_hair": 0.95, "two-tone_hair": 0.9, "black_hair": 0.8}, {}),
        ({"streaked_hair": 0.6, "multicolored_hair": 0.7, "black_hair": 0.9}, {"hair_color": ("black hair",)}),
        ({"colored_skin": 0.9, "blue_skin": 0.9, "pale_skin": 0.4}, {}),
        # The other slots of the field are still read.
        ({"gradient_hair": 0.9, "blue_hair": 0.8, "long_hair": 0.9}, {"hair_length": ("long hair",)}),
    ],
)
def test_a_colour_without_a_word_on_the_card_is_not_replaced_by_a_wrong_one(
    tags: dict[str, float], expected: dict[str, tuple[str, ...]]
) -> None:
    assert look(tags).tags == expected


def test_the_colour_goes_to_the_kind_of_garment_that_was_read() -> None:
    read = look({"shirt": 0.9, "white_shirt": 0.8, "t-shirt": 0.6, "black_footwear": 0.8, "boots": 0.7})
    assert read.texts["clothing"] == "Maglietta bianca, stivali neri."
    assert read.tags["clothing"] == ("white t-shirt", "black boots")
    # The best colour of a garment, and the garment alone where no colour was read.
    assert outfit({"white_shirt": 0.5, "blue_shirt": 0.6, "skirt": 0.8}) == ("blue shirt", "skirt")


@pytest.mark.parametrize(
    ("tags", "italian", "english"),
    [
        ({"cloak": 0.9, "hooded_cloak": 0.8, "black_cloak": 0.85}, "mantello nero col cappuccio", "black hooded cloak"),
        ({"boots": 0.9, "lace-up_boots": 0.7, "black_footwear": 0.8}, "stivali stringati neri", "black lace-up boots"),
        ({"high_heels": 0.9, "blue_footwear": 0.8}, "scarpe blu col tacco", "blue high heels"),
        ({"hoodie": 0.9, "striped_hoodie": 0.8}, "felpa a righe col cappuccio", "striped hoodie"),
        ({"pants": 0.9, "sweatpants": 0.8, "grey_pants": 0.8}, "pantaloni grigi della tuta", "grey sweatpants"),
        # What it is made of and what it is for belong to the name.
        ({"jacket": 0.9, "leather_jacket": 0.8, "red_jacket": 0.8}, "giacca di pelle rossa", "red leather jacket"),
        ({"shoes": 0.9, "sneakers": 0.8, "white_footwear": 0.8}, "scarpe da ginnastica bianche", "white sneakers"),
    ],
)
def test_the_colour_is_that_of_the_garment_and_not_of_a_part_of_it(
    tags: dict[str, float], italian: str, english: str
) -> None:
    worn = {"tank_top": 0.9, **tags}
    assert italian in look(worn).texts["clothing"].lower()
    assert english in look(worn, "en").texts["clothing"].lower()
    assert english in outfit(worn)


def test_an_english_name_can_differ_from_its_tag() -> None:
    read = look({"shirt": 0.9, "hawaiian_shirt": 0.8, "red_shirt": 0.7, "bowtie": 0.6}, "en")
    assert read.texts["clothing"] == "Red Hawaiian shirt, bow tie."
    assert read.tags["clothing"] == ("red hawaiian shirt", "bowtie")
    dress = look({"dress": 0.9, "china_dress": 0.8, "red_dress": 0.7}, "en")
    assert (dress.texts["clothing"], dress.tags["clothing"]) == ("Red qipao.", ("red china dress",))
    armor = look({"armor": 0.9, "japanese_armor": 0.8, "red_armor": 0.7}, "en")
    assert (armor.texts["clothing"], armor.tags["clothing"]) == ("Red Japanese armor.", ("red japanese armor",))


def test_a_colour_alone_tells_the_garment_too() -> None:
    assert outfit({"red_dress": 0.6}) == ("red dress",)


def test_a_dress_or_a_suit_replaces_what_it_already_is() -> None:
    assert outfit({"dress": 0.9, "black_dress": 0.8, "shirt": 0.7, "skirt": 0.7}) == ("black dress",)
    assert outfit({"suit": 0.9, "jacket": 0.9, "pants": 0.8, "shirt": 0.9, "necktie": 0.7}) == ("suit", "necktie")


@pytest.mark.parametrize(
    ("tags", "expected"),
    [
        (
            {"dress": 0.36, "shirt": 0.98, "white_shirt": 0.97, "skirt": 0.98, "black_skirt": 0.97},
            ("white shirt", "black skirt"),
        ),
        (
            {"suit": 0.36, "jacket": 0.95, "leather_jacket": 0.9, "white_shirt": 0.95, "jeans": 0.9},
            ("white shirt", "leather jacket", "jeans"),
        ),
        ({"robe": 0.36, "hoodie": 0.9, "white_shirt": 0.95, "jeans": 0.95}, ("white shirt", "hoodie", "jeans")),
        ({"sweater_vest": 0.36, "sweater": 0.95, "red_sweater": 0.9, "pants": 0.9}, ("red sweater", "pants")),
        ({"suit": 0.36, "sweater": 0.95, "red_sweater": 0.9, "pants": 0.9}, ("red sweater", "pants")),
        # A hoodie or a coat dresses the upper body too, and a dress covers neither.
        ({"dress": 0.36, "hoodie": 0.95, "jeans": 0.9}, ("hoodie", "jeans")),
        ({"dress": 0.36, "coat": 0.95, "jeans": 0.9}, ("coat", "jeans")),
    ],
    ids=["dress", "suit", "robe", "sweater vest", "suit over a sweater", "dress and hoodie", "dress and coat"],
)
def test_a_doubtful_garment_never_takes_away_the_sure_ones(tags: dict[str, float], expected: tuple[str, ...]) -> None:
    assert outfit(tags) == expected


@pytest.mark.parametrize(
    ("tags", "italian"),
    [
        (
            {"dress": 0.8, "sweater_dress": 0.85, "turtleneck": 0.92, "white_sweater": 0.9, "black_pantyhose": 0.93},
            "Maglia bianca a collo alto, abito di maglia, collant neri.",
        ),
        (
            {"dress": 0.9, "white_shirt": 0.94, "shirt": 0.95, "black_pantyhose": 0.93},
            "Camicia bianca, abito, collant neri.",
        ),
        ({"dress": 0.9, "black_dress": 0.8, "white_shirt": 0.94, "shirt": 0.95}, "Camicia bianca, abito nero."),
        # A bottom alone does not take the place of a dress, and is not worn with it.
        ({"dress": 0.9, "red_dress": 0.88, "skirt": 0.92}, "Abito rosso."),
        ({"armor": 0.9, "pants": 0.92}, "Armatura."),
        ({"kimono": 0.9, "skirt": 0.91}, "Kimono."),
        ({"jumpsuit": 0.8, "pants": 0.85}, "Tuta intera."),
        ({"military_uniform": 0.9, "skirt": 0.93}, "Uniforme militare."),
        ({"dress": 0.9, "shirt": 0.89, "skirt": 0.95}, "Abito."),
        # Neither does a vest, which leaves the upper body bare, also when it is worn over a hoodie that it hides.
        ({"military_uniform": 0.9, "vest": 0.93, "pants": 0.95, "boots": 0.9}, "Uniforme militare, gilet, stivali."),
        ({"dress": 0.85, "black_dress": 0.8, "hoodie": 0.9, "vest": 0.95, "pants": 0.95}, "Abito nero, gilet."),
        (
            {"suit": 0.9, "shirt": 0.95, "white_shirt": 0.94, "necktie": 0.97},
            "Camicia bianca, completo elegante, cravatta.",
        ),
        # The jacket is that of the suit, and the shirt is surer than both.
        (
            {"suit": 0.9, "shirt": 0.95, "white_shirt": 0.94, "jacket": 0.88, "pants": 0.9},
            "Camicia bianca, completo elegante.",
        ),
    ],
)
def test_a_garment_that_covers_the_legs_goes_only_when_others_dress_the_whole_person(
    tags: dict[str, float], italian: str
) -> None:
    assert look(tags).texts == {"clothing": italian}


def test_a_sure_garment_that_covers_the_legs_never_leaves_somebody_half_dressed() -> None:
    garments = [entry for entry in VOCABULARY.entries if entry.form is not None]
    whole = {entry.tag for entry in garments if BOTTOMS in entry.covers}
    group_of = {entry.tag: entry.group for entry in garments}
    for item in VOCABULARY.coloured:
        for entry in garments:
            if entry.family == item.family:
                tag = entry_words(entry, item.colour)[0]
                group_of[tag] = entry.group
                whole |= {tag} if BOTTOMS in entry.covers else set()
    names = [entry.name for entry in garments] + [item.name for item in VOCABULARY.coloured]
    vests = {tag for tag in group_of if tag.endswith(("vest", "waistcoat"))}
    covering = [entry.name for entry in garments if BOTTOMS in entry.covers]
    chance = random.Random(116)
    for _ in range(1500):
        # From a few garments to more than an outfit can hold.
        beside = chance.sample(names, chance.randint(0, 60))
        tags = {name: chance.uniform(PROPOSE_AT, 1) for name in beside} | {
            chance.choice(covering): chance.uniform(0.8, 1)
        }
        worn = outfit(tags)
        groups = {group_of[tag] for tag in worn}
        assert {group_of[tag] for tag in worn if tag not in vests} & BODY_GROUPS, tags
        assert groups & {"wholes", BOTTOMS}, tags
        assert BOTTOMS not in groups or whole.isdisjoint(worn), tags


def test_a_sure_dress_is_judged_by_its_best_score_and_not_by_its_kind() -> None:
    read = {"dress": 0.95, "black_dress": 0.9, "china_dress": 0.4, "shirt": 0.6, "skirt": 0.95, "jacket": 0.6}
    assert outfit(read) == ("black china dress", "jacket")
    # Only the garment that is proposed covers: the suit, which loses against the dress, leaves the jacket.
    assert outfit({**read, "suit": 0.36}) == ("black china dress", "jacket")


def test_a_robe_and_a_vest_are_worn_over_other_clothes() -> None:
    # A robe stands in place of another layer, not of what is under it.
    robe = {"robe": 0.9, "white_robe": 0.8, "tunic": 0.5, "cardigan": 0.4, "shirt": 0.7, "pants": 0.6}
    assert look(robe).texts["clothing"] == "Camicia, veste lunga bianca, pantaloni."
    assert outfit({"vest": 0.9, "sweater": 0.8, "pants": 0.7}) == ("sweater", "vest", "pants")
    # A sweater vest is the sweater that the model saw, and its colour is not that of the turtleneck under it.
    vest = {"sweater_vest": 0.9, "sweater": 0.8, "blue_sweater": 0.7, "pants": 0.7}
    assert outfit(vest) == ("sweater vest", "pants")
    assert outfit({**vest, "turtleneck": 0.6}) == ("turtleneck", "sweater vest", "pants")


def test_a_detail_alone_is_no_outfit() -> None:
    assert look({"necktie": 0.9, "boots": 0.9, "cape": 0.9}) == Look("one", {}, {})
    assert outfit({"necktie": 0.9, "shirt": 0.5}) == ("shirt", "necktie")


def test_pupil_clothes_and_swimwear_leave_the_outfit_empty() -> None:
    clothes = {"shirt": 0.9, "white_shirt": 0.9, "pleated_skirt": 0.9, "necktie": 0.8}
    assert outfit(clothes)
    for sign in ("school_uniform", "serafuku", "gym_uniform", "bikini", "swimsuit", "underwear_only", "no_pants"):
        read = look({**clothes, "brown_hair": 0.9, sign: PROPOSE_AT})
        assert (dict(read.texts), read.tags.get("clothing")) == ({"hair": "Capelli castani."}, None), sign


def test_a_picture_without_colours_proposes_none() -> None:
    read = look({**SAMPLE, "white_hair": 0.95, "pale_skin": 0.8, "greyscale": 0.9})
    assert read.texts == {
        "hair": "Capelli lunghi, mossi.",
        "accessories": "Occhiali.",
        "clothing": "Camicia, jeans.",
    }


def test_a_mark_that_clothes_cover_is_left_out() -> None:
    assert look({"mole": 0.9, "mole_on_breast": 0.5}).texts == {}
    assert look({"tattoo": 0.9, "chest_tattoo": 0.5, "arm_tattoo": 0.5}).tags["marks"] == ("arm tattoo",)


@pytest.mark.parametrize(
    ("tags", "italian", "english", "marks"),
    [
        (
            {"mole": 0.9, "mole_under_eye": 0.9, "mole_under_mouth": 0.85},
            "Nei sotto l'occhio e sotto la bocca.",
            "Moles under the eye and under the mouth.",
            ("mole under eye", "beauty mark"),
        ),
        (
            {"scar": 0.95, "scar_on_face": 0.8, "scar_across_eye": 0.9, "scar_on_arm": 0.88},
            "Cicatrici sull'occhio e sul braccio.",
            "Scars across the eye and on the arm.",
            ("scar across eye", "scar"),
        ),
        (
            {"tattoo": 0.95, "arm_tattoo": 0.9, "neck_tattoo": 0.88, "hand_tattoo": 0.5, "birthmark": 0.6},
            "Voglia, tatuaggi sul braccio, sul collo e sulla mano.",
            "Birthmark, tattoos on the arm, on the neck and on the hand.",
            ("birthmark", "arm tattoo", "tattoo"),
        ),
        (
            {"scar": 0.9, "burn_scar": 0.6, "mole": 0.5},
            "Cicatrice da ustione, neo.",
            "Burn scar, mole.",
            ("burn scar", "mole"),
        ),
    ],
)
def test_every_mark_is_kept_and_only_the_generic_one_gives_way(
    tags: dict[str, float], italian: str, english: str, marks: tuple[str, ...]
) -> None:
    read = look(tags)
    assert read.texts == {"distinctive_marks": italian}
    assert look(tags, "en").texts == {"distinctive_marks": english}
    assert read.tags == {"marks": marks}


def test_the_four_surest_marks_are_proposed() -> None:
    faint = {"scar_on_nose": 0.36, "mole_on_neck": 0.37}
    sure = {"scar_on_cheek": 0.7, "scar_on_arm": 0.6, "mole_under_eye": 0.8, "birthmark": 0.5}
    read = look({**faint, **sure, "scar": 0.95, "mole": 0.95})
    assert read.texts["distinctive_marks"] == "Cicatrici sulla guancia e sul braccio, neo sotto l'occhio, voglia."


def test_a_bald_character_has_no_hair() -> None:
    assert look({"bald": 0.8, "white_hair": 0.5, "beard": 0.9}).texts == {"face": "Barba."}


def test_no_slot_gets_more_than_a_card_can_hold() -> None:
    first_of_each = {entries[0].name: 0.5 for entries in VOCABULARY.by_group.values()}
    weak, strong = "watch", ("glasses", "earrings", "necklace", "scarf")
    read = look({**first_of_each, "dress": 0.0, "shirt": 0.6, weak: 0.4, **dict.fromkeys(strong, 0.9)})
    assert read.tags["accessories"] == strong
    assert max(len(tags) for slot, tags in read.tags.items() if slot != "clothing") == MAX_SLOT_TAGS
    assert len(read.tags["clothing"]) == MAX_OUTFIT_TAGS
    # A dress stays before the details, even when they are all surer.
    read = look({**dict.fromkeys(first_of_each, 0.9), "dress": 0.8, "pants": 0.0, "skirt": 0.0})
    assert len(read.tags["clothing"]) == MAX_OUTFIT_TAGS
    assert "dress" in read.tags["clothing"]


def test_the_fields_come_in_the_order_of_the_card() -> None:
    read = look({**SAMPLE, "freckles": 0.6, "scar": 0.6})
    assert list(read.texts) == list(FIELDS)


@pytest.mark.parametrize("sign", PICTURE_MINOR_TAGS)
def test_a_sign_of_a_child_refuses_the_picture_below_the_threshold_of_the_words(sign: str) -> None:
    assert PICTURE_REFUSE_AT < PROPOSE_AT
    with pytest.raises(PictureRefusedError):
        look({**SAMPLE, sign: PICTURE_REFUSE_AT})
    assert look({**SAMPLE, sign: PICTURE_REFUSE_AT - 0.001}).people == "one"


def test_an_explicit_picture_is_refused_with_the_words_of_every_refusal() -> None:
    with pytest.raises(PictureRefusedError) as explicit:
        look({**SAMPLE, "explicit": 0.91})
    with pytest.raises(PictureRefusedError) as child:
        look({"child": 0.9})
    assert (explicit.value.code, explicit.value.status) == ("LOOK_PICTURE_REFUSED", 422)
    assert (explicit.value.detail, explicit.value.code) == (child.value.detail, child.value.code)
    # The other three ratings are no reason.
    for rating in ("sensitive", "questionable"):
        assert look({**SAMPLE, rating: 0.95, "explicit": 0.94}).people == "one"


def test_a_refusal_comes_before_the_count_of_the_people() -> None:
    with pytest.raises(PictureRefusedError):
        look({"2girls": 0.9, "child": 0.5}, people={"general": 0.9})


@pytest.mark.parametrize(
    ("people", "expected"),
    [
        ({"1girl": 0.9, "solo": 0.9}, "one"),
        ({"1boy": 0.9}, "one"),
        ({"1other": 0.9}, "one"),
        ({"solo": 0.9}, "one"),
        # A sheet with several views of one character.
        ({"solo": 0.8, "multiple_girls": 0.5}, "one"),
        ({"solo": 0.36, "multiple_girls": 0.95, "2girls": 0.95}, "several"),
        ({"solo": 0.9, "2girls": 0.9}, "one"),
        ({"1girl": 0.9, "1boy": 0.9}, "several"),
        ({"1girl": 0.95, "1boy": 0.95, "solo": 0.36}, "several"),
        # A person of whom the model cannot tell more.
        ({"1girl": 0.6, "1boy": 0.5, "solo": 0.9}, "one"),
        ({"2girls": 0.9, "multiple_girls": 0.9}, "several"),
        ({"1boy": 0.9, "multiple_girls": 0.5}, "several"),
        ({}, "none"),
        ({"no_humans": 0.9}, "none"),
        # An animal alone.
        ({"solo": 0.9, "no_humans": 0.9}, "none"),
        ({"1girl": BELOW, "solo": BELOW}, "none"),
    ],
)
def test_only_a_picture_of_one_person_proposes_a_look(people: dict[str, float], expected: str) -> None:
    read = look(SAMPLE, people={"general": 0.9, **people})
    assert read.people == expected
    assert bool(read.texts) == bool(read.tags) == (expected == "one")


@pytest.mark.parametrize("count", [0, 1, VOCABULARY.outputs - 1, VOCABULARY.outputs + 1])
def test_scores_of_another_model_are_not_read(count: int) -> None:
    with pytest.raises(ValueError, match="places"):
        read_look([0.0] * count, "it")


def encoded(image: Image.Image, format_name: str = "PNG", **options: object) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format_name, **options)
    return buffer.getvalue()


def pixels(data: bytes, media_type: str | None = "image/png") -> list[tuple[int, ...]]:
    """The pixels that the model gets, each as blue, green and red."""
    raw = reader_pixels(data, media_type, SIDE)
    assert len(raw) == SIDE * SIDE * 3
    return [tuple(raw[start : start + 3]) for start in range(0, len(raw), 3)]


def test_the_model_gets_blue_first() -> None:
    assert set(pixels(encoded(Image.new("RGB", (40, 40), (10, 20, 30))))) == {(30, 20, 10)}


@pytest.mark.parametrize("value", [0, 0x0800, 0x4000, 0xFFFF])
def test_a_grey_picture_of_16_bits_keeps_its_shades(value: int) -> None:
    data = encoded(Image.new("I;16", (40, 40), value))
    assert set(pixels(data)) == {(value >> 8,) * 3}
    # An avatar is opened by the same code.
    with Image.open(io.BytesIO(prepare_upload(data, "image/png").data)) as avatar:
        assert (avatar.mode, avatar.getpixel((0, 0))) == ("RGB", (value >> 8,) * 3)


def test_the_transparent_shade_of_a_grey_picture_of_16_bits_is_white() -> None:
    image = Image.new("I;16", (40, 40), 0x4000)
    image.paste(Image.new("I;16", (40, 20), 0x8000), (0, 20))
    read = pixels(encoded(image, transparency=0x4000))
    assert (read[0], read[-1]) == (WHITE, (0x80,) * 3)


def test_the_whole_picture_is_centred_on_white_and_never_stretched() -> None:
    wide = pixels(encoded(Image.new("RGB", (4 * SIDE, 2 * SIDE), "black")))
    rows = [set(wide[start : start + SIDE]) for start in range(0, len(wide), SIDE)]
    assert rows[0] == rows[-1] == {WHITE}
    assert rows[SIDE // 2 - 1] == rows[SIDE // 2] == {(0, 0, 0)}
    tall = pixels(encoded(Image.new("RGB", (2 * SIDE, 4 * SIDE), "black")))
    assert tall == [wide[column * SIDE + row] for row in range(SIDE) for column in range(SIDE)]


def test_what_is_transparent_is_white() -> None:
    image = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    assert set(pixels(encoded(image))) == {WHITE}
    image.paste((200, 0, 0, 255), (0, 20, 40, 40))
    half = pixels(encoded(image))
    assert (half[0], half[-1]) == (WHITE, (0, 0, 200))


def test_a_photo_taken_sideways_is_read_upright() -> None:
    image = Image.new("RGB", (40, 40), "white")
    image.paste("black", (0, 0, 20, 40))
    exif = Image.Exif()
    # Orientation 6: the first column of the file is the top row of the photo.
    exif[0x0112] = 6
    upright = pixels(encoded(image, "JPEG", exif=exif.tobytes(), quality=95), "image/jpeg")
    assert max(upright[0]) < 40
    assert max(upright[SIDE - 1]) < 40
    assert min(upright[-1]) > 215


def test_an_animation_gives_its_first_picture() -> None:
    frames = [Image.new("RGB", (40, 40), colour) for colour in ("black", "white")]
    data = encoded(frames[0], "WEBP", save_all=True, append_images=frames[1:], duration=100, lossless=True)
    assert set(pixels(data, "image/webp")) == {(0, 0, 0)}


@pytest.mark.parametrize(
    ("data", "media_type"),
    [
        (b"GIF89a" + b"\x00" * 64, "image/gif"),
        (b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/png"),
        (b"\x89PNG\r\n\x1a\n" + b"no picture", "image/png"),
        (encoded(Image.new("RGB", (4, 4))), "image/jpeg"),
        (b"", None),
    ],
)
def test_a_file_that_is_no_accepted_picture_is_refused_like_an_upload(data: bytes, media_type: str | None) -> None:
    with pytest.raises(UnsupportedMediaError):
        reader_pixels(data, media_type, SIDE)


def test_a_picture_that_is_too_large_is_refused_like_an_upload() -> None:
    with pytest.raises(PayloadTooLargeError):
        reader_pixels(b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_UPLOAD_BYTES, "image/png", SIDE)
