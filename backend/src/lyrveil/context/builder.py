"""ContextBuilder: composes the prompt of one reply within the runtime's real window (docs/memory-engine.md, Context
composition; docs/prompting.md, System blocks and Length bands; ADR 0031).

The blocks fill the four parts of lyrveil.prompts.formatter.ChatParts: the stable text (blocks 1, 2, 3, 10 and 11, the
conversation's scenario copy, block 6 and block 13), the history (block 7), the dynamic context (blocks 4, 5, 12 and 9)
and the current message (block 8). The user every block names is the conversation's persona (ADR 0048). Every count that
decides is the runtime's (TokenCounter): blocks and messages are counted one by one to choose what to try, and the whole
prompt is counted with `special` before it is sent. The retriever's estimate only packs block 5. Nothing is written: the
caller records the memory use after the reply is committed.

A reply of a group (ADR 0090; docs/prompting.md, Groups) has no block 8: the whole transcript is the history, with who
wrote each message, and the frame ends with the turn of the member.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, tzinfo

from anyio import to_thread

from lyrveil.context.blocks import (
    ACTIVATED_LORE_HEADER,
    CONSTANT_LORE_HEADER,
    OPTIONAL_IDENTITY,
    OPTIONAL_PERSONA,
    anchor,
    canonical_identity,
    communication_profile,
    global_instructions,
    lore_block,
    memory_block,
    persona_block,
    profile_block,
    reply_length,
    stable_text,
    state_block,
    summary_block,
)
from lyrveil.context.chat_words import Companion, labelled, speakers, your_turn
from lyrveil.context.debug_mode import debug_line, debug_note
from lyrveil.context.dictation import Dictation, is_dictated, marked
from lyrveil.context.lore import LoreItem, ordered, select
from lyrveil.context.minimal import scenario_block
from lyrveil.context.time_context import history_start_line
from lyrveil.context.tokens import TokenCounter
from lyrveil.domain.card import CharacterCard, MessageLength
from lyrveil.domain.card_placeholders import render_card, render_text
from lyrveil.domain.identifiers import from_utc_text
from lyrveil.domain.lore import ACTIVATED_BLOCK_MAX_TOKENS, CONSTANT_BLOCK_MAX_TOKENS, rendered_line
from lyrveil.domain.messages import Author, Message
from lyrveil.domain.personas import ChatPersona
from lyrveil.memory.profile import ProfileFact
from lyrveil.memory.retrieval import estimate_tokens, is_past_intent
from lyrveil.memory.summaries import ACTIVE, Checkpoint, choose_summaries, coverage_gaps
from lyrveil.ports.memory_retriever import MemoryRetriever, RetrievalQuery, RetrievalResult, RetrievedMemory
from lyrveil.ports.text_runtime import TextRuntime
from lyrveil.prompts.formatter import ChatParts, FormattedPrompt, PromptFormatter, Turn

# docs/memory-engine.md (Context composition): the maxima of blocks 3, 10, 5 and 6, the floor of block 7 and the cap of
# block 8, in tokens. Block 10's minimum is 0, an empty block, and its target of 150 only plans the window
# (docs/memory-engine.md, Planned for version 1.1): like blocks 1 to 3 it is rendered whole up to its maximum.
COMMUNICATION_MAX_TOKENS = 500
PERSONA_MAX_TOKENS = 300
# Blocks 11 and 12 are chosen with their targets as the budget (docs/memory-engine.md, Planned for version 1.1). Their
# maxima, CONSTANT_BLOCK_MAX_TOKENS and ACTIVATED_BLOCK_MAX_TOKENS of lyrveil.domain.lore, bound the cost of one entry.
CONSTANT_LORE_TARGET_TOKENS = 300
ACTIVATED_LORE_TARGET_TOKENS = 500
MEMORY_MAX_TOKENS = 1400
SUMMARY_MAX_TOKENS = 900
HISTORY_FLOOR_TOKENS = 800
CURRENT_MAX_TOKENS = 2048
# The most text of a burst of messages that one reply answers (split_messages): under CURRENT_MAX_TOKENS at 3 characters
# a token, so the cut of block 8, which keeps the start, does not take the newest message away.
BURST_MAX_CHARS = 6000
# "while total > available (at most 3 rounds)": the most whole-prompt counts after the first.
MAX_ROUNDS = 3
# The retrieval query is the current message and the turns just before it (docs/memory-engine.md, Retrieval contract).
QUERY_TURNS = 2

# The reductions as Assembly.reductions names them, in the documented order. The last is not in the documented list: it
# applies only when everything before it is spent, because a prompt longer than the window would lose its start, the
# global instructions, inside the runtime. In a group it then takes, oldest first, what characters have written after
# the first message that the reply answers: a long round does not fit the smallest windows (ADR 0120).
QUOTES = "quotes"
EXAMPLES = "examples"
SUMMARIES = "summaries"
LORE_ACTIVATED = "lore_activated"
MEMORIES = "memories"
HISTORY = "history"
IDENTITY = "identity"
PERSONA = "persona"
PROFILE = "profile"
LORE_CONSTANT = "lore_constant"
STATE = "state"
HISTORY_BELOW_FLOOR = "history_below_floor"
REDUCTION_ORDER = (
    QUOTES,
    EXAMPLES,
    SUMMARIES,
    LORE_ACTIVATED,
    MEMORIES,
    HISTORY,
    IDENTITY,
    PERSONA,
    PROFILE,
    LORE_CONSTANT,
    STATE,
    HISTORY_BELOW_FLOOR,
)

# The keys of Assembly.blocks: the token count of each block of the final prompt. `lore_constant` is block 11,
# `lore_activated` block 12 and `profile` block 13.
BLOCK_NAMES = (
    "global",
    "identity",
    "communication",
    "persona",
    "lore_constant",
    "scenario",
    "summary",
    "profile",
    "history",
    "state",
    "memories",
    "lore_activated",
    "anchor",
    "current",
)


@dataclass(frozen=True)
class ContextSettings:
    """The `context.*` settings of docs/memory-engine.md (Settings) the backend has before the settings store exists.

    The reply reserve is not one of them: it is the band's `max_length` capped by `llm.max_length`
    (lyrveil.context.blocks.reply_length). Raises ValueError outside the documented ranges.
    """

    safety_margin_tokens: int = 64
    memory_target_tokens: int = 900
    summary_target_tokens: int = 600

    def __post_init__(self) -> None:
        if not 32 <= self.safety_margin_tokens <= 256:
            raise ValueError("safety_margin_tokens must be between 32 and 256")
        if not 0 <= self.memory_target_tokens <= MEMORY_MAX_TOKENS:
            raise ValueError(f"memory_target_tokens must be between 0 and {MEMORY_MAX_TOKENS}")
        if not 0 <= self.summary_target_tokens <= SUMMARY_MAX_TOKENS:
            raise ValueError(f"summary_target_tokens must be between 0 and {SUMMARY_MAX_TOKENS}")


@dataclass(frozen=True)
class StateText:
    """Block 4, already rendered as lines (lyrveil.context.blocks.state_lines). `lines` are always kept; `details` are
    the last thing the budget removes. Empty for a chat whose state was never written; the time context is P07.4's."""

    lines: tuple[str, ...] = ()
    details: tuple[str, ...] = ()


@dataclass(frozen=True)
class SummaryText:
    """An active checkpoint of the conversation with its prose."""

    checkpoint: Checkpoint
    text: str


@dataclass(frozen=True)
class ContextRequest:
    """Everything one reply prompt reads, loaded by the caller.

    `history` holds the readable messages before `current`, oldest first, with no system message and no empty text;
    `current` is the user message the reply answers. `summaries` are the conversation's active checkpoints. `now` must
    be aware. `notes` are the corrective notes of the anchor (at most two are used); `previous_memory_ids` the memory
    selection of the previous reply, which keeps block 5 stable. `topic`, what the chat is about or None, only scores
    the memories. `extra_line`, when not empty, is one more line of the dynamic context after the anchor, never reduced:
    the image caption's request (image_caption_line), or the direction of a new version of a reply
    (lyrveil.context.direction, ADR 0101).

    `dictation`, when not None, tells that a model wrote some of the current message, from a voice note, and holds its
    text with the marks (lyrveil.context.dictation, ADR 0094). Only block 8 shows it: the retrieval and the checks read
    `current`. The dictated messages of the history have their mark too.

    `length`, when not None, is the length band of this reply instead of the card's: the anchor's length text and the
    reply's reserve follow it. Block 3 keeps the card's own words, so the stable text is the same bytes.

    `spoken` tells that the reply will be heard as a voice message (ADR 0095). Only the anchor says so, so the stable
    text is the same bytes here too.

    A proactive message has no `current`: it is None, `instruction` closes the frame in place of block 8 (formatter
    `proactive`, with no message marker) and `hint`, the reason of the message, joins the retrieval query. The history
    then holds every readable message of the chat. The caption of a photo that the character offered is built the same
    way, with image_caption_line as its `instruction` and what the photo shows as its `hint` (ADR 0117).

    `time` holds the time lines of block 4 (lyrveil.context.time_context.time_lines), never reduced; empty leaves
    them out. `zone` is the zone in which block 5 dates the memories whose text counts from the day they were said (ADR
    0078), None to leave them undated, as while real time is off.

    `day_markers` holds, by message id, the line that opens a new day before a message of the history
    (lyrveil.context.time_context.day_markers), empty while real time is off. It depends on the chat and not on what
    the budget keeps, so a message has the same text at every prompt. When the oldest message kept has none, block 4
    tells its day.

    `photo` holds the photo lines of block 4 (lyrveil.context.photo_context.photo_lines), already rendered and never
    reduced: the place and the clothes of the last photo of the character (ADR 0083), then the line about a photo it
    has offered and that waits for an answer (proposal_line, ADR 0117); empty leaves them out.

    `card` and `scenario` are the stored texts, `{{char}}` and `{{user}}` included; the build renders them (ADR 0047).
    In a group `scenario` names the member that its `{{char}}` means, the same for every reader (ADR 0120).
    `persona` is the conversation's own persona with its note (ADR 0048): every block, the frame and the placeholders
    name it, and block 10 describes it.

    `lore` holds the entries active for this reply (lyrveil.services.lore_matcher.active_lore), constant ones included,
    with their stored texts; the build orders them, renders `{{char}}` and `{{user}}` in them and keeps them within
    the budgets of blocks 11 and 12 (ADR 0049).

    `profile` holds the facts of block 13 (lyrveil.services.memory_retrieval.user_profile, ADR 0097), the one to keep
    longest first. They are in the stable text, so none of them is asked to the retriever again.

    `debug_mode` adds the debug line (lyrveil.context.debug_mode) to the anchor, after the notes (ADR 0063).

    `company` holds the other members of a group, in the order of the chat (ADR 0090), and is empty in a private chat.
    Their cards are stored texts too. A reply of a group has no `current` and no `dictation`: `history` holds every
    readable message before it, the ones it answers and those that other members wrote after them included, and
    `answered_from` is the number of the first message of the user that it answers. The budget never takes the user's
    messages from that number on, and takes what characters wrote after it last of all.

    `former` holds those who left the group, in the same order: the transcript still needs their names, and the reply
    never writes for them. `joined_later` tells that the character itself came after the chat had begun (ADR 0120).
    """

    character_id: str
    conversation_id: str
    card: CharacterCard
    persona: ChatPersona
    language: str
    shares_memory: bool
    history: Sequence[Message]
    current: Message | None
    summaries: Sequence[SummaryText]
    now: datetime
    scenario: Mapping[str, object] | None = None
    state: StateText = field(default_factory=StateText)
    topic: str | None = None
    notes: Sequence[str] = ()
    previous_memory_ids: frozenset[str] = frozenset()
    extra_line: str = ""
    instruction: str = ""
    hint: str = ""
    time: Sequence[str] = ()
    lore: Sequence[LoreItem] = ()
    debug_mode: bool = False
    zone: tzinfo | None = None
    photo: Sequence[str] = ()
    day_markers: Mapping[str, str] = field(default_factory=dict)
    length: MessageLength | None = None
    profile: Sequence[ProfileFact] = ()
    dictation: Dictation | None = None
    spoken: bool = False
    company: Sequence[Companion] = ()
    answered_from: int | None = None
    former: Sequence[Companion] = ()
    joined_later: bool = False

    @property
    def messages(self) -> tuple[Message, ...]:
        """The history and the current message, oldest first."""
        return (*self.history, *([] if self.current is None else [self.current]))

    @property
    def asked(self) -> tuple[Message, ...]:
        """The messages of the user that a reply of a group answers, which are in its history; none otherwise."""
        first = self.answered_from
        if first is None:
            return ()
        return tuple(item for item in self.history if item.author is Author.USER and item.seq >= first)

    @property
    def current_text(self) -> str:
        """What the user wrote that the reply answers: the text of the current message, or in a group the texts of
        `asked`, one under the other. It is "" for a proactive message."""
        if self.current is not None:
            return self.current.content
        return "\n".join(message.content for message in self.asked)

    @property
    def own_replies(self) -> list[str]:
        """The texts of the history that the character itself wrote, oldest first: never those of another member."""
        return [
            message.content
            for message in self.history
            if message.author is Author.CHARACTER and (not self.company or message.character_id == self.character_id)
        ]

    @property
    def stop_names(self) -> tuple[str, ...]:
        """The names under which the reply would write for somebody else (lyrveil.context.chat_words.speakers)."""
        return speakers(self.persona.name, [other.card for other in (*self.company, *self.former)])

    @property
    def next_seq_floor(self) -> int:
        """The number a message written now would at least have: the current message's, or one past the history."""
        if self.current is not None:
            return self.current.seq
        return self.history[-1].seq + 1 if self.history else 1


@dataclass(frozen=True)
class Assembly:
    """A built prompt and what it holds, for the request and the prompt-assembly record.

    `max_length` is the reply's limit and reserve; `available` is `context_limit - max_length - safety margin`, and
    `token_total` the runtime's count of `prompt.text` with `special`. `blocks` holds the runtime's count of each block
    of BLOCK_NAMES (`history` is the sum of the turns with their markers). `memories` are the items in block 5, best
    first; `summary_ids` the checkpoints in block 6, oldest first; `gaps` the seq ranges between them and the history
    that no checkpoint covers. `history_seqs` are the messages of block 7. `reductions` names the reductions applied, in
    REDUCTION_ORDER. `current_truncated` tells that the current message was cut to CURRENT_MAX_TOKENS in the prompt.
    `lore` holds the entries in blocks 11 and 12, block 11's first, each block in the order it shows them; `lore_cut`
    the active entries left out, by a budget, by their block's maximum or by a reduction, in the order of
    lyrveil.context.lore.ordered. `model` is the name the runtime reported of the model whose tokenizer counted it.
    `profile` holds the facts in block 13, the one to keep longest first. `recent_from` is the seq of the oldest message
    shown word for word: the first of `history_seqs`, or the current message's when the history is empty.
    """

    prompt: FormattedPrompt
    max_length: int
    context_limit: int
    available: int
    token_total: int
    blocks: Mapping[str, int]
    example_count: int
    memories: tuple[RetrievedMemory, ...]
    summary_ids: tuple[str, ...]
    gaps: tuple[tuple[int, int], ...]
    history_seqs: tuple[int, ...]
    reductions: tuple[str, ...]
    current_truncated: bool
    lore: tuple[LoreItem, ...] = ()
    lore_cut: tuple[LoreItem, ...] = ()
    model: str = ""
    profile: tuple[ProfileFact, ...] = ()
    recent_from: int = 1

    @property
    def fits(self) -> bool:
        """False only when even the parts that are never removed exceed the window; the prompt is then sent as is."""
        return self.token_total <= self.available


def split_messages(
    messages: Sequence[Message], answered_seq: int | None = None
) -> tuple[list[Message], Message] | None:
    """Returns the history and the user message a reply answers, from the chat's messages before the reply, oldest
    first.

    The newest user message is the current one and the messages before it are the history; character messages after
    it, which only a deleted user message can leave, are dropped. System messages and empty texts are never part of
    either. Returns None when no user message has text.

    `answered_seq` is the number of the newest character message before the reply, also one that `messages` leaves out,
    such as a photo still being made. With it, the user's messages after that number are one burst (ADR 0100): the
    current message holds their texts, one under the other, and the number of the first. A burst over BURST_MAX_CHARS
    keeps the newest messages that fit, at least one; the earlier ones are the end of the history.
    """
    readable = [message for message in messages if message.author is not Author.SYSTEM and message.content]
    newest = next((i for i in range(len(readable) - 1, -1, -1) if readable[i].author is Author.USER), None)
    if newest is None:
        return None
    first, size = newest, len(readable[newest].content)
    while answered_seq is not None and first > 0:
        earlier = readable[first - 1]
        size += len(earlier.content) + 1
        if earlier.author is not Author.USER or earlier.seq <= answered_seq or size > BURST_MAX_CHARS:
            break
        first -= 1
    burst = readable[first : newest + 1]
    text = "\n".join(message.content for message in burst)
    return readable[:first], replace(burst[-1], seq=burst[0].seq, content=text)


def _turns(message: Message, marker: str, author: str = "") -> tuple[Turn, ...]:
    """Returns the turns of one message of the history. Its day `marker`, "" for most, stands at the start of the user's
    turn, and before a message of the character in a user turn of its own: the character never reads it as its own. A
    dictated message has its mark after it (lyrveil.context.dictation). In a group `author` is the name of who wrote
    it, which stands before the text; every member is a character here, whoever the reply is for."""
    text = marked(message)
    if author:
        text = labelled(author, text)
    if message.author is Author.USER:
        return (Turn("user", f"{marker}\n{text}" if marker else text),)
    reply = Turn("character", text)
    return (Turn("user", marker), reply) if marker else (reply,)


@dataclass
class _Draft:
    """What one build has chosen so far. The reductions change it in place."""

    current: str
    examples: int
    summaries: list[SummaryText]
    memories: list[RetrievedMemory]
    history: list[Message] = field(default_factory=list)
    dropped: set[str] = field(default_factory=set)
    persona_dropped: set[str] = field(default_factory=set)
    state_details: bool = True
    # The facts of block 13, the one to keep longest first.
    profile: list[ProfileFact] = field(default_factory=list)
    # The entries of blocks 11 and 12 in the order they are shown, so the last one is the lowest and goes first.
    constant_lore: list[LoreItem] = field(default_factory=list)
    activated_lore: list[LoreItem] = field(default_factory=list)


class ContextBuilder:
    """Builds reply prompts with the counts of `runtime` and the memories of `retriever`. The TokenCounter it holds
    keeps counts between replies. Use it only under the reply's llm lease."""

    def __init__(
        self,
        runtime: TextRuntime,
        retriever: MemoryRetriever,
        settings: ContextSettings | None = None,
        *,
        counter: TokenCounter | None = None,
    ) -> None:
        self._runtime = runtime
        self._retriever = retriever
        self._settings = settings or ContextSettings()
        self._counter = counter or TokenCounter(runtime)

    async def build(self, request: ContextRequest, formatter: PromptFormatter, llm_max_length: int) -> Assembly:
        """Returns the prompt of `request` in `formatter`'s family, and what it holds.

        The window is the context size the runtime reports. The reply reserve is the band's `max_length` capped by
        `llm_max_length`, and the safety margin is kept free too. Blocks 1, 2, 3 (examples in saved order while block 3
        stays within COMMUNICATION_MAX_TOKENS), 10 (without `appearance`, then without `about`, while it is over
        PERSONA_MAX_TOKENS), 13 (chosen by the caller), 4, 8 (cut to CURRENT_MAX_TOKENS) and 9 are rendered first.
        Blocks 11 and 12 (lore, lyrveil.context.lore.select), memories and summaries are chosen at their targets, and
        the history takes what is left, from the newest message back, never less than HISTORY_FLOOR_TOKENS. Lore never
        takes the room the history leaves, so block 11 does not depend on the chat's length. When the whole history
        fits, the room left goes to memories, then summaries, up to their maxima. The whole prompt is then counted;
        while it is over `available` it is reduced in REDUCTION_ORDER and counted again, at most MAX_ROUNDS times.
        Raises what the runtime or the retriever raise.
        """
        info = await self._runtime.info()
        run = _Run(self._counter, self._retriever, self._settings, request, formatter, info.model)
        return await run.assemble(info.max_context_length, llm_max_length)


class _Run:
    """One build: the request, the formatter's family and the tokenizer its counts belong to."""

    def __init__(
        self,
        counter: TokenCounter,
        retriever: MemoryRetriever,
        settings: ContextSettings,
        request: ContextRequest,
        formatter: PromptFormatter,
        tokenizer_id: str,
    ) -> None:
        # ADR 0047: the stored card and scenario keep `{{char}}` and `{{user}}`; every block of this prompt reads them
        # rendered with the first name and the name of the conversation's persona. Rendering is pure, so the stable
        # text stays the same bytes from one reply to the next (ADR 0031).
        user_name = request.persona.name
        request = replace(
            request,
            card=render_card(request.card, user_name),
            company=[replace(other, card=render_card(other.card, user_name)) for other in request.company],
            former=[replace(other, card=render_card(other.card, user_name)) for other in request.former],
        )
        first_name = request.card.identity.first_name
        company = [other.card for other in request.company]
        # Who wrote each message of a group, by the id its messages name; the user's name no id.
        self._authors: dict[str | None, str] = (
            {
                None: user_name,
                request.character_id: first_name,
                **{other.character_id: other.card.identity.first_name for other in (*request.company, *request.former)},
            }
            if company
            else {}
        )
        self._counter = counter
        self._retriever = retriever
        self._settings = settings
        self._request = request
        self._formatter = formatter
        self._tokenizer = tokenizer_id
        self._turn_costs: dict[str, int] = {}
        self._overhead = 0
        # Everything up to the newest active checkpoint is summarized; the history starts after it.
        self._boundary = max(
            (item.checkpoint.to_seq for item in request.summaries if item.checkpoint.status == ACTIVE), default=0
        )
        self._global = global_instructions(
            request.card,
            request.persona,
            request.language,
            company,
            [other.card for other in request.former],
            joined_later=request.joined_later,
        )
        # The scenario of a group is about one member, whom `{{char}}` means whoever reads it (Scenario.snapshot).
        about = str((request.scenario or {}).get("character_id") or "")
        self._scenario = render_text(scenario_block(request.scenario), self._authors.get(about, first_name), user_name)
        # docs/prompting.md (Placeholders): an entry's title and content are rendered as card texts, before the line
        # is counted, so its count and its bytes are the prompt's.
        self._lore_lines = {
            item.entry_id: rendered_line(
                render_text(item.title, first_name, user_name), render_text(item.content, first_name, user_name)
            )
            for item in request.lore
        }
        # The extra line closes the dynamic context, so it is counted with the anchor, which is never reduced either; so
        # is the debug line, which follows the anchor's own lines (ADR 0063).
        extra = " ".join(request.extra_line.split())
        debug = debug_line(user_name) if request.debug_mode else ""
        reminder = anchor(request.card, request.persona, request.notes, request.length, company, spoken=request.spoken)
        self._anchor = "\n".join(part for part in (reminder, debug, extra) if part)
        # The debug note follows the current message and is counted with the anchor (ADR 0063). In a group nothing
        # follows the frame, so it closes the instruction.
        note = debug_note(first_name, user_name) if request.debug_mode else ""
        self._closing_note = "" if company else note
        self._instruction = request.instruction
        if company and not self._instruction:
            dictated = any(is_dictated(message) for message in request.asked)
            turn = your_turn(first_name, spoken=request.spoken, dictated=dictated)
            self._instruction = f"{turn}\n{note}" if note else turn

    async def assemble(self, limit: int, llm_max_length: int) -> Assembly:
        request, settings = self._request, self._settings
        max_length = reply_length(request.length or request.card.communication.message_length, llm_max_length)
        available = limit - max_length - settings.safety_margin_tokens
        self._overhead = await self._turn_overhead()
        current, truncated = await self._current_text()
        retrieved = await self._retrieve(settings.memory_target_tokens)
        by_id = {summary.checkpoint.id: summary for summary in request.summaries}
        checkpoints = [summary.checkpoint for summary in request.summaries]
        candidates = [message for message in request.history if message.seq > self._boundary or self._is_asked(message)]
        summary_budget = settings.summary_target_tokens
        selection = choose_summaries(checkpoints, self._boundary + 1, summary_budget)
        lore = ordered(request.lore)
        draft = _Draft(
            current=current,
            examples=await self._examples_that_fit(),
            summaries=[by_id[c.id] for c in selection.checkpoints],
            memories=list(retrieved.items),
            persona_dropped=await self._persona_over_max(),
            profile=list(request.profile),
            constant_lore=await self._select_lore(
                [item for item in lore if item.constant],
                CONSTANT_LORE_HEADER,
                CONSTANT_LORE_TARGET_TOKENS,
                CONSTANT_BLOCK_MAX_TOKENS,
            ),
            activated_lore=await self._select_lore(
                [item for item in lore if not item.constant],
                ACTIVATED_LORE_HEADER,
                ACTIVATED_LORE_TARGET_TOKENS,
                ACTIVATED_BLOCK_MAX_TOKENS,
            ),
        )
        _, base = await self._count(draft)
        starts = self._start_line(candidates)
        room = available - base - (await self._tokens(f"{starts}\n") if starts else 0)
        draft.history, used = await self._fill(candidates, max(room, HISTORY_FLOOR_TOKENS))
        everything = len(draft.history) == len(candidates)
        if everything:
            spare = room - used
            if spare > 0 and 0 < settings.memory_target_tokens < MEMORY_MAX_TOKENS:
                wider = await self._retrieve(min(MEMORY_MAX_TOKENS, settings.memory_target_tokens + spare))
                spare -= max(0, wider.token_cost - retrieved.token_cost)
                draft.memories = list(wider.items)
            if spare > 0 and 0 < summary_budget < SUMMARY_MAX_TOKENS:
                summary_budget = min(SUMMARY_MAX_TOKENS, summary_budget + spare)
        # Every checkpoint ends at or before the boundary, so any later start of the history chooses the same ones.
        recent_from = draft.history[0].seq if draft.history else request.next_seq_floor
        selection = choose_summaries(checkpoints, recent_from, summary_budget)
        draft.summaries = [by_id[c.id] for c in selection.checkpoints]

        prompt, total = await self._count(draft)
        rounds = 0
        if total > available and not everything and room >= HISTORY_FLOOR_TOKENS:
            # The history is the remainder: what the turn counts missed comes out of it, before any block is reduced,
            # so a small miss never changes the stable text.
            rounds += 1
            await self._reduce(draft, total - available, [], (HISTORY,))
            prompt, total = await self._count(draft)
        applied: list[str] = []
        while total > available and rounds < MAX_ROUNDS:
            rounds += 1
            await self._reduce(draft, total - available, applied, REDUCTION_ORDER)
            prompt, total = await self._count(draft)

        recent_from = draft.history[0].seq if draft.history else request.next_seq_floor
        kept_lore = (*draft.constant_lore, *draft.activated_lore)
        kept_ids = {item.entry_id for item in kept_lore}
        return Assembly(
            prompt=prompt,
            max_length=max_length,
            context_limit=limit,
            available=available,
            token_total=total,
            blocks=await self._block_counts(draft),
            example_count=draft.examples,
            memories=tuple(draft.memories),
            summary_ids=tuple(summary.checkpoint.id for summary in draft.summaries),
            gaps=coverage_gaps([summary.checkpoint for summary in draft.summaries], recent_from),
            history_seqs=tuple(message.seq for message in draft.history),
            reductions=tuple(applied),
            current_truncated=truncated,
            lore=kept_lore,
            lore_cut=tuple(item for item in lore if item.entry_id not in kept_ids),
            model=self._tokenizer,
            profile=tuple(draft.profile),
            recent_from=recent_from,
        )

    # Rendering

    def _identity(self, draft: _Draft) -> str:
        return canonical_identity(self._request.card, frozenset(draft.dropped))

    def _communication(self, draft: _Draft) -> str:
        return communication_profile(self._request.card, self._request.persona, draft.examples)

    def _persona(self, draft: _Draft) -> str:
        return persona_block(self._request.persona, frozenset(draft.persona_dropped))

    def _constant_lore(self, draft: _Draft) -> str:
        return lore_block(CONSTANT_LORE_HEADER, [self._lore_lines[item.entry_id] for item in draft.constant_lore])

    def _activated_lore(self, draft: _Draft) -> str:
        return lore_block(ACTIVATED_LORE_HEADER, [self._lore_lines[item.entry_id] for item in draft.activated_lore])

    def _summary(self, draft: _Draft) -> str:
        return summary_block([summary.text for summary in draft.summaries])

    def _start_line(self, history: Sequence[Message]) -> str:
        """Returns the line of block 4 that tells the day `history` starts, or "" when a day marker opens it or real
        time is off. It stands in the dynamic context, which is new at every reply: a marker put on the oldest message
        instead would change the history the runtime keeps in its cache each time that message is another one."""
        zone = self._request.zone
        if zone is None or not history or history[0].id in self._request.day_markers:
            return ""
        return history_start_line(from_utc_text(history[0].created_at), zone)

    def _profile(self, draft: _Draft) -> str:
        return profile_block(self._request.persona, draft.profile)

    def _state(self, draft: _Draft) -> str:
        request, state = self._request, self._request.state
        time = (self._start_line(draft.history), *request.time)
        return state_block(state.lines, state.details if draft.state_details else (), time, request.photo)

    def _history_turns(self, message: Message) -> tuple[Turn, ...]:
        author = self._authors.get(message.character_id, "")
        return _turns(message, self._request.day_markers.get(message.id, ""), author)

    def _is_asked(self, message: Message) -> bool:
        """Tells whether `message` is one that a reply of a group answers: the budget never takes it."""
        first = self._request.answered_from
        return first is not None and message.author is Author.USER and message.seq >= first

    def _parts(self, draft: _Draft) -> ChatParts:
        request = self._request
        return ChatParts(
            stable_text=stable_text(
                self._global,
                self._identity(draft),
                self._communication(draft),
                self._persona(draft),
                self._constant_lore(draft),
                self._scenario,
                self._summary(draft),
                self._profile(draft),
            ),
            history=tuple(turn for message in draft.history for turn in self._history_turns(message)),
            state=self._state(draft),
            memories=memory_block(draft.memories),
            lore=self._activated_lore(draft),
            anchor=self._anchor,
            closing_note=self._closing_note,
            character_first_name=request.card.identity.first_name,
            user_display_name=request.persona.name,
            dictated=None if request.dictation is None else ("whole" if request.dictation.whole else "part"),
        )

    # Counting

    async def _tokens(self, text: str) -> int:
        return await self._counter.count(text, self._tokenizer)

    async def _count(self, draft: _Draft) -> tuple[FormattedPrompt, int]:
        """Renders the draft and returns it with the runtime's count of the whole prompt."""
        parts = self._parts(draft)
        if self._request.current is None:
            prompt = self._formatter.proactive(parts, draft.current)
        else:
            prompt = self._formatter.chat(parts, draft.current)
        return prompt, await self._counter.count(prompt.text, self._tokenizer, special=True)

    async def _turn_overhead(self) -> int:
        """Returns what the markers of one history turn add to its text in this family, plus one token for the joins.

        Measured on a fixed probe, two prompts that differ by one user and one character turn, so the counter's cache
        keeps it for the model. It only prices turns for the fill; the whole prompt is still counted.
        """
        probe = ChatParts(
            stable_text="Sistema.",
            history=(),
            state="",
            memories="",
            anchor="",
            character_first_name="Alba",
            user_display_name="Utente",
        )
        turns = (Turn("user", "Uno."), Turn("character", "Due."))
        bare = self._formatter.chat(probe, "Ciao.").text
        full = self._formatter.chat(replace(probe, history=turns), "Ciao.").text
        added = await self._counter.count(full, self._tokenizer, special=True)
        added -= await self._counter.count(bare, self._tokenizer, special=True)
        for turn in turns:
            added -= await self._tokens(turn.text)
        return max(0, -(-added // len(turns))) + 1

    async def _turn_cost(self, message: Message) -> int:
        cost = self._turn_costs.get(message.id)
        if cost is None:
            cost = sum([await self._tokens(turn.text) + self._overhead for turn in self._history_turns(message)])
            self._turn_costs[message.id] = cost
        return cost

    async def _block_counts(self, draft: _Draft) -> dict[str, int]:
        texts = {
            "global": self._global,
            "identity": self._identity(draft),
            "communication": self._communication(draft),
            "persona": self._persona(draft),
            "lore_constant": self._constant_lore(draft),
            "scenario": self._scenario,
            "summary": self._summary(draft),
            "profile": self._profile(draft),
            "state": self._state(draft),
            "memories": memory_block(draft.memories),
            "lore_activated": self._activated_lore(draft),
            "anchor": "\n".join(part for part in (self._anchor, self._closing_note) if part),
            "current": draft.current,
        }
        counts = {name: await self._tokens(text) for name, text in texts.items()}
        counts["history"] = sum([await self._turn_cost(message) for message in draft.history])
        return {name: counts[name] for name in BLOCK_NAMES}

    # Choosing

    async def _current_text(self) -> tuple[str, bool]:
        """Returns the current message for the prompt and whether it was cut: a text over CURRENT_MAX_TOKENS keeps its
        start, cut a little under the proportional length and counted again until the count fits. A proactive message
        and a reply of a group have no current message: an instruction takes the place of block 8, uncut."""
        if self._request.current is None:
            return self._instruction, False
        dictation = self._request.dictation
        text = self._request.current.content if dictation is None else dictation.text
        tokens = await self._tokens(text)
        truncated = False
        while tokens > CURRENT_MAX_TOKENS and text:
            keep = min(len(text) - 1, len(text) * CURRENT_MAX_TOKENS * 95 // (tokens * 100))
            text = text[: max(0, keep)]
            tokens = await self._tokens(text)
            truncated = True
        return text, truncated

    async def _examples_that_fit(self) -> int:
        """Returns how many examples block 3 shows: in saved order, stopping before the first one that would take the
        block over COMMUNICATION_MAX_TOKENS."""
        request = self._request
        examples = request.card.communication.examples
        for shown in range(1, len(examples) + 1):
            profile = communication_profile(request.card, request.persona, shown)
            if await self._tokens(profile) > COMMUNICATION_MAX_TOKENS:
                return shown - 1
        return len(examples)

    async def _persona_over_max(self) -> set[str]:
        """Returns the parts of OPTIONAL_PERSONA that block 10 leaves out to stay within PERSONA_MAX_TOKENS: none when
        the whole block fits, else `appearance`, then `about` as well. The age and the note are never left out, so the
        block can stay over its maximum only when they alone exceed it."""
        dropped: set[str] = set()
        for key in OPTIONAL_PERSONA:
            if await self._tokens(persona_block(self._request.persona, frozenset(dropped))) <= PERSONA_MAX_TOKENS:
                break
            dropped.add(key)
        return dropped

    async def _select_lore(self, items: Sequence[LoreItem], header: str, target: int, maximum: int) -> list[LoreItem]:
        """Returns the entries of `items`, already ordered, that one lore block holds within `target`, its books'
        budgets and, for one entry, `maximum` (lyrveil.context.lore.select). Each rendered line is counted alone by the
        runtime, so the counts of lines that do not change are reused from one reply to the next."""
        if not items:
            return []
        costs = {item.entry_id: await self._tokens(self._lore_lines[item.entry_id]) for item in items}
        return list(select(items, costs, await self._tokens(header), target, maximum))

    async def _retrieve(self, budget: int) -> RetrievalResult:
        if budget <= 0:
            return RetrievalResult(items=(), token_cost=0, candidate_count=0)
        request = self._request
        before = [message for message in request.history if not self._is_asked(message)]
        recent = [message.content for message in before[-QUERY_TURNS:]]
        query = RetrievalQuery(
            character_id=request.character_id,
            conversation_id=request.conversation_id,
            text="\n".join([*recent, request.current_text or request.hint]),
            topic=request.topic,
            language=request.language,
            token_budget=budget,
            now=request.now,
            include_shared=request.shares_memory,
            past_intent=is_past_intent(request.current_text, request.language),
            previous_ids=request.previous_memory_ids,
            zone=request.zone,
            known_ids=frozenset(fact.id for fact in request.profile),
            # A later message can be in the history, which is filled after the memories are chosen.
            quotes_before=min(self._boundary + 1, request.next_seq_floor),
            user_name=request.persona.name,
        )
        # The retriever reads the database: off the event loop, like every other read of a reply.
        return await to_thread.run_sync(self._retriever.retrieve_relevant_memories, query)

    async def _fill(self, candidates: Sequence[Message], budget: int) -> tuple[list[Message], int]:
        """Returns the newest candidates whose turn costs fit `budget`, oldest first, and their total cost. Stops at the
        first one that does not fit, so the history stays contiguous. In a group what follows the first message that the
        reply answers is kept whatever it costs, that message included: only HISTORY_BELOW_FLOOR takes some of it."""
        kept: list[Message] = []
        used = 0
        asked = next((index for index, message in enumerate(candidates) if self._is_asked(message)), len(candidates))
        for index in reversed(range(len(candidates))):
            cost = await self._turn_cost(candidates[index])
            if used + cost > budget and index < asked:
                break
            kept.append(candidates[index])
            used += cost
        kept.reverse()
        return kept, used

    # Reducing

    async def _reduce(self, draft: _Draft, overshoot: int, applied: list[str], names: Sequence[str]) -> None:
        """Applies the reductions `names`, in order and each until it is spent, until the runtime counts of what they
        removed reach `overshoot`. Adds the name of each reduction that removed something to `applied`."""
        saved = 0
        for name in names:
            while saved < overshoot:
                gained = await self._step(name, draft)
                if gained is None:
                    break
                saved += gained
                if name not in applied:
                    applied.append(name)
            if saved >= overshoot:
                return

    async def _step(self, name: str, draft: _Draft) -> int | None:
        """Removes the next piece of reduction `name` and returns the tokens it saved, or None when nothing is left."""
        if name == QUOTES:
            # The words of the user, the ones of the lowest memory first.
            place = next((i for i in reversed(range(len(draft.memories))) if draft.memories[i].quote), None)
            if place is None:
                return None
            before = await self._tokens(memory_block(draft.memories))
            plain = draft.memories[place]
            draft.memories[place] = replace(plain, quote="", token_cost=estimate_tokens(plain.line))
            return before - await self._tokens(memory_block(draft.memories))
        if name == EXAMPLES:
            if draft.examples == 0:
                return None
            before = await self._tokens(self._communication(draft))
            draft.examples -= 1
            return before - await self._tokens(self._communication(draft))
        if name == SUMMARIES:
            if not draft.summaries:
                return None
            before = await self._tokens(self._summary(draft))
            del draft.summaries[0]
            return before - await self._tokens(self._summary(draft))
        if name in (LORE_ACTIVATED, LORE_CONSTANT):
            # The kept entries are in the order of lyrveil.context.lore.ordered: the last is the lowest priority.
            kept = draft.activated_lore if name == LORE_ACTIVATED else draft.constant_lore
            render = self._activated_lore if name == LORE_ACTIVATED else self._constant_lore
            if not kept:
                return None
            before = await self._tokens(render(draft))
            kept.pop()
            return before - await self._tokens(render(draft))
        if name == MEMORIES:
            if not draft.memories:
                return None
            before = await self._tokens(memory_block(draft.memories))
            # Items are best first and a conflict group is adjacent: the lowest unit goes whole.
            group = draft.memories.pop().conflict_group_id
            while group is not None and draft.memories and draft.memories[-1].conflict_group_id == group:
                draft.memories.pop()
            return before - await self._tokens(memory_block(draft.memories))
        if name in (HISTORY, HISTORY_BELOW_FLOOR):
            oldest = next((place for place, item in enumerate(draft.history) if not self._is_asked(item)), None)
            if oldest is None or (oldest > 0 and name == HISTORY):
                return None
            costs = [await self._turn_cost(message) for message in draft.history]
            floor = HISTORY_FLOOR_TOKENS if name == HISTORY else 0
            if sum(costs) - costs[oldest] < floor:
                return None
            del draft.history[oldest]
            return costs[oldest]
        if name == IDENTITY:
            full = self._identity(draft)
            for key in OPTIONAL_IDENTITY:
                if key in draft.dropped:
                    continue
                draft.dropped.add(key)
                reduced = self._identity(draft)
                if reduced != full:
                    return await self._tokens(full) - await self._tokens(reduced)
            return None
        if name == PERSONA:
            full = self._persona(draft)
            for key in OPTIONAL_PERSONA:
                if key in draft.persona_dropped:
                    continue
                draft.persona_dropped.add(key)
                reduced = self._persona(draft)
                if reduced != full:
                    return await self._tokens(full) - await self._tokens(reduced)
            return None
        if name == PROFILE:
            if not draft.profile:
                return None
            before = await self._tokens(self._profile(draft))
            draft.profile.pop()
            return before - await self._tokens(self._profile(draft))
        if name == STATE:
            if not draft.state_details or not self._request.state.details:
                return None
            before = await self._tokens(self._state(draft))
            draft.state_details = False
            return before - await self._tokens(self._state(draft))
        raise ValueError(f"unknown reduction {name!r}")
