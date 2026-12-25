"""The words of a message that its voice says (ADR 0095): what is only written goes, and what is written short is said
whole.

Pure. The message keeps its text, and this one is stored with the sound. Gestures, emoji, links and marks go; short
forms, numbers, times, prices, dates and percentages become words in Italian. In English the digits stay, and only the
signs beside them become words.

The voice model fails on a sign that it does not know, so the result holds only Latin letters, digits, spaces and the
marks `. , ; : ! ? ' -`. A message in another alphabet is not said at all: half of it would be missing.
"""

import re
import unicodedata

from lyrveil.consistency.normalizer import without_emoji
from lyrveil.memory.text import normalize
from lyrveil.ports.speech_runtime import SpeechLanguage
from lyrveil.voice.numbers_it import numbers_in_words, ordinal

# The longest text of one request to the speech service (docs/runtime-contracts.md): almost a minute of voice.
MAX_SPOKEN_CHARS = 900
# A longer message is not even read: its words would not fit.
_MAX_WRITTEN_CHARS = 4 * MAX_SPOKEN_CHARS

# Stands for something that was removed, until the gap is closed. It cannot be in a message.
_GAP = "\x00"
_SAME = str.maketrans(
    {
        **dict.fromkeys("\u2018\u2019\u201b\u02bc\u00b4`", "'"),
        **dict.fromkeys("\u2010\u2011\u2012\u2212", "-"),
        **dict.fromkeys("\u2013\u2014\u2015", " - "),
        **dict.fromkeys('\u201c\u201d\u201e\u00ab\u00bb"', " "),
        "\u2026": "...",
    }
)
_LINK = re.compile(r"!?\[([^\]\n]*)\]\((?:https?://|www\.|/)[^)\s]*\)")
_ADDRESS = re.compile(r"(?i)(?:https?://|\bwww\.)[^\s<>]*[^\s<>.,;:!?)]")
_MAILBOX = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_STARRED = re.compile(r"(\*+)([^*\n]+)\*+")
_UNDERLINED = re.compile(r"(?<![^\W_])(_+)([^_\n]+)_+(?![^\W_])")
_SQUARE = re.compile(r"\[[^\]\n]*\]")
_ROUND = re.compile(r"\s*\(([^()\n]*)\)")
_LINE_MARK = re.compile(r"(?m)^[ \t]*(?:(?:[-+•·>]|#{1,6}|\d{1,2}[.)])[ \t]+)+")
_FACE = re.compile(
    r"(?<!\d)[:;]'?-?(?:[)(\]\[DPp|/\\oO3]+(?!\w)|\*(?!\S))|<3+(?!\w)"
    r"|(?<!\w)(?:=[-']?[)(DPp]+|[xX]D+|\^_*\^|[-ToOuU>]_+[-ToOuU<.])(?!\w)"
)
_LAUGH = re.compile(r"(?i)\b(?:(?:h+([aeiu])+){2,}h*|(?:([aeiu])+h+){2,}[aeiu]*)\b")
_STRETCHED = re.compile(r"(?i)([^\W\d_])\1{2,}")
_ACRONYMS = {"TV": "tivù", "DJ": "di gei", "KO": "kappa o", "USB": "u esse bi", "UE": "u e"}
_LETTERS = dict(
    zip(
        "BCDFGHJKLMNPQRSTVWXZ",
        (
            *("bi", "ci", "di", "effe", "gi", "acca", "gei", "kappa", "elle", "emme", "enne", "pi", "cu", "erre"),
            *("esse", "ti", "vu", "vu", "ics", "zeta"),
        ),
        strict=True,
    )
)
# The words in capitals that an English voice spells. The others are only loud.
_SPELLED_EN = frozenset({"ATM", "CIA", "DIY", "EU", "FBI", "OK", "UK", "UN", "USA", "USB"})
_CAPITALS = re.compile(r"\b[^\W\d_]{2,}\b")
_ROMAN = {
    "".join(("X" * (number // 10), ("", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX")[number % 10])): number
    for number in range(2, 40)
}
# "Luigi XIV" and "XX secolo". After a word that only starts a sentence, "XX" is two kisses.
_ROMAN_ORDINAL = re.compile(r"\b([A-ZÀ-Ý][\w']*[a-zà-ÿ] )([IVX]{2,})\b|\b([IVX]{2,})(?= secolo\b)")
_LAST_KING = 19

# The forms that somebody writes short on a phone. Each is a whole word, in any case, with or without its accent.
_SHORT_IT = {
    "c6": "ci sei",
    "cmq": "comunque",
    "cn": "con",
    "dp": "dopo",
    "dv": "dove",
    "grz": "grazie",
    "ke": "che",
    "ki": "chi",
    "msg": "messaggio",
    "nn": "non",
    "nnt": "niente",
    "ok": "okay",
    "perke": "perché",
    "prg": "prego",
    "ps": "pi esse",
    "qlc1": "qualcuno",
    "qlcn": "qualcuno",
    "qlcs": "qualcosa",
    "qnd": "quando",
    "qnt": "quanto",
    "qst": "questo",
    "sn": "sono",
    "tt": "tutto",
    "tvb": "ti voglio bene",
    "tvtb": "ti voglio tanto bene",
    "vs": "contro",
    "x": "per",
    "xche": "perché",
    "xk": "perché",
    "xke": "perché",
    "xo": "però",
    "xro": "però",
}
_SHORT_EN = {
    "bc": "because",
    "brb": "be right back",
    "btw": "by the way",
    "cuz": "because",
    "gn": "good night",
    "idk": "I don't know",
    "ily": "I love you",
    "imo": "in my opinion",
    "ofc": "of course",
    "omg": "oh my god",
    "pls": "please",
    "plz": "please",
    "r": "are",
    "rn": "right now",
    "tbh": "to be honest",
    "thx": "thanks",
    "u": "you",
    "ur": "your",
    "vs": "versus",
}
_WORD = re.compile(r"[^\W_]+")
# The abbreviations that end with a point. `ecc.` is apart, because its point can also end the sentence.
_POINTED_IT = tuple(
    (re.compile(rf"(?i)\b{short}(?!\w)"), whole)
    for short, whole in (
        (r"sig\.\s?ra", "signora"),
        (r"sig\.\s?na", "signorina"),
        (r"sig\.", "signor"),
        (r"dott\.\s?ssa", "dottoressa"),
        (r"(?:dott|dr)\.", "dottor"),
        (r"prof\.\s?ssa", "professoressa"),
        (r"prof\.", "professor"),
        (r"avv\.", "avvocato"),
        (r"ing\.", "ingegner"),
        (r"p\.\s?es\.", "per esempio"),
        (r"es\.", "esempio"),
        (r"tel\.", "telefono"),
        (r"pag\.", "pagina"),
        (r"p\.\s?s\.", "pi esse"),
    )
)
_POINTED_EN = tuple(
    (re.compile(rf"(?i)\b{short}(?!\w)"), whole)
    for short, whole in (
        (r"mrs\.", "Missis"),
        (r"mr\.", "Mister"),
        (r"dr\.", "Doctor"),
        (r"e\.g\.", "for example"),
        (r"i\.e\.", "that is"),
    )
)
_ETCETERA = re.compile(r"\b(?i:ecc|etc)\b\.*(?=(\s*$|\s+[A-ZÀ-Ý])?)")
_SIGNS_IT = {"&": " e ", "+": " più ", "=": " uguale ", "@": " chiocciola ", "%": " per cento "}
_SIGNS_EN = {"&": " and ", "+": " plus ", "=": " equals ", "@": " at ", "%": " percent "}
# What a price is paid for: "5 €/mese".
_EACH = re.compile(r"\s?/\s?(mese|giorno|ora|anno|notte|settimana|persona)\b")
_EACH_WORDS = {
    "mese": "al",
    "giorno": "al",
    "ora": "all'",
    "anno": "all'",
    "notte": "a",
    "settimana": "a",
    "persona": "a",
}
_PRICE_EN = re.compile(r"([€$£])\s?(\d+(?:[.,]\d+)*)|(\d+(?:[.,]\d+)*)\s?([€$£])")
_MONEY_EN = {"€": "euros", "$": "dollars", "£": "pounds"}
_KEPT_MARKS = frozenset(".,;:!?'-")

# What a gesture between asterisks starts with. A longer span is always a gesture, as for the normalizer's rule N3.
_GESTURES = frozenset(
    (
        *("ride", "rido", "ridendo", "ridacchia", "ridacchio", "sorride", "sorrido", "sorridendo", "sogghigna"),
        *("ghigna", "arrossisce", "arrossisco", "annuisce", "annuisco", "sospira", "sospiro", "sospirando", "sbuffa"),
        *("sbuffo", "sbadiglia", "sbadiglio", "piange", "piango", "singhiozza", "sussurra", "sussurro", "mormora"),
        *("bisbiglia", "ammicca", "strizza", "abbraccia", "abbraccio", "abbraccione", "bacia", "bacio", "bacini"),
        *("saluta", "alza", "abbassa", "scuote", "scuoto", "arriccia", "balbetta", "tossisce", "geme", "trema"),
        *("canticchia", "laughs", "laughing", "smiles", "smiling", "sighs", "sighing", "giggles", "chuckles"),
        *("winks", "nods", "blushes", "shrugs", "grins", "smirks", "yawns", "gasps", "hugs", "kisses", "cries"),
        *("waves", "whispers", "pouts", "rolls"),
    )
)
# And the word that makes one of "fa", as in "fa spallucce".
_GESTURE_NAMES = frozenset({"broncio", "linguaccia", "occhiolino", "spallucce"})
_REFLEXIVES = frozenset({"mi", "ti", "si", "gli", "le", "lo", "la", "ci", "vi", "li"})
_GESTURE_WORDS = 3


def spoken_text(text: str, language: SpeechLanguage) -> str | None:
    """Returns what the voice says for the message `text`, as one line that ends with a point, "!" or "?".

    None when it cannot be said: no word is left, the message is in another alphabet, or more than MAX_SPOKEN_CHARS
    characters are left. The message then stays written.
    """
    if len(text) > _MAX_WRITTEN_CHARS:
        return None
    text = unicodedata.normalize("NFC", text).replace(_GAP, "").translate(_SAME)
    if any(char.isalpha() and not _is_latin(char) for char in text):
        return None
    text = _without_marks(text)
    text = _LAUGH.sub(_laugh, text)
    text = _in_italian(text) if language == "it" else _in_english(text)
    spoken = _punctuated(text)
    if len(spoken) > MAX_SPOKEN_CHARS or not any(char.isalnum() for char in spoken):
        return None
    return spoken


def _is_latin(char: str) -> bool:
    # The two signs of an ordinal are letters for Unicode.
    return char in "ºª" or unicodedata.name(char, "").startswith("LATIN")


def _without_marks(text: str) -> str:
    """Returns `text` without what belongs to the page: links, gestures, brackets, list marks, emoji and faces."""
    text = _LINK.sub(r"\1", text)
    text = _ADDRESS.sub(_GAP, text)
    text = without_emoji(_LINE_MARK.sub("", text), _GAP)
    text = _FACE.sub(_GAP, text)
    for span in (_STARRED, _UNDERLINED):
        # Two marks make a word bold, which is never a gesture.
        text = span.sub(lambda found: _GAP if len(found[1]) == 1 and _is_gesture(found[2]) else found[2], text)
    text = _SQUARE.sub(_GAP, text)
    return _ROUND.sub(lambda found: _GAP if _is_short_gesture(found[1]) else f", {found[1]},", text)


def _is_gesture(span: str) -> bool:
    return sum(1 for word in span.split() if _WORD.search(word)) >= _GESTURE_WORDS or _is_short_gesture(span)


def _is_short_gesture(span: str) -> bool:
    """Whether at most two words name a gesture, "si gratta" apart: only the usual ones are known."""
    words = _WORD.findall(normalize(span))
    if not words:
        return True
    first = next((word for word in words if word not in _REFLEXIVES), "")
    return len(span.split()) < _GESTURE_WORDS and (first in _GESTURES or not _GESTURE_NAMES.isdisjoint(words))


def _laugh(found: re.Match[str]) -> str:
    vowel = (found[1] or found[2]).lower()
    return f"{vowel}h {vowel}h"


def _in_italian(text: str) -> str:
    text = _ROMAN_ORDINAL.sub(_roman, text)
    text = _STRETCHED.sub(_relaxed, text)
    for pattern, whole in _POINTED_IT:
        text = pattern.sub(whole, text)
    text = _ETCETERA.sub(lambda found: "eccetera" if found[1] is None else "eccetera.", text)
    text = _WORD.sub(lambda found: _SHORT_IT.get(normalize(found[0]), found[0]) if found[0] != "X" else "X", text)
    text = _MAILBOX.sub(lambda found: found[0].replace(".", " punto "), text)
    text = _CAPITALS.sub(_lowered, numbers_in_words(text))
    text = _EACH.sub(lambda found: f" {_EACH_WORDS[found[1]]} {found[1]}".replace("' ", "'"), text)
    for sign, words in _SIGNS_IT.items():
        text = text.replace(sign, words)
    return re.sub(r"(?<=[^\W\d_])/(?=[^\W\d_])", " o ", text)


def _in_english(text: str) -> str:
    text = _STRETCHED.sub(_relaxed, text)
    for pattern, whole in _POINTED_EN:
        text = pattern.sub(whole, text)
    text = _ETCETERA.sub(lambda found: "et cetera" if found[1] is None else "et cetera.", text)
    text = _WORD.sub(lambda found: _SHORT_EN.get(found[0].lower(), found[0]), text)
    text = _CAPITALS.sub(lambda found: _calmed(found[0]), text)
    text = _MAILBOX.sub(lambda found: found[0].replace(".", " dot "), text)
    text = _PRICE_EN.sub(lambda found: f"{found[2] or found[3]} {_MONEY_EN[found[1] or found[4]]}", text)
    text = re.sub(r"(?<=\d)\s?°\s?[CF]?\b", " degrees ", text)
    for sign, words in _SIGNS_EN.items():
        text = text.replace(sign, words)
    return re.sub(r"(?<=[^\W\d_])/(?=[^\W\d_])", " or ", text)


def _relaxed(found: re.Match[str]) -> str:
    """Returns one letter for a stretched vowel, "ciaooo", and two for a consonant, "bellisssimo"."""
    letter = found[1]
    return letter if normalize(letter) in "aeiou" else letter * 2


def _roman(found: re.Match[str]) -> str:
    name, number = found[1] or "", _ROMAN.get(found[2] or found[3])
    return found[0] if number is None or (name and number > _LAST_KING) else name + ordinal(number)


def _lowered(found: re.Match[str]) -> str:
    """Returns a word in capitals as it is said: spelled when it has no vowel, in small letters otherwise."""
    word = found[0]
    if not word.isupper():
        return word
    if word in _ACRONYMS:
        return _ACRONYMS[word]
    if len(word) <= 5 and all(letter in _LETTERS for letter in word):
        return " ".join(_LETTERS[letter] for letter in word)
    return word.lower()


def _calmed(word: str) -> str:
    """Returns an English word in capitals in small letters, unless its letters are said one by one."""
    spelled = word in _SPELLED_EN or not any(letter in "AEIOUY" for letter in word)
    return word if spelled or not word.isupper() else word.lower()


def _punctuated(text: str) -> str:
    """Returns `text` on one line, with the gaps closed, one mark at a time and a mark at the end."""
    # A line, a gap and three points end a sentence when a capital letter follows, and are a pause otherwise.
    text = re.sub(rf"[\s{_GAP}]*\n[\s{_GAP}]*", "\n", text.strip())
    text = re.sub(r"(?<=[\w'])\n", ". ", text).replace("\n", " ")
    text = re.sub(rf"(?<=\w)[\s{_GAP}]*{_GAP}[\s{_GAP}]*(?=[A-ZÀ-Ý])", ". ", text).replace(_GAP, " ")
    text = re.sub(r"\s*\.{2,}\s*(?=[a-zà-ÿ])", ", ", text)
    text = re.sub(r"\.{2,}", ".", text)
    text = "".join(char if _is_sayable(char) else " " for char in text)
    text = re.sub(r"(?<![^\W_])-+|-+(?![^\W_])", ",", re.sub(r"(?<!\w)'+(?!\w)", " ", text))
    text = re.sub(r"[\s.,;:!?]*[.,;:!?][\s.,;:!?]*", _one_mark, text)
    text = " ".join(text.split()).lstrip(".,;:!? ")
    if not text:
        return ""
    text = text.rstrip(",;: ")
    return text if text[-1] in ".!?" else f"{text}."


def _is_sayable(char: str) -> bool:
    return char in _KEPT_MARKS or (char.isalnum() if char.isascii() else char.isalpha() and char not in "ºª")


def _one_mark(found: re.Match[str]) -> str:
    """Returns the strongest mark of a run, with the space after it. One between two digits, as in "18:30", stays."""
    run = found[0]
    if len(run) == 1 and found.string[: found.start()][-1:].isdigit() and found.string[found.end() :][:1].isdigit():
        return run
    mark = next((strong for strong in "?!." if strong in run), None) or run.strip()[0]
    return f"{mark} "
