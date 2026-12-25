"""The short profile of the user (ADR 0097): which memories tell the basic facts about the user, and the few of them
that every prompt of a chat holds. Pure, except for the cached phrase lists: lyrveil.services.memory_retrieval reads
the memories."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType

from lyrveil.domain.personas import ChatPersona
from lyrveil.memory.consistency import PROTECTED_PROVENANCES, SINGLE_VALUED_SUBJECTS
from lyrveil.memory.retrieval import Candidate, doubted_subjects, estimate_tokens, has_relative_date, is_contested
from lyrveil.memory.text import negated_stems, stems
from lyrveil.memory.window import is_significant, phrase_patterns

# The most the block may cost by `estimate_tokens`, its heading included, and the longest fact it takes. A longer fact
# would leave the others out, and it still comes back when a message recalls it.
PROFILE_MAX_TOKENS = 150
MAX_FACT_CHARS = 120
# Only the tastes that matter: extraction gives less to a passing one.
MIN_TASTE_IMPORTANCE = 3

# The kinds that tell a basic fact. What the user asks not to say or do, a `boundary`, is about the user too, but it is
# no fact: the retrieval brings it to every prompt by itself.
PROFILE_KINDS = frozenset({"user_fact", "user_preference"})

WORK, HOME, FAMILY, ANIMALS, HEALTH, TASTES = "work", "home", "family", "animals", "health", "tastes"
# The order in which the block shows the facts, with the most facts of each category.
CATEGORIES: Mapping[str, int] = MappingProxyType({WORK: 2, HOME: 2, FAMILY: 3, ANIMALS: 2, HEALTH: 2, TASTES: 3})
# The order in which the categories choose their facts while there is room: a limit of health costs most to forget.
_CHOOSING = (HEALTH, WORK, HOME, FAMILY, ANIMALS, TASTES)
# The phrase list of a category, per language under `prompts/<code>/`, for a fact whose subject says nothing: one that
# the user wrote by hand, or a subject the model made up. Tastes have none: their kind tells them.
CUE_FILE = "profile_{category}.txt"
# The persona holds the name and the age (ADR 0048), and a birthday matters on one day a year.
_NOT_IN_PROFILE = frozenset({"user.name", "user.age", "user.birthday"})
_USER = frozenset({"user", "utente"})
# The first word of a subject such as `user.pet_name`, in the two languages the model writes keys in.
_SUBJECT_WORDS = {
    WORK: "employer job work workplace profession occupation company career office school university study studies "
    "lavoro azienda professione mestiere occupazione scuola universita università studi",
    HOME: "city home house residence hometown town living lives citta città casa residenza paese",
    FAMILY: "partner husband wife spouse boyfriend girlfriend fiance fiancee marriage family mother father parent "
    "parents sister sisters brother brothers sibling siblings son sons daughter daughters child children kids "
    "grandmother grandfather grandparents aunt uncle cousin nephew niece compagno compagna marito moglie fidanzato "
    "fidanzata famiglia madre padre mamma papa papà genitori sorella sorelle fratello fratelli figlio figlia figli "
    "nonna nonno nonni zia zio cugino cugina nipote",
    ANIMALS: "pet pets animal animals cat cats dog dogs animale animali gatto gatta gatti cane cani",
    HEALTH: "health allergy allergies intolerance intolerances diet illness disease condition medical medication "
    "disability salute allergia allergie intolleranza intolleranze dieta malattia farmaco farmaci",
    TASTES: "likes like loves dislikes dislike hates preference preferences favorite favourite tastes",
}
_CATEGORY_OF = MappingProxyType(
    {word: category for category, words in _SUBJECT_WORDS.items() for word in words.split()}
)


@dataclass(frozen=True)
class ProfileFact:
    """A memory in the profile of the user: `line` is the prompt line it gives, and `conversation_id` the chat it was
    learned in, None for a memory of the shared scope."""

    id: str
    kind: str
    content: str
    category: str
    conversation_id: str | None

    @property
    def line(self) -> str:
        """The fact on one line, with no label: only sure facts are here."""
        return f"- {' '.join(self.content.split())}"


def category_of(candidate: Candidate) -> str | None:
    """Returns which basic fact about the user the memory tells, one of CATEGORIES, or None.

    The subject decides, by its first word (`user.sister_job` is about the family), then the phrase lists of the
    memory's language. A preference is a taste unless it is about health.
    """
    if candidate.kind not in PROFILE_KINDS or candidate.subject_key in _NOT_IN_PROFILE:
        return None
    category = _subject_category(candidate.subject_key) or _cue_category(candidate)
    if candidate.kind == "user_preference" and category != HEALTH:
        return TASTES
    return category


def _subject_category(subject: str | None) -> str | None:
    if subject is None:
        return None
    parts = subject.split(".")
    word = parts[1] if len(parts) > 1 and parts[0] in _USER else parts[0]
    return _CATEGORY_OF.get(word.split("_")[0])


def _cue_category(candidate: Candidate) -> str | None:
    return next(
        (
            category
            for category in _CHOOSING
            if is_significant(
                candidate.content, phrase_patterns(candidate.language, CUE_FILE.format(category=category))
            )
        ),
        None,
    )


def _words(text: str, language: str | None) -> frozenset[str]:
    # The words a text says and the ones it denies, so that "Mangia carne" does not hold what "Non mangia carne" says.
    return frozenset(stems(text, language)) | {f"-{stem}" for stem in negated_stems(text, language)}


def _persona_tells_it(candidate: Candidate, category: str, about: str, known: frozenset[str]) -> bool:
    # Another city in the persona's text would stand against this one in every prompt, and nothing tells which is true.
    # The text tells it with a phrase of the category or with the words that this memory puts beside its value.
    if candidate.subject_key not in SINGLE_VALUED_SUBJECTS or candidate.value_text is None:
        return False
    beside = _words(candidate.content, candidate.language) - _words(candidate.value_text, candidate.language)
    cues = phrase_patterns(candidate.language, CUE_FILE.format(category=category))
    return bool(beside & known) or is_significant(about, cues)


def choose_profile(candidates: Sequence[Candidate], persona: ChatPersona, header: str) -> tuple[ProfileFact, ...]:
    """Returns the facts of the profile, the most important to keep first.

    `candidates` are the lasting memories about the user in use in the scope of the chat, sure and in doubt, without the
    ones that another chat replaces (settle_across_chats). Only a sure fact enters: active, said or confirmed by the
    user, in no contradiction and waiting for no review. A text that counts from the day it was said is left to the
    recalled memories, which show that day (ADR 0078), and so is a fact that adds no word to the persona's text or to
    the facts already chosen, and a value of a single-valued subject, such as the city, that the persona's text tells in
    its own way.

    Each category gives one fact, health first, then a second one, up to its maximum, while the lines and `header`, the
    heading they stand under, cost at most PROFILE_MAX_TOKENS. Inside a category the values of a single-valued subject
    come first, then the facts their subject places there, then the locked, the important and the newest ones. Nothing
    about the message, the time or the use of a memory counts, so the profile changes only when a fact, or the persona,
    does.
    """
    doubted = doubted_subjects(candidates)
    about = " ".join((persona.appearance, persona.about, persona.note))
    known = {language: _words(about, language) for language in {candidate.language for candidate in candidates}}
    waiting: dict[str, list[Candidate]] = {category: [] for category in CATEGORIES}
    for candidate in candidates:
        category = category_of(candidate)
        if (
            category is None
            or candidate.status != "active"
            or candidate.durability != "lasting"
            or candidate.provenance not in PROTECTED_PROVENANCES
            or is_contested(candidate, doubted)
            or (category == TASTES and candidate.importance < MIN_TASTE_IMPORTANCE and not candidate.locked)
            or len(candidate.content) > MAX_FACT_CHARS
            or has_relative_date(candidate)
            or _persona_tells_it(candidate, category, about, known[candidate.language])
        ):
            continue
        waiting[category].append(candidate)

    def rank(candidate: Candidate) -> tuple[bool, bool, bool, int, str]:
        single = candidate.subject_key in SINGLE_VALUED_SUBJECTS and candidate.value_text is not None
        placed = candidate.kind == "user_preference" or _subject_category(candidate.subject_key) is not None
        return single, placed, candidate.locked, candidate.importance, candidate.id

    for facts in waiting.values():
        facts.sort(key=rank, reverse=True)
    chosen: list[ProfileFact] = []
    subjects: set[str] = set()
    said: set[str] = set()
    room = PROFILE_MAX_TOKENS - estimate_tokens(header)
    for turn in range(max(CATEGORIES.values())):
        for category in _CHOOSING:
            if turn >= CATEGORIES[category]:
                continue
            while waiting[category]:
                candidate = waiting[category].pop(0)
                words = _words(candidate.content, candidate.language)
                if candidate.subject_key in subjects or words <= said | known[candidate.language]:
                    continue
                fact = ProfileFact(candidate.id, candidate.kind, candidate.content, category, candidate.conversation_id)
                cost = estimate_tokens(fact.line)
                if cost > room:
                    continue
                room -= cost
                said |= words
                if candidate.subject_key in SINGLE_VALUED_SUBJECTS:
                    subjects.add(candidate.subject_key)
                chosen.append(fact)
                break
    return tuple(chosen)


def shown_order(facts: Sequence[ProfileFact]) -> list[ProfileFact]:
    """Returns the facts in the order the prompt shows them: by category, then the oldest first, so a new fact moves no
    other one."""
    places = list(CATEGORIES)
    return sorted(facts, key=lambda fact: (places.index(fact.category), fact.id))
