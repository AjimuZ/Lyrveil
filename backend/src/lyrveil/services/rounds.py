"""The place that a message of the user takes in its chat, and the replies that answer it (ADR 0100, ADR 0090).

A message joins the replies that have shown nothing yet, one in a private chat and one for each member that still has to
write in a group: it goes before them all. Whoever it calls and is not already waiting gets one more reply, so a private
chat is a group of one that every message calls. Who is called is the rule of lyrveil.context.turn_order. Written
messages and voice notes enter the chat here, and so does the reply of a member that somebody else makes write (ADR
0120).

Every function works in the caller's write transaction and never commits.
"""

import json
from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import Connection

from lyrveil.context.turn_order import SOME, asked, called, calls_everyone, who_answers
from lyrveil.domain.conversations import Conversation, ConversationStatus
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.messages import (
    PENDING,
    Author,
    Message,
    MessageStatus,
    VariantSource,
    VariantStatus,
    content_hash,
)
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence import personas as persona_repository
from lyrveil.services.generation_record import TURN, Turn, recorded_turn, turn_record

# The most messages of characters after one message of the user (ADR 0120). The prompt of a reply keeps all of them,
# whatever they cost (lyrveil.context.builder), and with this many of the longest it still fits its window.
MAX_ROUND_REPLIES = 12


@dataclass(frozen=True)
class Place:
    """Where a message goes: its number `seq`, the replies that it joins, already moved after it, the ids of the
    members it calls that wait for nothing, in the order in which they answer (add_replies), and the `turn` that their
    replies are marked with, Turn.NOTE for a voice note in a group."""

    seq: int
    joined: tuple[Message, ...]
    called: tuple[str, ...]
    turn: Turn | None = None


def take_place(connection: Connection, conversation: Conversation, content: str, now: str) -> Place:
    """Returns the place of a message that the user sends now. The caller stores it under that number, then adds the
    replies of `Place.called`. `content` tells which members of a group it calls; the empty one of a voice note calls
    them all. Where two members answer at a time, a content that names nobody and joins a reply calls nobody else."""
    joined = _open_replies(connection, conversation.id)
    waiting = {reply.character_id for reply in joined if reply.character_id is not None}
    called = tuple(member for member in _called(connection, conversation, content, waiting) if member not in waiting)
    turn = Turn.NOTE if conversation.is_group and not content else None
    seq = repository.take_seq(connection, conversation.id, now)
    if not joined:
        return Place(seq, (), called, turn)
    numbers = [*(reply.seq for reply in joined), seq]
    if repository.is_removed_after(connection, conversation.id, numbers[0]):
        # A reply that a voice note did not call was removed among those that wait. With a number after that one's, the
        # message stays after everything that was there before it, as repository.answers_from takes for granted.
        numbers = [seq, *(repository.take_seq(connection, conversation.id, now) for _ in joined)]
    # The message takes the first number and the replies the next ones, the last one first: two messages never hold one
    # number.
    for reply, number in zip(reversed(joined), reversed(numbers[1:]), strict=True):
        repository.update_message(connection, reply.id, seq=number, created_at=now)
    return Place(numbers[0], tuple(_reload(connection, reply.id) for reply in joined), called, turn)


def add_replies(connection: Connection, conversation_id: str, place: Place, now: str) -> tuple[Message, ...]:
    """Adds the empty reply of each member that the message calls, after every other message, and returns all the
    replies that answer it, those it joined first."""
    added = [insert_reply(connection, conversation_id, member, now, turn=place.turn) for member in place.called]
    return (*place.joined, *added)


def who_sends_photo(connection: Connection, conversation: Conversation, content: str) -> str:
    """Returns the member that sends the photo that `content`, which the user writes now, asks for: the first of those
    that would answer it."""
    return _called(connection, conversation, content)[0]


def who_sends_photo_of(conversation: Conversation, content: str, waiting: Sequence[Message]) -> str | None:
    """Returns the member that sends the photo that a voice note asks for, now that its text `content` is there: among
    those whose replies are `waiting` for it, the first that the text names, or the first of all when it names nobody.
    None when none of them waits any more, because the user stopped their replies."""
    members = [reply.character_id for reply in waiting]
    named = called(content, _first_names(conversation)) if conversation.is_group else ()
    return next((member for member in named or members if member in members), None)


def called_for_nothing(
    connection: Connection, conversation: Conversation, waiting: Sequence[Message], *, besides: str | None = None
) -> list[Message]:
    """Returns those of `waiting` that no message of the user asks for, now that a voice note has its text or will
    never get one. `waiting` are the replies that wait for the note, in the order of the chat.

    The messages that a member has not answered yet (repository.answers_from), neither deleted nor failed, are read from
    the oldest, and each one calls whom it would have called had its words been there from the start: those it names,
    else the members that the rule of the chat says (lyrveil.context.turn_order). Where two answer at a time, a message
    that names nobody joins the replies already asked for, and only when there is none calls the first SOME of
    `waiting`, which a note makes in the order of that rule. Another note that still waits calls everybody. `besides` is
    the id of a message that something else answers. A reply that the user or another member asked for always stays.

    When no other note waits, the replies that stay lose the mark Turn.NOTE: from then on a message has asked for them.
    """
    if not waiting:
        return []
    turns = {reply.id: _turn_of(connection, reply) for reply in waiting}
    answered = repository.last_answer_seq(connection, conversation.id, waiting[0].seq)
    after: dict[str, int] = {}
    for reply in waiting:
        seq = repository.answers_from(connection, reply)
        # Only a note made this member wait: what was written before the last answer had made its own replies.
        after[reply.id] = max(seq, answered) if turns[reply.id] is Turn.NOTE else seq
    messages = [
        message
        for message in repository.user_messages(
            connection, conversation.id, min(after.values()), max(reply.seq for reply in waiting)
        )
        if message.id != besides
    ]
    names = _first_names(conversation) if conversation.is_group else {}
    stay = {reply.id for reply in waiting if turns[reply.id] in (Turn.USER, Turn.MEMBER)}
    for message in messages:
        readers = [reply for reply in waiting if after[reply.id] < message.seq < reply.seq]
        named = called(message.content, names)
        if named:
            asked = [reply for reply in readers if reply.character_id in named]
        elif (
            conversation.reply_mode == "all"
            or not message.content
            or calls_everyone(message.content, conversation.effective_language)
        ):
            asked = readers
        else:
            asked = [reply for reply in readers if turns[reply.id] is not Turn.NOTE]
            if not asked and not stay:
                asked = readers[:SOME]
        stay.update(reply.id for reply in asked)
    if all(message.content for message in messages):
        for reply in waiting:
            if reply.id in stay and turns[reply.id] is Turn.NOTE:
                _mark(connection, reply, None)
    return [reply for reply in waiting if reply.id not in stay]


def reply_in_progress(connection: Connection, conversation_id: str, character_id: str) -> Message | None:
    """Returns the text of the member that waits or is being written, a new version of an earlier one included, or None
    when there is none. A first version that the user has asked to stop does not count: nothing more comes of it."""
    for reply in repository.pending_replies(connection, conversation_id, 0):
        if reply.character_id == character_id and (
            reply.variant_count > 1 or not repository.reply_job_ending(connection, reply.id)
        ):
            return reply
    return None


def is_round_full(connection: Connection, conversation_id: str, user_seq: int) -> bool:
    """Tells whether the message of the user numbered `user_seq`, the newest one, already has MAX_ROUND_REPLIES messages
    of characters after it, those that wait included."""
    return repository.count_replies_after(connection, conversation_id, user_seq) >= MAX_ROUND_REPLIES


def mark_as_chosen(connection: Connection, reply: Message) -> None:
    """Records that the user wants `reply`, which already waits, so a voice note that calls others does not let it go
    (called_for_nothing). One that another member asked for keeps its own mark, which holds it as well."""
    if _turn_of(connection, reply) is not Turn.MEMBER:
        _mark(connection, reply, Turn.USER)


def answer_question(connection: Connection, queue: JobQueue, message_id: str, now: str) -> Message | None:
    """Adds the reply of the member to whom `message_id`, which another one has just finished, asks something by name
    (lyrveil.context.turn_order.asked), queues its job and returns it, or None when nobody has to answer (ADR 0120).

    There is one such answer at most after each message of the user, also when it was deleted, has failed or was written
    again, so it never starts another one. Nobody answers a new version of a message or one that was cut short, in a
    chat that is archived or that has these answers off, once the user has written again, after MAX_ROUND_REPLIES, or
    when the queue is full. A member that already waits gets no second reply: it reads the question before it writes."""
    message = repository.get_message(connection, message_id)
    if (
        message is None
        or message.deleted_at is not None
        or message.status is not MessageStatus.COMPLETE
        or message.variant_count > 1
    ):
        return None
    conversation = conversation_repository.get(connection, message.conversation_id)
    if (
        conversation is None
        or conversation.status is not ConversationStatus.ACTIVE
        or not conversation.is_group
        or not conversation.cross_replies
    ):
        return None
    # A voice note that waits for its transcript is not found here, but it calls every member, so all of them wait.
    answered = repository.newest_user_text(connection, conversation.id)
    if answered is None or answered.seq > message.seq:
        return None
    if repository.has_turn_after(connection, conversation.id, answered.seq, Turn.MEMBER):
        return None
    others = {member: name for member, name in _first_names(conversation).items() if member != message.character_id}
    member = asked(message.content, others, persona_repository.chat_persona(connection, conversation.id).name)
    if (
        member is None
        or reply_in_progress(connection, conversation.id, member) is not None
        or is_round_full(connection, conversation.id, answered.seq)
        or not queue.has_room(connection)
    ):
        return None
    reply = insert_reply(connection, conversation.id, member, now, turn=Turn.MEMBER)
    queue_reply(connection, queue, reply, answered.id)
    return _reload(connection, reply.id)


def queue_reply(connection: Connection, queue: JobQueue, reply: Message, user_message_id: str) -> Job:
    """Queues the job that fills `reply`, which answers the user's message `user_message_id`, and returns it, or the job
    that the reply already has. Raises QueueFullError when there is no room for it."""
    assert reply.active_variant_id is not None, "a reply that waits has the version that its run fills"
    return queue.enqueue(
        connection,
        JobKind.CHAT_REPLY,
        {
            "user_message_id": user_message_id,
            "reply_message_id": reply.id,
            "variant_id": reply.active_variant_id,
            "intent": "auto",
        },
        conversation_id=reply.conversation_id,
        character_id=reply.character_id,
        message_id=reply.id,
        idempotency_key=f"chat_reply:{reply.id}",
    )


def insert_reply(
    connection: Connection, conversation_id: str, character_id: str, now: str, *, turn: Turn | None = None
) -> Message:
    """Adds the empty reply of `character_id` that a `chat_reply` job fills, after every other message, and returns
    it. `turn` says why the member writes when no text of the user calls it."""
    reply = insert_with_variant(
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
    if turn is not None:
        _mark(connection, reply, turn)
    return reply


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


def _called(
    connection: Connection, conversation: Conversation, content: str, waiting: Collection[str] = ()
) -> tuple[str, ...]:
    """Returns the members that answer the message, in order: the one character of a private chat, always. It is empty
    only when the members in `waiting` already answer it."""
    if not conversation.is_group:
        return (conversation.character_id,)
    return who_answers(
        content,
        _first_names(conversation),
        repository.round_opener(connection, conversation.id),
        mode=conversation.reply_mode,
        last_wrote=repository.last_written(connection, conversation.id),
        waiting=waiting,
        language=conversation.effective_language,
    )


def _turn_of(connection: Connection, reply: Message) -> Turn | None:
    assert reply.active_variant_id is not None, "a reply that waits has the version that its run fills"
    return recorded_turn(repository.generation_params(connection, reply.active_variant_id))


def _mark(connection: Connection, reply: Message, turn: Turn | None) -> None:
    """Writes in the record of the version that `reply` waits for why its member writes, or takes the mark away. The
    rest of the record stays."""
    assert reply.active_variant_id is not None, "a reply that waits has the version that its run fills"
    record = repository.generation_params(connection, reply.active_variant_id)
    record.pop(TURN, None)
    record |= turn_record(turn)
    kept = json.dumps(record, ensure_ascii=False) if record else None
    repository.update_variant(connection, reply.active_variant_id, generation_params_json=kept)


def _first_names(conversation: Conversation) -> dict[str, str]:
    """Returns the first name of each member under its id, in the order of the chat."""
    return {member.character_id: member.first_name for member in conversation.members}


def _open_replies(connection: Connection, conversation_id: str) -> tuple[Message, ...]:
    """Returns the replies that a message sent now joins (ADR 0100), in the order of the chat, or () when it joins none.

    They are the newest visible messages, back to the first that is not the first version of a text reply that waits,
    or runs and has shown no text, and whose job neither ended nor was asked to stop; one for each member at most. A
    reply without a job counts: its send is about to queue it, or died before that, and this send then queues it. A
    photo, a proactive message or a new version of an earlier reply is never joined.
    """
    found: list[Message] = []
    before: int | None = None
    while True:
        newest = repository.page(connection, conversation_id, before, 1)
        if not newest or not _is_open(connection, newest[0]):
            break
        [reply] = newest
        if any(reply.character_id == later.character_id for later in found):
            break
        found.append(reply)
        before = reply.seq
    return tuple(reversed(found))


def _is_open(connection: Connection, message: Message) -> bool:
    return (
        message.author is Author.CHARACTER
        and message.kind == "text"
        and message.status in PENDING
        and not message.content
        and message.variant_count == 1
        and not repository.reply_job_ending(connection, message.id)
    )


def _reload(connection: Connection, message_id: str) -> Message:
    message = repository.get_message(connection, message_id)
    assert message is not None
    return message
