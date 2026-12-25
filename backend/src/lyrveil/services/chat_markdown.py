"""The Markdown of a downloaded chat (docs/operations.md, Downloading a chat): the headings, the days and the messages,
in the interface's two languages. Pure: it reads no database and no clock.

The file must read well as plain text and stay the user's words in a Markdown viewer. So a message keeps its line
breaks, and only what a viewer would take for structure, for HTML or for a link or picture to load is escaped.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum

from lyrveil.context.chat_words import listed
from lyrveil.context.time_context import MONTHS, WEEKDAYS

# What starts a block at the beginning of a line: a heading, a quote, a table, a list, a code fence, the definition of a
# link, or a line that is only dashes, equals signs, asterisks or underscores (a rule, or a heading under its text).
_BLOCK = re.compile(r"#{1,6}(?=\s|$)|>|\||[-+*](?=\s|$)|`{3}|~{3}|\[(?=[^\]]*\]:)|([-=*_])(?=(?:\s*\1)*\s*$)")
_NUMBERED = re.compile(r"(\d{1,9})(?=[.)](?:\s|$))")
# A tag or an address in angle brackets; `<3` stays as it is.
_TAG = re.compile(r"<(?=[A-Za-z/!?])")
_IN_A_NAME = re.compile(r"([\\`*_\[\]<|])")
# Two spaces at the end of a line are Markdown's line break.
_LINE_BREAK = "  \n"


class FileLanguage(StrEnum):
    """The language of the words around the messages, which is the one of the interface."""

    ITALIAN = "it"
    ENGLISH = "en"


@dataclass(frozen=True)
class _Words:
    weekdays: tuple[str, ...]
    months: tuple[str, ...]
    everything: str
    with_character: str
    joined_by: str
    you_are: str
    you: str
    made: str
    private: str
    photo: str
    photo_deleted: str
    voice: str
    voice_unread: str
    empty: str


_WORDS = {
    FileLanguage.ITALIAN: _Words(
        weekdays=WEEKDAYS,
        months=MONTHS,
        everything="Le tue chat",
        with_character="Chat con {name}.",
        joined_by="e",
        you_are="Tu sei {name}.",
        you="Tu",
        made="Scaricato da Lyrveil {date} alle {time}.",
        private="Questo file non è cifrato: chi lo apre può leggere tutto.",
        photo="Foto",
        photo_deleted="Foto eliminata",
        voice="Messaggio vocale, {length}",
        voice_unread="Messaggio vocale, {length}, senza trascrizione",
        empty="Nessun messaggio.",
    ),
    FileLanguage.ENGLISH: _Words(
        weekdays=("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"),
        months=(
            "January",
            "February",
            "March",
            "April",
            "May",
            "June",
            "July",
            "August",
            "September",
            "October",
            "November",
            "December",
        ),
        everything="Your chats",
        with_character="Chat with {name}.",
        joined_by="and",
        you_are="You are {name}.",
        you="You",
        made="Downloaded from Lyrveil on {date} at {time}.",
        private="This file is not encrypted: anyone who opens it can read everything.",
        photo="Photo",
        photo_deleted="Deleted photo",
        voice="Voice message, {length}",
        voice_unread="Voice message, {length}, no transcript",
        empty="No messages.",
    ),
}


def escaped_text(content: str) -> str:
    """Returns the text of a message as Markdown that shows the same words on the same lines."""
    paragraphs: list[list[str]] = [[]]
    for line in content.splitlines():
        bare = line.strip()
        if bare:
            paragraphs[-1].append(_escaped_line(bare))
        elif paragraphs[-1]:
            paragraphs.append([])
    return "\n\n".join(_LINE_BREAK.join(lines) for lines in paragraphs if lines)


def _escaped_line(line: str) -> str:
    safe = _TAG.sub(r"\\<", line.replace("\\", "\\\\")).replace("](", "]\\(")
    if _BLOCK.match(safe):
        return f"\\{safe}"
    return _NUMBERED.sub(r"\1\\", safe, count=1) if _NUMBERED.match(safe) else safe


def escaped_name(name: str) -> str:
    """Returns a name or a title as Markdown on one line."""
    return _IN_A_NAME.sub(r"\\\1", " ".join(name.split()))


def _day(day: date, words: _Words) -> str:
    # With the weekday an Italian date takes no article, which changes on the 1st, the 8th and the 11th.
    return f"{words.weekdays[day.weekday()]} {day.day} {words.months[day.month - 1]} {day.year}"


def file_note(made: datetime, language: FileLanguage) -> str:
    """Returns the paragraph that says when the file was made, a local time, and that it is not encrypted."""
    words = _WORDS[language]
    return f"{words.made.format(date=_day(made.date(), words), time=f'{made:%H:%M}')} {words.private}\n\n"


def everything_heading(language: FileLanguage) -> str:
    """Returns the first heading of the file that holds every chat."""
    return f"# {_WORDS[language].everything}\n\n"


def chat_heading(
    title: str, characters: Sequence[str], persona: str | None, language: FileLanguage, *, level: int
) -> str:
    """Returns the heading of a chat, at `level`, and who is in it: its `characters`, one or more, and the user."""
    words = _WORDS[language]
    who = words.with_character.format(name=listed([escaped_name(name) for name in characters], words.joined_by))
    if persona is not None:
        who += f" {words.you_are.format(name=escaped_name(persona))}"
    return f"{'#' * level} {escaped_name(title)}\n\n{who}\n\n"


def day_heading(day: date, language: FileLanguage, *, level: int) -> str:
    """Returns the heading of a day of messages, such as `## sabato 7 novembre 2026`."""
    return f"{'#' * level} {_day(day, _WORDS[language])}\n\n"


def message_block(
    author: str | None,
    at: datetime,
    content: str,
    photo: bool | None,
    language: FileLanguage,
    *,
    sound_ms: int | None = None,
) -> str:
    """Returns a message: its author, None for a user without a name, its local time and its text. `photo` is None for a
    message without one, else whether the photo still exists; the text is then its caption. `sound_ms` is the length of
    a voice message, whose text is its transcript, and None for a message without a sound."""
    words = _WORDS[language]
    name = words.you if author is None else escaped_name(author)
    parts = [f"**{name}**, {at:%H:%M}"]
    if photo is not None:
        parts.append(f"*{words.photo if photo else words.photo_deleted}*")
    text = escaped_text(content)
    if sound_ms is not None:
        # At least one second, as the chat shows it.
        minutes, seconds = divmod(max(1, round(sound_ms / 1000)), 60)
        label = words.voice if text else words.voice_unread
        parts.append(f"*{label.format(length=f'{minutes}:{seconds:02d}')}*")
    if text:
        parts.append(text)
    return "\n\n".join(parts) + "\n\n"


def no_messages(language: FileLanguage) -> str:
    """Returns the line of a chat in which nothing has been said."""
    return f"{_WORDS[language].empty}\n\n"
