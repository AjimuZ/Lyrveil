"""Voice messages: the sound of a message, the voice of a character and the two job kinds of speech (ADR 0094, P24.4).

Revision ID: 0031
Revises: 0030

`voice_clips` holds one row for each sound: a note that the user recorded, or a character's message spoken by the
speech model. A message stays a text message, whose text is the transcript or the reply as written, so neither
`messages` nor its full-text triggers change. A recorded clip belongs to the message, whatever version of its
transcript is shown, and a spoken one to the version it speaks. The keys are RESTRICT like those of the messages, so a
purge must delete the clips first; only `job_id` is SET NULL.

`character_voices` holds the voice of a character, chosen by the rules or by the user. It is append-only like
`character_versions`: the current voice is the row with the highest `version_no`, and a trigger refuses every update.
`conversations.voice_replies` lets one chat differ from the `voice.replies` setting; `default` follows it. The table and
the column are written from P24.6 on.

The kind CHECK of `generation_jobs` gets `voice_transcription` and `voice_synthesis`, edited in place with the procedure
of revision 0019 for the reason it gives: SQLite cannot alter a CHECK, and rebuilding the table would null the
references of the tables that point at it.

The downgrade deletes the jobs of the two kinds, since the older code cannot read them, marks the notes that still
waited for their transcript as failed, and drops the rest. The files below `media/voice/` stay: a later upgrade starts
with an empty table, and the backend then removes them at its next start.
"""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"

_WITHOUT_VOICE = "'maintenance')"
_WITH_VOICE = "'maintenance', 'voice_transcription', 'voice_synthesis')"

SOURCES = ("recorded", "synthesized")
STATUSES = ("queued", "ready", "failed")


def _one_of(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(value) for value in values)})"


def _fk(target: str, ondelete: str = "RESTRICT") -> sa.ForeignKey:
    return sa.ForeignKey(target, ondelete=ondelete)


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
    _replace_in_schema(_WITHOUT_VOICE, _WITH_VOICE)
    op.create_table(
        "voice_clips",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("job_id", sa.Text(), _fk("generation_jobs.id", "SET NULL"), nullable=True),
        sa.Column("message_id", sa.Text(), _fk("messages.id"), nullable=False),
        sa.Column("variant_id", sa.Text(), _fk("message_variants.id"), nullable=False),
        sa.Column("conversation_id", sa.Text(), _fk("conversations.id"), nullable=False),
        sa.Column("character_id", sa.Text(), _fk("characters.id"), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=True),
        sa.Column("byte_size", sa.Integer(), nullable=True),
        sa.Column("sha256", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("waveform_json", sa.Text(), nullable=True),
        sa.Column("truncated", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.Text(), nullable=True),
        # What only a spoken clip has: the words said, and the voice that said them.
        sa.Column("spoken_text", sa.Text(), nullable=True),
        sa.Column("language", sa.Text(), nullable=True),
        sa.Column("voice", sa.Text(), nullable=True),
        sa.Column("engine", sa.Text(), nullable=True),
        sa.Column("model_sha256", sa.Text(), nullable=True),
        sa.Column("params_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.Column("deleted_at", sa.Text(), nullable=True),
        sa.CheckConstraint(_one_of("source", SOURCES), name="ck_voice_clips_source"),
        sa.CheckConstraint(_one_of("status", STATUSES), name="ck_voice_clips_status"),
        # A recording is saved before anything reads it, and a clip is ready only with its sound.
        sa.CheckConstraint(
            "file_path IS NOT NULL OR (source = 'synthesized' AND status <> 'ready')", name="ck_voice_clips_file"
        ),
        sa.CheckConstraint("truncated IN (0, 1)", name="ck_voice_clips_truncated"),
        sa.CheckConstraint("waveform_json IS NULL OR json_valid(waveform_json)", name="ck_voice_clips_waveform_json"),
        sa.CheckConstraint("params_json IS NULL OR json_valid(params_json)", name="ck_voice_clips_params_json"),
    )
    op.create_index(
        "ux_voice_clips_recorded",
        "voice_clips",
        ["message_id"],
        unique=True,
        sqlite_where=sa.text("source = 'recorded'"),
    )
    op.create_index(
        "ux_voice_clips_synthesized",
        "voice_clips",
        ["variant_id"],
        unique=True,
        sqlite_where=sa.text("source = 'synthesized' AND deleted_at IS NULL"),
    )
    op.create_index("ix_voice_clips_message", "voice_clips", ["message_id"])
    op.create_index("ix_voice_clips_conversation", "voice_clips", ["conversation_id"])
    op.create_index("ix_voice_clips_character", "voice_clips", ["character_id"])
    op.create_table(
        "character_voices",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("character_id", sa.Text(), _fk("characters.id"), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("voice", sa.Text(), nullable=False),
        sa.Column("engine", sa.Text(), nullable=False),
        sa.Column("model_sha256", sa.Text(), nullable=False),
        sa.Column("speed", sa.Float(), nullable=False),
        sa.Column("steps", sa.Integer(), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("chosen_by", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.UniqueConstraint("character_id", "version_no", name="uq_character_voices_version"),
        sa.CheckConstraint("version_no >= 1", name="ck_character_voices_version_no"),
        sa.CheckConstraint("speed > 0 AND steps > 0 AND seed >= 0", name="ck_character_voices_params"),
        sa.CheckConstraint(_one_of("chosen_by", ("rules", "user")), name="ck_character_voices_chosen_by"),
    )
    op.execute(
        "CREATE TRIGGER character_voices_no_update BEFORE UPDATE ON character_voices "
        "BEGIN SELECT RAISE(ABORT, 'character_voices is append-only'); END"
    )
    op.execute(
        "ALTER TABLE conversations ADD COLUMN voice_replies TEXT NOT NULL DEFAULT 'default' "
        "CONSTRAINT ck_conversations_voice_replies "
        "CHECK (voice_replies IN ('default', 'never', 'mirror', 'sometimes'))"
    )


def downgrade() -> None:
    op.execute("ALTER TABLE conversations DROP COLUMN voice_replies")
    op.execute("DROP TRIGGER character_voices_no_update")
    op.drop_table("character_voices")
    op.execute("DELETE FROM generation_jobs WHERE kind IN ('voice_transcription', 'voice_synthesis')")
    waiting = "SELECT message_id FROM voice_clips WHERE source = 'recorded' AND status = 'queued'"
    op.execute(
        f"UPDATE message_variants SET status = 'failed' WHERE status = 'streaming' AND message_id IN ({waiting})"
    )
    op.execute(f"UPDATE messages SET status = 'failed' WHERE status = 'queued' AND id IN ({waiting})")
    for index in (
        "ix_voice_clips_character",
        "ix_voice_clips_conversation",
        "ix_voice_clips_message",
        "ux_voice_clips_synthesized",
        "ux_voice_clips_recorded",
    ):
        op.drop_index(index, table_name="voice_clips")
    op.drop_table("voice_clips")
    _replace_in_schema(_WITH_VOICE, _WITHOUT_VOICE)
