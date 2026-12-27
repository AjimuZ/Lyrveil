"""ChatInferenceService: the handler of `chat_reply` and `chat_regenerate`, which streams a reply into its variant.

docs/backend.md (Streaming persistence, Job handlers). A run fills the `streaming` variant its job names and
never adds one, so a second run overwrites the same variant. Each token goes to the event hub as
`message.delta` as soon as the runtime yields it. The text is written to the variant and the message every
FLUSH_INTERVAL_S seconds and at the end, each time in its own short transaction, so no transaction stays open
while the reply streams. After a crash the reply keeps what was written: `recover_interrupted_replies` marks it
`interrupted` at the next start, or lets a voice message that had no text yet begin again.

The prompt is built by lyrveil.context.builder.ContextBuilder (docs/memory-engine.md, Context composition) in the
family of `ReplySettings.template`, with the runtime's own token counts, the character's length band as `max_length`,
the conversation's memories and summaries, and the adaptive notes that the checks of the last replies started. Every
token passes through the V2 and V3 cut and the card's ReplyNormalizer (lyrveil.consistency.normalizer) in `_stream`,
and only the text the normalizer releases is published and stored, so the client, the database and later prompts all
see the normalized reply. Each released sentence is checked (lyrveil.consistency.checks): a V4 hit ends the reply
`failed` with a notice, and a V6, V10 or V11 hit stops the first generation, publishes `message.restarted` and
generates once more with the matching note in the anchor; an empty reply (V1) is generated once more too. No message
text, prompt or token is ever logged: the assembly is logged as counts, and the checks by their ids.

A reply answers every message the user wrote since the character's last one (ADR 0100). A message sent before the reply
shows any text joins it (lyrveil.services.messages.MessageService.send), and the run then generates again from a prompt
that holds it. When a voice note joined it that has no text yet, the run gives its job back at no cost, and the job
waits for the transcript (ADR 0094).

A new version asked with a direction (ADR 0101) reads it from its own variant and closes the anchor with it
(lyrveil.context.direction), in every generation of the run. No other prompt reads it.

A reply that the user will hear (ADR 0095; lyrveil.services.spoken_replies) has another anchor and shows no text until
it is whole: nobody reads along while a voice message is recorded. Its text is then stored and announced like any other,
and its sound follows as a job of its own, so nothing that happens to the sound can lose the text.

Right after a finished reply is stored, its prompt assembly is recorded for the diagnostic view
(lyrveil.services.diagnostics); a failure there is logged and never fails the reply. After the reply is announced, the
use of its memories is recorded and the memory extraction trigger
runs (lyrveil.services.memory_extraction.queue_extraction_if_due), each in its own transaction, so a failure there
never undoes the reply. A regenerated reply that extraction had already passed also queues its re-evaluation
(queue_reevaluation), since its regeneration invalidated what the earlier variant supported. Last comes the question
whether the character would like to send a photo (lyrveil.services.image_proposal_rules.queue_proposal_if_due).

Before all that, a reply of a group that asks another member something gets the answer of that one: an empty message of
its own, announced with `message.created`, that an ordinary job fills (lyrveil.services.rounds.answer_question, ADR
0120).
"""

import json
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime, tzinfo

import anyio
from anyio import to_thread
from sqlalchemy import Connection, Engine

from lyrveil.catalog import TextTemplate
from lyrveil.consistency.checks import (
    BLOCKING,
    NOTE_REPLIES,
    PREVIOUS_REPLIES,
    STOPPING,
    CheckRules,
    SentenceSplitter,
    TurnCutoff,
    active_notes,
    check_reply,
    first_stop,
    note_text,
    recorded_checks,
)
from lyrveil.consistency.normalizer import NormalizedReply, NormalizerRules, ReplyNormalizer
from lyrveil.context.blocks import MAX_NOTES, spoken_length, state_lines
from lyrveil.context.builder import (
    Assembly,
    ContextBuilder,
    ContextRequest,
    ContextSettings,
    StateText,
    SummaryText,
    split_messages,
)
from lyrveil.context.chat_words import Companion
from lyrveil.context.dictation import Dictation, dictation_of
from lyrveil.context.direction import directed_length, direction_line
from lyrveil.context.lore import LoreSource
from lyrveil.context.photo_context import SentPhoto, photo_lines, proposal_line
from lyrveil.context.time_context import day_markers, time_lines
from lyrveil.domain.conversations import ConversationStatus, Member, MemberKey
from lyrveil.domain.errors import ContentPolicyBlockedError
from lyrveil.domain.identifiers import from_utc_text, to_utc_text
from lyrveil.domain.messages import (
    PENDING,
    Author,
    Direction,
    Message,
    MessageStatus,
    VariantStatus,
    content_hash,
    message_document,
)
from lyrveil.jobs.handlers import (
    INTERNAL,
    LEASE_LOST,
    JobDone,
    JobFailedError,
    JobOutcome,
    JobPreemptedError,
    RunContext,
    StopReason,
)
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import JOB_INTERRUPTED, Job, JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.memory.summaries import SummarySettings
from lyrveil.memory.window import ExtractionSettings
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import images as image_repository
from lyrveil.persistence import lore as lore_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence import personas as persona_repository
from lyrveil.persistence import relationship as state_repository
from lyrveil.persistence import scenarios as scenario_repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence import summaries as summary_repository
from lyrveil.ports.events import (
    MESSAGE_COMPLETED,
    MESSAGE_CREATED,
    MESSAGE_DELTA,
    MESSAGE_FAILED,
    MESSAGE_RESTARTED,
    MESSAGE_UPDATED,
    TYPING_STARTED,
    TYPING_STOPPED,
    Announcement,
    EventPublisher,
)
from lyrveil.ports.text_runtime import (
    FinishReason,
    RuntimeStreamDroppedError,
    TextRequest,
    TextRuntime,
    TextRuntimeError,
)
from lyrveil.prompts.formatter import PromptFormatter, formatter_for
from lyrveil.services.diagnostics import DiagnosticsService
from lyrveil.services.generation_record import (
    VOICE,
    Turn,
    generation_record,
    recorded_direction,
    recorded_turn,
    recorded_voice,
    voice_record,
)
from lyrveil.services.image_proposal_rules import queue_proposal_if_due, waiting_proposal
from lyrveil.services.invalidation import InvalidationService
from lyrveil.services.lore_matcher import active_lore
from lyrveil.services.memory_extraction import queue_extraction_if_due, queue_reevaluation, topic_of_the_moment
from lyrveil.services.memory_retrieval import FtsMemoryRetriever, user_profile
from lyrveil.services.rounds import answer_question
from lyrveil.services.shown_jobs import remove_placeholder
from lyrveil.services.spoken_replies import SpokenReplies
from lyrveil.services.summaries import queue_summary_if_due

# docs/backend.md (Streaming persistence): the streamed text reaches the database at least this often.
FLUSH_INTERVAL_S = 2.0
# The newest messages a prompt reads before the token budget trims them; the summaries cover what lies before.
MAX_HISTORY_MESSAGES = 100
_NOTHING_TO_ANSWER = "Non c'è un messaggio a cui rispondere."
# The job error of a reply that came out empty (V1) twice, and of one that V4 blocked.
REPLY_EMPTY = "REPLY_EMPTY"
CONTENT_POLICY_BLOCKED = ContentPolicyBlockedError.code
# What a reply that V4 blocked keeps instead of its text: fixed, so it never quotes the reply.
BLOCKED_NOTICE = "Questa risposta è stata bloccata: accostava minori e contenuti sessuali."

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class ReplySettings:
    """What a reply request takes besides the chat.

    P02 has no settings store yet, so the defaults are the documented ones: the `mistral_v3_tekken` family of
    `rocinante-x-12b`, the default text profile of both tiers (ADR 0045), the `nemo` chat preset of docs/prompting.md
    (Sampler presets) and `llm.max_length` 400. A sampler field left at None is not sent. `max_length` is the ceiling of
    every length band: the request sends the character's band, capped by it. The user is not a setting: each request
    names the conversation's own persona (ADR 0048).
    """

    template: TextTemplate = "mistral_v3_tekken"
    max_length: int = 400
    temperature: float | None = 0.8
    top_p: float | None = 0.95
    top_k: int | None = 0
    min_p: float | None = 0.05
    rep_pen: float | None = 1.05
    rep_pen_range: int | None = 512
    dry_multiplier: float | None = 0.8
    dry_base: float | None = 1.75
    dry_allowed_length: int | None = 2
    dry_penalty_last_n: int | None = 320
    dry_sequence_breakers: tuple[str, ...] | None = ("\n", ":", '"', "*")


ReplySource = ReplySettings | Callable[[], ReplySettings]
"""Reply settings, fixed or read again for each job: `ActivePrompting.replies` follows the loaded text model."""


def current_settings(source: ReplySource | None) -> ReplySettings:
    """Returns the settings `source` gives now: the value itself, or what the callable returns; defaults for None."""
    if source is None:
        return ReplySettings()
    return source() if callable(source) else source


@dataclass(frozen=True)
class _Reply:
    """The reply a run fills: the message, its variant, the chat it belongs to, the `direction` its variant was asked
    with, None for most, whether it is `spoken`, a voice message (ADR 0095), and the `turn` that a member of a group
    writes in when no text of the user called it (ADR 0120)."""

    message_id: str
    variant_id: str
    seq: int
    conversation_id: str
    character_id: str
    direction: Direction | None = None
    spoken: bool = False
    turn: Turn | None = None

    @property
    def member(self) -> MemberKey:
        """The character that writes, in its chat."""
        return MemberKey(self.conversation_id, self.character_id)


@dataclass(frozen=True)
class _Generated:
    """A finished reply: its normalized text, the size of its last prompt, the memories and episodes its block 5
    held, its `checks_json` (`_checks_record`), its `generation_params_json` (`generation_record`), the assembly of
    its last prompt with the corrective notes of that prompt's anchor, which the diagnostic record keeps, and whether it
    is a voice message."""

    text: str
    status: MessageStatus
    prompt_tokens: int
    memory_ids: tuple[str, ...]
    checks: Mapping[str, object]
    params: Mapping[str, object]
    assembly: Assembly
    notes: tuple[str, ...]
    spoken: bool


@dataclass
class _Pipeline:
    """What stands between the runtime and the client during one generation: the V2 and V3 cut, the card's
    normalizer, and the sentence splitter of the streaming checks."""

    cutoff: TurnCutoff
    normalizer: ReplyNormalizer
    sentences: SentenceSplitter


@dataclass(frozen=True)
class _Start:
    """The start of a run: how long its job had waited since it was queued, failed runs included, and the monotonic
    time `at` which it began."""

    wait_s: float
    at: float


@dataclass(frozen=True)
class _Pass:
    """One generation streamed: `stopped` names the check that discarded it, and then `normalized` is None; otherwise
    `normalized` is the delivered text and `finish` how the generation ended. Of a delivered one, `raw` is the text as
    the model wrote it, `prompt_s` the time from the request to its first token and `writing_s` from there to its
    end."""

    normalized: NormalizedReply | None
    finish: FinishReason
    stopped: str | None = None
    raw: str = ""
    prompt_s: float = 0.0
    writing_s: float = 0.0


class _JoinedError(Exception):
    """A message joined the reply before a generation showed any text, so its prompt lacks it: `seq` is the reply's new
    number. Never leaves `_generate`."""

    def __init__(self, seq: int) -> None:
        super().__init__(seq)
        self.seq = seq


class _NothingSaidError(Exception):
    """A voice message came out empty (V1): the model wrote only gestures or emoji, which nobody can say. A written
    reply may be made of them, so it is generated once more as one. Never leaves `_generate`."""


class _CheckFailedError(JobFailedError):
    """A reply check ended the run for good: `check` is V1 (empty twice) or V4 (blocked). `text` is what the reply
    keeps, "" or BLOCKED_NOTICE, and `checks` its `checks_json`. Never retried by the scheduler."""

    def __init__(self, code: str, check: str, text: str, checks: Mapping[str, object]) -> None:
        super().__init__(code, retryable=False)
        self.check = check
        self.text = text
        self.checks = checks


def _checks_record(normalized: Mapping[str, int], checks: Mapping[str, int], restarts: list[str]) -> dict[str, object]:
    """Returns a variant's `checks_json`: the normalizer's counts, the counts of the reply checks that fired on the
    delivered text (V2 and V3 included), the check that discarded each earlier generation, oldest first, and their
    number."""
    return {
        "normalizer": dict(normalized),
        "checks": dict(checks),
        "restarts": list(restarts),
        "regenerations": len(restarts),
    }


def _anchor_notes(wanted: ContextRequest, corrected: str | None) -> tuple[str, ...]:
    """Returns the notes of the anchor, MAX_NOTES at most: the one of `corrected`, the check that discarded a generation
    of this reply, when there is one, then the adaptive ones."""
    correction = () if corrected is None else (note_text(corrected, wanted.card, wanted.persona, wanted.language),)
    return (*correction, *wanted.notes)[:MAX_NOTES]


def _presence(reply: _Reply) -> dict[str, str]:
    """Returns the data of `typing.stopped`, and of `typing.started` for a written reply."""
    return {"conversation_id": reply.conversation_id, "character_id": reply.character_id}


def _started(reply: _Reply) -> dict[str, object]:
    """Returns the data of `typing.started`, which says when the character is recording a voice message."""
    return {**_presence(reply), **({"recording": True} if reply.spoken else {})}


def _utf16_length(text: str) -> int:
    # Delta offsets count UTF-16 code units, the unit of JavaScript string indices in the browser client.
    return len(text.encode("utf-16-le")) // 2


def _store(
    connection: Connection,
    reply: _Reply,
    text: str,
    message_status: MessageStatus,
    variant_status: VariantStatus,
    checks: Mapping[str, object] | None = None,
    params: Mapping[str, object] | None = None,
) -> Message:
    """Writes `text` and the statuses into the reply's variant and message, and returns the message. `checks` and
    `params`, when given, become the variant's `checks_json` and `generation_params_json`; otherwise those columns are
    left as they are."""
    columns: dict[str, object] = {"content": text, "content_hash": content_hash(text), "status": variant_status.value}
    if checks is not None:
        columns["checks_json"] = json.dumps(checks, ensure_ascii=False)
    if params is not None:
        columns["generation_params_json"] = json.dumps(params, ensure_ascii=False)
    repository.update_variant(connection, reply.variant_id, **columns)
    repository.update_message(connection, reply.message_id, content=text, status=message_status.value)
    message = repository.get_message(connection, reply.message_id)
    assert message is not None
    return message


def _failure(error: Exception) -> tuple[str, bool]:
    """Returns the job error code of a failed run and whether the scheduler retries that kind of failure."""
    if isinstance(error, TextRuntimeError):
        return error.code, True
    if isinstance(error, JobFailedError):
        return error.code, error.retryable
    return INTERNAL, False


def reply_request(
    assembly: Assembly, formatter: PromptFormatter, settings: ReplySettings, genkey: str, names: Sequence[str]
) -> TextRequest:
    """Returns the runtime request of a built reply prompt, with the reply settings' samplers and the family's stop
    sequences for `names`, those of the people that the reply does not write for (ContextRequest.stop_names). Replies,
    proactive messages and image captions share it, so a caption is sampled as the character's replies are."""
    return TextRequest(
        prompt=assembly.prompt.text,
        max_context_length=assembly.context_limit,
        max_length=assembly.max_length,
        genkey=genkey,
        temperature=settings.temperature,
        top_p=settings.top_p,
        top_k=settings.top_k,
        min_p=settings.min_p,
        rep_pen=settings.rep_pen,
        rep_pen_range=settings.rep_pen_range,
        dry_multiplier=settings.dry_multiplier,
        dry_base=settings.dry_base,
        dry_allowed_length=settings.dry_allowed_length,
        dry_penalty_last_n=settings.dry_penalty_last_n,
        dry_sequence_breakers=settings.dry_sequence_breakers,
        stop_sequence=formatter.stop_sequences(*names),
    )


def load_context_request(
    connection: Connection,
    conversation_id: str,
    before_seq: int,
    *,
    now: datetime,
    previous_memory_ids: frozenset[str] = frozenset(),
    instruction: str | None = None,
    hint: str = "",
    zone: tzinfo | None = None,
    burst: bool = False,
    character_id: str | None = None,
) -> ContextRequest | None:
    """Reads what the reply at `before_seq` is built from: the character's whole card, the conversation's persona with
    its note as they are now (lyrveil.persistence.personas.chat_persona), the newest MAX_HISTORY_MESSAGES readable
    messages before it, the scenario copy the chat started with, the chat's active checkpoints, its state as block 4
    (empty until a run has written one), and as `notes` the adaptive notes that the checks recorded on its last replies
    started (lyrveil.consistency.checks.active_notes).

    Everything is keyed by this conversation, so another chat of the same character adds nothing, except to `profile`
    when the two share their memories, and another persona never does; memories are read later by the builder, under the
    same scope. The notes read only replies before `before_seq`, so a regenerated reply gets the notes its first variant
    had. Returns None when no user message has text. The conversation must exist.

    The current message is the newest one of the user. With `burst`, as for a reply, it holds every message the user
    wrote after the character's last one (split_messages, ADR 0100).

    `character_id` is the member of a group that writes (ADR 0090), the first one of the chat when it is None. Its card,
    state, notes, memories, books and last photo are read, and nothing that another member keeps; `company` holds the
    others' cards, and `former` those of who left the group. In a group the request has no current message: the history
    goes on to the newest message before `before_seq`, replies of other members included, and `answered_from` tells
    where the messages it answers start.

    With an `instruction`, also an empty one that the caller fills later, the request is a proactive message's, or that
    of a photo the character offered (ADR 0117): it has no current message, every readable message before `before_seq`
    is history, and `hint` joins the memory query. It then never returns None.

    With a `zone` (LYRVEIL_TZ) and `chat.real_time` on (its default, ADR 0061) the request carries the time lines of
    block 4 (docs/scheduler.md, Time context): the local date and part of the day of `now`, the time since the newest
    history message and the real-time line, the zone that dates its memories (ADR 0078), and the marker of each new day
    of the history. A marker depends on the message and the one before it in the chat, also when that one is no longer
    read, so the text of a message never changes from one prompt to the next. Without a zone, or with the setting off,
    it has none of them.

    `topic` is what the last extraction run said the chat is about
    (lyrveil.services.memory_extraction.topic_of_the_moment). It only scores the memories: no prompt line shows it.

    `profile` holds the few sure facts about the user that every prompt of the chat shows
    (lyrveil.services.memory_retrieval.user_profile, ADR 0097), as the memories are now, also for a reply written again.

    `photo` tells the place and the clothes of the last photo of the character that this chat shows before
    `before_seq`, while it is recent (lyrveil.context.photo_context.photo_lines, ADR 0083). Nothing is stored for it: a
    deleted photo or message, or another variant, changes it at the next prompt. It ends with the photo that the
    character has offered after a message before `before_seq`, while the user has not answered
    (lyrveil.services.image_proposal_rules.waiting_proposal, ADR 0117).

    `debug_mode` is the conversation's (ADR 0063): with it on, the anchor asks the character to agree to everything.

    `lore` holds the active entries of the books this reply reads (lyrveil.persistence.lore.reply_books): the
    character's own book and the worlds linked to the character or to this conversation, never another conversation's.
    Each book's scan window is the newest of the history and the current message, matched in the conversation's
    language (lyrveil.services.lore_matcher.active_lore).
    """
    conversation = conversation_repository.get(connection, conversation_id)
    assert conversation is not None
    member = MemberKey(conversation_id, character_id or conversation.character_id)
    stored = character_repository.get_card(connection, member.character_id)
    assert stored is not None, "a conversation's character cannot be removed while the chat exists"
    company = _companions(connection, conversation.members, member.character_id)
    reader = conversation.member(member.character_id)
    # One more than the prompt reads: it only tells whether the first message of the history opens its day.
    stored_messages = repository.prompt_messages(connection, conversation_id, before_seq, MAX_HISTORY_MESSAGES + 1)
    messages = stored_messages[-MAX_HISTORY_MESSAGES:]
    current: Message | None = None
    dictation: Dictation | None = None
    answered_from: int | None = None
    if instruction is None and not company:
        answered_seq = repository.last_character_seq(connection, conversation_id, before_seq) if burst else None
        split = split_messages(messages, answered_seq)
        if split is None:
            return None
        history, current = split
        dictation = dictation_of(messages, current)
    else:
        history = [message for message in messages if message.author is not Author.SYSTEM]
    if instruction is None and company:
        newest = next((message for message in reversed(history) if message.author is Author.USER), None)
        if newest is None:
            return None
        # A round is the user's messages in a row: another member may have answered them before this one.
        answered_seq = repository.last_character_seq(connection, conversation_id, newest.seq) if burst else None
        split = split_messages([message for message in history if message.seq <= newest.seq], answered_seq)
        assert split is not None
        answered_from = split[1].seq
    persona = persona_repository.chat_persona(connection, conversation_id)
    others = [other.card for other in company]
    stored_state = state_repository.load_state(connection, member)
    language = conversation.effective_language
    state = (
        StateText() if stored_state is None else StateText(*state_lines(stored_state.state, persona, language, others))
    )
    # The newest NOTE_REPLIES replies start notes, and the one before them tells whether a V7 hit was the second.
    recent = repository.reply_checks(connection, member, before_seq, NOTE_REPLIES + 1)
    started = active_notes([recorded_checks(checks) for checks in recent])
    notes = tuple(note_text(check, stored.card, persona, language) for check in started)
    real_time = zone is not None and settings_repository.get_flag(connection, settings_repository.CHAT_REAL_TIME, True)
    before = [message for message in history if answered_from is None or message.seq < answered_from]
    last = from_utc_text(before[-1].created_at) if before else None
    time: tuple[str, ...] = ()
    markers: dict[str, str] = {}
    if real_time and zone is not None:
        time = time_lines(now, last, zone)
        dated = [message for message in stored_messages if message.author is not Author.SYSTEM]
        lines = day_markers([from_utc_text(message.created_at) for message in dated], zone)
        markers = {message.id: line for message, line in zip(dated, lines, strict=True) if line}
    sent = image_repository.last_photo_of_character(connection, member, before_seq)
    photo: tuple[str, ...] = ()
    if sent is not None:
        shown = SentPhoto(
            scene=json.loads(sent["scene_json"]),
            outfit_key=sent["outfit_key"],
            positive=sent["prompt_positive"],
            sent_at=from_utc_text(sent["sent_at"]),
        )
        photo = photo_lines(shown, stored.card, persona.name, now, zone if real_time else None, others)
    waiting = waiting_proposal(connection, conversation, now)
    if waiting is not None and waiting["message_seq"] < before_seq:
        photo = (*photo, proposal_line(json.loads(waiting["scene_json"])["scene"], persona.name))
    sources = [
        LoreSource(book, tuple(lore_repository.list_entries(connection, book.id, enabled=True)))
        for book in lore_repository.reply_books(connection, member.character_id, conversation_id)
    ]
    window = [message.content for message in (*history, *([] if current is None else [current]))]
    topic = topic_of_the_moment(connection, member, messages[-1].seq) if messages else None
    return ContextRequest(
        character_id=member.character_id,
        conversation_id=conversation_id,
        card=stored.card,
        persona=persona,
        language=language,
        shares_memory=conversation.shares_memory,
        history=history,
        current=current,
        summaries=[
            SummaryText(summary.checkpoint, summary.text)
            for summary in summary_repository.active_summaries(connection, conversation_id)
        ],
        now=now,
        topic=topic,
        scenario=scenario_repository.snapshot_of(connection, conversation_id),
        state=state,
        notes=notes,
        previous_memory_ids=previous_memory_ids,
        instruction=instruction or "",
        hint=hint,
        time=time,
        lore=active_lore(sources, window, language),
        debug_mode=conversation.debug_mode,
        zone=zone if real_time else None,
        photo=photo,
        day_markers=markers,
        profile=user_profile(
            connection,
            character_id=member.character_id,
            conversation_id=conversation_id,
            include_shared=conversation.shares_memory,
            persona=persona,
            now=now,
        ),
        dictation=dictation,
        company=company,
        answered_from=answered_from,
        former=_companions(connection, conversation.past_members, member.character_id),
        joined_later=reader is not None and reader.joined_seq > 0,
    )


def _companions(connection: Connection, members: Sequence[Member], character_id: str) -> tuple[Companion, ...]:
    """Returns those of `members` other than `character_id` with their cards, in their order: () in a private chat."""
    companions: list[Companion] = []
    for member in members:
        if member.character_id == character_id:
            continue
        stored = character_repository.get_card(connection, member.character_id)
        assert stored is not None, "the character of a chat cannot be deleted while the chat exists"
        companions.append(Companion(member.character_id, stored.card))
    return tuple(companions)


def _log_assembly(job_id: str, conversation_id: str, assembly: Assembly) -> None:
    """Logs what the prompt holds as counts only: block sizes, items and reductions, never text."""
    sizes = {f"{name}_tokens": tokens for name, tokens in assembly.blocks.items()}
    logger.info(
        "context_assembled",
        job_id=job_id,
        conversation_id=conversation_id,
        context_limit_tokens=assembly.context_limit,
        available_tokens=assembly.available,
        prompt_tokens=assembly.token_total,
        reply_reserve_tokens=assembly.max_length,
        example_count=assembly.example_count,
        memory_count=len(assembly.memories),
        summary_count=len(assembly.summary_ids),
        gap_count=len(assembly.gaps),
        history_count=len(assembly.history_seqs),
        reduction_count=len(assembly.reductions),
        truncated_count=int(assembly.current_truncated),
        **sizes,
    )
    if not assembly.fits:
        logger.warning(
            "context_over_budget",
            job_id=job_id,
            conversation_id=conversation_id,
            prompt_tokens=assembly.token_total,
            available_tokens=assembly.available,
        )


class ChatInferenceService:
    """Runs one reply per call, as the JobHandler of `chat_reply` and `chat_regenerate` (lyrveil.jobs.handlers).

    `runtime` must be used only under the run's lease, which the scheduler holds. `events` receives each event
    after the change it announces was committed. `extraction` sets the trigger threshold, and `queue` is where the
    trigger queues extraction jobs. `context` holds the prompt budgets and `retriever` finds the memories (by default
    an FtsMemoryRetriever on `engine`). `monotonic` and `flush_interval_s` time the flushes and `clock` gives the
    aware time of retrieval and use counters; tests pass fakes. `spoken` decides which replies are voice messages and
    gives them their sound; without it every reply is written. `proposals` tells whether a photo can be drawn, so that
    the character may offer one after a reply; without it the question is never queued. The selection of a character's
    last reply in a chat is kept in memory for its next one, so a restart only loses that small bonus. The state a run
    leaves, besides the job's own:

    - finished: variant and message `complete` with the whole normalized text, the variant's `checks_json`
      (`_checks_record`) and its `generation_params_json` (lyrveil.services.generation_record), or `interrupted` when
      the runtime reports that someone else aborted the generation; then
      `message.completed`, then `message.created` with the empty message of the member of a group that answers it, when
      one does, then the use of its memories, then a
      `memory_extraction` job when the chat is due, a `summary_checkpoint` job when a summary is due and an
      `image_proposal` job when it is time to ask for one;
    - failed with a retry coming (a retryable failure with attempts left, a lost lease, a preemption):
      message back to `queued` with empty text, so the next run starts clean; then `message.updated`;
    - failed for good: variant and message `failed` with the text released so far; then `message.failed`;
    - blocked by V4: `message.restarted`, then variant and message `failed` with BLOCKED_NOTICE and their
      `checks_json`, then `message.updated` and `message.failed` with CONTENT_POLICY_BLOCKED; empty twice (V1): the
      same with empty text, no `message.restarted` and REPLY_EMPTY;
    - cancelled by the shutdown (`close`): the released text flushed, the reply left `streaming` for the next start
      (recover_interrupted_replies);
    - cancelled by the user (`context.stop`): variant and message `interrupted` with the text released so far, then
      `typing.stopped` and `message.completed`; the scheduler then aborts the generation. A job cancelled while it
      waited to run again loses its placeholder through `cancelled`. A cancellation of any kind that comes after the
      generation ended changes nothing: the reply is finished as above (`_deliver`).

    One run makes at most three generations: the first, one corrective generation after a V6, V10 or V11 hit, and one
    more after an empty reply. Each time a message joins the reply before it shows any text (ADR 0100), the generation
    under way is dropped and made again, with nothing to announce. Each discarded generation that had shown text is
    announced with `message.restarted` and its text is cleared from the database before the next one starts. Text the
    normalizer still held back when a run failed or was cancelled is dropped with it.

    A voice message (ADR 0095) goes through the same states, but its text is stored once, whole, and no `message.delta`
    tells of it. So a run that ends earlier leaves an empty text, and messages can join it until the end. Empty the
    first time (V1), it is generated once more as a written reply. When it is finished, its sound is queued before
    `message.completed`.
    """

    def __init__(
        self,
        engine: Engine,
        runtime: TextRuntime,
        events: EventPublisher,
        settings: ReplySource | None = None,
        *,
        extraction: ExtractionSettings | None = None,
        summaries: SummarySettings | None = None,
        context: ContextSettings | None = None,
        retriever: FtsMemoryRetriever | None = None,
        queue: JobQueue | None = None,
        spoken: SpokenReplies | None = None,
        proposals: bool = False,
        flush_interval_s: float = FLUSH_INTERVAL_S,
        monotonic: Callable[[], float] = time.monotonic,
        clock: Callable[[], datetime] = _utc_now,
        zone: tzinfo = UTC,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._events = events
        self._settings_source = settings
        self._extraction = extraction or ExtractionSettings()
        self._summaries = summaries or SummarySettings()
        self._retriever = retriever or FtsMemoryRetriever(engine)
        self._context = context or ContextSettings()
        self._builder = ContextBuilder(runtime, self._retriever, self._context)
        self._diagnostics = DiagnosticsService(engine, clock)
        self._queue = queue or JobQueue()
        self._spoken = spoken
        self._proposals = proposals
        self._invalidation = InvalidationService(self._queue, zone)
        self._zone = zone
        self._flush_interval_s = flush_interval_s
        self._monotonic = monotonic
        self._clock = clock
        self._closing = False
        # The memory selection of the last finished reply of each member of a chat, the `previous_ids` of its next one.
        self._previous_memories: dict[MemberKey, frozenset[str]] = {}

    @property
    def _settings(self) -> ReplySettings:
        """The reply settings of this job: read again each time, so they follow the loaded text profile."""
        return current_settings(self._settings_source)

    def close(self) -> None:
        """Marks the backend as shutting down. A run cancelled from now on keeps its reply `streaming` with the text
        written so far, instead of treating the cancellation as a lost lease. Call it before cancelling the worker."""
        self._closing = True

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Generates the reply of `job` and returns JobDone with its message and variant ids.

        A job whose variant is no longer waiting (finished by a run whose job state a restart lost, replaced,
        or deleted) is done at once with `skipped`, without touching the runtime; one whose chat was deleted
        is marked failed first. Raises what the scheduler retries or records, a TextRuntimeError, or
        JobFailedError when no user message is left to answer, or JobPreemptedError when a voice note of the chat has no
        transcript yet, after storing the state described on the class.
        """
        reply = await to_thread.run_sync(self._claim, job)
        if reply is None:
            return JobDone({"skipped": True})
        streamed: list[str] = []
        try:
            reply = await self._choose_medium(job, reply)
            self._events.publish(TYPING_STARTED, _started(reply))
            generated = await self._generate(job, reply, context, streamed)
        except anyio.get_cancelled_exc_class():
            with anyio.CancelScope(shield=True):
                await self._cancelled(job, reply, "".join(streamed), context.stop.reason)
            raise
        except Exception as error:
            with anyio.CancelScope(shield=True):
                await self._failed(job, reply, "".join(streamed), error)
            raise
        # The reply is whole, so a stop that comes now is too late (ADR 0091). Obeyed here, it would leave a stored
        # reply that no event announces and that no memory work follows.
        with anyio.CancelScope(shield=True):
            await self._deliver(job, reply, generated)
        return JobDone({"message_id": reply.message_id, "variant_id": reply.variant_id})

    async def _choose_medium(self, job: Job, reply: _Reply, *, written: bool = False) -> _Reply:
        """Returns `reply` as a voice message or as a written one, always the latter with `written`, and stores the
        choice in its variant, where the chat list reads it. It is made again at each run: the service that was there
        for the last one can be gone. Never raises: when the choice fails, the reply is written."""
        try:
            spoken = not written and self._spoken is not None and await self._spoken.wanted(reply.message_id)
            chosen = replace(reply, spoken=spoken)
            if chosen.spoken != reply.spoken:
                await to_thread.run_sync(self._store_medium, chosen)
            return chosen
        except Exception:
            logger.error("reply_voice_choice_failed", job_id=job.id, exc_info=True)
            return replace(reply, spoken=False)

    def _store_medium(self, reply: _Reply) -> None:
        def work(connection: Connection) -> None:
            params = repository.generation_params(connection, reply.variant_id)
            params.pop(VOICE, None)
            kept = json.dumps({**params, **voice_record(reply.spoken)}, ensure_ascii=False)
            repository.update_variant(connection, reply.variant_id, generation_params_json=kept)

        write(self._engine, work)

    async def _deliver(self, job: Job, reply: _Reply, generated: _Generated) -> None:
        """Stores the finished reply, records its assembly, queues the sound of a voice message, announces the reply,
        makes the member of a group that it asks something answer, counts the use of its memories and queues the memory
        work that is now due. Raises only a failure to store it; the others are logged."""
        message = await to_thread.run_sync(self._finish, reply, generated)
        try:
            kept_prompt = await to_thread.run_sync(self._record_assembly, reply, generated)
            logger.info(
                "assembly_recorded",
                job_id=job.id,
                conversation_id=reply.conversation_id,
                memory_count=len(generated.assembly.memories),
                summary_count=len(generated.assembly.summary_ids),
                prompt_tokens=generated.prompt_tokens,
                prompt_text_count=int(kept_prompt),
            )
        except Exception:
            # The record only serves diagnostics; the stored reply must not become a failed job over it.
            logger.error("assembly_record_failed", job_id=job.id, exc_info=True)
        if generated.spoken and self._spoken is not None and generated.status is MessageStatus.COMPLETE:
            try:
                with_sound = await to_thread.run_sync(self._spoken.give_sound, reply.message_id)
                message = with_sound or message
            except Exception:
                # The text is stored, and the user can still ask for its sound.
                logger.error("reply_sound_failed", job_id=job.id, exc_info=True)
        self._events.publish(TYPING_STOPPED, _presence(reply))
        self._events.publish(MESSAGE_COMPLETED, {"message": message_document(message)})
        logger.info(
            "reply_finished",
            job_id=job.id,
            conversation_id=reply.conversation_id,
            state=generated.status.value,
            reply_chars=len(generated.text),
            prompt_tokens=generated.prompt_tokens,
        )
        try:
            answer = await to_thread.run_sync(self._answer_question, reply.message_id)
            if answer is not None:
                self._events.publish(MESSAGE_CREATED, {"message": message_document(answer)})
        except Exception:
            # The reply is stored and announced: all that is lost is what another member would have said to it.
            logger.error("cross_reply_failed", job_id=job.id, exc_info=True)
        self._previous_memories[reply.member] = frozenset(generated.memory_ids)
        if generated.memory_ids:
            try:
                await to_thread.run_sync(self._retriever.record_use, generated.memory_ids, self._clock())
            except Exception:
                # Use counters only tune recency of use; the stored reply must not become a failed job over them.
                logger.error("memory_use_failed", job_id=job.id, exc_info=True)
        try:
            # The number of the stored message: a message that joined the reply moved it after the claim.
            await to_thread.run_sync(self._queue_extraction, reply.conversation_id, message.seq)
        except Exception:
            # The reply is already stored and announced: a failing trigger must not turn it into a failed job. The next
            # reply checks the trigger again.
            logger.error("memory_extraction_trigger_failed", job_id=job.id, exc_info=True)

    def _record_assembly(self, reply: _Reply, generated: _Generated) -> bool:
        """Stores the prompt assembly of the delivered reply for the diagnostic view and returns whether the prompt text
        was kept (only while diagnostic mode is on). Blocks: run it in a thread."""
        return self._diagnostics.record(
            generated.assembly,
            self._context,
            conversation_id=reply.conversation_id,
            message_id=reply.message_id,
            variant_id=reply.variant_id,
            notes=generated.notes,
        )

    def _answer_question(self, message_id: str) -> Message | None:
        """Adds the answer of another member to the finished reply `message_id`, when it asks for one, in a transaction
        of its own (lyrveil.services.rounds.answer_question). Blocks: run it in a thread."""

        def work(connection: Connection) -> Message | None:
            return answer_question(connection, self._queue, message_id, to_utc_text(self._clock()))

        return write(self._engine, work)

    def _queue_extraction(self, conversation_id: str, seq: int) -> None:
        """The extraction trigger of docs/backend.md (Job handlers), in its own transaction after the reply's commit:
        queues a `memory_extraction` job for each member of the chat that is due for one, a `summary_checkpoint` job
        when a summary is due, and a `memory_reevaluation` job for each member whose extraction had already passed the
        reply's `seq` (a regeneration). Then, where photos can be drawn, an `image_proposal` job when it is time to ask
        for one.
        Blocks: run it in a thread."""

        def work(connection: Connection) -> None:
            queue_extraction_if_due(connection, self._queue, conversation_id, self._extraction)
            queue_summary_if_due(connection, self._queue, conversation_id, self._summaries)
            queue_reevaluation(connection, self._queue, conversation_id, seq)
            if self._proposals:
                queue_proposal_if_due(connection, self._queue, conversation_id, now=self._clock())

        write(self._engine, work)

    async def abandon(self, job: Job, error: JobFailedError) -> None:
        """Ends the reply of `job` with `error` before any generation (AbandoningHandler): its message and variant
        become `failed` with no text, and `message.failed` carries the error's code. A reply that no longer waits is
        left as it is."""
        reply = await to_thread.run_sync(self._claim, job)
        if reply is not None:
            await self._settle(job, reply, "", error.code, retry=False)

    async def cancelled(self, job: Job) -> None:
        """Removes the placeholder of a reply job that ended `cancelled` while its reply was still `queued`
        (CancellingHandler): a run that failed with a retry coming just as the user cancelled, or a job a restart left
        with a cancellation request. A reply the cancellation interrupted keeps its text (`_cancelled`)."""

        def work(connection: Connection) -> list[Announcement]:
            return remove_placeholder(connection, job, self._clock(), self._invalidation)

        for event_type, data in await to_thread.run_sync(write, self._engine, work):
            self._events.publish(event_type, data)

    def _claim(self, job: Job) -> _Reply | None:
        """Marks the job's reply `streaming` with empty text and returns it, or None when it is not waiting."""
        named = job.payload.get("variant_id")
        if not isinstance(named, str) or job.message_id is None:
            return None
        variant_id: str = named
        message_id: str = job.message_id

        def work(connection: Connection) -> _Reply | None:
            message = repository.get_message(connection, message_id)
            variant = repository.get_variant(connection, variant_id)
            if (
                message is None
                or variant is None
                or message.deleted_at is not None
                or message.active_variant_id != variant_id
                or message.status not in PENDING
                or variant.status is not VariantStatus.STREAMING
            ):
                return None
            conversation = conversation_repository.get(connection, message.conversation_id)
            assert conversation is not None
            params = repository.generation_params(connection, variant_id)
            reply = _Reply(
                message_id=message.id,
                variant_id=variant_id,
                seq=message.seq,
                conversation_id=conversation.id,
                character_id=message.character_id or conversation.character_id,
                direction=recorded_direction(params),
                spoken=recorded_voice(params),
                turn=recorded_turn(params),
            )
            if conversation.status is ConversationStatus.DELETED:
                # A deleted chat is hidden everywhere: its reply ends failed instead of taking the GPU.
                _store(connection, reply, "", MessageStatus.FAILED, VariantStatus.FAILED)
                return None
            _store(connection, reply, "", MessageStatus.STREAMING, VariantStatus.STREAMING)
            return reply

        return write(self._engine, work)

    async def _generate(self, job: Job, reply: _Reply, context: RunContext, streamed: list[str]) -> _Generated:
        """Returns the reply that `_answer` generates, begun again from the stored messages each time one joins it. The
        checks that discarded its earlier generations stay known, so the corrective generation is still the only one.

        The message that joined is now the newest one that the reply answers, so it can change whether the reply is a
        voice message. A voice message in which nothing was said becomes a written reply, and stays one. The chat is
        told each time."""
        waited = (self._clock() - job.created_at).total_seconds()
        start = _Start(max(0.0, waited), self._monotonic())
        restarts: list[str] = []
        while True:
            before = reply.spoken
            try:
                return await self._answer(job, reply, context, start, restarts, streamed)
            except _JoinedError as joined:
                logger.info("reply_joined", job_id=job.id, conversation_id=reply.conversation_id)
                reply = replace(reply, seq=joined.seq)
            except _NothingSaidError:
                logger.info("reply_not_said", job_id=job.id, conversation_id=reply.conversation_id)
            reply = await self._choose_medium(job, reply, written="V1" in restarts)
            if reply.spoken != before:
                self._events.publish(TYPING_STARTED, _started(reply))

    async def _answer(
        self, job: Job, reply: _Reply, context: RunContext, start: _Start, restarts: list[str], streamed: list[str]
    ) -> _Generated:
        """Builds the prompt and streams generations (`_stream`) until one is delivered, under the reply checks.

        A V6, V10 or V11 hit in the first generation discards it (`_restart`), and the prompt is built again with the
        check's note first in the anchor, then the adaptive notes, MAX_NOTES at most. Only V4 stops that corrective
        generation, so a second hit is delivered and recorded. An empty reply (V1) is generated once more from the same
        prompt. Raises _CheckFailedError REPLY_EMPTY for a second empty reply and CONTENT_POLICY_BLOCKED for a V4 hit,
        _JoinedError when a message joined the reply after its prompt was read, and _NothingSaidError for a voice
        message that comes out empty the first time: another prompt, that of a written reply, follows then.
        `start` is when the run began. `restarts` collects the checks that discarded a generation of this run, and
        `streamed` the text the current generation released, so a failure handler sees what is shown.
        """
        # A new version answers what the first one answered, so it waits for no note.
        wanted = await to_thread.run_sync(self._load_context, reply, job.kind is JobKind.CHAT_REPLY)
        if wanted is None:
            raise JobFailedError(INTERNAL, _NOTHING_TO_ANSWER, retryable=False)
        template = self._settings.template
        formatter = formatter_for(template)
        rules = CheckRules.for_chat(wanted.card, wanted.persona, wanted.language)
        corrected = next((check for check in restarts if check != "V1"), None)
        used_notes = _anchor_notes(wanted, corrected)
        assembly = await self._assemble(job, reply, replace(wanted, notes=used_notes), formatter)
        request = self._request(assembly, formatter, context.genkey, wanted)
        while True:
            pipeline = _Pipeline(
                TurnCutoff(formatter.control_texts(), wanted.stop_names),
                ReplyNormalizer(NormalizerRules.for_card(wanted.card, spoken=reply.spoken)),
                SentenceSplitter(),
            )
            stop_on = STOPPING if corrected is None else BLOCKING
            done = await self._stream(reply, request, pipeline, rules, stop_on, streamed)
            stopped = done.stopped
            if stopped is not None and stopped in BLOCKING:
                record = _checks_record({}, {stopped: 1}, restarts)
                raise _CheckFailedError(CONTENT_POLICY_BLOCKED, stopped, BLOCKED_NOTICE, record)
            if stopped is not None:
                restarts.append(stopped)
                corrected = stopped
                await self._restart(job, reply, stopped, streamed)
                used_notes = _anchor_notes(wanted, corrected)
                assembly = await self._assemble(job, reply, replace(wanted, notes=used_notes), formatter)
                request = self._request(assembly, formatter, context.genkey, wanted)
                continue
            normalized = done.normalized
            assert normalized is not None
            cut_check = pipeline.cutoff.cut
            cut: dict[str, int] = {} if cut_check is None else {cut_check: 1}
            if not normalized.text.strip():
                if "V1" in restarts:
                    raise _CheckFailedError(REPLY_EMPTY, "V1", "", _checks_record(normalized.fired, cut, restarts))
                restarts.append("V1")
                await self._restart(job, reply, "V1", streamed)
                if reply.spoken:
                    raise _NothingSaidError
                continue
            previous = wanted.own_replies[-PREVIOUS_REPLIES:]
            found = check_reply(normalized.text, rules, previous=previous, user_message=wanted.current_text)
            checks = dict(sorted({**found, **cut}.items(), key=lambda item: int(item[0][1:])))
            status = MessageStatus.INTERRUPTED if done.finish == "aborted" else MessageStatus.COMPLETE
            memory_ids = tuple(item.id for item in assembly.memories)
            total_s = self._monotonic() - start.at
            params = generation_record(
                request,
                model=assembly.model,
                template=template,
                prompt_tokens=assembly.token_total,
                reply_tokens=await self._written_tokens(done.raw),
                generations=len(restarts) + 1,
                wait_s=start.wait_s,
                prompt_s=done.prompt_s,
                writing_s=done.writing_s,
                total_s=total_s,
                direction=reply.direction,
                spoken=reply.spoken,
                turn=reply.turn,
            )
            return _Generated(
                text=normalized.text,
                status=status,
                prompt_tokens=assembly.token_total,
                memory_ids=memory_ids,
                checks=_checks_record(normalized.fired, checks, restarts),
                params=params,
                assembly=assembly,
                notes=used_notes,
                spoken=reply.spoken,
            )

    async def _written_tokens(self, text: str) -> int | None:
        """Returns the runtime's count of the tokens the model wrote, or None when it does not answer: the reply is
        whole already, and only its record would lack the number."""
        try:
            return await self._runtime.count_tokens(text)
        except TextRuntimeError:
            return None

    async def _assemble(self, job: Job, reply: _Reply, wanted: ContextRequest, formatter: PromptFormatter) -> Assembly:
        """Builds the prompt of `wanted` and logs its counts."""
        assembly = await self._builder.build(wanted, formatter, self._settings.max_length)
        _log_assembly(job.id, reply.conversation_id, assembly)
        return assembly

    def _request(
        self, assembly: Assembly, formatter: PromptFormatter, genkey: str, wanted: ContextRequest
    ) -> TextRequest:
        return reply_request(assembly, formatter, self._settings, genkey, wanted.stop_names)

    async def _stream(
        self,
        reply: _Reply,
        request: TextRequest,
        pipeline: _Pipeline,
        rules: CheckRules,
        stop_on: frozenset[str],
        streamed: list[str],
    ) -> _Pass:
        """Streams one generation of `request` into the reply: the path every generated reply text takes.

        Each runtime token goes through the pipeline's cut (V2, V3) and normalizer. The sentences the released text
        completes are checked first; then the text is appended to `streamed`, published as a `message.delta` and
        flushed to the database every `flush_interval_s` seconds, so nothing the normalizer holds back or removes is
        ever shown or stored. A sentence that breaks a check of `stop_on` stops the generation: the text that
        completed it is not published, the runtime is asked to abort, the rest of the stream is read and dropped, and
        the pass names the check. The first text of the generation is stored before it is published (`_open_text`);
        when a message joined the reply before it, the generation is dropped in the same way, nothing is shown and
        _JoinedError is raised. A cut aborts the runtime too, and the reply ends at the cut with the finish reason
        `stop`. At the end the held text is checked and published as well, and the pass holds the delivered text and
        the finish reason. When N4 cuts a reply that the length limit stopped, no delta can take back text already
        shown: `message.completed` carries the delivered text, which replaces it. Raises RuntimeStreamDroppedError
        when the stream ends without its final chunk, or what the runtime raises.

        A voice message takes the same path, cut, normalizer and checks, but nothing of it is published or stored until
        the end, when `_open_text` stores it whole. A message can join it all that time, so every `flush_interval_s`
        seconds the run looks for one, instead of writing to the end a reply that lacks it.
        """
        offset = 0
        finish: FinishReason | None = None
        stopped: str | None = None
        moved_to: int | None = None
        ended = False  # This run asked the runtime to abort: the rest of the stream is dropped.
        raw = ""
        first_token: float | None = None
        sent = last_flush = self._monotonic()
        async for chunk in self._runtime.stream(request):
            if first_token is None:
                first_token = self._monotonic()
            if chunk.final:
                finish = chunk.finish_reason
                raw = chunk.text or ""
                continue
            if ended:
                continue
            released = pipeline.normalizer.feed(pipeline.cutoff.feed(chunk.token))
            stopped = first_stop(pipeline.sentences.feed(released), rules, stop_on)
            if reply.spoken:
                released = ""  # Checked above; nothing of it is shown or stored yet.
            if stopped is None and released and not streamed:
                moved_to = await to_thread.run_sync(self._open_text, reply, released)
            if stopped is None and moved_to is None:
                offset = self._publish(reply, released, offset, streamed)
            if stopped is not None or moved_to is not None or pipeline.cutoff.cut is not None:
                ended = True
                await self._runtime.abort(request.genkey)
            elif self._monotonic() - last_flush >= self._flush_interval_s:
                if reply.spoken:
                    moved_to = await to_thread.run_sync(self._moved_to, reply)
                    if moved_to is not None:
                        ended = True
                        await self._runtime.abort(request.genkey)
                else:
                    await to_thread.run_sync(self._flush, reply, "".join(streamed))
                last_flush = self._monotonic()
        if finish is None or first_token is None:
            raise RuntimeStreamDroppedError("the stream ended without its final chunk")
        writing_s = self._monotonic() - first_token
        if moved_to is not None:
            raise _JoinedError(moved_to)
        if stopped is not None:
            return _Pass(None, finish, stopped)
        if pipeline.cutoff.cut is not None:
            finish = "stop"
        held = pipeline.normalizer.feed(pipeline.cutoff.finish())
        normalized = pipeline.normalizer.finish(finish)
        last = held + normalized.tail
        stopped = first_stop([*pipeline.sentences.feed(last), *pipeline.sentences.finish()], rules, stop_on)
        if stopped is not None:
            return _Pass(None, finish, stopped)
        if reply.spoken:
            last = normalized.text
        if last and not streamed:
            moved_to = await to_thread.run_sync(self._open_text, reply, last)
            if moved_to is not None:
                raise _JoinedError(moved_to)
        if not reply.spoken:
            self._publish(reply, last, offset, streamed)
        elif last:
            # For a failure handler: from here on the text is whole and stays.
            streamed.append(last)
        return _Pass(normalized, finish, raw=raw, prompt_s=first_token - sent, writing_s=writing_s)

    async def _restart(self, job: Job, reply: _Reply, check: str, streamed: list[str]) -> None:
        """Discards the generation that `check` stopped before the next one starts: the stored text is cleared and
        `message.restarted` is published, so the client drops the bubble's text and the next deltas start again at
        offset 0. An empty reply (V1) shows no text, so its retry publishes nothing; a voice message shows none either.
        """
        logger.info("reply_restarted", job_id=job.id, conversation_id=reply.conversation_id, check=check)
        if not streamed and (check == "V1" or reply.spoken):
            return
        streamed.clear()
        await to_thread.run_sync(self._flush, reply, "")
        restarted = {"message_id": reply.message_id, "variant_id": reply.variant_id, "check": check}
        self._events.publish(MESSAGE_RESTARTED, restarted)

    def _publish(self, reply: _Reply, text: str, offset: int, streamed: list[str]) -> int:
        """Publishes `text` as the reply's next `message.delta` at `offset` and appends it to `streamed`, unless it
        is empty. Returns the offset after it, in UTF-16 code units."""
        if not text:
            return offset
        streamed.append(text)
        delta = {"message_id": reply.message_id, "variant_id": reply.variant_id, "offset": offset}
        self._events.publish(MESSAGE_DELTA, {**delta, "text": text})
        return offset + _utf16_length(text)

    def _load_context(self, reply: _Reply, waits: bool) -> ContextRequest | None:
        """Returns what the reply's prompt is built from (load_context_request), in one read transaction, with the line
        and the length of its direction when it has one, and with those of a voice message. With `waits`, raises
        JobPreemptedError instead while a voice note of the chat has no transcript yet: it came after the job was chosen
        to run. Blocks: run it in a thread."""
        previous = self._previous_memories.get(reply.member, frozenset())

        def load(connection: Connection) -> ContextRequest | None:
            if waits and self._queue.transcribing(connection, reply.conversation_id):
                raise JobPreemptedError
            return load_context_request(
                connection,
                reply.conversation_id,
                reply.seq,
                now=self._clock(),
                previous_memory_ids=previous,
                zone=self._zone,
                burst=True,
                character_id=reply.character_id,
            )

        wanted = read(self._engine, load)
        direction = reply.direction
        if wanted is None or (direction is None and not reply.spoken):
            return wanted
        length, line = wanted.card.communication.message_length, ""
        if direction is not None:
            length = directed_length(length, direction)
            line = direction_line(direction, wanted.persona.name, spoken=reply.spoken)
        if reply.spoken:
            length = spoken_length(length)
        return replace(wanted, extra_line=line, length=length, spoken=reply.spoken)

    def _open_text(self, reply: _Reply, text: str) -> int | None:
        """Stores `text`, the first of a generation, before it is shown: from now on a message gets a reply of its own.
        Whoever has left the group was not there for these words, also when the reply had its number before
        (conversation_repository.leave_before). When a message joined the reply since its prompt was read, stores
        nothing and returns the reply's new number; returns None otherwise. One write transaction, so a send comes
        wholly before it or after it. Blocks: run it in a thread."""

        def work(connection: Connection) -> int | None:
            message = repository.get_message(connection, reply.message_id)
            assert message is not None
            if message.seq != reply.seq:
                return message.seq
            _store(connection, reply, text, MessageStatus.STREAMING, VariantStatus.STREAMING)
            conversation_repository.leave_before(connection, reply.conversation_id, reply.seq)
            return None

        return write(self._engine, work)

    def _moved_to(self, reply: _Reply) -> int | None:
        """Returns the new number of a reply that a message joined since its prompt was read, or None. Blocks: run it in
        a thread."""
        message = read(self._engine, lambda connection: repository.get_message(connection, reply.message_id))
        assert message is not None
        return None if message.seq == reply.seq else message.seq

    def _write(
        self,
        reply: _Reply,
        text: str,
        status: MessageStatus,
        variant_status: VariantStatus,
        checks: Mapping[str, object] | None = None,
        params: Mapping[str, object] | None = None,
    ) -> Message:
        """Stores `text`, the statuses and, when given, `checks` and `params` in one transaction and returns the
        message. Blocks: run it in a thread."""
        return write(
            self._engine,
            lambda connection: _store(connection, reply, text, status, variant_status, checks, params),
        )

    def _flush(self, reply: _Reply, text: str) -> None:
        self._write(reply, text, MessageStatus.STREAMING, VariantStatus.STREAMING)

    def _finish(self, reply: _Reply, generated: _Generated) -> Message:
        status = generated.status
        return self._write(
            reply, generated.text, status, VariantStatus(status.value), generated.checks, generated.params
        )

    async def _cancelled(self, job: Job, reply: _Reply, text: str, reason: StopReason | None) -> None:
        if self._closing:
            # Shutdown: keep what was streamed and leave the reply `streaming`; the next start does with it as after a
            # crash (recover_interrupted_replies).
            await to_thread.run_sync(self._flush, reply, text)
            return
        if reason is StopReason.CANCELLED:
            # docs/gpu-orchestration.md (Cancellation): the text shown so far stays, and the reply is interrupted, as
            # when the runtime reports an aborted generation. The scheduler aborts the generation itself.
            message = await to_thread.run_sync(
                self._write, reply, text, MessageStatus.INTERRUPTED, VariantStatus.INTERRUPTED
            )
            self._events.publish(TYPING_STOPPED, _presence(reply))
            self._events.publish(MESSAGE_COMPLETED, {"message": message_document(message)})
            logger.info("reply_cancelled", job_id=job.id, conversation_id=reply.conversation_id)
            return
        if reason is StopReason.PREEMPTED:
            # Replies are foreground work and never preempted; should one be, it costs no attempt.
            await self._settle(job, reply, text, LEASE_LOST, retry=True)
            return
        # The scheduler's only other cancellation is a lost lease, which it retries with LEASE_LOST.
        await self._settle(job, reply, text, LEASE_LOST, retry=job.attempt < job.max_attempts)

    async def _failed(self, job: Job, reply: _Reply, text: str, error: Exception) -> None:
        if isinstance(error, _CheckFailedError):
            await self._check_failed(job, reply, error)
            return
        if isinstance(error, JobPreemptedError):
            # Preemption costs no attempt: the job always runs again.
            await self._settle(job, reply, text, LEASE_LOST, retry=True)
            return
        code, retryable = _failure(error)
        await self._settle(job, reply, text, code, retry=retryable and job.attempt < job.max_attempts)

    async def _check_failed(self, job: Job, reply: _Reply, error: _CheckFailedError) -> None:
        """Stores the end of a run that a reply check failed: variant and message `failed` with the error's text and
        `checks_json`. Then publishes `message.restarted` for V4, so the client drops the words it streamed,
        `typing.stopped`, `message.updated` with the stored message, so the client shows the notice, and
        `message.failed`."""
        message = await to_thread.run_sync(
            self._write, reply, error.text, MessageStatus.FAILED, VariantStatus.FAILED, error.checks
        )
        if error.check in BLOCKING:
            restarted = {"message_id": reply.message_id, "variant_id": reply.variant_id, "check": error.check}
            self._events.publish(MESSAGE_RESTARTED, restarted)
        self._events.publish(TYPING_STOPPED, _presence(reply))
        self._events.publish(MESSAGE_UPDATED, {"message": message_document(message)})
        self._events.publish(MESSAGE_FAILED, {"message_id": reply.message_id, "error_code": error.code})
        logger.info(
            "reply_failed",
            job_id=job.id,
            conversation_id=reply.conversation_id,
            error_code=error.code,
            check=error.check,
        )

    async def _settle(self, job: Job, reply: _Reply, text: str, code: str, *, retry: bool) -> None:
        """Stores the end of a failed run: back to `queued` with empty text when the scheduler will run it
        again, the same rule as JobQueue.fail, or `failed` with the streamed text otherwise. Then publishes
        the change."""
        stored, status, variant_status = (
            ("", MessageStatus.QUEUED, VariantStatus.STREAMING)
            if retry
            else (text, MessageStatus.FAILED, VariantStatus.FAILED)
        )
        message = await to_thread.run_sync(self._write, reply, stored, status, variant_status)
        self._events.publish(TYPING_STOPPED, _presence(reply))
        if retry:
            self._events.publish(MESSAGE_UPDATED, {"message": message_document(message)})
        else:
            self._events.publish(MESSAGE_FAILED, {"message_id": reply.message_id, "error_code": code})
        logger.info("reply_failed", job_id=job.id, conversation_id=reply.conversation_id, error_code=code)


def recover_interrupted_replies(engine: Engine, queue: JobQueue) -> list[str]:
    """Startup step 5 of docs/backend.md, the variant half, and returns the ids of the replies it marked.

    Every message still `streaming` was cut by a crash or a shutdown: it and its active variant become
    `interrupted` and keep the text written so far, and its running reply job ends `failed` with
    JOB_INTERRUPTED instead of being queued again, so the reply is not silently replaced; the interface
    offers regeneration. A reply still `queued` is left alone, and `recover_interrupted_jobs`, which must run
    after this function, queues its job again. Requires that no worker runs yet. Runs in one transaction.

    A voice message cut before its text was whole showed nothing (ADR 0095), so nothing is lost by writing it again: it
    goes back to `queued` and its job is left to `recover_interrupted_jobs`, while attempts remain. The ids returned
    leave it out.
    """

    def starts_again(connection: Connection, message: Message, job_ids: Sequence[str]) -> bool:
        if message.content or message.active_variant_id is None:
            return False
        if not recorded_voice(repository.generation_params(connection, message.active_variant_id)):
            return False
        jobs = [queue.get(connection, job_id) for job_id in job_ids]
        return any(job is not None and job.attempt < job.max_attempts for job in jobs)

    def work(connection: Connection) -> list[str]:
        marked: list[str] = []
        for message in repository.streaming_messages(connection):
            job_ids = repository.running_reply_jobs(connection, message.id)
            if starts_again(connection, message, job_ids):
                repository.update_message(connection, message.id, status=MessageStatus.QUEUED.value)
                continue
            repository.update_message(connection, message.id, status=MessageStatus.INTERRUPTED.value)
            if message.active_variant_id is not None:
                repository.update_variant(connection, message.active_variant_id, status=VariantStatus.INTERRUPTED.value)
            for job_id in job_ids:
                queue.fail(connection, job_id, JOB_INTERRUPTED, None, retryable=False)
            marked.append(message.id)
        return marked

    marked = write(engine, work)
    logger.info("replies_recovered", message_count=len(marked))
    return marked
