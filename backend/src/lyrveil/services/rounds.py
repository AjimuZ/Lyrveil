"""The place that a message of the user takes in its chat, and the replies that answer it (ADR 0100, ADR 0090).

A message joins the replies that have shown nothing yet, one in a private chat and one for each member that still has to
write in a group: it goes before them all. Whoever it calls and is not already waiting gets one more reply, so a private
chat is a group of one that every message calls. Who is called is the rule of lyrveil.context.turn_order. Written
messages and voice notes enter the chat here.

Every function works in the caller's write transaction and never commits.
"""

from collections.abc import Collection, Sequence
from dataclasses import dataclass

from sqlalchemy import Connection

from lyrveil.context.turn_order import called, who_answers
from lyrveil.domain.conversations import Conversation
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
from lyrveil.persistence import messages as repository


@dataclass(frozen=True)
class Place:
    """Where a message goes: its number `seq`, the replies that it joins, already moved after it, and the ids of the
    members it calls that wait for nothing, in the order in which they answer (add_replies)."""

    seq: int
    joined: tuple[Message, ...]
    called: tuple[str, ...]


def take_place(connection: Connection, conversation: Conversation, content: str, now: str) -> Place:
    """Returns the place of a message that the user sends now. The caller stores it under that number, then adds the
    replies of `Place.called`. `content` tells which members of a group it calls; the empty one of a voice note calls
    them all. Where two members answer at a time, a content that names nobody and joins a reply calls nobody else."""
    joined = _open_replies(connection, conversation.id)
    waiting = {reply.character_id for reply in joined if reply.character_id is not None}
    called = tuple(member for member in _called(connection, conversation, content, waiting) if member not in waiting)
    seq = repository.take_seq(connection, conversation.id, now)
    if not joined:
        return Place(seq, (), called)
    # Each reply takes the number after its own, the last one first: two messages never hold one number.
    numbers = [reply.seq for reply in joined]
    for reply, number in zip(reversed(joined), reversed([*numbers[1:], seq]), strict=True):
        repository.update_message(connection, reply.id, seq=number, created_at=now)
    return Place(numbers[0], tuple(_reload(connection, reply.id) for reply in joined), called)


def add_replies(connection: Connection, conversation_id: str, place: Place, now: str) -> tuple[Message, ...]:
    """Adds the empty reply of each member that the message calls, after every other message, and returns all the
    replies that answer it, those it joined first."""
    added = [insert_reply(connection, conversation_id, member, now) for member in place.called]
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


def is_called_for(
    connection: Connection, conversation: Conversation, reply: Message, *, besides: str | None = None
) -> bool:
    """Tells whether a message of the user still asks for `reply`, which waits: one sent since its member last wrote
    (repository.answers_from), neither deleted nor failed, that calls the member. A voice note without its transcript
    calls everybody. `besides` is the id of a message that something else answers."""
    after = repository.answers_from(connection, reply)
    names = _first_names(conversation)
    for message in repository.user_messages(connection, conversation.id, after, reply.seq):
        named = called(message.content, names) if conversation.is_group else ()
        if message.id != besides and (not named or reply.character_id in named):
            return True
    return False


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
