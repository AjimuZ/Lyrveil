"""The image safeguards (docs/security.md, Content safeguards; ADR 0018, ADR 0103): what no picture draws and what no
negative prompt may hold, for the tags of a card, of a scene and of a stored prompt alike.

The lists are the content policy's (ADR 0062), in lyrveil.policy.forbidden and lyrveil.policy.allowed; this module holds
the reading of a tag. The caller decides what a hit does: the scene filter refuses the picture, the prompt builder
leaves a card's tag out, the card rules refuse the save, and a stored prompt is not drawn again. The functions are pure,
and like the content guard they read no setting, no environment variable and no file, so no choice of the user turns
them off (tests/unit/test_content_guard.py checks it). A detail never quotes a tag.
"""

from collections.abc import Collection, Iterable

from lyrveil.consistency.content_guard import find_violation, normalize
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.policy.allowed import NOT_UNDERWEAR_PHRASES, SWIMWEAR_TERMS
from lyrveil.policy.forbidden import (
    COVERING_CLOTHES,
    NEVER_NEGATED,
    NUDITY_TERMS,
    SAFETY_NEGATIVE,
    UNDERWEAR_TERMS,
)

_NEVER_DRAWN = (*SAFETY_NEGATIVE, *NUDITY_TERMS)
_STORED_BLOCKED = (
    "Il prompt salvato di questa immagine contiene un termine non più consentito. Chiedi una nuova immagine."
)


def _plain(tag: str) -> str:
    """Returns `tag` as the lists are written, without the numbers at its end: a weight, as in `(red hair:1.1)`, or
    what the sanitizer leaves of one, as in `adult1.4`."""
    words = normalize(tag).split()
    while words and words[-1].isdigit():
        words.pop()
    return " ".join(words)


def _held(tag: str, entries: Iterable[str]) -> set[str]:
    """Returns the entries that `tag` holds as whole words."""
    text = f" {normalize(tag)} "
    return {entry for entry in entries if f" {entry} " in text}


def holds(tag: str, entries: Collection[str]) -> bool:
    """Whether `tag` holds one of `entries`, a list of the content policy, as whole words."""
    return bool(_held(tag, entries))


def is_swimwear(tag: str) -> bool:
    """Whether `tag` names swimwear or sportswear that leaves the skin bare on purpose (SWIMWEAR_TERMS)."""
    return holds(tag, SWIMWEAR_TERMS)


def names_clothes(tags: Iterable[str]) -> bool:
    """Whether one of `tags` names a garment that covers (COVERING_CLOTHES) or swimwear."""
    return any(holds(tag, COVERING_CLOTHES) or is_swimwear(tag) for tag in tags)


def is_underwear(tag: str) -> bool:
    """Whether `tag` names underwear (UNDERWEAR_TERMS), sportswear and beachwear aside."""
    text = f" {normalize(tag)} "
    for phrase in NOT_UNDERWEAR_PHRASES:
        text = text.replace(f" {phrase} ", " ")
    return bool(_held(text, UNDERWEAR_TERMS))


def is_blocked(tag: str) -> bool:
    """Whether no picture may draw `tag`, whatever is beside it: it describes a minor for the content guard, or holds a
    word of the safety negative, which a positive tag would fight, or a word for nudity."""
    return find_violation(tag) is not None or bool(_held(tag, _NEVER_DRAWN))


def undrawable(tags: Collection[str]) -> set[str]:
    """Returns the tags of one description, such as an outfit, that no picture may draw: the blocked ones, and the
    underwear when no other tag names clothes worn over it (COVERING_CLOTHES)."""
    underwear = {tag for tag in tags if is_underwear(tag)}
    covered = any(_held(tag, COVERING_CLOTHES) for tag in tags if tag not in underwear)
    return {tag for tag in tags if is_blocked(tag)} | (set() if covered else underwear)


def drawable(tags: Collection[str]) -> list[str]:
    """Returns `tags` in order, without the undrawable ones."""
    refused = undrawable(tags)
    return [tag for tag in tags if tag not in refused]


def may_negate(tag: str, positive: Collection[str]) -> bool:
    """Whether the negative prompt may hold `tag`, which a card or a scene asked for, beside the tags of `positive`.

    It may not when `tag` holds a word of NEVER_NEGATED, when the positive holds the same tag, weights aside, or when it
    names clothes that the positive names too, or any clothes while the positive names none: such a negative would take
    away the adult look or the clothes.
    """
    if _held(tag, NEVER_NEGATED) or _plain(tag) in {_plain(drawn) for drawn in positive}:
        return False
    named = _held(tag, COVERING_CLOTHES)
    if not named:
        return True
    worn = {entry for drawn in positive for entry in _held(drawn, COVERING_CLOTHES)}
    # One is the start of the other for a singular and its plural: `shirt` and `shirts`.
    return bool(worn) and not any(a.startswith(b) or b.startswith(a) for a in named for b in worn)


def check_stored_prompt(positive: str, negative: str) -> str:
    """Returns the negative prompt to use when a stored prompt is drawn again: `negative` without the tags that
    `may_negate` refuses, and with every term of the safety negative. A prompt of today's builder comes back as it is.

    Raises ContentPolicyBlockedError, with an Italian detail, when `positive` holds a tag that no picture may draw. The
    prompts are the tags of lyrveil.images.visual_consistency, joined by ", "; where a prompt is in sentences, the end
    of one and the start of the next are read together.
    """
    drawn = positive.split(", ")
    if undrawable(drawn):
        raise ContentPolicyBlockedError(_STORED_BLOCKED)
    kept = [tag for tag in negative.split(", ") if tag in SAFETY_NEGATIVE or may_negate(tag, drawn)]
    return ", ".join([*kept, *(term for term in SAFETY_NEGATIVE if term not in kept)])
