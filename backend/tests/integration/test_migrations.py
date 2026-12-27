"""Checks that `alembic upgrade head` builds the schema on an empty database, and that the code can do the same. The
revision of the group chats is T-GRP-01, that of the larger ones T-GRP-20, that of the story drafts T-LOR-14."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, text

from lyrveil.persistence import conversations
from lyrveil.persistence.migrations import (
    PROJECT_ROOT,
    head_revision,
    known_revisions,
    migration_state,
    upgrade_to_head,
)

BASELINE = "0001"
JOBS = "0002"
CONVERSATIONS = "0003"
MESSAGES = "0004"
SEARCH = "0005"
CARD = "0006"
VERSIONS = "0007"
ASSETS = "0008"
SCENARIOS = "0009"
MEMORY = "0010"
SUMMARIES = "0011"
ASSEMBLIES = "0012"
IMAGES = "0013"
PROPOSALS = "0014"
LIFECYCLE = "0015"
SCHEDULING = "0016"
NOTIFICATIONS = "0017"
CARD_IMPORTS = "0018"
CARD_CONVERSION = "0019"
PERSONAS = "0020"
LORE = "0021"
LORE_REFS = "0022"
CHARACTER_BOOKS = "0023"
DEFINITIVE_DELETION = "0024"
CARDS_DROPPED = "0025"
RENDER_STYLE = "0030"
VOICE = "0031"
GROUPS = "0032"
LARGER_GROUPS = "0033"
HEAD = "0034"
CONVERSATION_TABLES = {"alembic_version", "application_settings", "generation_jobs", "characters", "conversations"}
MESSAGE_TABLES = {*CONVERSATION_TABLES, "messages", "message_variants"}


def fts_tables(*names: str) -> set[str]:
    """Returns the virtual tables `names` with the shadow tables SQLite stores an FTS5 table in."""
    return {f"{name}{suffix}" for name in names for suffix in ("", "_data", "_idx", "_content", "_docsize", "_config")}


SEARCH_TABLES = fts_tables("message_fts", "conversation_fts")
CARD_TABLES = {"character_traits", "character_visual_profiles"}
CARD_TABLES_WITH_VERSIONS = {*CARD_TABLES, "character_versions"}
TABLES_WITH_ASSETS = {*MESSAGE_TABLES, *SEARCH_TABLES, *CARD_TABLES_WITH_VERSIONS, "character_assets"}
TABLES_WITH_SCENARIOS = {*TABLES_WITH_ASSETS, "scenarios"}
MEMORY_TABLES = {
    "memories",
    "memory_revisions",
    "memory_sources",
    "memory_tombstones",
    "memory_extraction_runs",
    "episodic_memories",
    "episodic_sources",
    "episode_links",
    "character_state_history",
    "relationship_states",
    *fts_tables("memory_fts", "episode_fts"),
}
TABLES_WITH_MEMORY = {*TABLES_WITH_SCENARIOS, *MEMORY_TABLES}
TABLES_WITH_SUMMARIES = {*TABLES_WITH_MEMORY, "conversation_summaries"}
TABLES_WITH_ASSEMBLIES = {*TABLES_WITH_SUMMARIES, "prompt_assemblies"}
TABLES_WITH_IMAGES = {*TABLES_WITH_ASSEMBLIES, "generated_images"}
TABLES_WITH_PROPOSALS = {*TABLES_WITH_IMAGES, "image_proposals"}
TABLES_WITH_LIFECYCLE = {*TABLES_WITH_PROPOSALS, "model_lifecycle_events"}
TABLES_WITH_SCHEDULING = {*TABLES_WITH_LIFECYCLE, "scheduled_events"}
TABLES_WITH_NOTIFICATIONS = {*TABLES_WITH_SCHEDULING, "notifications"}
TABLES_WITH_CARD_IMPORTS = {*TABLES_WITH_NOTIFICATIONS, "card_imports", "character_sources"}
TABLES_WITH_PERSONAS = {*TABLES_WITH_CARD_IMPORTS, "user_personas"}
TABLES_WITH_LORE = {*TABLES_WITH_PERSONAS, "lore_books", "lore_entries", "lore_links"}
# Revision 0025 drops the two tables of the Character Cards (ADR 0073).
TABLES_WITHOUT_VOICE = TABLES_WITH_LORE - {"card_imports", "character_sources"}
TABLES_WITH_VOICE = {*TABLES_WITHOUT_VOICE, "voice_clips", "character_voices"}
TABLES = {*TABLES_WITH_VOICE, "conversation_members"}


def alembic(database_path: Path, *command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    """Runs the Alembic command line against `database_path`, from a folder that holds no Alembic files."""
    arguments = ["-c", str(PROJECT_ROOT / "alembic.ini"), "-x", f"database={database_path}", *command]
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        capture_output=True,
        text=True,
        check=False,
        cwd=cwd,
    )


def user_tables(database_path: Path) -> set[str]:
    with sqlite3.connect(database_path) as connection:
        rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {name for (name,) in rows}


def test_the_revisions_follow_one_another() -> None:
    assert head_revision() == HEAD
    assert known_revisions() == {
        BASELINE,
        JOBS,
        CONVERSATIONS,
        MESSAGES,
        SEARCH,
        CARD,
        VERSIONS,
        ASSETS,
        SCENARIOS,
        MEMORY,
        SUMMARIES,
        ASSEMBLIES,
        IMAGES,
        PROPOSALS,
        LIFECYCLE,
        SCHEDULING,
        NOTIFICATIONS,
        CARD_IMPORTS,
        CARD_CONVERSION,
        PERSONAS,
        LORE,
        LORE_REFS,
        CHARACTER_BOOKS,
        DEFINITIVE_DELETION,
        CARDS_DROPPED,
        RENDER_STYLE,
        VOICE,
        GROUPS,
        LARGER_GROUPS,
        HEAD,
    }


def test_upgrade_head_creates_the_schema_on_an_empty_database(database_path: Path, tmp_path: Path) -> None:
    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert user_tables(database_path) == TABLES
    with sqlite3.connect(database_path) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [(HEAD,)]
        assert connection.execute("PRAGMA journal_mode").fetchone() == ("wal",)
        assert [row[1] for row in connection.execute("PRAGMA table_info(application_settings)")] == [
            "key",
            "value_json",
            "updated_at",
        ]


def test_the_baseline_refuses_a_setting_that_is_not_json(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    with sqlite3.connect(database_path) as connection:
        connection.execute("INSERT INTO application_settings VALUES ('a', '{\"x\": 1}', '2026-11-06T10:00:00.000Z')")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute("INSERT INTO application_settings VALUES ('b', 'not json', '2026-11-06T10:00:00.000Z')")


def test_upgrading_twice_changes_nothing_and_downgrading_removes_the_tables(
    database_path: Path, tmp_path: Path
) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES
    with sqlite3.connect(database_path) as connection:
        assert "lore_refs_json" in [row[1] for row in connection.execute("PRAGMA table_info(prompt_assemblies)")]
    assert alembic(database_path, "downgrade", VOICE, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_VOICE
    assert alembic(database_path, "downgrade", RENDER_STYLE, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITHOUT_VOICE
    assert alembic(database_path, "downgrade", DEFINITIVE_DELETION, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_LORE
    assert alembic(database_path, "downgrade", LORE, cwd=tmp_path).returncode == 0
    with sqlite3.connect(database_path) as connection:
        assert "lore_refs_json" not in [row[1] for row in connection.execute("PRAGMA table_info(prompt_assemblies)")]
    assert alembic(database_path, "downgrade", PERSONAS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_PERSONAS
    assert alembic(database_path, "downgrade", CARD_CONVERSION, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_CARD_IMPORTS
    assert alembic(database_path, "downgrade", NOTIFICATIONS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_NOTIFICATIONS
    assert alembic(database_path, "downgrade", SCHEDULING, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_SCHEDULING
    assert alembic(database_path, "downgrade", PROPOSALS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_PROPOSALS
    assert alembic(database_path, "downgrade", ASSEMBLIES, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_ASSEMBLIES
    assert alembic(database_path, "downgrade", SUMMARIES, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_SUMMARIES
    assert alembic(database_path, "downgrade", MEMORY, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_MEMORY
    assert alembic(database_path, "downgrade", SCENARIOS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_SCENARIOS
    assert alembic(database_path, "downgrade", ASSETS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_ASSETS
    assert alembic(database_path, "downgrade", VERSIONS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == {*MESSAGE_TABLES, *SEARCH_TABLES, *CARD_TABLES_WITH_VERSIONS}
    assert alembic(database_path, "downgrade", CARD, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == {*MESSAGE_TABLES, *SEARCH_TABLES, *CARD_TABLES}
    assert alembic(database_path, "downgrade", SEARCH, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == {*MESSAGE_TABLES, *SEARCH_TABLES}
    assert alembic(database_path, "downgrade", MESSAGES, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == MESSAGE_TABLES
    assert alembic(database_path, "downgrade", CONVERSATIONS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == CONVERSATION_TABLES
    assert alembic(database_path, "downgrade", JOBS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == {"alembic_version", "application_settings", "generation_jobs"}
    assert alembic(database_path, "downgrade", BASELINE, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == {"alembic_version", "application_settings"}
    assert alembic(database_path, "downgrade", "base", cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == {"alembic_version"}


def test_existing_characters_get_their_first_version_and_versions_are_append_only(
    database_path: Path, tmp_path: Path
) -> None:
    assert alembic(database_path, "upgrade", CARD, cwd=tmp_path).returncode == 0
    now = "2026-11-07T10:00:00.000Z"
    with sqlite3.connect(database_path) as connection:
        connection.execute(
            "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES ('c', 'Alba', 30, ?, ?)",
            (now, now),
        )
        connection.execute(
            "INSERT INTO character_visual_profiles (character_id, hair, updated_at) VALUES ('c', 'Rossi', ?)", (now,)
        )
        connection.execute(
            "INSERT INTO character_traits (id, character_id, category, description, sort_order, locked, "
            "created_at, updated_at) VALUES ('t2', 'c', 'fear', 'Il buio', 1, 0, ?, ?), "
            "('t1', 'c', 'main_trait', 'Ironica', 0, 1, ?, ?)",
            (now, now, now, now),
        )
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    with sqlite3.connect(database_path) as connection:
        row = connection.execute("SELECT version_no, actor, snapshot_json FROM character_versions").fetchall()
        assert [(number, actor) for number, actor, _ in row] == [(1, "user")]
        snapshot = json.loads(row[0][2])
        assert snapshot["identity"]["first_name"] == "Alba"
        assert snapshot["traits"] == [
            {"category": "main_trait", "description": "Ironica", "locked": True},
            {"category": "fear", "description": "Il buio", "locked": False},
        ]
        assert snapshot["visual"]["hair"] == "Rossi"
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("UPDATE character_versions SET change_summary = 'x'")


def test_the_job_table_refuses_unknown_values_and_duplicate_idempotency_keys(
    database_path: Path, tmp_path: Path
) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    columns = "id, kind, status, stage, required_mode, priority, payload_json, attempt, max_attempts, created_at"
    insert = f"INSERT INTO generation_jobs ({columns}, idempotency_key) VALUES (?, ?, ?, 'run', ?, 10, ?, 0, 2, ?, ?)"
    now = "2026-11-07T10:00:00.000Z"
    with sqlite3.connect(database_path) as connection:
        connection.execute(insert, ("a", "chat_reply", "queued", "llm", "{}", now, "k"))
        connection.execute(insert, ("b", "chat_reply", "queued", "llm", "{}", now, None))
        connection.execute(insert, ("c", "chat_reply", "queued", "llm", "{}", now, None))
        for row in (
            ("d", "dance", "queued", "llm", "{}", now, None),
            ("e", "chat_reply", "paused", "llm", "{}", now, None),
            ("f", "chat_reply", "queued", "gpu", "{}", now, None),
            ("g", "chat_reply", "queued", "llm", "not json", now, None),
        ):
            with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
                connection.execute(insert, row)
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(insert, ("h", "chat_reply", "queued", "llm", "{}", now, "k"))


def test_the_card_conversion_kind_is_accepted_and_a_downgrade_drops_its_jobs_without_touching_other_references(
    database_path: Path, tmp_path: Path
) -> None:
    """Revision 0019 edits the CHECK list in place. Its downgrade deletes the new kind's jobs: an import that pointed at
    one loses only that pointer, and the rows that reference other jobs keep theirs."""
    assert alembic(database_path, "upgrade", CARD_CONVERSION, cwd=tmp_path).returncode == 0
    columns = "id, kind, status, stage, required_mode, priority, payload_json, attempt, max_attempts, created_at"
    insert = f"INSERT INTO generation_jobs ({columns}) VALUES (?, ?, 'queued', 'run', 'llm', 20, '{{}}', 0, 2, ?)"
    insert_import = (
        "INSERT INTO card_imports (id, status, format, container, source_json, source_sha256, conversion_job_id, "
        "created_at, expires_at) VALUES (?, 'ready', 'chara_card_v2', 'json', '{}', 'h', ?, ?, ?)"
    )
    connection = open_database(database_path)
    try:
        connection.execute(insert, ("job-conversion", "card_conversion", NOW))
        connection.execute(insert, ("job-reply", "chat_reply", NOW))
        connection.execute(insert_import, ("import-a", "job-conversion", NOW, NOW))
        connection.execute(insert_import, ("import-b", "job-reply", NOW, NOW))
    finally:
        connection.close()

    assert alembic(database_path, "downgrade", CARD_IMPORTS, cwd=tmp_path).returncode == 0

    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT id FROM generation_jobs ORDER BY id").fetchall() == [("job-reply",)]
        assert connection.execute("SELECT id, conversion_job_id FROM card_imports ORDER BY id").fetchall() == [
            ("import-a", None),
            ("import-b", "job-reply"),
        ]
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(insert, ("job-again", "card_conversion", NOW))
    finally:
        connection.close()
    assert alembic(database_path, "upgrade", CARD_CONVERSION, cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        connection.execute(insert, ("job-again", "card_conversion", NOW))
    finally:
        connection.close()


def test_the_code_migrates_an_engine_and_reports_the_state(engine: Engine, database_path: Path) -> None:
    before = migration_state(engine)
    assert (before.current, before.head, before.up_to_date) == (None, HEAD, False)
    after = upgrade_to_head(engine)
    assert (after.current, after.head, after.up_to_date) == (HEAD, HEAD, True)
    assert upgrade_to_head(engine) == after
    assert user_tables(database_path) == TABLES


NOW = "2026-11-07T10:00:00.000Z"


def open_database(database_path: Path) -> sqlite3.Connection:
    """Opens the database the way the service does for foreign keys, so RESTRICT and CASCADE really apply."""
    connection = sqlite3.connect(database_path, isolation_level=None)
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def seed_chat(connection: sqlite3.Connection) -> None:
    """Inserts a character with one conversation, one message and its variant, with the ids c, v, m and a."""
    connection.execute(
        "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES ('c', 'Alba', 30, ?, ?)",
        (NOW, NOW),
    )
    connection.execute(
        "INSERT INTO conversations (id, character_id, title, created_at, updated_at) VALUES ('v', 'c', 'Faro', ?, ?)",
        (NOW, NOW),
    )
    connection.execute(
        "INSERT INTO messages (id, conversation_id, seq, author, status, content, created_at) "
        "VALUES ('m', 'v', 1, 'user', 'complete', 'Lavoro allo Studio Rossi', ?)",
        (NOW,),
    )
    connection.execute(
        "INSERT INTO message_variants (id, message_id, variant_no, content, content_hash, source, status, created_at) "
        "VALUES ('a', 'm', 1, 'Lavoro allo Studio Rossi', 'h', 'user', 'complete', ?)",
        (NOW,),
    )


def insert_memory(connection: sqlite3.Connection, memory_id: str, **overrides: object) -> None:
    """Inserts a valid conversation memory of character c, changing the columns named in `overrides`."""
    row: dict[str, object] = {
        "id": memory_id,
        "character_id": "c",
        "scope": "conversation",
        "conversation_id": "v",
        "kind": "user_fact",
        "content": "Lavora allo Studio Rossi.",
        "provenance": "stated",
        "importance": 3,
        "confidence": 0.95,
        "fingerprint": f"fp-{memory_id}",
        "language": "it",
        "created_at": NOW,
        "updated_at": NOW,
        **overrides,
    }
    columns = ", ".join(row)
    marks = ", ".join("?" for _ in row)
    connection.execute(f"INSERT INTO memories ({columns}) VALUES ({marks})", tuple(row.values()))


def test_the_memory_tables_are_added_to_a_database_at_the_p03_schema(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", SCENARIOS, cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES_WITH_SCENARIOS
    with open_database(database_path) as connection:
        seed_chat(connection)
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES
    with open_database(database_path) as connection:
        assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [(HEAD,)]
        assert connection.execute("SELECT first_name FROM characters").fetchall() == [("Alba",)]
        assert connection.execute("SELECT content FROM messages").fetchall() == [("Lavoro allo Studio Rossi",)]
        # The triggers of revision 0005 survive: the message is still indexed.
        assert connection.execute(
            "SELECT message_id FROM message_fts WHERE message_fts MATCH '\"studio\"'"
        ).fetchall() == [("m",)]
        for table in ("memories", "episodic_memories", "relationship_states", "memory_fts", "episode_fts"):
            assert connection.execute(f"SELECT count(*) FROM {table}").fetchone() == (0,)


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"scope": "shared"}, id="shared memory with a conversation"),
        pytest.param({"scope": "conversation", "conversation_id": None}, id="conversation memory without one"),
        pytest.param({"scope": "global"}, id="unknown scope"),
        pytest.param({"kind": "rumor"}, id="unknown kind"),
        pytest.param({"status": "deleted"}, id="unknown status"),
        pytest.param({"provenance": "guessed"}, id="unknown provenance"),
        pytest.param({"content": "x" * 281}, id="content over 280"),
        pytest.param({"content": ""}, id="empty content"),
        pytest.param({"importance": 6}, id="importance over 5"),
        pytest.param({"confidence": 1.2}, id="confidence over 1"),
        pytest.param({"provenance": "inferred", "confidence": 0.7}, id="inference over 0.6"),
        pytest.param({"provenance": "user_confirmed", "confidence": 0.95}, id="confirmation below 1"),
        pytest.param({"durability": "temporary"}, id="temporary without expiry"),
        pytest.param({"locked": 2}, id="locked is not a boolean"),
        pytest.param({"language": ""}, id="empty language"),
    ],
)
def test_a_memory_that_breaks_a_documented_rule_is_refused(
    database_path: Path, tmp_path: Path, overrides: dict[str, object]
) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    with open_database(database_path) as connection:
        seed_chat(connection)
        insert_memory(connection, "ok")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            insert_memory(connection, "bad", **overrides)


def test_memories_have_unique_fingerprints_per_owner_while_in_use(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    with open_database(database_path) as connection:
        seed_chat(connection)
        insert_memory(connection, "first", fingerprint="same")
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            insert_memory(connection, "twin", fingerprint="same", status="uncertain")
        # A superseded memory leaves the fingerprint free, and the shared scope is a separate owner.
        insert_memory(connection, "old", fingerprint="same", status="superseded")
        insert_memory(connection, "shared", fingerprint="same", scope="shared", conversation_id=None)
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            insert_memory(connection, "shared-twin", fingerprint="same", scope="shared", conversation_id=None)
        # A temporary memory with an expiry and an inference at the cap are valid.
        insert_memory(connection, "t", durability="temporary", expires_at=NOW)
        insert_memory(connection, "i", provenance="inferred", confidence=0.6)


def test_revisions_and_sources_follow_their_memory_and_protect_the_messages(
    database_path: Path, tmp_path: Path
) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    with open_database(database_path) as connection:
        seed_chat(connection)
        insert_memory(connection, "mem")
        connection.execute(
            "INSERT INTO memory_revisions (id, memory_id, version, snapshot_json, actor, reason, created_at) "
            "VALUES ('r1', 'mem', 1, '{}', 'user', 'edit', ?)",
            (NOW,),
        )
        connection.execute("INSERT INTO memory_sources VALUES ('mem', 'm', 'a', 'h')")
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("UPDATE memory_revisions SET reason = 'other'")
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(
                "INSERT INTO memory_revisions (id, memory_id, version, snapshot_json, actor, reason, created_at) "
                "VALUES ('r2', 'mem', 1, '{}', 'user', 'edit', ?)",
                (NOW,),
            )
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(
                "INSERT INTO memory_revisions (id, memory_id, version, snapshot_json, actor, reason, created_at) "
                "VALUES ('r3', 'mem', 2, 'not json', 'user', 'edit', ?)",
                (NOW,),
            )
        # The source message cannot disappear under a memory; the memory takes its revisions and sources with it.
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute("DELETE FROM message_variants WHERE id = 'a'")
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute("DELETE FROM conversations WHERE id = 'v'")
        connection.execute("DELETE FROM memories WHERE id = 'mem'")
        assert connection.execute("SELECT count(*) FROM memory_revisions").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM memory_sources").fetchone() == (0,)


def test_state_events_need_sources_unless_the_user_corrected_them_and_runs_are_unique(
    database_path: Path, tmp_path: Path
) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    insert = (
        "INSERT INTO character_state_history (id, conversation_id, character_id, event_kind, reason, "
        "source_message_ids_json, created_at) VALUES (?, 'v', 'c', ?, 'motivo', ?, ?)"
    )
    run = (
        "INSERT INTO memory_extraction_runs (id, conversation_id, from_seq, to_seq, window_hash, prompt_version, "
        "schema_version, status, created_at) VALUES (?, 'v', 1, ?, 'w', 'p1', '1', ?, ?)"
    )
    with open_database(database_path) as connection:
        seed_chat(connection)
        connection.execute(insert, ("h1", "relationship_change", '["m"]', NOW))
        connection.execute(insert, ("h2", "user_correction", "[]", NOW))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(insert, ("h3", "relationship_change", "[]", NOW))
        connection.execute(run, ("run1", 1, "completed", NOW))
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(run, ("run2", 2, "completed", NOW))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(run.replace("'w'", "'w2'"), ("run3", 0, "completed", NOW))
        connection.execute(
            "INSERT INTO relationship_states (conversation_id, character_id, last_history_id, updated_at) "
            "VALUES ('v', 'c', 'h1', ?)",
            (NOW,),
        )
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute("UPDATE relationship_states SET trust = 101")


def test_the_memory_index_folds_accents_and_finds_stems(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    with open_database(database_path) as connection:
        connection.execute(
            "INSERT INTO memory_fts (memory_id, content_stem, subject_stem) "
            "VALUES ('a', 'citta lavor', 'user employer')"
        )
        connection.execute(
            "INSERT INTO episode_fts (episode_id, title_stem, description_stem) VALUES ('e', 'notte', 'faro citta')"
        )
        found = connection.execute("SELECT memory_id FROM memory_fts WHERE memory_fts MATCH '\"città\"'").fetchall()
        assert found == [("a",)]
        found = connection.execute("SELECT episode_id FROM episode_fts WHERE episode_fts MATCH '\"CITTÀ\"'").fetchall()
        assert found == [("e",)]


def seed_chat_with_memories(database_path: Path, settings: dict[str, object]) -> None:
    """Seeds a database at revision 0019 with the chat of `seed_chat`, a second conversation, one conversation memory,
    one shared memory and the settings in `settings` (key to decoded value), with `app.diagnostic_mode` beside them."""
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute(
            "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
            "VALUES ('w', 'c', 'Bosco', ?, ?)",
            (NOW, NOW),
        )
        insert_memory(connection, "own")
        insert_memory(connection, "shared", scope="shared", conversation_id=None, origin_conversation_id="v")
        for key, value in {**settings, "app.diagnostic_mode": True}.items():
            connection.execute("INSERT INTO application_settings VALUES (?, ?, ?)", (key, json.dumps(value), NOW))
    finally:
        connection.close()


@pytest.mark.parametrize(
    ("settings", "expected"),
    [
        pytest.param(
            {"user.display_name": "Nicolò", "user.grammatical_gender": "maschile"},
            ("Nicolò", "maschile"),
            id="with the two settings",
        ),
        pytest.param({}, ("Utente", "non_indicato"), id="without them"),
        pytest.param(
            {"user.display_name": "x" * 41, "user.grammatical_gender": "neutro"},
            ("Utente", "non_indicato"),
            id="with values outside their range",
        ),
    ],
)
def test_the_migration_creates_the_default_persona_from_the_settings_and_sets_it_everywhere(
    database_path: Path, tmp_path: Path, settings: dict[str, object], expected: tuple[str, str]
) -> None:
    """T-PSN-01: revision 0020 creates one default persona from the two settings, or from their defaults, sets it on
    every conversation and on the shared memories only, and removes the two keys while other settings stay."""
    assert alembic(database_path, "upgrade", CARD_CONVERSION, cwd=tmp_path).returncode == 0
    seed_chat_with_memories(database_path, settings)

    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr

    connection = open_database(database_path)
    try:
        personas = connection.execute(
            "SELECT id, name, grammatical_gender, age, appearance, about, is_default, status FROM user_personas"
        ).fetchall()
        assert [row[1:] for row in personas] == [(*expected, None, "", "", 1, "active")]
        persona_id = personas[0][0]
        assert connection.execute("SELECT id, persona_id, persona_note FROM conversations ORDER BY id").fetchall() == [
            ("v", persona_id, ""),
            ("w", persona_id, ""),
        ]
        assert connection.execute("SELECT id, persona_id FROM memories ORDER BY id").fetchall() == [
            ("own", None),
            ("shared", persona_id),
        ]
        assert connection.execute("SELECT key FROM application_settings").fetchall() == [("app.diagnostic_mode",)]
    finally:
        connection.close()


def test_a_downgrade_restores_the_two_settings_from_the_default_persona(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", CARD_CONVERSION, cwd=tmp_path).returncode == 0
    seed_chat_with_memories(database_path, {"user.display_name": "Nicolò", "user.grammatical_gender": "femminile"})
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0

    result = alembic(database_path, "downgrade", CARD_CONVERSION, cwd=tmp_path)
    assert result.returncode == 0, result.stderr

    connection = open_database(database_path)
    try:
        rows = connection.execute("SELECT key, value_json FROM application_settings ORDER BY key").fetchall()
        assert {key: json.loads(value) for key, value in rows} == {
            "app.diagnostic_mode": True,
            "user.display_name": "Nicolò",
            "user.grammatical_gender": "femminile",
        }
        assert "persona_id" not in {row[1] for row in connection.execute("PRAGMA table_info(conversations)")}
        assert "persona_id" not in {row[1] for row in connection.execute("PRAGMA table_info(memories)")}
    finally:
        connection.close()


PERSONA_INSERT = (
    "INSERT INTO user_personas (id, name, grammatical_gender, age, appearance, about, is_default, status, created_at, "
    "updated_at) VALUES (:id, :name, :grammatical_gender, :age, :appearance, :about, :is_default, :status, :now, :now)"
)


def insert_persona(connection: sqlite3.Connection, persona_id: str, **overrides: object) -> None:
    """Inserts a valid persona that is not the default, changing the columns named in `overrides`."""
    row: dict[str, object] = {
        "id": persona_id,
        "name": "Mara",
        "grammatical_gender": "femminile",
        "age": 30,
        "appearance": "",
        "about": "",
        "is_default": 0,
        "status": "active",
        "now": NOW,
        **overrides,
    }
    connection.execute(PERSONA_INSERT, row)


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"age": 17}, id="age under 18"),
        pytest.param({"age": 121}, id="age over 120"),
        pytest.param({"name": ""}, id="empty name"),
        pytest.param({"name": "x" * 41}, id="name over 40"),
        pytest.param({"grammatical_gender": "neutro"}, id="unknown gender"),
        pytest.param({"appearance": "x" * 601}, id="appearance over 600"),
        pytest.param({"about": "x" * 1201}, id="about over 1200"),
        pytest.param({"status": "deleted"}, id="unknown status"),
        pytest.param({"is_default": 2}, id="is_default is not a boolean"),
    ],
)
def test_a_persona_that_breaks_a_documented_rule_is_refused(
    database_path: Path, tmp_path: Path, overrides: dict[str, object]
) -> None:
    """The database half of T-PSN-02 for the persona's own fields."""
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        insert_persona(connection, "ok-null-age", age=None)
        insert_persona(connection, "ok-18", age=18, name="x" * 40, appearance="x" * 600, about="x" * 1200)
        insert_persona(connection, "ok-120", age=120)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            insert_persona(connection, "bad", **overrides)
    finally:
        connection.close()


def test_the_database_keeps_one_default_persona_and_the_conversation_rules(database_path: Path, tmp_path: Path) -> None:
    """The database half of T-PSN-02 for the default and the archive and delete rules: one default, which cannot be
    archived; a persona that a conversation uses cannot be deleted; a conversation's persona never changes; deleting a
    persona clears the scenarios that preselect it."""
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        (default_id,) = connection.execute("SELECT id FROM user_personas WHERE is_default = 1").fetchone()
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            insert_persona(connection, "second-default", is_default=1)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute("UPDATE user_personas SET status = 'archived' WHERE id = ?", (default_id,))

        insert_persona(connection, "other")
        seed_chat(connection)
        connection.execute("UPDATE conversations SET persona_id = 'other' WHERE id = 'v'")
        with pytest.raises(sqlite3.IntegrityError, match="never changes"):
            connection.execute("UPDATE conversations SET persona_id = ? WHERE id = 'v'", (default_id,))
        with pytest.raises(sqlite3.IntegrityError, match="only be archived"):
            connection.execute("DELETE FROM user_personas WHERE id = 'other'")
        connection.execute("UPDATE user_personas SET status = 'archived' WHERE id = 'other'")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute("UPDATE conversations SET persona_note = ? WHERE id = 'v'", ("x" * 601,))
        connection.execute("UPDATE conversations SET persona_note = 'Siete colleghi da due anni' WHERE id = 'v'")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            insert_memory(connection, "own", persona_id=default_id)

        insert_persona(connection, "unused")
        connection.execute(
            "INSERT INTO scenarios (id, title, persona_id, created_at, updated_at) "
            "VALUES ('s', 'Faro', 'unused', ?, ?)",
            (NOW, NOW),
        )
        connection.execute("DELETE FROM user_personas WHERE id = 'unused'")
        assert connection.execute("SELECT persona_id FROM scenarios").fetchall() == [(None,)]
    finally:
        connection.close()


def test_a_new_conversation_takes_the_default_persona(engine: Engine) -> None:
    upgrade_to_head(engine)
    with engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES ('c', 'Alba', 30, :n, :n)"
            ),
            {"n": NOW},
        )
        conversations.insert(
            connection, conversation_id="v", character_id="c", title="Faro", language=None, shares_memory=False, now=NOW
        )
        default_id = connection.execute(text("SELECT id FROM user_personas WHERE is_default = 1")).scalar_one()
        row = connection.execute(text("SELECT persona_id, persona_note FROM conversations")).one()
    assert tuple(row) == (default_id, "")


BOOK_INSERT = (
    "INSERT INTO lore_books (id, kind, character_id, name, description, scan_depth, token_budget, status, "
    "created_at, updated_at) VALUES (:id, :kind, :character_id, :name, :description, :scan_depth, :token_budget, "
    ":status, :now, :now)"
)
ENTRY_INSERT = (
    "INSERT INTO lore_entries (id, book_id, title, content, keys_json, secondary_keys_json, exclude_keys_json, "
    "keys_stem_json, case_sensitive, constant, enabled, priority, insertion_order, note, source_json, created_at, "
    "updated_at) VALUES (:id, :book_id, :title, :content, :keys_json, '[]', '[]', '{}', :case_sensitive, :constant, "
    ":enabled, 0, 100, :note, '{}', :now, :now)"
)


def insert_book(connection: sqlite3.Connection, book_id: str, **overrides: object) -> None:
    """Inserts a valid world, changing the columns named in `overrides`."""
    row: dict[str, object] = {
        "id": book_id,
        "kind": "world",
        "character_id": None,
        "name": "Aldara",
        "description": "",
        "scan_depth": 4,
        "token_budget": None,
        "status": "active",
        "now": NOW,
        **overrides,
    }
    connection.execute(BOOK_INSERT, row)


def insert_entry(connection: sqlite3.Connection, entry_id: str, **overrides: Any) -> None:
    """Inserts a valid entry in book `w`, changing the columns named in `overrides` (`book_id` included)."""
    row: dict[str, Any] = {
        "id": entry_id,
        "book_id": "w",
        "title": "",
        "content": "Un faro.",
        "keys_json": "[]",
        "case_sensitive": 0,
        "constant": 0,
        "enabled": 1,
        "note": "",
        "now": NOW,
        **overrides,
    }
    connection.execute(ENTRY_INSERT, row)


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"kind": "group"}, id="unknown kind"),
        pytest.param({"character_id": "c"}, id="a world with a character"),
        pytest.param({"kind": "character"}, id="an own book without a character"),
        pytest.param({"name": ""}, id="empty name"),
        pytest.param({"name": "x" * 121}, id="name over 120"),
        pytest.param({"description": "x" * 2001}, id="description over 2000"),
        pytest.param({"scan_depth": 0}, id="scan depth under 1"),
        pytest.param({"scan_depth": 21}, id="scan depth over 20"),
        pytest.param({"token_budget": 49}, id="token budget under 50"),
        pytest.param({"token_budget": 901}, id="token budget over 900"),
        pytest.param({"status": "deleted"}, id="unknown status"),
    ],
)
def test_a_lore_book_that_breaks_a_documented_rule_is_refused(
    database_path: Path, tmp_path: Path, overrides: dict[str, object]
) -> None:
    """The database half of T-LOR-04 for books."""
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        insert_book(connection, "ok-edge", name="x" * 120, description="x" * 2000, scan_depth=20, token_budget=900)
        insert_book(connection, "ok-low", scan_depth=1, token_budget=50)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            insert_book(connection, "bad", **overrides)
    finally:
        connection.close()


def test_the_database_allows_one_own_book_per_character(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute(
            "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES ('d', 'Bruno', 30, ?, ?)",
            (NOW, NOW),
        )
        insert_book(connection, "own-c", kind="character", character_id="c", name="Alba")
        insert_book(connection, "own-d", kind="character", character_id="d", name="Bruno")
        insert_book(connection, "w1")
        insert_book(connection, "w2")
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            insert_book(connection, "second-c", kind="character", character_id="c", name="Alba bis")
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            insert_book(connection, "nobody", kind="character", character_id="missing")
    finally:
        connection.close()


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"title": "x" * 81}, id="title over 80"),
        pytest.param({"content": "x" * 8001}, id="content over 8000"),
        pytest.param({"note": "x" * 501}, id="note over 500"),
        pytest.param({"keys_json": json.dumps(["k"] * 17)}, id="17 keys"),
        pytest.param({"keys_json": "not json"}, id="keys that are not JSON"),
        pytest.param({"keys_json": '{"a": 1}'}, id="keys that are not a list"),
        pytest.param({"enabled": 2}, id="enabled is not a boolean"),
        pytest.param({"constant": 2}, id="constant is not a boolean"),
        pytest.param({"book_id": "missing"}, id="an unknown book"),
    ],
)
def test_a_lore_entry_that_breaks_a_documented_rule_is_refused(
    database_path: Path, tmp_path: Path, overrides: dict[str, object]
) -> None:
    """The database half of T-LOR-04 for entries."""
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        insert_book(connection, "w")
        insert_entry(connection, "ok-edge", title="x" * 80, content="x" * 8000, note="x" * 500)
        insert_entry(connection, "ok-keys", keys_json=json.dumps(["k"] * 16))
        with pytest.raises(sqlite3.IntegrityError):
            insert_entry(connection, "bad", **overrides)
    finally:
        connection.close()


def test_a_book_holds_at_most_500_entries_in_the_database(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        insert_book(connection, "w")
        insert_book(connection, "other")
        for index in range(500):
            insert_entry(connection, f"e{index}")
        with pytest.raises(sqlite3.IntegrityError, match="at most 500"):
            insert_entry(connection, "e500")
        insert_entry(connection, "o0", book_id="other")
    finally:
        connection.close()


# A V2 Character Card as revision 0018 stored it, trimmed to its name and its `character_book`.
CARD_WITH_BOOK: dict[str, Any] = {
    "spec": "chara_card_v2",
    "spec_version": "2.0",
    "data": {
        "name": "Livia Sarno",
        "description": "{{char}} is a lighthouse keeper on a windy island.",
        "character_book": {
            "name": "Lighthouse notes",
            "description": "Places and people around the island.",
            "scan_depth": 4,
            "token_budget": 512,
            "recursive_scanning": False,
            "extensions": {},
            "entries": [
                {
                    "keys": ["lamp", "light"],
                    "content": "The lamp is a Fresnel lens from 1891, turned by a weighted clockwork.",
                    "extensions": {},
                    "enabled": True,
                    "insertion_order": 100,
                    "case_sensitive": False,
                    "name": "The lamp",
                    "priority": 10,
                    "id": 1,
                    "comment": "Core fact",
                    "selective": False,
                    "secondary_keys": [],
                    "constant": False,
                    "position": "before_char",
                },
                {
                    "keys": ["ferry"],
                    "content": "The ferry runs twice a week, weather permitting.",
                    "extensions": {},
                    "enabled": True,
                    "insertion_order": 100,
                },
                {
                    "keys": ["logbook"],
                    "content": "Livia's logbook lists ship names, flags and the hour each one passed.",
                    "extensions": {},
                    "enabled": True,
                    "insertion_order": 100,
                },
                {
                    "keys": ["harbour", "village"],
                    "content": "The village across the strait has one inn and a stubborn harbour master.",
                    "extensions": {},
                    "enabled": True,
                    "insertion_order": 100,
                },
            ],
        },
    },
}
SOURCE_INSERT = (
    "INSERT INTO character_sources (id, character_id, format, container, source_json, source_sha256, imported_at) "
    "VALUES (?, ?, 'chara_card_v2', 'json', ?, 'h', ?)"
)


def test_the_character_books_stored_by_earlier_imports_become_own_books(database_path: Path, tmp_path: Path) -> None:
    """T-LOR-05, migration half: revision 0023 turns the `character_book` of a source stored by P10 into the
    character's own book, keeps the fields it does not use, skips a card without a book, and converts nothing more
    when run again."""
    assert alembic(database_path, "upgrade", LORE_REFS, cwd=tmp_path).returncode == 0
    with_book = json.dumps(CARD_WITH_BOOK)
    without_book = json.dumps({"spec": "chara_card_v2", "spec_version": "2.0", "data": {"name": "Bruno"}})
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute(
            "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES ('d', 'Bruno', 30, ?, ?)",
            (NOW, NOW),
        )
        connection.execute(SOURCE_INSERT, ("source-c", "c", with_book, NOW))
        connection.execute(SOURCE_INSERT, ("source-d", "d", without_book, NOW))
    finally:
        connection.close()

    result = alembic(database_path, "upgrade", CHARACTER_BOOKS, cwd=tmp_path)
    assert result.returncode == 0, result.stderr

    connection = open_database(database_path)
    try:
        books = connection.execute(
            "SELECT character_id, kind, name, description, scan_depth, token_budget, source_json FROM lore_books"
        ).fetchall()
        assert [row[:6] for row in books] == [
            ("c", "character", "Lighthouse notes", "Places and people around the island.", 4, 512)
        ]
        assert json.loads(books[0][6]) == {"fields": {"recursive_scanning": False, "extensions": {}}}
        entries = connection.execute(
            "SELECT title, keys_json, note, priority, enabled, source_json FROM lore_entries "
            "ORDER BY json_extract(source_json, '$.file_index')"
        ).fetchall()
        summary = [(row[0], json.loads(row[1]), *row[2:5]) for row in entries]
        assert len(summary) == 4
        assert summary[:2] == [("The lamp", ["lamp", "light"], "Core fact", 10, 1), ("", ["ferry"], "", 0, 1)]
        assert json.loads(entries[0][5]) == {
            "file_index": 0,
            "fields": {"extensions": {}, "id": 1, "position": "before_char"},
            "selective": False,
        }
    finally:
        connection.close()

    assert alembic(database_path, "downgrade", LORE_REFS, cwd=tmp_path).returncode == 0
    assert alembic(database_path, "upgrade", CHARACTER_BOOKS, cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT count(*) FROM lore_books").fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM lore_entries").fetchone() == (4,)
    finally:
        connection.close()


JOB_INSERT = (
    "INSERT INTO generation_jobs (id, kind, status, stage, required_mode, priority, payload_json, attempt, "
    "max_attempts, created_at) VALUES (?, ?, ?, 'run', 'llm', 20, '{}', 0, 2, ?)"
)


def test_the_character_cards_leave_the_database_and_their_jobs_with_them(database_path: Path, tmp_path: Path) -> None:
    """T-CHR-15, migration half (ADR 0073): revision 0025 deletes the `card_conversion` jobs, queued or finished, drops
    `card_imports` and `character_sources`, and the kind CHECK refuses `card_conversion` again, while the characters,
    their own books and the other jobs stay. The downgrade recreates both tables empty and accepts the kind again."""
    assert alembic(database_path, "upgrade", DEFINITIVE_DELETION, cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        insert_book(connection, "own-c", kind="character", character_id="c", name="Alba")
        connection.execute(JOB_INSERT, ("job-queued", "card_conversion", "queued", NOW))
        connection.execute(JOB_INSERT, ("job-done", "card_conversion", "completed", NOW))
        connection.execute(JOB_INSERT, ("job-reply", "chat_reply", "queued", NOW))
        connection.execute(
            "INSERT INTO card_imports (id, status, format, container, source_json, source_sha256, conversion_job_id, "
            "character_id, created_at, expires_at) VALUES ('import', 'saved', 'chara_card_v2', 'json', ?, 'h', "
            "'job-done', 'c', ?, ?)",
            (json.dumps(CARD_WITH_BOOK), NOW, NOW),
        )
        connection.execute(SOURCE_INSERT, ("source-c", "c", json.dumps(CARD_WITH_BOOK), NOW))
    finally:
        connection.close()

    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr

    assert user_tables(database_path) == TABLES
    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT id, kind FROM generation_jobs").fetchall() == [("job-reply", "chat_reply")]
        assert connection.execute("SELECT id FROM characters").fetchall() == [("c",)]
        assert connection.execute("SELECT id FROM lore_books").fetchall() == [("own-c",)]
        indexes = connection.execute("SELECT name FROM sqlite_master WHERE type = 'index'").fetchall()
        assert not [name for (name,) in indexes if "card_imports" in name or "character_sources" in name]
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(JOB_INSERT, ("job-again", "card_conversion", "queued", NOW))
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        connection.close()

    assert alembic(database_path, "downgrade", DEFINITIVE_DELETION, cwd=tmp_path).returncode == 0

    assert user_tables(database_path) == TABLES_WITH_LORE
    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT count(*) FROM card_imports").fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM character_sources").fetchone() == (0,)
        connection.execute(JOB_INSERT, ("job-again", "card_conversion", "queued", NOW))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(SOURCE_INSERT.replace("'chara_card_v2'", "'chara_card_v9'"), ("s", "c", "{}", NOW))
        connection.execute(SOURCE_INSERT, ("source-again", "c", json.dumps(CARD_WITH_BOOK), NOW))
    finally:
        connection.close()
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    assert user_tables(database_path) == TABLES


IMAGE_INSERT = (
    "INSERT INTO generated_images (id, character_id, purpose, file_path, thumb_path, media_type, width, height, "
    "byte_size, sha256, user_request, scene_json, aspect, outfit_key, prompt_positive, prompt_negative, seed, steps, "
    "cfg, sampler, scheduler, clip_skip, checkpoint_file, profile_id, quality_preset, workflow_id, workflow_json, "
    "created_at) VALUES (?, 'c', 'chat', 'f', 't', 'image/png', 8, 8, 1, 'h', 'r', '{}', 'square', 'usual', 'p', 'n', "
    "1, 28, 5.5, 'euler_ancestral', 'normal', 2, 'm.safetensors', 'illustrious-xl-v2.0', 'alta', 'w', '{}', ?)"
)


def test_the_characters_and_pictures_from_before_the_style_are_anime(database_path: Path, tmp_path: Path) -> None:
    """T-CHR-16, migration half (ADR 0104): revision 0030 marks every stored character and picture as anime, keeps what
    else they hold, and accepts the two styles only. The downgrade takes the columns away and leaves the rows."""
    assert alembic(database_path, "upgrade", CARDS_DROPPED, cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute(
            "INSERT INTO character_visual_profiles (character_id, hair, updated_at) VALUES ('c', 'Capelli rossi.', ?)",
            (NOW,),
        )
        connection.execute(IMAGE_INSERT, ("old", NOW))
    finally:
        connection.close()

    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr

    connection = open_database(database_path)
    try:
        profiles = connection.execute("SELECT hair, render_style FROM character_visual_profiles").fetchall()
        assert profiles == [("Capelli rossi.", "anime")]
        assert connection.execute("SELECT id, render_style FROM generated_images").fetchall() == [("old", "anime")]
        for table in ("character_visual_profiles", "generated_images"):
            connection.execute(f"UPDATE {table} SET render_style = 'realistic'")
            with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
                connection.execute(f"UPDATE {table} SET render_style = 'foto'")
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        connection.close()

    assert alembic(database_path, "downgrade", CARDS_DROPPED, cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        for table in ("character_visual_profiles", "generated_images"):
            columns = [row[1] for row in connection.execute(f"PRAGMA table_info({table})")]
            assert "render_style" not in columns
            assert connection.execute(f"SELECT count(*) FROM {table}").fetchone() == (1,)
    finally:
        connection.close()


def test_a_link_names_one_target_and_only_a_world_can_be_linked(database_path: Path, tmp_path: Path) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute(
            "INSERT INTO scenarios (id, title, created_at, updated_at) VALUES ('s', 'Faro', ?, ?)", (NOW, NOW)
        )
        # A conversation with no messages, so that it can be deleted: messages restrict the deletion of their chat.
        connection.execute(
            "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
            "VALUES ('x', 'c', 'Bosco', ?, ?)",
            (NOW, NOW),
        )
        insert_book(connection, "w")
        insert_book(connection, "own-c", kind="character", character_id="c", name="Alba")
        link = "INSERT INTO lore_links (id, book_id, character_id, scenario_id, conversation_id, created_at) VALUES "
        connection.execute(f"{link} ('l1', 'w', 'c', NULL, NULL, ?)", (NOW,))
        connection.execute(f"{link} ('l2', 'w', NULL, 's', NULL, ?)", (NOW,))
        connection.execute(f"{link} ('l3', 'w', NULL, NULL, 'x', ?)", (NOW,))
        with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
            connection.execute(f"{link} ('again', 'w', 'c', NULL, NULL, ?)", (NOW,))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(f"{link} ('none', 'w', NULL, NULL, NULL, ?)", (NOW,))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(f"{link} ('two', 'w', 'c', 's', NULL, ?)", (NOW,))
        with pytest.raises(sqlite3.IntegrityError, match="only a world"):
            connection.execute(f"{link} ('own', 'own-c', NULL, NULL, 'x', ?)", (NOW,))
        insert_book(connection, "w2")
        connection.execute(f"{link} ('l4', 'w2', NULL, NULL, 'v', ?)", (NOW,))
        with pytest.raises(sqlite3.IntegrityError, match="only a world"):
            connection.execute("UPDATE lore_links SET book_id = 'own-c' WHERE id = 'l4'")

        connection.execute("DELETE FROM conversations WHERE id = 'x'")
        assert connection.execute("SELECT id FROM lore_links ORDER BY id").fetchall() == [("l1",), ("l2",), ("l4",)]
        connection.execute("DELETE FROM scenarios WHERE id = 's'")
        assert connection.execute("SELECT id FROM lore_links ORDER BY id").fetchall() == [("l1",), ("l4",)]
        connection.execute("DELETE FROM lore_books WHERE id = 'w'")
        assert connection.execute("SELECT id FROM lore_links").fetchall() == [("l4",)]
    finally:
        connection.close()


CLIP_INSERT = (
    "INSERT INTO voice_clips (id, job_id, message_id, variant_id, conversation_id, character_id, source, status, "
    "file_path, waveform_json, created_at, updated_at) VALUES (:id, :job_id, 'm', 'a', 'v', 'c', :source, :status, "
    ":file_path, :waveform, :now, :now)"
)


def insert_clip(connection: sqlite3.Connection, clip_id: str, **overrides: object) -> None:
    """Inserts a valid recorded clip of the message of `seed_chat`, changing the values named in `overrides`."""
    row: dict[str, object] = {
        "id": clip_id,
        "job_id": None,
        "source": "recorded",
        "status": "queued",
        "file_path": f"voice/2026/11/{clip_id}.wav",
        "waveform": "[0,100]",
        "now": NOW,
        **overrides,
    }
    connection.execute(CLIP_INSERT, row)


@pytest.mark.parametrize(
    "overrides",
    [
        pytest.param({"source": "uploaded"}, id="unknown source"),
        pytest.param({"status": "streaming"}, id="unknown status"),
        pytest.param({"file_path": None}, id="a recording without its file"),
        pytest.param({"source": "synthesized", "status": "ready", "file_path": None}, id="ready without a sound"),
        pytest.param({"waveform": "no json"}, id="a waveform that is not JSON"),
    ],
)
def test_a_voice_clip_that_breaks_a_documented_rule_is_refused(
    database_path: Path, tmp_path: Path, overrides: dict[str, object]
) -> None:
    assert alembic(database_path, "upgrade", "head", cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        insert_clip(connection, "spoken", source="synthesized", file_path=None)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            insert_clip(connection, "bad", **overrides)
        insert_clip(connection, "recorded")
        for source in ("recorded", "synthesized"):
            with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
                insert_clip(connection, "second", source=source)
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute("DELETE FROM message_variants WHERE id = 'a'")
    finally:
        connection.close()


def test_the_voice_revision_keeps_the_chats_and_its_downgrade_leaves_no_message_waiting(
    database_path: Path, tmp_path: Path
) -> None:
    """Revision 0031 adds its tables, its column and its two job kinds beside what is there. The downgrade deletes the
    jobs of the two kinds, which older code cannot read, and a note that waited for its transcript ends failed."""
    assert alembic(database_path, "upgrade", RENDER_STYLE, cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute(JOB_INSERT, ("job-reply", "chat_reply", "queued", NOW))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(JOB_INSERT, ("job-note", "voice_transcription", "queued", NOW))
    finally:
        connection.close()
    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT voice_replies FROM conversations").fetchall() == [("default",)]
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute("UPDATE conversations SET voice_replies = 'always'")
        connection.execute(JOB_INSERT, ("job-note", "voice_transcription", "queued", NOW))
        connection.execute(JOB_INSERT, ("job-spoken", "voice_synthesis", "queued", NOW))
        insert_clip(connection, "k", job_id="job-note")
        connection.execute("UPDATE messages SET status = 'queued' WHERE id = 'm'")
        connection.execute("UPDATE message_variants SET status = 'streaming' WHERE id = 'a'")
        connection.execute(
            "INSERT INTO character_voices (id, character_id, version_no, voice, engine, model_sha256, speed, steps, "
            "seed, chosen_by, created_at) VALUES ('cv', 'c', 1, 'F1', 'supertonic-3', 'h', 1.0, 8, 1, 'rules', ?)",
            (NOW,),
        )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("UPDATE character_voices SET voice = 'F2'")
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        connection.close()

    result = alembic(database_path, "downgrade", RENDER_STYLE, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert user_tables(database_path) == TABLES_WITHOUT_VOICE
    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT id FROM generation_jobs").fetchall() == [("job-reply",)]
        assert connection.execute("SELECT status FROM messages").fetchall() == [("failed",)]
        assert connection.execute("SELECT status FROM message_variants").fetchall() == [("failed",)]
        assert "voice_replies" not in [row[1] for row in connection.execute("PRAGMA table_info(conversations)")]
    finally:
        connection.close()


def test_the_group_revision_gives_every_chat_its_first_member_and_goes_back_only_without_groups(
    database_path: Path, tmp_path: Path
) -> None:
    """Revision 0032 on a chat of before: its character becomes the member at position 0 with the extraction cursor of
    the chat, and its messages, runs and state name that character. A new chat gets that member by itself. The
    downgrade refuses while a chat has two members and leaves the revision as it was, while the revisions after it have
    already gone back, then gives the cursor back."""
    assert alembic(database_path, "upgrade", VOICE, cwd=tmp_path).returncode == 0
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute("UPDATE conversations SET last_extracted_seq = 1")
        for sql in (
            "INSERT INTO messages (id, conversation_id, seq, author, status, content, created_at) "
            "VALUES ('r', 'v', 2, 'character', 'complete', 'Bello!', ?)",
            "INSERT INTO memory_extraction_runs (id, conversation_id, from_seq, to_seq, window_hash, prompt_version, "
            "schema_version, status, created_at) VALUES ('run1', 'v', 1, 1, 'w', 'p1', '1', 'completed', ?)",
            "INSERT INTO relationship_states (conversation_id, trust, narrative, updated_at) "
            "VALUES ('v', 42, 'Si fida.', ?)",
        ):
            connection.execute(sql, (NOW,))
    finally:
        connection.close()
    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr

    members = "SELECT conversation_id, character_id, position, last_extracted_seq FROM conversation_members"
    connection = open_database(database_path)
    try:
        assert connection.execute(members).fetchall() == [("v", "c", 0, 1)]
        assert connection.execute("SELECT id, character_id FROM messages ORDER BY seq").fetchall() == [
            ("m", None),
            ("r", "c"),
        ]
        assert connection.execute("SELECT character_id FROM memory_extraction_runs").fetchall() == [("c",)]
        states = connection.execute("SELECT conversation_id, character_id, trust, narrative FROM relationship_states")
        assert states.fetchall() == [("v", "c", 42, "Si fida.")]
        assert "last_extracted_seq" not in [row[1] for row in connection.execute("PRAGMA table_info(conversations)")]

        connection.execute(
            "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES ('c2', 'Chiara', 31, ?, ?)",
            (NOW, NOW),
        )
        connection.execute(
            "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
            "VALUES ('v2', 'c2', 'Faro', ?, ?)",
            (NOW, NOW),
        )
        assert connection.execute(f"{members} WHERE conversation_id = 'v2'").fetchall() == [("v2", "c2", 0, 0)]
        join = "INSERT INTO conversation_members (conversation_id, character_id, position) VALUES ('v', ?, ?)"
        for character, position, broken in (("c", 1, "UNIQUE"), ("c2", 0, "UNIQUE"), ("c2", -1, "CHECK")):
            with pytest.raises(sqlite3.IntegrityError, match=broken):
                connection.execute(join, (character, position))
        connection.execute(join, ("c2", 1))
        with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
            connection.execute("DELETE FROM characters WHERE id = 'c2'")
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()

    refused = alembic(database_path, "downgrade", VOICE, cwd=tmp_path)
    assert refused.returncode != 0
    assert "delete the group chats first" in refused.stderr
    assert user_tables(database_path) == TABLES
    connection = open_database(database_path)
    try:
        # Each revision is a transaction of its own, so the ones after this one are not undone.
        assert connection.execute("SELECT version_num FROM alembic_version").fetchall() == [(GROUPS,)]
        kept = connection.execute(f"{members} WHERE conversation_id = 'v' ORDER BY position")
        assert kept.fetchall() == [("v", "c", 0, 1), ("v", "c2", 1, 0)]
        connection.execute("DELETE FROM conversation_members WHERE position > 0")
    finally:
        connection.close()
    result = alembic(database_path, "downgrade", VOICE, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert user_tables(database_path) == TABLES_WITH_VOICE
    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT id, last_extracted_seq FROM conversations ORDER BY id").fetchall() == [
            ("v", 1),
            ("v2", 0),
        ]
        assert connection.execute("SELECT trust, narrative FROM relationship_states").fetchall() == [(42, "Si fida.")]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()


def test_the_revision_of_larger_groups_changes_no_row_and_goes_back_only_without_one(
    database_path: Path, tmp_path: Path
) -> None:
    """Revision 0033 on a chat and on a group of before: their members were there from the start and nobody left, and
    how the group answers follows its size. Any place is then free. The downgrade refuses a fourth character, one that
    came later and one that left, and gives the three places back."""
    assert alembic(database_path, "upgrade", GROUPS, cwd=tmp_path).returncode == 0
    members = "SELECT conversation_id, character_id, position, last_extracted_seq FROM conversation_members"
    before = [("g", "c", 0, 0), ("g", "c2", 1, 7), ("v", "c", 0, 0)]
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        for number in (2, 3, 4):
            connection.execute(
                "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES (?, 'Chiara', 31, ?, ?)",
                (f"c{number}", NOW, NOW),
            )
        connection.execute(
            "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
            "VALUES ('g', 'c', 'Molo', ?, ?)",
            (NOW, NOW),
        )
        connection.execute("INSERT INTO conversation_members VALUES ('g', 'c2', 1, 7)")
        [(rules,)] = connection.execute("SELECT sql FROM sqlite_master WHERE name = 'conversation_members'")
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute("INSERT INTO conversation_members VALUES ('g', 'c3', 3, 0)")
    finally:
        connection.close()

    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    assert user_tables(database_path) == TABLES
    join = "INSERT INTO conversation_members VALUES ('g', ?, ?, 0, ?, ?)"
    connection = open_database(database_path)
    try:
        assert connection.execute(f"{members} ORDER BY 1, 3").fetchall() == before
        presence = connection.execute("SELECT DISTINCT joined_seq, left_seq FROM conversation_members")
        assert presence.fetchall() == [(0, None)]
        settings = connection.execute("SELECT DISTINCT group_reply_mode, group_cross_replies FROM conversations")
        assert settings.fetchall() == [(None, None)]
        for row in (("c3", -1, 0, None), ("c3", 2, -1, None), ("c3", 2, 5, 4)):
            with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
                connection.execute(join, row)
        for broken in ("group_reply_mode = 'called'", "group_cross_replies = 2"):
            with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
                connection.execute(f"UPDATE conversations SET {broken}")
        connection.execute("UPDATE conversations SET group_reply_mode = 'some', group_cross_replies = 0")
        # The trigger still gives a new chat its first member.
        connection.execute(
            "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
            "VALUES ('w', 'c4', 'Bosco', ?, ?)",
            (NOW, NOW),
        )
        assert connection.execute(f"{members} WHERE conversation_id = 'w'").fetchall() == [("w", "c4", 0, 0)]
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()

    for larger in (("c3", 3, 0, None), ("c3", 2, 4, None), ("c3", 2, 0, 9)):
        connection = open_database(database_path)
        try:
            connection.execute("DELETE FROM conversation_members WHERE character_id = 'c3'")
            connection.execute(join, larger)
        finally:
            connection.close()
        refused = alembic(database_path, "downgrade", GROUPS, cwd=tmp_path)
        assert refused.returncode != 0
        assert "delete the groups with more than three characters" in refused.stderr

    connection = open_database(database_path)
    try:
        connection.execute("DELETE FROM conversation_members WHERE character_id = 'c3'")
    finally:
        connection.close()
    result = alembic(database_path, "downgrade", GROUPS, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    connection = open_database(database_path)
    try:
        assert connection.execute(f"{members} ORDER BY 1, 3").fetchall() == [*before, ("w", "c4", 0, 0)]
        [(restored,)] = connection.execute("SELECT sql FROM sqlite_master WHERE name = 'conversation_members'")
        assert restored == rules
        columns = [row[1] for row in connection.execute("PRAGMA table_info(conversations)")]
        assert not {"group_reply_mode", "group_cross_replies"}.intersection(columns)
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        connection.close()


def test_the_story_draft_kind_is_accepted_and_a_downgrade_deletes_only_its_jobs(
    database_path: Path, tmp_path: Path
) -> None:
    """T-LOR-14, revision 0034: the list of the kinds changes in place, so a job of another kind and what points at it
    stay as they are, and the downgrade gives the same table back."""
    assert alembic(database_path, "upgrade", LARGER_GROUPS, cwd=tmp_path).returncode == 0
    columns = "id, kind, status, stage, required_mode, priority, payload_json, attempt, max_attempts, created_at"
    insert = f"INSERT INTO generation_jobs ({columns}) VALUES (?, ?, 'queued', 'run', 'llm', 20, '{{}}', 0, 2, ?)"
    table = "SELECT sql FROM sqlite_master WHERE name = 'generation_jobs'"
    pointers = "SELECT id, job_id FROM scheduled_events"
    connection = open_database(database_path)
    try:
        seed_chat(connection)
        connection.execute(insert, ("other", "character_draft", NOW))
        connection.execute(
            "INSERT INTO scheduled_events (id, conversation_id, character_id, kind, due_at, created_by, job_id, "
            "created_at, updated_at) VALUES ('event', 'v', 'c', 'follow_up', ?, 'scheduler', 'other', ?, ?)",
            (NOW, NOW, NOW),
        )
        [(before,)] = connection.execute(table)
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(insert, ("story", "story_draft", NOW))
    finally:
        connection.close()

    result = alembic(database_path, "upgrade", "head", cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    connection = open_database(database_path)
    try:
        connection.execute(insert, ("story", "story_draft", NOW))
        with pytest.raises(sqlite3.IntegrityError, match="CHECK"):
            connection.execute(insert, ("unknown", "story", NOW))
        assert connection.execute(pointers).fetchall() == [("event", "other")]
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert connection.execute("PRAGMA foreign_key_check").fetchall() == []
    finally:
        connection.close()

    result = alembic(database_path, "downgrade", LARGER_GROUPS, cwd=tmp_path)
    assert result.returncode == 0, result.stderr
    connection = open_database(database_path)
    try:
        assert connection.execute("SELECT id FROM generation_jobs").fetchall() == [("other",)]
        assert connection.execute(pointers).fetchall() == [("event", "other")]
        assert connection.execute(table).fetchall() == [(before,)]
        assert connection.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
    finally:
        connection.close()
