"""DiagnosticsService: the diagnostic mode of docs/frontend.md (Memory Studio, Diagnostica) over the stored prompt
assemblies of docs/data-model.md.

The mode is the application setting `app.diagnostic_mode`, off by default. While it is off the reads answer 404 as if
the records did not exist. One read works without it, `memories_behind`: it names the memories of a reply in plain
words, for **Perché questa risposta** in the chat, and nothing else of the record.

`assembly_record` is the one place that turns a built prompt into the stored row; it keeps token counts, ids, scores and
the corrective notes, and the prompt text only while the mode is on. Reads open one read transaction and the switch one
write transaction. No text of a message, memory or prompt is ever logged here.
"""

from collections.abc import Callable, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.context.builder import LORE_ACTIVATED, LORE_CONSTANT, Assembly, ContextSettings
from lyrveil.context.lore import LoreItem, content_hash
from lyrveil.domain.errors import NotFoundError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.memory.profile import shown_order
from lyrveil.memory.retrieval import estimate_tokens
from lyrveil.persistence import assemblies as repository
from lyrveil.persistence import memory_studio
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.assemblies import NewAssembly
from lyrveil.persistence.settings import DIAGNOSTIC_MODE

_MODE_OFF = "La modalità diagnostica non è attiva."
_NO_RECORD = "Per questa risposta non c'è nessuna traccia diagnostica."
_NO_CONVERSATION = "La conversazione non esiste."
_NO_MESSAGE = "Il messaggio non esiste."


def _utc_now() -> datetime:
    return datetime.now(UTC)


# Where a memory stood in the prompt: among the recalled ones of block 5, or in the profile of the user (block 13).
RECALLED = "recalled"
IN_PROFILE = "profile"
KEPT = "kept"
CUT = "cut"


def _lore_ref(item: LoreItem, status: str) -> dict[str, Any]:
    return {
        "entry_id": item.entry_id,
        "book_id": item.book_id,
        "content_hash": content_hash(item.content),
        "matched_key": item.matched_key,
        "block": LORE_CONSTANT if item.constant else LORE_ACTIVATED,
        "status": status,
    }


def assembly_record(
    assembly: Assembly,
    settings: ContextSettings,
    *,
    conversation_id: str,
    message_id: str,
    variant_id: str,
    notes: Sequence[str],
    keep_prompt: bool,
) -> NewAssembly:
    """Returns the row that records `assembly`, built with `settings`, for the reply `message_id` / `variant_id`.

    `blocks` holds the token count of each block, the budgets (the window, the reply reserve, the safety margin, the
    room left for the prompt and the targets of memories and summaries), the corrective `notes` of the anchor, the
    reductions applied, the history size, the seq its oldest message has (`history_from`, which the summaries read: ADR
    0096) and the gaps no summary covers. `memory_refs` holds each memory or episode with
    its score and the parts of the score, but not its text, which is read from the memory when shown, and with the chat
    it was learned in (`conversation_id`), which the purge of that chat looks for. The recalled ones come first, then
    the facts of the profile, whose `place` is `profile` and whose `score` is null, because nothing scored them.
    `quoted` tells that the user's own words stood under the memory (ADR 0098), and never which ones.
    `lore_refs` holds
    each lore entry that was active for the reply: the kept ones first (block 11's, then block 12's), then the cut ones,
    each with its id, book, `content_hash`, `matched_key`, `block` (`lore_constant` or `lore_activated`) and `status`
    (`kept` or `cut`), and never its text. The prompt text is kept only when `keep_prompt` is true (diagnostic mode).
    """
    blocks = {
        "blocks": dict(assembly.blocks),
        "budgets": {
            "context_limit": assembly.context_limit,
            "reply_reserve": assembly.max_length,
            "safety_margin": settings.safety_margin_tokens,
            "available": assembly.available,
            "memory_target": settings.memory_target_tokens,
            "summary_target": settings.summary_target_tokens,
        },
        "example_count": assembly.example_count,
        "notes": list(notes),
        "reductions": list(assembly.reductions),
        "gaps": [list(gap) for gap in assembly.gaps],
        "history_count": len(assembly.history_seqs),
        "history_from": assembly.recent_from,
        "current_truncated": assembly.current_truncated,
    }
    refs = [
        {
            "id": item.id,
            "type": item.item_type,
            "kind": item.kind,
            "status": item.status,
            "label": item.label,
            "score": item.score,
            "token_cost": item.token_cost,
            "conversation_id": item.conversation_id,
            "parts": asdict(item.parts),
            "place": RECALLED,
            "quoted": bool(item.quote),
        }
        for item in assembly.memories
    ]
    refs += [
        {
            "id": fact.id,
            "type": "memory",
            "kind": fact.kind,
            "status": "active",
            "label": "",
            "score": None,
            "token_cost": estimate_tokens(fact.line),
            "conversation_id": fact.conversation_id,
            "parts": {},
            "place": IN_PROFILE,
            "quoted": False,
        }
        for fact in shown_order(assembly.profile)
    ]
    lore_refs = [
        *(_lore_ref(item, KEPT) for item in assembly.lore),
        *(_lore_ref(item, CUT) for item in assembly.lore_cut),
    ]
    return NewAssembly(
        id=new_id(),
        conversation_id=conversation_id,
        message_id=message_id,
        variant_id=variant_id,
        blocks=blocks,
        memory_refs=refs,
        summary_ids=list(assembly.summary_ids),
        token_total=assembly.token_total,
        context_limit=assembly.context_limit,
        prompt_text=assembly.prompt.text if keep_prompt else None,
        lore_refs=lore_refs,
    )


class DiagnosticsService:
    """The diagnostic switch and the reads of stored assemblies on `engine`. `clock` returns the aware current time."""

    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._clock = clock

    def enabled(self) -> bool:
        """Tells whether diagnostic mode is on."""
        return read(self._engine, lambda connection: settings_repository.get_flag(connection, DIAGNOSTIC_MODE, False))

    def set_enabled(self, enabled: bool) -> bool:
        """Turns diagnostic mode on or off and returns the new state. Turning it off keeps the stored rows but they are
        no longer shown; the prompt text of replies built from now on is not stored."""
        now = to_utc_text(self._clock())
        write(self._engine, lambda connection: settings_repository.set_flag(connection, DIAGNOSTIC_MODE, enabled, now))
        return enabled

    def replies(self, conversation_id: str) -> list[dict[str, Any]]:
        """Returns the conversation's replies that have a stored assembly, newest first: `message_id`, `seq`, the
        start of the reply (`excerpt`), `token_total`, `context_limit` and `created_at`. Raises NotFoundError while the
        mode is off and for an unknown conversation."""

        def work(connection: Connection) -> list[dict[str, Any]]:
            _require_enabled(connection)
            if not memory_studio.conversation_exists(connection, conversation_id):
                raise NotFoundError(_NO_CONVERSATION)
            return repository.for_conversation(connection, conversation_id)

        return read(self._engine, work)

    def reply(self, message_id: str) -> dict[str, Any]:
        """Returns the stored assembly of a reply: its ids, `token_total`, `context_limit`, the `blocks` token counts,
        the `budgets`, the `notes`, `reductions`, `gaps`, `example_count`, `history_count`, `current_truncated`, the
        `memories` (id, type, kind, status, label, `place`, `quoted`, score, parts, token cost, the memory's current
        `content`, null once it is deleted, and `origin_title`, the title of the other chat it was learned in, null for
        a memory of this chat), the `lore_refs` (as stored, with the entry's current `title` and its book's
        `book_name`, both null once the entry is deleted), the `summaries` it used, the `generation` record of its
        variant (lyrveil.services.generation_record), null for a reply written before it existed, and the `prompt_text`,
        null unless it was stored. Raises NotFoundError while the mode is off and for a reply with no stored
        assembly."""

        def work(connection: Connection) -> dict[str, Any]:
            _require_enabled(connection)
            stored = repository.for_message(connection, message_id)
            if stored is None:
                raise NotFoundError(_NO_RECORD)
            memories = _memories_now(connection, stored["memory_refs"], stored["conversation_id"])
            stored_lore: list[dict[str, Any]] = stored["lore_refs"]
            names = repository.lore_names(connection, [ref["entry_id"] for ref in stored_lore])
            lore = [
                {
                    **ref,
                    "title": names[ref["entry_id"]][0] if ref["entry_id"] in names else None,
                    "book_name": names[ref["entry_id"]][1] if ref["entry_id"] in names else None,
                }
                for ref in stored_lore
            ]
            detail = dict(stored["blocks"])
            return {
                "message_id": stored["message_id"],
                "conversation_id": stored["conversation_id"],
                "variant_id": stored["variant_id"],
                "created_at": stored["created_at"],
                "token_total": stored["token_total"],
                "context_limit": stored["context_limit"],
                **detail,
                "memories": memories,
                "lore_refs": lore,
                "summaries": repository.summary_rows(connection, stored["summary_ids"]),
                "generation": stored["generation"],
                "prompt_text": stored["prompt_text"],
            }

        return read(self._engine, work)

    def memories_behind(self, message_id: str) -> dict[str, Any]:
        """Returns the memories that were in the prompt of the version of the message shown now, whatever the mode.

        `recorded` is false when nothing is stored for that version: it was written by hand or stopped, it is older
        than the assemblies a chat keeps, or the message is not a text reply. `memories` holds, the recalled ones first
        and then the facts of the profile (`place`), each one's `id`, `type` (`memory` or `episode`), `kind`, `quoted`,
        the current `content` (null once it is deleted), the chat it was learned in (`conversation_id`) and
        `origin_title`, that chat's title when it is not the reply's own. Raises NotFoundError for a message that does
        not exist or was deleted."""

        def work(connection: Connection) -> dict[str, Any]:
            found = repository.memories_of_shown_version(connection, message_id)
            if found is None:
                raise NotFoundError(_NO_MESSAGE)
            conversation_id, refs = found
            if refs is None:
                return {"recorded": False, "memories": []}
            return {"recorded": True, "memories": _memories_now(connection, refs, conversation_id)}

        return read(self._engine, work)

    def record(
        self,
        assembly: Assembly,
        settings: ContextSettings,
        *,
        conversation_id: str,
        message_id: str,
        variant_id: str,
        notes: Sequence[str],
    ) -> bool:
        """Stores the assembly of a delivered reply in one write transaction, with the prompt text only if diagnostic
        mode is on at that moment, and returns whether the text was stored. Always records the counts, so turning the
        mode on later still has the earlier replies' blocks and memories. Blocks: run it in a thread."""
        used = {memory.conversation_id for memory in assembly.memories}
        used |= {fact.conversation_id for fact in assembly.profile}
        origins = {origin for origin in used if origin is not None}

        def work(connection: Connection) -> bool:
            keep = settings_repository.get_flag(connection, DIAGNOSTIC_MODE, False)
            if keep and len(repository.conversation_titles(connection, sorted(origins))) < len(origins):
                # A chat whose memories are in this prompt was deleted while the reply was written: its purge has
                # already passed, so the text would outlive it (ADR 0063).
                keep = False
            new = assembly_record(
                assembly,
                settings,
                conversation_id=conversation_id,
                message_id=message_id,
                variant_id=variant_id,
                notes=notes,
                keep_prompt=keep,
            )
            repository.insert(connection, new, to_utc_text(self._clock()))
            return keep

        return write(self._engine, work)


def _memories_now(connection: Connection, refs: Sequence[dict[str, Any]], own: str) -> list[dict[str, Any]]:
    """Returns the stored references of a reply of the chat `own` with their `place`, whether the user's words stood
    under them (`quoted`) and what is true now: the memory's `content`, null once it is deleted, the chat it was learned
    in (`conversation_id`), and `origin_title`, the title of that chat when it is another one and still exists."""
    lines = repository.memory_lines(connection, [ref["id"] for ref in refs])
    # A row stored before P21.6 names no chat: its memories were all of the reply's own.
    origins = [ref.get("conversation_id") or own for ref in refs]
    titles = repository.conversation_titles(connection, sorted({origin for origin in origins if origin != own}))
    return [
        {
            **ref,
            # A row stored before P25.4 names no place, and one before P25.5 no quotation: there was none.
            "place": ref.get("place") or RECALLED,
            "quoted": ref.get("quoted", False),
            "content": lines.get(ref["id"]),
            "conversation_id": origin,
            "origin_title": titles.get(origin),
        }
        for ref, origin in zip(refs, origins, strict=True)
    ]


def _require_enabled(connection: Connection) -> None:
    if not settings_repository.get_flag(connection, DIAGNOSTIC_MODE, False):
        raise NotFoundError(_MODE_OFF)
