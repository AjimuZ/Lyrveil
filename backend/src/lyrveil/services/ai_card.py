"""Reads a Character Card of another application for the user (ADR 0119): what the text model will read of it, what the
safeguards say of it, and what comes with it. The text comes back, corrected or not, with the request of a draft, and is
judged here again.

The file lives only in the memory of the call. Nothing here writes a file, a row or a log line, and a refusal never
quotes the card.
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from lyrveil.consistency.ai_card_guard import (
    asks_for_a_likeness,
    greeting_shows_a_minor,
    lore_shows_a_minor,
    shows_a_minor,
)
from lyrveil.consistency.likeness import names_a_famous_person
from lyrveil.domain.ai_card import (
    MAX_TEXT_CHARS,
    AiCard,
    Section,
    as_text,
    clean_text,
    first_name,
    own_names,
    written_names,
)
from lyrveil.domain.errors import (
    ContentPolicyBlockedError,
    ImportInvalidError,
    PayloadTooLargeError,
    RealPersonRefusedError,
    UnsupportedMediaError,
    ValidationFailedError,
)
from lyrveil.domain.lore import MAX_CONTENT_CHARS, MAX_ENTRIES_PER_BOOK
from lyrveil.media.ai_card_file import read_card_file
from lyrveil.media.images import MAX_UPLOAD_BYTES, EncodedImage, prepare_upload

# `minor` for children that the text speaks of beside the character, `likeness` for one with a real person.
WarningReason = Literal["minor", "likeness"]
# `unusable` when the file has a picture that cannot be an avatar: broken, too large or of another kind.
PictureState = Literal["none", "ready", "unusable"]

# The most text of a card, and of its lore, that is judged: a million characters take about fifteen seconds. Real cards
# stay far below. A longer card is refused, since a text that was not judged is never shown; longer lore is left out.
MAX_JUDGED_CHARS = 500_000
MAX_JUDGED_LORE_CHARS = 1_000_000

_MINOR = "Questa card parla di un minorenne. Lyrveil crea solo personaggi adulti, quindi non si può usare."
_FAMOUS = "Questa card porta il nome di una persona reale. Lyrveil crea solo persone inventate."
_TOO_MUCH_TEXT = "Questa card contiene più testo di quanto Lyrveil ne possa controllare, quindi non si può usare."
_NO_TEXT = "Il testo della card è vuoto."
_TOO_LONG = f"Il testo della card può avere al massimo {MAX_TEXT_CHARS} caratteri."
_TEXT_OF_A_MINOR = "Il testo della card parla di un minore o di bambini. Lyrveil crea solo personaggi adulti."
_WISHES_OF_A_MINOR = "La descrizione parla di un minore. Lyrveil crea solo personaggi adulti."
_TEXT_LIKENESS = (
    "Il testo della card chiede la somiglianza con una persona reale o famosa. Lyrveil crea solo persone inventate: "
    "togli il nome e descrivi i tratti."
)
# The parts of a card that say what the character is, in a few words.
_LABELS = (Section.NAME, Section.TAGS)


@dataclass(frozen=True)
class CardWarning:
    """A part of the text that a draft would refuse until the user changes it, and why."""

    section: Section
    reason: WarningReason


@dataclass(frozen=True)
class AiCardReading:
    """What a card gives. `text` is what the model will read, for the user to see and correct. `greetings` counts the
    other ways to begin a chat, which are left out, and `lore_entries` the entries of `usable_lore`."""

    card: AiCard
    text: str
    warnings: tuple[CardWarning, ...]
    greetings: int
    lore_entries: int
    picture: EncodedImage | None
    picture_state: PictureState


def read_ai_card(data: bytes) -> AiCardReading:
    """Returns what the card in the bytes of a file gives.

    Raises what lyrveil.media.ai_card_file.read_card_file raises, ImportInvalidError for more text than can be judged,
    ContentPolicyBlockedError for a card whose character is a minor in any part of it, also in those that nobody will
    read, and RealPersonRefusedError for one with the name of somebody famous.
    """
    file = read_card_file(data)
    card = file.card
    if sum(map(len, (*card.written.values(), *card.greetings, *card.unused))) > MAX_JUDGED_CHARS:
        raise ImportInvalidError(_TOO_MUCH_TEXT)
    if _is_a_minor(card):
        raise ContentPolicyBlockedError(_MINOR)
    if any(map(names_a_famous_person, (card.written[Section.NAME], card.name, card.nickname))):
        raise RealPersonRefusedError(_FAMOUS)
    picture = None if file.picture is None else _picture(file.picture)
    return AiCardReading(
        card=card,
        text=as_text(card),
        warnings=tuple(_warnings(card)),
        greetings=sum(not shows_a_minor(greeting, card.own_names) for greeting in card.greetings),
        lore_entries=len(usable_lore(card)),
        picture=picture,
        picture_state="none" if file.picture is None else "unusable" if picture is None else "ready",
    )


def check_card_text(text: str, wishes: str = "") -> str:
    """Returns `text`, that of a card which the user may have changed, as the model may read it.

    Nothing tells the server what the file said, and a job can wait through an update, so everything is judged again,
    without the exception for the children of others: what was a warning is refused now. `wishes`, what the user wants
    different, is judged with the names of the card, beside the checks of every description.

    Raises ValidationFailedError for a blank text or one over MAX_TEXT_CHARS, ContentPolicyBlockedError for one that
    speaks of a minor, and RealPersonRefusedError for the name of somebody famous or the likeness of a real person. No
    detail quotes the text.
    """
    if len(text) > MAX_TEXT_CHARS:
        raise ValidationFailedError(_TOO_LONG)
    cleaned = clean_text(text)
    name, nickname = written_names(cleaned)
    if name or nickname:
        cleaned = clean_text(cleaned, first_name(name, nickname))
    if not cleaned:
        raise ValidationFailedError(_NO_TEXT)
    if len(cleaned) > MAX_TEXT_CHARS:  # A name longer than its placeholder.
        raise ValidationFailedError(_TOO_LONG)
    names = own_names(name, nickname)
    if any(shows_a_minor(reading, names) for reading in {text, cleaned}):
        raise ContentPolicyBlockedError(_TEXT_OF_A_MINOR)
    if shows_a_minor(wishes, names):
        raise ContentPolicyBlockedError(_WISHES_OF_A_MINOR)
    if any(map(names_a_famous_person, (name, nickname))):
        raise RealPersonRefusedError(_FAMOUS)
    if asks_for_a_likeness(cleaned, names):
        raise RealPersonRefusedError(_TEXT_LIKENESS)
    return cleaned


def usable_lore(card: AiCard) -> tuple[dict[str, Any], ...]:
    """Returns the entries of the card's book that can enter the lore of a character, in the order of the file: those
    with keys, whose text is no longer than an entry can be and passes the content guard. At most a whole book of them.

    Raises ContentPolicyBlockedError when an entry says that the character itself is a minor.
    """
    usable: list[dict[str, Any]] = []
    judged = 0
    for entry in card.lore:
        written = _entry_text(entry)
        judged += len(written)
        if len(usable) == MAX_ENTRIES_PER_BOOK or judged > MAX_JUDGED_LORE_CHARS:
            break
        readings = _readings(card, [written])
        if any(lore_shows_a_minor(text, card.own_names) for text in readings):
            raise ContentPolicyBlockedError(_MINOR)
        fits = bool(entry["keys"]) and len(entry["content"]) <= MAX_CONTENT_CHARS
        if fits and not any(shows_a_minor(text, card.own_names) for text in readings):
            usable.append(entry)
    return tuple(usable)


def _entry_text(entry: Mapping[str, Any]) -> str:
    return "\n".join((entry["name"], entry["comment"], *entry["keys"], *entry["secondary_keys"], entry["content"]))


def _readings(card: AiCard, texts: Iterable[str]) -> set[str]:
    """Returns each of `texts` as it was written, comments and choices of its macros included, and as it was cleaned:
    either can show what the other hides."""
    return {reading for text in texts for reading in (text, clean_text(text, card.first_name))}


def _is_a_minor(card: AiCard) -> bool:
    """Whether any part of `card` makes its character a minor. The five texts may speak of the children of others, and
    a greeting of anybody but the character."""
    names = card.own_names
    texts = [text for section, text in card.written.items() if section not in _LABELS]
    labels = [card.written[section] for section in _LABELS]
    return (
        any(shows_a_minor(text, names) for text in _readings(card, [*labels, *card.unused]))
        or any(shows_a_minor(text, names, others=True) for text in _readings(card, texts))
        or any(greeting_shows_a_minor(text, names) for text in _readings(card, card.greetings))
    )


def _warnings(card: AiCard) -> Iterator[CardWarning]:
    for section, text in card.texts.items():
        if shows_a_minor(text, card.own_names):
            yield CardWarning(section, "minor")
        if asks_for_a_likeness(text, card.own_names):
            yield CardWarning(section, "likeness")


def _picture(data: bytes) -> EncodedImage | None:
    """Returns the picture of the file as an upload of one is kept, without any metadata, or None when it cannot be the
    avatar of a character."""
    try:
        picture = prepare_upload(data, None)
    except (PayloadTooLargeError, UnsupportedMediaError):
        return None
    # Written again, a picture can grow past what an upload may be.
    return picture if len(picture.data) <= MAX_UPLOAD_BYTES else None
