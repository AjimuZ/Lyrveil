"""The user's own words beside a recalled memory (ADR 0098): which sentences of its source messages are quoted, and the
prompt line that shows them. Pure: lyrveil.services.memory_retrieval reads the messages."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from lyrveil.consistency.checks import split_sentences
from lyrveil.memory.text import stems

# The most memories of one prompt that bring their words, and the longest quotation.
MAX_QUOTES = 2
MAX_QUOTE_CHARS = 160
# The least `fts` part of a memory that brings its words: the upper half of the memories the message matches. One that
# is in every prompt whatever the message says brings none.
MIN_MATCH = 0.75
# That part only compares the matches with each other, so the best one can share a single common word with the message.
# The memory must also share this many stems with what the query asks.
MIN_SHARED_STEMS = 2
# A quotation with fewer words of its own says what the memory already says.
MIN_NEW_STEMS = 2
# What the user tells about their own life. The words of a limit, a promise or an open thread ask for something, and an
# old request would read as one of now; those of the story could start a scene in person again (ADR 0068).
QUOTED_KINDS = frozenset({"user_fact", "user_preference", "decision"})
# A question would ask to be answered now, and between asterisks the user wrote a gesture, not words.
_UNQUOTED_SIGNS = frozenset("?*")
_INNER_QUOTES = str.maketrans("«»", '""')


@dataclass(frozen=True)
class SourceMessage:
    """A message of the user that proves a memory, as it reads now."""

    memory_id: str
    message_id: str
    content: str
    said_at: datetime


def best_words(
    content: str, sources: Sequence[SourceMessage], language: str | None
) -> tuple[SourceMessage, str] | None:
    """Returns the sentences of `sources`, oldest message first, that say best what the memory `content` tells, with
    their message, or None when no sentence is worth a quotation.

    The first sentence is the one that shares most stems with the memory, at least one; on a tie the newest message
    wins, then its first sentence. The next ones follow while the whole stays within MAX_QUOTE_CHARS. A sentence is
    never cut, so a longer one is not quoted: its end could deny its start. A question or a gesture is never quoted
    either, nor words that add less than MIN_NEW_STEMS stems to the memory.
    """
    told = frozenset(stems(content, language))
    best: tuple[tuple[int, int, int], SourceMessage, str] | None = None
    for age, source in enumerate(sources):
        sentences = [" ".join(sentence.text.split()) for sentence in split_sentences(source.content)]
        for start, sentence in enumerate(sentences):
            shared = len(told.intersection(stems(sentence, language)))
            if shared == 0 or not _is_quotable(sentence):
                continue
            words = sentence
            for following in sentences[start + 1 :]:
                if not _is_quotable(following) or len(words) + 1 + len(following) > MAX_QUOTE_CHARS:
                    break
                words = f"{words} {following}"
            if len(frozenset(stems(words, language)) - told) < MIN_NEW_STEMS:
                continue
            rank = (shared, age, -start)
            if best is None or rank > best[0]:
                best = (rank, source, words)
    return None if best is None else best[1:]


def _is_quotable(sentence: str) -> bool:
    return len(sentence) <= MAX_QUOTE_CHARS and _UNQUOTED_SIGNS.isdisjoint(sentence)


def render_quote(user_name: str, day: str, words: str) -> str:
    """Returns the line under a memory that quotes the user: whose words, the `day` they were written in words, and
    `words` between «»."""
    return f"  Parole di {user_name}, {day}: «{words.translate(_INNER_QUOTES)}»"
