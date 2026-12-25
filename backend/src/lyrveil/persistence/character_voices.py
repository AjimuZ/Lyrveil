"""SQL of the `character_voices` table: the voice each character speaks with (docs/data-model.md, character_voices).

The table is append-only: a change of voice is a new row with the next number, and a trigger refuses every update. The
current voice is the row with the highest number. Every function works on a connection that the caller owns, and never
commits.
"""

from dataclasses import dataclass

from sqlalchemy import Connection, text

from lyrveil.domain.identifiers import new_id
from lyrveil.ports.speech_runtime import SpeechVoice
from lyrveil.voice.catalog import CharacterVoice, VoiceChoice, VoiceModel

_CURRENT = "v.version_no = (SELECT max(n.version_no) FROM character_voices AS n WHERE n.character_id = v.character_id)"


@dataclass(frozen=True)
class VoiceUser:
    """A character that speaks with a voice now."""

    character_id: str
    name: str
    voice: SpeechVoice


def current(connection: Connection, character_id: str) -> CharacterVoice | None:
    """Returns the voice of the character, or None while it has none."""
    row = connection.execute(
        text(
            "SELECT v.voice, v.speed, v.steps, v.seed, v.engine, v.model_sha256, v.chosen_by, v.version_no, "
            f"v.created_at FROM character_voices AS v WHERE v.character_id = :id AND {_CURRENT}"
        ),
        {"id": character_id},
    ).first()
    if row is None:
        return None
    return CharacterVoice(
        voice=row.voice,
        speed=row.speed,
        steps=row.steps,
        seed=row.seed,
        model=VoiceModel(row.engine, row.model_sha256),
        chosen_by=row.chosen_by,
        version_no=row.version_no,
        created_at=row.created_at,
    )


def other_users(connection: Connection, character_id: str) -> list[VoiceUser]:
    """Returns the voice of every other character that has one, archived characters included, since one can come back
    with its voice. The oldest choice comes first."""
    rows = connection.execute(
        text(
            "SELECT v.character_id, v.voice, c.first_name, c.last_name FROM character_voices AS v "
            f"JOIN characters AS c ON c.id = v.character_id WHERE v.character_id <> :id AND {_CURRENT} "
            "ORDER BY v.created_at, v.character_id"
        ),
        {"id": character_id},
    )
    return [
        VoiceUser(row.character_id, f"{row.first_name} {row.last_name}" if row.last_name else row.first_name, row.voice)
        for row in rows
    ]


def append(
    connection: Connection,
    character_id: str,
    *,
    voice: SpeechVoice,
    speed: float,
    steps: int,
    seed: int,
    model: VoiceModel,
    chosen_by: VoiceChoice,
    now: str,
) -> CharacterVoice:
    """Makes `voice` the one the character speaks with from now on, and returns it. Requires a write transaction, so two
    choices never get the same number."""
    before = current(connection, character_id)
    chosen = CharacterVoice(
        voice=voice,
        speed=speed,
        steps=steps,
        seed=seed,
        model=model,
        chosen_by=chosen_by,
        version_no=1 if before is None else before.version_no + 1,
        created_at=now,
    )
    connection.execute(
        text(
            "INSERT INTO character_voices (id, character_id, version_no, voice, engine, model_sha256, speed, steps, "
            "seed, chosen_by, created_at) VALUES (:id, :character_id, :version_no, :voice, :engine, :sha256, :speed, "
            ":steps, :seed, :chosen_by, :now)"
        ),
        {
            "id": new_id(),
            "character_id": character_id,
            "version_no": chosen.version_no,
            "voice": voice,
            "engine": model.id,
            "sha256": model.sha256,
            "speed": speed,
            "steps": steps,
            "seed": seed,
            "chosen_by": chosen_by,
            "now": now,
        },
    )
    return chosen
