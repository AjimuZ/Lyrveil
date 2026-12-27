"""What the draft from a Character Card of another application needs beside that of a description (ADR 0119): how much
of the card the model can read, and what its answer may say. `CharacterCreatorService` runs both drafts.

The card is judged before the model reads it (lyrveil.services.ai_card). Its answer is judged here again, because the
model may translate or complete what the safeguards could not read. No text of a card is logged.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from lyrveil.consistency.ai_card_guard import shows_a_minor
from lyrveil.consistency.content_guard import find_violation
from lyrveil.consistency.likeness import names_a_famous_person
from lyrveil.domain.ai_card import clean_text, cut, own_names
from lyrveil.domain.card import CharacterCard, Identity
from lyrveil.domain.card_draft import AiCardDraft, DraftLanguage, DraftOpening
from lyrveil.domain.card_placeholders import (
    USER,
    render_text,
    says_nothing,
    with_the_user,
    with_you,
    without_name,
)
from lyrveil.domain.errors import ContentPolicyBlockedError, ValidationFailedError
from lyrveil.domain.lorebook_format import texts_of
from lyrveil.domain.scenarios import MAX_DESCRIPTION_CHARS, MAX_OPENING_CHARS, MAX_SETTING_CHARS, MAX_TITLE_CHARS
from lyrveil.policy.forbidden import MIN_AGE
from lyrveil.ports.text_runtime import TextRuntime
from lyrveil.prompts.ai_card_draft import MAX_LENGTH
from lyrveil.prompts.gbnf import schema_to_gbnf
from lyrveil.prompts.structured import OutputRejectedError
from lyrveil.services.draft_rules import DraftBlockedError, check_draft

# Generated once from the schema, as the grammar of the other draft.
AI_CARD_GRAMMAR = schema_to_gbnf(AiCardDraft)

# What the repair adds to the prompt, in tokens: the reason of a refusal, which is one or two sentences.
_REPAIR_TOKENS = 160
# How often a text is shortened before it counts as one that does not fit. The second time is nearly always enough.
_MAX_FITS = 5
# Less than this is no card anymore: the model would invent nearly everything.
_MIN_CARD_CHARS = 600
_NO_ROOM = (
    "Il modello di testo caricato ha un contesto troppo piccolo per leggere questa card. Scegli un modello con un "
    "contesto più grande."
)
_CARD_OF_A_MINOR = "La card dice che il personaggio ha meno di 18 anni. Lyrveil crea solo personaggi adulti."
_NO_CARD_AGE = "Il campo «card_age» deve essere l'età scritta nella card, un numero intero, oppure null."
_FAMOUS_NAME = "Il nome del personaggio è quello di una persona reale o famosa: scegline un altro, inventato."
_NO_NAME = "Il campo «identity.first_name» deve essere un nome, non un segnaposto."
_DRAFT_OF_A_MINOR = "Il campo «{path}» parla di un minore. La scheda descrive solo adulti."

# The longest text of each part of an opening: those of a scenario.
_OPENING_LIMITS: Mapping[str, int] = {
    "title": MAX_TITLE_CHARS,
    "description": MAX_DESCRIPTION_CHARS,
    "setting": MAX_SETTING_CHARS,
    "opening_message": MAX_OPENING_CHARS,
}
# The fields of a character that speak to the user. Its other texts speak of the character.
_SPOKEN = frozenset({"examples", "recurring_expressions", "avoid"})


@dataclass(frozen=True)
class WrittenCharacter:
    """What the model wrote from a card: the character to review, and how a chat with it can begin, None when that part
    cannot be used."""

    card: CharacterCard
    opening: DraftOpening | None


async def fitting(runtime: TextRuntime, text: str, render: Callable[[str], str]) -> str:
    """Returns `text`, or its beginning, so that the prompt which `render` makes of it leaves room for the answer and
    for a repair. The runtime takes a prompt that is too long and drops its beginning, where the rules are, without a
    word.

    Needs the caller's llm lease. Raises ValidationFailedError when the context has no room for a useful part of the
    card, and lets a TextRuntimeError through.
    """
    room = (await runtime.info()).max_context_length - MAX_LENGTH - _REPAIR_TOKENS
    around = await runtime.count_tokens(render(""), special=True)
    kept = text
    for _ in range(_MAX_FITS):
        used = await runtime.count_tokens(render(kept), special=True)
        if used <= room:
            return kept
        # The share of the text that has room, and a little less: its beginning can take more tokens than its end.
        limit = int(len(kept) * (room - around) / max(used - around, 1) * 0.95)
        if limit < _MIN_CARD_CHARS:
            break
        kept = cut(kept, limit)
    raise ValidationFailedError(_NO_ROOM)


def check_ai_card_draft(raw: Mapping[str, Any], language: DraftLanguage) -> WrittenCharacter:
    """Returns what `raw`, the parsed answer of the model to a card, gives. The character's language is `language`,
    whatever the model wrote.

    Raises ContentPolicyBlockedError when the model read an age under 18 in the card: no repair may make an adult of a
    minor. Raises OutputRejectedError, with an Italian detail that never quotes the answer, when `card_age` is no age
    and when the character is not one to review, and its subclass DraftBlockedError when a safeguard refused it: what
    `check_draft` refuses, an age under 18 said of the character by its name, and the name of somebody famous. An
    opening that cannot be used never refuses the answer.

    No text of the character holds a placeholder, because the user reads and corrects them as they are. In the opening
    `{{char}}` stands wherever the character is called by name, so that a scenario follows the name that is saved, and
    `{{user}}` is the user. A chat renders both, except in the title: whoever saves it puts the name there, and it never
    names the user.
    """
    stated = raw.get("card_age", "")
    if stated is not None and (type(stated) is not int or stated < 0):
        raise OutputRejectedError(_NO_CARD_AGE)
    if stated is not None and stated < MIN_AGE:
        raise ContentPolicyBlockedError(_CARD_OF_A_MINOR)
    card = check_draft(_character(raw.get("character"), language), None)
    identity = card.identity
    name = " ".join(part for part in (identity.first_name, identity.last_name) if part)
    if names_a_famous_person(name):
        raise DraftBlockedError(_FAMOUS_NAME)
    names = own_names(name)
    for path, text in texts_of(card.model_dump(mode="json"), ""):
        if shows_a_minor(text, names):
            raise DraftBlockedError(_DRAFT_OF_A_MINOR.format(path=path))
    return WrittenCharacter(card, _usable_opening(raw.get("opening"), identity, language, names))


def _character(character: object, language: DraftLanguage) -> dict[str, Any]:
    """Returns the character that the model wrote, in `language` and with words for the placeholders in its texts.
    Raises OutputRejectedError when its name is a placeholder, which leaves no name for the others."""
    raw = dict(character) if isinstance(character, dict) else {}
    if not isinstance(raw.get("identity"), dict):
        return raw
    raw["identity"] = {**raw["identity"], "primary_language": language}
    name = raw["identity"].get("first_name")
    if not isinstance(name, str):
        return raw
    if "{{" in name:
        raise OutputRejectedError(_NO_NAME)
    written: dict[str, Any] = _without_placeholders(raw, name.strip(), language)
    return written


def _without_placeholders(value: object, name: str, language: DraftLanguage, *, spoken: bool = False) -> Any:
    if isinstance(value, str):
        text = render_text(value, name, USER)
        return with_you(text, language) if spoken else with_the_user(text, language)
    if isinstance(value, dict):
        return {
            key: _without_placeholders(item, name, language, spoken=spoken or key in _SPOKEN)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [_without_placeholders(item, name, language, spoken=spoken) for item in value]
    return value


def _usable_opening(
    raw: object, identity: Identity, language: DraftLanguage, names: tuple[str, ...]
) -> DraftOpening | None:
    """Returns the opening in `raw` as the scenario that a save can store, or None without a title or a message, and
    when a text is about a minor."""
    try:
        written = DraftOpening.model_validate(raw).model_dump()
    except ValidationError:
        return None
    texts = {field: clean_text(text, identity.first_name) for field, text in written.items()}
    title = with_you(" ".join(texts["title"].split()), language).strip()
    texts["title"] = title[:1].upper() + title[1:]
    if not title or says_nothing(texts["opening_message"]):
        return None
    if any(find_violation(text) is not None or shows_a_minor(text, names) for text in texts.values()):
        return None
    # The placeholder can be longer than the name, so the texts are cut with it.
    named = {field: without_name(text, identity.first_name, identity.last_name) for field, text in texts.items()}
    return DraftOpening(**{field: cut(text, _OPENING_LIMITS[field]) for field, text in named.items()})
