"""FtsMemoryRetriever: the 1.0 MemoryRetriever, FTS5 candidates with Snowball stems, scored and packed into a token
budget (docs/memory-engine.md, Retrieval; ADR 0011).

Candidates are read in one read transaction under the hard scope filters of lyrveil.persistence.memory_retrieval; the
scoring and selection are the pure rules of lyrveil.memory.retrieval. Nothing is written by a retrieval: the use
counters are recorded separately, after the reply is committed.
"""

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime

from sqlalchemy import Connection, Engine

from lyrveil.context.blocks import PROFILE_HEADER
from lyrveil.context.time_context import day_in_words
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.personas import ChatPersona
from lyrveil.jobs.scheduler import read, write
from lyrveil.memory.profile import ProfileFact, category_of, choose_profile
from lyrveil.memory.quotes import MAX_QUOTES, MIN_MATCH, MIN_SHARED_STEMS, QUOTED_KINDS, best_words, render_quote
from lyrveil.memory.retrieval import (
    LABEL_SURE,
    MAX_EPISODE_CANDIDATES,
    MAX_FTS_CANDIDATES,
    MAX_STANDING_CANDIDATES,
    Candidate,
    RetrievalWeights,
    doubted_subjects,
    estimate_tokens,
    has_relative_date,
    holds_single_value,
    is_contested,
    render_line,
    score_all,
    select,
    settle_across_chats,
)
from lyrveil.memory.text import match_query, stems
from lyrveil.persistence import memory_retrieval as repository
from lyrveil.persistence.memory_retrieval import Scope
from lyrveil.ports.memory_retriever import RetrievalQuery, RetrievalResult, RetrievedMemory

# The query is the last three turns; past this many distinct stems the rest adds little and slows the MATCH.
MAX_QUERY_TERMS = 48
# The memories the profile of the user is chosen from. A chat reaches it only after thousands of messages, and then the
# ones left out are the least important.
MAX_USER_FACTS = 400


def _line(candidate: Candidate, query: RetrievalQuery) -> str:
    """Returns the candidate's prompt line, with the day it was said when its text needs it and the query has a zone."""
    if query.zone is None or candidate.said_at is None or not has_relative_date(candidate):
        return render_line(candidate)
    return render_line(candidate, day_in_words(candidate.said_at, query.now, query.zone))


def user_profile(
    connection: Connection,
    *,
    character_id: str,
    conversation_id: str,
    include_shared: bool,
    persona: ChatPersona,
    now: datetime,
) -> tuple[ProfileFact, ...]:
    """Returns the short profile of the user that every prompt of the conversation holds (ADR 0097), the fact to keep
    longest first; empty when nothing sure is known. `persona` is the conversation's own.

    The scope is the retriever's: the conversation and, with `include_shared` and `shares_memory = 1`, the chats of the
    same character and persona that share their memories (ADR 0079), settled among them as the recalled memories are.
    Raises only on a database failure, and ValueError for a naive `now`.
    """
    scope = Scope(character_id, conversation_id, include_shared, past_intent=False, now=to_utc_text(now))
    found = {
        candidate.id: candidate
        for candidate in repository.user_facts(connection, scope, MAX_USER_FACTS)
        if category_of(candidate) is not None or holds_single_value(candidate)
    }
    overruled: frozenset[str] = frozenset()
    if include_shared:
        # What the retriever compares the chats by, a whole doubt included, so that both tell the same fact.
        doubts = {item.conflict_group_id for item in found.values() if item.status == "uncertain"}
        for member in repository.conflict_members(connection, scope, sorted(filter(None, doubts))):
            found.setdefault(member.id, member)
        for memory_id, moment in repository.affirmed_dates(connection, sorted(found)).items():
            found[memory_id] = replace(found[memory_id], affirmed_at=moment)
        overruled = repository.overruled_memories(connection, scope, list(found))
    settled = settle_across_chats(list(found.values()), conversation_id, overruled)
    return choose_profile(settled, persona, PROFILE_HEADER.format(name=persona.name))


class FtsMemoryRetriever:
    """Retrieves from the database of `engine`. `weights` are the `memory.retrieval.*` settings; `token_cost` prices
    one rendered prompt line, by default lyrveil.memory.retrieval.estimate_tokens, and must never raise. Raises
    ValueError at construction when the weights cannot be normalized."""

    def __init__(
        self,
        engine: Engine,
        *,
        weights: RetrievalWeights | None = None,
        token_cost: Callable[[str], int] = estimate_tokens,
    ) -> None:
        self._engine = engine
        self._weights = weights or RetrievalWeights()
        # Fails at construction, not on the first reply, when the weights cannot be normalized.
        self._weights.normalized()
        self._token_cost = token_cost

    def retrieve_relevant_memories(self, query: RetrievalQuery) -> RetrievalResult:
        """Return the best memories and episodes that fit `token_budget`.

        Results always belong to `character_id`, and to `conversation_id` or, when `include_shared` is true and the
        conversation has `shares_memory = 1`, to its pool (ADR 0079) or the shared scope. Candidates are up to 64 FTS
        matches of the query's stems, up to 16 standing memories, the other members of any conflict group they reach,
        and up to 16 matching episodes. A fact that several chats of the pool hold comes from one of them, and one that
        the user settled otherwise in another chat does not come (lyrveil.memory.retrieval.settle_across_chats). Each
        item holds its score parts. With a `zone`, an item whose text counts from the day it was said shows that day.
        A memory of `known_ids` is compared and scored like the others and then left out, so what it replaces does not
        come back, and a weak match does not look like the best one because the best is already in the prompt.
        With `quotes_before`, up to MAX_QUOTES items bring the user's own words, in the budget the lines leave.
        An empty result is valid. Raises only on a database failure, and ValueError for a naive `now`.
        """
        scope = Scope(
            character_id=query.character_id,
            conversation_id=query.conversation_id,
            include_shared=query.include_shared,
            past_intent=query.past_intent,
            now=to_utc_text(query.now),
        )
        match = match_query(query.text, query.language, max_terms=MAX_QUERY_TERMS)

        def work(connection: Connection) -> tuple[list[Candidate], frozenset[str]]:
            found: dict[str, Candidate] = {}
            overruled: frozenset[str] = frozenset()
            if match is not None:
                for candidate in repository.matching_memories(connection, scope, match, MAX_FTS_CANDIDATES):
                    found[candidate.id] = candidate
            for candidate in repository.standing_memories(connection, scope, MAX_STANDING_CANDIDATES):
                found.setdefault(candidate.id, candidate)

            def complete_doubts() -> None:
                groups = sorted(
                    {
                        candidate.conflict_group_id
                        for candidate in found.values()
                        if candidate.conflict_group_id is not None and candidate.status == "uncertain"
                    }
                )
                for candidate in repository.conflict_members(connection, scope, groups):
                    found.setdefault(candidate.id, candidate)

            complete_doubts()
            if scope.include_shared:
                # Another chat may hold a newer value in words the query does not have: every value is compared, and
                # one in doubt brings the rest of its doubt.
                subjects = {item.subject_key for item in found.values() if holds_single_value(item)}
                for value in repository.subject_values(connection, scope, sorted(filter(None, subjects))):
                    found.setdefault(value.id, value)
                complete_doubts()
                for memory_id, moment in repository.affirmed_dates(connection, sorted(found)).items():
                    found[memory_id] = replace(found[memory_id], affirmed_at=moment)
                overruled = repository.overruled_memories(connection, scope, list(found))
            if match is not None:
                episodes = repository.matching_episodes(
                    connection, scope, match, MAX_EPISODE_CANDIDATES, query.language
                )
                for candidate in episodes:
                    found[candidate.id] = candidate
            return list(found.values()), overruled

        found, overruled = read(self._engine, work)
        settled = settle_across_chats(found, query.conversation_id, overruled)
        scored = [
            item
            for item in score_all(
                settled,
                topic_stems=frozenset(stems(query.topic or "", query.language)),
                now=query.now,
                previous_ids=query.previous_ids,
                weights=self._weights,
            )
            if item.candidate.id not in query.known_ids
        ]
        candidates = [item.candidate for item in scored]
        items = select(
            scored,
            token_budget=query.token_budget,
            max_items=query.max_items,
            token_cost=self._token_cost,
            line_of=lambda candidate: _line(candidate, query),
        )
        items = self._quoted(items, candidates, scope, query)
        return RetrievalResult(
            items=tuple(items), token_cost=sum(item.token_cost for item in items), candidate_count=len(candidates)
        )

    def _quoted(
        self, items: list[RetrievedMemory], candidates: Sequence[Candidate], scope: Scope, query: RetrievalQuery
    ) -> list[RetrievedMemory]:
        """Returns the selection with the user's own words under its best memories (ADR 0098), at most MAX_QUOTES, a
        message quoted once, in the tokens that the lines leave of the budget, so that words never cost a memory.

        Only a sure memory about the user (QUOTED_KINDS), of this very chat, that the message matches well and nothing
        contests brings words, and only from the messages of lyrveil.persistence.memory_retrieval.quotable_messages.
        Without a zone there is no day to give them, and old words with no day would read as words of now."""
        if query.quotes_before <= 0 or query.zone is None:
            return items
        doubted = doubted_subjects(candidates)
        settled = {candidate.id for candidate in candidates if not is_contested(candidate, doubted)}
        languages = {candidate.id: candidate.language for candidate in candidates}
        asked = frozenset(stems(query.text, query.language))
        wanted = [
            item
            for item in items
            if item.label == LABEL_SURE
            and item.kind in QUOTED_KINDS
            and item.parts.fts >= MIN_MATCH
            and len(asked.intersection(stems(item.content, languages[item.id]))) >= MIN_SHARED_STEMS
            and item.conversation_id == query.conversation_id
            and item.id in settled
        ]
        messages = read(
            self._engine,
            lambda connection: repository.quotable_messages(
                connection, scope, [item.id for item in wanted], query.known_ids, query.quotes_before
            ),
        )
        left = query.token_budget - sum(item.token_cost for item in items)
        quoted: dict[str, RetrievedMemory] = {}
        used: set[str] = set()
        for item in wanted:
            sources = [m for m in messages if m.memory_id == item.id and m.message_id not in used]
            found = best_words(item.content, sources, languages[item.id])
            if found is None:
                continue
            source, words = found
            quote = render_quote(query.user_name, day_in_words(source.said_at, query.now, query.zone), words)
            cost = self._token_cost(quote)
            if cost > left:
                continue
            left -= cost
            used.add(source.message_id)
            quoted[item.id] = replace(item, quote=quote, token_cost=item.token_cost + cost)
            if len(quoted) == MAX_QUOTES:
                break
        return [quoted.get(item.id, item) for item in items]

    def record_use(self, memory_ids: Sequence[str], now: datetime) -> int:
        """Step 5 of Selection, to call once the reply that used the selection is committed: sets `last_used_at` and
        adds 1 to `use_count` of each memory, in one write transaction, and returns how many memories changed. Episode
        identifiers are ignored. Raises ValueError for a naive `now`."""
        moment = to_utc_text(now)
        distinct = sorted(set(memory_ids))
        return write(self._engine, lambda connection: repository.record_use(connection, distinct, moment))
