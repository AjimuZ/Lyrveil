"""T-MSG-20, the pure half: what a direction for a new version of a reply tells the model, the length band it moves to,
and how the record of the version holds it."""

import json
from typing import get_args

import pytest

from lyrveil.context.direction import DIRECTION_LINES, directed_length, direction_line
from lyrveil.domain.card import MessageLength
from lyrveil.domain.messages import Direction, DirectionChoice
from lyrveil.services.generation_record import direction_record, recorded_direction

CHOICES: tuple[DirectionChoice, ...] = get_args(DirectionChoice)


def test_every_choice_has_one_line_of_its_own() -> None:
    assert set(DIRECTION_LINES) == set(CHOICES)
    lines = [direction_line(Direction(choice=choice), "Marta") for choice in CHOICES]
    assert len(set(lines)) == len(CHOICES)
    assert all(line.startswith("Questa volta ") and "\n" not in line for line in lines)


def test_a_text_of_the_user_is_quoted_as_it_is_and_the_phone_rule_follows_it() -> None:
    line = direction_line(Direction(text="Scrivi {user} tra «virgolette»"), "Marta")
    assert line.startswith("Per questo messaggio Marta ti chiede: «Scrivi {user} tra «virgolette»».")
    assert line.endswith("vi state scrivendo dal telefono.")


def test_a_direction_of_a_voice_message_does_not_say_that_the_character_writes() -> None:
    """T-VOC-10: the phone rule stays, and it does not contradict the anchor, which says that the character records."""
    asked = Direction(text="Scrivi {user} tra «virgolette»")
    line = direction_line(asked, "Marta", spoken=True)
    assert line.startswith("Per questo vocale Marta ti chiede: «Scrivi {user} tra «virgolette»».")
    assert line.endswith("lo mandi dal telefono, e non siete nello stesso posto.")
    assert "scrivendo" not in line
    for choice in CHOICES:
        assert direction_line(Direction(choice=choice), "Marta", spoken=True) == DIRECTION_LINES[choice]


@pytest.mark.parametrize(
    ("band", "shorter", "longer"),
    [
        ("brevissimi", "brevissimi", "brevi"),
        ("brevi", "brevissimi", "medi"),
        ("medi", "brevi", "lunghi"),
        ("lunghi", "medi", "lunghi"),
    ],
)
def test_a_shorter_or_longer_reply_moves_one_length_band(
    band: MessageLength, shorter: MessageLength, longer: MessageLength
) -> None:
    assert directed_length(band, Direction(choice="shorter")) == shorter
    assert directed_length(band, Direction(choice="longer")) == longer
    others = (*(Direction(choice=choice) for choice in ("sweeter", "ironic", "new_topic")), Direction(text="Più breve"))
    assert {directed_length(band, direction) for direction in others} == {band}


@pytest.mark.parametrize("direction", [*(Direction(choice=choice) for choice in CHOICES), Direction(text="È tardi")])
def test_the_record_gives_back_the_direction_it_was_given(direction: Direction) -> None:
    stored = json.loads(json.dumps({"model": "fake", **direction_record(direction)}))
    assert recorded_direction(stored) == direction


def test_a_record_without_a_direction_gives_none() -> None:
    assert direction_record(None) == {}
    assert recorded_direction({}) is None
    assert recorded_direction({"model": "fake"}) is None
