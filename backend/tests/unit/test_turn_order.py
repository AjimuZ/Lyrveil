"""Tests of lyrveil/context/turn_order.py: who answers a message of a group, and in which order (T-GRP-05; ADR 0090)."""

import pytest

from lyrveil.context.turn_order import called, who_answers

PAIR = {"d": "Dario", "c": "Chiara"}
THREE = {"n": "Nerea", "i": "Ilario", "t": "Tessa"}


@pytest.mark.parametrize(
    ("text", "order"),
    [
        ("Dario, ci sei?", ("d",)),
        ("chiara e DARIO, che fate?", ("c", "d")),
        ("Chiara? Chiara! E Dario?", ("c", "d")),
        ("Hai sentito Chiara?", ("c",)),
        ("Che si dice (Dario)?", ("d",)),
        # Not a whole word.
        ("Le dariole di chiarastella.", ("d", "c")),
        ("", ("d", "c")),
    ],
)
def test_the_named_members_answer_in_the_order_of_the_message(text: str, order: tuple[str, ...]) -> None:
    assert who_answers(text, PAIR, None) == order
    # Who opened the round before changes nothing when somebody is named.
    if len(order) == 1:
        assert who_answers(text, PAIR, "d") == order


def test_only_the_names_that_are_there_are_called() -> None:
    assert called("Tessa, chiama NEREA. Tessa?", THREE) == ("t", "n")
    assert called("Che bella serata.", THREE) == ()
    assert called("Ciao Dario", {}) == ()


def test_with_no_name_the_first_word_changes_hands() -> None:
    assert who_answers("Che bella serata.", PAIR, None) == ("d", "c")
    assert who_answers("Che bella serata.", PAIR, "d") == ("c", "d")
    assert who_answers("Che bella serata.", PAIR, "c") == ("d", "c")
    assert who_answers("Che bella serata.", THREE, "n") == ("i", "t", "n")
    assert who_answers("Che bella serata.", THREE, "i") == ("t", "n", "i")
    # Somebody who is not in the chat.
    assert who_answers("Che bella serata.", THREE, "x") == ("n", "i", "t")


def test_a_longer_name_does_not_call_the_shorter_one_and_accents_do_not_matter() -> None:
    names = {"m": "Maria", "g": "Maria Grazia", "z": "Zoè", "o": "D'Alia"}
    assert who_answers("Maria Grazia, vieni?", names, None) == ("g",)
    assert who_answers("Maria, vieni con maria grazia?", names, None) == ("m", "g")
    assert who_answers("zoe, e tu?", names, None) == ("z",)
    assert who_answers("E D\u2019Alia che dice?", names, None) == ("o",)
