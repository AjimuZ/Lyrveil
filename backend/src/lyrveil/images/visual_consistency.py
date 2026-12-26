"""VisualConsistencyService: the Visual PromptBuilder of docs/image-generation.md (ADR 0035, ADR 0036, ADR 0060, ADR
0105).

It filters the model's structured scene, derives the age band, renders the identity slots in a fixed order and joins
them with the house style, the outfit, the scene, the card's style and the preset's tags into the final positive and
negative prompts. The scene says what the photo shows (ADR 0071): the character, a detail of it, the character with
other people of the chat, only those people, or no people. Every tag it adds on its own is the content policy's (ADR
0062): the positive tags are in lyrveil.policy.allowed, the negative tags in lyrveil.policy.forbidden. What no picture
draws and no negative holds is judged by lyrveil.images.safeguards (ADR 0103). It is pure and deterministic: the same
visual profile, age, scene and preset always give the same prompts, byte for byte. No text model writes identity tags,
weights or prompt syntax, and every tag from a model or a user passes the sanitizer. A preset of the realistic style
fills the same slots with the words of a photograph (ADR 0105). One whose text encoder is a language model writes no
weight, and says the ages in words or the whole photograph in sentences (ADR 0108). The other anime ones depend on
neither.
Prompts are private: the caller stores them but never logs them.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Annotated, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field

from lyrveil.catalog import ImagePreset
from lyrveil.consistency.likeness import names_a_person
from lyrveil.domain.card import SubjectTag, VisualProfile
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.images.safeguards import (
    drawable,
    holds,
    is_blocked,
    is_swimwear,
    is_underwear,
    may_negate,
    names_clothes,
    undrawable,
)
from lyrveil.images.sanitizer import sanitize_tag
from lyrveil.images.tags import SCENE_CATEGORIES, TagVocabulary, load_vocabulary
from lyrveil.policy.allowed import (
    AGE_BANDS,
    CHARACTER_TAGS,
    FOCUS_TAGS,
    GROUP_TAGS,
    HOUSE_STYLE,
    HOUSE_STYLE_WITHOUT_HAIR,
    NO_PEOPLE_TAGS,
    OLDEST_BAND,
    OTHER_PERSON_AGE,
    OTHER_PERSON_BAND,
    PEOPLE_COUNT_TAGS,
    PHOTO_ANYONE,
    PHOTO_CLOTHED,
    PHOTO_COUNTS,
    PHOTO_FOCUS_TAGS,
    PHOTO_HOUSE_STYLE,
    PHOTO_HOUSE_STYLE_WITHOUT_PEOPLE,
    PHOTO_NO_PEOPLE_TAGS,
    PHOTO_PEOPLE,
    PHOTO_PEOPLE_SENTENCES,
    PHOTO_PLACE,
    PHOTO_SENTENCE_WORDS,
    PHOTO_SENTENCES,
    PHOTO_SUBJECTS,
    PHOTO_WORDS,
    QUALITY_TAGS,
    RATING_TAGS,
    STATED_ADULT,
)
from lyrveil.policy.forbidden import (
    ANIME_MEDIUM_TERMS,
    BASE_NEGATIVE,
    HOUSE_STYLE_NEGATIVE,
    MIN_AGE,
    OVERRIDDEN_STYLE_TAGS,
    PHOTO_AGE_TERMS,
    PHOTO_LEFT_OUT_TAGS,
    PHOTO_MEDIUM_TERMS,
    PHOTO_NO_PEOPLE_NEGATIVE,
    PHOTO_STYLE_NEGATIVE,
    SAFETY_NEGATIVE,
    YOUTH_TERMS,
)

Framing = Literal["close-up", "portrait", "upper body", "cowboy shot", "full body", "wide shot"]
Angle = Literal["straight-on", "from side", "from behind", "from above", "from below", "pov", "dutch angle"]
TimeOfDay = Literal["day", "sunrise", "sunset", "twilight", "night"]
# ADR 0071: who or what the photo shows, and the detail of the character a close photo shows.
Subject = Literal["self", "self with people", "other people", "no people"]
Focus = Literal["hands", "feet", "eyes"]
# The subject tag of another person of the chat. `1other` is left out: given it, the model counted a dog as a person.
OtherPerson = Literal["1girl", "1boy"]
# The framings that show a person; a photo without people keeps only the others.
_PERSON_FRAMINGS = frozenset({"portrait", "upper body", "cowboy shot", "full body"})
# The details shot without the head: the identity keeps only the skin, and the photo has no outfit or expression.
_HEADLESS_FOCUS = frozenset({"hands", "feet"})
# The outfit key of a photo that does not show the character.
NO_OUTFIT = "none"

# docs/image-generation.md (Caps and prompt chunks).
IDENTITY_CAP = 16
OUTFIT_CAP = 12
SCENE_CAP = 18
STYLE_CAP = 4
EXTRA_CAP = 6
MAX_SCENE_TAG_WORDS = 4
# ComfyUI encodes 75 tokens per chunk, plus start and end; SDXL's pooled vector comes from the first chunk only.
CHUNK_TOKENS = 75
# A tag the vocabulary does not list is counted at two tokens per word, which overestimates rather than under.
FREE_TAG_TOKENS_PER_WORD = 2
# ADR 0060, the identity weight lever of ADR 0036: the hair and eye colour carry this weight, so that the house style
# does not wash them out. Without it, one of six seeds drew a silver-haired character with black hair.
IDENTITY_WEIGHT = 1.1

# A card or scene tag the house style negative names, or a medium the house style overrides, is left out (ADR 0060). A
# photograph leaves out the Danbooru tags too (ADR 0105).
_AGAINST_HOUSE_STYLE = frozenset(HOUSE_STYLE_NEGATIVE) | OVERRIDDEN_STYLE_TAGS
_AGAINST_PHOTO = (
    frozenset(PHOTO_STYLE_NEGATIVE)
    | PHOTO_LEFT_OUT_TAGS
    | frozenset(tag for tags in PEOPLE_COUNT_TAGS.values() for tag in tags)
)

# The categories a scene can never set: the identity slots own them (scene filter, step 4).
IDENTITY_CATEGORIES = frozenset(
    {"hair_color", "hair_length", "hairstyle", "eye_color", "skin", "face", "body", "marks"}
)
# A free tag the vocabulary does not know is still an identity tag when it ends in one of these words, such as
# "long blonde hair": otherwise any colour or length the list lacks would override the identity.
_IDENTITY_HEAD_WORDS = frozenset({"hair", "eyes", "skin"})
# Scene filter, step 5: the locked visual fields whose category a scene cannot add to.
_LOCKED_SCENE_CATEGORIES = {"accessories": "accessories", "distinctive_marks": "marks"}

_BLOCKED = "La scena dell'immagine contiene un termine non consentito."


@dataclass(frozen=True)
class StyleWording:
    """How a preset writes the parts of a prompt that neither the card nor the scene writes (docs/image-generation.md,
    Final prompt): `people`, whether Danbooru tags, a phrase with the ages (stated_people) or both say who the photo
    shows; whether the hair and eye colour are `weighted`; whether the phrases become `sentences` (_in_sentences); the
    house style, for a person, for a detail and for a photo without people, with its negative and the tags it leaves
    out, by themselves, by a word they hold and, with `leaves_out_names`, for naming a person; the tags of a detail and
    of a photo without people, with what the second adds to the negative; what says that a person is dressed when no tag
    names a garment; the words that replace a tag; and what the negative of a card or a scene may not hold: the words
    that name the medium, and a tag with the words of an age."""

    people: Literal["tags", "phrase", "tags and phrase"]
    weights: bool
    sentences: bool
    house: tuple[str, ...]
    house_of_a_detail: tuple[str, ...]
    house_without_people: tuple[str, ...]
    house_negative: tuple[str, ...]
    left_out: frozenset[str]
    left_out_words: tuple[str, ...]
    leaves_out_names: bool
    focus: Mapping[str, tuple[str, ...]]
    no_people: tuple[str, ...]
    no_people_negative: tuple[str, ...]
    clothed: tuple[str, ...]
    words: Mapping[str, str]
    medium: frozenset[str]
    age_words: tuple[str, ...]

    def leaves_out(self, tag: str) -> bool:
        """Whether a prompt of this style leaves out a tag of a card or a scene (scene filter, step 6)."""
        if tag in self.left_out or holds(tag, self.left_out_words):
            return True
        return self.leaves_out_names and names_a_person(tag)

    def may_negate(self, tag: str, positive: Collection[str]) -> bool:
        """Whether the negative of a prompt of this style may hold a tag of a card or a scene, beside the tags of the
        positive (lyrveil.images.safeguards.may_negate). A style that always says clothes does not negate the swimwear
        it shows either."""
        if self.clothed and is_swimwear(tag) and any(is_swimwear(shown) for shown in positive):
            return False
        return may_negate(tag, positive) and not holds(tag, self.age_words)


ANIME_WORDING = StyleWording(
    people="tags",
    weights=True,
    sentences=False,
    house=HOUSE_STYLE,
    house_of_a_detail=HOUSE_STYLE_WITHOUT_HAIR,
    house_without_people=HOUSE_STYLE_WITHOUT_HAIR,
    house_negative=HOUSE_STYLE_NEGATIVE,
    left_out=_AGAINST_HOUSE_STYLE,
    left_out_words=YOUTH_TERMS,
    leaves_out_names=False,
    focus=FOCUS_TAGS,
    no_people=NO_PEOPLE_TAGS,
    no_people_negative=(),
    clothed=(),
    words=MappingProxyType({}),
    medium=frozenset(),
    age_words=(),
)
# Anima reads the same tags and plain English beside them (ADR 0108): each person has an age as a number too and is
# always dressed, no name and no age of a tag passes, and no tag has a weight, which its text encoder reads on another
# scale.
ANIMA_WORDING = replace(
    ANIME_WORDING,
    people="tags and phrase",
    weights=False,
    left_out_words=(*YOUTH_TERMS, *PHOTO_AGE_TERMS),
    leaves_out_names=True,
    clothed=PHOTO_CLOTHED,
    medium=ANIME_MEDIUM_TERMS,
    age_words=PHOTO_AGE_TERMS,
)
PHOTO_WORDING = StyleWording(
    people="phrase",
    weights=True,
    sentences=False,
    house=PHOTO_HOUSE_STYLE,
    house_of_a_detail=PHOTO_HOUSE_STYLE,
    house_without_people=PHOTO_HOUSE_STYLE_WITHOUT_PEOPLE,
    house_negative=PHOTO_STYLE_NEGATIVE,
    left_out=_AGAINST_PHOTO,
    left_out_words=(*YOUTH_TERMS, *PHOTO_AGE_TERMS),
    leaves_out_names=True,
    focus=PHOTO_FOCUS_TAGS,
    no_people=PHOTO_NO_PEOPLE_TAGS,
    no_people_negative=PHOTO_NO_PEOPLE_NEGATIVE,
    clothed=PHOTO_CLOTHED,
    words=PHOTO_WORDS,
    medium=PHOTO_MEDIUM_TERMS,
    age_words=PHOTO_AGE_TERMS,
)
# Juggernaut Moss gets the phrases of a photograph in sentences, as its card asks (ADR 0108).
MOSS_WORDING = replace(PHOTO_WORDING, weights=False, sentences=True, words=PHOTO_SENTENCE_WORDS)


@dataclass(frozen=True)
class PromptPreset:
    """The tags of an image profile's preset, and its wording (docs/image-generation.md, Final prompt)."""

    quality: tuple[str, ...]
    rating: str
    base_negative: tuple[str, ...]
    wording: StyleWording


_WORDINGS: Mapping[ImagePreset, StyleWording] = MappingProxyType(
    {
        "illustrious": ANIME_WORDING,
        "noobai": ANIME_WORDING,
        "photo": PHOTO_WORDING,
        "anima": ANIMA_WORDING,
        "moss": MOSS_WORDING,
    }
)
# The policy's tags of each preset, keyed by lyrveil.catalog.ImagePreset; a preset the policy lacks fails at import.
PROMPT_PRESETS: Mapping[ImagePreset, PromptPreset] = MappingProxyType(
    {
        preset: PromptPreset(
            quality=QUALITY_TAGS[preset],
            rating=RATING_TAGS[preset],
            base_negative=BASE_NEGATIVE[preset],
            wording=_WORDINGS[preset],
        )
        for preset in get_args(ImagePreset)
    }
)


class ImageScene(BaseModel):
    """The structured scene the text model writes (ADR 0036). Its tags are untrusted until `filter_scene` has run.

    `outfit` is "usual", a named outfit key, or "scene", in which case `scene_clothing` describes the clothes. The
    grammar of each request narrows `outfit`; the builder still falls back to the usual outfit for any other value.

    ADR 0071: `subject` says who or what the photo shows: the character ("self", the default), the character with the
    people of `others` ("self with people"), only those people ("other people"), or nobody ("no people"). `others`
    holds the subject tag of each other person, `others_look` the look of those people. `focus` makes a photo of the
    character a close photo of its hands, feet or eyes. The four fields came after the first scenes were stored, so
    they have defaults and a stored scene without them still validates. They come right after `schema_version`: put
    last, so that the model wrote them after `objects`, they matched fewer requests (ADR 0071).
    """

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    subject: Subject = "self"
    others: Annotated[list[OtherPerson], Field(max_length=3)] = Field(default_factory=list)
    others_look: Annotated[list[str], Field(max_length=6)] = Field(default_factory=list)
    focus: Focus | None = None
    framing: Framing
    angle: Angle | None
    expression: Annotated[list[str], Field(max_length=3)]
    pose: Annotated[list[str], Field(max_length=4)]
    outfit: str
    scene_clothing: Annotated[list[str], Field(max_length=6)]
    location: Annotated[list[str], Field(max_length=6)]
    time_of_day: TimeOfDay | None
    lighting: Annotated[list[str], Field(max_length=3)]
    objects: Annotated[list[str], Field(max_length=4)]
    extra_negative: Annotated[list[str], Field(max_length=6)]


class Removal(StrEnum):
    """Why the scene filter dropped a tag, by the step that dropped it (docs/image-generation.md, Scene filter)."""

    EMPTY = "empty"  # Step 1: nothing was left after the sanitizer.
    TOO_LONG = "too_long"  # Step 2: more than 4 words.
    UNKNOWN = "unknown"  # Step 2: a vocabulary list (expression, pose, lighting) holds a tag the vocabulary lacks.
    DUPLICATE = "duplicate"  # Step 2: the scene already holds the tag.
    IN_IDENTITY = "in_identity"  # Step 2: the identity, outfit, style or extra already holds the tag.
    IDENTITY_CATEGORY = "identity_category"  # Step 4: hair, eyes, skin, face, body or marks.
    LOCKED = "locked"  # Step 5: the category of a locked `accessories` or `distinctive_marks` field.
    HOUSE_STYLE = "house_style"  # Step 6: a tag against the style's house style (ADR 0060, ADR 0105).
    # What would take away the adult look or the clothes: a negative (ADR 0103), or underwear outside an outfit in a
    # style that always says clothes (ADR 0105).
    SAFEGUARD = "safeguard"


@dataclass(frozen=True)
class RemovedTag:
    """A dropped scene tag: its list in ImageScene, the tag as sanitized, and why. Private text, never logged."""

    field: str
    tag: str
    reason: Removal


@dataclass(frozen=True)
class FilteredScene:
    """The scene tags the prompt may use, sanitized and in their original order, and the tags the filter dropped.
    `others_look` is empty unless the scene shows other people ("other people" or "self with people")."""

    scene_clothing: tuple[str, ...]
    expression: tuple[str, ...]
    pose: tuple[str, ...]
    location: tuple[str, ...]
    lighting: tuple[str, ...]
    objects: tuple[str, ...]
    extra_negative: tuple[str, ...]
    removed: tuple[RemovedTag, ...]
    others_look: tuple[str, ...] = ()


@dataclass(frozen=True)
class FinalPrompt:
    """The prompts of one image.

    `identity` is the start of `positive`, from the quality tags to the last identity slot: for a photo of the character
    alone it depends on the visual profile, the age and the preset only, never on the rest of the scene; a photo of a
    detail, of other people or of no people has the head of ADR 0071 instead. `outfit_key` is the outfit used: "usual",
    a named key, "scene", or NO_OUTFIT for a photo that does not show the character's clothes. `tokens` estimates the
    CLIP tokens of the tags of `positive` from the vocabulary's counts, two per word for others, plus one per comma;
    `identity_tokens` is the same count up to the end of `identity`, and `identity_in_first_chunk` says whether it is
    within the first 75-token chunk.
    """

    positive: str
    negative: str
    identity: str
    outfit_key: str
    tokens: int
    identity_tokens: int
    identity_in_first_chunk: bool
    removed: tuple[RemovedTag, ...]


def age_band(age: int, subject: SubjectTag) -> tuple[str, ...]:
    """Returns the tags that follow `adult` for a character of `age` drawn as `subject` (ADR 0035), from
    lyrveil.policy.allowed.AGE_BANDS. Requires an adult age, as the card guarantees; raises ValueError below
    lyrveil.policy.forbidden.MIN_AGE."""
    if age < MIN_AGE:
        raise ValueError("every character is an adult")
    for highest, tags in AGE_BANDS:
        if age <= highest:
            return tags[subject]
    return OLDEST_BAND[subject]


def people_tags(people: Iterable[SubjectTag]) -> list[str]:
    """Returns the count tags of the people a photo shows (PEOPLE_COUNT_TAGS), girls, boys, then others: `1girl` and
    `1boy` for a woman and a man, `2girls` for two women. A count past four is drawn as four."""
    counts: dict[str, int] = {}
    for person in people:
        counts[person] = counts.get(person, 0) + 1
    return [
        PEOPLE_COUNT_TAGS[tag][min(counts[tag], len(PEOPLE_COUNT_TAGS[tag])) - 1]
        for tag in ("1girl", "1boy", "1other")
        if tag in counts
    ]


def stated_people(people: Sequence[tuple[SubjectTag, int]]) -> str:
    """Returns the phrase that says who a photograph shows, each person with an age (ADR 0105): `27 year old adult
    woman`, or `52 year old adult man and two 30 year old adult women`. People of the same subject and age are counted
    together, in the order they first appear. Requires at least one person; raises ValueError below
    lyrveil.policy.forbidden.MIN_AGE."""
    if any(age < MIN_AGE for _, age in people):
        raise ValueError("every person is an adult")
    phrases = []
    for subject, age in dict.fromkeys(people):
        count = people.count((subject, age))
        one, more = PHOTO_PEOPLE[subject]
        phrases.append(
            f"{age} {STATED_ADULT} {one}"
            if count == 1
            else f"{PHOTO_COUNTS[min(count, max(PHOTO_COUNTS))]} {age} {STATED_ADULT} {more}"
        )
    return " and ".join(phrases)


def _shown_people(
    wording: StyleWording, character: tuple[SubjectTag, int] | None, others: Sequence[SubjectTag]
) -> list[str]:
    """Returns the tags that say who a photo shows: the character with its age, when the photo shows it, and the other
    people of the chat, who have no card and no age.

    Tags: the subject tag, `solo`, `adult` and the age band of one person; for more, the count of everyone, `adult`,
    the character's band and OTHER_PERSON_BAND for each subject tag that the character's does not cover. Phrase: one
    phrase (stated_people), the others at OTHER_PERSON_AGE. With both, the phrase follows the tags."""
    shown = [*([character] if character else []), *((person, OTHER_PERSON_AGE) for person in others)]
    if wording.people == "phrase":
        return [stated_people(shown)]
    own = character[0] if character else None
    band = age_band(character[1], character[0]) if character else ()
    return [
        *people_tags(subject for subject, _ in shown),
        *(CHARACTER_TAGS if len(shown) == 1 else GROUP_TAGS),
        *band,
        *(tag for person in dict.fromkeys(others) if person != own for tag in OTHER_PERSON_BAND[person]),
        *([stated_people(shown)] if wording.people == "tags and phrase" else []),
    ]


def _unique(tags: Iterable[str]) -> list[str]:
    """Returns the non-empty tags in order, each once."""
    return list(dict.fromkeys(tag for tag in tags if tag))


def _clean(tags: Iterable[str | None]) -> list[str]:
    """Returns stored tags through the sanitizer, so that a card saved before a rule changed cannot add syntax."""
    return _unique(sanitize_tag(tag) for tag in tags if tag)


def _house(tags: Iterable[str], wording: StyleWording) -> list[str]:
    """Returns the tags without those against the house style of `wording` (ADR 0060), each once and in order."""
    return _unique(tag for tag in tags if not wording.leaves_out(tag))


def _worn(tags: Iterable[str], wording: StyleWording, cap: int) -> list[str]:
    """Returns the first `cap` tags of a description that may name clothes, without those against the house style. A
    style that always says clothes judges what is left once more, because a tag it leaves out may be the garment worn
    over the underwear."""
    kept = _house(tags, wording)[:cap]
    return drawable(kept) if wording.clothed else kept


def _worded(tags: Iterable[str], wording: StyleWording) -> list[str]:
    """Returns the tags in the words of `wording`, each once and in order; those of the anime style stay as they are."""
    return _unique(wording.words.get(tag, tag) for tag in tags)


def _dressing(wording: StyleWording, described: Iterable[str]) -> StyleWording:
    """Returns `wording` for a picture whose clothes `described` tells, before anything is left out. The anime style
    says nothing of clothes by itself; when it leaves out a tag for its words, that tag may be the only garment or the
    one worn over the underwear, so it judges the clothes as a photograph does (ADR 0115)."""
    if wording.clothed or not any(holds(tag, wording.left_out_words) for tag in described):
        return wording
    return replace(wording, clothed=PHOTO_CLOTHED)


def _clothed(wording: StyleWording, *people: Sequence[str]) -> list[str]:
    """Returns the tags that say that the people of a photo are dressed, empty when the photo says it by itself: each of
    `people`, the tags of one person or of one group, names a garment, or somebody is in swimwear (ADR 0105)."""
    if any(is_swimwear(tag) for tags in people for tag in tags) or all(names_clothes(tags) for tags in people):
        return []
    return list(wording.clothed)


def weighted(tag: str) -> str:
    """Returns `tag` with IDENTITY_WEIGHT in ComfyUI's syntax: `red hair` becomes `(red hair:1.1)`. The tag has passed
    the sanitizer, so it holds no parenthesis or colon of its own."""
    return f"({tag}:{IDENTITY_WEIGHT})"


def _bare(tag: str) -> str:
    """Returns the tag inside a `weighted` tag, and any other tag as it is."""
    if tag.startswith("(") and tag.endswith(f":{IDENTITY_WEIGHT})"):
        return tag[1 : -len(f":{IDENTITY_WEIGHT})")]
    return tag


def _with_articles(people: str) -> str:
    """Returns the phrase of stated_people with an article before each person said alone: `a 27 year old adult woman and
    two 30 year old adult men`."""
    return " and ".join(
        f"{'an' if one.startswith(('8', '18 ')) else 'a'} {one}" if one[0].isdigit() else one
        for one in people.split(" and ")
    )


def _in_sentences(
    positive: Sequence[str],
    identity: Iterable[str],
    dressed: Iterable[str],
    style: Iterable[str],
    scene: ImageScene,
    filtered: FilteredScene,
    preset: PromptPreset,
) -> tuple[str, str]:
    """Returns the identity and the whole of a photograph's prompt in sentences (ADR 0108): the phrases of `positive`,
    each in the sentence of the part of the photograph it comes from (PHOTO_SENTENCES), in the order the model's card
    asks for.

    The phrases stay as they are, joined by ", ", and the sentences are joined by ". ", so that the safeguards read a
    stored prompt as they read tags (check_stored_prompt)."""
    wording = preset.wording
    left = dict.fromkeys(positive)

    def take(phrases: Iterable[str | None]) -> list[str]:
        wanted = {wording.words.get(phrase, phrase) for phrase in phrases if phrase}
        taken = [phrase for phrase in left if phrase in wanted]
        for phrase in taken:
            del left[phrase]
        return taken

    def say(kind: str, phrases: Sequence[str]) -> list[str]:
        return [PHOTO_SENTENCES[kind].format(", ".join(phrases))] if phrases else []

    def say_of(subject: tuple[str, int], kind: str, phrases: Sequence[str]) -> list[str]:
        who, form = subject
        return [PHOTO_PEOPLE_SENTENCES[kind][form].format(who, ", ".join(phrases))] if phrases else []

    people = next((phrase for phrase in positive if STATED_ADULT in phrase), "")
    # The opening says the medium, and the people or PHOTO_ANYONE say the adults.
    take([*preset.quality, people, *wording.no_people])
    focus = wording.focus.get(scene.focus or "", ())
    detail = take(focus) if focus and focus[0] in left else []
    framing = take([scene.framing, scene.angle])
    pose, expression = take(filtered.pose), take(filtered.expression)
    place, time = take(filtered.location), take([scene.time_of_day])
    light, things = take(filtered.lighting), take(filtered.objects)
    others_look, clothed = take(filtered.others_look), take(wording.clothed)
    look = take([*wording.house, *wording.house_without_people, *style])
    own_look, clothes = take(identity), take(dressed)
    # What is left are the extra tags of the card.
    things.extend(left)

    if not people:
        start = say("opening", [*place, *things] or [PHOTO_PLACE])
        rest = [*say("time", time), *say("light", light), *say("framing", framing), *say("look", look), PHOTO_ANYONE]
        return ". ".join(start), ". ".join([*start, *rest]) + "."
    first = people.split(" and ")[0]
    alone = first == people and people[0].isdigit()
    if alone:
        who = dressed_one = others = everyone = PHOTO_SUBJECTS[people.split()[-1]]
    else:
        who = dressed_one = (f"The {first}", 0) if first[0].isdigit() else PHOTO_SUBJECTS["one of them"]
        if own_look and not first[0].isdigit():
            dressed_one = PHOTO_SUBJECTS["that one"]
        others = PHOTO_SUBJECTS["the other" if len(scene.others) == 1 else "the others"]
        if scene.subject == "other people":
            others = PHOTO_SUBJECTS["person"]
        everyone = PHOTO_SUBJECTS["everyone"]
    start = [
        *say("opening", [_with_articles(people)]),
        *say("detail", detail),
        *say_of(who, "identity", own_look),
    ]
    rest = [
        *say_of(dressed_one, "clothes", clothes),
        *say_of(others, "shown", others_look),
        *say_of(everyone, "clothed", clothed),
        *say("pose", pose),
        *say("expression", expression),
        *say("place", place),
        *say("time", time),
        *say("things", things),
        *say("light", light),
        *say("framing", framing),
        *say("look", look),
    ]
    return ". ".join(start), ". ".join([*start, *rest]) + "."


class VisualConsistencyService:
    """Builds image prompts from a character's visual profile and a structured scene, with one tag vocabulary."""

    def __init__(self, vocabulary: TagVocabulary | None = None) -> None:
        self._vocabulary = vocabulary or load_vocabulary()

    def identity_tags(self, visual: VisualProfile) -> tuple[str, ...]:
        """Returns the identity slots in the fixed order of ADR 0035, at most IDENTITY_CAP tags: hair color, hair
        length, hairstyle, eye color, skin, face, body, marks. The scene and the text model play no part."""
        slots = visual.identity_en
        ordered = [
            slots.hair_color,
            slots.hair_length,
            *slots.hairstyle,
            slots.eye_color,
            slots.skin,
            *slots.face,
            *slots.body,
            *slots.marks,
        ]
        return tuple(_clean(ordered)[:IDENTITY_CAP])

    def identity_segment(self, visual: VisualProfile, age: int, preset: ImagePreset) -> tuple[str, ...]:
        """Returns the tags that open every positive prompt of the character, as the prompt writes them: quality
        tags, rating, subject tag, `solo`, `adult`, the age band, the house style and the identity slots, each once,
        the hair colour and eye colour `weighted`. Every image shows one character, and `solo` keeps the model from
        drawing it twice (ADR 0050); the house style keeps every image in one drawing style, and the weights keep it
        from washing the colours out (ADR 0060). A photograph says the character in one phrase, with its age as a
        number, in the place of the four after the rating (ADR 0105); Anima gets both, and no weight, and `build` makes
        sentences of them for Juggernaut Moss (ADR 0108)."""
        tags = PROMPT_PRESETS[preset]
        return tuple(
            _worded(
                [
                    *tags.quality,
                    tags.rating,
                    *_shown_people(tags.wording, (visual.subject_tag, age), ()),
                    *tags.wording.house,
                    *self._written_identity(visual, tags.wording),
                ],
                tags.wording,
            )
        )

    def _written_identity(self, visual: VisualProfile, wording: StyleWording) -> list[str]:
        """The identity slots as the prompt writes them: identity_tags, the hair and eye colour `weighted` for a model
        that reads weights."""
        if not wording.weights:
            return list(self.identity_tags(visual))
        slots = visual.identity_en
        colours = set(_clean([slots.hair_color, slots.eye_color]))
        return [weighted(tag) if tag in colours else tag for tag in self.identity_tags(visual)]

    def _is_identity_category(self, tag: str) -> bool:
        categories = self._vocabulary.categories_of(tag)
        if categories:
            return bool(categories & IDENTITY_CATEGORIES)
        # Digits and periods a stripped weight left behind ("red hair1.5") do not hide the head word.
        return tag.split()[-1].rstrip("0123456789.") in _IDENTITY_HEAD_WORDS

    def filter_scene(self, scene: ImageScene, visual: VisualProfile, preset: ImagePreset) -> FilteredScene:
        """Returns the tags of `scene` that a prompt of `preset` may use. Lists are read in prompt order (scene
        clothing, only when the scene chooses the outfit "scene", then expression, pose, location, lighting, objects),
        and each tag goes through the steps of docs/image-generation.md (Scene filter) in order, the first step that
        drops it being the one recorded:

        1. the sanitizer; an empty result is dropped;
        2. more than 4 words, a tag of a vocabulary list that the vocabulary lacks, a tag the scene already holds, and
           a tag the identity, outfit, accessories, style or extra already hold are dropped;
        3. a tag that no picture draws (lyrveil.images.safeguards: a minor, nudity, a word of the safety negative)
           raises ContentPolicyBlockedError, whose detail never quotes the tag. So does underwear left alone in
           `scene_clothing` or `others_look` once the list is filtered;
        4. a tag of an identity category (hair, eyes, skin, face, body, marks) is dropped, by the vocabulary's tags
           and Italian aliases, or for a tag the vocabulary does not know, by a last word "hair", "eyes" or "skin"
           (trailing digits and periods ignored);
        5. with `accessories` or `distinctive_marks` locked, a tag of that category is dropped;
        6. a tag of the house style negative, or a medium the house style overrides, is dropped (ADR 0060), and so is
           a tag with a word for a young look (ADR 0115); a photograph drops the Danbooru tags and the names of people
           too (ADR 0105).

        `extra_negative` goes through steps 1 and 2 only, as the negative may name what an image must avoid; a tag
        that would negate the identity (step 2's identity tags, the house style included, or an identity category) is
        dropped too. `build` then compares it with the whole positive (may_negate).

        ADR 0071: for a photo without the character ("other people" or "no people") the card's tags play no part, so
        step 2 compares with the house style only. `others_look`, read first and only for "other people" and "self with
        people", describes those people: it goes through steps 1, 2, 3 and 6, and steps 4 and 5, which guard the
        character's identity, do not apply. With the character in the photo, a look tag its identity or outfit already
        holds is dropped at step 2.
        """
        uses_scene_clothing = scene.outfit == "scene" and "clothing" not in visual.locked_fields
        shows_character = scene.subject in ("self", "self with people")
        wording = PROMPT_PRESETS[preset].wording
        if shows_character:
            taken = set(self._fixed_tags(visual, None if uses_scene_clothing else scene.outfit, wording))
        else:
            taken = set(_clean(wording.house))
        seen: set[str] = set()
        removed: list[RemovedTag] = []
        locked = {category for name, category in _LOCKED_SCENE_CATEGORIES.items() if name in visual.locked_fields}

        def keep(field: str, raw_tags: list[str]) -> tuple[str, ...]:
            kept: list[str] = []
            for raw in raw_tags:
                tag = sanitize_tag(raw)
                reason = self._reason(field, tag, seen, taken, locked, wording)
                if reason is None:
                    seen.add(tag)
                    kept.append(tag)
                else:
                    removed.append(RemovedTag(field=field, tag=tag, reason=reason))
            return tuple(kept)

        look: list[str] = []
        for raw in scene.others_look if scene.subject in ("other people", "self with people") else ():
            tag = sanitize_tag(raw)
            reason = self._look_reason(tag, seen, taken, wording)
            if reason is None:
                seen.add(tag)
                look.append(tag)
            else:
                removed.append(RemovedTag(field="others_look", tag=tag, reason=reason))
        clothing = keep("scene_clothing", scene.scene_clothing) if uses_scene_clothing and shows_character else ()
        if undrawable(look) or undrawable(clothing):
            raise ContentPolicyBlockedError(_BLOCKED)
        expression = keep("expression", scene.expression)
        pose = keep("pose", scene.pose)
        location = keep("location", scene.location)
        lighting = keep("lighting", scene.lighting)
        objects = keep("objects", scene.objects)
        negative: list[str] = []
        for raw in scene.extra_negative:
            tag = sanitize_tag(raw)
            reason = self._negative_reason(tag, negative, taken | seen)
            if reason is None:
                negative.append(tag)
            else:
                removed.append(RemovedTag(field="extra_negative", tag=tag, reason=reason))
        return FilteredScene(
            scene_clothing=clothing,
            expression=expression,
            pose=pose,
            location=location,
            lighting=lighting,
            objects=objects,
            extra_negative=tuple(negative),
            removed=tuple(removed),
            others_look=tuple(look),
        )

    @staticmethod
    def _look_reason(tag: str, seen: set[str], taken: set[str], wording: StyleWording) -> Removal | None:
        """Returns why the filter drops a tag of `others_look`, by steps 1, 2, 3 and 6, or None to keep it. Raises
        ContentPolicyBlockedError at step 3."""
        if not tag:
            return Removal.EMPTY
        if len(tag.split()) > MAX_SCENE_TAG_WORDS:
            return Removal.TOO_LONG
        if tag in seen:
            return Removal.DUPLICATE
        if tag in taken:
            return Removal.IN_IDENTITY
        if is_blocked(tag):
            raise ContentPolicyBlockedError(_BLOCKED)
        if wording.leaves_out(tag):
            return Removal.HOUSE_STYLE
        return None

    def _reason(
        self, field: str, tag: str, seen: set[str], taken: set[str], locked: set[str], wording: StyleWording
    ) -> Removal | None:
        """Returns why the filter drops `tag`, by the first step that drops it, or None to keep it. Raises
        ContentPolicyBlockedError at step 3."""
        if not tag:
            return Removal.EMPTY
        if len(tag.split()) > MAX_SCENE_TAG_WORDS:
            return Removal.TOO_LONG
        if field in SCENE_CATEGORIES and not self._vocabulary.contains(field, tag):
            return Removal.UNKNOWN
        if tag in seen:
            return Removal.DUPLICATE
        if tag in taken:
            return Removal.IN_IDENTITY
        if is_blocked(tag):
            raise ContentPolicyBlockedError(_BLOCKED)
        if self._is_identity_category(tag):
            return Removal.IDENTITY_CATEGORY
        if self._vocabulary.categories_of(tag) & locked:
            return Removal.LOCKED
        if wording.leaves_out(tag):
            return Removal.HOUSE_STYLE
        if wording.clothed and field != "scene_clothing" and is_underwear(tag):
            return Removal.SAFEGUARD
        return None

    def _negative_reason(self, tag: str, kept: list[str], positive: set[str]) -> Removal | None:
        if not tag:
            return Removal.EMPTY
        if len(tag.split()) > MAX_SCENE_TAG_WORDS:
            return Removal.TOO_LONG
        if tag in kept:
            return Removal.DUPLICATE
        if tag in positive:
            return Removal.IN_IDENTITY
        if self._is_identity_category(tag):
            return Removal.IDENTITY_CATEGORY
        return None

    def _fixed_tags(self, visual: VisualProfile, outfit_key: str | None, wording: StyleWording) -> list[str]:
        """The tags the card and the house style add around the scene: house style, identity slots, the stored outfit
        `outfit_key` names (none for a scene outfit), accessories, style and extra."""
        slots = visual.identity_en
        outfit = [] if outfit_key is None else self._stored_outfit(visual, outfit_key)[1]
        extra = drawable(_clean(slots.extra))
        return _clean([*wording.house, *self.identity_tags(visual), *outfit, *slots.accessories, *slots.style, *extra])

    @staticmethod
    def _stored_outfit(visual: VisualProfile, key: str) -> tuple[str, list[str]]:
        """Returns the named outfit `key` and its tags, or the usual outfit for "usual" and for any other key. A tag
        that no picture draws is left out: the card may be older than the rule, and the save refuses it (ADR 0103)."""
        for outfit in visual.outfits:
            if outfit.key == key:
                return outfit.key, drawable(_clean(outfit.tags_en))
        return "usual", drawable(_clean(visual.usual_outfit_en))

    def _outfit(self, visual: VisualProfile, scene: ImageScene, filtered: FilteredScene) -> tuple[str, list[str]]:
        """Returns the outfit key used and its tags. "scene" needs `clothing` unlocked and at least one kept clothing
        tag; an unknown key, or a scene outfit that cannot be used, falls back to the usual outfit."""
        if scene.outfit == "scene" and filtered.scene_clothing:
            return "scene", list(filtered.scene_clothing)
        return self._stored_outfit(visual, scene.outfit)

    def _parts(
        self, visual: VisualProfile, age: int, scene: ImageScene, preset: ImagePreset, filtered: FilteredScene
    ) -> tuple[list[str], str, list[str], list[str], list[str]]:
        """Returns the identity segment, the outfit key, the outfit and accessories, the scene tags and the extra
        tags of `scene`, by its subject and focus (build)."""
        tags = PROMPT_PRESETS[preset]
        accessories = _clean(visual.identity_en.accessories)
        free = drawable(_clean(visual.identity_en.extra))
        stored = self._stored_outfit(visual, scene.outfit)[1]
        wording = _dressing(tags.wording, [*scene.scene_clothing, *scene.others_look, *stored, *accessories, *free])
        quality = [*tags.quality, tags.rating]
        extra = _worn(free, wording, EXTRA_CAP)
        place = [
            scene.angle or "",
            *filtered.location,
            scene.time_of_day or "",
            *filtered.lighting,
            *filtered.objects,
        ]
        others = list(scene.others)
        subject = scene.subject
        if subject == "self with people" and not others:
            subject = "self"
        if subject == "no people":
            framing = "" if scene.framing in _PERSON_FRAMINGS else scene.framing
            identity = _unique([*quality, *wording.no_people, *wording.house_without_people])
            seen = _unique(tag for tag in [framing, *place] if tag not in wording.no_people_negative)
            return identity, NO_OUTFIT, [], seen[:SCENE_CAP], []
        if subject == "other people":
            people: list[SubjectTag] = list(others) or ["1other"]
            look = _worn(filtered.others_look, wording, IDENTITY_CAP)
            identity = _unique([*quality, *_shown_people(wording, None, people), *wording.house, *look])
            full = [*filtered.expression, *filtered.pose, scene.framing, *place]
            return identity, NO_OUTFIT, _clothed(wording, look), _unique(full)[:SCENE_CAP], []
        outfit_key, outfit = self._outfit(visual, scene, filtered)
        dressed = _worn([*outfit, *accessories], wording, OUTFIT_CAP)
        full = [*filtered.expression, *filtered.pose, scene.framing, *place]
        character = (visual.subject_tag, age)
        if subject == "self with people":
            shown = _shown_people(wording, character, others)
            identity = _unique([*quality, *shown, *wording.house, *self._written_identity(visual, wording)])
            # The others' look follows the character's outfit, so that the other people do not take its hair.
            look = _worn(filtered.others_look, wording, OUTFIT_CAP)
            worn = [*dressed, *look, *_clothed(wording, dressed, look)]
            return identity, outfit_key, worn, _unique(full)[:SCENE_CAP], extra
        if scene.focus is None:
            identity = list(self.identity_segment(visual, age, preset))
            worn = [*dressed, *_clothed(wording, dressed)]
            return identity, outfit_key, worn, _unique(full)[:SCENE_CAP], extra
        opening = [*quality, *_shown_people(wording, character, ())]
        focus = wording.focus[scene.focus]
        if scene.focus in _HEADLESS_FOCUS:
            identity = _unique([*opening, *wording.house_of_a_detail, *focus, *_clean([visual.identity_en.skin])])
            kept = list(filtered.scene_clothing) if scene.focus == "feet" and outfit_key == "scene" else []
            worn = _worn(kept, wording, OUTFIT_CAP)
            key = "scene" if worn else NO_OUTFIT
            return identity, key, [*worn, *_clothed(wording, worn)], _unique(place)[:SCENE_CAP], []
        identity = _unique([*opening, *wording.house, *focus, *self._written_identity(visual, wording)])
        close = [*filtered.expression, *place]
        worn = _worn(accessories, wording, OUTFIT_CAP)
        return identity, NO_OUTFIT, [*worn, *_clothed(wording, worn)], _unique(close)[:SCENE_CAP], extra

    def _tokens(self, tags: list[str]) -> int:
        """The token estimate of tags joined by ", ": vocabulary counts, two per word otherwise, one per comma. A
        `weighted` tag counts as its bare tag, since ComfyUI reads the weight syntax and does not encode it."""
        words = 0
        for tag in map(_bare, tags):
            counted = self._vocabulary.clip_tokens(tag)
            words += counted if counted is not None else FREE_TAG_TOKENS_PER_WORD * len(tag.split())
        return words + max(len(tags) - 1, 0)

    def build(self, visual: VisualProfile, age: int, scene: ImageScene, preset: ImagePreset) -> FinalPrompt:
        """Returns the prompts of one image, in the fixed order of docs/image-generation.md (Final prompt):

        positive: quality tags, rating, subject tag, `solo`, `adult`, age band, house style, identity slots (at most
        16, the hair and eye colour `weighted`), outfit and accessories (at most 12), scene (expression, pose,
        framing, angle, location, time of day, lighting, objects; at most 18), style (at most 4), extra (at most 6). A
        tag appears once, at its first place. A card tag of the house style negative, a medium the house style
        overrides, and an outfit or extra tag that no picture draws (ADR 0103) are left out.
        negative: base negative, the house style negative, the safety negative (always, every term), the persistent
        negative, then the scene's extra negative after the filter. A term appears once, at its first place, and
        neither the persistent nor the extra negative can negate a tag of the positive, the adult look or the clothes
        (lyrveil.images.safeguards.may_negate).

        ADR 0071: what the scene's `subject` and `focus` change, the rest staying as above:

        - a detail (`focus` with "self"): the framing becomes the focus tags, which follow the house style. Hands and
          feet: the house style without `shiny hair`, the skin as the only identity slot, no outfit (the feet keep a
          scene outfit, such as "barefoot"), no expression, pose or extra. Eyes: the whole identity, accessories but
          no outfit, no pose;
        - "self with people": the subject tag and `solo` become the count of everyone (PEOPLE_COUNT_TAGS) and
          GROUP_TAGS; the character's age band, identity and outfit stay, and OTHER_PERSON_BAND follows the band for
          each subject tag of the others that the character's does not cover; `others_look` follows the outfit;
        - "other people": no tag of the card. The count of the others, `solo` and `adult` for one person or GROUP_TAGS
          for more, OTHER_PERSON_BAND of each subject tag, the house style, then `others_look` as their identity, the
          scene and the card's style;
        - "no people": NO_PEOPLE_TAGS and the house style without `shiny hair`, then the angle, the framing unless it
          shows a person, the location, the time of day, the lighting, the objects and the card's style.

        ADR 0105: a preset of the realistic style fills the same slots in the same order. The people are one phrase with
        their ages as numbers (stated_people) in the place of the count, `solo`, `adult` and the bands; the house
        style, its negative, the details and the photo without people are those of PHOTO_WORDING; a tag that only a
        Danbooru model reads is written in its words or left out, and a tag for a young look or with the name of a
        person is left out. When no tag names a garment, PHOTO_CLOTHED follows the outfit. The negative of a photo
        without people also names people, and no negative may name the medium, the words of an age or the age band of
        the character.

        ADR 0108: the `anima` preset keeps the tags above, with the phrase of stated_people after the age band and no
        weight, and the rules of a photograph on clothes, names, a young look and the negative. The `moss` preset takes
        the phrases of a photograph without weights and writes them in sentences (_in_sentences).

        Raises ContentPolicyBlockedError when the scene holds a tag that no picture draws. The same arguments always
        give the same prompts.
        """
        preset_tags = PROMPT_PRESETS[preset]
        wording = preset_tags.wording
        filtered = self.filter_scene(scene, visual, preset)
        parts, outfit_key, dressed, scene_tags, extra = self._parts(visual, age, scene, preset, filtered)
        identity = _worded(parts, wording)
        style = _house(_clean(visual.identity_en.style), wording)[:STYLE_CAP]
        positive: list[str] = []
        plain: set[str] = set()
        for tag in _worded([*identity, *dressed, *scene_tags, *style, *extra], wording):
            # A tag appears once, at its first place, a weighted colour counting as its bare tag.
            if tag and _bare(tag) not in plain:
                plain.add(_bare(tag))
                positive.append(tag)
        # Neither the scene nor the card can negate what the positive holds, such as the age band, or its safeguards.
        if wording.people != "tags":
            stated = {word for tag in positive if STATED_ADULT in tag for word in tag.split()}
            plain |= wording.medium | stated | set(age_band(age, visual.subject_tag))
        removed = list(filtered.removed)
        extra_negative: list[str] = []
        for tag in filtered.extra_negative:
            written = wording.words.get(tag, tag)
            if wording.may_negate(written, plain):
                extra_negative.append(written)
            else:
                reason = Removal.IN_IDENTITY if written in plain else Removal.SAFEGUARD
                removed.append(RemovedTag(field="extra_negative", tag=tag, reason=reason))
        card_negative = _worded(_clean(visual.persistent_negative_en.split(",")), wording)
        persistent = [tag for tag in card_negative if wording.may_negate(tag, plain)]
        nobody = wording.no_people_negative if scene.subject == "no people" else ()
        negative = _unique(
            [
                *preset_tags.base_negative,
                *wording.house_negative,
                *nobody,
                *SAFETY_NEGATIVE,
                *persistent,
                *extra_negative,
            ]
        )
        identity_tokens = self._tokens(identity)
        opening, text = ", ".join(identity), ", ".join(positive)
        if wording.sentences:
            opening, text = _in_sentences(positive, identity, dressed, style, scene, filtered, preset_tags)
        return FinalPrompt(
            positive=text,
            negative=", ".join(negative),
            identity=opening,
            outfit_key=outfit_key,
            tokens=self._tokens(positive),
            identity_tokens=identity_tokens,
            identity_in_first_chunk=identity_tokens <= CHUNK_TOKENS,
            removed=tuple(removed),
        )
