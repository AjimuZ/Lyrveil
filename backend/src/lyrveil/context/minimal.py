"""Prompt pieces shared by every prompt of a chat: the language names, the end of a sentence and the scenario block.

Since P04.5 lyrveil.context.builder composes the reply prompt and lyrveil.context.blocks renders its blocks; the
structured tasks (extraction, summaries) read the names below too. The user every prompt names is the conversation's
persona, lyrveil.domain.personas.ChatPersona (ADR 0048).
"""

import re
from collections.abc import Mapping

# docs/prompting.md (Language resolution): the supported codes, by the name block 1 writes.
LANGUAGE_NAMES = {"it": "italiano", "en": "inglese", "fr": "francese", "de": "tedesco", "es": "spagnolo"}
NO_GENDER = "non_indicato"

_SENTENCE_END = (".", "!", "?", "…")
_FIRST_SENTENCE = re.compile(r".*?[.!?…](?=\s|$)", re.DOTALL)


def ended(text: str) -> str:
    """Returns `text` with a period, unless it ends a sentence already: every line of a template ends with one."""
    return text if text.endswith(_SENTENCE_END) else f"{text}."


def first_sentence(text: str) -> str:
    """Returns the first sentence of `text` with its spacing collapsed, ending with sentence punctuation."""
    flat = " ".join(text.split())
    match = _FIRST_SENTENCE.match(flat)
    return ended(match.group(0) if match else flat)


def scenario_block(snapshot: Mapping[str, object] | None) -> str:
    """Returns the `Scenario:` block of the stable text for the copy a conversation stored at its start, or "" when it
    started without a scenario or the copy has no description and no setting. Only that one conversation's copy is
    read, so a scenario edited or deleted later, or another chat of the same character, never changes it."""
    if not snapshot:
        return ""
    description = str(snapshot.get("description") or "").strip()
    setting = str(snapshot.get("setting") or "").strip()
    if not description and not setting:
        return ""
    lines = [f"Scenario: {snapshot.get('title') or ''}".strip(), description]
    if setting:
        lines.append(f"Ambientazione: {setting}")
    return "\n".join(line for line in lines if line)
