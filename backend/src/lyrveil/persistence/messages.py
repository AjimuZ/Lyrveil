"""SQL of the `messages` and `message_variants` tables, and the conversation counters a new message moves.

Every function works on a connection the caller owns and never commits. Writers open that connection with the WRITE
option of lyrveil.persistence.database, so the service decides what one transaction holds.
"""

import json

from sqlalchemy import Connection, RowMapping, text

from lyrveil.domain.conversations import MemberKey
from lyrveil.domain.messages import Author, Message, MessageStatus, Variant, VariantSource, VariantStatus
from lyrveil.persistence.voice import MESSAGE_VOICE, voice_of

# The simulated read state (docs/frontend.md, screen 2): a user message is `read` once the character has started
# answering after it, that is when a later character message is streaming, complete or interrupted. Until then it
# keeps the stored `sent`. Deriving it means an edit, a deletion or a regenerated reply never leaves a stale mark.
# `job_id` is the job that produces a message still pending, so the chat can stop it, also after a reload. The job of a
# sound is never that one: the text it speaks is already there.
_MESSAGE_SELECT = f"""
SELECT m.id, m.conversation_id, m.seq, m.client_message_id, m.author, m.character_id, m.kind, m.status,
       CASE WHEN m.author = 'user' AND m.status = 'complete' AND EXISTS (
              SELECT 1 FROM messages AS r WHERE r.conversation_id = m.conversation_id AND r.author = 'character'
                AND r.seq > m.seq AND r.deleted_at IS NULL AND r.status IN ('streaming', 'complete', 'interrupted'))
            THEN 'read' ELSE m.read_state END AS read_state,
       m.active_variant_id, m.content, m.edited_at, m.deleted_at, m.created_at,
       (SELECT count(*) FROM message_variants AS v WHERE v.message_id = m.id) AS variant_count,
       (SELECT v.image_id FROM message_variants AS v JOIN generated_images AS g ON g.id = v.image_id
         WHERE v.id = m.active_variant_id AND g.deleted_at IS NULL) AS image_id,
       CASE WHEN m.status IN ('queued', 'streaming') THEN
         (SELECT j.id FROM generation_jobs AS j WHERE j.message_id = m.id AND j.status IN ('queued', 'running')
           AND j.kind <> 'voice_synthesis' ORDER BY j.created_at DESC, j.id DESC LIMIT 1) END AS job_id,
       {MESSAGE_VOICE} AS voice_json
FROM messages AS m
"""
_SPEECH_KINDS = "('voice_transcription', 'voice_synthesis')"
_VARIANT_SELECT = "SELECT id, message_id, variant_no, content, source, status, created_at FROM message_variants"


def _message(row: RowMapping) -> Message:
    return Message(
        id=row["id"],
        conversation_id=row["conversation_id"],
        seq=row["seq"],
        client_message_id=row["client_message_id"],
        author=Author(row["author"]),
        kind=row["kind"],
        status=MessageStatus(row["status"]),
        read_state=row["read_state"],
        active_variant_id=row["active_variant_id"],
        content=row["content"],
        variant_count=row["variant_count"],
        edited_at=row["edited_at"],
        deleted_at=row["deleted_at"],
        created_at=row["created_at"],
        image_id=row["image_id"],
        job_id=row["job_id"],
        voice=voice_of(row["voice_json"]),
        character_id=row["character_id"],
    )


def _variant(row: RowMapping) -> Variant:
    return Variant(
        id=row["id"],
        message_id=row["message_id"],
        variant_no=row["variant_no"],
        content=row["content"],
        source=VariantSource(row["source"]),
        status=VariantStatus(row["status"]),
        created_at=row["created_at"],
    )


def take_seq(connection: Connection, conversation_id: str, now: str) -> int:
    """Returns the conversation's next message number and moves its counter and `last_message_at` past it.

    Requires a write transaction, so two senders never get the same number. The conversation must exist.
    """
    seq: int = connection.execute(
        text("SELECT next_seq FROM conversations WHERE id = :id"), {"id": conversation_id}
    ).scalar_one()
    connection.execute(
        text("UPDATE conversations SET next_seq = :next, last_message_at = :now, updated_at = :now WHERE id = :id"),
        {"next": seq + 1, "now": now, "id": conversation_id},
    )
    return seq


def insert_message(
    connection: Connection,
    *,
    message_id: str,
    conversation_id: str,
    seq: int,
    client_message_id: str | None,
    author: Author,
    character_id: str | None,
    status: MessageStatus,
    read_state: str | None,
    content: str,
    now: str,
    scheduled_event_id: str | None = None,
) -> None:
    """Adds a text message with no active variant yet. `character_id` is the member of the chat that writes it, None for
    the user and the system; raises ValueError when it does not agree with `author`. `scheduled_event_id` marks a
    proactive message."""
    if (author is Author.CHARACTER) is (character_id is None):
        raise ValueError("a message of a character, and no other, names the character that wrote it")
    connection.execute(
        text(
            "INSERT INTO messages (id, conversation_id, seq, client_message_id, author, character_id, kind, status, "
            "read_state, content, scheduled_event_id, created_at) VALUES (:id, :conversation_id, :seq, "
            ":client_message_id, :author, :character_id, 'text', :status, :read_state, :content, "
            ":scheduled_event_id, :now)"
        ),
        {
            "id": message_id,
            "conversation_id": conversation_id,
            "seq": seq,
            "client_message_id": client_message_id,
            "author": author.value,
            "character_id": character_id,
            "status": status.value,
            "read_state": read_state,
            "content": content,
            "scheduled_event_id": scheduled_event_id,
            "now": now,
        },
    )


def insert_variant(
    connection: Connection,
    *,
    variant_id: str,
    message_id: str,
    content: str,
    content_hash: str,
    source: VariantSource,
    status: VariantStatus,
    now: str,
) -> int:
    """Adds a variant numbered after the message's last one and returns its number."""
    variant_no: int = connection.execute(
        text("SELECT coalesce(max(variant_no), 0) + 1 FROM message_variants WHERE message_id = :id"),
        {"id": message_id},
    ).scalar_one()
    connection.execute(
        text(
            "INSERT INTO message_variants (id, message_id, variant_no, content, content_hash, source, status, "
            "created_at) VALUES (:id, :message_id, :variant_no, :content, :content_hash, :source, :status, :now)"
        ),
        {
            "id": variant_id,
            "message_id": message_id,
            "variant_no": variant_no,
            "content": content,
            "content_hash": content_hash,
            "source": source.value,
            "status": status.value,
            "now": now,
        },
    )
    return variant_no


def update_message(connection: Connection, message_id: str, **columns: object) -> None:
    """Sets the given columns of the message. Column names come from the service, never from a request."""
    assignments = ", ".join(f"{name} = :{name}" for name in columns)
    connection.execute(text(f"UPDATE messages SET {assignments} WHERE id = :id"), {**columns, "id": message_id})


def update_variant(connection: Connection, variant_id: str, **columns: object) -> None:
    """Sets the given columns of the variant. Column names come from the service, never from a request."""
    assignments = ", ".join(f"{name} = :{name}" for name in columns)
    connection.execute(text(f"UPDATE message_variants SET {assignments} WHERE id = :id"), {**columns, "id": variant_id})


def get_message(connection: Connection, message_id: str) -> Message | None:
    """Returns the message in any state, deleted included, or None when no row has that id."""
    row = connection.execute(text(f"{_MESSAGE_SELECT} WHERE m.id = :id"), {"id": message_id}).mappings().first()
    return None if row is None else _message(row)


def find_by_client_id(connection: Connection, conversation_id: str, client_message_id: str) -> Message | None:
    """Returns the message the conversation stored for `client_message_id`, or None."""
    row = (
        connection.execute(
            text(f"{_MESSAGE_SELECT} WHERE m.conversation_id = :conversation_id AND m.client_message_id = :client_id"),
            {"conversation_id": conversation_id, "client_id": client_message_id},
        )
        .mappings()
        .first()
    )
    return None if row is None else _message(row)


def find_by_seq(connection: Connection, conversation_id: str, seq: int) -> Message | None:
    """Returns the message with that number in the conversation, deleted included, or None."""
    row = (
        connection.execute(
            text(f"{_MESSAGE_SELECT} WHERE m.conversation_id = :conversation_id AND m.seq = :seq"),
            {"conversation_id": conversation_id, "seq": seq},
        )
        .mappings()
        .first()
    )
    return None if row is None else _message(row)


def replies_to(connection: Connection, conversation_id: str, seq: int) -> list[Message]:
    """Returns the replies that follow the user's message numbered `seq`, in order: the first message of the character
    after it and, in a group, the first of each member until the user writes again after one of them. Between a message
    and its replies stand only the messages that joined them later (ADR 0100), and the replies removed before they
    began, which end nothing. A deleted reply is left out, unless every one is: then the first is returned. [] when no
    character wrote after it."""
    rows = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.seq IN (SELECT min(f.seq) FROM messages AS f "
                "WHERE f.conversation_id = :id AND f.author = 'character' AND f.seq > :seq GROUP BY f.character_id) "
                "AND NOT EXISTS (SELECT 1 FROM messages AS c JOIN messages AS u ON u.conversation_id = :id "
                "AND u.author = 'user' AND u.deleted_at IS NULL AND u.status != 'failed' AND u.seq > c.seq "
                "AND u.seq < m.seq WHERE c.conversation_id = :id AND c.author = 'character' AND c.seq > :seq "
                "AND NOT (c.deleted_at IS NOT NULL AND c.status = 'queued')) ORDER BY m.seq"
            ),
            {"id": conversation_id, "seq": seq},
        )
        .mappings()
        .all()
    )
    replies = [_message(row) for row in rows]
    return [reply for reply in replies if reply.deleted_at is None] or replies[:1]


def pending_replies(connection: Connection, conversation_id: str, after_seq: int) -> list[Message]:
    """Returns the texts of characters numbered above `after_seq` that are still being produced and are not deleted, in
    order."""
    rows = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.author = 'character' AND m.kind = 'text' "
                "AND m.deleted_at IS NULL AND m.status IN ('queued', 'streaming') AND m.seq > :seq ORDER BY m.seq"
            ),
            {"id": conversation_id, "seq": after_seq},
        )
        .mappings()
        .all()
    )
    return [_message(row) for row in rows]


def round_opener(connection: Connection, conversation_id: str) -> str | None:
    """Returns the member that answered the user's newest message first, or None when nobody has, as before the user's
    first message: what a scenario opens with answers nobody. A deleted message and a voice note without its
    transcript, which nobody read, do not count."""
    member: str | None = connection.execute(
        text(
            "SELECT m.character_id FROM messages AS m WHERE m.conversation_id = :id AND m.deleted_at IS NULL "
            "AND m.author = 'character' AND m.seq > (SELECT max(u.seq) FROM messages AS u "
            "WHERE u.conversation_id = :id AND u.author = 'user' AND u.deleted_at IS NULL AND u.status != 'failed') "
            "ORDER BY m.seq LIMIT 1"
        ),
        {"id": conversation_id},
    ).scalar_one_or_none()
    return member


def last_written(connection: Connection, conversation_id: str) -> dict[str, int]:
    """Returns the number of the last message of each character that has written in the chat, or is writing now, under
    its id. A message that is deleted, that failed or that still waits does not count."""
    rows = connection.execute(
        text(
            "SELECT m.character_id, max(m.seq) FROM messages AS m WHERE m.conversation_id = :id "
            "AND m.author = 'character' AND m.deleted_at IS NULL "
            "AND m.status IN ('streaming', 'complete', 'interrupted') GROUP BY m.character_id"
        ),
        {"id": conversation_id},
    )
    return {row[0]: row[1] for row in rows}


def last_character_seq(connection: Connection, conversation_id: str, before_seq: int) -> int:
    """Returns the number of the newest character message below `before_seq` that is not deleted, whatever its kind and
    status, or 0 when there is none."""
    seq: int = connection.execute(
        text(
            "SELECT coalesce(max(m.seq), 0) FROM messages AS m WHERE m.conversation_id = :id AND m.deleted_at IS NULL "
            "AND m.author = 'character' AND m.seq < :before_seq"
        ),
        {"id": conversation_id, "before_seq": before_seq},
    ).scalar_one()
    return seq


def last_answer_seq(connection: Connection, conversation_id: str, before_seq: int) -> int:
    """Returns the number of the newest character message below `before_seq`, deleted since or not, or 0 when there is
    none. A reply that was removed before it began does not count: it answered nothing."""
    seq: int = connection.execute(
        text(
            "SELECT coalesce(max(m.seq), 0) FROM messages AS m WHERE m.conversation_id = :id AND m.seq < :before_seq "
            "AND m.author = 'character' AND NOT (m.deleted_at IS NOT NULL AND m.status = 'queued')"
        ),
        {"id": conversation_id, "before_seq": before_seq},
    ).scalar_one()
    return seq


def answered_texts(connection: Connection, reply: Message) -> list[str]:
    """Returns the texts of the user's messages that `reply` answers, oldest first: those after the character's message
    before it, neither deleted nor failed. In a group the other members that answered them before `reply` are passed
    over, so every reply of a round answers the same messages."""
    rows = connection.execute(
        text(
            "SELECT m.content FROM messages AS m WHERE m.conversation_id = :id AND m.author = 'user' "
            "AND m.deleted_at IS NULL AND m.status != 'failed' AND m.seq < :seq AND m.seq > (SELECT "
            "coalesce(max(c.seq), 0) FROM messages AS c WHERE c.conversation_id = :id AND c.author = 'character' "
            "AND c.deleted_at IS NULL AND c.seq < :seq AND (c.character_id IS :member OR EXISTS (SELECT 1 "
            "FROM messages AS u WHERE u.conversation_id = :id AND u.author = 'user' AND u.deleted_at IS NULL "
            "AND u.status != 'failed' AND u.seq > c.seq AND u.seq < :seq))) ORDER BY m.seq"
        ),
        {"id": reply.conversation_id, "seq": reply.seq, "member": reply.character_id},
    )
    return [row[0] for row in rows]


def answers_from(connection: Connection, reply: Message) -> int:
    """Returns the number after which the messages of the user are still for `reply` to answer: that of the message its
    member wrote before it, deleted or not, or of a photo sent since, which answers for the whole group. 0 when there is
    neither."""
    seq: int = connection.execute(
        text(
            "SELECT coalesce(max(c.seq), 0) FROM messages AS c WHERE c.conversation_id = :id AND c.seq < :seq "
            "AND c.author = 'character' AND (c.character_id = :member OR c.kind != 'text')"
        ),
        {"id": reply.conversation_id, "seq": reply.seq, "member": reply.character_id},
    ).scalar_one()
    return seq


def is_removed_after(connection: Connection, conversation_id: str, seq: int) -> bool:
    """Tells whether a message numbered above `seq` was deleted."""
    found: int = connection.execute(
        text(
            "SELECT EXISTS (SELECT 1 FROM messages AS m WHERE m.conversation_id = :id AND m.seq > :seq "
            "AND m.deleted_at IS NOT NULL)"
        ),
        {"id": conversation_id, "seq": seq},
    ).scalar_one()
    return bool(found)


def user_messages(connection: Connection, conversation_id: str, after_seq: int, before_seq: int) -> list[Message]:
    """Returns the messages of the user between the two numbers, both excluded, that are neither deleted nor failed,
    oldest first. A voice note that waits for its transcript is among them, with an empty text."""
    rows = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.author = 'user' AND m.deleted_at IS NULL "
                "AND m.status != 'failed' AND m.seq > :after_seq AND m.seq < :before_seq ORDER BY m.seq"
            ),
            {"id": conversation_id, "after_seq": after_seq, "before_seq": before_seq},
        )
        .mappings()
        .all()
    )
    return [_message(row) for row in rows]


def newest_user_message(connection: Connection, conversation_id: str) -> Message | None:
    """Returns the newest message of the user that is neither deleted nor failed, or None when there is none. It may be
    a voice note that waits for its transcript, with an empty text."""
    row = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.author = 'user' AND m.deleted_at IS NULL "
                "AND m.status != 'failed' ORDER BY m.seq DESC LIMIT 1"
            ),
            {"id": conversation_id},
        )
        .mappings()
        .first()
    )
    return None if row is None else _message(row)


def is_note_waiting(connection: Connection, conversation_id: str) -> bool:
    """Tells whether a voice note of the user, not deleted, waits for its transcript."""
    row = connection.execute(
        text(
            "SELECT 1 FROM messages AS m WHERE m.conversation_id = :id AND m.author = 'user' "
            "AND m.deleted_at IS NULL AND m.status IN ('queued', 'streaming') LIMIT 1"
        ),
        {"id": conversation_id},
    ).first()
    return row is not None


def is_producing(connection: Connection, conversation_id: str) -> bool:
    """Tells whether a message of the conversation, not deleted, is still to come: a reply or a photo that waits or is
    being made, or a voice note without its transcript."""
    row = connection.execute(
        text(
            "SELECT 1 FROM messages AS m WHERE m.conversation_id = :id AND m.deleted_at IS NULL "
            "AND m.status IN ('queued', 'streaming') LIMIT 1"
        ),
        {"id": conversation_id},
    ).first()
    return row is not None


def count_replies_after(connection: Connection, conversation_id: str, seq: int) -> int:
    """Returns how many messages of characters numbered above `seq` a prompt holds, or will hold: those that
    `prompt_messages` selects, and those that are still being produced."""
    count: int = connection.execute(
        text(
            "SELECT count(*) FROM messages AS m WHERE m.conversation_id = :id AND m.author = 'character' "
            "AND m.deleted_at IS NULL AND m.seq > :seq AND (m.status IN ('queued', 'streaming') "
            "OR (m.status IN ('complete', 'interrupted') AND m.content != ''))"
        ),
        {"id": conversation_id, "seq": seq},
    ).scalar_one()
    return count


def has_turn_after(connection: Connection, conversation_id: str, seq: int, turn: str) -> bool:
    """Tells whether a message of a character numbered above `seq` has a version whose record says `turn`
    (lyrveil.services.generation_record). A deleted message counts as well."""
    row = connection.execute(
        text(
            "SELECT 1 FROM messages AS m JOIN message_variants AS v ON v.message_id = m.id "
            "WHERE m.conversation_id = :id AND m.author = 'character' AND m.seq > :seq "
            "AND json_extract(v.generation_params_json, '$.turn') = :turn LIMIT 1"
        ),
        {"id": conversation_id, "seq": seq, "turn": turn},
    ).first()
    return row is not None


def message_of_job(connection: Connection, idempotency_key: str) -> Message | None:
    """Returns the message, deleted included, of the job stored under `idempotency_key`, or None."""
    row = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.id = (SELECT k.message_id FROM generation_jobs AS k "
                "WHERE k.idempotency_key = :key)"
            ),
            {"key": idempotency_key},
        )
        .mappings()
        .first()
    )
    return None if row is None else _message(row)


def last_visible(connection: Connection, conversation_id: str) -> Message | None:
    """Returns the newest message that is not deleted, or None when the conversation has none."""
    row = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.deleted_at IS NULL ORDER BY m.seq DESC LIMIT 1"
            ),
            {"id": conversation_id},
        )
        .mappings()
        .first()
    )
    return None if row is None else _message(row)


def page(connection: Connection, conversation_id: str, before_seq: int | None, limit: int) -> list[Message]:
    """Returns up to `limit` messages that are not deleted and have `seq` below `before_seq` (all when None), newest
    first."""
    clause = "" if before_seq is None else "AND m.seq < :before_seq"
    rows = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.deleted_at IS NULL {clause} "
                "ORDER BY m.seq DESC LIMIT :limit"
            ),
            {"id": conversation_id, "before_seq": before_seq, "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_message(row) for row in rows]


def finished_after(connection: Connection, conversation_id: str, after_seq: int, limit: int) -> list[Message]:
    """Returns up to `limit` of the first messages above `after_seq` that the user can read, oldest first: not deleted,
    and `complete` or `interrupted`, or sent by the user, such as a voice note without a transcript."""
    rows = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.deleted_at IS NULL AND m.seq > :after_seq "
                "AND (m.author = 'user' OR m.status IN ('complete', 'interrupted')) ORDER BY m.seq LIMIT :limit"
            ),
            {"id": conversation_id, "after_seq": after_seq, "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_message(row) for row in rows]


def prompt_messages(connection: Connection, conversation_id: str, before_seq: int, limit: int) -> list[Message]:
    """Returns up to `limit` of the newest messages below `before_seq` that a prompt may read, oldest first: not
    deleted, with text, and `complete` or `interrupted`, so a failed or unfinished reply never enters a prompt."""
    rows = (
        connection.execute(
            text(
                f"{_MESSAGE_SELECT} WHERE m.conversation_id = :id AND m.deleted_at IS NULL AND m.seq < :before_seq "
                "AND m.content != '' AND m.status IN ('complete', 'interrupted') ORDER BY m.seq DESC LIMIT :limit"
            ),
            {"id": conversation_id, "before_seq": before_seq, "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_message(row) for row in reversed(rows)]


def newest_user_texts(connection: Connection, conversation_id: str, limit: int) -> list[str]:
    """Returns the texts of up to `limit` of the user's newest messages, newest first: not deleted and with text."""
    rows = connection.execute(
        text(
            "SELECT m.content FROM messages AS m WHERE m.conversation_id = :id AND m.deleted_at IS NULL "
            "AND m.author = 'user' AND m.content != '' ORDER BY m.seq DESC LIMIT :limit"
        ),
        {"id": conversation_id, "limit": limit},
    )
    return [row[0] for row in rows]


def reply_checks(connection: Connection, member: MemberKey, before_seq: int, limit: int) -> list[str | None]:
    """Returns the `checks_json` of the active variants of up to `limit` of the newest replies of `member` below
    `before_seq` that a prompt may read (as `prompt_messages` selects them), oldest first. None stands for a reply whose
    variant recorded no checks, such as one written before the reply checks existed."""
    rows = connection.execute(
        text(
            "SELECT v.checks_json FROM messages AS m LEFT JOIN message_variants AS v ON v.id = m.active_variant_id "
            "WHERE m.conversation_id = :id AND m.deleted_at IS NULL AND m.seq < :before_seq "
            "AND m.character_id = :character_id AND m.content != '' AND m.status IN ('complete', 'interrupted') "
            "ORDER BY m.seq DESC LIMIT :limit"
        ),
        {
            "id": member.conversation_id,
            "character_id": member.character_id,
            "before_seq": before_seq,
            "limit": limit,
        },
    ).all()
    return [row[0] for row in reversed(rows)]


def streaming_messages(connection: Connection) -> list[Message]:
    """Returns every message whose status is `streaming`, in id order."""
    rows = connection.execute(text(f"{_MESSAGE_SELECT} WHERE m.status = 'streaming' ORDER BY m.id")).mappings().all()
    return [_message(row) for row in rows]


def running_reply_jobs(connection: Connection, message_id: str) -> list[str]:
    """Returns the ids of the running `chat_reply` and `chat_regenerate` jobs of the message, in id order."""
    rows = connection.execute(
        text(
            "SELECT id FROM generation_jobs WHERE message_id = :id AND status = 'running' "
            "AND kind IN ('chat_reply', 'chat_regenerate') ORDER BY id"
        ),
        {"id": message_id},
    ).all()
    return [row[0] for row in rows]


def reply_job_ending(connection: Connection, message_id: str) -> bool:
    """Tells whether a `chat_reply` job of the message has ended or was asked to stop."""
    return (
        connection.execute(
            text(
                "SELECT 1 FROM generation_jobs WHERE message_id = :id AND kind = 'chat_reply' "
                "AND (status NOT IN ('queued', 'running') OR cancel_requested_at IS NOT NULL) LIMIT 1"
            ),
            {"id": message_id},
        ).first()
        is not None
    )


def is_spontaneous(connection: Connection, message_id: str) -> bool:
    """Tells whether the character sent the message on its own (docs/scheduler.md), and not as a reply."""
    found = connection.execute(
        text("SELECT 1 FROM messages WHERE id = :id AND scheduled_event_id IS NOT NULL"), {"id": message_id}
    ).first()
    return found is not None


def get_variant(connection: Connection, variant_id: str) -> Variant | None:
    """Returns the variant, or None when no row has that id."""
    row = connection.execute(text(f"{_VARIANT_SELECT} WHERE id = :id"), {"id": variant_id}).mappings().first()
    return None if row is None else _variant(row)


def generation_params(connection: Connection, variant_id: str) -> dict[str, object]:
    """Returns the decoded `generation_params_json` of the variant (lyrveil.services.generation_record), empty when it
    has none."""
    stored = connection.execute(
        text("SELECT generation_params_json FROM message_variants WHERE id = :id"), {"id": variant_id}
    ).scalar_one_or_none()
    params: dict[str, object] = {} if stored is None else json.loads(stored)
    return params


def list_variants(connection: Connection, message_id: str) -> list[Variant]:
    """Returns every variant of the message in `variant_no` order."""
    rows = (
        connection.execute(text(f"{_VARIANT_SELECT} WHERE message_id = :id ORDER BY variant_no"), {"id": message_id})
        .mappings()
        .all()
    )
    return [_variant(row) for row in rows]


def job_exists(connection: Connection, idempotency_key: str) -> bool:
    """Tells whether a job was stored under `idempotency_key`."""
    return (
        connection.execute(
            text("SELECT 1 FROM generation_jobs WHERE idempotency_key = :key"), {"key": idempotency_key}
        ).first()
        is not None
    )


def queue_position(connection: Connection, job_id: str) -> int:
    """Returns how many queued and running jobs run no later than the job (itself included), in the queue's own
    order: priority, then age, then id. 0 when the job is not queued or running. The speech jobs have a worker of their
    own (lyrveil.jobs.policy.Lane), so they are counted apart from all the others."""
    position: int = connection.execute(
        text(
            "SELECT count(*) FROM generation_jobs AS j, generation_jobs AS me "
            "WHERE me.id = :id AND me.status IN ('queued', 'running') AND j.status IN ('queued', 'running') "
            f"AND (j.kind IN {_SPEECH_KINDS}) = (me.kind IN {_SPEECH_KINDS}) "
            "AND (j.priority < me.priority OR (j.priority = me.priority AND (j.created_at < me.created_at "
            "OR (j.created_at = me.created_at AND j.id <= me.id))))"
        ),
        {"id": job_id},
    ).scalar_one()
    return position
