"""What several integration tests need of the members of a chat (ADR 0090): the one that writes a message, and a
second one."""

from sqlalchemy import Connection, text

from lyrveil.domain.messages import Author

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
