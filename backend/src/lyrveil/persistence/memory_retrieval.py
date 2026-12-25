"""SQL of memory retrieval: the candidates of one query under the hard scope filters, the ones that a choice of the
user in another chat of the pool overrules, the messages whose words may stand beside a memory, and the use counters.

Every read applies the filters of docs/memory-engine.md (Candidates) in SQL, before any ranking: the character, the
conversation or (when shared memory is on for it) its pool and the shared scope, the statuses a prompt may use, no
expiry passed and no identity candidate. So no row of another character, of another persona or of a conversation outside
the pool ever reaches the ranking code.
Functions work on a connection the caller owns and never commit.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import BindParameter, Connection, RowMapping, bindparam, text

from lyrveil.domain.identifiers import from_utc_text
from lyrveil.memory.consistency import SINGLE_VALUED_SUBJECTS, USER_IMPORTANCE
from lyrveil.memory.profile import PROFILE_KINDS
from lyrveil.memory.quotes import SourceMessage
from lyrveil.memory.retrieval import EPISODE_KIND, IN_USE_STATUSES, PAST_STATUS, Candidate
from lyrveil.memory.text import negated_stems
from lyrveil.persistence.memory_extraction import VALID_SOURCE


@dataclass(frozen=True)
class Scope:
    """Whose memories a query may read. `include_shared` adds the memories and episodes of the conversation's pool
    (ADR 0079) and the character's shared scope, and only takes effect when the conversation belongs to the character
    and has `shares_memory = 1`. `past_intent` adds superseded memories. `now` is UTC text (to_utc_text): a memory
    whose `expires_at` is not after it is left out."""

    character_id: str
    conversation_id: str
    include_shared: bool
    past_intent: bool
    now: str


_MEMORY_COLUMNS = """
m.id, m.kind, m.content, m.subject_key, m.provenance, m.durability, m.status, m.importance, m.confidence, m.locked,
m.conflict_group_id, m.language, m.updated_at, m.valid_from, m.conversation_id, m.fingerprint, m.value_text,
m.needs_review
"""
# The pool of ADR 0079: the chats of the same character and persona that share their memories with this one, which must
# share its own too. A wrong flag of the caller, or one chat alone, opens nothing. An archived chat stays in the pool.
# A chat is of each of its members, groups included (ADR 0090), and each reads only what it remembers itself.
# `IS` compares NULL safely, so rows written outside the services, with no persona on either side, still match.
_POOL_CHATS = """
SELECT other.id FROM conversations AS own
JOIN conversation_members AS here ON here.conversation_id = own.id AND here.character_id = :character_id
JOIN conversation_members AS there ON there.character_id = here.character_id
JOIN conversations AS other ON other.id = there.conversation_id AND other.persona_id IS own.persona_id
WHERE own.id = :conversation_id AND own.shares_memory = 1 AND other.shares_memory = 1 AND other.status <> 'deleted'
"""
# The shared scope is also per persona (ADR 0048): a shared memory is read only by a conversation of the persona it was
# shared with. Nothing writes this scope yet.
_SHARED_SCOPE = """
m.scope = 'shared' AND EXISTS (
    SELECT 1 FROM conversations AS own JOIN conversation_members AS here ON here.conversation_id = own.id
    WHERE own.id = :conversation_id AND here.character_id = :character_id
    AND own.shares_memory = 1 AND m.persona_id IS own.persona_id)
"""
_MEMORY_OWNER = f"""
m.character_id = :character_id AND (m.conversation_id = :conversation_id
    OR (:include_shared = 1 AND (m.conversation_id IN ({_POOL_CHATS}) OR ({_SHARED_SCOPE}))))
"""
_EPISODE_OWNER = f"""
e.character_id = :character_id AND (e.conversation_id = :conversation_id
    OR (:include_shared = 1 AND e.conversation_id IN ({_POOL_CHATS})))
"""
_MEMORY_FILTER = f"""
{_MEMORY_OWNER}
AND m.status IN :statuses
AND (m.expires_at IS NULL OR m.expires_at > :now)
AND m.kind <> 'identity_candidate'
"""
# Standing memories apply whatever words the user chose (docs/memory-engine.md, Candidates).
_STANDING = (
    "(m.locked = 1 OR m.importance = 5 OR m.kind = 'boundary' "
    "OR (m.status = 'active' AND m.kind IN ('promise', 'open_thread')))"
)
# BM25 weights per column: none for the unindexed identifier, then twice for the stemmed text of a memory or title of an
# episode as for the subject or the description after it.
_MATCHING_MEMORIES = (
    f"SELECT {_MEMORY_COLUMNS}, -bm25(memory_fts, 0.0, 2.0, 1.0) AS relevance FROM memory_fts "
    f"JOIN memories AS m ON m.id = memory_fts.memory_id WHERE memory_fts MATCH :match AND {_MEMORY_FILTER} "
    "ORDER BY bm25(memory_fts, 0.0, 2.0, 1.0), m.id LIMIT :limit"
)
# The chat's own come first, so those of a large pool never push them out of the limit.
_STANDING_MEMORIES = (
    f"SELECT {_MEMORY_COLUMNS} FROM memories AS m WHERE {_MEMORY_FILTER} AND {_STANDING} "
    "ORDER BY (m.conversation_id IS :conversation_id) DESC, m.locked DESC, m.importance DESC, m.updated_at DESC, m.id "
    "LIMIT :limit"
)
_CONFLICT_MEMBERS = (
    f"SELECT {_MEMORY_COLUMNS} FROM memories AS m WHERE {_MEMORY_FILTER} AND m.status = 'uncertain' "
    "AND m.conflict_group_id IN :groups ORDER BY m.id"
)
# When the user last stood by a memory: the newest of its source messages the user wrote, of the user's edits and
# confirmations, and of `valid_from`, which holds the last repetition of a memory by hand, because that has no source.
# The day a memory by hand was added counts too: **Ricorda questo** can leave the day of an older message in
# `valid_from`. A repetition by the character does not count, nor does a change of the importance alone.
_AFFIRMED_AT = f"""
NULLIF(max(
    coalesce((SELECT max(said.created_at) FROM memory_sources AS s JOIN messages AS said ON said.id = s.message_id
        WHERE s.memory_id = m.id AND said.author = 'user'), ''),
    coalesce((SELECT max(r.created_at) FROM memory_revisions AS r WHERE r.memory_id = m.id AND r.actor = 'user'
        AND r.reason <> '{USER_IMPORTANCE}'), ''),
    CASE WHEN m.provenance = 'user_confirmed'
        AND NOT EXISTS (SELECT 1 FROM memory_sources AS s WHERE s.memory_id = m.id) THEN m.created_at ELSE '' END,
    coalesce(m.valid_from, '')), '')
"""
_AFFIRMED_DATES = f"SELECT m.id, {_AFFIRMED_AT} AS affirmed_at FROM memories AS m WHERE m.id IN :ids"
_SUBJECT_VALUES = (
    f"SELECT {_MEMORY_COLUMNS} FROM memories AS m WHERE {_MEMORY_FILTER} AND m.status IN ('active', 'uncertain') "
    "AND m.durability = 'lasting' AND m.value_text IS NOT NULL AND m.subject_key IN :subjects ORDER BY m.id"
)
# A value of a subject that holds one at a time, which is the only kind two chats can be compared by.
_ONE_VALUE = f"""
m.durability = 'lasting' AND m.value_text IS NOT NULL
AND m.subject_key IN ({", ".join(f"'{subject}'" for subject in sorted(SINGLE_VALUED_SUBJECTS))})
"""
# What the profile of the user is chosen from (ADR 0097): the values that two chats can be compared by come first, then
# the memories in doubt, which can hold a fact back, so that the limit never leaves out one that decides.
_USER_FACTS = f"""
SELECT {_MEMORY_COLUMNS} FROM memories AS m WHERE {_MEMORY_FILTER} AND m.durability = 'lasting'
AND (m.kind IN ({", ".join(f"'{kind}'" for kind in sorted(PROFILE_KINDS))}) OR ({_ONE_VALUE}))
ORDER BY coalesce({_ONE_VALUE}, 0) DESC, m.status = 'uncertain' DESC, m.locked DESC, m.importance DESC, m.id DESC
LIMIT :limit
"""
# The choices of ADR 0080 made in another chat of the pool after the user last stood by the memory. The memory's own
# chat is left out: a choice there already changed every memory it was about.
_REFUTED_ELSEWHERE = f"""
SELECT m.id, m.content, m.language, refuted.content AS refuted_content, refuted.language AS refuted_language,
    refuted.fingerprint = m.fingerprint AS same_words
FROM memories AS m JOIN memories AS refuted ON refuted.character_id = :character_id
    AND refuted.scope = 'conversation' AND refuted.conversation_id IN ({_POOL_CHATS})
    AND refuted.status = 'contradicted' AND refuted.conversation_id IS NOT m.conversation_id
    AND (refuted.fingerprint = m.fingerprint OR ({_ONE_VALUE} AND refuted.durability = 'lasting'
        AND refuted.subject_key = m.subject_key AND refuted.value_text = m.value_text COLLATE NOCASE))
WHERE m.id IN :ids AND m.status IN ('active', 'uncertain')
    AND refuted.valid_to > coalesce({_AFFIRMED_AT}, m.updated_at)
"""
_KEPT_ELSEWHERE = f"""
SELECT m.id FROM memories AS m WHERE m.id IN :ids AND m.status = 'active' AND m.locked = 0 AND {_ONE_VALUE}
AND EXISTS (
    SELECT 1 FROM memories AS kept JOIN memory_revisions AS choice ON choice.memory_id = kept.id
    WHERE kept.character_id = :character_id
    AND kept.scope = 'conversation' AND kept.conversation_id IN ({_POOL_CHATS})
    AND kept.status = 'active' AND kept.conversation_id IS NOT m.conversation_id
    AND kept.subject_key IS NULL AND choice.reason = 'resolve_kept'
    AND json_extract(choice.snapshot_json, '$.subject_key') = m.subject_key
    AND choice.created_at > coalesce({_AFFIRMED_AT}, m.updated_at))
"""
_MATCHING_EPISODES = (
    "SELECT e.id, e.title, e.description, e.importance, e.locked, e.updated_at, e.occurred_at, e.conversation_id, "
    "-bm25(episode_fts, 0.0, 2.0, 1.0) AS relevance FROM episode_fts "
    "JOIN episodic_memories AS e ON e.id = episode_fts.episode_id "
    f"WHERE episode_fts MATCH :match AND {_EPISODE_OWNER} AND e.status = 'active' "
    "ORDER BY bm25(episode_fts, 0.0, 2.0, 1.0), e.id LIMIT :limit"
)
# The messages of the user that may be quoted beside a memory (ADR 0098): of this chat alone, still as they were read,
# and older than `:before`. A message says more than one thing, so it is left out when something else learned from it is
# no longer true, no longer sure or part of a story, when the user rewrote or deleted a memory of it, or when the prompt
# already holds one in the profile (`:known`). While other chats share their memories with this one, it must have given
# no other memory: one of those chats may have replaced it. A voice note counts only once the user corrected or typed
# its text: a word that the model heard wrong would stand between quotation marks as theirs (ADR 0094). What another
# member of a group learned from the same message is its own, and decides nothing here.
_QUOTABLE_MESSAGES = f"""
SELECT src.memory_id, msg.id AS message_id, msg.content, msg.created_at
FROM memory_sources AS src JOIN messages AS msg ON msg.id = src.message_id
JOIN memories AS m ON m.id = src.memory_id
WHERE src.memory_id IN :ids AND m.character_id = :character_id AND m.conversation_id = :conversation_id
AND msg.conversation_id = :conversation_id AND msg.author = 'user' AND msg.seq < :before AND {VALID_SOURCE}
AND (msg.edited_at IS NOT NULL OR NOT EXISTS (
    SELECT 1 FROM voice_clips AS heard WHERE heard.message_id = msg.id AND heard.source = 'recorded'))
AND NOT EXISTS (
    SELECT 1 FROM memory_sources AS cited JOIN memories AS o ON o.id = cited.memory_id
    WHERE cited.message_id = msg.id AND o.character_id = :character_id AND (
        o.status <> 'active' OR o.needs_review = 1 OR o.kind = 'identity_candidate' OR o.provenance = 'fictional'
        OR o.id IN :known
        OR (o.expires_at IS NOT NULL AND o.expires_at <= :now)
        OR EXISTS (SELECT 1 FROM memory_revisions AS r WHERE r.memory_id = o.id AND r.actor = 'user'
            AND json_extract(r.snapshot_json, '$.content') <> o.content)
        OR (o.id <> m.id AND :include_shared = 1
            AND EXISTS (SELECT 1 FROM ({_POOL_CHATS}) AS pool WHERE pool.id <> :conversation_id))))
AND NOT EXISTS (
    SELECT 1 FROM memory_tombstones AS gone JOIN json_each(gone.source_hashes_json) AS hash
    WHERE gone.character_id = :character_id AND gone.conversation_id = :conversation_id
    AND hash.value = src.content_hash)
ORDER BY msg.seq
"""
_RECORD_USE = "UPDATE memories SET last_used_at = :now, use_count = use_count + 1 WHERE id IN :ids"


def _statuses(scope: Scope) -> list[str]:
    return [*IN_USE_STATUSES, PAST_STATUS] if scope.past_intent else list(IN_USE_STATUSES)


def _owner_params(scope: Scope) -> dict[str, object]:
    return {
        "character_id": scope.character_id,
        "conversation_id": scope.conversation_id,
        "include_shared": int(scope.include_shared),
    }


def _params(scope: Scope) -> dict[str, object]:
    return {**_owner_params(scope), "statuses": _statuses(scope), "now": scope.now}


def _memory(row: RowMapping, bm25: float | None) -> Candidate:
    return Candidate(
        id=row["id"],
        item_type="memory",
        kind=row["kind"],
        content=row["content"],
        subject_key=row["subject_key"],
        provenance=row["provenance"],
        durability=row["durability"],
        status=row["status"],
        importance=row["importance"],
        confidence=float(row["confidence"]),
        locked=bool(row["locked"]),
        conflict_group_id=row["conflict_group_id"],
        language=row["language"],
        updated_at=from_utc_text(row["updated_at"]),
        bm25=bm25,
        said_at=None if row["valid_from"] is None else from_utc_text(row["valid_from"]),
        conversation_id=row["conversation_id"],
        fingerprint=row["fingerprint"],
        value_text=row["value_text"],
        needs_review=bool(row["needs_review"]),
    )


def matching_memories(connection: Connection, scope: Scope, match: str, limit: int) -> list[Candidate]:
    """Returns up to `limit` memories in scope whose index row matches `match` (lyrveil.memory.text.match_query), best
    BM25 first, each with `bm25` set to `-bm25(memory_fts, 0.0, 2.0, 1.0)`, so higher is better."""
    statement = text(_MATCHING_MEMORIES).bindparams(bindparam("statuses", expanding=True))
    rows = connection.execute(statement, {**_params(scope), "match": match, "limit": limit}).mappings().all()
    return [_memory(row, float(row["relevance"])) for row in rows]


def standing_memories(connection: Connection, scope: Scope, limit: int) -> list[Candidate]:
    """Returns up to `limit` standing memories in scope (locked, importance 5, `boundary`, or an active `promise` or
    `open_thread`), the conversation's own before those of its pool, then locked first, then the most important and most
    recently changed, with no BM25."""
    statement = text(_STANDING_MEMORIES).bindparams(bindparam("statuses", expanding=True))
    rows = connection.execute(statement, {**_params(scope), "limit": limit}).mappings().all()
    return [_memory(row, None) for row in rows]


def conflict_members(connection: Connection, scope: Scope, group_ids: Sequence[str]) -> list[Candidate]:
    """Returns the uncertain memories in scope of these conflict groups, with no BM25, so that a group the query
    reached through one member can be shown whole. An empty `group_ids` reads nothing."""
    if not group_ids:
        return []
    statement = text(_CONFLICT_MEMBERS).bindparams(
        bindparam("statuses", expanding=True), bindparam("groups", expanding=True)
    )
    rows = connection.execute(statement, {**_params(scope), "groups": list(group_ids)}).mappings().all()
    return [_memory(row, None) for row in rows]


def subject_values(connection: Connection, scope: Scope, subjects: Sequence[str]) -> list[Candidate]:
    """Returns the values in scope of these subjects (lasting memories in use with a value, sure or in doubt), with no
    BM25, so that a value the query did not reach can still be compared. An empty `subjects` reads nothing."""
    if not subjects:
        return []
    statement = text(_SUBJECT_VALUES).bindparams(
        bindparam("statuses", expanding=True), bindparam("subjects", expanding=True)
    )
    rows = connection.execute(statement, {**_params(scope), "subjects": list(subjects)}).mappings().all()
    return [_memory(row, None) for row in rows]


def user_facts(connection: Connection, scope: Scope, limit: int) -> list[Candidate]:
    """Returns up to `limit` lasting memories in scope and in use, sure or in doubt, that tell something about the user,
    with no BM25: the user's facts and preferences, and every value of a single-valued subject whatever its kind."""
    statement = text(_USER_FACTS).bindparams(bindparam("statuses", expanding=True))
    rows = connection.execute(statement, {**_params(scope), "limit": limit}).mappings().all()
    return [_memory(row, None) for row in rows]


def affirmed_dates(connection: Connection, memory_ids: Sequence[str]) -> dict[str, datetime]:
    """Returns when the user last said, edited or confirmed each of these memories, by id; one of unknown date is
    absent. It has no scope of its own: the ids must come from the reads above."""
    if not memory_ids:
        return {}
    statement = text(_AFFIRMED_DATES).bindparams(bindparam("ids", expanding=True))
    rows = connection.execute(statement, {"ids": list(memory_ids)}).mappings().all()
    return {row["id"]: from_utc_text(row["affirmed_at"]) for row in rows if row["affirmed_at"] is not None}


def overruled_memories(connection: Connection, scope: Scope, memory_ids: Sequence[str]) -> frozenset[str]:
    """Returns which of these memories in use the user's choice in another chat of the pool overrules (ADR 0080),
    because it came after the user last said, edited or confirmed them.

    A memory is overruled by one that the user marked as not true, with the same words or the same value of a
    single-valued subject, even when it is locked; the opposite of what was refuted, which may have the same
    fingerprint, stays. An unlocked value of a single-valued subject is also overruled by memories that the user kept
    together with different values of it, which have no subject to be compared by any more. An empty `memory_ids` reads
    nothing, and a conversation that does not share its memories overrules nothing.
    """
    if not memory_ids:
        return frozenset()
    ids: BindParameter[str] = bindparam("ids", expanding=True)
    params = {
        "character_id": scope.character_id,
        "conversation_id": scope.conversation_id,
        "ids": list(memory_ids),
    }
    overruled = set(connection.execute(text(_KEPT_ELSEWHERE).bindparams(ids), params).scalars())
    for row in connection.execute(text(_REFUTED_ELSEWHERE).bindparams(ids), params).mappings():
        denied = negated_stems(row["content"], row["language"])
        refuted = negated_stems(row["refuted_content"], row["refuted_language"])
        if denied == refuted if row["same_words"] else bool(denied) == bool(refuted):
            overruled.add(row["id"])
    return frozenset(overruled)


def matching_episodes(connection: Connection, scope: Scope, match: str, limit: int, language: str) -> list[Candidate]:
    """Returns up to `limit` active episodes of the conversation, and of its pool when the scope reads it, whose index
    row matches `match`, best BM25 first, with `bm25` set to `-bm25(episode_fts, 0.0, 2.0, 1.0)`.

    Episodes have no shared scope and store no language, provenance or confidence: their content is
    `title: description`, their language is `language` (the conversation's, which extraction indexed them with; an
    episode of a pooled chat in another language is taken for one in this one), and they count as stated, lasting items
    of confidence 1.0.
    """
    params = {**_owner_params(scope), "match": match, "limit": limit}
    rows = connection.execute(text(_MATCHING_EPISODES), params).mappings().all()
    return [
        Candidate(
            id=row["id"],
            item_type="episode",
            kind=EPISODE_KIND,
            content=f"{row['title']}: {row['description']}",
            subject_key=None,
            provenance="stated",
            durability="lasting",
            status="active",
            importance=row["importance"],
            confidence=1.0,
            locked=bool(row["locked"]),
            conflict_group_id=None,
            language=language,
            updated_at=from_utc_text(row["updated_at"]),
            bm25=float(row["relevance"]),
            said_at=from_utc_text(row["occurred_at"]),
            conversation_id=row["conversation_id"],
        )
        for row in rows
    ]


def quotable_messages(
    connection: Connection, scope: Scope, memory_ids: Sequence[str], known_ids: Iterable[str], before_seq: int
) -> list[SourceMessage]:
    """Returns the messages of the user, oldest first, that these memories of the conversation come from and whose words
    a prompt may show, one row per memory and message; `known_ids` are the memories of the user's profile. Only messages
    of the conversation itself with a seq lower than `before_seq` are read, whatever the scope shares. An empty
    `memory_ids` reads nothing."""
    if not memory_ids:
        return []
    statement = text(_QUOTABLE_MESSAGES).bindparams(
        bindparam("ids", expanding=True), bindparam("known", expanding=True)
    )
    params = {
        **_owner_params(scope),
        "now": scope.now,
        "ids": list(memory_ids),
        "known": sorted(known_ids),
        "before": before_seq,
    }
    return [
        SourceMessage(row["memory_id"], row["message_id"], row["content"], from_utc_text(row["created_at"]))
        for row in connection.execute(statement, params).mappings()
    ]


def record_use(connection: Connection, memory_ids: Sequence[str], now: str) -> int:
    """Sets `last_used_at` to `now` and adds 1 to `use_count` of these memories, and returns how many rows changed.
    Identifiers of episodes or of deleted memories are ignored. `updated_at` is left alone, so being used does not
    count as being recent."""
    if not memory_ids:
        return 0
    statement = text(_RECORD_USE).bindparams(bindparam("ids", expanding=True))
    return connection.execute(statement, {"now": now, "ids": list(memory_ids)}).rowcount
