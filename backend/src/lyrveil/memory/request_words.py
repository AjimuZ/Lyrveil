"""Reads what a chat message asks for, by the word lists of `prompts/<code>/`: the parts that the detectors of a photo
(lyrveil.images.request_detector), of the answer to a photo that is offered (lyrveil.images.offer_answer) and of a voice
message (lyrveil.voice.request_detector) share. No model, and no I/O except the cached lists.
"""

import re
from functools import cache

from lyrveil.memory.text import language_code, normalize
from lyrveil.memory.window import PATTERN_DIR

# A negation among this many words before a request phrase, in its clause, cancels the request.
NEGATION_REACH = 3

_SENTENCE_END = re.compile(r"[.!?;\n]+")
# A word, or a comma, which ends a clause for the negation and statement rules but not for the sentence.
_TOKEN = re.compile(r"[^\W_]+|,")
_COMMA = ","


@cache
def phrases(language: str | None, file_name: str) -> frozenset[tuple[str, ...]]:
    """Returns the phrases of `prompts/<code>/<file_name>` as tuples of normalized words; empty when the language has
    no such list. One phrase per line, blank lines and `#` comments ignored."""
    code = language_code(language)
    if code is None or not code.isalpha():
        return frozenset()
    path = PATTERN_DIR / code / file_name
    if not path.is_file():
        return frozenset()
    lines = (line.split("#", 1)[0].strip() for line in path.read_text(encoding="utf-8").splitlines())
    return frozenset(tuple(_TOKEN.findall(normalize(line))) for line in lines if line)


def words_of(language: str | None, file_name: str) -> set[str]:
    """Returns the one-word lines of `prompts/<code>/<file_name>`, normalized."""
    return {phrase[0] for phrase in phrases(language, file_name) if len(phrase) == 1}


@cache
def _listed(file_name: str) -> tuple[str, ...]:
    return tuple(sorted(path.parent.name for path in PATTERN_DIR.glob(f"*/{file_name}")))


def languages_to_read(language: str | None, file_name: str) -> list[str]:
    """Returns the codes to read a message with: `language` first, when it is known, then every other language that has
    the list `file_name`. The user writes the message, while the chat's language is the character's (ADR 0065)."""
    first = language_code(language)
    return ([first] if first else []) + [code for code in _listed(file_name) if code != first]


def sentences(text: str) -> list[tuple[list[str], set[int]]]:
    """Returns, for each sentence of `text` (ended by . ! ? ; or a line break), its normalized words and the positions
    where a clause starts: the first word, and each word after a comma."""
    found: list[tuple[list[str], set[int]]] = []
    for sentence in _SENTENCE_END.split(normalize(text)):
        words: list[str] = []
        clause_starts: set[int] = {0}
        for token in _TOKEN.findall(sentence):
            if token == _COMMA:
                clause_starts.add(len(words))
            else:
                words.append(token)
        found.append((words, clause_starts))
    return found


def spans(words: list[str], listed: frozenset[tuple[str, ...]]) -> list[tuple[int, int]]:
    """Returns the (start, end) word ranges, end excluded, where a phrase of `listed` occurs."""
    found: list[tuple[int, int]] = []
    for phrase in listed:
        size = len(phrase)
        for start in range(len(words) - size + 1):
            if tuple(words[start : start + size]) == phrase:
                found.append((start, start + size))
    return found


def is_free(words: list[str], clause_starts: set[int], start: int, negations: set[str], statements: set[str]) -> bool:
    """Tells whether the phrase that starts at words[start] is neither negated, by a negation among the NEGATION_REACH
    words before it in its clause, nor made a statement by the word right before it in its clause."""
    reach = start
    while reach > 0 and reach not in clause_starts and start - reach < NEGATION_REACH:
        reach -= 1
        if words[reach] in negations:
            return False
    return not (start > 0 and start not in clause_starts and words[start - 1] in statements)


def is_joined(
    words: list[str], clause_starts: set[int], start: int, end: int, joined: frozenset[tuple[str, ...]]
) -> bool:
    """Tells whether the phrase words[start:end] says what an earlier subject of its clause does: a pair of `joined`, a
    subject and the joining word right before the phrase, stands before it, with no single word of `joined`, which names
    the character or the one who asks. A phrase that names someone itself ("I want a photo") shares no subject."""
    clause = words[max(position for position in clause_starts if position <= start) : start]
    named = {phrase[0] for phrase in joined if len(phrase) == 1}
    if not clause or {phrase[0] for phrase in joined}.intersection(words[start:end]) or named.intersection(clause):
        return False
    return any((subject, clause[-1]) in joined for subject in clause)
