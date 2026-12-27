"""The `{{char}}` and `{{user}}` placeholders of a card's texts: their rendering in a prompt (ADRs 0047, 0073), and the
words that stand for them in a new text that no prompt renders (ADR 0119).

Pure: no database, no setting, no runtime. A card stores its texts with the two placeholders as written; a prompt calls
`render_card` with the character's first name and the user's display name, so the same inputs always give the same
prompt and the stable prefix stays stable (ADR 0031).
"""

import re
from collections.abc import Callable, Mapping

from pydantic import BaseModel

from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_draft import DraftLanguage

CHAR = "{{char}}"
USER = "{{user}}"

# The two placeholders, matched without case and with blanks inside the braces, as writers type them.
_PLACEHOLDER = re.compile(r"\{\{\s*(char|user)\s*\}\}", re.IGNORECASE)

_USER = r"\{\{\s*user\s*\}\}"
# The user called by name, which a text can do without: before a sign at the beginning, after a comma or a greeting at
# the end of a phrase.
_CALLED_FIRST = re.compile(rf"^\s*{_USER}\s*[,.:;!?\u2026]+\s*(?=\S)", re.IGNORECASE)
_PHRASE_END = r"(?=\s*(?:[,.:;!?)\u2026]|$))"
_CALLED = re.compile(rf"\s*,\s*{_USER}{_PHRASE_END}", re.IGNORECASE)
_GREETED = re.compile(
    r"\b(ciao|ehi|hey|hi|hello|buongiorno|buonasera|buonanotte|bentornat[oa]|benvenut[oa]|grazie|scusa|"
    rf"good (?:morning|evening|night)|welcome(?: back)?|thanks|thank you|sorry)\s+{_USER}{_PHRASE_END}",
    re.IGNORECASE,
)
# The user anywhere else, with the word that Italian joins to an article and the ending of an English possessive.
_NAMED = re.compile(rf"(?:\b(di|a|da|in|su)\s+)?{_USER}(['\u2019]s\b)?", re.IGNORECASE)
_JOINED: Mapping[str, str] = {"di": "dell'", "a": "all'", "da": "dall'", "in": "nell'", "su": "sull'"}
_SENTENCE_START = re.compile(r"(?:^|[.!?\u2026])\s*$")


def render_text(text: str, first_name: str, user_name: str) -> str:
    """Returns `text` with `{{char}}` replaced by `first_name` and `{{user}}` by `user_name`, both matched without
    case. Nothing else changes, so the same inputs always give the same bytes."""
    if "{{" not in text:
        return text
    return _PLACEHOLDER.sub(lambda match: first_name if match.group(1).lower() == "char" else user_name, text)


def render_card(card: CharacterCard, user_name: str) -> CharacterCard:
    """Returns a copy of `card` whose every text has the two placeholders rendered with the card's first name and
    `user_name`. `card` does not change. The copy is not validated again: a rendered text may be longer than its field
    allows, and the copy only feeds a prompt, never storage."""
    first_name = card.identity.first_name
    return _rendered(card, lambda text: render_text(text, first_name, user_name))


def _rendered[Model: BaseModel](value: Model, render: Callable[[str], str]) -> Model:
    update = {name: _rendered_value(getattr(value, name), render) for name in type(value).model_fields}
    return value.model_copy(update=update)


def _rendered_value(value: object, render: Callable[[str], str]) -> object:
    if isinstance(value, str):
        return render(value)
    if isinstance(value, BaseModel):
        return _rendered(value, render)
    if isinstance(value, list):
        return [_rendered_value(item, render) for item in value]
    return value


def without_name(text: str, first_name: str, last_name: str | None) -> str:
    """Returns `text` with `{{char}}` where the character is called by its first name, or by that and the last one, so
    that the text follows a character that is renamed. A name in lower case stays, because many are ordinary words."""
    if not first_name:
        return text
    whole = re.escape(first_name) + (rf"(?:\s+{re.escape(last_name)}(?!\w))?" if last_name else "")
    return re.sub(rf"(?<![\w{{]){whole}(?!\w)", CHAR, text)


def with_you(text: str, language: DraftLanguage) -> str:
    """Returns `text`, which speaks to the user, without `{{user}}`: where it only calls the user by name the name goes,
    and elsewhere it is "te" or "you"."""
    if "{{" not in text:
        return text
    text = _GREETED.sub(r"\1", _CALLED.sub("", _CALLED_FIRST.sub("", text)))

    def word(found: re.Match[str]) -> str:
        joined = f"{found[1]} " if found[1] else ""
        starts = not joined and _SENTENCE_START.search(text[: found.start()]) is not None
        if language == "it":
            return "Tu" if starts else f"{joined}te"
        you = "your" if found[2] else "you"
        return joined + (you.capitalize() if starts else you)

    return _NAMED.sub(word, text)


def with_the_user(text: str, language: DraftLanguage) -> str:
    """Returns `text`, which speaks of the user, with "l'utente" or "the user" for `{{user}}`."""
    if "{{" not in text:
        return text

    def word(found: re.Match[str]) -> str:
        joined = found[1] or ""
        if language == "it":
            words = f"{_JOINED[joined.lower()]}utente" if joined else "l'utente"
        else:
            words = f"{joined} the user{found[2] or ''}".lstrip()
        starts = joined[:1].isupper() or (not joined and _SENTENCE_START.search(text[: found.start()]) is not None)
        return words[0].upper() + words[1:] if starts else words

    return _NAMED.sub(word, text)


def says_nothing(text: str) -> bool:
    """Returns whether `text` is only placeholders and signs."""
    return not _PLACEHOLDER.sub("", text).strip(" \n,.:;!?\u2026-")
