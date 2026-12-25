"""T-MEM-32, unit half: the user's own words beside a recalled memory (lyrveil.memory.quotes, ADR 0098). Which sentences
of the source messages are quoted, which never are, their size and the line of the prompt."""

from datetime import UTC, datetime, timedelta

import pytest

from lyrveil.memory.quotes import MAX_QUOTE_CHARS, SourceMessage, best_words, render_quote

DAY = datetime(2026, 10, 1, 9, 0, tzinfo=UTC)
QUARREL = "Ha litigato con sua sorella per la casa della nonna."
DOGS = "Ha paura dei cani."


def words(content: str, *messages: str, language: str = "it") -> tuple[str, str] | None:
    """The message, counted from "0", and the words chosen for the memory `content` among `messages`, oldest first."""
    sources = [
        SourceMessage("memory", str(number), message, DAY + timedelta(days=number))
        for number, message in enumerate(messages)
    ]
    found = best_words(content, sources, language)
    return None if found is None else (found[0].message_id, found[1])


def test_the_sentence_closest_to_the_memory_is_quoted_with_the_ones_after_it() -> None:
    message = "Che giornata.\nIeri ho litigato con mia  sorella per la casa della nonna. Non ci parliamo più! E tu?"
    assert words(QUARREL, message) == (
        "0",
        "Ieri ho litigato con mia sorella per la casa della nonna. Non ci parliamo più!",
    )


def test_the_closest_message_wins_and_then_the_newest() -> None:
    bitten = "Ho paura dei cani da quando uno mi ha morso al parco."
    met = "Stamattina ho avuto paura di due cani enormi in piazza."
    assert words(DOGS, bitten, met) == ("1", met)
    assert words(DOGS, bitten, "I cani del vicino hanno abbaiato fino a tardi.") == ("0", bitten)


@pytest.mark.parametrize(
    "message",
    [
        "Sì, tantissimo!",
        "Ho paura dei cani",
        "Lo sai che ho paura dei cani da quando ero piccola?",
        "*si nasconde* ho paura dei cani grandi e neri",
        "ho paura dei cani " + "e di molte altre cose strane " * 6,
    ],
    ids=["shares no word", "adds nothing", "a question", "a gesture", "too long to be whole"],
)
def test_words_that_do_not_help_are_not_quoted(message: str) -> None:
    assert words(DOGS, message) is None
    assert words(DOGS) is None


def test_a_quotation_holds_whole_sentences_within_its_size() -> None:
    first = "Ho paura dei cani da quando uno mi ha morso al parco."
    second = "Era il cane di mio zio, " + "nero " * 20 + "e cattivo."
    third = "Non sono mai più tornata in quella casa."
    assert len(first) + 1 + len(second) > MAX_QUOTE_CHARS >= len(second)
    assert words(DOGS, f"{first} {second} {third}") == ("0", first), "it stops, and never jumps over a sentence"


def test_an_english_memory_brings_english_words() -> None:
    message = "I'm afraid of dogs since one bit my hand."
    assert words("Is afraid of dogs.", message, language="en") == ("0", message)


def test_the_line_names_the_user_and_the_day_and_keeps_one_pair_of_quotes() -> None:
    line = render_quote("Anna", "sabato 7 novembre", "Mi ha detto «mai più» e basta.")
    assert line == '  Parole di Anna, sabato 7 novembre: «Mi ha detto "mai più" e basta.»'
