"""The application settings that are plain values and belong to no other service (docs/configuration.md, Application
settings): `chat.real_time` (ADR 0061), the switch and the daily maximum of proactive messages (ADR 0086),
`images.auto_detect_requests`, `images.contextual_enabled` (ADR 0117), and the two of the voice messages (ADR 0094).
Each read goes to `application_settings`, so a change applies from the next prompt, the next evaluation of the scheduler
or the next message.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import get_args

from sqlalchemy import Connection, Engine

from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.voice import VOICE_REPLIES_DEFAULT, VoiceReplies
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.settings import (
    CHAT_REAL_TIME,
    IMAGES_AUTO_DETECT_REQUESTS,
    IMAGES_CONTEXTUAL_ENABLED,
    PROACTIVE_ENABLED,
    PROACTIVE_MAX_PER_DAY_GLOBAL,
    VOICE_ENABLED,
    VOICE_REPLIES,
)
from lyrveil.scheduling import store
from lyrveil.scheduling.rules import parse_global_cap
from lyrveil.services.image_proposal_rules import contextual_enabled

# ADR 0061: characters live in real time unless the user turns it off.
REAL_TIME_DEFAULT = True
# docs/image-generation.md (Manual mode): a message that asks for a photo gets one unless the user turns this off.
PHOTO_REQUESTS_DEFAULT = True
# ADR 0094: without the speech models the chat shows no microphone, so the switch starts on.
VOICE_ENABLED_DEFAULT = True
_VOICE_REPLIES: tuple[VoiceReplies, ...] = get_args(VoiceReplies)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def stored_voice_replies(connection: Connection) -> VoiceReplies:
    """Returns the setting `voice.replies`, the default when no valid value is stored."""
    stored = settings_repository.get_value(connection, VOICE_REPLIES)
    return next((choice for choice in _VOICE_REPLIES if choice == stored), VOICE_REPLIES_DEFAULT)


class AppSettingsService:
    """Reads and writes these settings of `engine`. `clock` returns the aware current time; tests pass a fake one."""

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

    def proactive_enabled(self) -> bool:
        """Tells whether characters may write first at all (ADR 0020): off when no row was ever written. Each chat has
        its own switch too, off by default."""
        return read(self._engine, lambda connection: settings_repository.get_flag(connection, PROACTIVE_ENABLED, False))

    def set_proactive_enabled(self, enabled: bool) -> bool:
        """Turns proactive messages on or off for all chats and returns the new state. Each chat keeps its own settings.
        Off also forgets, in the same transaction, every event the scheduler left waiting, so that a later switch-on
        does not send a message for an old reason."""
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> None:
            settings_repository.set_flag(connection, PROACTIVE_ENABLED, enabled, now)
            if not enabled:
                store.forget_pending(connection)

        write(self._engine, work)
        return enabled

    def proactive_daily_cap(self) -> int:
        """Returns the most proactive messages of all chats together in a local day, 6 when no valid value is stored."""
        return read(
            self._engine,
            lambda connection: parse_global_cap(
                settings_repository.get_value(connection, PROACTIVE_MAX_PER_DAY_GLOBAL)
            ),
        )

    def set_proactive_daily_cap(self, cap: int) -> int:
        """Stores the daily maximum, which the caller has checked to be in its range, and returns it."""
        now = to_utc_text(self._clock())
        write(
            self._engine,
            lambda connection: settings_repository.set_value(connection, PROACTIVE_MAX_PER_DAY_GLOBAL, cap, now),
        )
        return cap

    def photo_requests(self) -> bool:
        """Tells whether a chat message that asks for a photo gets one: on when no row was ever written."""
        return read(
            self._engine,
            lambda connection: settings_repository.get_flag(
                connection, IMAGES_AUTO_DETECT_REQUESTS, PHOTO_REQUESTS_DEFAULT
            ),
        )

    def set_photo_requests(self, enabled: bool) -> bool:
        """Turns the recognition of photo requests on or off and returns the new state. Messages sent from now on follow
        it; a photo already queued is still drawn."""
        now = to_utc_text(self._clock())
        write(
            self._engine,
            lambda connection: settings_repository.set_flag(connection, IMAGES_AUTO_DETECT_REQUESTS, enabled, now),
        )
        return enabled

    def contextual_photos(self) -> bool:
        """Tells whether the characters may offer a photo now and then: off when no row was ever written."""
        return read(self._engine, contextual_enabled)

    def set_contextual_photos(self, enabled: bool) -> bool:
        """Turns the photos offered by the characters on or off and returns the new state. Off, no question is asked
        and a photo that waits for an answer is no longer shown; it comes back when the switch does, within its 24
        hours."""
        now = to_utc_text(self._clock())
        write(
            self._engine,
            lambda connection: settings_repository.set_flag(connection, IMAGES_CONTEXTUAL_ENABLED, enabled, now),
        )
        return enabled

    def voice_enabled(self) -> bool:
        """Tells whether the user can send voice messages: on when no row was ever written."""
        return read(
            self._engine,
            lambda connection: settings_repository.get_flag(connection, VOICE_ENABLED, VOICE_ENABLED_DEFAULT),
        )

    def set_voice_enabled(self, enabled: bool) -> bool:
        """Turns voice messages on or off and returns the new state. The notes already sent stay as they are, and one
        that waits for its transcript still gets it."""
        now = to_utc_text(self._clock())
        write(self._engine, lambda connection: settings_repository.set_flag(connection, VOICE_ENABLED, enabled, now))
        return enabled

    def voice_replies(self) -> VoiceReplies:
        """Returns when a character answers with its voice, the default when no valid value is stored."""
        return read(self._engine, stored_voice_replies)

    def set_voice_replies(self, replies: VoiceReplies) -> VoiceReplies:
        """Stores when characters answer with their voice, and returns it. A chat can choose for itself
        (`conversations.voice_replies`)."""
        now = to_utc_text(self._clock())
        write(self._engine, lambda connection: settings_repository.set_value(connection, VOICE_REPLIES, replies, now))
        return replies
