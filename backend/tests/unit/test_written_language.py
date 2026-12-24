"""T-CON-15: the language the user writes is told from the newest messages, and a short or mixed text says nothing."""

import pytest

from lyrveil.consistency.written_language import MIN_MESSAGES, written_language

ITALIAN = [
    "ciao, come stai?",
    "io oggi sono stato al lavoro fino a tardi, che stanchezza",
    "tu che hai fatto?",
    "ah bello! e poi con chi sei andata?",
]
ENGLISH = [
    "how are you?",
    "i was at work all day and i'm so tired",
    "what did you do?",
    "that sounds nice, who were you with?",
]


@pytest.mark.parametrize(
    ("language", "messages"),
    [
        ("it", ITALIAN),
        ("en", ENGLISH),
        (
            "fr",
            [
                "salut, ça va? moi je suis fatigué",
                "j'ai travaillé toute la journée et je n'ai pas mangé",
                "et toi, tu fais quoi ce soir?",
            ],
        ),
        (
            "de",
            [
                "hallo, wie geht es dir?",
                "ich war heute den ganzen Tag bei der Arbeit und bin müde",
                "das klingt gut, mit wem warst du da?",
            ],
        ),
        (
            "es",
            [
                "hola, yo estoy muy bien",
                "hoy he estado en la playa con mis amigos y ha sido genial, por fin",
                "me gusta mucho el mar pero no sé nadar",
                "qué te gusta hacer por la noche?",
            ],
        ),
    ],
)
def test_the_language_of_an_ordinary_chat_is_told(language: str, messages: list[str]) -> None:
    assert written_language(messages) == language
    # The same messages always give the same answer, in any order.
    assert written_language(messages[::-1]) == language


@pytest.mark.parametrize(
    "messages",
    [
        [],
        ["", "   "],
        ["ciao", "ok", "ahah", "sì", "boh", "certo"],
        ["Buongiorno!", "Tutto bene, grazie", "Pranzo veloce, poi palestra", "Buonanotte"],
        ["123", "...", ":)"],
    ],
)
def test_a_short_text_says_nothing(messages: list[str]) -> None:
    assert written_language(messages) is None


def test_fewer_messages_than_the_minimum_say_nothing_however_long() -> None:
    assert MIN_MESSAGES == 3
    assert written_language([" ".join(ITALIAN), " ".join(ITALIAN)]) is None


def test_a_mix_of_languages_says_nothing() -> None:
    assert written_language(ITALIAN + ENGLISH) is None


def test_a_quotation_in_another_language_does_not_decide() -> None:
    song = "all you need is love, there's nothing you can do that can't be done"
    # One long English message among the Italian ones is one message, whatever its length.
    assert written_language([song, *ITALIAN]) == "it"
    assert written_language([song, *ITALIAN[:2]]) is None


def test_a_language_without_a_list_is_not_taken_for_another() -> None:
    dutch = [
        "hoi, hoe gaat het? ik ben heel moe",
        "ik heb de hele dag gewerkt en niets gegeten",
        "wat heb jij gedaan?",
        "we gaan in het weekend naar zee",
        "dat is leuk, met wie was je daar?",
    ]
    assert written_language(dutch) is None
