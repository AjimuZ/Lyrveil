"""MessageService: sends messages, edits, deletes, regenerates replies into variants and pages through history.

A send saves first (docs/architecture.md, invariant 5): the user's message and the reply placeholder are committed in
one transaction, and the reply job is queued in a second one. A crash between the two leaves a message without a job,
and a retry with the same `client_message_id` queues the missing job without writing the message again. A message sent
while the reply to the one before it has shown nothing joins that reply instead of getting its own (ADR 0100). In a
group each member that the message calls gets its reply and its job (lyrveil.services.rounds, ADR 0090), and the user
can make one of them write without a message (ADR 0120).

An edit, a deletion, a regeneration and a variant switch invalidate the memories, episodes, state rows and summaries
derived from the message in their own transaction (InvalidationService), and queue the jobs that rebuild them.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, tzinfo
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.consistency.content_guard import find_joined_violation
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
from lyrveil.services.generation_record import Turn, direction_record
from lyrveil.services.images import ALREADY_SENT_AS_VOICE, ImageService, asks_for_photo, was_photo_request
from lyrveil.services.invalidation import InvalidationService
from lyrveil.services.rounds import (
    add_replies,
    insert_reply,
    insert_with_variant,
    is_round_full,
    mark_as_chosen,
    queue_reply,
    reply_in_progress,
    reply_key,
    require_present,
    take_place,
)
from lyrveil.services.shown_jobs import job_ref
from lyrveil.services.voice_clips import remove_files
from lyrveil.services.voice_notes import forget_note

_NO_CHAT = "Conversazione non trovata."
_NO_MESSAGE = "Messaggio non trovato."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."
_ONLY_LAST_REPLY = "Solo l'ultima risposta del personaggio può essere rigenerata o cambiata."
_BUSY = "Il messaggio è ancora in elaborazione."
_NOTE_WITHOUT_TEXT = "Il vocale non è stato trascritto. Riprova, oppure scrivi tu il testo."
_ONE_CHARACTER = "In questa chat c'è un solo personaggio."
_NOT_IN_GROUP = "Questo personaggio non è nel gruppo."
_NOTHING_WRITTEN = "Scrivi prima un messaggio: poi puoi scegliere chi risponde."
_ROUND_FULL = "Hanno già scritto in tanti: rispondi anche tu, poi continuano loro."


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class _Task:
    """A job that a message waits for: its kind, its idempotency key and its payload."""

    message: Message
    kind: JobKind
    key: str
    payload: dict[str, Any]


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

        When the newest message of the chat is a reply that still waits, or runs and has shown no text, the message
        joins it (ADR 0100): it takes the reply's number, the reply moves to the next one, after it, and the reply and
        its job are returned. The run that produces the reply reads both messages, also when it had already begun
        (ChatInferenceService). In a group the message joins every reply that still waits, and each member that it calls
        and that has none gets one more (lyrveil.services.rounds.take_place).

        Returns the stored user message, the reply placeholder (status `queued`, empty text, one `streaming` variant
        the job fills), the job and, in a group, the replies after that one. Sending the same `client_message_id` again
        to the conversation returns the first result and writes nothing new; if the first attempt died before queuing
        its jobs, the retry queues them, except those of the characters that have left the group since: they write no
        more, and their replies are not returned (ADR 0120).

        `intent` `text` always makes a text reply and `image` always an image (ImageService.request, in one
        transaction). `auto` makes an image when `images.auto_detect_requests` is on (the default), the message is at
        most MAX_REQUEST_CHARS long and the request detector reads it as a request in the conversation's language
        (lyrveil.images.request_detector) or, while the character offers a photo, it asks to send that one
        (lyrveil.images.offer_answer, ADR 0117); any other message gets a text reply. Without an ImageService, `image`
        raises ConflictError and `auto` never detects.

        Raises NotFoundError for a missing or deleted conversation, ConflictError for an archived one, for the
        unavailable `image` intent, for a retry when everybody that was to answer has left the group, and when the queue
        is full (a text message stays saved and the retry queues it; an image request saves nothing),
        ValidationFailedError for blank text, PayloadTooLargeError over MAX_MESSAGE_CHARS
        and ContentPolicyBlockedError, saving nothing, for an image request that describes a minor or, as
        RealPersonRefusedError, that asks for the likeness of a real person.
        """
        check_text(content)
        if intent == "image" and self._images is None:
            raise ConflictError("La generazione di immagini dalla chat non è ancora disponibile.")
        if self._images is not None and self._wants_image(conversation_id, content, intent, client_message_id):
            return self._images.request(conversation_id, content, client_message_id=client_message_id)
        now = to_utc_text(self._clock())

        def save(connection: Connection) -> tuple[Message, Sequence[Message]]:
            conversation = _visible_conversation(connection, conversation_id)
            if client_message_id is not None:
                stored = repository.find_by_client_id(connection, conversation_id, client_message_id)
                if stored is not None:
                    if voice_repository.is_note(connection, stored.id):
                        raise ConflictError(ALREADY_SENT_AS_VOICE)
                    replies = repository.replies_to(connection, conversation_id, stored.seq)
                    assert replies
                    return stored, _still_to_come(connection, conversation, replies)
            _require_active(conversation)
            place = take_place(connection, conversation, content, now)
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
                seq=place.seq,
            )
            return user, add_replies(connection, conversation_id, place, now)

        user, replies = write(self._engine, save)
        jobs = self._queue_jobs(
            [
                _Task(
                    reply,
                    JobKind.CHAT_REPLY,
                    reply_key(reply),
                    {
                        "user_message_id": user.id,
                        "reply_message_id": reply.id,
                        "variant_id": reply.active_variant_id,
                        "intent": intent,
                    },
                )
                for reply in replies
            ]
        )
        first, *others = [self._current(reply.id) for reply in replies]
        return SentMessage(message=self._current(user.id), reply=first, job=jobs[0], others=tuple(others))

    def speak(self, conversation_id: str, character_id: str) -> tuple[Message, JobRef]:
        """Makes one member of a group write now, without a message of the user (ADR 0120), and returns its reply with
        the job that fills it. It answers the user's newest message, after whatever the others have written since, also
        when it has already answered that one. A voice note counts as a message before its transcript is there.

        A member whose reply waits, or is being written, gets no second one: that reply is returned, and stays also when
        a voice note calls others. Else an empty reply is added at the end of the chat, in one transaction with its job.

        Raises NotFoundError for a missing or deleted conversation and for a character that is not in the group now, and
        ConflictError for an archived conversation, one with a single character, one in which the user has written
        nothing yet, a member that is writing a new version of an earlier reply, MAX_ROUND_REPLIES
        (lyrveil.services.rounds) after the user's newest message, and a full queue. In all these cases nothing changes.
        """
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> tuple[Message, JobRef]:
            conversation = _visible_conversation(connection, conversation_id)
            _require_active(conversation)
            if not conversation.is_group:
                raise ConflictError(_ONE_CHARACTER)
            if character_id not in conversation.member_ids:
                raise NotFoundError(_NOT_IN_GROUP)
            answered = repository.newest_user_message(connection, conversation.id)
            if answered is None:
                raise ConflictError(_NOTHING_WRITTEN)
            reply = reply_in_progress(connection, conversation.id, character_id)
            if reply is None:
                if is_round_full(connection, conversation.id, answered.seq):
                    raise ConflictError(_ROUND_FULL)
                reply = insert_reply(connection, conversation.id, character_id, now, turn=Turn.USER)
            elif reply.variant_count > 1:
                raise ConflictError(_BUSY)
            else:
                mark_as_chosen(connection, reply)
            job = job_ref(connection, queue_reply(connection, self._queue, reply, answered.id).id)
            assert job is not None, "the job was queued in this transaction"
            return _reload(connection, reply.id), job

        try:
            return write(self._engine, work)
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None

    def _wants_image(self, conversation_id: str, content: str, intent: str, client_message_id: str | None) -> bool:
        """Tells whether the message becomes an image request: always for the `image` intent, never for `text`, and for
        `auto` when it reads as one (asks_for_photo). A message sent again under the same `client_message_id` is what it
        was the first time: an offer that came or closed since then changes what its words ask for. A missing
        conversation answers False, so the text path raises its NotFoundError."""
        if intent != "auto":
            return intent == "image"
        if client_message_id is not None:
            drew = was_photo_request(self._engine, conversation_id, client_message_id)
            if drew is not None:
                return drew
        return asks_for_photo(self._engine, conversation_id, content, self._clock())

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
        conversation, is not a character's, is still being produced, was written by a character that has left the group,
        or the queue is full (the new variant is then marked failed and the older ones stay selectable).
        """
        direction = _direction(choice, text)
        moment = self._clock()
        now = to_utc_text(moment)

        def prepare(connection: Connection) -> tuple[Message, str]:
            message, conversation = _visible_message(connection, message_id)
            _require_active(conversation)
            _require_last_reply(connection, message)
            _require_settled(message)
            require_present(conversation, message)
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
            return queued, variant_id

        message, variant_id = write(self._engine, prepare)
        payload = {"message_id": message.id, "variant_id": variant_id}
        [job] = self._queue_jobs([_Task(message, JobKind.CHAT_REGENERATE, f"chat_regenerate:{variant_id}", payload)])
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

    def _queue_jobs(self, tasks: Sequence[_Task]) -> list[JobRef]:
        """Queues the job of each task for the character that writes its message, in one transaction after the messages
        were saved, and returns them in the same order.

        A job already stored under its key is returned as it is. When the queue has no room for all of them nothing is
        queued: each message without a job is marked failed with its active variant in another transaction, and
        ConflictError is raised. A failed message whose job did not exist, which an earlier full queue left, goes back
        to queued with its job.
        """

        def enqueue(connection: Connection, task: _Task) -> JobRef:
            message = task.message
            existed = repository.job_exists(connection, task.key)
            job = self._queue.enqueue(
                connection,
                task.kind,
                task.payload,
                conversation_id=message.conversation_id,
                character_id=message.character_id,
                message_id=message.id,
                idempotency_key=task.key,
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
            return write(self._engine, lambda connection: [enqueue(connection, task) for task in tasks])
        except QueueFullError:

            def fail(connection: Connection) -> None:
                for task in tasks:
                    if repository.job_exists(connection, task.key):
                        continue
                    repository.update_message(connection, task.message.id, status=MessageStatus.FAILED.value)
                    if task.message.active_variant_id:
                        failed = VariantStatus.FAILED.value
                        repository.update_variant(connection, task.message.active_variant_id, status=failed)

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
    if find_joined_violation(text) is not None:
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


def _still_to_come(connection: Connection, conversation: Conversation, replies: Sequence[Message]) -> list[Message]:
    """Returns the replies, one at least, without those that never had a job and whose character has left the group
    since. Raises ConflictError when none is left."""
    left = {member.character_id for member in conversation.past_members}
    kept = [
        reply
        for reply in replies
        if reply.character_id not in left or repository.job_exists(connection, reply_key(reply))
    ]
    if not kept:
        require_present(conversation, replies[0])
    return kept


def _require_last_reply(connection: Connection, message: Message) -> None:
    last = repository.last_visible(connection, message.conversation_id)
    if message.author is not Author.CHARACTER or last is None or last.id != message.id:
        raise ConflictError(_ONLY_LAST_REPLY)


def _reload(connection: Connection, message_id: str) -> Message:
    message = repository.get_message(connection, message_id)
    assert message is not None
    return message
