"""T-VOC-11: the words that a voice says for a message. What is only written goes, numbers and short forms become words,
and a message that cannot be said gives nothing (ADR 0095)."""

import random
import re

import pytest

from lyrveil.voice.numbers_it import cardinal, numbers_in_words, ordinal
from lyrveil.voice.spoken_text import MAX_SPOKEN_CHARS, spoken_text


@pytest.mark.parametrize(
    ("number", "words"),
    [
        (0, "zero"),
        (21, "ventuno"),
        (23, "ventitré"),
        (28, "ventotto"),
        (100, "cento"),
        (103, "centotré"),
        (108, "centotto"),
        (180, "centottanta"),
        (1000, "mille"),
        (1998, "millenovecentonovantotto"),
        (2026, "duemilaventisei"),
        (23000, "ventitremila"),
        (1_000_000, "un milione"),
        (2_300_000, "due milioni trecentomila"),
        (1_000_000_003, "un miliardo tre"),
    ],
)
def test_a_whole_number_in_italian(number: int, words: str) -> None:
    assert cardinal(number) == words


def test_the_ordinals_in_italian() -> None:
    assert [ordinal(number) for number in (1, 3, 11, 20, 21, 23, 26, 100)] == [
        "primo",
        "terzo",
        "undicesimo",
        "ventesimo",
        "ventunesimo",
        "ventitreesimo",
        "ventiseiesimo",
        "centesimo",
    ]
    assert ordinal(2, feminine=True) == "seconda"


@pytest.mark.parametrize(
    ("written", "said"),
    [
        # Prices.
        ("costa € 12,50 o 12,50 €", "costa dodici euro e cinquanta o dodici euro e cinquanta"),
        ("0,50 €, 1 €, 1.200 €", "cinquanta centesimi, un euro, milleduecento euro"),
        ("2 milioni di euro, 2.000.000 €", "due milioni di euro, due milioni di euro"),
        ("$5, 1 £, 10-15 €", "cinque dollari, una sterlina, da dieci a quindici euro"),
        # Times.
        ("alle 18:30, alle 18:00, ore 18.30", "alle diciotto e trenta, alle diciotto, ore diciotto e trenta"),
        ("alle 1:30, alle 00:30, l'1:15", "all'una e trenta, a mezzanotte e trenta, l'una e quindici"),
        (
            "dalle 9-18, 18:30-19:45",
            "dalle nove alle diciotto, dalle diciotto e trenta alle diciannove e quarantacinque",
        ),
        ("alle 1, h 21", "all'una, ore ventuno"),
        # Dates and years.
        ("il 24/12/2026", "il ventiquattro dicembre duemilaventisei"),
        ("2026-12-24, 01/01/2027", "ventiquattro dicembre duemilaventisei, primo gennaio duemilaventisette"),
        ("il 1/2, 24/12, il 1° maggio", "il primo febbraio, ventiquattro dicembre, il primo maggio"),
        ("l'1 marzo, dall'1 aprile", "il primo marzo, dal primo aprile"),
        (
            "nel 1998, anni '90, 2010-2015",
            "nel millenovecentonovantotto, anni novanta, dal duemiladieci al duemilaquindici",
        ),
        # What a slash and a colon can mean besides.
        ("1/2 litro, 3/4, 8/10, 24/7", "mezzo litro, tre quarti, otto su dieci, ventiquattro su sette"),
        ("2:1, 3-1, 2-3 giorni", "due a uno, tre a uno, due o tre giorni"),
        # Telephone numbers.
        ("333 1234567", "tre tre tre, uno due tre, quattro cinque sei sette"),
        ("+39 333 123 4567", "più trentanove, tre tre tre, uno due tre, quattro cinque sei sette"),
        ("06 1234 5678", "zero sei, uno due tre quattro, cinque sei sette otto"),
        # Percentages, degrees, ordinals and measures.
        ("50%, 3,5 %, -20%", "cinquanta per cento, tre virgola cinque per cento, meno venti per cento"),
        ("3° piano, 1ª volta, 2º posto", "terzo piano, prima volta, secondo posto"),
        ("5 km, 1 km, 100 km/h, 1 h", "cinque chilometri, un chilometro, cento chilometri all'ora, un'ora"),
        ("5G, 4K", "cinque G, quattro K"),
        # One of something.
        ("1 volta, 1 ora, 1 giorno, 1 zaino", "una volta, un'ora, un giorno, uno zaino"),
        ("1 a 0, 1 problema, 1 su 10", "uno a zero, un problema, uno su dieci"),
        # What no rule knows is a plain number, and a code is read digit by digit.
        (
            "1.250, 12,5, 3.14, 007",
            "milleduecentocinquanta, dodici virgola cinque, tre punto quattordici, zero zero sette",
        ),
        ("32/13/2026", "trentadue/tredici/duemilaventisei"),
    ],
)
def test_the_numbers_of_a_chat_become_italian_words(written: str, said: str) -> None:
    assert numbers_in_words(written) == said


def test_degrees_leave_their_space_to_the_text_around_them() -> None:
    assert spoken_text("-5° stamattina, 25°C oggi", "it") == "meno cinque gradi stamattina, venticinque gradi oggi."


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("Ciao! *ride* Come stai? 😊", "Ciao! Come stai?"),
        ("*sorride* ti ho pensato *tantissimo* oggi", "ti ho pensato tantissimo oggi."),
        ("**Attenzione** a *me*, *fa l'occhiolino* (ride)", "Attenzione a me."),
        ("Guarda https://example.com/a?b=1. Bello no?", "Guarda. Bello no?"),
        ("leggi [questo articolo](https://example.com/x) e dimmi", "leggi questo articolo e dimmi."),
        ("- pane\n- latte\n- 2 kg di mele", "pane. latte. due chili di mele."),
        ("vengo domani (forse) alle 18:30", "vengo domani, forse, alle diciotto e trenta."),
        ("ti amo<3 ;) :D ^_^ xD", "ti amo."),
        ("Va bene 😊\nCi vediamo dopo\n\nBacio", "Va bene. Ci vediamo dopo. Bacio."),
        # An emoji often stands where a point would.
        ("ahahahah ma dai, eheh 😂 Sei scemo", "ah ah ma dai, eh eh. Sei scemo."),
        ("Allora… non so. Forse... Vediamo", "Allora, non so. Forse. Vediamo."),
        ("ma che dici?! ,,, dai... no?", "ma che dici? dai, no?"),
        ("Ciaooo bellisssima, SEI UNICA! noooo", "Ciao bellissima, sei unica! no."),
        ("un po' stanca, “davvero” \u2013 ma felice — no?", "un po' stanca, davvero, ma felice, no?"),
        ("week-end, anti-pioggia", "week-end, anti-pioggia."),
    ],
)
def test_what_is_only_written_is_not_said(written: str, said: str) -> None:
    assert spoken_text(written, "it") == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        ("cmq nn so xké, tvb!!!", "comunque non so perché, ti voglio bene!"),
        ("c6? msg x te", "ci sei? messaggio per te."),
        (
            "la sig.ra Rossi, il dott. Bianchi ecc. Poi ecc.",
            "la signora Rossi, il dottor Bianchi eccetera. Poi eccetera.",
        ),
        ("la TV, un SMS, 5 KM, OK", "la tivù, un esse emme esse, cinque chilometri, okay."),
        ("Luigi XIV nel XX secolo", "Luigi quattordicesimo nel ventesimo secolo."),
        (
            "lui/lei, 3x2, 1+1=2, tu & io, 5€/mese",
            "lui o lei, tre per due, uno più uno uguale due, tu e io, cinque euro al mese.",
        ),
        ("scrivi a nerea@mail.it", "scrivi a nerea chiocciola mail punto it."),
        ("perché è così però città", "perché è così però città."),
    ],
)
def test_what_is_written_short_is_said_whole(written: str, said: str) -> None:
    assert spoken_text(written, "it") == said


@pytest.mark.parametrize(
    ("written", "said"),
    [
        (
            "omg u r so cute!!! *giggles* it costs $12.50 at 18:30, 50% off 😂 See ya",
            "oh my god you are so cute! it costs 12.50 dollars at 18:30, 50 percent off. See ya.",
        ),
        ("Dr. Smith, 25°C & you/me etc.", "Doctor Smith, 25 degrees and you or me et cetera."),
        ("I LOVE the USA, a.b@mail.com", "I love the USA, a dot b at mail dot com."),
    ],
)
def test_an_english_message_keeps_its_digits(written: str, said: str) -> None:
    assert spoken_text(written, "en") == said


@pytest.mark.parametrize(
    "written",
    ["", "   \n", "😊😂❤️", "...", "?!", "*ti guarda negli occhi e sorride*", "https://example.com", "こんにちは amore"],
)
def test_a_message_without_a_word_to_say_or_in_another_alphabet_stays_written(written: str) -> None:
    assert spoken_text(written, "it") is None
    assert spoken_text(written, "en") is None


def test_a_message_that_is_too_long_when_said_stays_written() -> None:
    fits = "a" + " bene" * ((MAX_SPOKEN_CHARS - 2) // 5)
    assert spoken_text(fits, "it") == f"{fits}."
    assert spoken_text(fits + " bene" * 2, "it") is None
    # Short as written, long as said.
    numbers = " ".join(["777777"] * 30)
    assert len(numbers) < MAX_SPOKEN_CHARS
    assert spoken_text(numbers, "it") is None
    assert spoken_text("a " * 20_000, "it") is None


def test_only_signs_that_the_voice_knows_are_left() -> None:
    letters = "ab1 2.,:-/€%°*_()[]'\"!?…😊\nXV+@=x<3;hºè~#|\\"
    chance = random.Random(95)
    for _ in range(3000):
        written = "".join(chance.choice(letters) for _ in range(chance.randint(1, 14)))
        for language, known in (("it", r"[^\W\d_]|[ .,;:!?'-]"), ("en", r"[^\W_]|[ .,;:!?'-]")):
            said = spoken_text(written, "it" if language == "it" else "en")
            if said is not None:
                assert re.fullmatch(f"(?:{known})+", said), ascii(written)
                assert said[-1] in ".!?"
                assert "  " not in said
