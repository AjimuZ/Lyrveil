"""The application settings that are plain switches and belong to no other service (docs/configuration.md, Application
settings): today `chat.real_time` (ADR 0061). Each read goes to `application_settings`, so a change applies from the
next prompt.
"""

from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import Engine

from lyrveil.domain.identifiers import to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.settings import CHAT_REAL_TIME

# ADR 0061: characters live in real time unless the user turns it off.
REAL_TIME_DEFAULT = True


def _utc_now() -> datetime:
    return datetime.now(UTC)


class AppSettingsService:
    """Reads and writes the switches of `engine`. `clock` returns the aware current time; tests pass a fake one."""

    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._clock = clock

    def real_time(self) -> bool:
        """Tells whether characters live in real time: on when no row was ever written."""
        return read(
            self._engine,
            lambda connection: settings_repository.get_flag(connection, CHAT_REAL_TIME, REAL_TIME_DEFAULT),
        )

    def set_real_time(self, enabled: bool) -> bool:
        """Turns real time on or off and returns the new state. Replies built from now on follow it; stored messages
        keep the text they have."""
        now = to_utc_text(self._clock())
        write(self._engine, lambda connection: settings_repository.set_flag(connection, CHAT_REAL_TIME, enabled, now))
        return enabled
