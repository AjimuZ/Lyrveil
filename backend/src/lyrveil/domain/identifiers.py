"""Primary keys and UTC timestamps in the stored forms of docs/data-model.md (Conventions)."""

import secrets
import time
import uuid
from datetime import UTC, datetime
from threading import Lock

_VERSION_7 = 0x7 << 76
_RFC_4122_VARIANT = 0x2 << 62
# A UUIDv7 holds 48 bits of milliseconds and, around the version and the variant, 74 that are free.
_FREE_BITS = 74
# The largest step from one identifier to the next while the clock does not move, in bits.
_STEP_BITS = 32


class _Sequence:
    """The milliseconds and the free bits of the identifiers of this process, read as one number that only grows."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._last = 0

    def next(self) -> int:
        """Returns the number of the time now with random free bits or, when that is not above the last one, the last
        one plus a random step (RFC 9562, 6.2, method 2). Threads can call it together."""
        drawn = (time.time_ns() // 1_000_000) << _FREE_BITS | secrets.randbits(_FREE_BITS)
        with self._lock:
            self._last = max(drawn, self._last + 1 + secrets.randbits(_STEP_BITS))
            return self._last


_sequence = _Sequence()


def new_id() -> str:
    """Returns a new UUIDv7 as text: 48 bits of Unix milliseconds, then 74 random bits.

    The identifiers of one process sort as text in the order in which it made them, also within one millisecond and
    when the clock goes back, so primary keys follow creation and the jobs of one moment keep their order in the queue.
    Python 3.12 has no uuid7, hence this helper.
    """
    number = _sequence.next()
    millis_and_rand_a = number >> 62
    rand_a = millis_and_rand_a & ((1 << 12) - 1)
    rand_b = number & ((1 << 62) - 1)
    value = (millis_and_rand_a >> 12) << 80 | _VERSION_7 | rand_a << 64 | _RFC_4122_VARIANT | rand_b
    return str(uuid.UUID(int=value))


def to_utc_text(moment: datetime) -> str:
    """Returns `moment` as UTC ISO-8601 text with milliseconds and a `Z`, such as 2026-11-07T10:00:00.000Z.

    Requires an aware datetime; raises ValueError for a naive one, whose zone would be a guess. Texts of this form
    compare in time order, which SQL ordering and the retry backoff rely on.
    """
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ValueError("a stored timestamp needs an aware datetime")
    return moment.astimezone(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def from_utc_text(text: str) -> datetime:
    """Returns the aware UTC datetime of a text written by to_utc_text. Raises ValueError for any other text."""
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        raise ValueError("a stored timestamp must carry its zone")
    return parsed.astimezone(UTC)
