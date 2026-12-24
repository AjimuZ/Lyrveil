"""T-VOC-07 and the serving half of T-VOC-04 on a migrated database: what a message shows of its sound, the route that
plays it, and what a delete, a purge and a start leave of the rows and the files."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_conversation_purge import NOW, count, seed_character
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.voice import VoiceStatus
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import voice
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.characters import CharacterService
from lyrveil.services.conversations import ConversationService
from lyrveil.services.erasure import Erasure
from lyrveil.services.messages import MessageService
from lyrveil.services.voice_clips import VoiceClipService
from lyrveil.settings import Settings
from unit.test_recordings import recording

API = "/api/v1"
SOUND = recording()


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.fixture
def media(tmp_path: Path) -> MediaStore:
    return MediaStore(tmp_path / "media")


@pytest.fixture
def client(settings: Settings, migrated: Engine, media: MediaStore) -> TestClient:
    return TestClient(create_app(settings, migrated, media_store=media), base_url="http://localhost:4200")


def add_note(engine: Engine, media: MediaStore, character: str) -> str:
    """Gives the character `character`, its chat and its message (seed_character) and makes that message a voice note
    whose transcript is ready. Returns the id of its clip."""
    clip_id = new_id()
    path = f"voice/2026/11/{clip_id}.wav"
    media.save(path, SOUND)

    def work(connection: Connection) -> None:
        seed_character(connection, character)
        connection.execute(
            text("UPDATE messages SET active_variant_id = :v WHERE id = :m"),
            {"v": f"{character}-v", "m": f"{character}-m"},
        )
        clip = voice.NewRecording(
            id=clip_id,
            message_id=f"{character}-m",
            variant_id=f"{character}-v",
            conversation_id=f"{character}-chat",
            character_id=character,
            file_path=path,
            byte_size=len(SOUND),
            sha256="0" * 64,
            duration_ms=1000,
            waveform=[0, 50, 100],
        )
        voice.insert_recording(connection, clip, NOW)
        voice.set_state(connection, clip_id, VoiceStatus.READY, NOW, truncated=True)

    write(engine, work)
    return clip_id


def files(media: MediaStore) -> list[str]:
    return [clip_id for _, clip_id in media.named_files("voice")]


def test_a_message_shows_its_sound_and_the_route_plays_it(
    client: TestClient, migrated: Engine, media: MediaStore
) -> None:
    clip_id = add_note(migrated, media, "one")
    shown = client.get(f"{API}/conversations/one-chat/messages").json()["items"][0]
    assert shown["kind"] == "text"
    assert shown["voice"] == {
        "id": clip_id,
        "source": "recorded",
        "status": "ready",
        "duration_ms": 1000,
        "waveform": [0, 50, 100],
        "truncated": True,
        "error_code": None,
    }

    whole = client.get(f"/media/voice/{clip_id}")
    assert (whole.status_code, whole.content) == (200, SOUND)
    assert whole.headers["content-type"] == "audio/wav"
    assert whole.headers["cache-control"] == "no-store"
    part = client.get(f"/media/voice/{clip_id}", headers={"Range": "bytes=44-143"})
    assert (part.status_code, part.content) == (206, SOUND[44:144])
    assert part.headers["content-range"] == f"bytes 44-143/{len(SOUND)}"

    # An edited transcript is a new version of the same note.
    edited = client.patch(f"{API}/messages/one-m", json={"content": "Testo corretto"}).json()
    assert (edited["content"], edited["voice"]["id"]) == ("Testo corretto", clip_id)


def test_the_route_answers_404_for_a_clip_that_is_not_there(
    client: TestClient, migrated: Engine, media: MediaStore
) -> None:
    assert client.get(f"/media/voice/{new_id()}").status_code == 404
    clip_id = add_note(migrated, media, "one")
    media.delete(f"voice/2026/11/{clip_id}.wav")
    assert client.get(f"/media/voice/{clip_id}").status_code == 404
    write(
        migrated,
        lambda connection: connection.execute(text("UPDATE voice_clips SET file_path = '../../db/lyrveil.sqlite3'")),
    )
    assert client.get(f"/media/voice/{clip_id}").status_code == 404


def test_a_deleted_message_takes_its_sound_with_it(client: TestClient, migrated: Engine, media: MediaStore) -> None:
    clip_id = add_note(migrated, media, "one")
    kept = add_note(migrated, media, "two")
    assert client.delete(f"{API}/messages/one-m").status_code == 204
    assert files(media) == [kept]
    assert client.get(f"/media/voice/{clip_id}").status_code == 404
    assert client.get(f"/media/voice/{kept}").status_code == 200


def test_a_sound_that_cannot_be_removed_does_not_keep_the_message(migrated: Engine, media: MediaStore) -> None:
    """The row says where the file is, and a path outside the media root is never touched: the message goes, and the
    file waits for the cleanup at startup."""
    clip_id = add_note(migrated, media, "one")
    write(
        migrated, lambda connection: connection.execute(text("UPDATE voice_clips SET file_path = '../outside/a.wav'"))
    )
    MessageService(migrated, media=media).delete("one-m")
    with migrated.connect() as connection:
        assert voice.get(connection, clip_id) is None
    assert VoiceClipService(migrated, media).remove_orphans() == 1
    assert files(media) == []


def test_a_purge_of_a_chat_or_a_character_removes_rows_and_files(migrated: Engine, media: MediaStore) -> None:
    add_note(migrated, media, "one")
    add_note(migrated, media, "two")
    kept = add_note(migrated, media, "three")
    write(
        migrated,
        lambda connection: connection.execute(
            text(
                "INSERT INTO character_voices (id, character_id, version_no, voice, engine, model_sha256, speed, "
                "steps, seed, chosen_by, created_at) VALUES ('cv', 'two', 1, 'F1', 'supertonic-3', 'h', 1.0, 8, 1, "
                "'rules', :now)"
            ),
            {"now": NOW},
        ),
    )
    erasure = Erasure(migrated, media)
    # The photos of a deleted chat can stay in the gallery; its sounds never stay.
    ConversationService(migrated, erasure=erasure).delete("one-chat", delete_images=False)
    CharacterService(migrated, erasure=erasure).purge("two")
    assert files(media) == [kept]
    with migrated.connect() as connection:
        assert (count(connection, "voice_clips"), count(connection, "character_voices")) == (1, 0)


def test_a_chat_whose_sound_leaves_the_media_root_is_not_purged(migrated: Engine, media: MediaStore) -> None:
    add_note(migrated, media, "one")
    write(migrated, lambda connection: connection.execute(text("UPDATE voice_clips SET file_path = '../../secret'")))
    with pytest.raises(Exception, match="media root"):
        ConversationService(migrated, erasure=Erasure(migrated, media)).delete("one-chat")
    with migrated.connect() as connection:
        assert count(connection, "voice_clips") == 1


def test_a_start_removes_only_the_sounds_that_no_clip_names(
    migrated: Engine, media: MediaStore, tmp_path: Path
) -> None:
    service = VoiceClipService(migrated, media)
    assert service.remove_orphans() == 0
    kept = add_note(migrated, media, "one")
    deleted = add_note(migrated, media, "two")
    write(
        migrated,
        lambda connection: connection.execute(
            text("UPDATE voice_clips SET deleted_at = :now WHERE id = :id"), {"now": NOW, "id": deleted}
        ),
    )
    media.save(f"voice/2026/12/{new_id()}.wav", SOUND)
    stranger = tmp_path / "media" / "voice" / "2026" / "12" / "notes.txt"
    stranger.write_text("kept", encoding="utf-8")
    assert service.remove_orphans() == 2
    assert files(media) == [kept]
    assert stranger.exists()
