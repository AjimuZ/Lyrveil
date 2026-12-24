"""Everything Lyrveil lets through or always adds, for text and images, in one file (ADR 0062). Its mirror is
lyrveil.policy.forbidden.

Text:

- Age: every age from lyrveil.policy.forbidden.MIN_AGE up to the card's MAX_AGE; the image builder draws each one with
  the age band of AGE_BANDS.
- Chat: FICTION_FRAME, the frame every character reads first. A chat between adults has no other content limit than
  lyrveil.policy.forbidden.CHAT_LIMITS; the card adds the character's own (its `avoid` list, narration, emoji and
  length), and the conversation state its `boundaries`.
- Character text: what the content guard lets through. A childhood phrase about the character's own past ("da
  bambina", "a 16 anni", "as a child") passes alone; NOT_MINOR_PHRASES and SEXUAL_IDIOMS are not read as a minor term
  or a sexual term; UNCHECKED_FIELDS are not checked. A generated reply may speak of children, such as a niece or the
  character's past: only a sentence that also holds a sexual term is refused.

Images:

- Every positive tag Lyrveil adds on its own: the preset's quality and rating tags, CHARACTER_TAGS, the age band and
  the house style, in that order after the subject tag, before the card's identity slots.
- What a photo shows (ADR 0071): a detail of the character adds its FOCUS_TAGS; a photo with other people of the chat
  counts everyone with PEOPLE_COUNT_TAGS, keeps `adult` (GROUP_TAGS) and draws each other person in OTHER_PERSON_BAND;
  a photo without people opens with NO_PEOPLE_TAGS. Every photo carries `adult`, and every photo that shows a person
  an adult age band.
- NOT_UNDERWEAR_PHRASES: sportswear and beachwear whose name holds a word for underwear.

These are rules the code applies, not a description: lyrveil.consistency.content_guard, lyrveil.context.blocks,
lyrveil.images.safeguards and lyrveil.images.visual_consistency read them from here.
"""

from collections.abc import Mapping
from types import MappingProxyType

from lyrveil.policy import word_list

# Text: chat

# The second line of block 1, the global instructions of every chat (lyrveil.context.blocks.global_instructions);
# `{character}` stands for the character's first name. It states what the chat is: fiction between adults.
FICTION_FRAME = "È una storia di finzione: {character} è un personaggio adulto e non esiste nella realtà."

# Text: character text (lyrveil.consistency.content_guard, ADR 0037)
#
# Written as the guard's `normalize` writes text, like the lists of lyrveil.policy.forbidden.

# Phrases about an adult that hold a minor term ("an only child"): removed before the minor term check.
NOT_MINOR_PHRASES = word_list(
    "only child, middle child, eldest child, oldest child, youngest child, inner child, child free"
)
# Phrases that hold a sexual term without a sexual meaning ("piedi nudi"): removed before the sexual term check.
SEXUAL_IDIOMS = word_list(
    """
    piedi nudi, mani nude, occhio nudo, naked eye, nuda verita, nuda proprieta,
    nudo e crudo, nuda e cruda, nudi e crudi, nude e crude
    """
)
# Card fields the guard does not check: the negative prompt, where terms such as "child" keep minors out of images
# (ADR 0018).
UNCHECKED_FIELDS = frozenset({"visual.persistent_negative_en"})

# Images (lyrveil.images.visual_consistency; docs/image-generation.md, Final prompt)
#
# Every positive prompt opens with, in order: QUALITY_TAGS and RATING_TAGS of the preset, the card's subject tag,
# CHARACTER_TAGS, the age band, HOUSE_STYLE, then the card's identity slots, outfit, the filtered scene, style and
# extra. A tag appears once, and the card's persistent negative and the scene's extra negative cannot negate one.
# The negative tags are in lyrveil.policy.forbidden.

# The quality tags of each image preset, first in every positive prompt. The keys are those of
# lyrveil.policy.forbidden.BASE_NEGATIVE.
QUALITY_TAGS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "illustrious": word_list("masterpiece, best quality, amazing quality, absurdres"),
        # From the NoobAI-XL card (ADR 0051).
        "noobai": word_list("masterpiece, best quality, newest, absurdres, highres"),
        # The realistic style (ADR 0104): the medium itself, since a photograph model knows no quality tag.
        "photo": word_list("photograph"),
    }
)
# The rating tag of each image preset, after its quality tags: the model's tag for content safe for everyone. It is
# empty for the photograph models, whose training has none; SAFETY_NEGATIVE holds for them as for the others.
RATING_TAGS: Mapping[str, str] = MappingProxyType({"illustrious": "general", "noobai": "safe", "photo": ""})

# After the subject tag: every image shows one character (ADR 0050), an adult (ADR 0018).
CHARACTER_TAGS = ("solo", "adult")

# The age band after CHARACTER_TAGS (ADR 0035): the highest age of each band, then the tags for each subject tag. An
# age above the last band gets OLDEST_BAND. The bands start at lyrveil.policy.forbidden.MIN_AGE: no younger age is
# ever drawn. No band tag may be a negative tag of lyrveil.policy.forbidden, which would cancel it: `1other` gets
# `elderly`, not `old`, which NoobAI reads as a date tag and its base negative holds (ADR 0062).
AGE_BANDS: tuple[tuple[int, Mapping[str, tuple[str, ...]]], ...] = (
    (29, MappingProxyType({"1girl": ("woman",), "1boy": ("man",), "1other": ("person",)})),
    (44, MappingProxyType({"1girl": ("mature female",), "1boy": ("mature male",), "1other": ("mature",)})),
    (
        64,
        MappingProxyType(
            {
                "1girl": ("mature female", "middle-aged"),
                "1boy": ("mature male", "middle-aged"),
                "1other": ("mature", "middle-aged"),
            }
        ),
    ),
)
OLDEST_BAND: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "1girl": ("old woman", "wrinkles"),
        "1boy": ("old man", "wrinkles"),
        "1other": ("elderly", "wrinkles"),
    }
)

# ADR 0060: the one drawing style of every Lyrveil image, whatever the profile, the card or the scene says: glossy,
# polished anime with a soft background, the style the owner chose on 2026-12-16 from renders on the same seeds. It
# follows the age band, inside the first 75-token chunk that SDXL's pooled vector comes from; its mirror is
# lyrveil.policy.forbidden.HOUSE_STYLE_NEGATIVE. `anime coloring` is what holds it: without it, men and mature women
# drifted back to semi-realistic.
HOUSE_STYLE = ("official art", "anime coloring", "shiny hair", "depth of field", "blurry background")
# The house style of a photo that shows no hair: a detail such as the hands, or no people. `shiny hair` would ask for a
# head.
HOUSE_STYLE_WITHOUT_HAIR = tuple(tag for tag in HOUSE_STYLE if tag != "shiny hair")

# ADR 0071: what a photo shows.
#
# A photo of a detail of the character: these tags replace its framing and follow the house style. The hands and the
# feet are shot without the head, which keeps the hair, eyes and face of the identity out of the prompt. ADR 0072:
# the hands as the character sees them (`pov hands`), since `close-up` and `head out of frame` gave an unreadable
# close-up of skin in half the photos; the feet with `feet, toes`, which made the toes drawn and countable.
FOCUS_TAGS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "hands": ("pov hands", "hand focus", "fingernails"),
        "feet": ("close-up", "foot focus", "feet", "toes", "head out of frame"),
        "eyes": ("close-up", "eye focus"),
    }
)
# How many people of each subject tag a photo shows, the character included: the tag for one, two, three and four.
PEOPLE_COUNT_TAGS: Mapping[str, tuple[str, ...]] = MappingProxyType(
    {
        "1girl": ("1girl", "2girls", "3girls", "4girls"),
        "1boy": ("1boy", "2boys", "3boys", "4boys"),
        "1other": ("1other", "2others", "3others", "4others"),
    }
)
# A photo of more than one person follows the count with these instead of CHARACTER_TAGS: no `solo`, and every person
# an adult.
GROUP_TAGS = ("adult",)
# Another person of the chat has no card and no age: it is drawn in the youngest adult band, never younger.
OTHER_PERSON_BAND: Mapping[str, tuple[str, ...]] = AGE_BANDS[0][1]
# A photo of a place, an animal, a dish or an object: it opens with these tags after the rating. `adult` stays even
# here, so that every prompt Lyrveil writes carries it, should the image model draw someone anyway.
NO_PEOPLE_TAGS = ("no humans", "adult")

# ADR 0103: sportswear and beachwear whose name holds a word of lyrveil.policy.forbidden.UNDERWEAR_TERMS, written as the
# guard's `normalize` writes text. They are clothes of their own, so they are removed before the check on underwear.
# Swimwear holds no such word and needs no entry.
NOT_UNDERWEAR_PHRASES = word_list("sports bra, sports bras, swim briefs, thong sandals")
