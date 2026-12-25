"""MessageService: sends messages, edits, deletes, regenerates replies into variants and pages through history.

A send saves first (docs/architecture.md, invariant 5): the user's message and the reply placeholder are committed in
one transaction, and the reply job is queued in a second one. A crash between the two leaves a message without a job,
and a retry with the same `client_message_id` queues the missing job without writing the message again. A message sent
while the reply to the one before it has shown nothing joins that reply instead of getting its own (ADR 0100).

An edit, a deletion, a regeneration and a variant switch invalidate the memories, episodes, state rows and summaries
derived from the message in their own transaction (InvalidationService), and queue the jobs that rebuild them.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime, tzinfo
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.consistency.content_guard import find_violation
from lyrveil.domain.conversations import Conversation, ConversationStatus
from lyrveil.domain.errors import (
    ConflictError,
    ContentPolicyBlockedError,
    NotFoundError,
    PayloadTooLargeError,
    ValidationFailedError,
)
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import (
    DEFAULT_PAGE_SIZE,
    MAX_DIRECTION_CHARS,
    MAX_MESSAGE_CHARS,
    MAX_PAGE_SIZE,
    PENDING,
    Author,
    Direction,
    DirectionChoice,
    JobRef,
    Message,
    MessageStatus,
    Page,
    Regeneration,
    SentMessage,
    Variant,
    VariantSource,
    VariantStatus,
    content_hash,
)
from lyrveil.domain.voice import VoiceSource
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import JobQueue, QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.media.store import MediaStore
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.search import messages_containing
from lyrveil.ports.events import Announcement
from lyrveil.services.generation_record import direction_record
from lyrveil.services.images import ALREADY_SENT_AS_VOICE, ImageService, asks_for_photo
from lyrveil.services.invalidation import InvalidationService
from lyrveil.services.voice_clips import remove_files
from lyrveil.services.voice_notes import forget_note

_NO_CHAT = "Conversazione non trovata."
_NO_MESSAGE = "Messaggio non trovato."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."
_ONLY_LAST_REPLY = "Solo l'ultima risposta del personaggio può essere rigenerata o cambiata."
_BUSY = "Il messaggio è ancora in elaborazione."
_NOTE_WITHOUT_TEXT = "Il vocale non è stato trascritto. Riprova, oppure scrivi tu il testo."


def _utc_now() -> datetime:
    return datetime.now(UTC)


class MessageService:
    """Reads and changes the messages of `engine`, and queues their reply jobs on `queue`.

    `clock` returns the aware current time; tests pass a fake one. `zone` is the deployment time zone, which the state
    replay of an invalidation needs; the routes pass `LYRVEIL_TZ`. `media` holds the sounds of the voice messages, which
    go with their message; without it, as in tests that own no file, they are left for the cleanup at startup. A message
    of a deleted conversation, or a deleted message, is hidden from every method: it raises NotFoundError.
    """

    def __init__(
        self,
        engine: Engine,
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
        zone: tzinfo = UTC,
        images: ImageService | None = None,
        media: MediaStore | None = None,
    ) -> None:
        self._engine = engine
        self._clock = clock
        self._queue = queue or JobQueue(clock=clock)
        self._invalidation = InvalidationService(self._queue, zone)
        self._images = images
        self._media = media

    def send(
        self, conversation_id: str, content: str, *, client_message_id: str | None = None, intent: str = "auto"
    ) -> SentMessage:
        """Saves the user's message and queues a `chat_reply` job for the character's reply, or an `image_request`
        job when the message asks for an image.

        When the newest message of the chat is a reply that still waits, or runs and has shown no text (`_open_reply`),
        the message joins it (ADR 0100): it takes the reply's number, the reply moves to the next one, after it, and
        the reply and its job are returned. The run that produces the reply reads both messages, also when it had
        already begun (ChatInferenceService).

        Returns the stored user message, the reply placeholder (status `queued`, empty text, one `streaming` variant
        the job fills) and the job. Sending the same `client_message_id` again to the conversation returns the first
        result and writes nothing new; if the first attempt died before queuing its job, the retry queues it.

        `intent` `text` always makes a text reply and `image` always an image (ImageService.request, in one
        transaction). `auto` makes an image when `images.auto_detect_requests` is on (the default), the message is at
        most MAX_REQUEST_CHARS long and the request detector reads it as a request in the conversation's language
        (lyrveil.images.request_detector); any other message gets a text reply. Without an ImageService, `image`
        raises ConflictError and `auto` never detects.

        Raises NotFoundError for a missing or deleted conversation, ConflictError for an archived one, for the
        unavailable `image` intent, and when the queue is full (a text message stays saved and the retry queues it; an
        image request saves nothing), ValidationFailedError for blank text, PayloadTooLargeError over MAX_MESSAGE_CHARS
        and ContentPolicyBlockedError, saving nothing, for an image request that describes a minor or, as
        RealPersonRefusedError, that asks for the likeness of a real person.
        """
        check_text(content)
        if intent == "image" and self._images is None:
            raise ConflictError("La generazione di immagini dalla chat non è ancora disponibile.")
        if self._images is not None and self._wants_image(conversation_id, content, intent):
            return self._images.request(conversation_id, content, client_message_id=client_message_id)
        now = to_utc_text(self._clock())

        def save(connection: Connection) -> tuple[Message, Message, str]:
            conversation = _visible_conversation(connection, conversation_id)
            if client_message_id is not None:
                stored = repository.find_by_client_id(connection, conversation_id, client_message_id)
                if stored is not None:
                    if voice_repository.is_note(connection, stored.id):
                        raise ConflictError(ALREADY_SENT_AS_VOICE)
                    # Between a message and its reply stand only the messages that joined the same reply later.
                    reply = repository.next_character_message(connection, conversation_id, stored.seq)
                    assert reply is not None
                    assert reply.active_variant_id is not None
                    return stored, reply, conversation.character_id
            _require_active(conversation)
            seq, joined = take_place(connection, conversation_id, now)
            user = insert_with_variant(
                connection,
                conversation_id,
                Author.USER,
                MessageStatus.COMPLETE,
                content,
                VariantSource.USER,
                VariantStatus.COMPLETE,
                now,
                client_message_id=client_message_id,
                seq=seq,
            )
            reply = joined or insert_reply(connection, conversation_id, conversation.character_id, now)
            return user, reply, conversation.character_id

        user, reply, character_id = write(self._engine, save)
        assert reply.active_variant_id is not None
        job = self._queue_job(
            JobKind.CHAT_REPLY,
            f"chat_reply:{reply.id}",
            conversation_id,
            character_id,
            reply,
            {
                "user_message_id": user.id,
                "reply_message_id": reply.id,
                "variant_id": reply.active_variant_id,
                "intent": intent,
            },
        )
        return SentMessage(message=self._current(user.id), reply=self._current(reply.id), job=job)

    def _wants_image(self, conversation_id: str, content: str, intent: str) -> bool:
        """Tells whether the message becomes an image request: always for the `image` intent, never for `text`, and for
        `auto` when it reads as one (asks_for_photo). A missing conversation answers False, so the text path raises its
        NotFoundError."""
        if intent == "image":
            return True
        return intent == "auto" and asks_for_photo(self._engine, conversation_id, content)

    def history(self, conversation_id: str, before_seq: int | None = None, limit: int = DEFAULT_PAGE_SIZE) -> Page:
        """Returns the newest `limit` messages that are not deleted and have `seq` below `before_seq` (the newest of
        all when None), oldest first within the page. Pass the page's `next_before_seq` to get the older page.

        Messages still being produced are included with their status, so a reload recovers the whole chat state.
        Raises ValueError for a `limit` outside 1 to MAX_PAGE_SIZE and NotFoundError for a missing or deleted chat.
        """
        if not 1 <= limit <= MAX_PAGE_SIZE:
            raise ValueError(f"limit must be between 1 and {MAX_PAGE_SIZE}")

        def load(connection: Connection) -> Page:
            _visible_conversation(connection, conversation_id)
            rows = repository.page(connection, conversation_id, before_seq, limit + 1)
            more = len(rows) > limit
            items = list(reversed(rows[:limit]))
            return Page(items=items, next_before_seq=items[0].seq if more else None)

        return read(self._engine, load)

    def search(self, conversation_id: str, q: str) -> list[int]:
        """Returns the `seq` of every message of the chat, not deleted, whose text contains `q` as one piece, case and
        accents ignored, oldest first. A blank `q` finds nothing. Raises NotFoundError for a missing or deleted chat.
        """

        def load(connection: Connection) -> list[int]:
            _visible_conversation(connection, conversation_id)
            return messages_containing(connection, conversation_id, q)

        return read(self._engine, load)

    def edit(self, message_id: str, content: str) -> Message:
        """Replaces the text of a user or character message with a new `edited` variant, made active, and returns it.

        Editing to the text already shown changes nothing. An edited failed or interrupted reply becomes complete. In
        the same transaction, what was derived from the old text is invalidated and its rebuilding queued
        (InvalidationService.message_changed). Raises NotFoundError, ValidationFailedError and PayloadTooLargeError as
        `send` does, and ConflictError for a system message, one still being produced, or a voice note without a
        transcript: an edit asks for no reply, so VoiceMessageService takes its text instead.
        """
        check_text(content)
        moment = self._clock()
        now = to_utc_text(moment)

        def work(connection: Connection) -> Message:
            message, _ = _visible_message(connection, message_id)
            if message.author is Author.SYSTEM:
                raise ConflictError("I messaggi di sistema non si modificano.")
            _require_settled(message)
            if _is_note(message) and message.status is MessageStatus.FAILED:
                raise ConflictError(_NOTE_WITHOUT_TEXT)
            if content == message.content:
                return message
            variant_id = new_id()
            repository.insert_variant(
                connection,
                variant_id=variant_id,
                message_id=message.id,
                content=content,
                content_hash=content_hash(content),
                source=VariantSource.EDITED,
                status=VariantStatus.COMPLETE,
                now=now,
            )
            repository.update_message(
                connection,
                message.id,
                content=content,
                active_variant_id=variant_id,
                status=MessageStatus.COMPLETE.value,
                edited_at=now,
            )
            edited = _reload(connection, message.id)
            self._invalidation.message_changed(connection, edited, moment)
            return edited

        return write(self._engine, work)

    def delete(self, message_id: str) -> list[Announcement]:
        """Soft-deletes the message: it leaves the history and every read, and its row and variants stay stored. In
        the same transaction, what was derived from it is invalidated and its rebuilding queued. The sound of a voice
        message does not stay: its file is removed after the commit.

        A voice note can go at any time: its transcription ends, and so does the reply that waits for that note alone
        (lyrveil.services.voice_notes.forget_note). Returns the events to publish, which tell of that reply.

        Raises NotFoundError when it does not exist or is already deleted, and ConflictError while any other message
        is queued or streaming.
        """
        moment = self._clock()
        now = to_utc_text(moment)

        def work(connection: Connection) -> tuple[list[str], list[Announcement]]:
            message, _ = _visible_message(connection, message_id)
            note = _is_note(message)
            if not note:
                _require_settled(message)
            repository.update_message(connection, message.id, deleted_at=now)
            # A note that never got a text supports nothing.
            if message.content or not note:
                self._invalidation.message_changed(connection, _reload(connection, message.id), moment)
            sounds = voice_repository.delete_of_message(connection, message.id, now)
            return sounds, forget_note(connection, self._queue, message, now) if note else []

        sounds, events = write(self._engine, work)
        if self._media is not None:
            remove_files(self._media, sounds)
        return events

    def regenerate(
        self, message_id: str, *, choice: DirectionChoice | None = None, text: str | None = None
    ) -> Regeneration:
        """Adds a `generated` variant to the last character message, makes it the active one and queues a
        `chat_regenerate` job to fill it. The earlier variants stay as alternatives, selectable with
        `activate_variant`; the message is `queued` and its text empty until the job writes. What was derived from the
        variant shown before is invalidated in the same transaction; the stored reply queues its re-evaluation.

        `choice` or `text`, never both, is a direction for this version only (ADR 0101). It is stored in the new
        variant, where its run reads it, also when that run is tried again; the job and the logs never hold it.

        Raises ValidationFailedError and ContentPolicyBlockedError for a direction that is refused (`_direction`),
        NotFoundError, and ConflictError when the message is not the last visible message of an active
        conversation, is not a character's, is still being produced, or the queue is full (the new variant is then
        marked failed and the older ones stay selectable).
        """
        direction = _direction(choice, text)
        moment = self._clock()
        now = to_utc_text(moment)

        def prepare(connection: Connection) -> tuple[Message, str, str, str]:
            message, conversation = _visible_message(connection, message_id)
            _require_active(conversation)
            _require_last_reply(connection, message)
            _require_settled(message)
            variant_id = new_id()
            repository.insert_variant(
                connection,
                variant_id=variant_id,
                message_id=message.id,
                content="",
                content_hash=content_hash(""),
                source=VariantSource.GENERATED,
                status=VariantStatus.STREAMING,
                now=now,
            )
            if direction is not None:
                kept = json.dumps(direction_record(direction), ensure_ascii=False)
                repository.update_variant(connection, variant_id, generation_params_json=kept)
            repository.update_message(
                connection, message.id, content="", active_variant_id=variant_id, status=MessageStatus.QUEUED.value
            )
            queued = _reload(connection, message.id)
            self._invalidation.message_changed(connection, queued, moment)
            return queued, variant_id, conversation.character_id, conversation.id

        message, variant_id, character_id, conversation_id = write(self._engine, prepare)
        job = self._queue_job(
            JobKind.CHAT_REGENERATE,
            f"chat_regenerate:{variant_id}",
            conversation_id,
            character_id,
            message,
            {"message_id": message.id, "variant_id": variant_id},
        )
        return Regeneration(message=self._current(message.id), variant_id=variant_id, job=job)

    def variants(self, message_id: str) -> list[Variant]:
        """Returns every version of the message in creation order. Raises NotFoundError for a missing or deleted
        message."""

        def load(connection: Connection) -> list[Variant]:
            _visible_message(connection, message_id)
            return repository.list_variants(connection, message_id)

        return read(self._engine, load)

    def activate_variant(self, message_id: str, variant_id: str) -> Message:
        """Makes `variant_id` the shown version of the last character message and returns the message. Its text and
        status become the variant's. Choosing the active variant changes nothing. In the same transaction, what was
        derived from the variant shown before is invalidated and its rebuilding queued.

        Raises NotFoundError for a missing message or a variant of another message, and ConflictError when the message
        is not the last visible message of its conversation, is not a character's, is still being produced, or the
        variant is still streaming.
        """
        moment = self._clock()

        def work(connection: Connection) -> Message:
            message, _ = _visible_message(connection, message_id)
            _require_last_reply(connection, message)
            _require_settled(message)
            variant = repository.get_variant(connection, variant_id)
            if variant is None or variant.message_id != message.id:
                raise NotFoundError("Variante non trovata.")
            if variant.id == message.active_variant_id:
                return message
            if variant.status is VariantStatus.STREAMING:
                raise ConflictError(_BUSY)
            repository.update_message(
                connection,
                message.id,
                content=variant.content,
                active_variant_id=variant.id,
                status=MessageStatus(variant.status.value).value,
            )
            switched = _reload(connection, message.id)
            self._invalidation.message_changed(connection, switched, moment)
            return switched

        return write(self._engine, work)

    def _current(self, message_id: str) -> Message:
        message = read(self._engine, lambda connection: repository.get_message(connection, message_id))
        assert message is not None
        return message

    def _queue_job(
        self,
        kind: JobKind,
        key: str,
        conversation_id: str,
        character_id: str,
        message: Message,
        payload: dict[str, Any],
    ) -> JobRef:
        """Queues the job for `message` under `key`, in its own transaction after the message was saved.

        A job already stored under `key` is returned as it is. When the queue is full nothing is queued: the message
        and its active variant are marked failed in another transaction, and ConflictError is raised. A failed
        message whose job did not exist, which an earlier full queue left, goes back to queued with its job.
        """

        def enqueue(connection: Connection) -> JobRef:
            existed = repository.job_exists(connection, key)
            job = self._queue.enqueue(
                connection,
                kind,
                payload,
                conversation_id=conversation_id,
                character_id=character_id,
                message_id=message.id,
                idempotency_key=key,
            )
            if not existed:
                stored = repository.get_message(connection, message.id)
                variant_id = None if stored is None else stored.active_variant_id
                if stored is not None and variant_id and stored.status is MessageStatus.FAILED:
                    repository.update_message(connection, message.id, status=MessageStatus.QUEUED.value)
                    repository.update_variant(connection, variant_id, status=VariantStatus.STREAMING.value)
            return JobRef(
                id=job.id,
                kind=job.kind.value,
                status=job.status.value,
                queue_position=repository.queue_position(connection, job.id),
            )

        try:
            return write(self._engine, enqueue)
        except QueueFullError:

            def fail(connection: Connection) -> None:
                repository.update_message(connection, message.id, status=MessageStatus.FAILED.value)
                if message.active_variant_id:
                    repository.update_variant(connection, message.active_variant_id, status=VariantStatus.FAILED.value)

            write(self._engine, fail)
            raise ConflictError(_QUEUE_FULL) from None


def check_text(content: str) -> None:
    """Returns when `content` can be the text of a message. Raises ValidationFailedError for a blank one and
    PayloadTooLargeError over MAX_MESSAGE_CHARS."""
    if not content.strip():
        raise ValidationFailedError("Il messaggio è vuoto.")
    if len(content) > MAX_MESSAGE_CHARS:
        raise PayloadTooLargeError(f"Il messaggio supera i {MAX_MESSAGE_CHARS} caratteri.")


def _direction(choice: DirectionChoice | None, text: str | None) -> Direction | None:
    """Returns the direction of a new version, its text on one line, or None when neither is given.

    Raises ValidationFailedError for both at once, a blank text or one over MAX_DIRECTION_CHARS, and
    ContentPolicyBlockedError, which never quotes it, for a text that the content guard refuses: it is an instruction
    to the character, so the rules of a card apply to it (ADR 0018).
    """
    if text is None:
        return None if choice is None else Direction(choice=choice)
    if choice is not None:
        raise ValidationFailedError("Scegli un'indicazione pronta oppure scrivine una.")
    line = " ".join(text.split())
    if not line:
        raise ValidationFailedError("L'indicazione è vuota.")
    if len(line) > MAX_DIRECTION_CHARS:
        raise ValidationFailedError(f"L'indicazione supera i {MAX_DIRECTION_CHARS} caratteri.")
    if find_violation(line) is not None:
        raise ContentPolicyBlockedError(
            "L'indicazione descrive un minore o un contenuto che l'app non consente. Modifica il testo."
        )
    return Direction(text=line)


def _visible_conversation(connection: Connection, conversation_id: str) -> Conversation:
    conversation = conversation_repository.get(connection, conversation_id)
    if conversation is None or conversation.status is ConversationStatus.DELETED:
        raise NotFoundError(_NO_CHAT)
    return conversation


def _visible_message(connection: Connection, message_id: str) -> tuple[Message, Conversation]:
    message = repository.get_message(connection, message_id)
    if message is None or message.deleted_at is not None:
        raise NotFoundError(_NO_MESSAGE)
    return message, _visible_conversation(connection, message.conversation_id)


def _require_active(conversation: Conversation) -> None:
    if conversation.status is not ConversationStatus.ACTIVE:
        raise ConflictError("La conversazione è archiviata.")


def _require_settled(message: Message) -> None:
    if message.status in PENDING:
        raise ConflictError(_BUSY)


def _is_note(message: Message) -> bool:
    return message.voice is not None and message.voice.source is VoiceSource.RECORDED


def _require_last_reply(connection: Connection, message: Message) -> None:
    last = repository.last_visible(connection, message.conversation_id)
    if message.author is not Author.CHARACTER or last is None or last.id != message.id:
        raise ConflictError(_ONLY_LAST_REPLY)


def _open_reply(connection: Connection, conversation_id: str) -> Message | None:
    """Returns the reply that a message sent now joins (ADR 0100), or None when it gets a reply of its own.

    That is the newest visible message, when it is the first version of a text reply that waits, or runs and has shown
    no text, and its job neither ended nor was asked to stop. A reply without a job counts: its send is about to queue
    it, or died before that, and this send then queues it. A photo, a proactive message or a new version of an earlier
    reply is never joined.
    """
    last = repository.last_visible(connection, conversation_id)
    if (
        last is None
        or last.author is not Author.CHARACTER
        or last.kind != "text"
        or last.status not in PENDING
        or last.content
        or last.variant_count != 1
        or repository.reply_job_ending(connection, last.id)
    ):
        return None
    return last


def take_place(connection: Connection, conversation_id: str, now: str) -> tuple[int, Message | None]:
    """Returns the number of a message that the user sends now, and the reply it joins (`_open_reply`), which has moved
    after it; None for a message that needs a reply of its own (insert_reply)."""
    joined = _open_reply(connection, conversation_id)
    seq = repository.take_seq(connection, conversation_id, now)
    if joined is None:
        return seq, None
    # The reply takes the new number and leaves its own: two messages never hold one.
    repository.update_message(connection, joined.id, seq=seq, created_at=now)
    return joined.seq, _reload(connection, joined.id)


def insert_reply(connection: Connection, conversation_id: str, character_id: str, now: str) -> Message:
    """Adds the empty reply of `character_id` that a `chat_reply` job fills, after every other message, and returns
    it."""
    return insert_with_variant(
        connection,
        conversation_id,
        Author.CHARACTER,
        MessageStatus.QUEUED,
        "",
        VariantSource.GENERATED,
        VariantStatus.STREAMING,
        now,
        character_id=character_id,
    )


def _reload(connection: Connection, message_id: str) -> Message:
    message = repository.get_message(connection, message_id)
    assert message is not None
    return message


def insert_with_variant(
    connection: Connection,
    conversation_id: str,
    author: Author,
    status: MessageStatus,
    content: str,
    source: VariantSource,
    variant_status: VariantStatus,
    now: str,
    *,
    client_message_id: str | None = None,
    seq: int | None = None,
    character_id: str | None = None,
) -> Message:
    """Adds a message with its first variant, active, and returns it. It takes the number `seq`, which must be free, or
    the conversation's next one when that is None. Only a user message starts `sent`; one of a character needs its
    `character_id`."""
    message_id = new_id()
    variant_id = new_id()
    repository.insert_message(
        connection,
        message_id=message_id,
        conversation_id=conversation_id,
        seq=repository.take_seq(connection, conversation_id, now) if seq is None else seq,
        client_message_id=client_message_id,
        author=author,
        character_id=character_id,
        status=status,
        read_state="sent" if author is Author.USER else None,
        content=content,
        now=now,
    )
    repository.insert_variant(
        connection,
        variant_id=variant_id,
        message_id=message_id,
        content=content,
        content_hash=content_hash(content),
        source=source,
        status=variant_status,
        now=now,
    )
    repository.update_message(connection, message_id, active_variant_id=variant_id)
    return _reload(connection, message_id)
