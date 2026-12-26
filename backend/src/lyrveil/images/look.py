"""The look of a character from the scores of a picture (ADR 0116): what is refused, how many people it shows, and the
words of the card, in Italian or English, with their English tags.

The tagging model gives one probability to each tag of its fixed list. `vocabulary/look.v1.json` is the closed list of
the tags that Lyrveil reads, each with its place in that list: what is not there is never proposed, whatever its score.
So no name of a drawn character, no underwear or swimwear and no school uniform can reach a card from a picture, and
neither can the shape of the face, the body, the age or the sex. What refuses a picture is in lyrveil.policy.forbidden
(ADR 0062), and the file only says where the model puts it. The functions are pure: no picture, no log, no setting.
"""

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import groupby
from pathlib import Path
from typing import Any, Literal, get_args

from lyrveil.domain.errors import PictureRefusedError
from lyrveil.policy.forbidden import PICTURE_MINOR_TAGS, PICTURE_REFUSE_AT, PICTURE_REFUSED_RATING

LOOK_VOCABULARY_PATH = Path(__file__).parent / "vocabulary" / "look.v1.json"
# A tag is read from this probability up. It is above 0.2653, where the card of the model finds as many false tags as
# missed ones, because a wrong word costs the user more than a missing one.
PROPOSE_AT = 0.35
# The fields of a card that a picture can fill, in the order of the answer, with the slots of each. `clothing` is the
# usual outfit, whose tags are free ones; the other slots hold tags of the vocabulary of ADR 0035.
LookField = Literal["hair", "eyes", "face", "distinctive_marks", "accessories", "clothing"]
FIELDS: Mapping[LookField, tuple[str, ...]] = {
    "hair": ("hair_color", "hair_length", "hairstyle"),
    "eyes": ("eye_color",),
    "face": ("skin", "face"),
    "distinctive_marks": ("marks",),
    "accessories": ("accessories",),
    "clothing": ("clothing",),
}
OUTFIT_SLOT = "clothing"
# The one slot where the kinds of a tag do not exclude each other: somebody can have two scars.
MARKS_SLOT = "marks"
MAX_SLOT_TAGS = 4
MAX_OUTFIT_TAGS = 8
BOTTOMS = "bottoms"
_UPPER_GROUPS = frozenset({"tops", "knits", "layers", "jackets", "coats"})
# The one garment of the upper body that leaves it bare when nothing is under it.
_VEST = "vest"
# The groups of garments that dress somebody. Without one of them an outfit would be a tie, a cape or a pair of boots.
BODY_GROUPS = _UPPER_GROUPS | {"wholes"}
# The groups whose English words stand before "hair", as in "Long, wavy brown hair with bangs".
_BEFORE_HAIR = ("hair_length", "textures", "disorder")
# What an entry of `hiding` names to keep the colours of the garments out.
_COLOURS = "colours"
# In the Italian name of a garment the colour goes before these words, `mantello nero col cappuccio`: at the end it
# would be that of the hood. Any other name stays whole, `scarpe da ginnastica nere`.
_BEHIND_COLOUR = re.compile(r" (?=(?:a|col|con|della|senza) )")
_RATINGS = ["explicit", "general", "questionable", "sensitive"]
_AND = {"it": "e", "en": "and"}

People = Literal["one", "none", "several"]
LookLanguage = Literal["it", "en"]
# How an Italian noun takes its adjective: masculine or feminine, singular or plural.
Form = Literal["ms", "fs", "mp", "fp"]
Says = Literal["person", "alone", "nobody", "several"]


class LookVocabularyError(Exception):
    """The list of the readable tags breaks one of its rules; it is a packaging fault, never a user error."""


@dataclass(frozen=True)
class Mark:
    """A tag of the model that proposes no word. `index` is its place in the outputs. `says` is what it tells of the
    people of the picture, and `hides` names the fields, slots, groups and entries it keeps out when it is read."""

    index: int
    name: str
    says: Says | None = None
    hides: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Rival:
    """A tag of the model that the card has no word for, such as `pink_eyes`. When it has the highest score of its
    `group`, the group proposes nothing: the best of the others would be a wrong word."""

    index: int
    name: str
    group: str


@dataclass(frozen=True)
class LookEntry:
    """A tag of the model with what it proposes: the English `tag` of the card and the words of a text.

    `line` goes from the most generic tag of its family down to this one: `shoes`, `boots`, `knee_boots`. The entries of
    a `group` exclude each other, except the marks. Side by side the highest score wins, and a kind goes before what it
    is a kind of, whose tag comes with it. `hides` names the entries of its slot that it already says. `covers` names
    the groups and the garments that a garment stands in place of, by the rule of `_worn`. `form` is the Italian form of
    a garment, whose family can have a colour.
    """

    index: int
    name: str
    group: str
    line: tuple[str, ...]
    tag: str
    it: str
    en: str
    hides: frozenset[str] = frozenset()
    covers: frozenset[str] = frozenset()
    form: Form | None = None

    @property
    def family(self) -> str:
        return self.line[0]


@dataclass(frozen=True)
class Colour:
    """A colour or a pattern of a garment: its English word and the four forms of the Italian adjective."""

    name: str
    forms: Mapping[Form, str]


@dataclass(frozen=True)
class ColouredGarment:
    """A tag of the model that joins a colour and a kind of garment, such as `white_shirt`."""

    index: int
    name: str
    colour: Colour
    family: str


@dataclass(frozen=True)
class LookVocabulary:
    """The parsed file. `outputs` is the number of scores that the model of the list gives. `groups` holds, for each
    slot, its groups in the order of a text, and `plurals`, for a group of marks, the noun of two of them in each
    language."""

    outputs: int
    groups: Mapping[str, tuple[str, ...]]
    plurals: Mapping[str, Mapping[LookLanguage, str]]
    ratings: tuple[Mark, ...]
    refused: tuple[Mark, ...]
    people: tuple[Mark, ...]
    hiding: tuple[Mark, ...]
    rivals: tuple[Rival, ...]
    entries: tuple[LookEntry, ...]
    coloured: tuple[ColouredGarment, ...]
    # The entries of each group, in file order.
    by_group: Mapping[str, tuple[LookEntry, ...]] = field(init=False)

    def __post_init__(self) -> None:
        grouped: dict[str, list[LookEntry]] = {}
        for entry in self.entries:
            grouped.setdefault(entry.group, []).append(entry)
        object.__setattr__(self, "by_group", {name: tuple(entries) for name, entries in grouped.items()})


@dataclass(frozen=True)
class Look:
    """What a picture proposes. `texts` has a sentence for each field that was read, in the order of FIELDS, and `tags`
    the tags of each slot that has one. Both are empty unless the picture shows one person."""

    people: People
    texts: Mapping[LookField, str]
    tags: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class _Found:
    group: str
    tag: str
    words: str
    score: float


def _marks(document: Mapping[str, Any], section: str) -> tuple[Mark, ...]:
    return tuple(
        Mark(item["index"], item["name"], item.get("says"), frozenset(item.get("hides", ())))
        for item in document[section]
    )


def _entries(document: Mapping[str, Any]) -> tuple[LookEntry, ...]:
    parents = {item["name"]: item.get("kind_of") for item in (*document["look"], *document["garments"])}
    look = [
        LookEntry(
            index=item["index"],
            name=item["name"],
            group=item["group"],
            line=_line(item["name"], parents),
            tag=item["tag"],
            it=item["it"],
            en=item["en"],
            hides=frozenset(item.get("hides", ())),
        )
        for item in document["look"]
    ]
    garments = [
        LookEntry(
            index=item["index"],
            name=item["name"],
            group=item["group"],
            line=_line(item["name"], parents),
            tag=item["name"].replace("_", " "),
            it=item["it"],
            en=item.get("en", item["name"].replace("_", " ")),
            covers=frozenset(item.get("covers", ())),
            form=item["form"],
        )
        for item in document["garments"]
    ]
    return (*look, *garments)


def _line(name: str, parents: Mapping[str, str | None]) -> tuple[str, ...]:
    """Returns the `line` of the entry `name`. Raises KeyError for a kind of something that is not in the file."""
    line = [name]
    while (parent := parents[line[0]]) is not None:
        if parent in line:
            raise LookVocabularyError(f"{name!r} is a kind of itself")
        line.insert(0, parent)
    return tuple(line)


def _check(vocabulary: LookVocabulary) -> None:
    """Raises LookVocabularyError for a place outside the outputs or used twice, a rating or a sign of a child of the
    content policy without its place, a group that no slot or two slots hold, a value outside the closed ones, a kind of
    something in another group, a name that means nothing where one is hidden or covered, a coloured garment without its
    plain one, and a mark whose words do not start with the noun of its kind."""
    entries, coloured = vocabulary.entries, vocabulary.coloured
    marks = (*vocabulary.ratings, *vocabulary.refused, *vocabulary.people, *vocabulary.hiding)
    listed: tuple[Mark | Rival | LookEntry | ColouredGarment, ...] = (*marks, *vocabulary.rivals, *entries, *coloured)
    places = [(item.index, item.name) for item in listed]
    for index, name in places:
        # bool is an int in Python, so it is excluded by name.
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < vocabulary.outputs:
            raise LookVocabularyError(f"{name!r} has no place in the outputs of the model")
    if len({index for index, _ in places}) != len(places) or len({name for _, name in places}) != len(places):
        raise LookVocabularyError("a tag of the model is listed twice")
    if sorted(mark.name for mark in vocabulary.ratings) != _RATINGS:
        raise LookVocabularyError("the four ratings are needed")
    # The policy decides what refuses a picture. A file that lost one of its names would let that sign through.
    if {mark.name for mark in vocabulary.refused} != set(PICTURE_MINOR_TAGS):
        raise LookVocabularyError("the signs of a child are not those of the content policy")
    if any(mark.says not in get_args(Says) for mark in vocabulary.people):
        raise LookVocabularyError("a tag about the people says nothing")

    slots = {slot for of_field in FIELDS.values() for slot in of_field}
    slot_of = {group: slot for slot, of_slot in vocabulary.groups.items() for group in of_slot}
    if set(vocabulary.groups) != slots or len(slot_of) != sum(map(len, vocabulary.groups.values())):
        raise LookVocabularyError("each slot of the card needs its own groups")
    if {entry.group for entry in entries} != set(slot_of):
        raise LookVocabularyError("a group has no entry, or an entry has no group")
    if any(rival.group not in slot_of for rival in vocabulary.rivals):
        raise LookVocabularyError("a rival has no group")
    if any((entry.form in get_args(Form)) != (slot_of[entry.group] == OUTFIT_SLOT) for entry in entries):
        raise LookVocabularyError("a garment, and nothing else, needs its form")
    by_name = {entry.name: entry for entry in entries}
    if any(by_name[name].group != entry.group for entry in entries for name in entry.line):
        raise LookVocabularyError("a tag is a kind of one in another group")
    if set(by_name) & {*slot_of, *slots, *FIELDS, _COLOURS}:
        raise LookVocabularyError("a tag has the name of a group, a slot or a field")
    hidden = {name for mark in vocabulary.hiding for name in mark.hides}
    if not hidden <= {*by_name, *slot_of, *slots, *FIELDS, _COLOURS} or not all(m.hides for m in vocabulary.hiding):
        raise LookVocabularyError("a tag hides something that is not in the file")
    of_slot = {(slot_of[entry.group], entry.name) for entry in entries}
    if any((slot_of[entry.group], name) not in of_slot for entry in entries for name in entry.hides):
        raise LookVocabularyError("a tag hides something that is not in its slot")
    worn = {name for slot, name in of_slot if slot == OUTFIT_SLOT} | set(vocabulary.groups[OUTFIT_SLOT])
    if any(not entry.covers <= worn for entry in entries):
        raise LookVocabularyError("a garment covers something that is no garment")
    if not {item.family for item in coloured} <= {entry.family for entry in entries if entry.form is not None}:
        raise LookVocabularyError("a coloured garment has no plain one")
    for entry in entries:
        if len(entry.line) > 1 and slot_of[entry.group] == MARKS_SLOT:
            noun, many = by_name[entry.family], vocabulary.plurals.get(entry.group, {})
            if set(many) != set(get_args(LookLanguage)):
                raise LookVocabularyError("a kind of mark has no plural")
            if not entry.it.startswith(f"{noun.it} ") or not entry.en.startswith(f"{noun.en} "):
                raise LookVocabularyError("the words of a mark do not start with its noun")


def parse_look_vocabulary(document: object) -> LookVocabulary:
    """Returns the vocabulary of a parsed file. Raises LookVocabularyError for a missing or wrong field and for the
    rules of `_check`. tests/unit/test_look_vocabulary.py checks that a card and a picture accept every tag."""
    if not isinstance(document, dict) or document.get("version") != 1:
        raise LookVocabularyError("the list of the readable tags needs version 1")
    try:
        colours = {
            item["name"]: Colour(item["name"], {form: item[form] for form in get_args(Form)})
            for item in document["colours"]
        }
        vocabulary = LookVocabulary(
            outputs=document["model"]["outputs"],
            groups={slot: tuple(groups) for slot, groups in document["groups"].items()},
            plurals=document["plurals"],
            ratings=_marks(document, "ratings"),
            refused=_marks(document, "refused"),
            people=_marks(document, "people"),
            hiding=_marks(document, "hiding"),
            rivals=tuple(Rival(item["index"], item["name"], item["group"]) for item in document["rivals"]),
            entries=_entries(document),
            coloured=tuple(
                ColouredGarment(item["index"], item["name"], colours[item["colour"]], item["garment"])
                for item in document["coloured"]
            ),
        )
    except (KeyError, TypeError, AttributeError) as error:
        raise LookVocabularyError("a field of the list of the readable tags is missing or wrong") from error
    _check(vocabulary)
    return vocabulary


@lru_cache(maxsize=1)
def load_look_vocabulary() -> LookVocabulary:
    """Returns the packaged list, read once. Raises LookVocabularyError when the file is invalid."""
    return parse_look_vocabulary(json.loads(LOOK_VOCABULARY_PATH.read_text(encoding="utf-8")))


def read_look(scores: Sequence[float], language: LookLanguage, vocabulary: LookVocabulary | None = None) -> Look:
    """Returns what the picture with `scores`, all the outputs of the model in order, proposes for a card, with the
    texts in `language`. `vocabulary` defaults to the packaged one.

    A field that nothing was read for is left out. Raises PictureRefusedError for an explicit picture or one that shows
    a child, and ValueError when the number of the scores is not that of the model of the list.
    """
    known = vocabulary or load_look_vocabulary()
    if len(scores) != known.outputs:
        raise ValueError(f"the list of the tags has {known.outputs} places, not {len(scores)}")
    _refuse(scores, known)
    people = _people(scores, known)
    if people != "one":
        return Look(people, {}, {})

    seen = _entry_scores(scores, known)
    hidden = {name for mark in known.hiding if scores[mark.index] >= PROPOSE_AT for name in mark.hides}
    colours = {} if _COLOURS in hidden else _garment_colours(scores, known)
    texts: dict[LookField, str] = {}
    tags: dict[str, tuple[str, ...]] = {}
    for name, slots in FIELDS.items():
        found: list[_Found] = []
        for slot in slots:
            if hidden & {name, slot}:
                continue
            read = _slot(slot, known, seen, colours, hidden, language)
            if read:
                # Two tags of the model can propose the same one of the card.
                tags[slot] = tuple(dict.fromkeys(item.tag for item in read))
                found += read
        if found:
            if name == "hair":
                texts[name] = _hair(found, language)
            elif name == "distinctive_marks":
                texts[name] = _sentence(_marks_words(found, known, language))
            else:
                texts[name] = _sentence(item.words for item in found)
    return Look(people, texts, tags)


def _refuse(scores: Sequence[float], known: LookVocabulary) -> None:
    if max(known.ratings, key=lambda mark: scores[mark.index]).name == PICTURE_REFUSED_RATING:
        raise PictureRefusedError
    if any(scores[mark.index] >= PICTURE_REFUSE_AT for mark in known.refused):
        raise PictureRefusedError


def _people(scores: Sequence[float], known: LookVocabulary) -> People:
    """Returns how many people the picture shows. A sheet with several views of one character has the tag `solo`, which
    therefore decides against what tells of more than one, but only when its score is at least as high: that of the best
    tag that counts several, or of the second of two different persons, such as `1girl` with `1boy`."""
    said: dict[Says, list[float]] = {says: [] for says in get_args(Says)}
    for mark in known.people:
        if mark.says is not None and scores[mark.index] >= PROPOSE_AT:
            said[mark.says].append(scores[mark.index])
    persons = sorted(said["person"], reverse=True)
    if max([*said["several"], *persons[1:]], default=0.0) > max(said["alone"], default=0.0):
        return "several"
    # An animal alone is `solo` too.
    return "one" if persons or (said["alone"] and not said["nobody"]) else "none"


def _entry_scores(scores: Sequence[float], known: LookVocabulary) -> dict[str, float]:
    """Returns the score of each entry and of each rival, by name. A plain garment has that of its best colour when it
    is higher, since a white shirt is a shirt."""
    seen = {entry.name: scores[entry.index] for entry in known.entries}
    seen |= {rival.name: scores[rival.index] for rival in known.rivals}
    for item in known.coloured:
        seen[item.family] = max(seen[item.family], scores[item.index])
    return seen


def _garment_colours(scores: Sequence[float], known: LookVocabulary) -> dict[str, Colour]:
    """Returns the colour of each kind of garment, by its plain name: the one with the highest score."""
    read = sorted((item for item in known.coloured if scores[item.index] >= PROPOSE_AT), key=lambda c: scores[c.index])
    return {item.family: item.colour for item in read}


def _slot(
    slot: str,
    known: LookVocabulary,
    seen: Mapping[str, float],
    colours: Mapping[str, Colour],
    hidden: set[str],
    language: LookLanguage,
) -> list[_Found]:
    """Returns what is proposed for `slot`, in the order of its groups: one entry at most for each group, and for the
    marks each one that was read. When there are too many, those with the lowest scores are left out, and in an outfit
    the details, such as a tie, before the garments that dress somebody."""
    if slot == OUTFIT_SLOT:
        hidden = _worn(known, seen, hidden)
    chosen = _chosen(slot, known, seen, hidden)
    said = {name for entry in chosen for name in entry.hides}
    if said:
        chosen = _chosen(slot, known, seen, hidden | said)
    if slot == OUTFIT_SLOT and not any(entry.group in BODY_GROUPS for entry in chosen):
        return []
    found: list[_Found] = []
    for entry in chosen:
        # The model gives a colour to the plain garment only, `white_shirt`, and names the kind beside it, `t-shirt`. It
        # is one garment, so the kind takes the colour, unless something else stands in place of the plain one.
        colour = None if entry.family in hidden else colours.get(entry.family)
        tag, english, italian = entry_words(entry, colour)
        # A sure hat that may be of straw is a sure hat. Two marks of a kind are two things, each with its own score.
        score = seen[entry.name] if slot == MARKS_SLOT else max(seen[name] for name in entry.line)
        found.append(_Found(entry.group, tag, italian if language == "it" else english, score))
    limit = MAX_OUTFIT_TAGS if slot == OUTFIT_SLOT else MAX_SLOT_TAGS
    dressing = BODY_GROUPS | {BOTTOMS}
    surest = sorted(range(len(found)), key=lambda n: (found[n].group in dressing, found[n].score), reverse=True)
    kept = surest[:limit]
    return [item for place, item in enumerate(found) if place in kept]


def _worn(known: LookVocabulary, seen: Mapping[str, float], hidden: set[str]) -> set[str]:
    """Returns `hidden` with the garments that are not worn beside another one.

    A garment that would be proposed takes away what it covers, except what has a higher score. It goes itself when such
    surer clothes are enough without it: for a robe or a sweater vest one that it covers, and for a garment that covers
    the bottoms, such as a dress or a suit, one of the upper body, other than a vest, with one of the bottoms. While it
    stays no bottoms are worn with it, whatever their score, so nobody is left without a dress and without a skirt.
    """
    out = set(hidden)
    groups = known.groups[OUTFIT_SLOT]
    for group in groups:
        while (entry := _best(_read(group, known, seen, out), seen)) is not None and entry.covers:
            kinds = {
                other.name
                for other in known.by_group[group]
                if other.family == entry.family and other.covers == entry.covers
            }
            # A sure dress that may be a wedding dress is a sure dress.
            score = max(seen[name] for name in kinds)
            read = [other for beside in groups for other in _read(beside, known, seen, out) if seen[other.name] > score]
            surer = {name for other in read for name in (other.name, other.group)}
            if BOTTOMS in entry.covers:
                upper = [_best(_read(beside, known, seen, out), seen) for beside in _UPPER_GROUPS]
                enough = BOTTOMS in surer and any(
                    other is not None and _VEST not in other.line and max(seen[name] for name in other.line) > score
                    for other in upper
                )
            else:
                enough = not surer.isdisjoint(entry.covers)
            if not enough:
                out |= entry.covers - (surer - {BOTTOMS})
                break
            out |= kinds
    return out


def _chosen(slot: str, known: LookVocabulary, seen: Mapping[str, float], hidden: set[str]) -> list[LookEntry]:
    """Returns the entries of `slot` that win in their groups, by the rules of LookEntry and Rival."""
    chosen: list[LookEntry] = []
    for group in known.groups[slot]:
        read = _read(group, known, seen, hidden)
        rival = max((seen[item.name] for item in known.rivals if item.group == group), default=0.0)
        if not read or rival > max(seen[entry.name] for entry in read):
            continue
        if slot == MARKS_SLOT:
            chosen += [entry for entry in read if not any(entry.name in other.line[:-1] for other in read)]
        elif (best := _best(read, seen)) is not None:
            chosen.append(best)
    return chosen


def _read(group: str, known: LookVocabulary, seen: Mapping[str, float], hidden: set[str]) -> list[LookEntry]:
    """Returns the entries of `group` that the picture shows and nothing hides."""
    if group in hidden:
        return []
    return [entry for entry in known.by_group[group] if seen[entry.name] >= PROPOSE_AT and entry.name not in hidden]


def _best(read: Sequence[LookEntry], seen: Mapping[str, float]) -> LookEntry | None:
    """Returns the one of `read`, entries of one group, that is proposed. From the generic tags to the specific ones, it
    follows at each step the branch that holds the highest score."""
    best: LookEntry | None = None
    line: tuple[str, ...] = ()
    while below := [entry for entry in read if entry.line[: len(line)] == line and entry.line != line]:
        line = max(below, key=lambda entry: seen[entry.name]).line[: len(line) + 1]
        best = next((entry for entry in read if entry.line == line), best)
    return best


def entry_words(entry: LookEntry, colour: Colour | None = None) -> tuple[str, str, str]:
    """Returns the tag of the card, the English words and the Italian words of `entry`, a garment when `colour` is not
    None. The tag keeps the name that the model gives to the garment, also where the English words differ."""
    if colour is None or entry.form is None:
        return entry.tag, entry.en, entry.it
    noun, *rest = _BEHIND_COLOUR.split(entry.it, maxsplit=1)
    italian = " ".join((noun, colour.forms[entry.form], *rest))
    return f"{colour.name} {entry.tag}", f"{colour.name} {entry.en}", italian


def _sentence(words: Iterable[str]) -> str:
    text = ", ".join(words)
    return f"{text[:1].upper()}{text[1:]}."


def _marks_words(found: Sequence[_Found], known: LookVocabulary, language: LookLanguage) -> Iterable[str]:
    """Returns the words of the marks, where two of a kind share their noun: `cicatrici sulla guancia e sul braccio`."""
    for group, marks in groupby(found, key=lambda item: item.group):
        words = [item.words for item in marks]
        if len(words) > 1:
            root = next(entry for entry in known.by_group[group] if entry.name == entry.family)
            noun = root.it if language == "it" else root.en
            *before, last = [text.removeprefix(noun).strip() for text in words]
            words = [f"{known.plurals[group][language]} {', '.join(before)} {_AND[language]} {last}"]
        yield from words


def _hair(found: Sequence[_Found], language: LookLanguage) -> str:
    """Returns the sentence about the hair: `Capelli castani, lunghi, mossi, con frangia.`, `Long, wavy brown hair with
    bangs.`"""
    if language == "it":
        return f"Capelli {', '.join(item.words for item in found)}."
    before = ", ".join(item.words for group in _BEFORE_HAIR for item in found if item.group == group)
    colour = "".join(item.words for item in found if item.group == "hair_color")
    after = ", ".join(item.words for item in found if item.group not in (*_BEFORE_HAIR, "hair_color"))
    return _sentence([" ".join(part for part in (before, colour, "hair", after) if part)])
