"""Checks the name of a copy of a character, a scenario or a world (lyrveil/domain/copies.py)."""

from lyrveil.domain.copies import copy_name


def test_a_copy_says_that_it_is_one() -> None:
    assert copy_name("Aldara", 120) == "Aldara (copia)"
    assert copy_name("Aldara (copia)", 120) == "Aldara (copia) (copia)"


def test_a_long_name_is_cut_and_the_suffix_stays_whole() -> None:
    assert copy_name("A" * 72, 80) == "A" * 72 + " (copia)"
    assert copy_name("A" * 80, 80) == "A" * 72 + " (copia)"
    # The cut falls after a space, which does not stay in front of the suffix.
    assert copy_name("A" * 71 + " " + "B" * 8, 80) == "A" * 71 + " (copia)"
