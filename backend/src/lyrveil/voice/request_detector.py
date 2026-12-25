"""The deterministic detector of a voice message asked for in words (ADR 0114): "mandami un vocale", "fammi sentire la
tua voce". No model, no I/O except the cached word lists of `prompts/<code>/`.

A message is a request when one of its sentences holds a phrase that asks by itself (WHOLE_FILE), or a request phrase
(VERBS_FILE) with the name of a voice message at most MAX_DISTANCE words after it. Neither may be negated or part of a
statement, by the same rules and lists as a photo asked for in words. A voice message that is there already ("il
vocale", "your voice note") or is not wanted ("un messaggio, non un vocale") asks for none. Italian and English have
lists; a language without them never matches.
"""

from lyrveil.images.request_detector import JOINED_FILE, NEGATIONS_FILE, NOT_IMPERATIVE_FILE
from lyrveil.memory.request_words import is_free, is_joined, languages_to_read, phrases, sentences, spans, words_of

VERBS_FILE = "voice_request_verbs.txt"
NOUNS_FILE = "voice_request_nouns.txt"
WHOLE_FILE = "voice_request_whole.txt"
# The words that make of the name after them a voice message that is there already.
KNOWN_FILE = "voice_request_known.txt"
# What makes of the request phrase right after it something to do no more, or not to do: "invece di mandarmi".
INSTEAD_FILE = "voice_request_instead.txt"
# The name starts at most this many words after the request phrase ("mandami per favore un bel vocale": 4).
MAX_DISTANCE = 5


def detect_voice_request_any(text: str, language: str | None) -> bool:
    """Tells whether `text`, a message of the user, asks for a voice message in `language`, the one of the chat, or in
    any other language that has lists (ADR 0065)."""
    return any(detect_voice_request(text, code) for code in languages_to_read(language, VERBS_FILE))


def detect_voice_request(text: str, language: str | None) -> bool:
    """Tells whether `text`, a user's message in `language`, asks for a voice message. Case and accents are ignored.
    Pure and deterministic: the same text always gets the same answer."""
    whole = phrases(language, WHOLE_FILE)
    asked = whole | phrases(language, VERBS_FILE)
    names = phrases(language, NOUNS_FILE)
    known = words_of(language, KNOWN_FILE)
    instead = phrases(language, INSTEAD_FILE)
    negations = words_of(language, NEGATIONS_FILE)
    statements = words_of(language, NOT_IMPERATIVE_FILE)
    joined = phrases(language, JOINED_FILE)
    for words, clause_starts in sentences(text):
        for start, end in spans(words, asked):
            if (
                not is_free(words, clause_starts, start, negations, statements)
                or is_joined(words, clause_starts, start, end, joined)
                or any(stop == start for _, stop in spans(words[:start], instead))
            ):
                continue
            if tuple(words[start:end]) in whole or _names_a_new_one(words[end:], names, known, negations):
                return True
    return False


def _names_a_new_one(rest: list[str], names: frozenset[tuple[str, ...]], known: set[str], negations: set[str]) -> bool:
    """Tells whether `rest`, the words after a request phrase, names a voice message to make: the first name starts
    within MAX_DISTANCE words, with no negation before it and no word of `known` right before it."""
    first = min((start for start, _ in spans(rest, names)), default=None)
    if first is None or first >= MAX_DISTANCE or negations.intersection(rest[:first]):
        return False
    return first == 0 or rest[first - 1] not in known
