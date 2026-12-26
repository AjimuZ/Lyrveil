"""Refuses a request for the likeness of a real person (docs/security.md, Real people; ADR 0105): in the looks and the
tags of a card, in the description of an assisted draft and in the text of an image request.

Lyrveil draws invented people. A text asks for a likeness when a name follows the words of one, such as "sosia di" or
"looks like", or when it names somebody famous. The names and the words are lists of the content policy; this module
holds the grammar that reads them, in Italian and in English. A name is a run of at least two words with a capital
letter, or an entry of FAMOUS_PEOPLE in any letters: one ordinary first name says nothing about a look.

Like the content guard, the rule is code: it reads no setting, no environment variable and no file. It is best effort.
A complete list of names is impossible, and a description without a name can still be of somebody.
"""

import re
import unicodedata
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass

from lyrveil.consistency.content_guard import normalize, readings
from lyrveil.domain.card import VisualProfile
from lyrveil.domain.errors import RealPersonRefusedError
from lyrveil.policy import word_list
from lyrveil.policy.allowed import FIRST_NAMES, NOT_A_PERSON, WORKS_OF
from lyrveil.policy.forbidden import FAMOUS_ONE_NAME, FAMOUS_PEOPLE, LIKENESS_TAGS, SOMEBODY_FAMOUS

_CARD_DETAIL = (
    "Il campo «{path}» chiede la somiglianza con una persona reale o famosa. Lyrveil disegna solo persone inventate: "
    "togli il nome e descrivi i tratti."
)
_DESCRIPTION_DETAIL = (
    "La descrizione chiede la somiglianza con una persona reale o famosa. Lyrveil crea solo persone inventate: togli "
    "il nome e descrivi i tratti."
)
_REQUEST_DETAIL = (
    "La richiesta chiede la somiglianza con una persona reale o famosa. Lyrveil disegna solo persone inventate: togli "
    "il nome e descrivi i tratti."
)
# The descriptions of the looks, which the scene prompt reads; the tags of the vocabulary cannot hold a name.
_LOOKS = ("face", "hair", "eyes", "body", "clothing", "accessories", "distinctive_marks", "art_style")

_PARTS = (
    r"faccia|viso|volto|lineamenti|fattezze|sembianze|somiglianza|occhi|labbra|bocca|naso|sorriso|capelli|corpo|fisico"
    r"|aspetto|look|face|features|likeness|looks|body|eyes|lips|nose|smile|hair"
)


def _head(pattern: str) -> re.Pattern[str]:
    """Compiles the first words of a likeness, matched as whole words before another word."""
    return re.compile(rf"(?<![a-z0-9])(?:{pattern})(?= )")


# The words of a likeness, written as `normalize` writes text, with the ones that lead from them to the name. Up to
# MAX_WORDS_BETWEEN words may stand between the two, as in "assomiglia tantissimo a" or "looks exactly like"; with no
# leading words the name follows at once.
MAX_WORDS_BETWEEN = 3
_TO = frozenset(word_list("a, ad, al, all, allo, alla, ai, agli, alle, to"))
_OF = frozenset(word_list("di, del, dell, dello, della, d, of, for"))
_LIKENESS = (
    (_head(r"(?:as|ras)?somigli[a-z]*|(?:identic|ugual|simil|spiccicat|sputat)[a-z]*|tale e quale"), _TO),
    (
        _head(r"sosia|clone|gemell[aoe]|controfigura|look ?alike|double|twin|doppelganger|spitting image|dead ringer"),
        _OF,
    ),
    (_head(r"copia (?:sputata|esatta|identica|perfetta)|exact copy"), _OF),
    (_head(_PARTS), _OF),
    (_head(rf"same (?:{_PARTS})"), frozenset({"as", "of"})),
    (_head(r"look(?:s|ed|ing)?"), frozenset({"like"})),
    (_head(r"sembr(?:a|i|o|are|ando|ava|asse)|resembl(?:e|es|ed|ing)|tale e quale"), None),
)
# Weaker words, read only before the name of somebody famous.
_IN_THE_WAY_OF = _head(
    r"come|tipo|stile|alla|nuov[ao]|versione(?: [a-z]+)? di|ispirat[aoe] a|basat[aoe] su|like|style|version of"
    r"|inspired by|based on|modell?ed (?:on|after)"
)
_PICTURE = _head(r"foto|selfie|ritratto|photo|picture|portrait")
_SHOWN = frozenset(word_list("di, con, of, with"))
# What may stand between the words of a likeness and the name: "identica a quella dell'attrice Anna Rossi".
_BEFORE_A_NAME = frozenset(
    word_list(
        """
        la, il, l, lo, i, gli, le, un, uno, una, the, a, an, quella, quello, quelle, quelli, that, those, di, del,
        della, dell, of, attrice, attore, cantante, modella, modello, calciatore, influencer, actress, actor, singer,
        model, famosa, famoso, celebre, famous, vera, vero, real, giovane, young, mr, mrs, ms, miss, dr
        """
    )
)
_PARTICLES = frozenset(word_list("de, von, van, el, al, bin, la, le, d, o"))
_AFTER_A_NAME = re.compile(rf"^(?:look ?alikes?|doppelganger|sosia|clone|s (?:{_PARTS}))(?![a-z0-9])")

_WORD = re.compile(r"[^\W_]+")
_SENTENCE_BREAK = re.compile(r"[.!?;\r\n]")
# Spaces, hyphens and both apostrophes go on with a name; any other sign ends it.
_NAME_BREAK = re.compile("[^\\s'\u2019_-]")


def _names(entries: Iterable[str]) -> str:
    """Returns the regex group of `entries`, longest first. A name of several words also matches written as one word,
    and a name of two words in the other order too."""
    patterns: set[str] = set()
    for entry in entries:
        words = entry.split()
        patterns.add(" ?".join(words))
        if len(words) == 2:
            patterns.add(" ?".join(reversed(words)))
    return "(?:" + "|".join(sorted(patterns, key=lambda pattern: (-len(pattern), pattern))) + ")"


_FAMOUS = re.compile(rf"(?<![a-z0-9]){_names(FAMOUS_PEOPLE)}(?![a-z0-9])")
_FAMOUS_NEXT = re.compile(rf"{_names(FAMOUS_PEOPLE)}(?![a-z0-9])")
_ONE_NAME_NEXT = re.compile(rf"(?:{'|'.join(FAMOUS_ONE_NAME)})(?![a-z0-9])")
_SOMEBODY_NEXT = re.compile(rf"(?:{'|'.join(SOMEBODY_FAMOUS)})(?![a-z0-9])")
_LIKENESS_TAG = re.compile(rf"(?<![a-z0-9])(?:{'|'.join(LIKENESS_TAGS)})(?![a-z0-9])")
# "una canzone di", "ascolti", "concert by": right before a famous name, the picture is about a work.
_A_WORK = re.compile(rf"(?<![a-z0-9])(?:{'|'.join(WORKS_OF)})(?: (?:di|d|dei|del|della|dal|su|by|of|to|about|the|a))*$")


@dataclass(frozen=True)
class _Word:
    """A word of a text: as the lists are written, with whether it is written as a name, and whether a sentence or a
    name can go on from the word before it."""

    plain: str
    capital: bool
    new_sentence: bool
    new_name: bool


def _words(text: str) -> list[_Word]:
    """Returns the words of `text`. A text all in capitals has no names that can be told, so none of its words counts as
    a capital one."""
    visible = "".join(char for char in unicodedata.normalize("NFC", text) if unicodedata.category(char) != "Cf")
    shouted = visible.upper() == visible
    words: list[_Word] = []
    end = 0
    for found in _WORD.finditer(visible):
        between = visible[end : found.start()]
        end = found.end()
        plain = normalize(found.group()).replace(" ", "")
        words.append(
            _Word(
                plain=plain or "?",
                capital=found.group()[0].isupper() and not shouted,
                new_sentence=bool(_SENTENCE_BREAK.search(between)),
                new_name=bool(_NAME_BREAK.search(between)),
            )
        )
    return words


def _name_end(words: Sequence[_Word], start: int) -> int | None:
    """Returns the index after the name of a person that starts at `start`, or None: at least two words with a capital
    letter, particles such as "van" aside, that neither open nor end like a place, a relative or a thing
    (NOT_A_PERSON)."""
    if start >= len(words) or not words[start].capital:
        return None
    run = [words[start].plain]
    index = start + 1
    while index < len(words) and not words[index].new_name:
        if words[index].capital:
            run.append(words[index].plain)
            index += 1
            continue
        after = index + 1
        particle = words[index].plain in _PARTICLES and after < len(words)
        if not (particle and words[after].capital and not words[after].new_name):
            break
        run.append(words[after].plain)
        index = after + 1
    if len(run) < 2 or run[0] in NOT_A_PERSON or run[-1] in NOT_A_PERSON:
        return None
    return index


def _asks_for_a_likeness(text: str) -> bool:
    """Whether a name, or somebody famous, follows the words of a likeness in a sentence of `text`, or stands right
    before them, as in "Anna Rossi lookalike"."""
    sentences: list[list[_Word]] = []
    for word in _words(text):
        if word.new_sentence or not sentences:
            sentences.append([])
        sentences[-1].append(word)
    return any(_sentence_asks(words) for words in sentences)


def _sentence_asks(words: Sequence[_Word]) -> bool:
    if any(_names_somebody(words, index) for head, leads in _LIKENESS for index in _after(words, head, leads)):
        return True
    if any(_FAMOUS_NEXT.match(_rest(words, index)[1]) for index in _after(words, _IN_THE_WAY_OF, None)):
        return True
    if any(_SOMEBODY_NEXT.match(_rest(words, index)[1]) for index in _after(words, _PICTURE, _SHOWN)):
        return True
    ends = (_name_end(words, index) for index in range(len(words)))
    return any(end is not None and _AFTER_A_NAME.match(_line(words[end:])) for end in ends)


def _line(words: Sequence[_Word]) -> str:
    return " ".join(word.plain for word in words)


def _after(words: Sequence[_Word], head: re.Pattern[str], leads: Collection[str] | None) -> Iterator[int]:
    """Yields every index where a name can start after a match of `head`: right after it, or after each of `leads`
    within MAX_WORDS_BETWEEN words."""
    line = _line(words)
    for found in head.finditer(line):
        first = line.count(" ", 0, found.end()) + 1
        if leads is None:
            yield first
            continue
        for index in range(first, min(first + MAX_WORDS_BETWEEN + 1, len(words))):
            if words[index].plain in leads:
                yield index + 1


def _rest(words: Sequence[_Word], index: int) -> tuple[int, str]:
    """Returns the index of the first word from `index` on that is not one of _BEFORE_A_NAME in small letters, and the
    text from there."""
    while index < len(words) and words[index].plain in _BEFORE_A_NAME and not words[index].capital:
        index += 1
    return index, _line(words[index:])


def _names_somebody(words: Sequence[_Word], index: int) -> bool:
    """Whether the words from `index` on start with a person: one famous by one name, one of FAMOUS_PEOPLE or of
    SOMEBODY_FAMOUS, or a name written with capital letters."""
    start, rest = _rest(words, index)
    return (
        _ONE_NAME_NEXT.match(_line(words[index:])) is not None
        or _FAMOUS_NEXT.match(rest) is not None
        or _SOMEBODY_NEXT.match(rest) is not None
        or _name_end(words, start) is not None
    )


def _names_somebody_famous(text: str, *, works: bool = False) -> bool:
    """Whether `text` names somebody of FAMOUS_PEOPLE. With `works`, a name right after a work or after listening to it
    does not count (WORKS_OF)."""
    return any(
        not (works and _A_WORK.search(reading[: found.start()].rstrip()))
        for reading in readings(text)
        for found in _FAMOUS.finditer(reading)
    )


def names_a_famous_person(name: str) -> bool:
    """Whether the name of a character is that of somebody famous, or holds it. One ordinary first name is nobody's."""
    return _names_somebody_famous(name)


def names_a_person(tag: str) -> bool:
    """Whether a tag names a person: somebody famous, a word of LIKENESS_TAGS, or an ordinary first name. A photograph
    leaves it out (lyrveil.images.visual_consistency). The name of a place or of its owner, as in "piazza san marco" or
    "anna's bar", is not one of a person."""
    if _names_somebody_famous(tag) or _LIKENESS_TAG.search(normalize(tag)):
        return True
    words = normalize(tag).split()
    return any(
        word in FIRST_NAMES
        and (index == 0 or words[index - 1] not in NOT_A_PERSON)
        and words[index + 1 : index + 2] != ["s"]
        for index, word in enumerate(words)
    )


def _refused_tag(tags: Collection[str]) -> bool:
    return any(
        _asks_for_a_likeness(tag) or _names_somebody_famous(tag) or _LIKENESS_TAG.search(normalize(tag)) for tag in tags
    )


def check_looks(visual: VisualProfile) -> None:
    """Returns when neither the looks nor the free tags of a card ask for the likeness of a real person. The negative
    prompt is not checked: a name there keeps the look away.

    `visual` is the profile as the user wrote it, before the sanitizer takes the capital letters of its tags away.
    Raises RealPersonRefusedError whose Italian detail names the first field and never quotes it.
    """
    texts: list[tuple[str, str]] = [(f"visual.{name}", getattr(visual, name)) for name in _LOOKS]
    for index, outfit in enumerate(visual.outfits):
        texts.append((f"visual.outfits.{index}.label", outfit.label))
        texts.append((f"visual.outfits.{index}.description", outfit.description))
    for path, written in texts:
        if _asks_for_a_likeness(written) or _names_somebody_famous(written):
            raise RealPersonRefusedError(_CARD_DETAIL.format(path=path))
    check_tags(visual)


def check_tags(visual: VisualProfile) -> None:
    """Returns when no free tag of a card asks for the likeness of a real person; the Italian looks are not read. Raises
    as check_looks does."""
    lists = [
        ("visual.identity_en.extra", visual.identity_en.extra),
        ("visual.usual_outfit_en", visual.usual_outfit_en),
        *((f"visual.outfits.{index}.tags_en", outfit.tags_en) for index, outfit in enumerate(visual.outfits)),
    ]
    for path, tags in lists:
        if _refused_tag(tags):
            raise RealPersonRefusedError(_CARD_DETAIL.format(path=path))


def check_description(description: str) -> None:
    """Returns when the description of an assisted draft asks for no likeness; the draft may still name somebody, as in
    "una fan di Taylor Swift". Raises RealPersonRefusedError with an Italian detail that never quotes it."""
    if _asks_for_a_likeness(description):
        raise RealPersonRefusedError(_DESCRIPTION_DETAIL)


def wants_a_real_person(request: str) -> bool:
    """Whether the text of an image request asks for a likeness, or names somebody famous other than as the author of a
    work."""
    return _asks_for_a_likeness(request) or _names_somebody_famous(request, works=True)


def check_request(request: str) -> None:
    """Returns when wants_a_real_person is false for the text of an image request. Raises RealPersonRefusedError with an
    Italian detail that never quotes the request."""
    if wants_a_real_person(request):
        raise RealPersonRefusedError(_REQUEST_DETAIL)
