"""SpokenReplies: which replies are voice messages, and the sound of each (ADR 0095, ADR 0114).

ChatInferenceService asks twice. Before it writes a reply, whether the user will hear it: that changes the anchor of the
prompt and hides the text until it is whole. After the text is stored, for the sound. A no costs nothing in either case:
the reply is then a written one.
"""

import anyio
from anyio import to_thread
from sqlalchemy import Connection, Engine

from lyrveil.context.turn_order import called
from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.messages import Author, Message
from lyrveil.jobs.scheduler import read
from lyrveil.logs import get_logger
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.ports.speech_runtime import SpeechRuntime, SpeechRuntimeError
from lyrveil.services.app_settings import VOICE_ENABLED_DEFAULT, stored_voice_replies
from lyrveil.services.spoken_messages import SpokenMessageService, spoken_language
from lyrveil.voice.policy import answers_by_voice, habit_of
from lyrveil.voice.request_detector import detect_voice_request_any

# How long a reply waits to know whether the speech service, which is optional, can speak.
STATE_TIMEOUT_S = 3.0

logger = get_logger(__name__)


class SpokenReplies:
    """Decides on the replies of `engine`. `runtime` says whether the voice model is there, and `sounds` queues the
    sound of a reply that is written."""

    def __init__(
        self,
        engine: Engine,
        runtime: SpeechRuntime,
        sounds: SpokenMessageService,
        state_timeout_s: float = STATE_TIMEOUT_S,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._sounds = sounds
        self._state_timeout_s = state_timeout_s

    async def wanted(self, message_id: str) -> bool:
        """Tells whether the reply that is about to be written is a voice message: the chat wants one
        (lyrveil.voice.policy) and the voice model can speak now. The service is asked only for a reply that the chat
        wants, and for at most `state_timeout_s`."""
        if not await to_thread.run_sync(read, self._engine, lambda connection: _is_wanted(connection, message_id)):
            return False
        ready = False
        with anyio.move_on_after(self._state_timeout_s):
            try:
                ready = (await self._runtime.state()).speech == "ready"
            except SpeechRuntimeError:
                ready = False
        if not ready:
            logger.info("reply_voice_unavailable")
        return ready

    def give_sound(self, message_id: str) -> Message | None:
        """Queues the sound of a reply that has just been stored whole, and returns the message with it. Returns None
        when the reply stays written: its text cannot be said, the queue is full, or the user turned voice messages off,
        archived the chat or deleted the message meanwhile. Blocks: run it in a thread."""
        try:
            return self._sounds.speak(message_id).message
        except (ConflictError, NotFoundError, ValidationFailedError) as error:
            logger.info("reply_stays_written", error_code=error.code)
            return None


def _is_wanted(connection: Connection, message_id: str) -> bool:
    """Tells whether the chat wants the reply spoken. Never for a photo, whose words are a caption, for a message that
    the character sent on its own, or in a language that the voices do not speak."""
    message = message_repository.get_message(connection, message_id)
    if message is None or message.author is not Author.CHARACTER or message.kind != "text":
        return False
    conversation = conversation_repository.get(connection, message.conversation_id)
    if conversation is None or spoken_language(conversation) is None:
        return False
    if message_repository.is_spontaneous(connection, message_id):
        return False
    if not settings_repository.get_flag(connection, settings_repository.VOICE_ENABLED, VOICE_ENABLED_DEFAULT):
        return False
    habit = habit_of(conversation.voice_replies, stored_voice_replies(connection))
    to_a_note = voice_repository.answers_a_note(connection, conversation.id, message.seq)
    language = conversation.effective_language
    names = {member.character_id: member.first_name for member in conversation.members}
    asked = any(
        # In a group a request that calls somebody by name is for that one, whoever else answers the message (ADR 0120).
        message.character_id in (called(content, names) or names) and detect_voice_request_any(content, language)
        for content in message_repository.answered_texts(connection, message)
    )
    return answers_by_voice(habit, message.id, to_a_note=to_a_note, asked=asked)
