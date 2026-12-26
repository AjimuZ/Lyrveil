"""A Character Card of another application as the text that a new character is written from (ADR 0119): the fields that
are read, how long each part may be, and the signs of prompts, pages and other applications that are taken out of it.

`ai_card` is the word for such a card everywhere in the code, since a `card` alone is Lyrveil's own. Written from the
published specifications: V1 is six texts at the top level, V2 and V3 have them in `data`. Everything here is pure. The
safeguards judge the texts as they were written, before they are cleaned, which is why AiCard keeps them too.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from lyrveil.domain.card_placeholders import CHAR, USER
from lyrveil.policy.allowed import CARD_NOTICES


class Section(StrEnum):
    """The parts of a card that the model reads, in the order of the text: what matters least comes last, since a text
    that does not fit is shortened from its end."""

    NAME = "name"
    TAGS = "tags"
    DESCRIPTION = "description"
    PERSONALITY = "personality"
    SCENARIO = "scenario"
    FIRST_MESSAGE = "first_message"
    EXAMPLES = "examples"


# The longest text of each part, in characters. Nothing is refused for being long: what is over is cut (`cut`).
LIMITS: Mapping[Section, int] = {
    Section.NAME: 200,
    Section.TAGS: 300,
    Section.DESCRIPTION: 16_000,
    Section.PERSONALITY: 3_000,
    Section.SCENARIO: 2_000,
    Section.FIRST_MESSAGE: 2_000,
    Section.EXAMPLES: 3_000,
}
# The longest text of a card, above the sum of its parts so that the user has room to add to it.
MAX_TEXT_CHARS = 30_000
MAX_FIRST_NAME_CHARS = 80

# The field and the title of each part that is one text of the card. The titles are the names of these fields in every
# application that writes cards, so they are English in both languages of the interface.
_FIELDS: Mapping[Section, tuple[str, str]] = {
    Section.DESCRIPTION: ("description", "Description"),
    Section.PERSONALITY: ("personality", "Personality"),
    Section.SCENARIO: ("scenario", "Scenario"),
    Section.FIRST_MESSAGE: ("first_mes", "First message"),
    Section.EXAMPLES: ("mes_example", "Example messages"),
}
_INSTRUCTIONS = ("system_prompt", "post_history_instructions")
_NOTES = "creator_notes"
_GREETINGS = ("alternate_greetings", "group_only_greetings")
SPEC_LOREBOOK = "lorebook_v3"


@dataclass(frozen=True)
class AiCard:
    """A card taken apart. `texts` holds the cleaned and shortened parts that are not empty, name and tags left out.
    `first_name` is what stands for `{{char}}` in them, and `own_names` are the ways in which the card calls its
    character, longest first.

    The rest is as the file has it, for the safeguards: `written` holds the parts of `texts`, the name and the tags,
    `greetings` the other ways to begin a chat, and `unused` the instructions to the model, the notes of the author and
    whatever else speaks of the character. None of the three reaches the model or the user. `lore` holds the entries of
    the card's book (`lore_entries`).
    """

    name: str
    nickname: str
    first_name: str
    own_names: tuple[str, ...]
    tags: str
    texts: Mapping[Section, str]
    shortened: tuple[Section, ...]
    written: Mapping[Section, str]
    greetings: tuple[str, ...]
    unused: tuple[str, ...]
    has_instructions: bool
    has_notes: bool
    lore: tuple[dict[str, Any], ...]


def read_card(raw: Mapping[str, Any]) -> AiCard | None:
    """Returns the card in the JSON object `raw`, or None when it has no name or no text to write a character from.

    Neither `spec` nor `spec_version` decides, since many files have them wrong. A field of another type than the one
    of the specification reads as empty. A lorebook, whose name and description look like those of a V1 card, is none.
    """
    inner = raw.get("data")
    source: Mapping[str, Any] = inner if isinstance(inner, dict) else raw
    if raw.get("spec") == SPEC_LOREBOOK or "entries" in source:
        return None
    written = {section: _text(source, field) for section, (field, _) in _FIELDS.items()}
    name, nickname = (_one_line(clean_text(_text(source, field))) for field in ("name", "nickname"))
    if not name or not any(text.strip() for text in written.values()):
        return None
    shortened: list[Section] = []

    def shorter(section: Section, text: str) -> str:
        kept = cut(text, LIMITS[section])
        if kept != text:
            shortened.append(section)
        return kept

    name, nickname = shorter(Section.NAME, name), cut(nickname, LIMITS[Section.NAME])
    first = first_name(name, nickname)
    tags = _tags(source)
    shown_tags = shorter(Section.TAGS, _one_line(clean_text(", ".join(tags), first)))
    texts = {section: shorter(section, clean_text(text, first)) for section, text in written.items()}
    greetings = [text for field in _GREETINGS for text in _texts(source, field)]
    return AiCard(
        name=name,
        nickname=nickname,
        first_name=first,
        own_names=own_names(name, nickname),
        tags=shown_tags.rstrip(","),
        texts={section: text for section, text in texts.items() if text},
        shortened=tuple(shortened),
        written={
            Section.NAME: f"{_text(source, 'name')}\n{_text(source, 'nickname')}",
            Section.TAGS: "\n".join(tags),
            **written,
        },
        greetings=tuple(text for text in greetings if text.strip()),
        unused=_unused(raw, source),
        has_instructions=any(_text(source, field).strip() for field in _INSTRUCTIONS),
        has_notes=bool(_text(source, _NOTES).strip()),
        lore=lore_entries(source.get("character_book")),
    )


def as_text(card: AiCard) -> str:
    """Returns the text of `card`: what the user reads and corrects, and what the model then writes a character from.
    Its name and its nickname are the lines `Name:` and `Nickname:` at the top."""
    head = [f"Name: {card.name}", *([f"Nickname: {card.nickname}"] if card.nickname else [])]
    blocks = ["\n".join(head), *([f"Tags: {card.tags}"] if card.tags else [])]
    blocks += [f"{_FIELDS[section][1]}:\n{text}" for section, text in card.texts.items()]
    return "\n\n".join(blocks)


_NAME_LINE = re.compile(r"^Name:[ \t]*(.*)$", re.MULTILINE)
_NICKNAME_LINE = re.compile(r"^Nickname:[ \t]*(.*)$", re.MULTILINE)


def written_names(text: str) -> tuple[str, str]:
    """Returns the name and the nickname at the top of `text`, the text of a card as `as_text` writes it and as the user
    may have changed it since. Each is empty when its line is not there: a line further down speaks of anybody."""
    top = text.strip().split("\n\n", 1)[0]
    name, nickname = (pattern.search(top) for pattern in (_NAME_LINE, _NICKNAME_LINE))
    return _one_line(name[1]) if name else "", _one_line(nickname[1]) if nickname else ""


def lore_entries(book: object) -> tuple[dict[str, Any], ...]:
    """Returns the entries of a card's `character_book` that have a text, each with the fields that Lyrveil can use and
    no other. `entries` can be a list, or an object as some applications write it, and the keys one text with commas."""
    entries = book.get("entries") if isinstance(book, dict) else None
    listed = entries.values() if isinstance(entries, dict) else entries if isinstance(entries, list) else ()
    kept = (_lore_entry(entry) for entry in listed if isinstance(entry, dict))
    return tuple(entry for entry in kept if entry["content"].strip())


def _lore_entry(entry: Mapping[str, Any]) -> dict[str, Any]:
    flags = ("enabled", "constant", "selective", "case_sensitive", "use_regex")
    return {
        "keys": _keys(entry, "keys", "key"),
        "secondary_keys": _keys(entry, "secondary_keys", "keysecondary"),
        **{field: _text(entry, field) for field in ("content", "name", "comment")},
        **{field: entry[field] for field in flags if isinstance(entry.get(field), bool)},
        **{field: entry[field] for field in ("priority", "insertion_order") if type(entry.get(field)) in (int, float)},
    }


def _keys(entry: Mapping[str, Any], *fields: str) -> list[str]:
    for field in fields:
        value = entry.get(field)
        keys = value.split(",") if isinstance(value, str) else _texts(entry, field)
        if keys:
            return [key.strip() for key in keys if key.strip()]
    return []


def _text(source: Mapping[str, Any], field: str) -> str:
    value = source.get(field)
    return value if isinstance(value, str) else ""


def _texts(source: Mapping[str, Any], field: str) -> list[str]:
    value = source.get(field)
    return [item for item in value if isinstance(item, str)] if isinstance(value, list) else []


def _tags(source: Mapping[str, Any]) -> list[str]:
    single = _text(source, "tags")
    return [tag for tag in ([single] if single else _texts(source, "tags")) if tag.strip()]


def _unused(raw: Mapping[str, Any], source: Mapping[str, Any]) -> tuple[str, ...]:
    """Returns every text about the character that neither the model nor the user reads: the instructions, the notes in
    each language, the note that some applications write deep in the chat, and the texts that a V2 file repeats at its
    top level, where they differ from those of `data`."""
    found = [_text(source, field) for field in (*_INSTRUCTIONS, _NOTES)]
    notes = source.get("creator_notes_multilingual")
    found += [note for note in notes.values() if isinstance(note, str)] if isinstance(notes, dict) else []
    extensions = source.get("extensions")
    deep = extensions.get("depth_prompt") if isinstance(extensions, dict) else None
    found += [_text(deep, "prompt")] if isinstance(deep, dict) else []
    if source is not raw:
        fields = ("name", "nickname", *(field for field, _ in _FIELDS.values()), *_INSTRUCTIONS, _NOTES)
        found += [_text(raw, field) for field in fields if _text(raw, field) != _text(source, field)]
        found += [text for field in _GREETINGS for text in _texts(raw, field) if text not in _texts(source, field)]
    return tuple(text for text in dict.fromkeys(found) if text.strip())


# The name of a character: authors add to it what the card is about, as in "Mia Rossi - The cold CEO (REDUX)".

_ASIDE = re.compile(r"\([^()]*\)|\[[^\[\]]*\]")
_NAME_END = re.compile(r"\s[-\u2013\u2014]\s|[|(\[]")
_NAME_WORD = re.compile(r"[^\W_](?:[\w.'\u2019-]*[^\W_])?")
# Words before a name that are no name: "The Witch" is called Witch, "Dr. Voss" Voss.
_BEFORE_A_NAME = frozenset(
    {"the", "a", "an", "dr", "mr", "mrs", "ms", "miss", "prof", "professor", "sir", "lady", "lord"}
)


def _plain_name(name: str) -> str:
    """Returns `name` without what stands in brackets and what follows " - " or "|"; the whole of it when nothing else
    is there."""
    return _one_line(_NAME_END.split(_ASIDE.sub(" ", name), maxsplit=1)[0]) or name


def first_name(name: str, nickname: str = "") -> str:
    """Returns the one word that stands for `{{char}}`: the first of the nickname, which says how the character is
    called, or of the name. One word alone never reads as the name of a real person (lyrveil.consistency.likeness)."""
    whole = _plain_name(nickname or name)
    words: list[str] = _NAME_WORD.findall(whole) or [whole]
    called = [word for word in words if word.casefold() not in _BEFORE_A_NAME]
    return (called or words)[0][:MAX_FIRST_NAME_CHARS]


def own_names(name: str, nickname: str = "") -> tuple[str, ...]:
    """Returns the ways in which a card calls its character, longest first: the whole name, the nickname, and the one
    word of `first_name`."""
    whole = _plain_name(name)
    # "Dr. Elena Voss" is Elena Voss too.
    untitled = whole[max(whole.find(first_name(name)), 0) :]
    names = {whole, untitled, _plain_name(nickname), first_name(name, nickname)} - {""}
    return tuple(sorted(names, key=lambda found: (-len(found), found)))


# The text of a card. What is taken out leaves a blank, so that two halves never join into a new sign.

_LINE_END = re.compile(r"\r\n?|[\v\f\x85\u2028\u2029]")
# Control characters, halves of a character that no UTF-8 can hold, and the private characters: two of them stand for
# the placeholders below while a text is cleaned.
_UNREADABLE = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f\ud800-\udfff\ue000-\uf8ff]")
_USER_MARK, _CHAR_MARK = "\ue000", "\ue001"
_MACRO = re.compile(r"\{\{([^{}]*)\}\}")
_OLD_MACRO = re.compile(r"<\s*(user|char|bot)\s*>", re.IGNORECASE)
_CHOICES = frozenset({"random", "pick"})
_PAGE_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_PAGE_BREAK = re.compile(r"<br\s*/?>|</(?:p|div|li|tr|h[1-6])>", re.IGNORECASE)
_PAGE_TAG = re.compile(r"</?[A-Za-z][^<>]{0,300}>")
_LINKED_PICTURE = re.compile(r"!\[[^\[\]\n]*\]\([^()\n]*\)")
# The marks of the prompt formats (lyrveil.prompts.formatter), their halves, and three signs in a row, which open and
# close the card inside its prompt. A card that held one could end the turn of the user.
_PROMPT_MARK = re.compile(
    r"<\|[^<>\n]{0,40}>|<[^<>|\n]{0,40}\|>|<\||\|>|</?s>|\[/?(?:INST|SYSTEM_PROMPT)\]|<{3,}|>{3,}", re.IGNORECASE
)
# How often a text is cleaned over again, for signs written inside other signs. Real cards need two.
_MAX_PASSES = 8


def clean_text(text: str, name: str | None = None) -> str:
    """Returns `text` as the model may read it: no control character, no mark of a prompt format, no page or picture
    code, no macro and no notice to the readers (`without_notices`), large numbers in one piece (`join_thousands`), and
    blanks and empty lines in a row made one.

    `{{user}}` and `<user>` become `{{user}}`; `{{char}}`, `<char>` and `<bot>` become `name`, or `{{char}}` without
    one. A comment macro goes, a random choice becomes its first one, and any other macro goes. Descriptions written as
    lists of attributes are text and stay as they are. Cleaning a clean text changes nothing.
    """
    text = _UNREADABLE.sub(" ", _LINE_END.sub("\n", text))
    for _ in range(_MAX_PASSES):
        cleaned = _cleaned_once(text)
        if cleaned == text:
            break
        text = cleaned
    text = text.replace(_USER_MARK, USER).replace(_CHAR_MARK, CHAR if name is None else name)
    # A name can be the middle of a mark: `[{{char}}]` for a character called INST.
    return _tidy(_PROMPT_MARK.sub(" ", text))


def _cleaned_once(text: str) -> str:
    text = _OLD_MACRO.sub(lambda found: _USER_MARK if found[1].lower() == "user" else _CHAR_MARK, text)
    text = _MACRO.sub(_macro, text)
    # Only up to the last end of a comment, so that openings without an end are not each read to the end of the text.
    commented, end, rest = text.rpartition("-->")
    text = _PAGE_COMMENT.sub(" ", commented + end) + rest
    text = _PROMPT_MARK.sub(" ", _LINKED_PICTURE.sub(" ", text))
    text = _PAGE_TAG.sub(" ", _PAGE_BREAK.sub("\n", text))
    return _tidy(join_thousands(without_notices(text)))


def _macro(found: re.Match[str]) -> str:
    kind, _, rest = found[1].strip().partition(":")
    kind = kind.strip().lower()
    if kind == "user":
        return _USER_MARK
    if kind == "char":
        return _CHAR_MARK
    if kind in _CHOICES:
        # `{{random:a,b}}`, or `{{random::a::b}}` when a choice holds a comma.
        choices = rest[1:].split("::") if rest.startswith(":") else rest.split(",")
        return choices[0].strip() or " "
    return " "


def _tidy(text: str) -> str:
    text = re.sub(r" ?\n ?", "\n", re.sub(r"[^\S\n]+", " ", text))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _one_line(text: str) -> str:
    return " ".join(text.split())


def cut(text: str, limit: int) -> str:
    """Returns the beginning of `text`, at most `limit` characters: up to the end of a paragraph, else of a sentence or
    a line, else of a word, when there is one in its second half."""
    if len(text) <= limit:
        return text
    half = limit // 2
    end = text.rfind("\n\n", half, limit)
    if end < 0:
        end = max((found.end() for found in _SENTENCE_END.finditer(text, half, limit)), default=-1)
    if end < 0:
        end = text.rfind(" ", half, limit)
    return text[: limit if end < 0 else end].rstrip()


_SENTENCE_END = re.compile(r"[.!?\u2026][\"'\u201d\u2019\u00bb*)\]]*(?=\s)|(?=\n)")


# Notices to the readers


def _notice(entry: str) -> str:
    """Returns the pattern of a notice: its words with up to six blanks, signs or plain page tags between them, but no
    end of a sentence. A notice that starts with an age is none after "is" or "am", where it is said of somebody."""
    words = [re.escape(word).replace("'", "['\u2019]?") for word in entry.split()]
    pattern = r"(?:</?\w{1,10}>|[^\w.!?;\r\n]|_){1,6}".join(words)
    if entry.startswith("under "):
        pattern = r"(?<!\bis.)(?<!\bam.)(?<!\bare.)(?<!\bwas.)(?<!['\u2019][sm].)" + pattern
    # Japanese, Chinese and Korean set no blank before the next word.
    return rf"(?<![^\W_]){pattern}(?![^\W_])" if entry[0].isascii() else pattern


_NOTICES = re.compile(
    "|".join(_notice(entry) for entry in sorted(CARD_NOTICES, key=lambda entry: (-len(entry), entry))), re.IGNORECASE
)


def without_notices(text: str) -> str:
    """Returns `text` without the fixed notices to its readers, such as "minors DNI" (CARD_NOTICES of the content
    policy). The rest of the sentence stays, so what it says of a character is still read."""
    return _NOTICES.sub(" ", text)


# Large numbers

_GROUPED = re.compile(r"(?<![\w.,])([1-9]\d{0,2})((?:[.,]\d{3})+)(?!\d|[.,]\d)")
_YEARS = re.compile(
    r"[\s-]*(?:years?|yrs?|y/?o|anni|años|anos|ans|jahre|лет|歳|才|岁|歲|살|세)",
    re.IGNORECASE,
)
_SIZE = re.compile(r"\s*(?:mm|cm|m|km|kg|g|lbs?|pounds|feet|ft|inches|in)(?![^\W_])", re.IGNORECASE)


def join_thousands(text: str) -> str:
    """Returns `text` with "1,000" and "1.000" written as "1000". With its separator, "Age: 1,000" reads as an age of 1
    and every elf would be a child.

    Two numbers in a row, an age beside a height, never become one. The separator stays when a letter touches the last
    digit or a unit of size follows, as in "16,165cm", and between 3 to 17 and 80 to 219. A unit of years after the
    number says that it is one number, whatever it looks like.
    """
    return _GROUPED.sub(_joined, text)


def _joined(found: re.Match[str]) -> str:
    after = found.string[found.end() : found.end() + 16]
    head, groups = found[1], re.split("[.,]", found[2])[1:]
    if not _YEARS.match(after):
        beside_a_height = len(groups) == 1 and 3 <= int(head) <= 17 and 80 <= int(groups[0]) <= 219
        if beside_a_height or after[:1].isalnum() or _SIZE.match(after):
            return found[0]
    return head + "".join(groups)
