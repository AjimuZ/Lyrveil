"""The time context of a prompt in Italian (docs/scheduler.md, Time context; docs/prompting.md, Block 4 and Day
markers): for block 4 the date, the part of the day, the coarse time since the last interaction and the real-time line
of ADR 0061, and for the history the marker of each day, with no database and no runtime. The caller leaves all of it
out while `chat.real_time` is off.

Values are coarse on purpose, so the dynamic context changes rarely and never shows a clock time or a number of
minutes. Pure: the same instant, zone and last interaction give the same text.
"""

from collections.abc import Sequence
from datetime import datetime, tzinfo

WEEKDAYS = ("lunedì", "martedì", "mercoledì", "giovedì", "venerdì", "sabato", "domenica")
MONTHS = (
    "gennaio",
    "febbraio",
    "marzo",
    "aprile",
    "maggio",
    "giugno",
    "luglio",
    "agosto",
    "settembre",
    "ottobre",
    "novembre",
    "dicembre",
)
_COUNT_WORDS = {
    2: "due",
    3: "tre",
    4: "quattro",
    5: "cinque",
    6: "sei",
    7: "sette",
    8: "otto",
    9: "nove",
    10: "dieci",
    11: "undici",
    12: "dodici",
    13: "tredici",
}
RECENT_MINUTES = 60
FEW_HOURS = 6 * 60
MAX_DAYS = 13
MAX_WEEKS = 4
DAYS_PER_MONTH = 30


# ADR 0061: the line that asks the character to live in real time, after the date. Never reduced.
REAL_TIME_LINE = (
    "Il tempo scorre come nella realtà: quello che stai facendo, dove sei e come ti senti seguono quest'ora e le tue "
    "abitudini."
)


def part_of_day(hour: int) -> str:
    """Returns the part of the day of a local `hour` (0 to 23), ADR 0061: `di notte` 0 to 5, `di prima mattina` 6 to 8,
    `di mattina` 9 to 11, `a mezzogiorno` 12 to 13, `di pomeriggio` 14 to 17, `di sera` 18 to 20, `in tarda serata`
    21 to 23."""
    if hour < 6:
        return "di notte"
    if hour < 9:
        return "di prima mattina"
    if hour < 12:
        return "di mattina"
    if hour < 14:
        return "a mezzogiorno"
    if hour < 18:
        return "di pomeriggio"
    if hour < 21:
        return "di sera"
    return "in tarda serata"


def elapsed_human(now: datetime, last: datetime, zone: tzinfo) -> str:
    """Returns how long ago `last` was, in coarse Italian words, or "" when `last` is not before `now`.

    Under an hour is `poco fa`, under six hours `qualche ora fa`; beyond that the local calendar days decide: `oggi`,
    `ieri`, `tre giorni fa` up to thirteen days, then weeks, months and `più di un anno fa`.
    """
    minutes = (now - last).total_seconds() / 60
    if minutes <= 0:
        return ""
    if minutes < RECENT_MINUTES:
        return "poco fa"
    if minutes < FEW_HOURS:
        return "qualche ora fa"
    days = (now.astimezone(zone).date() - last.astimezone(zone).date()).days
    if days <= 0:
        return "oggi"
    if days == 1:
        return "ieri"
    if days <= MAX_DAYS:
        return f"{_COUNT_WORDS[days]} giorni fa"
    weeks = days // 7
    if weeks <= MAX_WEEKS and days < DAYS_PER_MONTH:
        return f"{_COUNT_WORDS[weeks]} settimane fa"
    months = days // DAYS_PER_MONTH
    if months == 1:
        return "un mese fa"
    if months <= 11:
        return f"{_COUNT_WORDS[months]} mesi fa"
    return "più di un anno fa"


def day_in_words(moment: datetime, now: datetime, zone: tzinfo) -> str:
    """Returns the local calendar day of `moment`, as in `sabato 7 novembre`, with the year when it is not the year of
    `now`. Both must be aware. It does not change as `now` goes on within a year, so a line that holds it stays the
    same from one reply to the next."""
    day, year = full_day(moment, zone).rsplit(" ", 1)
    return day if int(year) == now.astimezone(zone).year else f"{day} {year}"


def full_day(moment: datetime, zone: tzinfo) -> str:
    """Returns the local calendar day of the aware `moment`, always with its year: `sabato 7 novembre 2026`."""
    day = moment.astimezone(zone)
    return f"{WEEKDAYS[day.weekday()]} {day.day} {MONTHS[day.month - 1]} {day.year}"


def day_markers(moments: Sequence[datetime], zone: tzinfo) -> list[str]:
    """Returns, for the messages of a chat written at `moments`, in order, the line that opens a new day, such as
    `[Sabato 7 novembre 2026]`, for the first message and for each one whose local day is not the one before it, and ""
    for the others. The line names the day and never how long ago it was, so it stays the same at every prompt."""
    days = [full_day(moment, zone) for moment in moments]
    opens = [index == 0 or day != days[index - 1] for index, day in enumerate(days)]
    return [f"[{day.capitalize()}]" if first else "" for day, first in zip(days, opens, strict=True)]


def history_start_line(moment: datetime, zone: tzinfo) -> str:
    """Returns the line of block 4 that dates a history whose first message, of `moment`, has no day marker."""
    return f"I messaggi qui sopra partono da {full_day(moment, zone)}."


def time_lines(now: datetime, last_interaction: datetime | None, zone: tzinfo) -> tuple[str, ...]:
    """Returns the time lines of block 4 while real time is on (ADR 0061): `Adesso è sabato di sera, 1 novembre.`,
    then, when `last_interaction` is before `now`, `Vi siete sentiti l'ultima volta ieri.`, then REAL_TIME_LINE.
    `now` and `last_interaction` must be aware; `zone` is LYRVEIL_TZ."""
    local = now.astimezone(zone)
    lines = [f"Adesso è {WEEKDAYS[local.weekday()]} {part_of_day(local.hour)}, {local.day} {MONTHS[local.month - 1]}."]
    if last_interaction is not None:
        elapsed = elapsed_human(now, last_interaction, zone)
        if elapsed:
            lines.append(f"Vi siete sentiti l'ultima volta {elapsed}.")
    lines.append(REAL_TIME_LINE)
    return tuple(lines)
