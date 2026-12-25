"""Checks the definitive delete of a conversation and its debug mode on a migrated database (ADR 0063, P15.2)."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from lyrveil.domain.errors import NotFoundError
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence.images import NewImage, insert
from lyrveil.persistence.memory_index import index_episode, index_memory, match_memory_ids
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.memory_retriever import RetrievalQuery
from lyrveil.services.backup_archive import ERASURE_MARK, erasure_mark
from lyrveil.services.conversations import ConversationService
from lyrveil.services.erasure import Erasure
from lyrveil.services.memory_retrieval import FtsMemoryRetriever
from lyrveil.settings import Settings

API = "/api/v1/conversations"
NOW = "2026-11-07T10:00:00.000Z"
MEMORY_TABLES = (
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
    "memory_fts",
    "episode_fts",
)


def count(connection: Connection, table: str) -> int:
    return int(connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())


def seed_character(connection: Connection, character: str) -> None:
    """Gives `character` a conversation `<id>-chat` with one message, and memories, episodes and state, all indexed,
    as tests/integration/test_memory_index.py does for the character purge."""
    chat, message, variant = f"{character}-chat", f"{character}-m", f"{character}-v"
    params = {"c": character, "chat": chat, "m": message, "v": variant, "now": NOW}
    for sql in (
        "INSERT INTO characters (id, first_name, age, created_at, updated_at) VALUES (:c, 'Alba', 30, :now, :now)",
        "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
        "VALUES (:chat, :c, 'T', :now, :now)",
        "INSERT INTO messages (id, conversation_id, seq, author, status, created_at) "
        "VALUES (:m, :chat, 1, 'user', 'complete', :now)",
        "INSERT INTO message_variants (id, message_id, variant_no, content_hash, source, status, created_at) "
        "VALUES (:v, :m, 1, 'h', 'user', 'complete', :now)",
        "INSERT INTO memory_extraction_runs (id, conversation_id, from_seq, to_seq, window_hash, prompt_version, "
        "schema_version, status, created_at) VALUES (:c || '-run', :chat, 1, 1, 'w', 'p', '1', 'completed', :now)",
        "INSERT INTO memories (id, character_id, scope, conversation_id, kind, content, provenance, importance, "
        "confidence, fingerprint, language, version, created_at, updated_at) VALUES (:c || '-1', :c, 'conversation', "
        ":chat, 'user_fact', 'Lavora a Milano', 'stated', 3, 0.95, :c || '-fp1', 'it', 2, :now, :now)",
        "INSERT INTO memories (id, character_id, scope, kind, content, provenance, importance, confidence, "
        "superseded_by_id, fingerprint, language, status, created_at, updated_at) VALUES (:c || '-2', :c, 'shared', "
        "'user_fact', 'Lavorava a Roma', 'stated', 3, 0.95, :c || '-1', :c || '-fp2', 'it', 'superseded', :now, :now)",
        "INSERT INTO memory_revisions (id, memory_id, version, snapshot_json, actor, reason, run_id, created_at) "
        "VALUES (:c || '-rev', :c || '-1', 1, '{}', 'user', 'edit', :c || '-run', :now)",
        "INSERT INTO memory_sources VALUES (:c || '-1', :m, :v, 'h')",
        "INSERT INTO memory_tombstones (id, character_id, conversation_id, fingerprint, source_max_seq, created_at) "
        "VALUES (:c || '-tomb', :c, :chat, 'fp', 1, :now)",
        "INSERT INTO episodic_memories (id, character_id, conversation_id, title, description, occurred_at, "
        "importance, fingerprint, created_at, updated_at) "
        "VALUES (:c || '-e1', :c, :chat, 'Faro', 'La notte al faro', :now, 3, 'f1', :now, :now), "
        "(:c || '-e2', :c, :chat, 'Porto', 'La mappa', :now, 3, 'f2', :now, :now)",
        "INSERT INTO episodic_sources VALUES (:c || '-e1', :m, :v, 'h')",
        "INSERT INTO episode_links VALUES (:c || '-e1', :c || '-e2', 'follows')",
        "INSERT INTO character_state_history (id, conversation_id, character_id, event_kind, reason, "
        "source_message_ids_json, run_id, created_at) VALUES (:c || '-h', :chat, :c, 'relationship_change', 'r', "
        "'[\"x\"]', :c || '-run', :now)",
        "INSERT INTO relationship_states (conversation_id, character_id, last_history_id, updated_at) "
        "VALUES (:chat, :c, :c || '-h', :now)",
    ):
        connection.execute(text(sql), params)
    index_memory(connection, f"{character}-1", "Lavora a Milano", "user.city", "it")
    index_memory(connection, f"{character}-2", "Lavorava a Roma", "user.city", "it")
    index_episode(connection, f"{character}-e1", "Faro", "La notte al faro", "it")


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.fixture
def client(settings: Settings, migrated: Engine) -> TestClient:
    return TestClient(create_app(settings, migrated), base_url="http://localhost:4200")


def run(engine: Engine, sql: str, **params: object) -> None:
    write(engine, lambda connection: connection.execute(text(sql), params))


def value(engine: Engine, sql: str, **params: object) -> object:
    with engine.connect() as connection:
        return connection.execute(text(sql), params).scalar_one()


def add_image(
    connection: Connection, image_id: str, character: str, chat: str | None, *, deleted: bool = False
) -> None:
    """Stores a generated image of `character` in `chat`, with its finished job, whose files are `images/<id>.png` and
    its thumbnail."""
    connection.execute(
        text(
            "INSERT INTO generation_jobs (id, kind, status, stage, required_mode, priority, conversation_id, "
            "character_id, payload_json, attempt, max_attempts, created_at) VALUES (:id || '-job', 'image_request', "
            "'completed', 'done', 'image', 10, :chat, :c, '{}', 1, 1, :now)"
        ),
        {"id": image_id, "chat": chat, "c": character, "now": NOW},
    )
    insert(
        connection,
        NewImage(
            id=image_id,
            job_id=f"{image_id}-job",
            message_id=None,
            conversation_id=chat,
            character_id=character,
            purpose="chat",
            render_style="anime",
            file_path=f"images/{image_id}.png",
            thumb_path=f"thumbs/{image_id}.webp",
            media_type="image/png",
            width=8,
            height=8,
            byte_size=1,
            sha256="0" * 64,
            user_request="Mandami una foto al mare",
            scene={"setting": "beach"},
            aspect="portrait",
            outfit_key="default",
            prompt_positive="1girl, beach",
            prompt_negative="lowres",
            seed=1,
            steps=20,
            cfg=5.0,
            sampler="euler",
            scheduler="normal",
            clip_skip=2,
            checkpoint_file="model.safetensors",
            checkpoint_sha256=None,
            model_version=None,
            profile_id="noobai-xl-1.1",
            quality_preset="alta",
            hires_denoise=None,
            hires_scale=None,
            hires_steps=None,
            workflow_id="txt2img",
            workflow={},
            comfyui_version=None,
            created_at=NOW,
        ),
    )
    assert connection.execute(text("SELECT 1 FROM generated_images WHERE id = :id"), {"id": image_id}).first()
    if deleted:
        connection.execute(
            text("UPDATE generated_images SET deleted_at = :now WHERE id = :id"), {"id": image_id, "now": NOW}
        )


def add_asset(connection: Connection, character: str, image_id: str) -> None:
    """Makes the image a live profile photo of the character, sharing its files."""
    connection.execute(
        text(
            "INSERT INTO character_assets (id, character_id, kind, source, generated_image_id, file_path, thumb_path, "
            "media_type, width, height, byte_size, sha256, created_at) VALUES (:id || '-asset', :c, 'profile', "
            "'generated', :id, 'images/' || :id || '.png', 'thumbs/' || :id || '.webp', 'image/png', 8, 8, 1, :sha, "
            ":now)"
        ),
        {"id": image_id, "c": character, "sha": "0" * 64, "now": NOW},
    )


def write_files(root: Path, *image_ids: str) -> None:
    for image_id in image_ids:
        for path in (root / "images" / f"{image_id}.png", root / "thumbs" / f"{image_id}.webp"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"x")


def test_a_delete_removes_the_chat_and_everything_written_from_it(migrated: Engine) -> None:
    def seed(connection: Connection) -> None:
        seed_character(connection, "one")
        seed_character(connection, "two")
        for sql in (
            # A shared memory that came only from the deleted chat goes; one that another chat also supports stays.
            "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
            "VALUES ('one-other', 'one', 'T', :now, :now)",
            "INSERT INTO messages (id, conversation_id, seq, author, status, created_at) "
            "VALUES ('one-other-m', 'one-other', 1, 'user', 'complete', :now)",
            "INSERT INTO message_variants (id, message_id, variant_no, content_hash, source, status, created_at) "
            "VALUES ('one-other-v', 'one-other-m', 1, 'h', 'user', 'complete', :now)",
            "INSERT INTO memories (id, character_id, scope, origin_conversation_id, kind, content, provenance, "
            "importance, confidence, fingerprint, language, created_at, updated_at) VALUES ('one-only', 'one', "
            "'shared', 'one-chat', 'user_fact', 'Ha un gatto', 'stated', 3, 0.9, 'fp-only', 'it', :now, :now)",
            "INSERT INTO memory_sources VALUES ('one-only', 'one-m', 'one-v', 'h')",
            "INSERT INTO memories (id, character_id, scope, origin_conversation_id, kind, content, provenance, "
            "importance, confidence, fingerprint, language, created_at, updated_at) VALUES ('one-both', 'one', "
            "'shared', 'one-chat', 'user_fact', 'Ama il mare', 'stated', 3, 0.9, 'fp-both', 'it', :now, :now)",
            "INSERT INTO memory_sources VALUES ('one-both', 'one-m', 'one-v', 'h')",
            "INSERT INTO memory_sources VALUES ('one-both', 'one-other-m', 'one-other-v', 'h')",
            "INSERT INTO memory_revisions (id, memory_id, version, snapshot_json, actor, reason, run_id, created_at) "
            "VALUES ('one-both-rev', 'one-both', 1, '{}', 'extraction', 'new', 'one-run', :now)",
            "INSERT INTO notifications (id, kind, conversation_id, message_id, title, body, created_at) "
            "VALUES ('one-note', 'proactive_message', 'one-chat', 'one-m', 'Alba', 'Ciao!', :now)",
        ):
            connection.execute(text(sql), {"now": NOW})
        index_memory(connection, "one-both", "Ama il mare", None, "it")

    write(migrated, seed)
    with migrated.connect() as connection:
        before = {table: count(connection, table) for table in (*MEMORY_TABLES, "messages", "notifications")}

    ConversationService(migrated).delete("one-chat")

    with migrated.connect() as connection:
        after = {table: count(connection, table) for table in before}
        kept = connection.execute(text("SELECT id FROM memories WHERE character_id = 'one'"))
        kept_memories = {row[0] for row in kept}
        both_sources = connection.execute(text("SELECT message_id FROM memory_sources WHERE memory_id = 'one-both'"))
        assert [row[0] for row in both_sources] == ["one-other-m"]
        assert match_memory_ids(connection, "mare", "it", 10) == ["one-both"]
        assert count(connection, "conversations") == 2
    # The seed of "two" is untouched; of "one" only the shared memories that another chat supports stay: "one-2",
    # which no message of the chat supports, and "one-both".
    assert kept_memories == {"one-2", "one-both"}
    assert after["memories"] == before["memories"] - 2
    assert after["messages"] == before["messages"] - 1
    assert after["notifications"] == 0
    for table in ("memory_extraction_runs", "episodic_memories", "episodic_sources", "episode_links", "episode_fts"):
        assert after[table] == before[table] // 2, table
    for table in ("memory_tombstones", "character_state_history", "relationship_states"):
        assert after[table] == before[table] // 2, table
    with pytest.raises(NotFoundError):
        ConversationService(migrated).delete("one-chat")


def test_a_delete_clears_the_prompt_texts_of_other_chats_that_held_its_memories(migrated: Engine) -> None:
    """ADR 0063: the stored prompt of another chat's reply loses its text when a memory or episode of the deleted chat
    was in it, and keeps its counts; every other prompt text stays."""
    refs = {
        "used": '[{"id": "x", "conversation_id": "one-other"}, {"id": "one-1", "conversation_id": "one-chat"}]',
        "event": '[{"id": "one-e1", "type": "episode", "conversation_id": "one-chat"}]',
        "unused": '[{"id": "x", "conversation_id": "one-other"}, {"id": "s", "conversation_id": null}]',
        "older": '[{"id": "x"}]',
        "empty": "[]",
    }

    def seed(connection: Connection) -> None:
        seed_character(connection, "one")
        connection.execute(
            text(
                "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
                "VALUES ('one-other', 'one', 'T', :now, :now)"
            ),
            {"now": NOW},
        )
        for row_id, chat, stored in (("own", "one-chat", "[]"), *((key, "one-other", refs[key]) for key in refs)):
            connection.execute(
                text(
                    "INSERT INTO prompt_assemblies (id, conversation_id, blocks_json, memory_refs_json, "
                    "summary_ids_json, token_total, context_limit, prompt_text, created_at) "
                    "VALUES (:id, :chat, '{}', :refs, '[]', 410, 8192, 'Lavora a Milano', :now)"
                ),
                {"id": row_id, "chat": chat, "refs": stored, "now": NOW},
            )

    write(migrated, seed)
    ConversationService(migrated).delete("one-chat")

    with migrated.connect() as connection:
        rows = connection.execute(text("SELECT id, prompt_text IS NOT NULL, token_total FROM prompt_assemblies"))
        kept = {row[0]: (bool(row[1]), row[2]) for row in rows}
    assert kept == {
        "used": (False, 410),
        "event": (False, 410),
        "unused": (True, 410),
        "older": (True, 410),
        "empty": (True, 410),
    }


def test_a_deleted_chat_leaves_the_pool_with_its_memories(migrated: Engine) -> None:
    """T-MEM-24 and ADR 0079: a chat that shares its memories with the deleted one no longer finds any of them."""

    def seed(connection: Connection) -> None:
        seed_character(connection, "one")
        connection.execute(
            text(
                "INSERT INTO conversations (id, character_id, title, created_at, updated_at) "
                "VALUES ('one-other', 'one', 'T', :now, :now)"
            ),
            {"now": NOW},
        )
        connection.execute(text("UPDATE conversations SET shares_memory = 1"))

    def found() -> set[str]:
        result = FtsMemoryRetriever(migrated).retrieve_relevant_memories(
            RetrievalQuery(
                character_id="one",
                conversation_id="one-other",
                text="Milano, la notte al faro",
                topic=None,
                language="it",
                token_budget=900,
                now=datetime(2026, 11, 7, 10, 0, tzinfo=UTC),
                include_shared=True,
                past_intent=False,
                previous_ids=frozenset(),
            )
        )
        return {item.id for item in result.items}

    write(migrated, seed)
    assert found() == {"one-1", "one-e1"}

    ConversationService(migrated).delete("one-chat")

    assert found() == set()


def test_a_delete_with_images_removes_their_rows_and_files_but_keeps_the_character_photos(
    migrated: Engine, tmp_path: Path
) -> None:
    media_root, backups = tmp_path / "media", tmp_path / "backups"

    def seed(connection: Connection) -> None:
        seed_character(connection, "one")
        add_image(connection, "live", "one", "one-chat")
        add_image(connection, "gone", "one", "one-chat", deleted=True)
        add_image(connection, "photo", "one", "one-chat")
        add_asset(connection, "one", "photo")
        add_image(connection, "elsewhere", "one", None)

    write(migrated, seed)
    write_files(media_root, "live", "photo", "elsewhere")
    erasure = Erasure(migrated, MediaStore(media_root), backups)

    ConversationService(migrated, erasure=erasure).delete("one-chat", delete_images=True)

    with migrated.connect() as connection:
        rows = connection.execute(text("SELECT id, conversation_id FROM generated_images ORDER BY id")).all()
    assert [tuple(row) for row in rows] == [("elsewhere", None), ("photo", None)]
    assert not (media_root / "images" / "live.png").exists()
    assert not (media_root / "thumbs" / "live.webp").exists()
    assert (media_root / "images" / "photo.png").exists()
    assert (media_root / "images" / "elsewhere.png").exists()
    assert (backups / ERASURE_MARK).is_file()
    assert erasure_mark(backups) is not None


def test_a_delete_without_images_keeps_them_in_the_gallery_without_the_chat(migrated: Engine, tmp_path: Path) -> None:
    media_root = tmp_path / "media"

    def seed(connection: Connection) -> None:
        seed_character(connection, "one")
        add_image(connection, "live", "one", "one-chat")
        add_image(connection, "gone", "one", "one-chat", deleted=True)

    write(migrated, seed)
    write_files(media_root, "live")
    service = ConversationService(migrated, erasure=Erasure(migrated, MediaStore(media_root)))

    service.delete("one-chat", delete_images=False)

    with migrated.connect() as connection:
        rows = connection.execute(text("SELECT id, conversation_id FROM generated_images")).all()
    # The image deleted earlier, whose files were already gone, leaves no row behind either.
    assert [tuple(row) for row in rows] == [("live", None)]
    assert (media_root / "images" / "live.png").exists()


def test_the_api_deletes_for_good_and_waits_for_a_running_job(client: TestClient, migrated: Engine) -> None:
    write(migrated, lambda connection: seed_character(connection, "one"))
    chat = client.post(API, json={"character_id": "one"}).json()["id"]
    assert client.post(f"{API}/{chat}/messages", json={"content": "Ciao"}).status_code == 202
    run(migrated, "UPDATE generation_jobs SET status = 'running' WHERE conversation_id = :id", id=chat)

    refused = client.delete(f"{API}/{chat}", params={"delete_images": "true"})
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert client.get(f"{API}/{chat}").status_code == 200

    run(migrated, "UPDATE generation_jobs SET status = 'completed' WHERE conversation_id = :id", id=chat)
    assert client.delete(f"{API}/{chat}", params={"delete_images": "true"}).status_code == 204
    assert client.get(f"{API}/{chat}").status_code == 404
    assert client.delete(f"{API}/{chat}").status_code == 404
    assert client.post(f"{API}/{chat}/undelete").status_code in (404, 405)
    assert value(migrated, "SELECT count(*) FROM messages WHERE conversation_id = :id", id=chat) == 0
    assert value(migrated, "SELECT count(*) FROM generation_jobs WHERE conversation_id = :id", id=chat) == 0
    assert value(migrated, "SELECT count(*) FROM message_fts WHERE conversation_id = :id", id=chat) == 0
    assert value(migrated, "SELECT count(*) FROM conversation_fts WHERE conversation_id = :id", id=chat) == 0


def test_the_chats_of_the_old_soft_delete_are_purged_once(migrated: Engine) -> None:
    write(migrated, lambda connection: seed_character(connection, "one"))
    run(migrated, "UPDATE conversations SET status = 'deleted', deleted_at = :now WHERE id = 'one-chat'", now=NOW)
    service = ConversationService(migrated)
    with pytest.raises(NotFoundError):
        service.delete("one-chat")

    assert service.purge_leftovers() == 1
    assert service.purge_leftovers() == 0
    assert value(migrated, "SELECT count(*) FROM conversations") == 0


def test_the_debug_mode_is_off_by_default_and_follows_a_patch(client: TestClient, migrated: Engine) -> None:
    write(migrated, lambda connection: seed_character(connection, "one"))
    created = client.post(API, json={"character_id": "one"}).json()
    assert created["debug_mode"] is False
    patched = client.patch(f"{API}/{created['id']}", json={"debug_mode": True}).json()
    assert patched["debug_mode"] is True
    assert client.get(f"{API}/{created['id']}").json()["debug_mode"] is True
    assert client.patch(f"{API}/{created['id']}", json={"debug_mode": False}).json()["debug_mode"] is False
    assert value(migrated, "SELECT debug_mode FROM conversations WHERE id = :id", id=created["id"]) == 0


def test_every_connection_zeroes_deleted_content(migrated: Engine) -> None:
    assert value(migrated, "PRAGMA secure_delete") == 1
