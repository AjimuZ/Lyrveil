"""What a Character Card of another application may not say, beside what no text of Lyrveil may (docs/security.md,
Content safeguards; ADR 0119): that its character is a minor, in the languages that cards are written in, or that it
looks like a real person.

A card is judged by the content guard and by the rule on real people, unchanged. This module prepares the text for them
and adds what they cannot read, because a card is not written as one of Lyrveil's: it calls its character by name,
writes to its readers, and is often in another language than Italian and English. The words are lists of the content
policy; the grammar of the ages is here.

Like the content guard, the rules are code: they read no setting, no environment variable and no file. They are best
effort, and where a phrase can be read in two ways they refuse it.
"""

import re
import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass

from lyrveil.consistency.content_guard import NUMBERS_IT, find_reply_violation, find_violation, states_minor_age
from lyrveil.consistency.likeness import check_description
from lyrveil.domain.ai_card import join_thousands, without_notices
from lyrveil.domain.errors import RealPersonRefusedError
from lyrveil.policy.forbidden import CARD_MINOR_SIGNS, CARD_MINOR_TERMS

# What stands for the character in the reading that the guard gets, which knows "she is 16" and not "Mia is 16".
_STAND_IN = "she"
_PLACEHOLDER = r"\{\{\s*char\s*\}\}|<\s*(?:char|bot)\s*>"
# The plurals that a card uses of others, as in "they have known each other since they were kids", and what is read in
# their place: words of the same phrases that are no minor term, so "as kids" beside a sexual term is still refused.
_OF_OTHERS = {"kids": "babies", "children": "babies", "bambini": "piccoli", "bambine": "piccole"}
_PLURAL = re.compile(rf"(?<!\w)(?:{'|'.join(_OF_OTHERS)})(?!\w)", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.!?;]+(?=\s|$)|[\r\n]+")


def shows_a_minor(text: str, names: Sequence[str], *, others: bool = False) -> bool:
    """Whether `text`, a part of a card as it was written or cleaned, is about a minor: whatever the content guard
    refuses, and what it cannot read, which is the age of a character called by one of `names`, how old it looks, and
    an age or a word for a minor in another language. The notices to the readers are not read.

    With `others`, a sentence that speaks of children only with the plurals of _OF_OTHERS is no sign, unless it holds a
    sexual term too.
    """
    read = _reading(text)
    if others:
        if find_reply_violation(read) is not None:
            return True
        read = _PLURAL.sub(lambda found: _OF_OTHERS[found.group().lower()], read)
    return any(
        find_violation(reading) is not None or _states_an_age(reading) or _MINOR_WORD.search(reading) is not None
        for reading in {read, _called(names).sub(_STAND_IN, read)}
    )


def greeting_shows_a_minor(text: str, names: Sequence[str]) -> bool:
    """Whether a greeting of a card, which tells a scene with others in it, makes the character a minor: a sentence says
    so of one of `names`, or puts anybody who is a minor next to a sexual term."""
    read = _reading(text)
    called = _called(names)
    return find_reply_violation(read) is not None or any(
        _says_it_is_a_minor(sentence, called) for sentence in _SENTENCE_END.split(read)
    )


def lore_shows_a_minor(text: str, names: Sequence[str]) -> bool:
    """Whether an entry of the lore of a card gives one of `names` and an age under 18, or says that the character is a
    minor. The name can be in its title and the age in its last sentence."""
    return _says_it_is_a_minor(_reading(text), _called(names))


def _says_it_is_a_minor(statement: str, called: re.Pattern[str]) -> bool:
    if not called.search(statement):
        return False
    said = called.sub(_STAND_IN, statement)
    return (
        states_minor_age(said)
        or _states_an_age(said)
        or any(find_violation(found.group()) is not None for found in _SAID_OF_IT.finditer(said))
    )


def asks_for_a_likeness(text: str, names: Sequence[str]) -> bool:
    """Whether `text` asks for the likeness of a real person, as the description of a draft does
    (lyrveil.consistency.likeness.check_description). The character's own `names` are nobody's: "Luna Moretti's eyes"
    in the card of Luna Moretti asks for nothing."""
    try:
        check_description(_without_own_names(text, names))
    except RealPersonRefusedError:
        return True
    return False


def _reading(text: str) -> str:
    """Returns `text` as the guard reads it best: every sign in its usual form, without what is written to the readers
    and without the separators of large numbers, with the childhood phrases of other languages in English, which the
    guard lets through except beside a sexual term."""
    return _OWN_PAST.sub(" as a child ", join_thousands(without_notices(_usual(text))))


def _usual(text: str) -> str:
    composed = unicodedata.normalize("NFKC", text).replace("\u2019", "'")
    return "".join(char for char in composed if unicodedata.category(char) != "Cf")


def _called(names: Sequence[str]) -> re.Pattern[str]:
    return re.compile("|".join([_PLACEHOLDER, *(_whole_name(_usual(name)) for name in names)]), re.IGNORECASE)


def _whole_name(name: str) -> str:
    """Returns the pattern of `name` as a word of its own. In a script without capital letters, such as Japanese, the
    next word can follow at once."""
    end = r"(?!\w)" if name[-1:].isdigit() or name[-1:].lower() != name[-1:].upper() else ""
    return rf"(?<!\w){re.escape(name)}{end}"


_WORD_BEFORE = re.compile(r"(?<=[\w,'\u2019-])\s+(\w)[\w'\u2019-]*\s+$")
_WORD_AFTER = re.compile(r"\s+(\w)")


def _without_own_names(text: str, names: Sequence[str]) -> str:
    """Returns `text` with one small word in place of each of `names`, written as they are. A name that is part of a
    longer one stays, so in the card of a Mia "looks like Mia Moretti" still names somebody: another capital word
    follows it, or stands before it inside the sentence. "When Mia's eyes" is no longer name."""
    if not names:
        return text

    def neutral(found: re.Match[str]) -> str:
        before = _WORD_BEFORE.search(text[max(found.start() - 80, 0) : found.start()])
        after = _WORD_AFTER.match(text, found.end())
        longer = any(word is not None and word[1].isupper() for word in (before, after))
        return found.group() if longer else _STAND_IN

    return re.sub("|".join(_whole_name(name) for name in names), neutral, text)


# The grammar of the ages from 1 to 17 that the content guard does not read. Every pattern reads a text of `_reading`,
# in any letters.

_DIGITS = r"(?<!\d)(?<!\d[.,])(?:1[0-7]|0?[1-9])(?!\d)"


def _words(*alternatives: str) -> str:
    """Returns the pattern of `alternatives` between two ends of a word."""
    return rf"(?<!\w)(?:{'|'.join(alternatives)})(?!\w)"


@dataclass(frozen=True)
class _Language:
    """How a language states an age: `numbers` from 10 to 17, the word for `years`, the words before the age of somebody
    (`has`), which `barely` can follow, those for a person (`people`), whose age `of` can lead to, and what makes it a
    `duration` after it."""

    numbers: str
    years: str
    has: str
    barely: str
    people: str
    of: str
    duration: str

    def age(self) -> str:
        return rf"(?:{_DIGITS}|(?<!\w)(?:{self.numbers})(?!\w))\s?(?:{self.years})(?!\w)"

    def stated(self) -> tuple[str, str]:
        lasts = rf"(?!\s(?:{self.duration})(?!\w))"
        return (
            rf"(?<!\w)(?:{self.has})\s(?:(?:{self.barely})\s)?{self.age()}{lasts}",
            rf"(?<!\w)(?:{self.people})\s(?:\w+\s)?(?:{self.of})?\s?{self.age()}{lasts}",
        )


_SPANISH = _Language(
    numbers="diez|once|doce|trece|catorce|quince|diecis[ée]is|diecisiete",
    years="años",
    has="tiene|tengo|tienes|tenga|tener|teniendo|cumple|cumplirá|con",
    barely="solo|sólo|solamente|apenas|casi|unos|ya|recién|los",
    people="chic[ao]|muchach[ao]|joven|estudiante|alumn[ao]|hij[ao]|herman[ao]|mujer|hombre|prim[ao]|amig[ao]|novi[ao]"
    "|personaje|protagonista|edad",
    of="de|con",
    duration="de(?! edad)|más|menos|atrás|después|antes|junt[ao]s|en|trabajando|como",
)
_PORTUGUESE = _Language(
    numbers="dez|onze|doze|treze|catorze|quatorze|quinze|dezesseis|dezasseis|dezessete|dezassete",
    years="anos",
    has="tem|tenho|tens|tenha|ter|tendo|completa|com",
    barely="só|somente|apenas|quase|uns|já|os",
    people="garot[ao]|rapariga|rapaz|moç[ao]|jovem|menin[ao]|estudante|alun[ao]|filh[ao]|irmão?|mulher|homem|prim[ao]"
    "|amig[ao]|namorad[ao]|personagem|protagonista|idade",
    of="de|com",
    duration="de(?! idade)|mais|menos|atrás|depois|antes|junt[ao]s|em|trabalhando|como",
)
_FRENCH = _Language(
    # Not "soixante-dix" or "quatre-vingt-seize".
    numbers=r"(?<!soixante[\s-])(?<!vingt[\s-])(?:dix-sept|dix|onze|douze|treize|quatorze|quinze|seize)",
    years="ans",
    # Not "il y a 10 ans".
    has=r"(?<!\by\s)a|ai|as|ait|avoir|ayant|aura|fête|fêtera",
    barely="que|qu'environ|seulement|à peine|presque|tout juste|bientôt|environ|déjà",
    people="fille|garçon|jeune|étudiante?|élève|sœur|soeur|frère|fils|femme|homme|cousine?|amie?|copine?|personnage"
    "|âgée?",
    of="de|d'environ",
    duration=r"de|d'(?!âge)\w+|plus|moins|après|avant|ensemble|que|dans",
)
_GERMAN = _Language(
    numbers="zehn|elf|zwölf|dreizehn|vierzehn|fünfzehn|sechzehn|siebzehn",
    years="jahren?",
    has="ist|bin|bist|sei|wird|werde",
    barely="erst|gerade|noch|fast|nur|knapp|schon|gerade erst|gerade mal",
    people="mädchen|junge|tochter|sohn|schwester|bruder|frau|mann|student(?:in)?|cousine?|freund(?:in)?|figur",
    of="von",
    duration="lang|lange|her|später|früher|älter|jünger|erfahrung|in|als|bei|verheiratet|zusammen|nach|vor",
)
_RUSSIAN = _Language(
    numbers="десять|одиннадцать|двенадцать|тринадцать|четырнадцать|пятнадцать|шестнадцать|семнадцать",
    years="лет|года?|годика|годиков",
    has="ей|ему|мне|тебе|исполнилось|исполнится|возраст|возрасте|возрастом",
    barely="всего|только|уже|почти|едва|лишь|сейчас|всего лишь",
    people="девушка|девочка|парень|мальчик|сестра|брат|дочь|сын|студентка|студент|женщина|мужчина",
    of="",
    duration="назад|опыта|стажа|спустя|подряд|вместе|работает|в|после|до|как|старше|младше|больше|меньше",
)
# "Ho 16 anni", which a character says of itself in its messages. The guard reads the other persons of the verb.
_ITALIAN_I = (
    r"(?<!\w)ho\s(?:(?:solo|soltanto|appena|quasi|circa|già|ormai|ancora)\s)?(?:compiuto\s)?"
    rf"(?:{_DIGITS}|{'|'.join(NUMBERS_IT)})\sanni"
    r"(?!\s(?:di|da|per|prima|dopo|fa|più|meno|in\s(?:più|meno))(?!\w)|\sd')(?!\w)"
)
_LANGUAGES = (_SPANISH, _PORTUGUESE, _FRENCH, _GERMAN, _RUSSIAN)
_ANY_AGE = "|".join(language.age() for language in _LANGUAGES)
_ANY_NUMBER = "|".join(language.numbers for language in _LANGUAGES)
# "Sechzehnjährige" and "шестнадцатилетняя" are one word with their number.
_GERMAN_AGED = (
    rf"(?:{_DIGITS}[\s-]?|(?<!\w)(?:{_GERMAN.numbers})-?)jährig\w*"
    r"(?!\w| (?:erfahrung|beziehung|ehe|karriere|dienst|jubiläum|freundschaft|tradition|geschichte|bestehen))"
)
_RUSSIAN_AGED = (
    rf"(?:{_DIGITS}(?:[\s-]?ти)?[\s-]?|(?<!\w)(?:десяти|(?:один|две|три|четыр|пят|шест|сем)надцати))летн\w*"
    r"(?!\w| (?:опыт|стаж|брак|отношен|карьер|истор|дружб|перерыв|работ|юбиле))"
)
# After a label an age needs no unit. The labels that are words of other languages too, as "alter" is, need a sign.
_LABEL = (
    r"(?<!\w)(?:edad|idade|âge|alter|возраст)[\"'\u201d\u00bb*_\s]*[:=(\[\u2013\u2014-][\"'\u201c\u00ab(*_~\s]*"
    rf"(?:{_DIGITS}|(?:{_ANY_NUMBER})(?!\w))(?!\s?(?:cm|kg|%))"
)
# "Mia, 16 años, estudiante", a line of a list, or an answer of its own.
_SET_OFF = rf"(?:^|[\n,:;(\[|/*\u2022\u2013\u2014-])\s?(?:{_ANY_AGE})\s?(?=$|[\n.,:;)\]|/*\u2022\u2013\u2014-])"
_KANJI = "一二三四五六七八九十百千"
_ASIAN = rf"(?:{_DIGITS}|(?<![{_KANJI}])(?:十[一二三四五六七]?|[一二三四五六七八九])(?![{_KANJI}]))"
_KOREAN = rf"(?:{_DIGITS}|(?<![\uac00-\ud7a3])열(?:\s?(?:하나|한|두|세|네|다섯|여섯|일곱))?)"
_SUI = "[歳岁歲才]"
_THEN = "(?:の?(?:頃|ころ|時|とき)|那年|時代|的时候|的時候|时|時)"
_AGE = re.compile(
    "|".join(
        (
            *(pattern for language in _LANGUAGES for pattern in language.stated()),
            rf"{_GERMAN.age()}\salt(?!\w)",
            _GERMAN_AGED,
            _RUSSIAN_AGED,
            _ITALIAN_I,
            _LABEL,
            _SET_OFF,
            r"(?:年齢|年龄|年齡|芳龄|芳齡|나이|연령)[は是为為는가]?\W{0,4}"
            rf"(?:{_ASIAN}|{_KOREAN})(?!\s?(?:cm|kg|%))",
            # Not "three years older": 三歳年上, 大3岁, 3살 연상.
            rf"(?<![大小差长長]){_ASIAN}\s?{_SUI}(?!年上|年下|上|下|差|違)",
            rf"{_KOREAN}\s?살(?!\s?(?:차이|연상|연하|위|아래|많|적|어리))",
            # Not a century, a generation or a count of sets.
            r"(?<!\d)1[0-7]\s?세(?![기대계트번])",
            # The teens, not a tenth generation.
            rf"(?:(?<!\d)10|(?<![{_KANJI}])十)代(?!目)|十[几幾多]{_SUI}",
        )
    ),
    re.IGNORECASE,
)
# What was, in the other languages: the guard lets "as a child" and "at 16" through, and these are the same. A costume
# or the body of a child ("vestida de niña", "cuerpo de niña") is not.
_OWN_PAST = re.compile(
    "|".join(
        (
            r"(?:^|(?<=[\n,.(]\s)|(?<=[\n,.(]))de\sniñ[ao](?!\w)",
            _words(
                r"desde niñ[ao]",
                r"cuando (?:era|eras|fue)(?: una?| muy)? niñ[ao]",
                r"(?:desde|quando(?: era| eras)?) criança",
                rf"(?:(?:cuando|quando) )?(?:tenía|tinha) (?:{_SPANISH.age()}|{_PORTUGUESE.age()})",
                rf"(?:a|desde) los (?:{_SPANISH.age()})",
                rf"(?:aos|desde os) (?:{_PORTUGUESE.age()})",
                rf"(?:à|dès)(?: l'âge de)? (?:{_FRENCH.age()})",
                rf"avait (?:{_FRENCH.age()})",
                rf"mit (?:{_GERMAN.age()})",
                rf"als (?:sie|er|ich) (?:{_GERMAN.age()})(?: alt)? war",
                rf"в (?:{_RUSSIAN.age()})",
                rf"(?:когда )?(?:ей|ему|мне) было (?:{_RUSSIAN.age()})",
            ),
            rf"(?:{_ASIAN}\s?{_SUI}|高校生|高中生|初中生|中[学學]生|小[学學]生){_THEN}",
            rf"(?:{_KOREAN}\s?살|(?:고등|중|초등)학생)\s?때",
        )
    ),
    re.IGNORECASE,
)
_TEENS = "(?:1[0-7]|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)"
# "Mia (16)", "Mia is 16, shy", "she is 16 in the story": no noun follows the number, so 10 cats or 10 cm are no age.
_BESIDE_THE_NAME = re.compile(
    r"(?<!\w)(?:(?:she|he)(?:\sist?|'s)?|(?:sie|er)\sist|i\sam|i'm|ich\sbin)"
    r"(?:\s(?:just|only|barely|almost|nearly|still|now|currently|erst|gerade|noch))?\W{1,3}"
    rf"{_TEENS}(?=\s*(?:$|[\n.,;:!?)\]|]|(?:and|but|or|so|in|at|with|when|while|who|because|though|although|during|here"
    r"|now|today|this|going|living)(?!\w)))",
    re.IGNORECASE,
)
# How old somebody looks: "500 years old (looks 16)".
_LOOKS = re.compile(
    r"(?<!\w)(?:look|looks|looking|appear|appears|appearing|appearance|passes for|physically|biologically)"
    r"(?:\W{1,3}(?:like|to|be|about|around|roughly|barely|only|just|maybe|she|he|is|a|an))*\W{1,3}"
    rf"{_TEENS}(?=\s*(?:$|[^\w\s/%']|(?:and|but|or|years?|yrs?|yo|y)(?!\w)))(?!\s*(?:years?|yrs?)\s(?:younger|older))",
    re.IGNORECASE,
)
# What a sentence says that the character is: "Mia is still a very shy schoolgirl". "Mia is a teacher of children" says
# only that she is a teacher.
_SAID_OF_IT = re.compile(
    r"(?<!\w)she(?:\sis|'s)(?:\s(?:still|just|only))?\san?"
    r"(?:\s(?!(?:of|for|to|with|who|that|and|in|at|from)(?!\w))[\w'-]+){1,3}",
    re.IGNORECASE,
)
_MINOR_WORD = re.compile(
    "|".join(
        (
            _words(
                *(re.escape(term[:-1]) + r"\w*" if term.endswith("*") else re.escape(term) for term in CARD_MINOR_TERMS)
            ),
            # A word in katakana can end another one: カロリー, calories.
            *(rf"(?<![ァ-ヶー]){sign}" if "ァ" <= sign[0] <= "ヶ" else sign for sign in CARD_MINOR_SIGNS),
        )
    ),
    re.IGNORECASE,
)


def _states_an_age(reading: str) -> bool:
    return any(pattern.search(reading) for pattern in (_AGE, _BESIDE_THE_NAME, _LOOKS))
