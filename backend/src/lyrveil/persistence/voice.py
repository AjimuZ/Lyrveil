"""SQL of the `voice_clips` table: the sounds of the voice messages (docs/data-model.md, voice_clips).

Every function works on a connection the caller owns and never commits. The files are the caller's: it writes one before
its row and removes it after the commit that ends the row, so a crash leaves at most a file without a row.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Connection, Row, text

from lyrveil.domain.voice import Voice, VoiceSource, VoiceStatus
from lyrveil.ports.speech_runtime import SpeakRequest, SpeechLanguage, SpeechVoice

# The live clip of the message `m`, as JSON: the recording of a note, or the spoken text of the version shown. A
# message of a character changes voice with its version, while a note keeps its recording when its transcript is edited.
MESSAGE_VOICE = """(SELECT json_object('id', c.id, 'source', c.source, 'status', c.status, 'duration_ms', c.duration_ms,
          'waveform', json(coalesce(c.waveform_json, '[]')), 'truncated', c.truncated, 'error_code', c.error_code)
         FROM voice_clips AS c WHERE c.message_id = m.id AND c.deleted_at IS NULL
          AND (c.source = 'recorded' OR c.variant_id = m.active_variant_id) ORDER BY c.id DESC LIMIT 1)"""
# Whether the message `m` has a sound that can be played, as 1 or 0.
HAS_SOUND = """EXISTS (SELECT 1 FROM voice_clips AS s WHERE s.message_id = m.id AND s.deleted_at IS NULL
          AND (s.source = 'recorded' OR (s.variant_id = m.active_variant_id AND s.status = 'ready')))"""


@dataclass(frozen=True)
class NewRecording:
    """What the row of a recorded clip is written from. The clip starts `queued`, without a transcript."""

    id: str
    message_id: str
    variant_id: str
    conversation_id: str
    character_id: str
    file_path: str
    byte_size: int
    sha256: str
    duration_ms: int
    waveform: Sequence[int]


@dataclass(frozen=True)
class NewSpeech:
    """What the row of a spoken clip is written from: the words to say, and the voice and the model that say them. The
    clip starts `queued`, without a file."""

    id: str
    message_id: str
    variant_id: str
    conversation_id: str
    character_id: str
    spoken_text: str
    language: SpeechLanguage
    voice: SpeechVoice
    engine: str
    model_sha256: str
    speed: float
    steps: int
    seed: int


@dataclass(frozen=True)
class Sound:
    """The file of a spoken clip, already in the media store."""

    file_path: str
    byte_size: int
    sha256: str
    duration_ms: int
    waveform: Sequence[int]


@dataclass(frozen=True)
class StoredClip:
    """What the services need of a live clip beside what a message shows. `job_id` is the newest job made for it."""

    id: str
    message_id: str
    variant_id: str
    conversation_id: str
    source: VoiceSource
    status: VoiceStatus
    file_path: str | None
    sha256: str | None
    job_id: str | None


_CLIP_SELECT = (
    "SELECT id, message_id, variant_id, conversation_id, source, status, file_path, sha256, job_id FROM voice_clips "
    "WHERE deleted_at IS NULL"
)


def _clip(row: Row[Any]) -> StoredClip:
    return StoredClip(
        id=row.id,
        message_id=row.message_id,
        variant_id=row.variant_id,
        conversation_id=row.conversation_id,
        source=VoiceSource(row.source),
        status=VoiceStatus(row.status),
        file_path=row.file_path,
        sha256=row.sha256,
        job_id=row.job_id,
    )


def voice_of(document: str | None) -> Voice | None:
    """Returns the voice that MESSAGE_VOICE selected, or None for a message without a sound."""
    if document is None:
        return None
    clip = json.loads(document)
    return Voice(
        id=clip["id"],
        source=VoiceSource(clip["source"]),
        status=VoiceStatus(clip["status"]),
        duration_ms=clip["duration_ms"],
        waveform=tuple(clip["waveform"]),
        truncated=bool(clip["truncated"]),
        error_code=clip["error_code"],
    )


def insert_recording(connection: Connection, clip: NewRecording, now: str) -> None:
    connection.execute(
        text(
            "INSERT INTO voice_clips (id, message_id, variant_id, conversation_id, character_id, source, status, "
            "file_path, byte_size, sha256, duration_ms, waveform_json, created_at, updated_at) VALUES (:id, "
            ":message_id, :variant_id, :conversation_id, :character_id, 'recorded', 'queued', :file_path, :byte_size, "
            ":sha256, :duration_ms, :waveform, :now, :now)"
        ),
        {
            "id": clip.id,
            "message_id": clip.message_id,
            "variant_id": clip.variant_id,
            "conversation_id": clip.conversation_id,
            "character_id": clip.character_id,
            "file_path": clip.file_path,
            "byte_size": clip.byte_size,
            "sha256": clip.sha256,
            "duration_ms": clip.duration_ms,
            "waveform": json.dumps(list(clip.waveform), separators=(",", ":")),
            "now": now,
        },
    )


def insert_speech(connection: Connection, clip: NewSpeech, now: str) -> None:
    connection.execute(
        text(
            "INSERT INTO voice_clips (id, message_id, variant_id, conversation_id, character_id, source, status, "
            "spoken_text, language, voice, engine, model_sha256, params_json, created_at, updated_at) VALUES (:id, "
            ":message_id, :variant_id, :conversation_id, :character_id, 'synthesized', 'queued', :spoken_text, "
            ":language, :voice, :engine, :model_sha256, :params, :now, :now)"
        ),
        {
            "id": clip.id,
            "message_id": clip.message_id,
            "variant_id": clip.variant_id,
            "conversation_id": clip.conversation_id,
            "character_id": clip.character_id,
            "spoken_text": clip.spoken_text,
            "language": clip.language,
            "voice": clip.voice,
            "engine": clip.engine,
            "model_sha256": clip.model_sha256,
            "params": json.dumps({"speed": clip.speed, "steps": clip.steps, "seed": clip.seed}),
            "now": now,
        },
    )


def answers_a_note(connection: Connection, conversation_id: str, before_seq: int) -> bool:
    """Tells whether the newest message that the user sent before `before_seq` is a voice note, also one whose text the
    user typed. A note without a text was never read, so the message before it counts."""
    newest = connection.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM voice_clips AS c WHERE c.message_id = m.id AND c.source = 'recorded' "
            "AND c.deleted_at IS NULL) FROM messages AS m WHERE m.conversation_id = :id AND m.author = 'user' "
            "AND m.deleted_at IS NULL AND m.status <> 'failed' AND m.seq < :seq ORDER BY m.seq DESC LIMIT 1"
        ),
        {"id": conversation_id, "seq": before_seq},
    ).scalar_one_or_none()
    return bool(newest)


def speech_of(connection: Connection, variant_id: str) -> StoredClip | None:
    """Returns the spoken clip of the version, or None when it has none."""
    row = connection.execute(
        text(f"{_CLIP_SELECT} AND source = 'synthesized' AND variant_id = :id"), {"id": variant_id}
    ).first()
    return None if row is None else _clip(row)


def speech_request(connection: Connection, clip_id: str) -> SpeakRequest:
    """Returns what the speech service is asked for a spoken clip, which must exist."""
    row = connection.execute(
        text("SELECT spoken_text, language, voice, params_json FROM voice_clips WHERE id = :id"), {"id": clip_id}
    ).one()
    params = json.loads(row.params_json)
    return SpeakRequest(
        text=row.spoken_text,
        language=row.language,
        voice=row.voice,
        speed=params["speed"],
        steps=params["steps"],
        seed=params["seed"],
    )


def set_sound(connection: Connection, clip_id: str, sound: Sound, now: str) -> None:
    """Names the file of a spoken clip, which is then `ready`."""
    connection.execute(
        text(
            "UPDATE voice_clips SET status = 'ready', error_code = NULL, file_path = :file_path, "
            "byte_size = :byte_size, sha256 = :sha256, duration_ms = :duration_ms, waveform_json = :waveform, "
            "updated_at = :now WHERE id = :id"
        ),
        {
            "id": clip_id,
            "file_path": sound.file_path,
            "byte_size": sound.byte_size,
            "sha256": sound.sha256,
            "duration_ms": sound.duration_ms,
            "waveform": json.dumps(list(sound.waveform), separators=(",", ":")),
            "now": now,
        },
    )


def delete_clip(connection: Connection, clip_id: str, now: str) -> None:
    """Marks one clip deleted. The caller removes its file after the commit."""
    connection.execute(
        text("UPDATE voice_clips SET deleted_at = :now, updated_at = :now WHERE id = :id"), {"id": clip_id, "now": now}
    )


def lost_speech(connection: Connection) -> list[StoredClip]:
    """Returns every spoken clip that waits for a sound which no job makes any more, oldest first."""
    rows = connection.execute(
        text(
            f"{_CLIP_SELECT} AND source = 'synthesized' AND status = 'queued' AND NOT EXISTS (SELECT 1 "
            "FROM generation_jobs AS j WHERE j.id = voice_clips.job_id AND j.status IN ('queued', 'running')) "
            "ORDER BY id"
        )
    )
    return [_clip(row) for row in rows]


def get(connection: Connection, clip_id: str) -> StoredClip | None:
    """Returns the clip, or None when no live clip has that id."""
    row = connection.execute(text(f"{_CLIP_SELECT} AND id = :id"), {"id": clip_id}).first()
    return None if row is None else _clip(row)


def recording_of(connection: Connection, message_id: str) -> StoredClip | None:
    """Returns the recording of the voice note, or None for any other message and for a deleted note."""
    row = connection.execute(
        text(f"{_CLIP_SELECT} AND source = 'recorded' AND message_id = :id"), {"id": message_id}
    ).first()
    return None if row is None else _clip(row)


def is_note(connection: Connection, message_id: str) -> bool:
    """Tells whether the message was sent as a voice note, also once it is deleted."""
    found = connection.execute(
        text("SELECT 1 FROM voice_clips WHERE source = 'recorded' AND message_id = :id"), {"id": message_id}
    ).first()
    return found is not None


def waiting_recordings(connection: Connection) -> list[StoredClip]:
    """Returns every recording that still waits for its transcript, oldest first."""
    rows = connection.execute(text(f"{_CLIP_SELECT} AND source = 'recorded' AND status = 'queued' ORDER BY id"))
    return [_clip(row) for row in rows]


def set_job(connection: Connection, clip_id: str, job_id: str) -> None:
    """Names the job that now works on the clip, so an earlier one that ends late does not touch it."""
    connection.execute(
        text("UPDATE voice_clips SET job_id = :job_id WHERE id = :id"), {"id": clip_id, "job_id": job_id}
    )


def set_state(
    connection: Connection,
    clip_id: str,
    status: VoiceStatus,
    now: str,
    *,
    error_code: str | None = None,
    truncated: bool = False,
) -> None:
    """Moves the clip to `status` with its reason, and with whether the transcript lacks some of the recording."""
    connection.execute(
        text(
            "UPDATE voice_clips SET status = :status, error_code = :code, truncated = :truncated, updated_at = :now "
            "WHERE id = :id"
        ),
        {"id": clip_id, "status": status.value, "code": error_code, "truncated": int(truncated), "now": now},
    )


def delete_of_message(connection: Connection, message_id: str, now: str) -> list[str]:
    """Marks every clip of the message deleted and returns the paths of their files, which the caller removes after the
    commit."""
    live = "message_id = :id AND deleted_at IS NULL"
    paths = _files(connection, live, message_id)
    connection.execute(
        text(f"UPDATE voice_clips SET deleted_at = :now, updated_at = :now WHERE {live}"),
        {"id": message_id, "now": now},
    )
    return paths


def conversation_files(connection: Connection, conversation_id: str) -> list[str]:
    """Returns the file of every clip of the conversation, the deleted ones included, for a purge."""
    return _files(connection, "conversation_id = :id", conversation_id)


def character_files(connection: Connection, character_id: str) -> list[str]:
    """Returns the file of every clip of the character, the deleted ones included, for a purge."""
    return _files(connection, "character_id = :id", character_id)


def _files(connection: Connection, condition: str, key: str) -> list[str]:
    rows = connection.execute(
        text(f"SELECT file_path FROM voice_clips WHERE {condition} AND file_path IS NOT NULL ORDER BY id"),
        {"id": key},
    )
    return [row[0] for row in rows]


def live_ids(connection: Connection) -> set[str]:
    """Returns the ids of every clip that is not deleted."""
    return {row[0] for row in connection.execute(text("SELECT id FROM voice_clips WHERE deleted_at IS NULL"))}
