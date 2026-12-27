"""SQL of memory extraction: the messages of a window, the cursor, the runs, the memories and episodes a run shows and
writes, the changes the consistency rules make with their revisions, the reactivation of invalidated memories and
episodes by a re-evaluation, the tombstones that block a candidate, the extraction jobs of a member, and the chats that
went quiet before an extraction read them.

What a character remembers is its own, also in a group (ADR 0090): a function that reads or writes memories, episodes,
runs or the cursor takes the MemberKey of the character in its chat. Only the messages are common to the members.

Every function works on a connection the caller owns and never commits. Writers open that connection with the WRITE
option of lyrveil.persistence.database, so the service decides what one transaction holds: a run's memories, sources,
index rows, revisions, episodes, its own row and the cursor are written together or not at all.
"""

import json
from collections.abc import Sequence
from dataclasses import dataclass

from sqlalchemy import Connection, RowMapping, text

from lyrveil.domain.conversations import MemberKey
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.messages import Author, MessageStatus
from lyrveil.memory.consistency import KnownMemory, Tombstone, value_hash
from lyrveil.memory.window import Window, WindowMessage

_WINDOW_SELECT = """
SELECT m.id, m.seq, m.author, m.character_id, m.status, m.deleted_at, m.created_at, v.id AS variant_id, v.content,
       v.content_hash
FROM messages AS m LEFT JOIN message_variants AS v ON v.id = m.active_variant_id
"""
# The memories in use: those of the member that prompts use and the fingerprint index keeps unique.
_SHOWN_STATUSES = "('active', 'uncertain')"
# The memories a run shows: in use, and never an `identity_candidate`, which no prompt shows
# (docs/consistency-engine.md, Rules and enforcement).
_SHOWN = f"m.status IN {_SHOWN_STATUSES} AND m.kind <> 'identity_candidate'"
_KNOWN_COLUMNS = """
m.id, m.kind, m.content, m.subject_key, m.value_text, m.provenance, m.durability, m.status, m.importance,
m.locked, m.conflict_group_id, m.fingerprint, m.valid_from, m.created_at, m.updated_at,
(SELECT max(msg.seq) FROM memory_sources AS s JOIN messages AS msg ON msg.id = s.message_id WHERE s.memory_id = m.id)
AS source_max_seq
"""
_KNOWN_SELECT = f"SELECT {_KNOWN_COLUMNS} FROM memories AS m"
_OWN_MEMORIES = "m.conversation_id = :id AND m.character_id = :character_id"
# A source that still holds: its message is visible and shows the variant the source read. `src` is the source row and
# `msg` its message.
VALID_SOURCE = "msg.deleted_at IS NULL AND msg.active_variant_id = src.variant_id"


@dataclass(frozen=True)
class Run:
    """One row of `memory_extraction_runs`, as the pipeline needs it. `status` is running, completed, failed or
    superseded; `finished_at` (UTC text) is when it last ended, None while it runs."""

    id: str
    status: str
    attempt: int
    from_seq: int
    to_seq: int
    finished_at: str | None = None


@dataclass(frozen=True)
class RunTopic:
    """What the conversation was about in the window of a completed run: `topic` is the `current_topic` of its state
    update as the model wrote it, None when it gave none. The range and the hash are the window's."""

    from_seq: int
    to_seq: int
    window_hash: str
    topic: str | None


@dataclass(frozen=True)
class ShownMemory:
    """An existing memory a run shows to the model (as `E1`...). `status` is `active` or `uncertain`."""

    id: str
    content: str
    status: str


@dataclass(frozen=True)
class ShownEpisode:
    """A recent episode a run shows to the model (as `P1`...) or finds by fingerprint."""

    id: str
    title: str


@dataclass(frozen=True)
class NewMemory:
    """The columns of a conversation memory that extraction inserts, at version 1. `status` is `active` or
    `uncertain`, `superseded` (with `valid_to`) for history older than a memory in use, or `expired` for a temporary
    one a re-evaluation finds already past its expiry."""

    id: str
    character_id: str
    conversation_id: str
    kind: str
    content: str
    subject_key: str | None
    value_text: str | None
    provenance: str
    durability: str
    importance: int
    confidence: float
    valid_from: str
    expires_at: str | None
    fingerprint: str
    language: str
    status: str = "active"
    needs_review: bool = False
    conflict_group_id: str | None = None
    valid_to: str | None = None


@dataclass(frozen=True)
class NewEpisode:
    """The columns of an episode that extraction inserts. Status is `active`."""

    id: str
    character_id: str
    conversation_id: str
    title: str
    description: str
    occurred_at: str
    participants: Sequence[str]
    importance: int
    fingerprint: str


def _window_message(row: RowMapping) -> WindowMessage:
    return WindowMessage(
        message_id=row["id"],
        seq=row["seq"],
        author=Author(row["author"]),
        status=MessageStatus(row["status"]),
        deleted=row["deleted_at"] is not None,
        content=row["content"] or "",
        variant_id=row["variant_id"],
        content_hash=row["content_hash"],
        created_at=row["created_at"],
        character_id=row["character_id"],
    )


def _owner(member: MemberKey) -> dict[str, str]:
    return {"id": member.conversation_id, "character_id": member.character_id}


def cursor(connection: Connection, member: MemberKey) -> int:
    """Returns the member's `last_extracted_seq`, the seq of the last message its extraction has passed (0 before the
    first run). The member must exist."""
    value: int = connection.execute(
        text(
            "SELECT last_extracted_seq FROM conversation_members "
            "WHERE conversation_id = :id AND character_id = :character_id"
        ),
        _owner(member),
    ).scalar_one()
    return value


def advance_cursor(connection: Connection, member: MemberKey, to_seq: int) -> None:
    """Moves the member's `last_extracted_seq` to `to_seq` when that is further; it never moves back."""
    connection.execute(
        text(
            "UPDATE conversation_members SET last_extracted_seq = max(last_extracted_seq, :seq) "
            "WHERE conversation_id = :id AND character_id = :character_id"
        ),
        {**_owner(member), "seq": to_seq},
    )


def messages_after(
    connection: Connection, conversation_id: str, after_seq: int, *, limit: int, up_to_seq: int | None = None
) -> list[WindowMessage]:
    """Returns up to `limit` messages of the conversation with a seq above `after_seq` (and at most `up_to_seq` when
    given), in seq order and in any state, deleted included, each with its active variant."""
    clause = "" if up_to_seq is None else "AND m.seq <= :up_to"
    rows = (
        connection.execute(
            text(
                f"{_WINDOW_SELECT} WHERE m.conversation_id = :id AND m.seq > :after {clause} "
                "ORDER BY m.seq LIMIT :limit"
            ),
            {"id": conversation_id, "after": after_seq, "up_to": up_to_seq, "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_window_message(row) for row in rows]


def unread_messages(connection: Connection, member: MemberKey, limit: int) -> list[WindowMessage]:
    """Returns up to `limit` messages after the member's cursor, as `messages_after` does. For a member that left the
    chat they end with the last one written while it was there (ADR 0120)."""
    rows = (
        connection.execute(
            text(
                f"{_WINDOW_SELECT} JOIN conversation_members AS cm ON cm.conversation_id = m.conversation_id "
                "WHERE m.conversation_id = :id AND cm.character_id = :character_id AND m.seq > cm.last_extracted_seq "
                "AND (cm.left_seq IS NULL OR m.seq <= cm.left_seq) ORDER BY m.seq LIMIT :limit"
            ),
            {**_owner(member), "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_window_message(row) for row in rows]


def context_before(
    connection: Connection, conversation_id: str, before_seq: int, limit: int, *, after_seq: int = 0
) -> list[WindowMessage]:
    """Returns the newest `limit` messages below `before_seq` and above `after_seq` that a window could read (not
    deleted, not a system message, complete or interrupted, with text), oldest first."""
    rows = (
        connection.execute(
            text(
                f"{_WINDOW_SELECT} WHERE m.conversation_id = :id AND m.seq < :before AND m.seq > :after "
                "AND m.deleted_at IS NULL AND m.author != 'system' AND m.status IN ('complete', 'interrupted') "
                "AND v.content != '' ORDER BY m.seq DESC LIMIT :limit"
            ),
            {"id": conversation_id, "before": before_seq, "after": after_seq, "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_window_message(row) for row in reversed(rows)]


def find_run(
    connection: Connection, conversation_id: str, window_hash: str, prompt_version: str, schema_version: str
) -> Run | None:
    """Returns the run of this window under this prompt and schema, the idempotency key, or None."""
    row = (
        connection.execute(
            text(
                "SELECT id, status, attempt, from_seq, to_seq, finished_at FROM memory_extraction_runs "
                "WHERE conversation_id = :id AND window_hash = :hash AND prompt_version = :prompt "
                "AND schema_version = :schema"
            ),
            {"id": conversation_id, "hash": window_hash, "prompt": prompt_version, "schema": schema_version},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return Run(
        id=row["id"],
        status=row["status"],
        attempt=row["attempt"],
        from_seq=row["from_seq"],
        to_seq=row["to_seq"],
        finished_at=row["finished_at"],
    )


def run_topics(connection: Connection, member: MemberKey, oldest: int, newest: int, limit: int) -> list[RunTopic]:
    """Returns the topics of up to `limit` completed runs of the member whose window ends from seq `oldest` to
    `newest`, the last window first and, of the runs of one window, the last finished first."""
    rows = connection.execute(
        text(
            "SELECT from_seq, to_seq, window_hash, "
            "CASE WHEN json_valid(raw_output) THEN json_extract(raw_output, '$.state.current_topic') END AS topic "
            "FROM memory_extraction_runs WHERE conversation_id = :id AND character_id = :character_id "
            "AND status = 'completed' AND to_seq BETWEEN :oldest AND :newest "
            "ORDER BY to_seq DESC, finished_at DESC, id LIMIT :limit"
        ),
        {**_owner(member), "oldest": oldest, "newest": newest, "limit": limit},
    ).mappings()
    return [RunTopic(row["from_seq"], row["to_seq"], row["window_hash"], row["topic"]) for row in rows]


def insert_run(
    connection: Connection,
    *,
    run_id: str,
    member: MemberKey,
    window: Window,
    window_hash: str,
    prompt_version: str,
    schema_version: str,
    now: str,
) -> None:
    """Adds the `running` run of a window for the member, at attempt 1, under the key `window_hash`
    (lyrveil.memory.window.member_hash)."""
    connection.execute(
        text(
            "INSERT INTO memory_extraction_runs (id, conversation_id, character_id, from_seq, to_seq, window_hash, "
            "prompt_version, schema_version, status, attempt, created_at) VALUES (:id, :conversation_id, "
            ":character_id, :from_seq, :to_seq, :hash, :prompt, :schema, 'running', 1, :now)"
        ),
        {
            "id": run_id,
            "conversation_id": member.conversation_id,
            "character_id": member.character_id,
            "from_seq": window.from_seq,
            "to_seq": window.to_seq,
            "hash": window_hash,
            "prompt": prompt_version,
            "schema": schema_version,
            "now": now,
        },
    )


def restart_run(connection: Connection, run_id: str, window: Window) -> None:
    """Marks a failed, superseded or interrupted run `running` again for its next attempt, with the window's range
    (the same messages may now follow another cursor). The output and error of the previous attempt are cleared. A
    re-evaluation also restarts a run completed before the change that queued it."""
    connection.execute(
        text(
            "UPDATE memory_extraction_runs SET status = 'running', attempt = attempt + 1, from_seq = :from_seq, "
            "to_seq = :to_seq, raw_output = NULL, error_code = NULL, finished_at = NULL WHERE id = :id"
        ),
        {"id": run_id, "from_seq": window.from_seq, "to_seq": window.to_seq},
    )


def finish_run(
    connection: Connection, run_id: str, status: str, *, raw_output: str | None, error_code: str | None, now: str
) -> None:
    """Ends a run as `completed`, `failed` or `superseded`, with the model's text (kept locally for debugging) and the
    error code of a failure."""
    connection.execute(
        text(
            "UPDATE memory_extraction_runs SET status = :status, raw_output = :raw, error_code = :code, "
            "finished_at = :now WHERE id = :id"
        ),
        {"id": run_id, "status": status, "raw": raw_output, "code": error_code, "now": now},
    )


def _shown_memory(row: RowMapping) -> ShownMemory:
    return ShownMemory(id=row["id"], content=row["content"], status=row["status"])


def related_memories(connection: Connection, member: MemberKey, match: str, limit: int) -> list[ShownMemory]:
    """Returns up to `limit` memories of the member a run shows (active or uncertain, no `identity_candidate`)
    whose index row matches `match` (from lyrveil.memory.text.match_query), best match first."""
    rows = (
        connection.execute(
            text(
                "SELECT m.id, m.content, m.status FROM memory_fts JOIN memories AS m "
                f"ON m.id = memory_fts.memory_id WHERE memory_fts MATCH :match AND {_OWN_MEMORIES} "
                f"AND {_SHOWN} ORDER BY bm25(memory_fts, 0.0, 2.0, 1.0), m.id LIMIT :limit"
            ),
            {**_owner(member), "match": match, "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_shown_memory(row) for row in rows]


def recent_memories(connection: Connection, member: MemberKey, limit: int) -> list[ShownMemory]:
    """Returns up to `limit` memories of the member a run shows, the most recently changed first."""
    rows = (
        connection.execute(
            text(
                f"SELECT m.id, m.content, m.status FROM memories AS m WHERE {_OWN_MEMORIES} AND {_SHOWN} "
                "ORDER BY m.updated_at DESC, m.id DESC LIMIT :limit"
            ),
            {**_owner(member), "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_shown_memory(row) for row in rows]


def _known_memory(row: RowMapping) -> KnownMemory:
    return KnownMemory(
        id=row["id"],
        kind=row["kind"],
        content=row["content"],
        subject_key=row["subject_key"],
        value_text=row["value_text"],
        provenance=row["provenance"],
        durability=row["durability"],
        status=row["status"],
        importance=row["importance"],
        locked=bool(row["locked"]),
        conflict_group_id=row["conflict_group_id"],
        fingerprint=row["fingerprint"],
        source_max_seq=row["source_max_seq"],
        valid_from=row["valid_from"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def known_memory(connection: Connection, memory_id: str) -> KnownMemory | None:
    """Returns the memory as the consistency rules see it, in any status, or None when it does not exist."""
    row = connection.execute(text(f"{_KNOWN_SELECT} WHERE m.id = :id"), {"id": memory_id}).mappings().first()
    return None if row is None else _known_memory(row)


def known_by_fingerprint(connection: Connection, member: MemberKey, fingerprint: str) -> KnownMemory | None:
    """Returns the memory of the member in use (active or uncertain) with this fingerprint, the one the unique
    index allows, of any kind, or None."""
    row = (
        connection.execute(
            text(
                f"{_KNOWN_SELECT} WHERE {_OWN_MEMORIES} AND m.fingerprint = :fingerprint "
                f"AND m.status IN {_SHOWN_STATUSES}"
            ),
            {**_owner(member), "fingerprint": fingerprint},
        )
        .mappings()
        .first()
    )
    return None if row is None else _known_memory(row)


def similar_candidates(
    connection: Connection, member: MemberKey, kind: str, subject: str | None, match: str, limit: int
) -> list[KnownMemory]:
    """Returns up to `limit` memories of the member in use, of this kind and subject (both None counts as the
    same), whose index row matches `match`, best match first: the only memories that can be near duplicates, since
    those share most stems."""
    rows = (
        connection.execute(
            text(
                f"SELECT {_KNOWN_COLUMNS} FROM memory_fts JOIN memories AS m ON m.id = memory_fts.memory_id "
                f"WHERE memory_fts MATCH :match AND {_OWN_MEMORIES} AND m.kind = :kind "
                f"AND m.subject_key IS :subject AND m.status IN {_SHOWN_STATUSES} "
                "ORDER BY bm25(memory_fts, 0.0, 2.0, 1.0), m.id LIMIT :limit"
            ),
            {**_owner(member), "match": match, "kind": kind, "subject": subject, "limit": limit},
        )
        .mappings()
        .all()
    )
    return [_known_memory(row) for row in rows]


def subject_rivals(connection: Connection, member: MemberKey, subject: str) -> list[KnownMemory]:
    """Returns the active lasting memories of the member with this subject and a value, other than identity
    candidates: those guard 3 compares a new value with."""
    rows = (
        connection.execute(
            text(
                f"{_KNOWN_SELECT} WHERE {_OWN_MEMORIES} AND m.subject_key = :subject AND m.status = 'active' "
                "AND m.durability = 'lasting' AND m.value_text IS NOT NULL AND m.kind <> 'identity_candidate' "
                "ORDER BY m.created_at, m.id"
            ),
            {**_owner(member), "subject": subject},
        )
        .mappings()
        .all()
    )
    return [_known_memory(row) for row in rows]


def matching_tombstones(
    connection: Connection, member: MemberKey, fingerprint: str, subject: str | None, value_hash: str | None
) -> list[Tombstone]:
    """Returns the tombstones of the member that can block a candidate: those with its fingerprint,
    and those with its subject key and value hash. The comparison with the sources is `consistency.is_blocked`."""
    rows = (
        connection.execute(
            text(
                "SELECT fingerprint, subject_key, value_hash, source_hashes_json, source_max_seq "
                "FROM memory_tombstones WHERE character_id = :character_id AND conversation_id = :id "
                "AND (fingerprint = :fingerprint OR "
                "(subject_key IS NOT NULL AND subject_key IS :subject AND value_hash IS NOT NULL "
                "AND value_hash IS :value_hash))"
            ),
            {**_owner(member), "fingerprint": fingerprint, "subject": subject, "value_hash": value_hash},
        )
        .mappings()
        .all()
    )
    return [
        Tombstone(
            fingerprint=row["fingerprint"],
            subject_key=row["subject_key"],
            value_hash=row["value_hash"],
            source_hashes=frozenset(json.loads(row["source_hashes_json"])),
            source_max_seq=row["source_max_seq"],
        )
        for row in rows
    ]


def was_replaced(
    connection: Connection, member: MemberKey, fingerprint: str, subject: str | None, hashed_value: str | None
) -> bool:
    """Tells whether a `superseded` memory of the member has this fingerprint, or this subject key and value hash,
    as a tombstone matches."""
    rows = connection.execute(
        text(
            "SELECT fingerprint, value_text, language FROM memories WHERE conversation_id = :id "
            "AND character_id = :character_id AND status = 'superseded' AND (fingerprint = :fingerprint OR "
            "(subject_key IS NOT NULL AND subject_key IS :subject AND value_text IS NOT NULL))"
        ),
        {**_owner(member), "fingerprint": fingerprint, "subject": subject},
    ).mappings()
    return any(
        row["fingerprint"] == fingerprint
        or (hashed_value is not None and value_hash(row["value_text"], row["language"]) == hashed_value)
        for row in rows
    )


def insert_memory(connection: Connection, memory: NewMemory, now: str) -> None:
    """Adds a conversation memory at version 1 with the status of `memory`. Its sources and index row are the
    caller's to add."""
    connection.execute(
        text(
            "INSERT INTO memories (id, character_id, scope, conversation_id, kind, content, subject_key, value_text, "
            "provenance, durability, status, importance, confidence, needs_review, valid_from, valid_to, expires_at, "
            "conflict_group_id, fingerprint, language, created_at, updated_at) VALUES (:id, :character_id, "
            "'conversation', :conversation_id, :kind, :content, :subject_key, :value_text, :provenance, :durability, "
            ":status, :importance, :confidence, :needs_review, :valid_from, :valid_to, :expires_at, "
            ":conflict_group_id, :fingerprint, :language, :now, :now)"
        ),
        {
            "id": memory.id,
            "character_id": memory.character_id,
            "conversation_id": memory.conversation_id,
            "kind": memory.kind,
            "content": memory.content,
            "subject_key": memory.subject_key,
            "value_text": memory.value_text,
            "provenance": memory.provenance,
            "durability": memory.durability,
            "status": memory.status,
            "importance": memory.importance,
            "confidence": memory.confidence,
            "needs_review": int(memory.needs_review),
            "valid_from": memory.valid_from,
            "valid_to": memory.valid_to,
            "expires_at": memory.expires_at,
            "conflict_group_id": memory.conflict_group_id,
            "fingerprint": memory.fingerprint,
            "language": memory.language,
            "now": now,
        },
    )


def raise_memory_importance(connection: Connection, memory_id: str, importance: int) -> None:
    """Raises the memory's importance to `importance` when that is higher; its version stays, as for a duplicate, and so
    does `updated_at`, or the character's own repetition would make the memory as recent as one the user says again."""
    connection.execute(
        text("UPDATE memories SET importance = :importance WHERE id = :id AND importance < :importance"),
        {"id": memory_id, "importance": importance},
    )


def revise(connection: Connection, memory_id: str, *, actor: str, reason: str, run_id: str | None, now: str) -> None:
    """Appends the memory's row as it is now to `memory_revisions`, under its current version, and moves the memory
    to the next version. The caller changes the row right after, in the same transaction. `actor` is `extraction`,
    `user` or `consistency`."""
    row = connection.execute(text("SELECT * FROM memories WHERE id = :id"), {"id": memory_id}).mappings().one()
    connection.execute(
        text(
            "INSERT INTO memory_revisions (id, memory_id, version, snapshot_json, actor, reason, run_id, created_at) "
            "VALUES (:id, :memory_id, :version, :snapshot, :actor, :reason, :run_id, :now)"
        ),
        {
            "id": new_id(),
            "memory_id": memory_id,
            "version": row["version"],
            "snapshot": json.dumps(dict(row), ensure_ascii=False),
            "actor": actor,
            "reason": reason,
            "run_id": run_id,
            "now": now,
        },
    )
    connection.execute(
        text("UPDATE memories SET version = version + 1, updated_at = :now WHERE id = :id"),
        {"id": memory_id, "now": now},
    )


def repeat_memory(
    connection: Connection,
    memory_id: str,
    *,
    importance: int,
    valid_from: str | None,
    expires_at: str | None,
    reason: str,
    run_id: str,
    now: str,
) -> None:
    """Records a revision by `extraction` and sets the importance of a memory the user said again. `valid_from`
    replaces its date unless None, and its expiry only moves forward, to `expires_at`. Its text and status stay."""
    revise(connection, memory_id, actor="extraction", reason=reason, run_id=run_id, now=now)
    connection.execute(
        text(
            "UPDATE memories SET importance = :importance, valid_from = coalesce(:valid_from, valid_from), "
            "expires_at = coalesce(max(expires_at, :expires_at), expires_at, :expires_at) WHERE id = :id"
        ),
        {"id": memory_id, "importance": importance, "valid_from": valid_from, "expires_at": expires_at},
    )


def supersede_memory(
    connection: Connection, memory_id: str, *, valid_to: str, reason: str, run_id: str | None, now: str
) -> None:
    """Records a revision and marks the memory `superseded`, valid until `valid_to`. Its sources stay. Call
    link_superseded once the memory that replaces it exists."""
    revise(connection, memory_id, actor="extraction", reason=reason, run_id=run_id, now=now)
    connection.execute(
        text("UPDATE memories SET status = 'superseded', valid_to = :valid_to WHERE id = :id"),
        {"id": memory_id, "valid_to": valid_to},
    )


def link_superseded(connection: Connection, memory_ids: Sequence[str], replacement_id: str) -> None:
    """Points each superseded memory at the memory that replaced it; part of the change supersede_memory recorded."""
    for memory_id in memory_ids:
        connection.execute(
            text("UPDATE memories SET superseded_by_id = :replacement WHERE id = :id"),
            {"id": memory_id, "replacement": replacement_id},
        )


def join_conflict(
    connection: Connection,
    memory_id: str,
    group_id: str,
    *,
    uncertain: bool,
    reason: str,
    run_id: str | None,
    now: str,
) -> None:
    """Records a revision and puts the memory in the conflict group, `uncertain` when asked, otherwise with its status
    kept."""
    revise(connection, memory_id, actor="extraction", reason=reason, run_id=run_id, now=now)
    connection.execute(
        text(
            "UPDATE memories SET conflict_group_id = :group_id, "
            "status = CASE WHEN :uncertain THEN 'uncertain' ELSE status END WHERE id = :id"
        ),
        {"id": memory_id, "group_id": group_id, "uncertain": int(uncertain)},
    )


def expire_memories(connection: Connection, member: MemberKey, reason: str, now: str) -> list[str]:
    """Marks `expired`, each with a revision by `consistency`, the temporary memories of the member in use whose
    `expires_at` is at or before `now`, and returns their ids."""
    expired = list(
        connection.execute(
            text(
                "SELECT id FROM memories WHERE conversation_id = :id AND character_id = :character_id "
                f"AND durability = 'temporary' AND status IN {_SHOWN_STATUSES} AND expires_at <= :now ORDER BY id"
            ),
            {**_owner(member), "now": now},
        ).scalars()
    )
    for memory_id in expired:
        revise(connection, memory_id, actor="consistency", reason=reason, run_id=None, now=now)
        connection.execute(text("UPDATE memories SET status = 'expired' WHERE id = :id"), {"id": memory_id})
    return expired


def add_memory_sources(connection: Connection, memory_id: str, sources: Sequence[WindowMessage]) -> int:
    """Records each message, with its active variant and that variant's content hash, as a source of the memory, and
    returns how many were new; a source already recorded is kept as it is."""
    added = 0
    for source in sources:
        result = connection.execute(
            text(
                "INSERT OR IGNORE INTO memory_sources (memory_id, message_id, variant_id, content_hash) "
                "VALUES (:memory_id, :message_id, :variant_id, :content_hash)"
            ),
            {
                "memory_id": memory_id,
                "message_id": source.message_id,
                "variant_id": source.variant_id,
                "content_hash": source.content_hash,
            },
        )
        added += result.rowcount
    return added


def invalidated_by_fingerprint(connection: Connection, member: MemberKey, fingerprint: str) -> str | None:
    """Returns the id of the member's `invalidated` memory with this fingerprint, the most recently changed one
    when there are several, or None."""
    found: str | None = connection.execute(
        text(
            "SELECT id FROM memories WHERE character_id = :character_id AND conversation_id = :id "
            "AND fingerprint = :fingerprint AND status = 'invalidated' ORDER BY updated_at DESC, id DESC LIMIT 1"
        ),
        {**_owner(member), "fingerprint": fingerprint},
    ).scalar()
    return found


def reactivate_memory(
    connection: Connection,
    memory_id: str,
    memory: NewMemory,
    *,
    superseded_by_id: str | None,
    reason: str,
    run_id: str,
    now: str,
) -> None:
    """Records a revision by `extraction` with `reason` and brings an invalidated memory back with the status,
    provenance, confidence, review flag, conflict group, durability, expiry and `valid_to` of `memory`, the new
    reading of the same fact; its importance only rises. Its text, subject and fingerprint stay. The caller drops its
    stale sources, adds the new ones and refreshes its index row in the same transaction."""
    revise(connection, memory_id, actor="extraction", reason=reason, run_id=run_id, now=now)
    connection.execute(
        text(
            "UPDATE memories SET status = :status, provenance = :provenance, confidence = :confidence, "
            "needs_review = :needs_review, conflict_group_id = :conflict_group_id, durability = :durability, "
            "expires_at = :expires_at, valid_to = :valid_to, superseded_by_id = :superseded_by_id, "
            "importance = max(importance, :importance) WHERE id = :id"
        ),
        {
            "id": memory_id,
            "status": memory.status,
            "provenance": memory.provenance,
            "confidence": memory.confidence,
            "needs_review": int(memory.needs_review),
            "conflict_group_id": memory.conflict_group_id,
            "durability": memory.durability,
            "expires_at": memory.expires_at,
            "valid_to": memory.valid_to,
            "superseded_by_id": superseded_by_id,
            "importance": memory.importance,
        },
    )


def drop_stale_memory_sources(connection: Connection, memory_id: str) -> int:
    """Removes the memory's sources that no longer hold (their message is deleted or shows another variant) and
    returns how many it removed."""
    result = connection.execute(
        text(
            "DELETE FROM memory_sources WHERE memory_id = :id AND NOT EXISTS (SELECT 1 FROM messages AS msg "
            "WHERE msg.id = memory_sources.message_id AND msg.deleted_at IS NULL "
            "AND msg.active_variant_id = memory_sources.variant_id)"
        ),
        {"id": memory_id},
    )
    return int(result.rowcount)


def recent_episodes(connection: Connection, member: MemberKey, limit: int) -> list[ShownEpisode]:
    """Returns up to `limit` active episodes of the member, the most recent first."""
    rows = (
        connection.execute(
            text(
                "SELECT id, title FROM episodic_memories WHERE conversation_id = :id AND character_id = :character_id "
                "AND status = 'active' ORDER BY occurred_at DESC, id DESC LIMIT :limit"
            ),
            {**_owner(member), "limit": limit},
        )
        .mappings()
        .all()
    )
    return [ShownEpisode(id=row["id"], title=row["title"]) for row in rows]


def find_episode_by_fingerprint(connection: Connection, member: MemberKey, fingerprint: str) -> ShownEpisode | None:
    """Returns the active episode of the member with this fingerprint, the one the unique index allows, or None."""
    row = (
        connection.execute(
            text(
                "SELECT id, title FROM episodic_memories WHERE conversation_id = :id AND character_id = :character_id "
                "AND fingerprint = :fingerprint AND status = 'active'"
            ),
            {**_owner(member), "fingerprint": fingerprint},
        )
        .mappings()
        .first()
    )
    return None if row is None else ShownEpisode(id=row["id"], title=row["title"])


def invalidated_episode_by_fingerprint(connection: Connection, member: MemberKey, fingerprint: str) -> str | None:
    """Returns the id of the member's `invalidated` episode with this fingerprint, the most recently changed one
    when there are several, or None."""
    found: str | None = connection.execute(
        text(
            "SELECT id FROM episodic_memories WHERE conversation_id = :id AND character_id = :character_id "
            "AND fingerprint = :fingerprint AND status = 'invalidated' ORDER BY updated_at DESC, id DESC LIMIT 1"
        ),
        {**_owner(member), "fingerprint": fingerprint},
    ).scalar()
    return found


def reactivate_episode(connection: Connection, episode_id: str, importance: int, now: str) -> None:
    """Makes an invalidated episode `active` again; its importance only rises, its text stays. The caller drops its
    stale sources and adds the new ones in the same transaction."""
    connection.execute(
        text(
            "UPDATE episodic_memories SET status = 'active', importance = max(importance, :importance), "
            "updated_at = :now WHERE id = :id"
        ),
        {"id": episode_id, "importance": importance, "now": now},
    )


def drop_stale_episode_sources(connection: Connection, episode_id: str) -> int:
    """Removes the episode's sources that no longer hold and returns how many it removed."""
    result = connection.execute(
        text(
            "DELETE FROM episodic_sources WHERE episode_id = :id AND NOT EXISTS (SELECT 1 FROM messages AS msg "
            "WHERE msg.id = episodic_sources.message_id AND msg.deleted_at IS NULL "
            "AND msg.active_variant_id = episodic_sources.variant_id)"
        ),
        {"id": episode_id},
    )
    return int(result.rowcount)


def insert_episode(connection: Connection, episode: NewEpisode, now: str) -> None:
    """Adds an active episode. Its sources, links and index row are the caller's to add."""
    connection.execute(
        text(
            "INSERT INTO episodic_memories (id, character_id, conversation_id, title, description, occurred_at, "
            "participants_json, importance, fingerprint, created_at, updated_at) VALUES (:id, :character_id, "
            ":conversation_id, :title, :description, :occurred_at, :participants, :importance, :fingerprint, :now, "
            ":now)"
        ),
        {
            "id": episode.id,
            "character_id": episode.character_id,
            "conversation_id": episode.conversation_id,
            "title": episode.title,
            "description": episode.description,
            "occurred_at": episode.occurred_at,
            "participants": json.dumps(list(episode.participants), ensure_ascii=False),
            "importance": episode.importance,
            "fingerprint": episode.fingerprint,
            "now": now,
        },
    )


def add_episode_sources(connection: Connection, episode_id: str, sources: Sequence[WindowMessage]) -> int:
    """Records each message, with its active variant and content hash, as a source of the episode, and returns how
    many were new."""
    added = 0
    for source in sources:
        result = connection.execute(
            text(
                "INSERT OR IGNORE INTO episodic_sources (episode_id, message_id, variant_id, content_hash) "
                "VALUES (:episode_id, :message_id, :variant_id, :content_hash)"
            ),
            {
                "episode_id": episode_id,
                "message_id": source.message_id,
                "variant_id": source.variant_id,
                "content_hash": source.content_hash,
            },
        )
        added += result.rowcount
    return added


def link_episodes(connection: Connection, from_episode_id: str, to_episode_id: str, relation: str) -> None:
    """Links two different episodes; a link already stored is kept."""
    connection.execute(
        text(
            "INSERT OR IGNORE INTO episode_links (from_episode_id, to_episode_id, relation) VALUES (:a, :b, :relation)"
        ),
        {"a": from_episode_id, "b": to_episode_id, "relation": relation},
    )


def has_active_extraction_job(connection: Connection, member: MemberKey, exclude_job_id: str | None) -> bool:
    """Tells whether a `memory_extraction` job of the member is queued or running, other than `exclude_job_id`."""
    return (
        connection.execute(
            text(
                "SELECT 1 FROM generation_jobs WHERE kind = 'memory_extraction' AND conversation_id = :id "
                "AND character_id = :character_id AND status IN ('queued', 'running') "
                "AND (:exclude IS NULL OR id != :exclude) LIMIT 1"
            ),
            {**_owner(member), "exclude": exclude_job_id},
        ).first()
        is not None
    )


def quiet_members(
    connection: Connection, quiet_before: str, *, least: int, least_when_left: int
) -> list[tuple[MemberKey, bool]]:
    """Returns the members of the chats whose last message is not after `quiet_before` (UTC text) that have at least
    `least` message numbers after their cursor, and whether each has left: for one that did the numbers end where it
    left, and `least_when_left` of them are enough. Those of the chat that went quiet last come first, each chat's in
    their order. The caller reads the messages: a number can belong to a deleted, failed or pending one.

    Leaves out deleted chats, members with an extraction queued or running, and members for whom one that began after
    the last message failed or was cancelled: it had its attempts, and the next message starts another. Archived chats
    count, because the chats that share their memories read theirs. Returns none while an image is asked for or drawn,
    since a text job that waits there makes the scheduler cut a batch of images and load the models once more.
    """
    rows = connection.execute(
        text(
            "SELECT c.id, cm.character_id, cm.left_seq IS NOT NULL FROM conversations AS c "
            "JOIN conversation_members AS cm ON cm.conversation_id = c.id WHERE c.status != 'deleted' "
            "AND c.last_message_at <= :quiet_before "
            "AND coalesce(cm.left_seq, c.next_seq - 1) - cm.last_extracted_seq "
            ">= CASE WHEN cm.left_seq IS NULL THEN :least ELSE :least_when_left END "
            "AND NOT EXISTS (SELECT 1 FROM generation_jobs AS i WHERE i.kind = 'image_request' "
            "AND i.status IN ('queued', 'running')) "
            "AND NOT EXISTS (SELECT 1 FROM generation_jobs AS j WHERE j.kind = 'memory_extraction' "
            "AND j.conversation_id = c.id AND j.character_id = cm.character_id "
            "AND (j.status IN ('queued', 'running') "
            "OR (j.status IN ('failed', 'cancelled') AND j.created_at >= c.last_message_at))) "
            "ORDER BY c.last_message_at DESC, c.id DESC, cm.position"
        ),
        {"quiet_before": quiet_before, "least": least, "least_when_left": least_when_left},
    )
    return [(MemberKey(conversation_id, character_id), bool(left)) for conversation_id, character_id, left in rows]
