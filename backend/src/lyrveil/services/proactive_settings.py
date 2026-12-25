"""ProactiveSettingsService: reads and changes the proactive settings of a conversation, `conversations.proactive_json`
(docs/scheduler.md, Per-conversation settings; ADR 0086).

SchedulerService reads the same column on every pass, and ProactiveMessageService when a message starts and again when
it is delivered, so a change also applies to the message being written.
"""

from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.domain.conversations import ConversationStatus
from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.scheduling import store
from lyrveil.scheduling.rules import EventKind, ProactiveSettingsDocument, parse_document, to_settings

_NO_CHAT = "Conversazione non trovata."
_EQUAL_TIMES = "Una fascia oraria deve avere due orari diversi."
_GROUP = "In un gruppo i personaggi scrivono solo dopo un tuo messaggio."


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _stored(connection: Connection, conversation_id: str) -> ProactiveSettingsDocument:
    """Returns the settings in force: the defaults, which are off, when none were stored or the row is damaged. Raises
    NotFoundError when the conversation does not exist or is deleted."""
    conversation = conversation_repository.get(connection, conversation_id)
    if conversation is None or conversation.status is ConversationStatus.DELETED:
        raise NotFoundError(_NO_CHAT)
    return parse_document(store.stored_settings(connection, conversation_id))


class ProactiveSettingsService:
    """Reads and writes the proactive settings of the conversations of `engine`. `clock` returns the aware current time;
    tests pass a fake one."""

    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._clock = clock

    def get(self, conversation_id: str) -> ProactiveSettingsDocument:
        """Returns the settings of the conversation. Raises NotFoundError when it does not exist or is deleted."""
        return read(self._engine, lambda connection: _stored(connection, conversation_id))

    def update(self, conversation_id: str, changes: Mapping[str, Any]) -> ProactiveSettingsDocument:
        """Changes the fields present in `changes`, whose values are already in their ranges, and returns all of them.

        The events the scheduler left waiting for a reason the new settings no longer allow are forgotten in the same
        transaction: every one when the conversation is switched off, else those of a kind taken out of `kinds`, and the
        one about the silence when `inactivity_hours` grows, which comes back once the silence is that long. A message
        already queued or being written is not one of them: its run reads the settings again. Raises NotFoundError as
        `get` does, ConflictError for a group, where nobody writes first (ADR 0090), and ValidationFailedError for a
        window whose two times are equal; nothing is written then. A group so keeps the defaults, which are off.
        """
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> ProactiveSettingsDocument:
            current = _stored(connection, conversation_id)
            if not changes:
                return current
            conversation = conversation_repository.get(connection, conversation_id)
            if conversation is not None and conversation.is_group:
                raise ConflictError(_GROUP)
            merged = {**current.model_dump(mode="json", by_alias=True), **changes}
            document = ProactiveSettingsDocument.model_validate(merged)
            try:
                settings = to_settings(document)
            except ValueError:
                raise ValidationFailedError(_EQUAL_TIMES) from None
            conversation_repository.update(
                connection, conversation_id, now, proactive_json=document.model_dump_json(by_alias=True)
            )
            keep = settings.kinds if settings.enabled else frozenset()
            if document.inactivity_hours > current.inactivity_hours:
                keep -= {EventKind.INACTIVITY_CHECK}
            store.forget_pending(connection, conversation_id, keep=keep)
            return document

        return write(self._engine, work)
