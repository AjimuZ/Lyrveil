"""SQL of the portraits of cards that are not saved yet (ADR 0109): the `image_request` jobs that name no character and
whose payload says `portrait`.

Every function works on a connection the caller owns and never commits.
"""

from sqlalchemy import Connection, text

_UNSAVED = "kind = 'image_request' AND character_id IS NULL AND json_extract(payload_json, '$.purpose') = 'portrait'"
# What the payload of a kept portrait becomes: the job of an avatar, without the look and the prompts.
_KEPT_PAYLOAD = '{"purpose":"avatar"}'


def give_to_character(connection: Connection, job_id: str, character_id: str) -> bool:
    """Makes the completed portrait `job_id` the avatar job of the character and empties its payload, whose look and
    prompts are the character's now. Returns False, writing nothing, when no completed portrait has that id."""
    updated = connection.execute(
        text(
            "UPDATE generation_jobs SET character_id = :character_id, payload_json = :payload "
            f"WHERE id = :id AND status = 'completed' AND {_UNSAVED}"
        ),
        {"id": job_id, "character_id": character_id, "payload": _KEPT_PAYLOAD},
    )
    return updated.rowcount == 1


def ended_before(connection: Connection, moment: str) -> list[str]:
    """Returns the ids of the portraits that completed, failed or were cancelled before `moment`, a UTC text."""
    rows = connection.execute(
        text(f"SELECT id FROM generation_jobs WHERE {_UNSAVED} AND finished_at < :moment ORDER BY finished_at, id"),
        {"moment": moment},
    )
    return [row[0] for row in rows]


def remove(connection: Connection, job_id: str) -> None:
    """Deletes the job of a portrait, with the look and the prompts it holds, unless it is running."""
    connection.execute(
        text(f"DELETE FROM generation_jobs WHERE id = :id AND status != 'running' AND {_UNSAVED}"), {"id": job_id}
    )
