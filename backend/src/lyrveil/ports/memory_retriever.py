"""MemoryRetriever: the port through which the context builder asks for the memories and episodes of one reply
(docs/memory-engine.md, Retrieval contract; ADR 0011)."""

from dataclasses import dataclass
from datetime import datetime, tzinfo
from typing import Literal, Protocol

DEFAULT_MAX_ITEMS = 24

ItemType = Literal["memory", "episode"]


@dataclass(frozen=True)
class RetrievalQuery:
    """What one reply needs to remember.

    `text` is the latest user message and the two turns before it. `include_shared` is the conversation's
    `shares_memory`, which lets in the memories of the chats that share theirs with it (ADR 0079); `past_intent` tells
    that the user asks about the past (lyrveil.memory.retrieval.is_past_intent), which lets superseded memories in.
    `previous_ids` is the selection of the previous reply. `now` must be aware.
    With a `zone`, a memory whose text counts from the day it was said ("domani") shows that day in the zone (ADR
    0078); None, the value while real time is off, shows no day.
    `known_ids` are the memories that the prompt already holds elsewhere, in the profile of the user (ADR 0097): none of
    them is returned.
    `quotes_before` lets the best memories bring the words of the user they come from (ADR 0098), only from messages
    whose seq is lower, because the history can hold the others; 0 asks for none, and so does a None `zone`.
    `user_name` is the name those words are given to.
    """

    character_id: str
    conversation_id: str
    text: str
    topic: str | None
    language: str
    token_budget: int
    now: datetime
    include_shared: bool
    past_intent: bool
    previous_ids: frozenset[str]
    max_items: int = DEFAULT_MAX_ITEMS
    zone: tzinfo | None = None
    known_ids: frozenset[str] = frozenset()
    quotes_before: int = 0
    user_name: str = ""


@dataclass(frozen=True)
class ScoreParts:
    """The parts of an item's score, each in 0 to 1 before weighting, kept for diagnostics (Memory Studio)."""

    fts: float
    importance: float
    recency: float
    topic: float
    kind: float
    confidence: float
    status_factor: float
    locked_bonus: float
    previous_bonus: float


@dataclass(frozen=True)
class RetrievedMemory:
    """One selected memory or episode, ready for the prompt.

    `kind` is the memory kind, or `episode`. `status` is `active`, `uncertain` or `superseded` for a memory and
    `active` for an episode. `label` is the prompt label (`[sicuro]`, `[incerto]`, `[storia]`, `[per ora]`,
    `[passato]`, `[episodio]`) and `line` the rendered prompt line. `quote`, "" for most items, is the line under it
    with the user's own words, and `token_cost` the estimated cost of both.
    `conversation_id` is the chat the item was learned in, None for a memory of the shared scope.
    """

    id: str
    item_type: ItemType
    kind: str
    content: str
    status: str
    label: str
    line: str
    score: float
    parts: ScoreParts
    token_cost: int
    subject_key: str | None
    conflict_group_id: str | None
    conversation_id: str | None = None
    quote: str = ""


@dataclass(frozen=True)
class RetrievalResult:
    """The selection, best score first (members of one conflict group are adjacent), its total estimated token cost
    and how many candidates were scored."""

    items: tuple[RetrievedMemory, ...]
    token_cost: int
    candidate_count: int

    @property
    def ids(self) -> frozenset[str]:
        """The identifiers of the selection, to pass as `previous_ids` on the next reply."""
        return frozenset(item.id for item in self.items)


class MemoryRetriever(Protocol):
    """Finds the memories a reply should see. A semantic or hybrid retriever implements the same Protocol."""

    def retrieve_relevant_memories(self, query: RetrievalQuery) -> RetrievalResult:
        """Return the best memories and episodes that fit `token_budget`.

        Results always belong to `character_id`, and to `conversation_id` or, when
        `include_shared` is true, to the chats that share their memories with it or to
        the shared scope, and never name one of `known_ids`. Each item holds its score
        parts for diagnostics. An empty result is valid. Raises only on a database failure.
        """
        ...
