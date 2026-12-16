"""Debug mode of a conversation and the end of soft-deleted conversations (ADR 0063, P16.1).

Revision ID: 0024
Revises: 0023

`conversations.debug_mode` is 0 or 1, default 0: with 1 the character agrees to everything the user asks in that chat
(docs/prompting.md, Debug mode). A delete now removes a conversation for good, so the status `deleted` has no use any
more; the `CHECK` of revision 0003 keeps listing it, because SQLite cannot change a `CHECK` without rebuilding a table
that carries the full-text triggers of revision 0005. The chats deleted before this revision are not touched here:
their rows are removed by the backend at its next start (ConversationService.purge_leftovers), which also removes the
files of the images they keep, after the commit, as every purge does.

The downgrade drops the column; the purged chats do not come back.
"""

from alembic import op

revision = "0024"
down_revision = "0023"


def upgrade() -> None:
    op.execute(
        "ALTER TABLE conversations ADD COLUMN debug_mode INTEGER NOT NULL DEFAULT 0 "
        "CONSTRAINT ck_conversations_debug_mode CHECK (debug_mode IN (0, 1))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE conversations DROP COLUMN debug_mode")
