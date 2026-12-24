"""Finds messages by their text: a safe FTS5 query for the chat list, and the messages of one chat that hold a text."""

import re
import unicodedata

from sqlalchemy import Connection, text

_WORD = re.compile(r"\w+")
# The accents of a decomposed letter, and the selector that asks for an emoji in colour: some keyboards write it after a
# heart and others do not.
_IGNORED = re.compile("[\u0300-\u036f\ufe0f]")


def match_query(user_text: str) -> str | None:
    """Returns an FTS5 MATCH expression that finds rows containing every word of `user_text`, or None when it has no
    word.

    Only the letters and digits of the text reach the expression, and each word is a double-quoted string, so
    operators (AND, OR, NOT, NEAR), quotes, parentheses, `*`, `^`, `:` and `-` can neither raise a syntax error nor
    change the meaning of the query. Accent folding is the index tokenizer's job, not this function's.
    """
    words = _WORD.findall(user_text)
    if not words:
        return None
    return " ".join(f'"{word}"' for word in words)


def messages_containing(connection: Connection, conversation_id: str, wanted: str) -> list[int]:
    """Returns the `seq` of every message of the conversation that is not deleted and whose text contains `wanted`,
    ascending. A blank `wanted` finds nothing.

    `wanted` is compared as one piece, so it can be a part of a word or an emoji, which the whole words of
    `message_fts` would miss (ADR 0087). Case, accents and the shape of the apostrophe do not count. It reads every
    text of the conversation, so its cost grows with the length of the chat.
    """
    needle = _fold(wanted.strip())
    if needle == "":
        return []
    rows = connection.execute(
        text("SELECT seq, content FROM messages WHERE conversation_id = :id AND deleted_at IS NULL ORDER BY seq"),
        {"id": conversation_id},
    )
    return [row.seq for row in rows if needle in _fold(row.content)]


def _fold(value: str) -> str:
    """Returns `value` as `messages_containing` compares it: lowercase, without accents, with straight apostrophes (a
    phone types the curly one). `lyrveil.memory.text.normalize` folds more alphabets, at several times the cost."""
    return _IGNORED.sub("", unicodedata.normalize("NFKD", value)).lower().replace("\u2019", "'")
