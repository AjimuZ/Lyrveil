"""The job in which the text model writes a world or a scenario from a description (ADR 0118, P31.7).

Revision ID: 0034
Revises: 0033

The kind CHECK of `generation_jobs` gets `story_draft`, edited in place with the procedure of revision 0019 for the
reason it gives: SQLite cannot alter a CHECK, and rebuilding the table would null the references of the tables that
point at it. No row changes.

The downgrade deletes the jobs of the kind, since the older code cannot read them. They hold only proposals that nobody
saved.
"""

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"

_WITHOUT_STORIES = "'voice_transcription', 'voice_synthesis')"
_WITH_STORIES = "'voice_transcription', 'voice_synthesis', 'story_draft')"


def _replace_in_schema(old: str, new: str) -> None:
    """Replaces `old` with `new` in the stored CREATE TABLE text of `generation_jobs`, which must hold `old` once."""
    connection = op.get_bind()
    schema = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'generation_jobs'"
    ).scalar_one()
    if schema.count(old) != 1:
        raise RuntimeError("the generation_jobs schema does not have the expected kind list")
    version = int(connection.exec_driver_sql("PRAGMA schema_version").scalar_one())
    connection.exec_driver_sql("PRAGMA writable_schema = ON")
    connection.execute(
        sa.text("UPDATE sqlite_master SET sql = :sql WHERE type = 'table' AND name = 'generation_jobs'"),
        {"sql": schema.replace(old, new)},
    )
    connection.exec_driver_sql(f"PRAGMA schema_version = {version + 1}")
    connection.exec_driver_sql("PRAGMA writable_schema = OFF")


def upgrade() -> None:
    _replace_in_schema(_WITHOUT_STORIES, _WITH_STORIES)


def downgrade() -> None:
    op.execute("DELETE FROM generation_jobs WHERE kind = 'story_draft'")
    _replace_in_schema(_WITH_STORIES, _WITHOUT_STORIES)
