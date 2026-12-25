"""Group chats: the members of a chat, the author of each message, and memories kept for each member (ADR 0090, P23.3).

Revision ID: 0032
Revises: 0031

`conversation_members` holds one row for each character of a chat, one-to-one chats included, with its position from 0
to 2 and its own extraction cursor. `conversations.character_id` stays and is the member at position 0: a trigger writes
that row with the chat, so no chat is ever without its first member. The cursor leaves `conversations`, which would keep
a second copy of the first member's.

`messages.character_id` tells which member wrote a character's message, and NULL is the user or the system.
`memory_extraction_runs.character_id` tells for which member a window was read. That table is not rebuilt: dropping it
would set `memory_revisions.run_id` to NULL, which the append-only trigger of the revisions refuses. So its unique key
stays the chat and the window hash, and the hash of every member after the first holds the member too.

`relationship_states` is keyed by chat and member, and an episode is unique for its member. Nothing points at
`relationship_states`, so that table is rebuilt.

The downgrade refuses while a chat has more than one member: the older code would show every reply as the first
member's and give it the memories of the others. Delete the groups first.
"""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"

_STATE_COLUMNS = (
    "familiarity, trust, confidence, tension, narrative, expectations, boundaries, emotional_state, current_topic, "
    "open_threads_json, goals_json, recent_event_ids_json, narrative_changes_json, last_history_id, updated_at"
)
_OF_THE_CHAT = "(SELECT c.character_id FROM conversations AS c WHERE c.id = {table}.conversation_id)"


def _fk(target: str, ondelete: str = "RESTRICT") -> sa.ForeignKey:
    return sa.ForeignKey(target, ondelete=ondelete)


def _create_states(name: str, *, by_member: bool) -> None:
    """Creates the state table as `name`, keyed by the chat or, with `by_member`, by the chat and the member."""
    keys = [sa.Column("conversation_id", sa.Text(), _fk("conversations.id"), primary_key=True)]
    if by_member:
        keys.append(sa.Column("character_id", sa.Text(), _fk("characters.id"), primary_key=True))
    op.create_table(
        name,
        *keys,
        sa.Column("familiarity", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("trust", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("confidence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("tension", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("narrative", sa.Text(), nullable=False, server_default=""),
        sa.Column("expectations", sa.Text(), nullable=False, server_default=""),
        sa.Column("boundaries", sa.Text(), nullable=False, server_default=""),
        sa.Column("emotional_state", sa.Text(), nullable=True),
        sa.Column("current_topic", sa.Text(), nullable=True),
        sa.Column("open_threads_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("goals_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("recent_event_ids_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("narrative_changes_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("last_history_id", sa.Text(), _fk("character_state_history.id", "SET NULL"), nullable=True),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.CheckConstraint(
            "familiarity BETWEEN 0 AND 100 AND trust BETWEEN 0 AND 100 AND confidence BETWEEN 0 AND 100 "
            "AND tension BETWEEN 0 AND 100",
            name="ck_relationship_states_dimensions",
        ),
        sa.CheckConstraint(
            "json_valid(open_threads_json) AND json_valid(goals_json) AND json_valid(recent_event_ids_json) "
            "AND json_valid(narrative_changes_json)",
            name="ck_relationship_states_json",
        ),
    )


def _index_episodes(columns: list[str]) -> None:
    op.drop_index("uq_episodic_memories_fingerprint", table_name="episodic_memories")
    op.create_index(
        "uq_episodic_memories_fingerprint",
        "episodic_memories",
        columns,
        unique=True,
        sqlite_where=sa.text("status = 'active'"),
    )


def upgrade() -> None:
    op.create_table(
        "conversation_members",
        sa.Column("conversation_id", sa.Text(), _fk("conversations.id", "CASCADE"), primary_key=True),
        sa.Column("character_id", sa.Text(), _fk("characters.id"), primary_key=True),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("last_extracted_seq", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("conversation_id", "position", name="uq_conversation_members_position"),
        sa.CheckConstraint("position BETWEEN 0 AND 2", name="ck_conversation_members_position"),
        sa.CheckConstraint("last_extracted_seq >= 0", name="ck_conversation_members_cursor"),
    )
    op.create_index("ix_conversation_members_character", "conversation_members", ["character_id"])
    op.execute(
        "INSERT INTO conversation_members (conversation_id, character_id, position, last_extracted_seq) "
        "SELECT id, character_id, 0, last_extracted_seq FROM conversations"
    )
    op.execute(
        "CREATE TRIGGER conversations_first_member AFTER INSERT ON conversations "
        "BEGIN INSERT INTO conversation_members (conversation_id, character_id, position) "
        "VALUES (new.id, new.character_id, 0); END"
    )
    op.execute("ALTER TABLE conversations DROP COLUMN last_extracted_seq")

    op.execute("ALTER TABLE messages ADD COLUMN character_id TEXT REFERENCES characters (id) ON DELETE RESTRICT")
    op.execute(f"UPDATE messages SET character_id = {_OF_THE_CHAT.format(table='messages')} WHERE author = 'character'")
    op.execute(
        "ALTER TABLE memory_extraction_runs ADD COLUMN character_id TEXT REFERENCES characters (id) ON DELETE RESTRICT"
    )
    op.execute(
        f"UPDATE memory_extraction_runs SET character_id = {_OF_THE_CHAT.format(table='memory_extraction_runs')}"
    )

    _create_states("relationship_states_new", by_member=True)
    op.execute(
        f"INSERT INTO relationship_states_new (conversation_id, character_id, {_STATE_COLUMNS}) "
        f"SELECT conversation_id, {_OF_THE_CHAT.format(table='relationship_states')}, {_STATE_COLUMNS} "
        "FROM relationship_states"
    )
    op.drop_table("relationship_states")
    op.rename_table("relationship_states_new", "relationship_states")
    _index_episodes(["conversation_id", "character_id", "fingerprint"])


def downgrade() -> None:
    groups = op.get_bind().exec_driver_sql("SELECT count(*) FROM conversation_members WHERE position > 0").scalar_one()
    if groups:
        raise RuntimeError(
            "delete the group chats first: the revision before this one keeps one character for each chat"
        )
    _index_episodes(["conversation_id", "fingerprint"])
    _create_states("relationship_states_old", by_member=False)
    op.execute(
        f"INSERT INTO relationship_states_old (conversation_id, {_STATE_COLUMNS}) "
        f"SELECT conversation_id, {_STATE_COLUMNS} FROM relationship_states"
    )
    op.drop_table("relationship_states")
    op.rename_table("relationship_states_old", "relationship_states")
    op.execute("ALTER TABLE memory_extraction_runs DROP COLUMN character_id")
    op.execute("ALTER TABLE messages DROP COLUMN character_id")
    op.execute("ALTER TABLE conversations ADD COLUMN last_extracted_seq INTEGER NOT NULL DEFAULT 0")
    op.execute(
        "UPDATE conversations SET last_extracted_seq = "
        "(SELECT m.last_extracted_seq FROM conversation_members AS m WHERE m.conversation_id = conversations.id)"
    )
    op.execute("DROP TRIGGER conversations_first_member")
    op.drop_index("ix_conversation_members_character", table_name="conversation_members")
    op.drop_table("conversation_members")
