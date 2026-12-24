"""T-SCH-07: the time context of block 4 is worded in coarse Italian, and asks the character to live in real time
(ADR 0061). T-MSG-17: the words of the day markers."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from lyrveil.context.blocks import state_block
from lyrveil.context.time_context import (
    REAL_TIME_LINE,
    day_in_words,
    day_markers,
    elapsed_human,
    history_start_line,
    part_of_day,
    time_lines,
)

ROME = ZoneInfo("Europe/Rome")
# 2026-11-01 is a Sunday; 17:40 UTC is 18:40 in Rome (CET).
NOW = datetime(2026, 11, 1, 17, 40, tzinfo=UTC)


@pytest.mark.parametrize(
    ("hour", "expected"),
    [
        (0, "di notte"),
        (5, "di notte"),
        (6, "di prima mattina"),
        (8, "di prima mattina"),
        (9, "di mattina"),
        (11, "di mattina"),
        (12, "a mezzogiorno"),
        (13, "a mezzogiorno"),
        (14, "di pomeriggio"),
        (17, "di pomeriggio"),
        (18, "di sera"),
        (20, "di sera"),
        (21, "in tarda serata"),
        (23, "in tarda serata"),
    ],
)
def test_part_of_day_bands(hour: int, expected: str) -> None:
    assert part_of_day(hour) == expected


@pytest.mark.parametrize(
    ("ago", "expected"),
    [
        (timedelta(minutes=5), "poco fa"),
        (timedelta(hours=3), "qualche ora fa"),
        (timedelta(hours=7), "oggi"),
        (timedelta(hours=20), "ieri"),
        (timedelta(days=3), "tre giorni fa"),
        (timedelta(days=15), "due settimane fa"),
        (timedelta(days=45), "un mese fa"),
        (timedelta(days=100), "tre mesi fa"),
        (timedelta(days=500), "più di un anno fa"),
        (timedelta(0), ""),
    ],
)
def test_elapsed_time_is_coarse(ago: timedelta, expected: str) -> None:
    assert elapsed_human(NOW, NOW - ago, ROME) == expected


def test_time_lines_use_the_local_date_and_part_of_day() -> None:
    last = NOW - timedelta(days=3)
    assert time_lines(NOW, last, ROME) == (
        "Adesso è domenica di sera, 1 novembre.",
        "Vi siete sentiti l'ultima volta tre giorni fa.",
        REAL_TIME_LINE,
    )


def test_time_lines_without_a_last_interaction_have_only_the_date() -> None:
    assert time_lines(NOW, None, ROME) == ("Adesso è domenica di sera, 1 novembre.", REAL_TIME_LINE)


def test_time_lines_follow_the_zone_across_midnight() -> None:
    late = datetime(2026, 11, 1, 23, 30, tzinfo=UTC)
    assert time_lines(late, None, ROME) == ("Adesso è lunedì di notte, 2 novembre.", REAL_TIME_LINE)


def test_a_day_is_local_and_names_its_year_only_when_it_is_another_one() -> None:
    assert day_in_words(datetime(2026, 11, 7, 10, 0, tzinfo=UTC), NOW, ROME) == "sabato 7 novembre"
    # 23:30 UTC is already the next day in Rome.
    assert day_in_words(datetime(2026, 10, 30, 23, 30, tzinfo=UTC), NOW, ROME) == "sabato 31 ottobre"
    assert day_in_words(datetime(2025, 12, 24, 10, 0, tzinfo=UTC), NOW, ROME) == "mercoledì 24 dicembre 2025"


def test_the_real_time_line_asks_for_actions_that_fit_the_hour_and_the_habits() -> None:
    assert "quest'ora" in REAL_TIME_LINE
    assert "abitudini" in REAL_TIME_LINE


def test_the_first_message_of_each_local_day_opens_it_with_the_whole_date() -> None:
    """T-MSG-17: 23:30 UTC on 31 December is already the new year in Rome."""
    moments = [
        datetime(2026, 12, 31, 9, 0, tzinfo=UTC),
        datetime(2026, 12, 31, 22, 30, tzinfo=UTC),
        datetime(2026, 12, 31, 23, 30, tzinfo=UTC),
        datetime(2027, 1, 1, 12, 0, tzinfo=UTC),
        datetime(2027, 1, 4, 12, 0, tzinfo=UTC),
    ]
    whole = day_markers(moments, ROME)
    assert whole == ["[Giovedì 31 dicembre 2026]", "", "[Venerdì 1 gennaio 2027]", "", "[Lunedì 4 gennaio 2027]"]
    assert day_markers(moments[:3], ROME) == whole[:3], "what comes later changes no marker"
    assert day_markers([], ROME) == []
    assert history_start_line(moments[1], ROME) == "I messaggi qui sopra partono da giovedì 31 dicembre 2026."


def test_state_block_ends_with_the_time_lines() -> None:
    assert state_block(["Il vostro rapporto: x."], ["Discorsi: y."], ["Adesso è lunedì di notte, 2 novembre."]) == (
        "Il vostro rapporto: x.\nDiscorsi: y.\nAdesso è lunedì di notte, 2 novembre."
    )
    assert state_block([], ["Discorsi: y."], ["Adesso è notte."], ["Nella foto."]) == (
        "Discorsi: y.\nNella foto.\nAdesso è notte."
    )
