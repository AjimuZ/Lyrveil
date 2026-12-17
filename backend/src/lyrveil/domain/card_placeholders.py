"""The `{{char}}` and `{{user}}` placeholders of a card's texts and their rendering in a prompt (ADRs 0047, 0073).

Pure: no database, no setting, no runtime. A card stores its texts with the two placeholders as written; a prompt calls
`render_card` with the character's first name and the user's display name, so the same inputs always give the same
prompt and the stable prefix stays stable (ADR 0031).
"""

import re
from collections.abc import Callable

from pydantic import BaseModel

from lyrveil.domain.card import CharacterCard

CHAR = "{{char}}"
USER = "{{user}}"

# The two placeholders, matched without case and with blanks inside the braces, as writers type them.
_PLACEHOLDER = re.compile(r"\{\{\s*(char|user)\s*\}\}", re.IGNORECASE)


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
