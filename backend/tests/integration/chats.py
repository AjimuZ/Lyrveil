"""What several integration tests need of the members of a chat (ADR 0090): the one that writes a message, a second one,
and what each of them wrote."""

import json
from collections.abc import Mapping

from sqlalchemy import Connection, Engine, text

from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import (
    PENDING,
    Author,
    Message,
    MessageStatus,
    VariantSource,
    VariantStatus,
    content_hash,
)
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import write
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.services.conversations import ConversationService
from lyrveil.services.messages import MessageService

# A character that a test adds to a chat by itself, for a group.
SECOND = "chiara"


def writer(connection: Connection, conversation_id: str, author: Author) -> str | None:
    """Returns the member that a message of `author` belongs to: the first one of the chat for a character's, and None
    for the user's and the system's."""
    if author is not Author.CHARACTER:
        return None
    sql = text("SELECT character_id FROM conversations WHERE id = :id")
    return str(connection.execute(sql, {"id": conversation_id}).scalar_one())


def add_second_member(connection: Connection, conversation_id: str, now: str) -> str:
    """Makes a group of the chat: stores Chiara Riva once and adds her after the first member. Returns her id."""
    connection.execute(
        text(
            "INSERT OR IGNORE INTO characters (id, first_name, last_name, age, status, created_at, updated_at) "
            "VALUES (:id, 'Chiara', 'Riva', 31, 'active', :now, :now)"
        ),
        {"id": SECOND, "now": now},
    )
    connection.execute(
        text("INSERT INTO conversation_members (conversation_id, character_id, position) VALUES (:chat, :id, 1)"),
        {"chat": conversation_id, "id": SECOND},
    )
    return SECOND


class Group:
    """A new group of Dario, the member `first`, and Chiara, the member SECOND, on `engine`, with its services on
    `queue`. `join` makes it larger."""

    def __init__(self, engine: Engine, queue: JobQueue | None = None) -> None:
        self.engine = engine
        self.queue = queue or JobQueue()
        self.messages = MessageService(engine, self.queue)
        self.first = new_id()
        self.names: dict[str | None, str] = {None: "Io", self.first: "Dario", SECOND: "Chiara"}
        now = to_utc_text(self.queue.now())
        self._add_character(self.first, "Dario", "Venturi")
        self.conversation_id = ConversationService(engine).create(self.first).id
        write(engine, lambda connection: add_second_member(connection, self.conversation_id, now))

    def _add_character(self, character_id: str, first_name: str, last_name: str) -> None:
        def work(connection: Connection) -> None:
            connection.execute(
                text(
                    "INSERT INTO characters (id, first_name, last_name, age, status, created_at, updated_at) "
                    "VALUES (:id, :first, :last, 34, 'active', :now, :now)"
                ),
                {"id": character_id, "first": first_name, "last": last_name, "now": to_utc_text(self.queue.now())},
            )

        write(self.engine, work)

    def join(self, first_name: str) -> str:
        """Stores a new character and puts it in the group after the others. Returns its id."""
        character_id = new_id()
        self.names[character_id] = first_name
        self._add_character(character_id, first_name, "Neri")

        def work(connection: Connection) -> None:
            assert conversation_repository.add_member(connection, self.conversation_id, character_id)

        write(self.engine, work)
        return character_id

    def send(self, content: str, client_message_id: str | None = None) -> list[Message]:
        """Sends a message of the user and returns the replies that wait for it, in order."""
        sent = self.messages.send(self.conversation_id, content, client_message_id=client_message_id)
        return [sent.reply, *sent.others]

    def finish(self, reply: Message, content: str) -> None:
        """Does what the reply job does at its end: stores the text and completes the message, its variant and job."""

        def work(connection: Connection) -> None:
            assert reply.active_variant_id is not None
            complete = VariantStatus.COMPLETE.value
            message_repository.update_variant(connection, reply.active_variant_id, content=content, status=complete)
            message_repository.update_message(connection, reply.id, content=content, status=complete)
            ended = text("UPDATE generation_jobs SET status = 'completed' WHERE message_id = :id")
            connection.execute(ended, {"id": reply.id})

        write(self.engine, work)

    def shown(self) -> list[tuple[str, str]]:
        """Returns the first name of who wrote each message of the chat, "Io" for the user, with its text, "…" while it
        is awaited."""
        items = self.messages.history(self.conversation_id).items
        return [(self.names[item.character_id], "…" if item.status in PENDING else item.content) for item in items]


def write_message(
    connection: Connection,
    conversation_id: str,
    member: str | None,
    content: str,
    now: str,
    checks: Mapping[str, int] | None = None,
) -> str:
    """Stores a complete message of `member`, or of the user when it is None, with its one active variant, and returns
    its id. `checks` are the reply checks that the variant records."""
    message_id, variant_id = new_id(), new_id()
    message_repository.insert_message(
        connection,
        message_id=message_id,
        conversation_id=conversation_id,
        seq=message_repository.take_seq(connection, conversation_id, now),
        client_message_id=None,
        author=Author.USER if member is None else Author.CHARACTER,
        character_id=member,
        status=MessageStatus.COMPLETE,
        read_state="sent" if member is None else None,
        content=content,
        now=now,
    )
    message_repository.insert_variant(
        connection,
        variant_id=variant_id,
        message_id=message_id,
        content=content,
        content_hash=content_hash(content),
        source=VariantSource.USER if member is None else VariantSource.GENERATED,
        status=VariantStatus.COMPLETE,
        now=now,
    )
    message_repository.update_message(connection, message_id, active_variant_id=variant_id)
    if checks is not None:
        record = json.dumps({"checks": dict(checks)})
        message_repository.update_variant(connection, variant_id, checks_json=record)
    return message_id
