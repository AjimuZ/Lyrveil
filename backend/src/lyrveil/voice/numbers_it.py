"""Digits as the Italian words that a voice reads (ADR 0095): numbers, prices, percentages, dates, times, years,
ordinals, measures and telephone numbers.

Pure. A voice that meets digits guesses, and guesses wrong for `€ 12,50` or `18:30`. The rules know what a phone chat
holds, and what they do not know is read as plain numbers, so no digit is left.
"""

import re

from lyrveil.context.time_context import MONTHS

_SMALL = (
    *("zero", "uno", "due", "tre", "quattro", "cinque", "sei", "sette", "otto", "nove", "dieci", "undici", "dodici"),
    *("tredici", "quattordici", "quindici", "sedici", "diciassette", "diciotto", "diciannove"),
)
_TENS = ("", "", "venti", "trenta", "quaranta", "cinquanta", "sessanta", "settanta", "ottanta", "novanta")
_ORDINALS = ("", "primo", "secondo", "terzo", "quarto", "quinto", "sesto", "settimo", "ottavo", "nono", "decimo")
# A longer number is a code: it is read digit by digit.
_MAX_DIGITS = 12

_MONTH = "|".join(MONTHS)
# 1.250 and 1.250,50 with their points, then 12, 12,5 and 12.5.
_NUMBER = r"(?:\d{1,3}(?:\.\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
_GROUPED = re.compile(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?")
_ALONE = r"(?<![\w.,])"

_SHORT_YEAR = re.compile(r"(?<!\w)'(?=\d\d(?!\d))")
_ISO_DATE = re.compile(r"(?<![\w-])(\d{4})-(\d{2})-(\d{2})(?![\w-])")
_DATE = re.compile(r"(?<![\d/.-])(\d{1,2})([/.-])(\d{1,2})\2(\d{4}|\d{2})(?![\d/]|[.-]\d)")
_FIRST_OF_MONTH = re.compile(rf"(?i)(?:\b(dal|al|del|)l'|(?<![\w.,]))1[°º]?(?=\s+(?:{_MONTH})\b)")
_PHONE = re.compile(r"(?<![\w.,/:-])\+?\d(?:[ ./-]?\d){6,14}(?!\w|[.,/:-]\d)")

_CLOCK = r"(?:[01]?\d|2[0-4]):[0-5]\d"
_HOURS_BEFORE = re.compile(r"(?i)\bh\.?\s?(?=\d)")
_HOURS_BETWEEN = re.compile(r"(?i)(?<=\d)h(?=[0-5]\d\b)")
_TIME_RANGE = re.compile(rf"(?i)(?:\b(?:dalle|ore)\s+)?(?<![\d:.,])({_CLOCK})\s?-\s?({_CLOCK})(?![\d:])")
_TIME = re.compile(
    r"(?i)(?:\b(alle|dalle|delle|le|ore)\s+)?(?<![\d:.,])([01]?\d|2[0-4]):([0-5]\d)(?![\d:])"
    r"|\b(alle|dalle|delle|le|ore)\s+([01]?\d|2[0-4])\.([0-5]\d)(?!\d|[.,]\d|\s?(?:[€$£%]|euro\b))"
)
# The result of a match, "2:1", which is no time.
_SCORE = re.compile(r"(?<![\d:.,])(\d{1,3}):(\d{1,3})(?![\d:])")
_ONE_OCLOCK = re.compile(r"(?i)\b(l|all|dall|dell)'1(?!\w|[.,:]\d)|\b(alle|dalle|delle)\s+1(?!\w|[.,:]\d)")
# What a time needs before midnight and before one o'clock, by the word it follows.
_TIME_LEADS = {
    "alle": ("a ", "all'"),
    "dalle": ("da ", "dall'"),
    "delle": ("di ", "dell'"),
    "le": ("", "l'"),
    "ore": ("", "ore "),
    "": ("", ""),
}

_SLASHED = re.compile(r"(?<![\d/.,])(\d{1,3})/(\d{1,3})(?![\d/]|[.,]\d)")
# What makes `1/2` a day and not a half.
_DAY_BEFORE = re.compile(
    r"(?i)(?:\b(?:il|dal|al|del|nel|entro|domani|oggi|ieri|luned[iì]|marted[iì]|mercoled[iì]|gioved[iì]|venerd[iì]|sabato"
    r"|domenica)\s+|\b(?:l|dell|all|dall)')$"
)
_FRACTIONS = {
    ("1", "2"): "mezzo",
    ("1", "3"): "un terzo",
    ("2", "3"): "due terzi",
    ("1", "4"): "un quarto",
    ("3", "4"): "tre quarti",
}
_RANGE = re.compile(
    rf"(?i)(\b(?:dalle|ore)\s+)?(?<![\w.,-])(\d{{1,4}})\s?-\s?(\d{{1,4}})(?!\w|-|[.,]\d)(\s+(?:{_MONTH})\b)?"
)
_TIMES = re.compile(r"(?i)(\d)\s?[x\u00d7]\s?(?=\d)|(?<!\w)x(?=\d)")

_CURRENCIES = {"€": ("un euro", "euro"), "$": ("un dollaro", "dollari"), "£": ("una sterlina", "sterline")}
_PRICE = re.compile(
    rf"([€$£])\s?({_NUMBER})(?:\s(mila|milion[ei]|miliard[oi])\b)?"
    rf"|{_ALONE}({_NUMBER})(?:\s(mila|milion[ei]|miliard[oi])(?:\sdi)?)?\s?([€$£]|euro\b)",
    re.IGNORECASE,
)
_PERCENT = re.compile(r"(?<=\d)\s?%")
_DEGREES = re.compile(rf"{_ALONE}({_NUMBER})\s?°\s?(C\b)?")
_ORDINAL = re.compile(
    r"(?<![\w.,])(\d{1,3})(?:([ºª])|°(?=\s+(?:piano|posto|giorno|mese|anno|turno|livello|capitolo|episodio|secolo|premio"
    r"|appuntamento|messaggio|tentativo|figlio|classificato|" + _MONTH + r")\b))",
    re.IGNORECASE,
)
_NUMERO = re.compile(r"(?i)\bn(?:\.|[°º]|r\.)\s?(?=\d)")
_MEASURES = {
    "km/h": ("un chilometro all'ora", "chilometri all'ora"),
    "km": ("un chilometro", "chilometri"),
    "mq": ("un metro quadro", "metri quadri"),
    "m²": ("un metro quadro", "metri quadri"),
    "m": ("un metro", "metri"),
    "cm": ("un centimetro", "centimetri"),
    "mm": ("un millimetro", "millimetri"),
    "kg": ("un chilo", "chili"),
    "gr": ("un grammo", "grammi"),
    "g": ("un grammo", "grammi"),
    "l": ("un litro", "litri"),
    "ml": ("un millilitro", "millilitri"),
    "h": ("un'ora", "ore"),
    "min": ("un minuto", "minuti"),
    "sec": ("un secondo", "secondi"),
    "gg": ("un giorno", "giorni"),
    "gb": ("un giga", "giga"),
    "mb": ("un mega", "mega"),
    "kcal": ("una caloria", "calorie"),
}
_MEASURE = re.compile(
    rf"{_ALONE}({_NUMBER})\s?({'|'.join(sorted(_MEASURES, key=len, reverse=True))})(?![\w/'])(?:\.(?=\s+[a-zà-ù]))?",
    re.IGNORECASE,
)
_ONE_THING = re.compile(rf"{_ALONE}1\s+([^\W\d_]+)")
# After these words "1" is the number itself: "1 a 0", "1 e mezzo".
_NOT_THINGS = frozenset(
    (
        *("a", "ad", "al", "alla", "con", "contro", "da", "dei", "del", "della", "delle", "di", "e", "ed", "fino"),
        *("in", "ma", "meno", "non", "o", "oppure", "per", "più", "poi", "su", "tra", "è"),
    )
)
_FEMININE = frozenset({"notte", "parte", "canzone", "lezione", "stagione", "occasione", "emozione", "nave", "chiave"})
_MASCULINE = frozenset({"problema", "programma", "cinema", "film", "tema", "panorama", "poeta", "dramma", "clima"})
_SIGN = re.compile(r"(?<!\S)([+-])(?=\d)")
_PLAIN = re.compile(_NUMBER)
_SIGNS = {"+": "più ", "-": "meno "}


def cardinal(number: int) -> str:
    """Returns the Italian words of a whole number from 0 to 999,999,999,999: 23 is "ventitré", 2026
    "duemilaventisei"."""
    billions, rest = divmod(number, 1_000_000_000)
    millions, small = divmod(rest, 1_000_000)
    parts = [
        f"un {one}" if count == 1 else f"{_accented(_below_million(count))} {many}"
        for count, one, many in ((billions, "miliardo", "miliardi"), (millions, "milione", "milioni"))
        if count
    ]
    if small or not parts:
        parts.append(_accented(_below_million(small)))
    return " ".join(parts)


def ordinal(number: int, *, feminine: bool = False) -> str:
    """Returns the Italian ordinal of a whole number from 1: 3 is "terzo", 23 "ventitreesimo"."""
    if number < len(_ORDINALS):
        word = _ORDINALS[number]
    else:
        stem = _below_million(number)
        # Only "tre" and "sei" keep their last vowel: "ventunesimo", "ventitreesimo", "ventiseiesimo".
        kept = stem.endswith("sei") or (stem.endswith("tre") and stem != "tre")
        word = ("mill" if stem == "mille" else stem if kept else stem[:-1]) + "esimo"
    return word[:-1] + "a" if feminine else word


def numbers_in_words(text: str) -> str:
    """Returns `text` with every number in Italian words. A dash is "-" in `text`, and an apostrophe "'"."""
    text = _SHORT_YEAR.sub("", text)
    text = _ISO_DATE.sub(lambda found: _date(found[0], int(found[3]), int(found[2]), found[1]), text)
    text = _DATE.sub(lambda found: _date(found[0], int(found[1]), int(found[3]), found[4]), text)
    text = _FIRST_OF_MONTH.sub(lambda found: "primo" if found[1] is None else f"{found[1] or 'il'} primo", text)
    text = _PHONE.sub(_phone, text)
    text = _HOURS_BETWEEN.sub(" h e ", _HOURS_BEFORE.sub("ore ", text))
    text = _TIME_RANGE.sub(r"dalle \1 alle \2", text)
    text = _TIME.sub(lambda found: _time(found[1] or found[4], found[2] or found[5], found[3] or found[6]), text)
    text = _ONE_OCLOCK.sub(lambda found: _time(found[2], "1", "0") if found[2] else f"{found[1]}'una", text)
    text = _SCORE.sub(r"\1 a \2", text)
    text = _SLASHED.sub(_slashed, text)
    text = _RANGE.sub(_range, text)
    text = _TIMES.sub(lambda found: f"{found[1]} per " if found[1] else "per ", text)
    text = _SIGN.sub(lambda found: _SIGNS[found[1]], text)
    text = _PRICE.sub(_price, text)
    text = _PERCENT.sub(" per cento", text)
    text = _NUMERO.sub("numero ", text)
    text = _ORDINAL.sub(lambda found: _ordinal(found[0], int(found[1]), found[2]), text)
    text = _DEGREES.sub(_degrees, text)
    text = _MEASURE.sub(_measure, text)
    text = _ONE_THING.sub(_one_thing, text)
    # A digit beside a letter, as in "4K", is a word of its own.
    return _PLAIN.sub(
        lambda found: (
            (" " if text[: found.start()][-1:].isalpha() else "")
            + _plain(found[0])
            + (" " if text[found.end() :][:1].isalpha() else "")
        ),
        text,
    )


def _accented(word: str) -> str:
    return word[:-1] + "é" if word.endswith("tre") and word != "tre" else word


def _below_million(number: int) -> str:
    thousands, rest = divmod(number, 1000)
    if not thousands:
        return _below_thousand(rest)
    head = "mille" if thousands == 1 else _below_thousand(thousands) + "mila"
    return head + (_below_thousand(rest) if rest else "")


def _below_thousand(number: int) -> str:
    hundreds, rest = divmod(number, 100)
    head = "" if not hundreds else "cento" if hundreds == 1 else _SMALL[hundreds] + "cento"
    if head and not rest:
        return head
    if rest < len(_SMALL):
        low = _SMALL[rest]
    else:
        ten, unit = divmod(rest, 10)
        # The tens lose their last vowel before "uno" and "otto": "ventuno", "trentotto". So does "cento" before "otto".
        low = _TENS[ten] if not unit else (_TENS[ten][:-1] if unit in (1, 8) else _TENS[ten]) + _SMALL[unit]
    return (head[:-1] if head and low.startswith("ott") else head) + low


def _digits(digits: str) -> str:
    return " ".join(_SMALL[int(digit)] for digit in digits)


def _plain(number: str) -> str:
    """Returns the words of what _NUMBER matches."""
    if _GROUPED.fullmatch(number):
        number = number.replace(".", "")
    mark = "," if "," in number else "."
    whole, _, decimals = number.partition(mark)
    code = len(whole) > _MAX_DIGITS or (len(whole) > 1 and whole.startswith("0"))
    words = _digits(whole) if code else cardinal(int(whole))
    if not decimals:
        return words
    said = _digits(decimals) if decimals.startswith("0") or len(decimals) > 2 else cardinal(int(decimals))
    return f"{words} {'virgola' if mark == ',' else 'punto'} {said}"


def _counted(number: str, names: tuple[str, str]) -> str:
    one, many = names
    return one if number == "1" else f"{_plain(number)} {many}"


def _degrees(found: re.Match[str]) -> str:
    # Whoever writes "1°" alone came first, and is not cold.
    return "primo " if found[1] == "1" and not found[2] else _counted(found[1], ("un grado", "gradi")) + " "


def _measure(found: re.Match[str]) -> str:
    # "5G" is a network and "3M" a brand.
    return found[0] if found[2] in ("G", "M", "H") else _counted(found[1], _MEASURES[found[2].lower()])


def _date(written: str, day: int, month: int, year: str) -> str:
    """Returns the words of a date, or `written` when the numbers are no date."""
    if not (1 <= day <= 31 and 1 <= month <= 12):
        return written
    return f"{'primo' if day == 1 else cardinal(day)} {MONTHS[month - 1]} {cardinal(int(year))}"


def _time(lead: str | None, hour: str, minute: str) -> str:
    before = (lead or "").lower()
    at_midnight, at_one = _TIME_LEADS[before]
    minutes = f" e {cardinal(int(minute))}" if int(minute) else ""
    if int(hour) in (0, 24):
        words = f"{at_midnight}mezzanotte{minutes}"
    elif int(hour) == 1:
        words = f"{at_one}una{minutes}"
    else:
        words = f"{before} {cardinal(int(hour))}{minutes}".lstrip()
    return words[0].upper() + words[1:] if lead and lead[0].isupper() else words


def _phone(found: re.Match[str]) -> str:
    """Returns a telephone number in groups of digits, or what is written when it does not look like one."""
    written = found[0]
    country = re.match(r"\+(\d{1,2})[ ./-]?", written)
    prefix, rest = (country[1], written[country.end() :]) if country else ("", written)
    groups = re.split(r"[ ./-]", rest)
    mobile = groups[0].startswith("3") and len(groups[0]) >= 3 and 9 <= len("".join(groups)) <= 10
    if not (prefix or written.startswith("0") or mobile) or _GROUPED.fullmatch(written):
        return written
    if min(map(len, groups)) < 2:
        return written
    said = [_digits(part) for group in groups for part in _in_threes(group)]
    return ", ".join([f"più {cardinal(int(prefix))}", *said] if prefix else said)


def _in_threes(group: str) -> list[str]:
    """Returns a long group in parts of three digits, the last one of two to four."""
    if len(group) <= 4:
        return [group]
    starts = range(0, len(group) - 1, 3)
    return [group[start:] if start == starts[-1] else group[start : start + 3] for start in starts]


def _slashed(found: re.Match[str]) -> str:
    """Returns the words of `24/12` as a day, of `3/4` as a fraction, and of `8/10` as a mark."""
    first, second = found[1], found[2]
    day = bool(_DAY_BEFORE.search(found.string[: found.start()]))
    if not day and (first, second) in _FRACTIONS:
        return _FRACTIONS[first, second]
    dated = 1 <= int(first) <= 31 and 1 <= int(second) <= 12 and len(second) <= 2
    if dated and (day or second != "10") and (day or (first, second) != ("24", "7")):
        return f"{'primo' if int(first) == 1 else cardinal(int(first))} {MONTHS[int(second) - 1]}"
    return f"{first} su {second}"


def _range(found: re.Match[str]) -> str:
    """Returns `2-3` as "2 o 3", `10-15` as "da 10 a 15" and the result `3-1` as "3 a 1", with the digits left."""
    first, second, month = found[2], found[3], found[4] or ""
    low, high = int(first), int(second)
    if found[1]:
        return f"dalle {first} alle {second}{month}"
    if month:
        return f"{first} e {second}{month}" if high == low + 1 else f"dal {first} al {second}{month}"
    if high == low + 1:
        return f"{first} o {second}"
    if high <= low:
        return f"{first} a {second}"
    return f"dal {first} al {second}" if low >= 1000 else f"da {first} a {second}"


def _price(found: re.Match[str]) -> str:
    sign, amount, scale = (found[1], found[2], found[3]) if found[1] else (found[6], found[4], found[5])
    one, many = _CURRENCIES.get(sign, _CURRENCIES["€"])
    if scale:
        return f"{'un' if amount == '1' else _plain(amount)} {scale}{'' if scale == 'mila' else ' di'} {many}"
    number = amount.replace(".", "") if _GROUPED.fullmatch(amount) else amount.replace(".", ",")
    whole, _, decimals = number.partition(",")
    if len(decimals) > 2 or len(whole) > _MAX_DIGITS:
        return f"{_plain(amount)} {many}"
    units, cents = int(whole), int(decimals.ljust(2, "0")) if decimals else 0
    if not units and cents:
        return "un centesimo" if cents == 1 else f"{cardinal(cents)} centesimi"
    # "Due milioni di euro", but "due milioni e mezzo" is written in words by who means it.
    linked = " di" if units and units % 1_000_000 == 0 else ""
    words = one if units == 1 else f"{cardinal(units)}{linked} {many}"
    return f"{words} e {cardinal(cents)}" if cents else words


def _ordinal(written: str, number: int, mark: str | None) -> str:
    return ordinal(number, feminine=mark == "ª") if number else written


def _one_thing(found: re.Match[str]) -> str:
    """Returns "una volta", "un'ora", "uno zaino" or "un giorno" for a "1" before the name of a thing."""
    thing = found[1]
    word = thing.lower()
    if word in _NOT_THINGS:
        return f"uno {thing}"
    if word in _FEMININE or (word.endswith("a") and word not in _MASCULINE):
        return f"un'{thing}" if word[0] in "aeiou" else f"una {thing}"
    hard = word[0] == "z" or word.startswith(("gn", "ps")) or (word[0] == "s" and word[1:2] not in tuple("aeiou"))
    return f"uno {thing}" if hard else f"un {thing}"
