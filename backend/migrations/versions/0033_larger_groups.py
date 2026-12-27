"""Larger groups: from where to where each member was in the chat, and who answers in it (ADR 0120, P33.1).

Revision ID: 0033
Revises: 0032

`conversation_members.joined_seq` is the number of the last message written before the character came, 0 for one that is
there from the start, and `left_seq` that of the last one written before it left, NULL while it is in the chat. The row
of who left stays, so its messages and its memories keep their owner; one that was there for no message has none.

`conversations.group_reply_mode` and `group_cross_replies` are what the user chose for the group, NULL while the rule
follows how many characters it has (lyrveil.domain.conversations).

The CHECK of the position held three places. It is edited in place with the procedure of revision 0019: the table
cannot be built again, because the trigger `conversations_first_member` writes into it. How many characters a group can
have is a rule of the application, MAX_MEMBERS, so another limit needs no revision.

Every row stays as it is: everybody was there from the start and nobody left. The downgrade refuses while a chat has
more than three characters, one that came later or one that left, which the older code cannot keep.
"""

import sqlalchemy as sa
from alembic import op

revision = "0033"
down_revision = "0032"

_THREE_PLACES = "position BETWEEN 0 AND 2"
_ANY_PLACE = "position >= 0"


def _replace_in_members(old: str, new: str) -> None:
    """Replaces `old` with `new` in the stored CREATE TABLE text of `conversation_members`, which must hold `old`
    once."""
    connection = op.get_bind()
    schema = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'conversation_members'"
    ).scalar_one()
    if schema.count(old) != 1:
        raise RuntimeError("the conversation_members schema does not have the expected position rule")
    version = int(connection.exec_driver_sql("PRAGMA schema_version").scalar_one())
    connection.exec_driver_sql("PRAGMA writable_schema = ON")
    connection.execute(
        sa.text("UPDATE sqlite_master SET sql = :sql WHERE type = 'table' AND name = 'conversation_members'"),
        {"sql": schema.replace(old, new)},
    )
    connection.exec_driver_sql(f"PRAGMA schema_version = {version + 1}")
    connection.exec_driver_sql("PRAGMA writable_schema = OFF")


def upgrade() -> None:
    op.execute(
        "ALTER TABLE conversation_members ADD COLUMN joined_seq INTEGER NOT NULL DEFAULT 0 "
        "CONSTRAINT ck_conversation_members_joined CHECK (joined_seq >= 0)"
    )
    op.execute(
        "ALTER TABLE conversation_members ADD COLUMN left_seq INTEGER "
        "CONSTRAINT ck_conversation_members_left CHECK (left_seq IS NULL OR left_seq >= joined_seq)"
    )
    op.execute(
        "ALTER TABLE conversations ADD COLUMN group_reply_mode TEXT "
        "CONSTRAINT ck_conversations_group_reply_mode "
        "CHECK (group_reply_mode IS NULL OR group_reply_mode IN ('all', 'some'))"
    )
    op.execute(
        "ALTER TABLE conversations ADD COLUMN group_cross_replies INTEGER "
        "CONSTRAINT ck_conversations_group_cross_replies "
        "CHECK (group_cross_replies IS NULL OR group_cross_replies IN (0, 1))"
    )
    _replace_in_members(_THREE_PLACES, _ANY_PLACE)


def downgrade() -> None:
    larger = (
        op.get_bind()
        .exec_driver_sql(
            "SELECT count(*) FROM conversation_members WHERE position > 2 OR joined_seq > 0 OR left_seq IS NOT NULL"
        )
        .scalar_one()
    )
    if larger:
        raise RuntimeError(
            "delete the groups with more than three characters, and those whose characters changed, first: the "
            "revision before this one cannot keep them"
        )
    # `left_seq` first: its rule names `joined_seq`.
    op.execute("ALTER TABLE conversation_members DROP COLUMN left_seq")
    op.execute("ALTER TABLE conversation_members DROP COLUMN joined_seq")
    op.execute("ALTER TABLE conversations DROP COLUMN group_cross_replies")
    op.execute("ALTER TABLE conversations DROP COLUMN group_reply_mode")
    _replace_in_members(_ANY_PLACE, _THREE_PLACES)
