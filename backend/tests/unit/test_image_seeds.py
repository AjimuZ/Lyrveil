"""Tests of lyrveil/images/seeds.py: T-CHR-21, what each seed policy gives a picture."""

import pytest

from lyrveil.domain.card import MAX_SEED as CARD_MAX_SEED
from lyrveil.domain.card import SeedPolicy, VisualProfile
from lyrveil.images.seeds import policy_seed
from lyrveil.images.workflows import MAX_SEED


@pytest.mark.parametrize(
    ("policy", "base", "drawn", "expected"),
    [
        ("random", None, 3, None),
        ("random", 7, 3, None),
        ("fixed", 7, 0, 7),
        ("fixed", 7, 3, 7),
        ("base_offset", 7, 0, 7),
        ("base_offset", 7, 3, 10),
        ("base_offset", MAX_SEED, 1, 0),
        ("fixed", CARD_MAX_SEED, 0, MAX_SEED),
    ],
)
def test_each_policy_gives_its_seed(policy: SeedPolicy, base: int | None, drawn: int, expected: int | None) -> None:
    assert policy_seed(VisualProfile(seed_policy=policy, base_seed=base), drawn) == expected
