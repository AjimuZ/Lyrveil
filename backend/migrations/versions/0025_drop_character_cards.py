"""The end of the Character Cards: `card_imports`, `character_sources` and the `card_conversion` job kind go (ADR 0073).

Revision ID: 0025
Revises: 0024

The import of Character Cards, their conversion job and their export are removed. The queued and finished
`card_conversion` jobs are deleted, because the job queue reads every row's kind into JobKind, which no longer has it:
one such row would stop the start (JobQueue.recover_interrupted) and `GET /jobs/{id}`. `card_imports` goes first, so
no row points at those jobs any more; the other tables that reference a job set their pointer to NULL. Then
`character_sources`, the original cards of imported characters, goes too: the characters themselves stay as they
are, and their `character_book` became their own lore book in revision 0023. The kind CHECK of `generation_jobs` gets
back the list it had before revision 0019, edited in place with the same procedure for the reason that revision gives:
SQLite cannot alter a CHECK, and rebuilding the table would null the references of the tables that point at it.

The staged avatars of unsaved imports are files, not rows: the backend removes their folder at start
(MediaStore.remove_legacy_import_staging).

The downgrade cannot bring the data back: it recreates both tables empty, as revision 0018 created them, and the kind
list of revision 0019.
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"

_WITH_CONVERSION = "'maintenance', 'card_conversion')"
_WITHOUT_CONVERSION = "'maintenance')"

# The values of revision 0018, which the downgrade's tables check.
STATUSES = ("ready", "converting", "saved", "discarded")
FORMATS = ("chara_card_v1", "chara_card_v2", "chara_card_v3")
CONTAINERS = ("json", "png")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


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
    op.drop_index("ix_card_imports_expires", table_name="card_imports")
    op.drop_table("card_imports")
    op.execute("DELETE FROM generation_jobs WHERE kind = 'card_conversion'")
    op.drop_index("ix_character_sources_character", table_name="character_sources")
    op.drop_table("character_sources")
    _replace_in_schema(_WITH_CONVERSION, _WITHOUT_CONVERSION)


def downgrade() -> None:
    _replace_in_schema(_WITHOUT_CONVERSION, _WITH_CONVERSION)
    op.create_table(
        "card_imports",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("container", sa.Text(), nullable=False),
        sa.Column("source_json", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.Text(), nullable=False),
        sa.Column("direct_draft_json", sa.Text(), nullable=True),
        sa.Column("report_json", sa.Text(), nullable=True),
        sa.Column("conversion_job_id", sa.Text(), sa.ForeignKey("generation_jobs.id", ondelete="SET NULL")),
        sa.Column("avatar_staging_path", sa.Text(), nullable=True),
        sa.Column("character_id", sa.Text(), sa.ForeignKey("characters.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.Text(), nullable=False),
        sa.CheckConstraint(_one_of("status", STATUSES), name="ck_card_imports_status"),
        sa.CheckConstraint(_one_of("format", FORMATS), name="ck_card_imports_format"),
        sa.CheckConstraint(_one_of("container", CONTAINERS), name="ck_card_imports_container"),
        sa.CheckConstraint("json_valid(source_json)", name="ck_card_imports_source_json"),
        sa.CheckConstraint(
            "direct_draft_json IS NULL OR json_valid(direct_draft_json)", name="ck_card_imports_direct_draft_json"
        ),
        sa.CheckConstraint("report_json IS NULL OR json_valid(report_json)", name="ck_card_imports_report_json"),
    )
    op.create_index("ix_card_imports_expires", "card_imports", ["expires_at"])
    op.create_table(
        "character_sources",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("character_id", sa.Text(), sa.ForeignKey("characters.id", ondelete="CASCADE"), nullable=False),
        sa.Column("format", sa.Text(), nullable=False),
        sa.Column("container", sa.Text(), nullable=False),
        sa.Column("source_json", sa.Text(), nullable=False),
        sa.Column("source_sha256", sa.Text(), nullable=False),
        sa.Column("imported_at", sa.Text(), nullable=False),
        sa.CheckConstraint(_one_of("format", FORMATS), name="ck_character_sources_format"),
        sa.CheckConstraint(_one_of("container", CONTAINERS), name="ck_character_sources_container"),
        sa.CheckConstraint("json_valid(source_json)", name="ck_character_sources_source_json"),
    )
    op.create_index("ix_character_sources_character", "character_sources", ["character_id"])
