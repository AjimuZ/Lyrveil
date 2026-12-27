"""SQL of the `conversations` table and the character columns a conversation reads.

Every function works on a connection the caller owns and never commits. Writers open that connection with the WRITE
option of lyrveil.persistence.database, so the service decides what one transaction holds.
"""

import json
from collections.abc import Sequence

from sqlalchemy import Connection, RowMapping, bindparam, text

from lyrveil.domain.characters import CharacterProfile
from lyrveil.domain.conversations import (
    PREVIEW_CHARS,
    Activity,
    CharacterRef,
    Conversation,
    ConversationStatus,
    LastMessage,
    Member,
)
from lyrveil.persistence.voice import HAS_SOUND

# A message the user can read: not deleted and finished. Queued, streaming and failed replies are not read yet, while a
# message of the user is there as soon as it is sent, also a voice note without its transcript.
_FINISHED = (
    "m.conversation_id = c.id AND m.deleted_at IS NULL "
    "AND (m.author = 'user' OR m.status IN ('complete', 'interrupted'))"
)
# Of the replies that wait: the newest one being produced, else the first that will be.
_NOW_WRITING = "m.status != 'streaming', CASE m.status WHEN 'streaming' THEN -m.seq ELSE m.seq END"
# The characters of the chat and those that left it, with their primary pictures, in no order: `_members` sorts them.
_MEMBERS = """
(SELECT json_group_array(json_object('position', cm.position, 'id', cm.character_id, 'first_name', mc.first_name,
        'last_name', mc.last_name, 'joined', cm.joined_seq, 'left', cm.left_seq,
        'avatar', (SELECT a.id FROM character_assets AS a
         WHERE a.character_id = cm.character_id AND a.kind = 'avatar' AND a.is_primary = 1 AND a.deleted_at IS NULL
         LIMIT 1)))
 FROM conversation_members AS cm JOIN characters AS mc ON mc.id = cm.character_id WHERE cm.conversation_id = c.id)
"""
_SELECT = f"""
SELECT c.id, c.character_id, ch.first_name, ch.last_name, c.title, c.language, ch.primary_language, c.status,
       c.pinned_at, c.shares_memory, c.next_seq, c.last_read_seq, c.last_message_at, c.created_at, c.updated_at,
       c.deleted_at, c.scenario_id, json_extract(c.scenario_snapshot_json, '$.title') AS scenario_title,
       c.persona_id, c.persona_note, c.debug_mode, c.voice_replies, c.group_reply_mode, c.group_cross_replies,
       json_extract(c.proactive_json, '$.enabled') IS 1 AS proactive_enabled,
       (SELECT p.name FROM user_personas AS p WHERE p.id = c.persona_id) AS persona_name,
       {_MEMBERS} AS members_json,
       (SELECT a.id FROM character_assets AS a
        WHERE a.character_id = c.character_id AND a.kind = 'avatar' AND a.is_primary = 1 AND a.deleted_at IS NULL
        LIMIT 1) AS avatar_asset_id,
       (SELECT count(*) FROM messages AS m
        WHERE {_FINISHED} AND m.author = 'character' AND m.seq > c.last_read_seq) AS unread_count,
       (SELECT json_object('author', m.author, 'kind', m.kind, 'text', substr(m.content, 1, {PREVIEW_CHARS + 1}),
                           'voice', {HAS_SOUND}, 'member', m.character_id)
        FROM messages AS m WHERE {_FINISHED} ORDER BY m.seq DESC LIMIT 1) AS last_message_json,
       (SELECT json_object('kind', m.kind, 'status', m.status, 'member', m.character_id, 'voice',
                           (SELECT json_extract(v.generation_params_json, '$.voice') FROM message_variants AS v
                            WHERE v.id = m.active_variant_id))
        FROM messages AS m
        WHERE m.conversation_id = c.id AND m.deleted_at IS NULL AND m.author = 'character'
          AND m.status IN ('queued', 'streaming') ORDER BY {_NOW_WRITING} LIMIT 1) AS pending_json
FROM conversations AS c JOIN characters AS ch ON ch.id = c.character_id
"""
# Pinned chats first (newest pin first), then by the latest activity; a chat with no message counts from its creation.
_ORDER = "ORDER BY c.pinned_at IS NULL, c.pinned_at DESC, COALESCE(c.last_message_at, c.created_at) DESC, c.id DESC"


def _display_name(first_name: str, last_name: str | None) -> str:
    return first_name if not last_name else f"{first_name} {last_name}"


def _members(raw: str) -> tuple[Member, ...]:
    """Returns who is in the chat and who was, by position."""
    rows = sorted(json.loads(raw), key=lambda row: int(row["position"]))
    return tuple(
        Member(
            character_id=row["id"],
            first_name=row["first_name"],
            name=_display_name(row["first_name"], row["last_name"]),
            avatar_asset_id=row["avatar"],
            position=row["position"],
            joined_seq=row["joined"],
            left_seq=row["left"],
        )
        for row in rows
    )


def _last_message(raw: str | None) -> LastMessage | None:
    if raw is None:
        return None
    fields = json.loads(raw)
    text_value: str = fields["text"]
    if len(text_value) > PREVIEW_CHARS:
        text_value = text_value[:PREVIEW_CHARS].rstrip() + "…"
    return LastMessage(
        author=fields["author"],
        kind=fields["kind"],
        text=text_value,
        voice=bool(fields["voice"]),
        character_id=fields["member"],
    )


def _activity(raw: str | None) -> Activity | None:
    """A queued reply is `queued`; one being produced is `drawing` for an image and `typing` otherwise."""
    if raw is None:
        return None
    fields = json.loads(raw)
    if fields["status"] == "queued":
        return Activity.QUEUED
    return Activity.DRAWING if fields["kind"] == "image" else Activity.TYPING


def _active_member(raw: str | None) -> str | None:
    """Returns the member that `_activity` is about."""
    member: str | None = None if raw is None else json.loads(raw)["member"]
    return member


def _recording(raw: str | None) -> bool:
    """Tells whether the reply being written is marked as a voice message (lyrveil.services.generation_record)."""
    if raw is None:
        return False
    fields = json.loads(raw)
    return fields["status"] == "streaming" and bool(fields["voice"])


def _conversation(row: RowMapping) -> Conversation:
    everyone = _members(row["members_json"])
    cross_replies = row["group_cross_replies"]
    return Conversation(
        id=row["id"],
        character_id=row["character_id"],
        character_name=_display_name(row["first_name"], row["last_name"]),
        title=row["title"],
        language=row["language"],
        effective_language=row["language"] or row["primary_language"],
        status=ConversationStatus(row["status"]),
        pinned_at=row["pinned_at"],
        shares_memory=bool(row["shares_memory"]),
        unread_count=row["unread_count"],
        last_message_at=row["last_message_at"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        deleted_at=row["deleted_at"],
        avatar_asset_id=row["avatar_asset_id"],
        scenario_id=row["scenario_id"],
        scenario_title=row["scenario_title"],
        last_message=_last_message(row["last_message_json"]),
        activity=_activity(row["pending_json"]),
        activity_character_id=_active_member(row["pending_json"]),
        recording=_recording(row["pending_json"]),
        persona_id=row["persona_id"],
        persona_name=row["persona_name"],
        persona_note=row["persona_note"],
        debug_mode=bool(row["debug_mode"]),
        proactive_enabled=bool(row["proactive_enabled"]),
        voice_replies=row["voice_replies"],
        members=tuple(member for member in everyone if member.left_seq is None),
        past_members=tuple(member for member in everyone if member.left_seq is not None),
        group_reply_mode=row["group_reply_mode"],
        group_cross_replies=None if cross_replies is None else bool(cross_replies),
    )


def find_character(connection: Connection, character_id: str) -> CharacterRef | None:
    """Returns the character, or None when no row has that id."""
    row = (
        connection.execute(
            text("SELECT id, first_name, last_name, primary_language, status FROM characters WHERE id = :id"),
            {"id": character_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return CharacterRef(
        id=row["id"],
        first_name=row["first_name"],
        name=_display_name(row["first_name"], row["last_name"]),
        primary_language=row["primary_language"],
        active=row["status"] == "active",
    )


def find_profile(connection: Connection, character_id: str) -> CharacterProfile | None:
    """Returns the card fields of the reply prompt, or None when no character has that id."""
    row = (
        connection.execute(
            text(
                "SELECT id, first_name, last_name, age, grammatical_gender, narrative_identity, occupation, setting, "
                "biography, primary_language FROM characters WHERE id = :id"
            ),
            {"id": character_id},
        )
        .mappings()
        .first()
    )
    if row is None:
        return None
    return CharacterProfile(
        id=row["id"],
        first_name=row["first_name"],
        last_name=row["last_name"],
        age=row["age"],
        grammatical_gender=row["grammatical_gender"],
        narrative_identity=row["narrative_identity"],
        occupation=row["occupation"],
        setting=row["setting"],
        biography=row["biography"],
        primary_language=row["primary_language"],
    )


def insert(
    connection: Connection,
    *,
    conversation_id: str,
    character_id: str,
    title: str,
    language: str | None,
    shares_memory: bool,
    now: str,
    scenario_id: str | None = None,
    scenario_snapshot: dict[str, object] | None = None,
    persona_id: str | None = None,
    persona_note: str = "",
) -> None:
    """Adds an active conversation with `next_seq` 1 and every cursor at 0. A conversation that starts from a scenario
    stores its id and `scenario_snapshot`, the copy that later edits of the scenario never change.

    The conversation stores `persona_id` and `persona_note` (ADR 0048); the service has already checked that the
    persona exists and is active. Without a `persona_id` it takes the default persona, which revision 0020 creates, so
    the column stays set. The `conversations_persona_fixed` trigger refuses any later change of `persona_id`."""
    connection.execute(
        text(
            "INSERT INTO conversations (id, character_id, scenario_id, scenario_snapshot_json, title, language, "
            "shares_memory, persona_id, persona_note, created_at, updated_at) VALUES (:id, :character_id, "
            ":scenario_id, :snapshot, :title, :language, :shares_memory, "
            "COALESCE(:persona_id, (SELECT id FROM user_personas WHERE is_default = 1)), :persona_note, :now, :now)"
        ),
        {
            "id": conversation_id,
            "character_id": character_id,
            "scenario_id": scenario_id,
            "snapshot": None if scenario_snapshot is None else json.dumps(scenario_snapshot, ensure_ascii=False),
            "title": title,
            "language": language,
            "shares_memory": int(shares_memory),
            "persona_id": persona_id,
            "persona_note": persona_note,
            "now": now,
        },
    )


def add_members(connection: Connection, conversation_id: str, character_ids: Sequence[str]) -> None:
    """Puts the characters in a new conversation after its first one, which `insert` adds, in this order (ADR 0090)."""
    for position, character_id in enumerate(character_ids, start=1):
        connection.execute(
            text("INSERT INTO conversation_members (conversation_id, character_id, position) VALUES (:id, :who, :at)"),
            {"id": conversation_id, "who": character_id, "at": position},
        )


def add_member(connection: Connection, conversation_id: str, character_id: str) -> bool:
    """Puts the character in the running conversation, in the next free place, and returns True. It comes after the last
    message, and its extraction cursor with it: it never remembers what was written before (ADR 0120).

    One that left comes back only while nothing was written since: its removal is then undone and its row is as before.
    One that was there for no message has no row, and comes like a new one.
    Returns False, changing nothing, when something was, and for a character that is there."""
    row = connection.execute(
        text(
            "INSERT INTO conversation_members (conversation_id, character_id, position, last_extracted_seq, "
            "joined_seq) SELECT c.id, :who, (SELECT max(cm.position) + 1 FROM conversation_members AS cm "
            "WHERE cm.conversation_id = c.id), c.next_seq - 1, c.next_seq - 1 FROM conversations AS c WHERE c.id = :id "
            "ON CONFLICT (conversation_id, character_id) DO UPDATE SET left_seq = NULL "
            "WHERE conversation_members.left_seq = excluded.joined_seq RETURNING position"
        ),
        {"id": conversation_id, "who": character_id},
    ).first()
    return row is not None


def remove_member(connection: Connection, conversation_id: str, character_id: str) -> None:
    """Takes the character out of the conversation after its last message (ADR 0120). Its row stays, and with it its
    messages, its memories and its place, unless it was there for no message (`_forget_who_was_never_there`)."""
    connection.execute(
        text(
            "UPDATE conversation_members SET left_seq = (SELECT c.next_seq - 1 FROM conversations AS c "
            "WHERE c.id = :id) WHERE conversation_id = :id AND character_id = :who AND left_seq IS NULL"
        ),
        {"id": conversation_id, "who": character_id},
    )
    _forget_who_was_never_there(connection, conversation_id)


def leave_before(connection: Connection, conversation_id: str, seq: int) -> None:
    """Moves whoever has left the conversation after the message number `seq` to before it, because that message is
    being written now: a new version, or a reply sent again, has the number of a time when they were still there
    (ADR 0120). A character that was also there for a later message, which the chat still shows, keeps its place."""
    connection.execute(
        text(
            "UPDATE conversation_members SET left_seq = :seq - 1 WHERE conversation_id = :id AND left_seq >= :seq "
            "AND joined_seq < :seq AND NOT EXISTS (SELECT 1 FROM messages AS m WHERE m.conversation_id = :id "
            "AND m.seq > :seq AND m.seq <= conversation_members.left_seq AND m.deleted_at IS NULL "
            "AND m.status NOT IN ('queued', 'streaming', 'failed'))"
        ),
        {"id": conversation_id, "seq": seq},
    )
    _forget_who_was_never_there(connection, conversation_id)


def _forget_who_was_never_there(connection: Connection, conversation_id: str) -> None:
    """Deletes the rows of the characters that left the conversation without having been there for any message, so that
    one added by mistake is in nothing: no prompt names it, and the conversation does not go when it is deleted for
    good. A row stays while something of the character is in the conversation: a message, also one that the chat no
    longer shows, or what it read or remembers there, such as a memory that the user wrote for it."""
    owned = " ".join(
        f"AND NOT EXISTS (SELECT 1 FROM {table} AS own WHERE own.conversation_id = :id "
        "AND own.character_id = conversation_members.character_id)"
        for table in ("messages", "memories", "memory_extraction_runs")
    )
    connection.execute(
        text(f"DELETE FROM conversation_members WHERE conversation_id = :id AND left_seq = joined_seq {owned}"),
        {"id": conversation_id},
    )


def get(connection: Connection, conversation_id: str) -> Conversation | None:
    """Returns the conversation in any status, or None when no row has that id."""
    row = connection.execute(text(f"{_SELECT} WHERE c.id = :id"), {"id": conversation_id}).mappings().first()
    return None if row is None else _conversation(row)


def list_all(
    connection: Connection,
    status: ConversationStatus,
    character_id: str | None,
    match: str | None = None,
    world_id: str | None = None,
    *,
    include_past: bool = False,
) -> list[Conversation]:
    """Returns the conversations in `status`, optionally those with one character among their members, in list order:
    pinned first, then by activity. Without a `character_id` the conversations with an archived member are left out,
    because archiving a character hides them with it, groups included; asking for one character's conversations lists
    them whatever its status. A character that left a group is no member of it, and `include_past` lists its groups all
    the same: it keeps what it remembers of them.

    A `match` (from lyrveil.persistence.search.match_query) keeps the conversations whose title matches or that hold a
    message, not deleted, that matches. A `world_id` keeps those of one world (ADR 0118): it is linked to the
    conversation or to one of its members, whatever the status of the world.
    """
    clause = "WHERE c.status = :status" + (
        " AND NOT EXISTS (SELECT 1 FROM conversation_members AS cm JOIN characters AS mc ON mc.id = cm.character_id"
        " WHERE cm.conversation_id = c.id AND cm.left_seq IS NULL AND mc.status <> 'active')"
        if character_id is None
        else " AND c.id IN (SELECT conversation_id FROM conversation_members WHERE character_id = :character_id"
        f"{'' if include_past else ' AND left_seq IS NULL'})"
    )
    if match is not None:
        clause += (
            " AND (c.id IN (SELECT conversation_id FROM conversation_fts WHERE conversation_fts MATCH :match)"
            " OR c.id IN (SELECT m.conversation_id FROM messages AS m WHERE m.deleted_at IS NULL AND m.id IN"
            " (SELECT message_id FROM message_fts WHERE message_fts MATCH :match)))"
        )
    if world_id is not None:
        # The links that persistence.lore.reply_books reads for a reply, of any member of a group.
        clause += (
            " AND (c.id IN (SELECT conversation_id FROM lore_links"
            " WHERE book_id = :world_id AND conversation_id IS NOT NULL)"
            " OR c.id IN (SELECT wm.conversation_id FROM lore_links AS wl"
            " JOIN conversation_members AS wm ON wm.character_id = wl.character_id AND wm.left_seq IS NULL"
            " WHERE wl.book_id = :world_id))"
        )
    params = {"status": status.value, "character_id": character_id, "match": match, "world_id": world_id}
    rows = connection.execute(text(f"{_SELECT} {clause} {_ORDER}"), params).mappings().all()
    return [_conversation(row) for row in rows]


def ids_by_character(connection: Connection) -> list[str]:
    """Returns every conversation that is not deleted, whatever its status and its character's: by the character's name,
    then from the oldest to the newest."""
    rows = connection.execute(
        text(
            "SELECT c.id FROM conversations AS c JOIN characters AS ch ON ch.id = c.character_id "
            "WHERE c.status != :deleted ORDER BY ch.first_name, ch.last_name, ch.id, c.created_at, c.id"
        ),
        {"deleted": ConversationStatus.DELETED.value},
    )
    return [row[0] for row in rows]


def groups_of(connection: Connection, character_id: str) -> list[str]:
    """Returns the groups the character is in or was in, the oldest first, whatever their status: its messages stay in
    those that it left."""
    rows = connection.execute(
        text(
            "SELECT c.id FROM conversations AS c JOIN conversation_members AS cm ON cm.conversation_id = c.id "
            "WHERE cm.character_id = :id AND EXISTS (SELECT 1 FROM conversation_members AS other "
            "WHERE other.conversation_id = c.id AND other.position > 0) ORDER BY c.created_at, c.id"
        ),
        {"id": character_id},
    )
    return [row[0] for row in rows]


def mark_read(connection: Connection, conversation_id: str, up_to_seq: int) -> None:
    """Moves `last_read_seq` forward to `up_to_seq`, never past the last message number taken and never back. It does
    not touch `updated_at`: reading is not activity."""
    connection.execute(
        text("UPDATE conversations SET last_read_seq = MAX(last_read_seq, MIN(:up_to, next_seq - 1)) WHERE id = :id"),
        {"up_to": up_to_seq, "id": conversation_id},
    )


def update(connection: Connection, conversation_id: str, now: str, **columns: object) -> None:
    """Sets the given columns of the conversation, none at all included, and its `updated_at`. Column names come from
    the service, never from a request."""
    assignments = "".join(f"{name} = :{name}, " for name in columns)
    connection.execute(
        text(f"UPDATE conversations SET {assignments}updated_at = :now WHERE id = :id"),
        {**columns, "now": now, "id": conversation_id},
    )


def titled_by_names(connection: Connection, character_id: str) -> list[str]:
    """Returns the conversations, in any status, that the character is in now and whose title is the one that they have
    until the user gives them another (Conversation.default_title)."""
    rows = connection.execute(
        text("SELECT conversation_id FROM conversation_members WHERE character_id = :id AND left_seq IS NULL"),
        {"id": character_id},
    ).all()
    found = [get(connection, conversation_id) for (conversation_id,) in rows]
    return [chat.id for chat in found if chat is not None and chat.title == chat.default_title]


def title_by_names(connection: Connection, conversation_id: str, now: str) -> None:
    """Gives the conversation, which must exist, the title made of the names that its characters have now."""
    chat = get(connection, conversation_id)
    assert chat is not None
    update(connection, conversation_id, now, title=chat.default_title)


# The messages of the conversation being purged, as a subquery on `:id`.
_OWNED_MESSAGES = "SELECT id FROM messages WHERE conversation_id = :id"
# Its images that back a live character asset: the user made them a photo of the character, so they stay (ADR 0063).
_ASSET_IMAGES = (
    "SELECT generated_image_id FROM character_assets WHERE deleted_at IS NULL AND generated_image_id IS NOT NULL"
)
_CHAT_IMAGES = f"(conversation_id = :id OR message_id IN ({_OWNED_MESSAGES}))"


def has_running_job(connection: Connection, conversation_id: str) -> bool:
    """Returns whether a job of the conversation or of one of its messages is running. A running job holds a lease and
    writes into those rows, so a purge waits for it."""
    return (
        connection.execute(
            text(
                "SELECT 1 FROM generation_jobs WHERE status = 'running' AND (conversation_id = :id OR message_id IN "
                f"({_OWNED_MESSAGES})) LIMIT 1"
            ),
            {"id": conversation_id},
        ).first()
        is not None
    )


def _ids(connection: Connection, sql: str, conversation_id: str) -> list[str]:
    return [row[0] for row in connection.execute(text(sql), {"id": conversation_id})]


def _delete_ids(connection: Connection, sql: str, ids: Sequence[str]) -> None:
    """Runs `sql`, a DELETE with an `IN :ids` list, for `ids`; nothing when the list is empty."""
    if ids:
        connection.execute(text(sql).bindparams(bindparam("ids", expanding=True)), {"ids": list(ids)})


def doomed_images(connection: Connection, conversation_id: str, *, delete_images: bool) -> list[RowMapping]:
    """Returns the `id`, `file_path` and `thumb_path` of the images a purge of the conversation deletes: with
    `delete_images` every image of the chat, else only those already deleted, whose files are gone. An image that backs
    a live character asset is never among them."""
    kept = "" if delete_images else " AND deleted_at IS NOT NULL"
    return list(
        connection.execute(
            text(
                f"SELECT id, file_path, thumb_path FROM generated_images WHERE {_CHAT_IMAGES}{kept} "
                f"AND id NOT IN ({_ASSET_IMAGES}) ORDER BY id"
            ),
            {"id": conversation_id},
        ).mappings()
    )


def purge(connection: Connection, conversation_id: str, images: Sequence[str]) -> None:
    """Hard-deletes the conversation with everything that was written from it (ADR 0063), children first because most
    keys are RESTRICT: its jobs, relationship state and its history, its own memories and the shared ones that came
    only from it (with their revisions, sources and index rows), the revisions its extraction runs wrote on the shared
    memories that stay, its tombstones and episodes, extraction runs, summary
    checkpoints, prompt assemblies, image proposals, scheduled events, notifications, the image rows in `images` (and
    deleted asset rows that shared their files), its voice clips, message variants and messages, and the conversation
    row, which its members follow. The search triggers clear the index rows of messages and of the conversation, and
    its world links follow it too (ADR 0049).

    A shared memory stays when a message of another conversation is also a source of it; it only loses this chat's
    sources. A prompt text that diagnostic mode stored for a reply of another chat goes when that prompt held a memory
    or episode of this one; the counts and scores of the reply stay. The images not in `images` stay in the gallery
    without a conversation (their keys are SET NULL). The caller owns the transaction, the running-job check and the
    image and voice files, which it removes after the commit."""
    params = {"id": conversation_id}
    owned_episodes = "SELECT id FROM episodic_memories WHERE conversation_id = :id"
    doomed_memories = _ids(
        connection,
        "SELECT id FROM memories WHERE conversation_id = :id OR (scope = 'shared' AND (origin_conversation_id = :id OR "
        f"id IN (SELECT memory_id FROM memory_sources WHERE message_id IN ({_OWNED_MESSAGES}))) AND id NOT IN "
        "(SELECT s.memory_id FROM memory_sources AS s JOIN messages AS m ON m.id = s.message_id "
        "WHERE m.conversation_id <> :id))",
        conversation_id,
    )
    connection.execute(
        text(f"DELETE FROM generation_jobs WHERE conversation_id = :id OR message_id IN ({_OWNED_MESSAGES})"), params
    )
    for table in ("relationship_states", "character_state_history"):
        connection.execute(text(f"DELETE FROM {table} WHERE conversation_id = :id"), params)
    for sql in (
        "DELETE FROM memory_fts WHERE memory_id IN :ids",
        "DELETE FROM memory_sources WHERE memory_id IN :ids",
        "DELETE FROM memory_revisions WHERE memory_id IN :ids",
        "DELETE FROM memories WHERE id IN :ids",
    ):
        _delete_ids(connection, sql, doomed_memories)
    for sql in (
        f"DELETE FROM memory_sources WHERE message_id IN ({_OWNED_MESSAGES})",
        # A shared memory that stays may hold revisions written by this chat's extraction runs. Their key is SET NULL,
        # which would update the append-only revisions, and their snapshots hold what this chat said: both go.
        "DELETE FROM memory_revisions WHERE run_id IN "
        "(SELECT id FROM memory_extraction_runs WHERE conversation_id = :id)",
        "DELETE FROM memory_tombstones WHERE conversation_id = :id",
        f"DELETE FROM episode_fts WHERE episode_id IN ({owned_episodes})",
        f"DELETE FROM episode_links WHERE from_episode_id IN ({owned_episodes}) OR to_episode_id IN ({owned_episodes})",
        f"DELETE FROM episodic_sources WHERE episode_id IN ({owned_episodes}) OR message_id IN ({_OWNED_MESSAGES})",
        "DELETE FROM episodic_memories WHERE conversation_id = :id",
        "DELETE FROM memory_extraction_runs WHERE conversation_id = :id",
        "DELETE FROM conversation_summaries WHERE conversation_id = :id",
        "DELETE FROM prompt_assemblies WHERE conversation_id = :id",
        # What another chat keeps of the prompts that used this chat's memories would still hold their words.
        "UPDATE prompt_assemblies SET prompt_text = NULL WHERE prompt_text IS NOT NULL AND EXISTS (SELECT 1 FROM "
        "json_each(prompt_assemblies.memory_refs_json) AS ref "
        "WHERE json_extract(ref.value, '$.conversation_id') = :id)",
        "DELETE FROM image_proposals WHERE conversation_id = :id",
        "DELETE FROM scheduled_events WHERE conversation_id = :id",
        f"DELETE FROM notifications WHERE conversation_id = :id OR message_id IN ({_OWNED_MESSAGES})",
    ):
        connection.execute(text(sql), params)
    _delete_ids(
        connection, "DELETE FROM character_assets WHERE deleted_at IS NOT NULL AND generated_image_id IN :ids", images
    )
    _delete_ids(connection, "DELETE FROM generated_images WHERE id IN :ids", images)
    connection.execute(text("DELETE FROM voice_clips WHERE conversation_id = :id"), params)
    connection.execute(text(f"DELETE FROM message_variants WHERE message_id IN ({_OWNED_MESSAGES})"), params)
    connection.execute(text("DELETE FROM messages WHERE conversation_id = :id"), params)
    connection.execute(text("DELETE FROM conversations WHERE id = :id"), params)


def deleted_ids(connection: Connection) -> list[str]:
    """Returns the conversations still in the status `deleted` of the soft delete before ADR 0063, oldest first."""
    rows = connection.execute(
        text("SELECT id FROM conversations WHERE status = :status ORDER BY deleted_at, id"),
        {"status": ConversationStatus.DELETED.value},
    )
    return [row[0] for row in rows]
