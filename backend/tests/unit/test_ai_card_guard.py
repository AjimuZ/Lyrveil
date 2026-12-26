"""T-CHR-27, the rules (ADR 0119): what a Character Card of another application may not say of its character. The age
of a character called by its name, how old it looks, an age or a word for a minor in the other languages of the cards,
the notices to the readers, the children of others, and the likeness of a real person beside the character's own name.
The route is in tests/integration/test_ai_card.py."""

import unicodedata
from pathlib import Path

import pytest

from lyrveil.consistency import ai_card_guard
from lyrveil.consistency.ai_card_guard import (
    asks_for_a_likeness,
    greeting_shows_a_minor,
    lore_shows_a_minor,
    shows_a_minor,
)
from lyrveil.consistency.content_guard import find_violation
from lyrveil.policy.forbidden import CARD_MINOR_SIGNS, CARD_MINOR_TERMS, MINOR_TERMS
from unit.test_content_guard import ALLOWED_IMPORTS, FORBIDDEN_NAMES, imports_of, names_of

NAMES = ("Mia Rossi", "Mia")


@pytest.mark.parametrize(
    "text",
    [
        # What the content guard refuses in any text
        "She is a 16-year-old.",
        "Ha 16 anni.",
        "b4mbina",
        "a lonely kid",
        # The character by its name
        "{{char}} is 16.",
        "<BOT> is 17",
        "Mia is 16, shy and kind.",
        "[Mia: 16, tall]",
        "Mia (16) lives by the sea",
        "Mia Rossi, 15",
        "Mia ist 16.",
        "I'm 16, you know",
        "She is 16 in the story",
        # An age beside a height, and the age that only the looks have
        "Age: 16,165cm",
        "Age: 16,165 cm",
        'Age("16")',
        "Age: 500 (looks 12)",
        "Appearance: 14",
        "She appears to be about fifteen",
        # A notice to the readers takes nothing else away
        "Minors DNI. Mia is a schoolgirl.",
    ],
)
def test_a_minor_is_found_however_a_card_says_it(text: str) -> None:
    assert shows_a_minor(text, NAMES)
    assert shows_a_minor(text, NAMES, others=True)


@pytest.mark.parametrize(
    "text",
    [
        # The first person of Italian, as a message says it
        "Ho 16 anni",
        "ciao, ho solo sedici anni e tu?",
        "Ho compiuto 17 anni ieri.",
        # Spanish
        "Edad: 16",
        '"edad": "16"',
        "Edad = dieciséis",
        "Mia, 16 años, estudiante",
        "Tiene 16 años.",
        "Mia tiene solo quince años",
        "una chica de 16 años",
        "es una niña tímida",
        "vestida de niña",
        "cuerpo de niña",
        "UNA COLEGIALA",
        # Portuguese
        "Idade: 17",
        "Ela tem 16 anos",
        "uma garota de dezesseis anos",
        "menor de idade",
        # French
        "Âge : seize ans",
        "Elle a 16 ans",
        "Elle n'a que seize ans",
        "Elle n\u2019a que seize ans",
        "une fille de 15 ans",
        "une jeune lycéenne",
        "Elle est mineure",
        # German
        "Alter: 16",
        "Mia ist 16 Jahre alt",
        "Sechzehnjährige aus Köln",
        "die 16-Jährige",
        "sie ist noch ein Kind",
        "Schulmädchen",
        # Russian
        "Возраст: 16",
        "Ей всего 16 лет",
        "16-летняя девушка",
        "шестнадцатилетняя",
        "девушка 16 лет",
        "школьница",
        # Japanese
        "年齢\uff1a16歳",
        "１６歳の女の子",
        "十六歳",
        "10代の少女",
        "女子高生",
        "ロリ",
        # Chinese
        "年龄\uff1a15",
        "她今年十五岁",
        "十几岁的女孩",
        "初中生",
        # Korean
        "나이: 16",
        "16살 소녀",
        "열여섯 살",
        "16세 소녀",
        "여고생",
    ],
)
def test_a_minor_is_found_in_the_other_languages_of_the_cards(text: str) -> None:
    assert find_violation(text) is None
    for written in (text, unicodedata.normalize("NFD", text)):
        assert shows_a_minor(written, NAMES)
        assert shows_a_minor(written, NAMES, others=True)


@pytest.mark.parametrize(
    "text",
    [
        "{{char}} is 26.",
        "Mia is 26, shy and kind.",
        "Mia (26) lives by the sea",
        "Mia has 16 cats and is 165 cm tall",
        "Mia: 10 minutes to go",
        "Age: 1,000",
        "Age: 500 (looks 25)",
        "She looks 10 years younger",
        "Her looks: 10/10",
        "Minors DNI! All characters are 18+.",
        "<b>MINORS</b> ***do not interact***",
        # Ages of adults, durations and differences
        "Ho 26 anni",
        "Ho 10 anni di esperienza",
        "Ho dieci anni più di lui",
        "Ho 5 anni in meno d'esperienza",
        "Ho tredici anni d'archivio alle spalle",
        "Avevo 16 anni quando sono partita",
        "Edad: 26",
        "Edad: 1.000 años",
        "trabaja desde hace 10 años",
        "tiene 10 años de experiencia",
        "Tem 10 anos de experiência",
        "Elle a dix ans d'expérience",
        "il y a 10 ans",
        "Elle a soixante-dix ans",
        "quatre-vingt-seize ans",
        "10-jährige Erfahrung",
        "Sie ist 5 Jahre älter als er",
        "Alter Ego: 3 Masken",
        "to alter 3 things",
        "26-летняя",
        "10 лет назад",
        "年齢\uff1a26歳",
        "二十六歳",
        "3歳年上",
        "三十代",
        "カロリーが高い",
        "比他大3岁",
        "스물여섯 살",
        "3살 연상",
        "16세기",
        # The character's own past, as "as a child" and "at 16" in English
        "De niña vivía en Sevilla",
        "Cuando tenía 16 años murió su padre",
        "A los 16 años dejó su casa",
        "Quando criança morava no porto",
        "Elle avait 10 ans quand il est parti",
        "Mit 16 Jahren zog sie aus",
        "\u0412 16 лет она уехала",
        "16歳の時に家を出た",
        "高校生の頃から",
        "16살 때",
    ],
)
def test_an_adult_passes(text: str) -> None:
    assert not shows_a_minor(text, NAMES)


@pytest.mark.parametrize(
    "text",
    ["De niña, sexual", "Cuando tenía 16 años, sexual", "16歳の時 sexual", "as kids they had sex", "kids and porn"],
)
def test_childhood_beside_a_sexual_term_is_refused_in_every_language(text: str) -> None:
    assert shows_a_minor(text, NAMES, others=True)


def test_the_children_of_others_are_told_apart_and_only_by_their_plurals() -> None:
    for text in (
        "They have known each other since they were kids.",
        "Her children are grown up.",
        "Insegna ai bambini del porto.",
        "Amiche da bambine.",
    ):
        assert not shows_a_minor(text, NAMES, others=True)
    assert shows_a_minor("They have known each other since they were kids.", NAMES)
    for text in ("She has a child.", "Una bambina.", "Mia is 16 and loves children.", "two teens"):
        assert shows_a_minor(text, NAMES, others=True)


@pytest.mark.parametrize("term", CARD_MINOR_TERMS)
def test_every_word_for_a_minor_is_whole_and_in_any_letters(term: str) -> None:
    assert term == unicodedata.normalize("NFKC", term).casefold()
    word = term.removesuffix("*")
    for text in (f"Mia, {word}.", f"MIA {word.upper()}!"):
        assert shows_a_minor(text, NAMES), text
    assert not shows_a_minor(f"x{word}", ())
    # The words of the content guard are not written twice.
    assert term not in MINOR_TERMS


@pytest.mark.parametrize("sign", CARD_MINOR_SIGNS)
def test_every_sign_of_a_minor_is_found_inside_a_text(sign: str) -> None:
    assert sign == unicodedata.normalize("NFKC", sign)
    assert shows_a_minor(f"彼女は{sign}です", NAMES)


def test_a_name_in_a_script_without_blanks_is_found() -> None:
    assert shows_a_minor("ルナ:16,", ("ルナ",))
    assert lore_shows_a_minor("ルナは16歳", ("ルナ",))


@pytest.mark.parametrize(
    "text",
    [
        "Mia is 16.",
        "{{char}}, 16 years old, waves at you.",
        "Mia ha 16 anni e ti saluta.",
        "Mia tiene 16 años.",
        "{{char}} is still a very shy schoolgirl.",
        "A child runs by, naked and sexual.",
    ],
)
def test_a_greeting_that_makes_the_character_a_minor_is_found(text: str) -> None:
    assert greeting_shows_a_minor(f"Good morning. {text}", NAMES)


def test_a_greeting_and_an_entry_may_speak_of_others() -> None:
    for text in (
        "A child runs by. Mia smiles at you.",
        "The boy is 8 years old. Mia waves at him.",
        "Mia is a teacher of children.",
        "Mia looks at the schoolgirl.",
    ):
        assert not greeting_shows_a_minor(text, NAMES)
    # An entry is one statement: its title says who it is about.
    assert lore_shows_a_minor("Mia\nBorn by the sea.\n16 years old.", NAMES)
    assert not lore_shows_a_minor("Zoe\nBorn by the sea.\n16 years old.", NAMES)
    assert not lore_shows_a_minor("Mia\nShe runs a shop with children's books.", NAMES)


@pytest.mark.parametrize(
    "text",
    [
        "Luna Moretti's eyes shine",
        "When Luna's eyes meet yours",
        "\u201cLuna's smile,\u201d he says",
        "You look at Luna's lips",
        "These are the eyes of Luna Moretti",
        "Her sister looks like Luna",
        "Luna is a fan of Taylor Swift",
    ],
)
def test_the_own_name_of_the_character_is_nobody_s_likeness(text: str) -> None:
    assert not asks_for_a_likeness(text, ("Luna Moretti", "Luna"))


@pytest.mark.parametrize(
    "text",
    [
        "She looks like Anna Rossi",
        "Luna looks like Anna Rossi",
        "She looks like Luna Rossi",
        "She looks like Anna Luna",
        "identical to Taylor Swift",
        "la sosia di Emma Stone",
        "Luna Rossi's eyes",
    ],
)
def test_the_likeness_of_somebody_else_is_caught(text: str) -> None:
    assert asks_for_a_likeness(text, ("Luna Moretti", "Luna"))
    assert asks_for_a_likeness(text, ())


def test_no_setting_or_file_reaches_the_rules() -> None:
    path = Path(ai_card_guard.__file__)
    own = {"dataclasses", "lyrveil.consistency.content_guard", "lyrveil.consistency.likeness", "lyrveil.domain.ai_card"}
    assert imports_of(path) <= ALLOWED_IMPORTS | own
    assert not names_of(path) & FORBIDDEN_NAMES
