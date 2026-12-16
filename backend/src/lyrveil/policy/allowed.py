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

These are rules the code applies, not a description: lyrveil.consistency.content_guard, lyrveil.context.blocks and
lyrveil.images.visual_consistency read them from here.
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
    }
)
# The rating tag of each image preset, after its quality tags: the model's tag for content safe for everyone.
RATING_TAGS: Mapping[str, str] = MappingProxyType({"illustrious": "general", "noobai": "safe"})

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
