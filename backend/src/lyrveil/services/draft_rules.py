"""Judges what the text model wrote for a character, as the drafts of a description and of a card of another application
share it: the shape of CharacterDraft, then the rules of every card."""

from typing import Any

from pydantic import ValidationError

from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_draft import CharacterDraft, draft_to_raw_card
from lyrveil.domain.card_locks import keep_locked
from lyrveil.domain.errors import ContentPolicyBlockedError, ValidationFailedError
from lyrveil.prompts.structured import OutputRejectedError
from lyrveil.services.card_rules import describe_error, validate_card


class DraftBlockedError(OutputRejectedError):
    """The content guard refused the text of a draft's card. `detail` is the guard's Italian reason."""


def check_draft(raw: dict[str, Any], base: CharacterCard | None) -> CharacterCard:
    """Returns the card that `raw`, a parsed draft output, proposes over `base` (None for a new character), with what
    `base` locks kept.

    Raises OutputRejectedError with an Italian detail that names fields, never values, when the draft or its card is
    invalid (an age under 18 among them), and its subclass DraftBlockedError when the content guard refused the card's
    text. The draft job's validation and the gpu level's T-GPU-05 both judge outputs here.
    """
    try:
        draft = CharacterDraft.model_validate(raw)
    except ValidationError as error:
        raise OutputRejectedError(describe_error(error)) from None
    try:
        card = validate_card(draft_to_raw_card(draft, base))
    except ValidationFailedError as error:
        raise OutputRejectedError(error.detail) from None
    except ContentPolicyBlockedError as error:
        raise DraftBlockedError(error.detail) from None
    return card if base is None else keep_locked(base, card)
