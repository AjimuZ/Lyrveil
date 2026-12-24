"""The rules of a proposal for the card (ADR 0081): the fields a proposal may change, the field and value to suggest for
a memory, and the change of one field.

Everything here is pure: it reads no database and writes nothing. A suggestion only fills the form the user reviews, so
a memory that no rule recognizes gets no field, never a guess.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal

from lyrveil.consistency.checks import fold, read_number
from lyrveil.domain.card import MAX_AGE, CharacterCard
from lyrveil.domain.card_locks import PROTECTED_SLOTS
from lyrveil.domain.errors import ConflictError, ValidationFailedError
from lyrveil.images.sanitizer import sanitize_tag
from lyrveil.images.tags import TagVocabulary
from lyrveil.policy.forbidden import MIN_AGE

Mode = Literal["replace", "append", "add"]
# The card fields a proposal may change, in the order the form lists them. `replace` and `append` both store the text
# the user leaves in the box; `append` only says that the box starts from the text the card has. `add` adds a trait.
PROPOSAL_FIELDS: Mapping[str, Mode] = {
    "identity.first_name": "replace",
    "identity.last_name": "replace",
    "identity.age": "replace",
    "identity.occupation": "replace",
    "identity.setting": "replace",
    "identity.narrative_identity": "append",
    "traits": "add",
    "visual.hair": "append",
    "visual.eyes": "append",
    "visual.face": "append",
    "visual.body": "append",
    "visual.clothing": "append",
    "visual.accessories": "append",
    "visual.distinctive_marks": "append",
}
MAX_SLOT_TAGS = 4
_SINGLE_SLOTS = frozenset({"hair_color", "hair_length", "eye_color", "skin"})

_NOT_A_FIELD = "Questo campo della scheda non si può cambiare da una proposta."
_LOCKED = "Questo campo è bloccato: sbloccalo nella scheda."
_CARD_CHANGED = "La scheda è cambiata nel frattempo: ricontrolla il campo e applica di nuovo."
_EMPTY = "Scrivi il nuovo valore del campo."
_BAD_TAG = "Il tag per le foto non è adatto a questo campo."
_SLOT_FULL = (
    "Le foto usano già 4 tag per questo campo. Togline uno nella scheda, oppure applica senza «Usa anche nelle foto»."
)

# The words of a subject key that name a field. The names are read whole, because "last_name" also holds "name".
_FIRST_NAME = frozenset({"name", "first_name", "nome"})
_LAST_NAME = frozenset({"last_name", "surname", "cognome"})
_AGE = frozenset({"age", "eta", "età"})
_OCCUPATION = frozenset({"job", "occupation", "employer", "work", "profession", "lavoro", "mestiere"})
_SETTING = frozenset({"city", "home", "residence", "setting", "location", "citta", "città", "casa"})
# "character" alone is not here: it is how a subject names the character itself.
_PERSONALITY = frozenset({"personality", "temperament", "trait", "traits", "carattere", "personalita", "personalità"})
_HAIR = frozenset({"hair", "capelli"})
_VISUAL: tuple[tuple[str, frozenset[str]], ...] = (
    ("visual.hair", _HAIR),
    ("visual.eyes", frozenset({"eye", "eyes", "occhi"})),
    ("visual.face", frozenset({"face", "beard", "viso", "barba"})),
    ("visual.body", frozenset({"body", "corpo"})),
    ("visual.clothing", frozenset({"clothing", "clothes", "outfit", "vestiti"})),
    ("visual.accessories", frozenset({"accessory", "accessories", "glasses", "accessori", "occhiali"})),
    ("visual.distinctive_marks", frozenset({"tattoo", "scar", "tatuaggio", "cicatrice"})),
)
_HAIR_SLOTS = frozenset(PROTECTED_SLOTS["hair"])

# "N anni" in the five languages a card can have, folded; the apostrophe is the elision of "trent'anni".
_YEARS = r"(?:anni|years|ans|jahre|anos)"
_AGE_PHRASE = re.compile(rf"(?<!\w)([^\W_]+)(?:\s+{_YEARS}|('){_YEARS})(?!\w)")
# A text with no subject states an age only after a verb: "ha 40 anni" does, "ha lavorato 20 anni" does not.
_STATED_AGE = re.compile(rf"(?<!\w)(?:ha|abbia|avere|is|ist|tiene)\s+[^\W_]+(?:\s+|'){_YEARS}(?!\w)")
_ONLY_AGE = re.compile(rf"\s*[^\W_]+(?:\s+|'){_YEARS}(?:\s+old)?[\s.!]*")
_WORD = re.compile(r"[^\W_]+")
# A memory that says what the character no longer has must not add that tag to the photos.
_NEGATION = re.compile(
    r"(?<!\w)(?:non|senza|no|mai|not|without|never|nicht|kein|keine|keinen|ohne|sans|pas|sin|nunca)(?!\w)|n't(?!\w)"
)
# The same with a verb, such as "si è rasato la barba". It is read only for what a person can take off: a cut gives the
# hair its look, and "ha perso peso" goes with a new body.
_REMOVAL = re.compile(
    r"(?<!\w)(?:(?:rasat|tagliat|tolt|rimoss|pers|smess)[oaie]|rade|toglie|smette|shaved|removed|lost|stopped)(?!\w)"
)
_REMOVABLE = frozenset({"visual.face", "visual.accessories", "visual.distinctive_marks"})


@dataclass(frozen=True)
class Suggestion:
    """What the form starts from: the path of a field of PROPOSAL_FIELDS or None, the text to write, and the photo tag
    that says the same, only with a visual field. `value` is empty for a name or an age that the memory does not state
    clearly."""

    field: str | None
    value: str
    photo_tag: str | None = None


def suggest(
    subject_key: str | None, value_text: str | None, content: str, language: str, vocabulary: TagVocabulary
) -> Suggestion:
    """Returns the suggestion for a memory, by the first rule that fits: the last part of its subject key names the
    field, or its value is an age, or its value is exactly a tag or an Italian alias of `vocabulary`."""
    subject = (subject_key or "").rsplit(".", 1)[-1]
    words = {subject, *subject.split("_")}
    said = value_text or content
    if subject in _LAST_NAME:
        return Suggestion("identity.last_name", value_text or "")
    if subject in _FIRST_NAME:
        return Suggestion("identity.first_name", value_text or "")
    if words & _AGE:
        return Suggestion("identity.age", _age(value_text, content, language, bare=True))
    if words & _OCCUPATION:
        return Suggestion("identity.occupation", said)
    if words & _SETTING:
        return Suggestion("identity.setting", said)
    if words & _PERSONALITY:
        return Suggestion("traits", content)
    if value_text is not None and _ONLY_AGE.fullmatch(fold(value_text)):
        age = _age(value_text, content, language, bare=False)
        if age:
            return Suggestion("identity.age", age)
    if value_text is not None:
        found = _tag(value_text, bool(words & _HAIR), vocabulary)
        if found is not None:
            field, tag = found
            folded = fold(content)
            if _NEGATION.search(folded) or (field in _REMOVABLE and _REMOVAL.search(folded)):
                return Suggestion(field, content)
            return Suggestion(field, value_text, tag)
    for field, names in _VISUAL:
        if words & names:
            return Suggestion(field, content)
    if subject_key is None and _STATED_AGE.search(fold(content)):
        age = _age(None, content, language, bare=False)
        if age:
            return Suggestion("identity.age", age)
    return Suggestion(None, said)


def _age(value_text: str | None, content: str, language: str, *, bare: bool) -> str:
    """Returns the one adult age that the value states or, when it states none, the content; an empty text when there
    is none or more than one. `bare` also reads a number that no word for years follows."""
    for source in (value_text, content):
        if source is None:
            continue
        ages = {number for number in _numbers(fold(source), language, bare) if MIN_AGE <= number <= MAX_AGE}
        if ages:
            return str(ages.pop()) if len(ages) == 1 else ""
    return ""


def _numbers(folded: str, language: str, bare: bool) -> list[int]:
    found = [_elided(match.group(1)) if match.group(2) else match.group(1) for match in _AGE_PHRASE.finditer(folded)]
    if bare:
        found.extend(_WORD.findall(folded))
    return [number for number in (read_number(word, language) for word in found) if number is not None]


def _elided(word: str) -> str:
    """Returns the Italian number that "trent" of "trent'anni" stands for, or `word` when it is none."""
    return next((word + vowel for vowel in "aio" if read_number(word + vowel, "it") is not None), word)


def _tag(value: str, about_hair: bool, vocabulary: TagVocabulary) -> tuple[str, str] | None:
    """Returns the visual field and the tag that `value` names exactly, or None. A single word that names hair counts
    only when the subject is the hair, or a character called "Viola" would get purple hair."""
    word = sanitize_tag(value)
    if not word:
        return None
    for entry in vocabulary.entries:
        if word != entry.tag and word not in (sanitize_tag(alias) for alias in entry.aliases_it):
            continue
        if entry.category in _HAIR_SLOTS and " " not in word and not about_hair:
            continue
        for name, slots in PROTECTED_SLOTS.items():
            if entry.category in slots and f"visual.{name}" in PROPOSAL_FIELDS:
                return f"visual.{name}", entry.tag
    return None


def is_locked(card: CharacterCard, field: str) -> bool:
    """Tells whether `card` locks `field`. Only the visual fields can be locked; a locked trait stops no new trait."""
    section, _, name = field.partition(".")
    return section == "visual" and name in card.visual.locked_fields


def current_text(card: CharacterCard, field: str) -> str | None:
    """Returns the text `card` has in `field`, empty when it has none, and None for the traits, which are a list."""
    if PROPOSAL_FIELDS[field] == "add":
        return None
    section, _, name = field.partition(".")
    value = getattr(getattr(card, section), name)
    return "" if value is None else str(value)


def change_field(
    card: CharacterCard,
    field: str,
    value: str,
    photo_tag: str | None,
    current: str | None,
    vocabulary: TagVocabulary,
) -> dict[str, Any]:
    """Returns `card` as a mapping for `validate_card`, with `value` in `field` and nothing else changed but the photo
    tag. The new text takes the place of the old one; a new trait goes after the others, unlocked, and one the card has
    already is not repeated. `photo_tag` replaces the tag of a slot that holds one and joins a list.

    `current` is the text the user saw in the field; the traits have none and ignore it. Raises ValidationFailedError
    for a field outside PROPOSAL_FIELDS, an empty value, or a tag that does not belong to the field or finds its list
    full, and ConflictError for a locked field or a card whose field no longer holds `current`.
    """
    mode = PROPOSAL_FIELDS.get(field)
    if mode is None:
        raise ValidationFailedError(_NOT_A_FIELD)
    text = value.strip()
    if not text:
        raise ValidationFailedError(_EMPTY)
    if is_locked(card, field):
        raise ConflictError(_LOCKED)
    if mode != "add" and current != current_text(card, field):
        raise ConflictError(_CARD_CHANGED)
    raw = card.model_dump(mode="json")
    section, _, name = field.partition(".")
    if photo_tag is not None:
        _add_photo_tag(raw, section, name, photo_tag, vocabulary)
    if mode == "add":
        if all(trait.description != text for trait in card.traits):
            raw["traits"].append({"category": "main_trait", "description": text, "locked": False})
        return raw
    raw[section][name] = text
    return raw


def _add_photo_tag(raw: dict[str, Any], section: str, name: str, tag: str, vocabulary: TagVocabulary) -> None:
    slots = PROTECTED_SLOTS.get(name, ()) if section == "visual" else ()
    slot = next((slot for slot in slots if vocabulary.contains(slot, tag)), None)
    if slot is None:
        raise ValidationFailedError(_BAD_TAG)
    identity = raw["visual"]["identity_en"]
    if slot in _SINGLE_SLOTS:
        identity[slot] = tag
    elif tag not in identity[slot]:
        if len(identity[slot]) >= MAX_SLOT_TAGS:
            raise ValidationFailedError(_SLOT_FULL)
        identity[slot].append(tag)
