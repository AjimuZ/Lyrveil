"""MemoryStudioService: what the Memory Studio reads (memories with their sources, conflicts and history, the doubts to
settle, episodes, summary checkpoints, the relationship state and its change log) and its small writes (lock, unlock,
confirm, the user's choice in a doubt, a manual memory, and **Ricorda questo** on a message of the chat).

Reads open one read transaction. In a group each member has its own memories and its own relationship with the user (ADR
0090): what is of one character names it, and the first member stands for a caller that names none. Each write is one
write transaction, and a confirmation or a settled doubt records its revisions with the change. Edits and deletions are
MemoryService's. Every read names its owner (a character or a conversation), so one chat's data never mixes with
another's.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.consistency.state import DIMENSIONS, INITIAL_VALUES, band
from lyrveil.domain.conversations import MemberKey
from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import Author, MessageStatus
from lyrveil.jobs.scheduler import read, write
from lyrveil.memory.consistency import IDENTITY_CANDIDATE, USER_KINDS, value_hash
from lyrveil.memory.doubts import DoubtMemory, find_doubts, subjects_to_clear
from lyrveil.memory.retrieval import RELATIVE_DATE_FILE
from lyrveil.memory.text import fingerprint, negated_stems
from lyrveil.memory.window import is_significant, phrase_patterns
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import memories as stored_memories
from lyrveil.persistence import memory_studio as repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence.memory_extraction import NewMemory, insert_memory, known_by_fingerprint
from lyrveil.persistence.memory_index import index_memory, match_memory_ids
from lyrveil.persistence.memory_studio import MemoryFilter
from lyrveil.services.memories import CONTENT_LABEL, leave_tombstone
from lyrveil.services.memory_extraction import topic_of_the_moment
from lyrveil.services.personas import guard_text

DEFAULT_PAGE = 50
MAX_PAGE = 200
MAX_DOUBTS = 200
MAX_EPISODES = 200
MAX_HISTORY = 200
SEARCH_CANDIDATES = 500
MAX_CONTENT_CHARS = 280
# The kinds a user can write by hand. An `identity_candidate` only comes from extraction.
MANUAL_KINDS = (
    "user_fact",
    "user_preference",
    "character_fact",
    "narrative_event",
    "promise",
    "decision",
    "open_thread",
    "boundary",
)
CHARACTER_FACT = "character_fact"
# The kinds a message of the character can become with **Ricorda questo**: what it says is about itself or the story,
# never a fact, a taste or a limit of the user.
CHARACTER_KINDS = (CHARACTER_FACT, "narrative_event", "promise", "decision", "open_thread")
# What the user asks to remember comes before an ordinary fact (3), and does not enter every prompt, as 5 would.
REMEMBERED_IMPORTANCE = 4
_FINISHED = frozenset({MessageStatus.COMPLETE, MessageStatus.INTERRUPTED})
_NO_MEMORY = "Il ricordo non esiste."
_NO_CHARACTER = "Il personaggio non esiste."
_NO_CONVERSATION = "La conversazione non esiste."
_BAD_CURSOR = "Il cursore non è valido."
_BAD_STATUS = "Lo stato richiesto non è valido."
_BAD_CONTENT = "Il testo del ricordo deve avere tra 1 e 280 caratteri."
_BAD_KIND = "Il tipo di ricordo non è valido."
_BAD_IMPORTANCE = "L'importanza deve essere un numero da 1 a 5."
_NOT_IN_USE = "Il ricordo non è in uso."
_NOT_IN_DOUBT = "Questo ricordo non è più in dubbio."
_DOUBT_CHANGED = "I ricordi di questo dubbio sono cambiati nel frattempo: guardali di nuovo e scegli."
_BAD_CHOICE = "La scelta deve dire di ogni ricordo se è vero o no."
_DUPLICATE = "Esiste già un ricordo con lo stesso contenuto."
_NO_MESSAGE = "Il messaggio non esiste."
_NOT_FINISHED = "Questo messaggio non ha un testo da ricordare."
_ABOUT_USER = "Un messaggio del personaggio non può diventare un ricordo su di te."
_OPPOSITE = "C'è già un ricordo che dice il contrario con le stesse parole. Correggilo nella memoria del personaggio."
_PROPOSED = "C'è già una proposta per il profilo con le stesse parole. La trovi nella memoria del personaggio."
# docs/consistency-engine.md (From numbers to text): the four bands of each dimension, lowest first, worded from the
# user's side.
_BANDS: dict[str, tuple[str, str, str, str]] = {
    "familiarity": ("vi siete appena conosciuti", "vi state conoscendo", "vi conoscete bene", "vi conoscete a fondo"),
    "trust": ("diffida di te", "è prudente con te", "si fida di te", "si fida profondamente di te"),
    "confidence": (
        "parla poco di sé",
        "si apre su cose leggere",
        "ti racconta cose personali",
        "con te parla di tutto",
    ),
    "tension": ("nessuna tensione", "qualche attrito", "tensione evidente", "rapporto molto teso"),
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class MemoryPage:
    """A page of the memory list and the cursor of the next one, None at the end."""

    items: list[dict[str, Any]]
    next_cursor: str | None


def _after(cursor: str | None) -> tuple[str, str] | None:
    if cursor is None:
        return None
    updated_at, separator, memory_id = cursor.partition("|")
    if not separator or not updated_at or not memory_id:
        raise ValidationFailedError(_BAD_CURSOR)
    return updated_at, memory_id


class MemoryStudioService:
    """Reads and small writes of the Memory Studio on `engine`. `clock` returns the aware current time."""

    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._clock = clock

    def list_memories(
        self, filters: MemoryFilter, query: str | None, limit: int = DEFAULT_PAGE, cursor: str | None = None
    ) -> MemoryPage:
        """Returns a page of the character's memories that pass `filters`, the most recently changed first.

        `query` keeps the memories whose text or subject shares a stem with it, in any language the character's
        memories use; text without a searchable word matches nothing. `limit` is capped at 200. Raises NotFoundError
        for an unknown character and ValidationFailedError for a cursor this service did not give.
        """
        after = _after(cursor)
        size = max(1, min(limit, MAX_PAGE))

        def work(connection: Connection) -> MemoryPage:
            if not repository.character_exists(connection, filters.character_id):
                raise NotFoundError(_NO_CHARACTER)
            effective = filters
            if query is not None and query.strip():
                ids: set[str] = set()
                for language in repository.search_languages(connection, filters.character_id):
                    ids.update(match_memory_ids(connection, query, language, SEARCH_CANDIDATES))
                effective = replace(filters, ids=tuple(sorted(ids)))
            rows = repository.list_memories(connection, effective, size + 1, after)
            page = rows[:size]
            more = len(rows) > size
            return MemoryPage(page, f"{page[-1]['updated_at']}|{page[-1]['id']}" if more else None)

        return read(self._engine, work)

    def get_memory(self, memory_id: str) -> dict[str, Any]:
        """Returns the memory with its `sources` (see `memory_sources`) and the other memories of its conflict group as
        `conflict`. Raises NotFoundError for an unknown memory."""
        return read(self._engine, lambda connection: memory_detail(connection, memory_id))

    def revisions(self, memory_id: str) -> list[dict[str, Any]]:
        """Returns the memory's history, newest first. Raises NotFoundError for an unknown memory."""

        def work(connection: Connection) -> list[dict[str, Any]]:
            if repository.get_memory(connection, memory_id) is None:
                raise NotFoundError(_NO_MEMORY)
            return repository.memory_revisions(connection, memory_id)

        return read(self._engine, work)

    def set_locked(self, memory_id: str, locked: bool) -> dict[str, Any]:
        """Locks or unlocks the memory, which only stops or allows automation, and returns it as `get_memory` does.
        Locking a locked memory changes nothing. Raises NotFoundError for an unknown memory."""
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> dict[str, Any]:
            memory = repository.get_memory(connection, memory_id)
            if memory is None:
                raise NotFoundError(_NO_MEMORY)
            if memory["locked"] != locked:
                repository.set_locked(connection, memory_id, locked, now)
            return memory_detail(connection, memory_id)

        return write(self._engine, work)

    def confirm(self, memory_id: str) -> dict[str, Any]:
        """Makes the memory `user_confirmed` with confidence 1.0 and returns it as `get_memory` does. The row as it was
        goes to the history first (actor `user`, reason `confirm`), unless it is already confirmed. Raises NotFoundError
        for an unknown memory and ConflictError for one that is not in use (active or uncertain)."""
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> dict[str, Any]:
            memory = repository.get_memory(connection, memory_id)
            if memory is None:
                raise NotFoundError(_NO_MEMORY)
            if memory["status"] not in ("active", "uncertain"):
                raise ConflictError(_NOT_IN_USE)
            if memory["provenance"] != "user_confirmed":
                repository.confirm(connection, memory_id, now)
            return memory_detail(connection, memory_id)

        return write(self._engine, work)

    def conflicts(self, character_id: str, conversation_id: str | None = None) -> list[dict[str, Any]]:
        """Returns the character's doubts, or those of one conversation, the oldest first and up to 200: the
        `conversation_id` of each and its `memories`, oldest first, each as `get_memory` returns it.

        A doubt holds the memories in use that contradict each other (`find_doubts`), at least one of them uncertain,
        so every uncertain memory is in one. Raises NotFoundError for an unknown character.
        """

        def work(connection: Connection) -> list[dict[str, Any]]:
            if not repository.character_exists(connection, character_id):
                raise NotFoundError(_NO_CHARACTER)
            doubts = find_doubts(repository.doubt_memories(connection, character_id, conversation_id))
            return [
                {
                    "conversation_id": doubt[0].conversation_id,
                    "memories": [memory_detail(connection, memory.id) for memory in doubt],
                }
                for doubt in doubts[:MAX_DOUBTS]
            ]

        return read(self._engine, work)

    def resolve(self, memory_id: str, keep: Sequence[str], refute: Sequence[str]) -> None:
        """Settles the doubt `memory_id` is in: the memories `keep` are true and the memories `refute` are not.

        A kept memory becomes active and `user_confirmed` with confidence 1.0, out of its conflict group. A refuted one
        becomes `contradicted` until now and leaves a tombstone, so a later reading of the same messages cannot bring
        it back. When a kept memory has the same subject and value, that tombstone holds the words only, or it would
        stop the kept one too once its message is edited and read again.

        Each records a revision by `user` first (`resolve_kept`, `resolve_refuted`), and a locked memory changes like
        the others: a lock only stops automation. Memories kept with one subject lose the subject and the value
        (`subjects_to_clear` tells when), which stay in the revision.

        The two lists must name every memory of the doubt as it is now, each once, because an extraction may have added
        one since the user read them. Everything is written or nothing is. Raises ValidationFailedError for an empty
        choice or a memory in both lists, NotFoundError for an unknown memory, and ConflictError when the memory is not
        in doubt or the doubt holds other memories than the ones named.
        """
        kept, refuted = frozenset(keep), frozenset(refute)
        if not kept | refuted or kept & refuted:
            raise ValidationFailedError(_BAD_CHOICE)
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> None:
            memory = repository.get_memory(connection, memory_id)
            if memory is None:
                raise NotFoundError(_NO_MEMORY)
            doubts = find_doubts(repository.doubt_memories(connection, memory["character_id"]))
            doubt = next((found for found in doubts if any(member.id == memory_id for member in found)), None)
            if doubt is None:
                raise ConflictError(_NOT_IN_DOUBT)
            if {member.id for member in doubt} != kept | refuted:
                raise ConflictError(_DOUBT_CHANGED)
            kept_members = [member for member in doubt if member.id in kept]
            cleared = subjects_to_clear(kept_members)
            kept_values = {_subject_value(member) for member in kept_members}
            for member in doubt:
                stored = stored_memories.get(connection, member.id)
                assert stored is not None, "the doubt was read in this transaction"
                if member.id in refuted:
                    repository.refute_memory(connection, member.id, now)
                    if _subject_value(member) in kept_values:
                        stored = replace(stored, subject_key=None, value_text=None)
                    leave_tombstone(connection, stored, now)
                    continue
                clear_subject = member.subject_key in cleared
                repository.keep_memory(connection, member.id, clear_subject=clear_subject, now=now)
                if clear_subject:
                    index_memory(connection, member.id, stored.content, None, stored.language)

        write(self._engine, work)

    def create(
        self, conversation_id: str, content: str, kind: str, importance: int, character_id: str | None = None
    ) -> dict[str, Any]:
        """Adds a memory the user wrote for the member `character_id` of the conversation: provenance
        `user_confirmed`, confidence 1.0, lasting, active, in the conversation's language, with no source message.
        Returns it as `get_memory` does.

        Raises NotFoundError for an unknown conversation or member, ValidationFailedError for a text outside 1 to 280
        characters, a kind that is not one of MANUAL_KINDS or an importance outside 1 to 5, ContentPolicyBlockedError
        for a text that fails the content guard, as the text of a persona may (the model reads both, and this one as a
        certain fact), and ConflictError when a memory in use of the member already has the same fingerprint.
        """
        text_ = _checked_by_hand(content.strip(), kind)
        if not 1 <= importance <= 5:
            raise ValidationFailedError(_BAD_IMPORTANCE)
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> dict[str, Any]:
            member, language = _member(connection, conversation_id, character_id)
            if repository.fingerprint_taken(connection, member, fingerprint(text_, language)):
                raise ConflictError(_DUPLICATE)
            memory = _by_hand(member, language, text_, kind, importance, valid_from=now)
            return _insert_by_hand(connection, memory, now)

        return write(self._engine, work)

    def remember(self, message_id: str, content: str, kind: str) -> tuple[dict[str, Any], bool]:
        """**Ricorda questo**: keeps `content`, what the user wants remembered of the message, as a memory by hand of
        its conversation, and returns it as `get_memory` does with whether it is new. Line breaks and repeated spaces
        become one space.

        In a group a message of the user is remembered by every member, since they all read it, and a message of a
        member by that member alone. Either all of them take it or none does: the memory returned is the first one's,
        and it is new when it is for any of them.

        Like every memory by hand it rests on the user's word and has no source, so it stays when the message is edited,
        deleted or regenerated. A text that counts from its day, such as "Domani ha un esame", takes the message's date.

        A memory in use with the same words is not written twice: it becomes a memory by hand like a new one
        (`make_by_hand`), or stays as it is when it already is, so asking twice changes nothing. One that is `uncertain`
        stays as it is too, because only `resolve` settles a doubt.

        Raises NotFoundError for a message that does not exist or was deleted, ConflictError for one that is still being
        written, failed or has no text, and when the memory with the same words denies this one, is a proposal for the
        card, or is about the user while this one is about the character or comes from its message, or the other way
        round. Raises
        ValidationFailedError for a text outside 1 to 280 characters or a kind the author's message cannot have
        (CHARACTER_KINDS for the character), and ContentPolicyBlockedError as `create` does.
        """
        text_ = _checked_by_hand(" ".join(content.split()), kind)
        # The line breaks go, and with them an age that stood alone on its line would no longer read as one.
        guard_text(content, CONTENT_LABEL)
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> tuple[dict[str, Any], bool]:
            message = message_repository.get_message(connection, message_id)
            if message is None or message.deleted_at is not None:
                raise NotFoundError(_NO_MESSAGE)
            conversation = conversation_repository.get(connection, message.conversation_id)
            if conversation is None or conversation.deleted_at is not None:
                raise NotFoundError(_NO_MESSAGE)
            if message.author is Author.SYSTEM or message.status not in _FINISHED or not message.content.strip():
                raise ConflictError(_NOT_FINISHED)
            from_character = message.author is Author.CHARACTER
            if from_character and kind not in CHARACTER_KINDS:
                raise ValidationFailedError(_ABOUT_USER)
            language = conversation.effective_language
            from_its_day = is_significant(text_, phrase_patterns(language, RELATIVE_DATE_FILE))

            def remember_for(member: MemberKey) -> tuple[str, bool]:
                """Keeps the text for one member and returns the id of its memory, and whether that is new."""
                known = known_by_fingerprint(connection, member, fingerprint(text_, language))
                if known is None:
                    day = message.created_at if from_its_day else now
                    memory = _by_hand(member, language, text_, kind, REMEMBERED_IMPORTANCE, valid_from=day)
                    _insert_by_hand(connection, memory, now)
                    return memory.id, True
                if known.kind == IDENTITY_CANDIDATE:
                    raise ConflictError(_PROPOSED)
                if negated_stems(known.content, language) != negated_stems(text_, language):
                    raise ConflictError(_OPPOSITE)
                if known.kind in USER_KINDS and (from_character or kind == CHARACTER_FACT):
                    raise ConflictError(_DUPLICATE)
                if known.kind == CHARACTER_FACT and kind in USER_KINDS:
                    raise ConflictError(_DUPLICATE)
                kept = known.by_hand and known.durability == "lasting" and known.importance >= REMEMBERED_IMPORTANCE
                if known.status == "active" and not kept:
                    repository.make_by_hand(
                        connection,
                        known.id,
                        importance=REMEMBERED_IMPORTANCE,
                        valid_from=None if from_its_day else now,
                        now=now,
                    )
                return known.id, False

            # Who wrote it, also when it has left since; what the user wrote, whoever was there to read it (ADR 0120).
            members = [member for member in conversation.reader_keys if member.character_id == message.character_id]
            there = [m for m in conversation.everyone if m.was_there(message.seq, message.seq)]
            readers = [MemberKey(conversation.id, member.character_id) for member in there]
            kept_ids = [remember_for(member) for member in members or readers]
            return memory_detail(connection, kept_ids[0][0]), any(created for _, created in kept_ids)

        return write(self._engine, work)

    def list_episodes(
        self, character_id: str, conversation_id: str | None, query: str | None, status: str = "active"
    ) -> list[dict[str, Any]]:
        """Returns the character's episodes in `status` (`active` or `invalidated`), the most recent first, up to 200,
        each with its participants, source messages and links. `query` keeps those that share a stem with it. Raises
        NotFoundError for an unknown character."""
        if status not in ("active", "invalidated"):
            raise ValidationFailedError(_BAD_STATUS)

        def work(connection: Connection) -> list[dict[str, Any]]:
            if not repository.character_exists(connection, character_id):
                raise NotFoundError(_NO_CHARACTER)
            ids = None
            if query is not None and query.strip():
                languages = repository.search_languages(connection, character_id)
                ids = repository.matching_episode_ids(connection, query, languages, SEARCH_CANDIDATES)
            return repository.list_episodes(connection, character_id, conversation_id, status, ids, MAX_EPISODES)

        return read(self._engine, work)

    def summaries(self, conversation_id: str) -> list[dict[str, Any]]:
        """Returns every summary checkpoint of the conversation in any status, oldest range first. Raises NotFoundError
        for an unknown or deleted conversation."""

        def work(connection: Connection) -> list[dict[str, Any]]:
            _require_conversation(connection, conversation_id)
            return repository.conversation_summaries(connection, conversation_id)

        return read(self._engine, work)

    def relationship(self, conversation_id: str, character_id: str | None = None) -> dict[str, Any]:
        """Returns the relationship state of the member `character_id` of the conversation: `written` (false before any
        run wrote one), the narrative, expectations, boundaries, emotional state, topic, open threads, goals, narrative
        changes, recent events, the `description` in words, the `bands` per dimension and the four `values`, which the
        Studio shows as advanced. The topic is the one that scores the memories of the next reply (topic_of_the_moment),
        not a stored column. Raises NotFoundError for an unknown or deleted conversation and for an unknown member."""

        def work(connection: Connection) -> dict[str, Any]:
            member, _ = _member(connection, conversation_id, character_id)
            row = repository.relationship_row(connection, member)
            newest = message_repository.last_visible(connection, conversation_id)
            if row is not None and newest is not None:
                row["current_topic"] = topic_of_the_moment(connection, member, newest.seq)
            return _relationship(row)

        return read(self._engine, work)

    def relationship_history(self, conversation_id: str, character_id: str | None = None) -> list[dict[str, Any]]:
        """Returns the newest 200 rows of the change log of the member `character_id`, each with its reason and source
        messages. Raises NotFoundError as `relationship` does."""

        def work(connection: Connection) -> list[dict[str, Any]]:
            member, _ = _member(connection, conversation_id, character_id)
            return repository.state_history(connection, member, MAX_HISTORY)

        return read(self._engine, work)


def memory_detail(connection: Connection, memory_id: str) -> dict[str, Any]:
    """Returns the memory with its `sources` (see `memory_sources`) and the other memories of its conflict group as
    `conflict`, on the caller's connection. Raises NotFoundError for an unknown memory."""
    memory = repository.get_memory(connection, memory_id)
    if memory is None:
        raise NotFoundError(_NO_MEMORY)
    memory["sources"] = repository.memory_sources(connection, memory_id)
    memory["conflict"] = repository.conflict_peers(connection, memory)
    return memory


def _checked_by_hand(content: str, kind: str) -> str:
    """Returns the text of a memory by hand once it passes the limits and the content guard, for a kind the user can
    write."""
    if not 1 <= len(content) <= MAX_CONTENT_CHARS:
        raise ValidationFailedError(_BAD_CONTENT)
    if kind not in MANUAL_KINDS:
        raise ValidationFailedError(_BAD_KIND)
    guard_text(content, CONTENT_LABEL)
    return content


def _member(connection: Connection, conversation_id: str, character_id: str | None) -> tuple[MemberKey, str]:
    """Returns the member of the conversation, its first one when `character_id` is None, and the language of the
    conversation. Raises NotFoundError for an unknown or deleted conversation and for a character that is not in it."""
    owner = repository.conversation_owner(connection, conversation_id, character_id)
    if owner is None:
        raise NotFoundError(_NO_CONVERSATION)
    return owner


def _by_hand(
    member: MemberKey, language: str, content: str, kind: str, importance: int, *, valid_from: str
) -> NewMemory:
    """Returns a memory that rests on the user's word: `user_confirmed` with confidence 1.0, lasting, active, with no
    subject and no value."""
    return NewMemory(
        id=new_id(),
        character_id=member.character_id,
        conversation_id=member.conversation_id,
        kind=kind,
        content=content,
        subject_key=None,
        value_text=None,
        provenance="user_confirmed",
        durability="lasting",
        importance=importance,
        confidence=1.0,
        valid_from=valid_from,
        expires_at=None,
        fingerprint=fingerprint(content, language),
        language=language,
    )


def _insert_by_hand(connection: Connection, memory: NewMemory, now: str) -> dict[str, Any]:
    insert_memory(connection, memory, now)
    index_memory(connection, memory.id, memory.content, None, memory.language)
    return memory_detail(connection, memory.id)


def _subject_value(memory: DoubtMemory) -> tuple[str | None, str | None]:
    return memory.subject_key, value_hash(memory.value_text, memory.language)


def _require_conversation(connection: Connection, conversation_id: str) -> None:
    if not repository.conversation_exists(connection, conversation_id):
        raise NotFoundError(_NO_CONVERSATION)


def _relationship(row: dict[str, Any] | None) -> dict[str, Any]:
    """Shapes the stored state for the Studio. Without a row every list is empty and the values are the starting ones
    of an empty state, which the caller can tell by `written` being false."""
    if row is None:
        row = {
            **INITIAL_VALUES,
            "narrative": "",
            "expectations": "",
            "boundaries": "",
            "emotional_state": None,
            "current_topic": None,
            "open_threads": [],
            "goals": [],
            "narrative_changes": [],
            "recent_events": [],
            "updated_at": None,
        }
        written = False
    else:
        written = True
    bands = {dimension: _BANDS[dimension][band(row[dimension])] for dimension in DIMENSIONS}
    description = row["narrative"] or (", ".join(bands[dimension] for dimension in DIMENSIONS) if written else "")
    return {
        "written": written,
        "description": description,
        "narrative": row["narrative"],
        "expectations": row["expectations"],
        "boundaries": row["boundaries"],
        "emotional_state": row["emotional_state"],
        "current_topic": row["current_topic"],
        "open_threads": row["open_threads"],
        "goals": row["goals"],
        "narrative_changes": row["narrative_changes"],
        "recent_events": row["recent_events"],
        "bands": bands,
        "values": {dimension: row[dimension] for dimension in DIMENSIONS},
        "updated_at": row["updated_at"],
    }
