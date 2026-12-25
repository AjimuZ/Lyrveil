"""T-MSG-22: the Markdown of a downloaded chat shows the words of the messages as they are, in either language."""

from datetime import date, datetime

import pytest

from lyrveil.services.chat_markdown import (
    FileLanguage,
    chat_heading,
    day_heading,
    escaped_text,
    file_note,
    message_block,
)

IT = FileLanguage.ITALIAN
EN = FileLanguage.ENGLISH
AT = datetime(2026, 11, 7, 9, 5)


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ("Ciao <3 *sorride*", "Ciao <3 *sorride*"),
        ("uno\ndue\n\n\n  tre ", "uno  \ndue\n\ntre"),
        ("# sabato", "\\# sabato"),
        ("#ciao", "#ciao"),
        ("- uno", "\\- uno"),
        ("-uno", "-uno"),
        ("---", "\\---"),
        ("1. uno", "1\\. uno"),
        ("1.5 euro", "1.5 euro"),
        ("> cit", "\\> cit"),
        ("```py", "\\```py"),
        ("<img src=x>", "\\<img src=x>"),
        ("![x](http://example.invalid/a.png)", "![x]\\(http://example.invalid/a.png)"),
        ("[x]: http://example.invalid", "\\[x]: http://example.invalid"),
        ("a\\b", "a\\\\b"),
        (" \n ", ""),
    ],
)
def test_only_what_a_viewer_would_read_as_structure_or_load_is_escaped(content: str, expected: str) -> None:
    assert escaped_text(content) == expected


def test_a_message_shows_its_author_its_time_and_the_words_of_its_photo() -> None:
    assert message_block("Alba", AT, "Ciao", None, IT) == "**Alba**, 09:05\n\nCiao\n\n"
    assert message_block("Alba", AT, "Il mare", True, IT) == "**Alba**, 09:05\n\n*Foto*\n\nIl mare\n\n"
    assert message_block(None, AT, "", False, EN) == "**You**, 09:05\n\n*Deleted photo*\n\n"


def test_a_voice_message_shows_its_length_and_whether_it_has_a_transcript() -> None:
    heard = message_block("Marco", AT, "Arrivo", None, IT, sound_ms=12_400)
    assert heard == "**Marco**, 09:05\n\n*Messaggio vocale, 0:12*\n\nArrivo\n\n"
    lost = message_block("Marco", AT, "", None, IT, sound_ms=180_000)
    assert lost == "**Marco**, 09:05\n\n*Messaggio vocale, 3:00, senza trascrizione*\n\n"
    assert "*Voice message, 0:01*" in message_block(None, AT, "Hi", None, EN, sound_ms=300)
    assert "*Voice message, 1:00, no transcript*" in message_block(None, AT, "", None, EN, sound_ms=59_700)


def test_the_headings_follow_the_language_and_the_level() -> None:
    assert chat_heading("Se*ra", ["Alba"], "Marco", IT, level=1) == "# Se\\*ra\n\nChat con Alba. Tu sei Marco.\n\n"
    assert chat_heading("Sera", ["Alba"], None, EN, level=2) == "## Sera\n\nChat with Alba.\n\n"
    group = ["Alba", "Chi*ara"]
    assert chat_heading("Sera", group, None, IT, level=2) == "## Sera\n\nChat con Alba e Chi\\*ara.\n\n"
    assert chat_heading("Sera", group, None, EN, level=2) == "## Sera\n\nChat with Alba and Chi\\*ara.\n\n"
    assert day_heading(date(2026, 11, 7), IT, level=2) == "## sabato 7 novembre 2026\n\n"
    assert day_heading(date(2026, 11, 7), EN, level=3) == "### Saturday 7 November 2026\n\n"
    assert file_note(AT, EN).startswith("Downloaded from Lyrveil on Saturday 7 November 2026 at 09:05. ")
    # "il 8 novembre" would be wrong Italian.
    assert file_note(datetime(2026, 11, 8, 9, 5), IT) == (
        "Scaricato da Lyrveil domenica 8 novembre 2026 alle 09:05. "
        "Questo file non è cifrato: chi lo apre può leggere tutto.\n\n"
    )
