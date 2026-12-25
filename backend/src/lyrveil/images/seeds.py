"""What the seed policy of a card gives the next picture of its character (docs/image-generation.md, Seed)."""

from lyrveil.domain.card import VisualProfile
from lyrveil.images.workflows import MAX_SEED


def policy_seed(visual: VisualProfile, drawn: int) -> int | None:
    """Returns the seed that `visual` sets for a picture of a character that has `drawn` pictures already, or None when
    it wants a new one: `fixed` is always the starting value, and `base_offset` the starting value plus `drawn`, so the
    pictures differ and the same requests from the same start give the same series.

    A starting value over MAX_SEED, which a card can hold and ComfyUI refuses, starts again from 0.
    """
    if visual.seed_policy == "random" or visual.base_seed is None:
        return None
    offset = drawn if visual.seed_policy == "base_offset" else 0
    return (visual.base_seed + offset) % (MAX_SEED + 1)
