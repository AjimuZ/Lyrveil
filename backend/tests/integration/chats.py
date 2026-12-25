"""What several integration tests need of the members of a chat (ADR 0090): the one that writes a message, a second one,
and what each of them wrote."""

import json
from collections.abc import Mapping

from sqlalchemy import Connection, text

from lyrveil.domain.identifiers import new_id
from lyrveil.domain.messages import Author, MessageStatus, VariantSource, VariantStatus, content_hash
from lyrveil.persistence import messages as message_repository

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
