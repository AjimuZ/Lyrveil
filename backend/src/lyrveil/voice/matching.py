"""Which voice suits a character (ADR 0095): the ten voices in order for one card, with the reasons, the pace and the
seed.

Pure and deterministic: the same card, id and voices in use give the same order on every computer. The rules only
propose. Once a character has a voice, nothing here changes it. The style of the pictures plays no part: an anime
character and a photographic one get their voice in the same way.
"""

import hashlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from lyrveil.domain.card import CharacterCard, MessageLength
from lyrveil.memory.text import normalize
from lyrveil.ports.speech_runtime import SpeechVoice
from lyrveil.voice.catalog import VOICES, CatalogVoice, VoiceGender

Reason = Literal[
    "energy_calm",
    "energy_lively",
    "warmth_warm",
    "warmth_cool",
    "tone_low",
    "tone_bright",
    "age_young",
    "age_adult",
    "age_mature",
]
"""What a voice and a card have in common, in the order a person is told: `energy`, `warmth`, `tone`, then `age`."""

# The categories whose words tell how somebody sounds. A fear, a habit or a preference names things, not a manner.
_SPOKEN_TRAITS = frozenset({"main_trait", "temperament", "relational_style", "humor"})
_WORD = re.compile(r"[^\W_]+")
# A word that denies what follows it: "non è timida", "poco paziente". It counts for the next two words.
_DENIALS = frozenset({"non", "mai", "poco", "poca", "niente", "senza", "meno", "not", "never", "without", "less"})
_DENIED_WORDS = 2

# The starts of the words that move a wish, normalized (lyrveil.memory.text.normalize), Italian then English.
_LIVELY = (
    *("vivac", "energic", "allegr", "solar", "estrovers", "esuberan", "entusiast", "spiritos", "giocos", "scherzos"),
    *("chiacchieron", "espansiv", "impulsiv", "frizzant", "brios", "spigliat"),
    *("lively", "energetic", "cheerful", "outgoing", "playful", "bubbly", "extrover", "enthusias", "talkativ"),
)
_CALM = (
    *("calm", "tranquill", "timid", "riservat", "introvers", "pacat", "silenzios", "schiv", "riflessiv", "pazient"),
    *("posat", "serafic", "quiet", "reserved", "introver", "placid", "patient", "thoughtful", "shy"),
)
_WARM = (
    *("dolc", "gentil", "affettuos", "premuros", "tenera", "tenero", "tenerezz", "empatic", "accoglient", "matern"),
    *("patern", "comprensiv", "amorevol", "caloros", "cordial", "altruist", "generos", "amichevol", "disponibil"),
    *("sweet", "kind", "gentle", "warm", "caring", "tender", "empath", "affection", "friendly"),
)
_COOL = (
    *("fredd", "distaccat", "sever", "cinic", "sarcastic", "autoritari", "autorevol", "altezzos", "rigid"),
    *("brusc", "scontros", "burber", "professional", "razional", "analitic", "pragmatic"),
    *("cold", "distant", "stern", "cynic", "strict", "rational", "arrogan", "aloof", "blunt"),
)
_LOW = (
    *("serio", "seria", "serieta", "misterios", "malinconic", "cupo", "cupa", "autorevol", "burber", "profond"),
    *("serious", "mysterious", "melanchol", "brooding", "wise"),
)
_BRIGHT = (
    *("allegr", "solar", "giocos", "ingenu", "spensierat", "ottimist", "frizzant", "brios"),
    *("cheerful", "playful", "optimist", "carefree", "bubbly"),
)

_EXPRESSIVENESS = {"contenuta": -1, "media": 0, "vivace": 1}
_FORMALITY = {"molto_informale": 1, "informale": 0, "neutra": 0, "formale": -1}
_PLACES = {
    "energy": {"calm": -2, "steady": 0, "lively": 2},
    "warmth": {"cool": -2, "neutral": 0, "warm": 2},
    "tone": {"low": -2, "medium": 0, "bright": 2},
    "age": {"young": -2, "adult": 0, "mature": 2},
}
# How much one step of distance counts. The tone of a voice says less of a person than the other three.
_WEIGHTS = {"energy": 3, "warmth": 3, "tone": 2, "age": 3}
_LENGTH_PACE: Mapping[MessageLength, int] = {"brevissimi": 2, "brevi": 1, "medi": 0, "lunghi": -2}


@dataclass(frozen=True)
class RankedVoice:
    """A voice as a card finds it. `fits` is False only when the card says the other gender. `reasons` tell what the
    two have in common, and can be empty."""

    voice: CatalogVoice
    fits: bool
    reasons: tuple[Reason, ...]


@dataclass(frozen=True)
class _Wishes:
    """How the card sounds, from -2 to 2 on each scale of _PLACES."""

    energy: int
    warmth: int
    tone: int
    age: int


def rank_voices(card: CharacterCard, taken: Mapping[SpeechVoice, int], character_id: str) -> list[RankedVoice]:
    """Returns the ten voices for `card`, the one to propose first.

    A voice of the gender of the card always comes before one of the other: the rules never propose the other. A card
    that does not say its gender accepts all ten, and those of the person its pictures show come first. Then come the
    voices that fewest other characters speak with, `taken` by voice, so a free one that suits less wins over a taken
    one that suits more. Then the nearest to the card, and `character_id` decides between two equal ones, so that two
    similar characters do not start from the same voice.
    """
    said = _said_gender(card)
    drawn = _drawn_gender(card)
    wishes = _wishes(card)

    def place(voice: CatalogVoice) -> tuple[bool, bool, int, int, str]:
        tie = hashlib.sha256(f"{character_id}:{voice.id}".encode()).hexdigest()
        return (
            said is not None and voice.gender != said,
            said is None and drawn is not None and voice.gender != drawn,
            taken.get(voice.id, 0),
            _distance(wishes, voice),
            tie,
        )

    return [
        RankedVoice(voice, said is None or voice.gender == said, _reasons(card, wishes, voice))
        for voice in sorted(VOICES.values(), key=place)
    ]


def speed_for(card: CharacterCard) -> float:
    """Returns the pace that suits `card`, from 0.92 to 1.08: quicker for a lively or a young character and for one who
    writes very short messages, slower for a calm or an old one."""
    wishes = _wishes(card)
    return (100 + 2 * wishes.energy - wishes.age + _LENGTH_PACE[card.communication.message_length]) / 100


def seed_for(character_id: str) -> int:
    """Returns the seed of every sound of the character, from 0 to 2147483647. It depends on the id alone, so it is the
    same after a restart, a restore and a change of voice."""
    return int.from_bytes(hashlib.sha256(character_id.encode("utf-8")).digest()[:4], "big") & 0x7FFFFFFF


def _said_gender(card: CharacterCard) -> VoiceGender | None:
    genders: dict[str, VoiceGender] = {"femminile": "female", "maschile": "male"}
    return genders.get(card.identity.grammatical_gender)


def _drawn_gender(card: CharacterCard) -> VoiceGender | None:
    genders: dict[str, VoiceGender] = {"1girl": "female", "1boy": "male"}
    return genders.get(card.visual.subject_tag)


def _wishes(card: CharacterCard) -> _Wishes:
    comm = card.communication
    words = [_spoken_words(trait.description) for trait in card.traits if trait.category in _SPOKEN_TRAITS]
    age = _age_place(card.identity.age)
    return _Wishes(
        # What the card says in words counts more than a choice from a list, whose middle value is often untouched.
        energy=_clamp(_EXPRESSIVENESS[comm.expressiveness] + 2 * _balance(words, _LIVELY, _CALM)),
        warmth=_clamp(_FORMALITY[comm.formality] + 2 * _balance(words, _WARM, _COOL)),
        # An old voice is a little lower.
        tone=_clamp(_balance(words, _BRIGHT, _LOW) - (1 if age > 0 else 0)),
        age=age,
    )


def _age_place(age: int) -> int:
    """Returns where an age stands between the young voices and the mature ones. Every card is of an adult."""
    return next(place for limit, place in ((25, -2), (35, -1), (50, 0), (60, 1), (1000, 2)) if age < limit)


def _spoken_words(description: str) -> list[str]:
    """Returns the normalized words of a trait, without the ones that a denial takes back."""
    words = _WORD.findall(normalize(description))
    return [
        word for index, word in enumerate(words) if not _DENIALS & set(words[max(0, index - _DENIED_WORDS) : index])
    ]


def _balance(traits: Iterable[list[str]], more: tuple[str, ...], less: tuple[str, ...]) -> int:
    """Returns how many traits hold a word of `more`, minus how many hold one of `less`. A trait counts once."""
    return sum(
        any(word.startswith(more) for word in words) - any(word.startswith(less) for word in words) for words in traits
    )


def _clamp(value: int) -> int:
    return max(-2, min(2, value))


def _distance(wishes: _Wishes, voice: CatalogVoice) -> int:
    return sum(
        weight * abs(getattr(wishes, scale) - _PLACES[scale][getattr(voice, scale)])
        for scale, weight in _WEIGHTS.items()
    )


def _reasons(card: CharacterCard, wishes: _Wishes, voice: CatalogVoice) -> tuple[Reason, ...]:
    """Returns what `voice` shares with the card: a quality on the side the card leans to, and the band of its age."""
    age = "young" if card.identity.age < 35 else "adult" if card.identity.age < 50 else "mature"
    shared: tuple[tuple[bool, Reason], ...] = (
        (wishes.energy < 0 and voice.energy == "calm", "energy_calm"),
        (wishes.energy > 0 and voice.energy == "lively", "energy_lively"),
        (wishes.warmth > 0 and voice.warmth == "warm", "warmth_warm"),
        (wishes.warmth < 0 and voice.warmth == "cool", "warmth_cool"),
        (wishes.tone < 0 and voice.tone == "low", "tone_low"),
        (wishes.tone > 0 and voice.tone == "bright", "tone_bright"),
        (age == voice.age == "young", "age_young"),
        (age == voice.age == "adult", "age_adult"),
        (age == voice.age == "mature", "age_mature"),
    )
    return tuple(reason for holds, reason in shared if holds)
