"""Tells which language the user writes in a chat, from the stop words of the newest messages (ADR 0099).

Pure and deterministic, with the lists of V8 (lyrveil.memory.text, `stop_words`). It answers only when the messages
agree: a short text, a mix of languages or a language without a list gives None. Nothing is changed here; the chat
offers the change and the user accepts it.
"""

import re
from collections import Counter
from collections.abc import Sequence
from functools import cache

from lyrveil.memory.text import normalize, stop_words, supported_languages

# How many of the user's newest messages are read, so a user who changes language is noticed within a few of them.
READ_MESSAGES = 12
# The messages that must show the language, the words that show it in all of them, and how many times more messages it
# must have than any other language.
MIN_MESSAGES = 3
MIN_WORDS = 6
MARGIN = 3

_WORD = re.compile(r"[^\W\d_]+")


@cache
def _own_words(language: str) -> frozenset[str]:
    """Returns the stop words of `language` that no other language's list holds: "la" is Italian, French and Spanish,
    so it tells nothing."""
    others = (stop_words(code) for code in supported_languages() if code != language)
    return stop_words(language).difference(*others)


def _shown_by(message: str) -> tuple[str, int] | None:
    """Returns the language with the most own words in `message` and their number, or None without such a word and when
    two languages are even."""
    words = _WORD.findall(normalize(message))
    counts = {code: sum(1 for word in words if word in _own_words(code)) for code in supported_languages()}
    best = max(counts, key=lambda code: counts[code])
    if counts[best] == 0 or list(counts.values()).count(counts[best]) > 1:
        return None
    return best, counts[best]


def written_language(messages: Sequence[str]) -> str | None:
    """Returns the code of the language the user writes in `messages`, or None when they do not show one clearly.

    Each message counts once, for the language it shows, so one long quotation in another language does not decide. The
    answer needs MIN_MESSAGES messages of the language with MIN_WORDS own words in all, and MARGIN times as many
    messages as any other language has.
    """
    shown: Counter[str] = Counter()
    words: Counter[str] = Counter()
    for message in messages:
        found = _shown_by(message)
        if found is not None:
            shown[found[0]] += 1
            words[found[0]] += found[1]
    if not shown:
        return None
    ranked = shown.most_common(2)
    best, count = ranked[0]
    if count < MIN_MESSAGES or words[best] < MIN_WORDS:
        return None
    if len(ranked) > 1 and count < MARGIN * ranked[1][1]:
        return None
    return best
