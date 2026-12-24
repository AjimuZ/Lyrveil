"""The deterministic image request detector (docs/image-generation.md, Manual mode): tells whether a chat message asks
the character for an image. No model, no I/O except the cached word lists of `prompts/<code>/`.

A message is a request when one of its sentences holds a request phrase and an image noun, inside the phrase ("take a
photo") or at most MAX_DISTANCE words after it, and the phrase is neither negated nor the verb of a statement. A
sentence without an image noun is a request when it asks to see something the character can show from where it is (the
view rule, ADR 0069): "fammi vedere come sei vestita", "voglio vederti". Italian and English have lists (ADR 0099); a
language without lists never matches. detect_image_request_any reads a message with every language that has lists, the
chat's first (ADR 0065).
"""

import re
from functools import cache

from lyrveil.memory.text import language_code, normalize
from lyrveil.memory.window import PATTERN_DIR

VERBS_FILE = "image_request_verbs.txt"
NOUNS_FILE = "image_request_nouns.txt"
NEGATIONS_FILE = "image_request_negations.txt"
NOT_IMPERATIVE_FILE = "image_request_not_imperative.txt"
JOINED_FILE = "image_request_joined.txt"
# The view rule's lists (ADR 0069): what asks to be shown something, what asks to see the character, the words that
# change nothing after them, the openings and the nouns of something to see, and what makes it a wish to meet.
VIEW_SHOW_FILE = "image_request_view_show.txt"
VIEW_YOU_FILE = "image_request_view_you.txt"
VIEW_FILLERS_FILE = "image_request_view_fillers.txt"
VIEW_LEADS_FILE = "image_request_view_leads.txt"
VIEW_YOU_LEADS_FILE = "image_request_view_you_leads.txt"
VIEW_NOUNS_FILE = "image_request_view_nouns.txt"
VIEW_CANCEL_FILE = "image_request_view_cancel.txt"
# The noun is at most this many words after the verb's last word ("mandami una tua bella foto": 4).
MAX_DISTANCE = 6
# A negation among this many words before the verb, in its clause, cancels the request.
NEGATION_REACH = 3
# A noun of something to see counts among this many words after a view phrase and its fillers ("le tue mani": 3).
VIEW_REACH = 4

_SENTENCE_END = re.compile(r"[.!?;\n]+")
# A word, or a comma, which ends a clause for the negation and statement rules but not for the sentence.
_TOKEN = re.compile(r"[^\W_]+|,")
_COMMA = ","


@cache
def _phrases(language: str | None, file_name: str) -> frozenset[tuple[str, ...]]:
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


@cache
def _listed_languages() -> tuple[str, ...]:
    """Returns the codes of the languages that have a verb list in `prompts/`, sorted."""
    return tuple(sorted(path.parent.name for path in PATTERN_DIR.glob(f"*/{VERBS_FILE}")))


def detect_image_request_any(text: str, language: str | None) -> bool:
    """Tells whether `text` asks for an image in `language` or in any other language that has lists.

    The user writes the message, while the chat's language is the character's: a user who writes Italian to a character
    set to English still asks in Italian (ADR 0065). `language` is read first; None reads only the other languages.
    """
    first = language_code(language)
    others = [code for code in _listed_languages() if code != first]
    return any(detect_image_request(text, code) for code in ([first] if first else []) + others)


def _spans(words: list[str], phrases: frozenset[tuple[str, ...]]) -> list[tuple[int, int]]:
    """Returns the (start, end) word ranges, end excluded, where a phrase of `phrases` occurs."""
    found: list[tuple[int, int]] = []
    for phrase in phrases:
        size = len(phrase)
        for start in range(len(words) - size + 1):
            if tuple(words[start : start + size]) == phrase:
                found.append((start, start + size))
    return found


def detect_image_request(text: str, language: str | None) -> bool:
    """Tells whether `text`, a user's message in `language`, asks for an image.

    Case and accents are ignored. Each sentence (ended by . ! ? ; or a line break) is read on its own: a request verb
    counts when no negation stands among the NEGATION_REACH words before it in its clause, the word right before it
    in the clause is not one that makes a statement of it, it does not share the subject of a statement (`_is_joined`),
    and an image noun is one of its own words or follows within MAX_DISTANCE words. A sentence without an image noun
    goes to the view rule instead (`_asks_to_view`). Pure and deterministic: the same text always gets the same answer.
    """
    verbs = _phrases(language, VERBS_FILE)
    nouns = _words_of(language, NOUNS_FILE)
    if not verbs or not nouns:
        return False
    negations = _words_of(language, NEGATIONS_FILE)
    statements = _words_of(language, NOT_IMPERATIVE_FILE)
    for sentence in _SENTENCE_END.split(normalize(text)):
        words: list[str] = []
        clause_starts: set[int] = {0}
        for token in _TOKEN.findall(sentence):
            if token == _COMMA:
                clause_starts.add(len(words))
            else:
                words.append(token)
        noun_positions = [position for position, word in enumerate(words) if word in nouns]
        if not noun_positions:
            if _asks_to_view(words, clause_starts, language, negations, statements):
                return True
            continue
        for start, end in _spans(words, verbs):
            if (
                _is_free(words, clause_starts, start, negations, statements)
                and not _is_joined(words, clause_starts, start, end, language)
                and any(start <= position < end + MAX_DISTANCE for position in noun_positions)
            ):
                return True
    return False


def _words_of(language: str | None, file_name: str) -> set[str]:
    """Returns the one-word lines of `prompts/<code>/<file_name>`, normalized."""
    return {phrase[0] for phrase in _phrases(language, file_name) if len(phrase) == 1}


def _is_free(words: list[str], clause_starts: set[int], start: int, negations: set[str], statements: set[str]) -> bool:
    """Tells whether the phrase that starts at words[start] is neither negated, by a negation among the NEGATION_REACH
    words before it in its clause, nor made a statement by the word right before it in its clause."""
    reach = start
    while reach > 0 and reach not in clause_starts and start - reach < NEGATION_REACH:
        reach -= 1
        if words[reach] in negations:
            return False
    return not (start > 0 and start not in clause_starts and words[start - 1] in statements)


def _is_joined(words: list[str], clause_starts: set[int], start: int, end: int, language: str | None) -> bool:
    """Tells whether the phrase words[start:end] says what an earlier subject of its clause does: a pair of JOINED_FILE,
    a subject and the joining word right before the phrase, stands before it, with no single word of that file, which
    names the character or the one who asks. A phrase that names someone itself ("I want a photo") shares no subject."""
    clause = words[max(position for position in clause_starts if position <= start) : start]
    joined = _phrases(language, JOINED_FILE)
    if not clause or {phrase[0] for phrase in joined}.intersection(words[start:end]):
        return False
    if _words_of(language, JOINED_FILE).intersection(clause):
        return False
    return any((subject, clause[-1]) in joined for subject in clause)


def _asks_to_view(
    words: list[str], clause_starts: set[int], language: str | None, negations: set[str], statements: set[str]
) -> bool:
    """The view rule of ADR 0069, for a sentence without an image noun. A phrase that asks to be shown something
    (VIEW_SHOW_FILE) or to see the character (VIEW_YOU_FILE), free as `_is_free` says, asks for a picture when the
    rest of its clause holds no phrase of VIEW_CANCEL_FILE (a wish to meet, the user's own things) and, once the
    fillers at its start are dropped, is empty, opens with a lead (VIEW_LEADS_FILE; for the character also
    VIEW_YOU_LEADS_FILE), or holds a noun of something to see among its first VIEW_REACH words (VIEW_NOUNS_FILE)."""
    fillers = _phrases(language, VIEW_FILLERS_FILE)
    leads = _phrases(language, VIEW_LEADS_FILE)
    nouns = _words_of(language, VIEW_NOUNS_FILE)
    cancel = _phrases(language, VIEW_CANCEL_FILE)
    groups = (
        (_phrases(language, VIEW_SHOW_FILE), leads),
        (_phrases(language, VIEW_YOU_FILE), leads | _phrases(language, VIEW_YOU_LEADS_FILE)),
    )
    for phrases, openings in groups:
        for start, end in _spans(words, phrases):
            if not _is_free(words, clause_starts, start, negations, statements):
                continue
            clause_end = min((position for position in clause_starts if position > start), default=len(words))
            rest = words[end:clause_end]
            if _spans(rest, cancel):
                continue
            rest = _without_fillers(rest, fillers)
            if (
                not rest
                or any(tuple(rest[: len(lead)]) == lead for lead in openings)
                or any(word in nouns for word in rest[:VIEW_REACH])
            ):
                return True
    return False


def _without_fillers(words: list[str], fillers: frozenset[tuple[str, ...]]) -> list[str]:
    """Returns `words` without the filler phrases at its start, however many follow one another."""
    position = 0
    while True:
        filler = next(
            (phrase for phrase in fillers if phrase and tuple(words[position : position + len(phrase)]) == phrase), None
        )
        if filler is None:
            return words[position:]
        position += len(filler)
