"""Tells whether a chat message asks to send the photo that the character has offered (ADR 0117): "sì, mandamela", "show
me the photo". No model, no I/O except the cached word lists of `prompts/<code>/`.

Unlike a request (lyrveil.images.request_detector), which one phrase makes whatever stands around it, an answer to the
offer is the whole message: a word that the lists do not hold can name another photo, another person or another time, or
refuse. A yes with nothing else takes nothing, because it may answer what the character has just asked. Italian and
English have lists; a language without them never matches.
"""

from lyrveil.memory.request_words import languages_to_read, phrases, sentences, spans

# What asks for the photo by its name, what asks to send or to show something, and the words that may stand around them.
PHOTO_FILE = "image_offer_photo.txt"
SEND_FILE = "image_offer_send.txt"
AROUND_FILE = "image_offer_around.txt"
# The word for a kind of photo: "mandami il selfie" asks for what was offered only when that is one.
SELFIE = "selfie"


def takes_offer(text: str, language: str | None, *, scene: str, name: str, near: bool) -> bool:
    """Tells whether `text`, a message of the user written while an offer waits, asks to send what was offered, in
    `language`, the one of the chat, or in any other language that has lists (ADR 0065).

    The message must be made of phrases of the three lists and of no other word, and one of them must ask: a phrase of
    PHOTO_FILE, which names the photo, or, only while the offer is `near`, one of SEND_FILE, which later means something
    newer. A phrase that says SELFIE counts only when `scene`, what was offered, says it too. A phrase of AROUND_FILE
    may also stand inside one that asks: "mandami pure la foto". The words of `name`, the first name of the character,
    change nothing. Case, accents, punctuation and emoji are ignored. Pure and deterministic: the same arguments always
    get the same answer.
    """
    called = frozenset((word,) for words, _ in sentences(name) for word in words)
    selfie = any(SELFIE in words for words, _ in sentences(scene))
    return any(_takes(text, code, called, near, selfie) for code in languages_to_read(language, SEND_FILE))


def _takes(text: str, language: str, called: frozenset[tuple[str, ...]], near: bool, selfie: bool) -> bool:
    photo, send = (
        frozenset(phrase for phrase in phrases(language, file) if selfie or SELFIE not in phrase)
        for file in (PHOTO_FILE, SEND_FILE)
    )
    asking = photo | send if near else photo
    around = phrases(language, AROUND_FILE) | called
    # The ways to read the message up to here: with a phrase that asks, without one, or no way at all.
    asked = {False}
    for words, _ in sentences(text):
        fillers = spans(words, around)
        steps = [(start, end, True) for start, end in _loose_spans(words, asking, fillers)]
        steps += [(start, end, False) for start, end in [*fillers, *spans(words, send)]]
        asked = _read_whole(len(words), asked, steps)
    return True in asked


def _loose_spans(
    words: list[str], asking: frozenset[tuple[str, ...]], fillers: list[tuple[int, int]]
) -> set[tuple[int, int]]:
    """Returns the (start, end) word ranges, end excluded, where a phrase of `asking` occurs whole and in its order,
    with nothing between two of its words but ranges of `fillers`."""
    found: set[tuple[int, int]] = set()
    for phrase in asking:
        for start, first in enumerate(words):
            if first != phrase[0]:
                continue
            ends = {start + 1}
            for word in phrase[1:]:
                # In the order of their first word, so one filler can follow another.
                for begin, end in sorted(fillers):
                    if begin in ends:
                        ends.add(end)
                ends = {end + 1 for end in ends if end < len(words) and words[end] == word}
            found.update((start, end) for end in ends)
    return found


def _read_whole(length: int, before: set[bool], steps: list[tuple[int, int, bool]]) -> set[bool]:
    """Returns whether the text asks, up to the end of a sentence of `length` words: one value for each way to cut the
    whole sentence into `steps`, the (start, end, asks) of its phrases, so none when a word is left over. `before` is
    the same up to the start of the sentence."""
    asked_at = [before, *(set[bool]() for _ in range(length))]
    # In the order of their first word: whatever ends where a phrase starts has been read before it.
    for start, end, asks in sorted(steps):
        asked_at[end] |= {asks or already for already in asked_at[start]}
    return asked_at[-1]
