"""Memory routes of docs/api.md (Memory) that the Memory Studio uses: the memory list, one memory with its sources and
conflict group, create, edit, delete, lock, unlock, confirm and history; **Ricorda questo** on a message; the
contradictions and the user's choice in one; the proposals for the card and the application of one; the episode list;
and a conversation's summary checkpoints, relationship state and change log.

Not delivered: share, episode edits, relationship corrections and reprocess. Like the other routes of this phase they
stay out of the committed OpenAPI document until it is next regenerated with the Docker `openapi` target, so
`include_in_schema` is off.
"""

from dataclasses import asdict
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine

from lyrveil.persistence.memory_studio import MemoryFilter
from lyrveil.services.memories import MemoryEdit, MemoryService
from lyrveil.services.memory_studio import DEFAULT_PAGE, MAX_PAGE, MemoryStudioService
from lyrveil.services.profile_proposals import ProfileProposalService

router = APIRouter(tags=["memory"], include_in_schema=False)

Kind = Literal[
    "user_fact",
    "user_preference",
    "character_fact",
    "narrative_event",
    "promise",
    "decision",
    "open_thread",
    "boundary",
    "identity_candidate",
]
Provenance = Literal["stated", "inferred", "fictional", "user_confirmed"]
Status = Literal["active", "uncertain", "superseded", "contradicted", "expired", "invalidated"]


class SourceOut(BaseModel):
    """A message a memory, episode or state change rests on. `valid` is false once the message is deleted or shows
    another variant; `excerpt` is the start of the text that was read."""

    message_id: str
    conversation_id: str
    seq: int
    author: str
    excerpt: str
    valid: bool


class PeerOut(BaseModel):
    """Another memory of the same conflict group."""

    id: str
    content: str
    status: str
    provenance: str
    confidence: float


class MemoryOut(BaseModel):
    """A memory as the Studio lists it. `conflict_group_id` is set while the memory is part of a contradiction, and
    `status` is then `uncertain` until the user settles it."""

    id: str
    character_id: str
    scope: str
    conversation_id: str | None
    origin_conversation_id: str | None
    kind: str
    content: str
    subject_key: str | None
    value_text: str | None
    provenance: str
    durability: str
    status: str
    importance: int
    confidence: float
    locked: bool
    needs_review: bool
    valid_from: str | None
    valid_to: str | None
    expires_at: str | None
    superseded_by_id: str | None
    conflict_group_id: str | None
    version: int
    language: str
    last_used_at: str | None
    use_count: int
    created_at: str
    updated_at: str
    source_count: int = 0


class MemoryDetail(MemoryOut):
    """A memory with its source messages and the other memories of its conflict group."""

    sources: list[SourceOut]
    conflict: list[PeerOut]


class MemoryList(BaseModel):
    items: list[MemoryOut]
    next_cursor: str | None


class DoubtOut(BaseModel):
    """Memories in use that contradict each other, oldest first, at least one of them `uncertain`. An uncertain memory
    whose counterpart is gone or cannot be told is alone. `conversation_id` is null for a shared memory."""

    conversation_id: str | None
    memories: list[MemoryDetail]


class DoubtList(BaseModel):
    items: list[DoubtOut]


class ResolveDoubt(BaseModel):
    """The user's choice: the ids of the true memories and of the others. Together they are every memory the doubt had
    when it was read."""

    model_config = ConfigDict(extra="forbid")

    keep: list[str] = []
    refute: list[str] = []


class ProposalOut(BaseModel):
    """A memory that asks to change the character, with what the form starts from: `field` is the suggested one, null
    when the text names none, and `photo_tag` the English tag that says the same in the photos."""

    memory: MemoryDetail
    field: str | None
    value: str
    photo_tag: str | None


class ProposalFieldOut(BaseModel):
    """A field of the card a proposal may change. `append` says that the box starts from the `current` text; `add` adds
    a trait, and `current` is then null. A `locked` field is refused until the user unlocks it in the card."""

    path: str
    mode: Literal["replace", "append", "add"]
    current: str | None
    locked: bool


class ProposalList(BaseModel):
    items: list[ProposalOut]
    fields: list[ProposalFieldOut]


class ApplyProposal(BaseModel):
    """What the user reviewed: the `value` to write in `field`, the photo tag to add when there is one, and `current`,
    the text the field had on the page (null for the traits)."""

    model_config = ConfigDict(extra="forbid")

    field: str = Field(max_length=100)
    value: str = Field(max_length=20_000)
    photo_tag: str | None = Field(default=None, max_length=100)
    current: str | None


class AppliedProposalOut(BaseModel):
    """The version the card is at now. `changed` is false when the card already said so and kept its version."""

    character_id: str
    version_no: int
    changed: bool


class RevisionOut(BaseModel):
    """The memory as it was under `version`, and who changed it next (`user`, `extraction` or `consistency`) and why."""

    version: int
    actor: str
    reason: str
    created_at: str
    content: str | None
    subject: str | None
    value: str | None
    status: str | None
    provenance: str | None
    confidence: float | None
    importance: int | None


class RevisionList(BaseModel):
    items: list[RevisionOut]


class CreateMemory(BaseModel):
    model_config = ConfigDict(extra="forbid")

    conversation_id: str = Field(min_length=1)
    character_id: str | None = Field(default=None, min_length=1)
    content: str = Field(min_length=1, max_length=400)
    kind: Kind = "user_fact"
    importance: int = Field(default=3, ge=1, le=5)


class RememberMessage(BaseModel):
    """What to remember of a message: a text of 1 to 280 characters and its kind."""

    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=400)
    kind: Kind


class Remembered(BaseModel):
    """`created` is false when a memory in use already said it: `memory` is that one, now certain, or still `uncertain`
    when it is in doubt."""

    created: bool
    memory: MemoryDetail


class PatchMemory(BaseModel):
    """Only the fields present change. The text is 1 to 280 characters and the importance 1 to 5."""

    model_config = ConfigDict(extra="forbid")

    content: str | None = Field(default=None, max_length=400)
    subject: str | None = Field(default=None, max_length=200)
    value: str | None = Field(default=None, max_length=200)
    importance: int | None = None


class LinkOut(BaseModel):
    direction: Literal["from", "to"]
    relation: str
    episode_id: str
    title: str


class EpisodeOut(BaseModel):
    id: str
    character_id: str
    conversation_id: str
    title: str
    description: str
    occurred_at: str
    participants: list[str]
    importance: int
    status: str
    locked: bool
    created_at: str
    updated_at: str
    sources: list[SourceOut]
    links: list[LinkOut]


class EpisodeList(BaseModel):
    items: list[EpisodeOut]


class SummaryOut(BaseModel):
    """A checkpoint with its range, level, version and status. `content` holds `events`, `decisions`,
    `relationship_changes`, `unresolved`, `key_facts` and `source_seqs`, the messages the summary rests on."""

    id: str
    level: int
    from_seq: int
    to_seq: int
    version: int
    status: str
    text: str
    content: dict[str, Any]
    prompt_version: str
    token_count: int
    created_at: str


class SummaryList(BaseModel):
    items: list[SummaryOut]


class RecentEventOut(BaseModel):
    id: str
    title: str
    occurred_at: str


class RelationshipOut(BaseModel):
    """The relationship in words first (`description`, `bands`) and as numbers only for the advanced view (`values`)."""

    written: bool
    description: str
    narrative: str
    expectations: str
    boundaries: str
    emotional_state: str | None
    current_topic: str | None
    open_threads: list[str]
    goals: list[str]
    narrative_changes: list[str]
    recent_events: list[RecentEventOut]
    bands: dict[str, str]
    values: dict[str, int]
    updated_at: str | None


class HistoryOut(BaseModel):
    id: str
    event_kind: str
    dimension: str | None
    delta: int | None
    value_before: str | None
    value_after: str | None
    reason: str
    run_id: str | None
    status: str
    created_at: str
    sources: list[SourceOut]


class HistoryList(BaseModel):
    items: list[HistoryOut]


def _engine(request: Request) -> Engine:
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the memory routes need a database")
    return engine


def get_studio(request: Request) -> MemoryStudioService:
    """Returns the Studio service on the application's engine; startup always opens one before it serves routes."""
    return MemoryStudioService(_engine(request))


def get_memories(request: Request) -> MemoryService:
    """Returns the edit and delete service on the application's engine."""
    return MemoryService(_engine(request))


def get_proposals(request: Request) -> ProfileProposalService:
    """Returns the service of the proposals for the card on the application's engine."""
    return ProfileProposalService(_engine(request))


Studio = Depends(get_studio)
Memories = Depends(get_memories)
Proposals = Depends(get_proposals)


@router.get("/memories", response_model=MemoryList)
def list_memories(
    character_id: str = Query(min_length=1),
    conversation_id: str | None = None,
    scope: Literal["conversation", "shared"] | None = None,
    kind: Kind | None = None,
    provenance: Provenance | None = None,
    status: Annotated[list[Status] | None, Query()] = None,
    locked: bool | None = None,
    message_id: str | None = Query(default=None, max_length=64),
    q: str | None = Query(default=None, max_length=200),
    cursor: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=DEFAULT_PAGE, ge=1, le=MAX_PAGE),
    studio: MemoryStudioService = Studio,
) -> MemoryList:
    """Lists the character's memories, the most recently changed first. `status` can be repeated; without it every
    status is listed. `message_id` keeps those that rest on that message as it is shown now. `q` is plain text matched
    by stem, never search syntax. `next_cursor` is the `cursor` of the next page, null at the end. 404 for an unknown
    character."""
    filters = MemoryFilter(
        character_id=character_id,
        conversation_id=conversation_id,
        scope=scope,
        kind=kind,
        provenance=provenance,
        statuses=tuple(status or ()),
        locked=locked,
        message_id=message_id,
    )
    page = studio.list_memories(filters, q, limit, cursor)
    return MemoryList(items=[MemoryOut(**item) for item in page.items], next_cursor=page.next_cursor)


@router.post("/memories", response_model=MemoryDetail, status_code=201)
def create_memory(body: CreateMemory, studio: MemoryStudioService = Studio) -> MemoryDetail:
    """Adds a memory the user wrote to a conversation, confirmed by the user, for its member `character_id`: the first
    one when it is left out, which is the only one outside a group. 404 for an unknown conversation or member, 409 when
    that member already has a memory in use with the same content, and 422 for text or an importance out of range or a
    kind that only an extraction gives, with `CONTENT_POLICY_BLOCKED` when the text describes a minor."""
    return MemoryDetail(
        **studio.create(body.conversation_id, body.content, body.kind, body.importance, body.character_id)
    )


@router.post("/messages/{message_id}/remember", response_model=Remembered)
def remember_message(message_id: str, body: RememberMessage, studio: MemoryStudioService = Studio) -> Remembered:
    """**Ricorda questo**: writes a memory by hand in the message's conversation, or turns into one the memory in use
    that already says the same. In a group every member remembers a message of the user, and `memory` is the first
    one's. 404 for a message that does not exist or was deleted, 409 for one without a finished
    text and when a memory with the same words says the opposite, is a proposal for the card or is about the other of
    the two, and 422 for a text out of range or a kind the message cannot have, with `CONTENT_POLICY_BLOCKED` when the
    text describes a minor."""
    memory, created = studio.remember(message_id, body.content, body.kind)
    return Remembered(created=created, memory=MemoryDetail(**memory))


@router.get("/memories/conflicts", response_model=DoubtList)
def list_conflicts(
    character_id: str = Query(min_length=1),
    conversation_id: str | None = None,
    studio: MemoryStudioService = Studio,
) -> DoubtList:
    """Lists the contradictions the user can settle, the oldest first, up to 200, each with its memories and their
    sources. Every uncertain memory is in one of them. 404 for an unknown character."""
    return DoubtList(items=[DoubtOut(**item) for item in studio.conflicts(character_id, conversation_id)])


@router.get("/memories/proposals", response_model=ProposalList)
def list_proposals(
    character_id: str = Query(min_length=1),
    conversation_id: str | None = None,
    proposals: ProfileProposalService = Proposals,
) -> ProposalList:
    """Lists the memories that ask to change the character and wait for the user, the newest first, up to 200, each with
    the suggested field and value, and the card fields they can change. 404 for an unknown character."""
    found = proposals.list_proposals(character_id, conversation_id)
    return ProposalList(
        items=[ProposalOut(**item) for item in found["items"]],
        fields=[ProposalFieldOut(**field) for field in found["fields"]],
    )


@router.get("/memories/{memory_id}", response_model=MemoryDetail)
def get_memory(memory_id: str, studio: MemoryStudioService = Studio) -> MemoryDetail:
    """Returns one memory with its sources and conflict group; 404 when it does not exist."""
    return MemoryDetail(**studio.get_memory(memory_id))


@router.patch("/memories/{memory_id}", response_model=MemoryDetail)
def patch_memory(
    memory_id: str,
    body: PatchMemory,
    memories: MemoryService = Memories,
    studio: MemoryStudioService = Studio,
) -> MemoryDetail:
    """Corrects a memory and records a revision. 404 when it does not exist, 409 when another memory in use has the same
    content, and 422 for text or an importance out of range, with `CONTENT_POLICY_BLOCKED` when the new text describes a
    minor."""
    fields = body.model_dump(exclude_unset=True)
    memories.edit(memory_id, MemoryEdit(**fields))
    return MemoryDetail(**studio.get_memory(memory_id))


@router.delete("/memories/{memory_id}", status_code=204)
def delete_memory(memory_id: str, memories: MemoryService = Memories) -> Response:
    """Deletes the memory and leaves a tombstone; 404 when it does not exist."""
    memories.delete(memory_id)
    return Response(status_code=204)


@router.post("/memories/{memory_id}/lock", response_model=MemoryDetail)
def lock_memory(memory_id: str, studio: MemoryStudioService = Studio) -> MemoryDetail:
    """Protects the memory from automation; 404 when it does not exist."""
    return MemoryDetail(**studio.set_locked(memory_id, True))


@router.post("/memories/{memory_id}/unlock", response_model=MemoryDetail)
def unlock_memory(memory_id: str, studio: MemoryStudioService = Studio) -> MemoryDetail:
    """Lets automation change the memory again; 404 when it does not exist."""
    return MemoryDetail(**studio.set_locked(memory_id, False))


@router.post("/memories/{memory_id}/confirm", response_model=MemoryDetail)
def confirm_memory(memory_id: str, studio: MemoryStudioService = Studio) -> MemoryDetail:
    """Makes the memory `user_confirmed` with confidence 1.0, recording a revision. 404 when it does not exist, 409
    when it is not in use."""
    return MemoryDetail(**studio.confirm(memory_id))


@router.post("/memories/{memory_id}/resolve", status_code=204)
def resolve_conflict(memory_id: str, body: ResolveDoubt, studio: MemoryStudioService = Studio) -> Response:
    """Settles the contradiction the memory is in: the kept memories become `user_confirmed` and active, the others
    `contradicted`, all together. 404 when the memory does not exist, 409 when it is not in doubt or the contradiction
    holds other memories than the ones named, and 422 for an empty choice or a memory in both lists."""
    studio.resolve(memory_id, body.keep, body.refute)
    return Response(status_code=204)


@router.post("/memories/{memory_id}/apply-to-profile", response_model=AppliedProposalOut)
def apply_to_profile(
    memory_id: str, body: ApplyProposal, proposals: ProfileProposalService = Proposals
) -> AppliedProposalOut:
    """Writes the reviewed value in one field of the card, as a new version with actor `proposal`, and closes the
    proposal. 404 when the memory does not exist; 409 when the proposal is closed, the field is locked or no longer
    holds `current`; 422 for a memory that is no proposal and for a field, a value or a tag the card cannot take, with
    `CONTENT_POLICY_BLOCKED` when the text describes a minor. A refusal changes nothing."""
    applied = proposals.apply(memory_id, body.field, body.value, body.photo_tag, body.current)
    return AppliedProposalOut(**asdict(applied))


@router.get("/memories/{memory_id}/revisions", response_model=RevisionList)
def memory_revisions(memory_id: str, studio: MemoryStudioService = Studio) -> RevisionList:
    """Returns the memory's history, newest first; 404 when it does not exist."""
    return RevisionList(items=[RevisionOut(**item) for item in studio.revisions(memory_id)])


@router.get("/episodes", response_model=EpisodeList)
def list_episodes(
    character_id: str = Query(min_length=1),
    conversation_id: str | None = None,
    status: Literal["active", "invalidated"] = "active",
    q: str | None = Query(default=None, max_length=200),
    studio: MemoryStudioService = Studio,
) -> EpisodeList:
    """Lists the character's episodes, the most recent first, up to 200, with their sources and links; 404 for an
    unknown character."""
    episodes = studio.list_episodes(character_id, conversation_id, q, status)
    return EpisodeList(items=[EpisodeOut(**item) for item in episodes])


@router.get("/conversations/{conversation_id}/summaries", response_model=SummaryList)
def conversation_summaries(conversation_id: str, studio: MemoryStudioService = Studio) -> SummaryList:
    """Returns every summary checkpoint of the conversation with its status; 404 for an unknown conversation."""
    return SummaryList(items=[SummaryOut(**item) for item in studio.summaries(conversation_id)])


@router.get("/conversations/{conversation_id}/relationship", response_model=RelationshipOut)
def conversation_relationship(
    conversation_id: str, character_id: str | None = None, studio: MemoryStudioService = Studio
) -> RelationshipOut:
    """Returns the relationship state of the member `character_id` of the conversation, its first one when that is left
    out; `written` is false before a run wrote one. 404 for an unknown conversation or member."""
    return RelationshipOut(**studio.relationship(conversation_id, character_id))


@router.get("/conversations/{conversation_id}/relationship/history", response_model=HistoryList)
def conversation_relationship_history(
    conversation_id: str, character_id: str | None = None, studio: MemoryStudioService = Studio
) -> HistoryList:
    """Returns the change log of that member's relationship state, newest first, with reasons and sources; 404 as the
    route above."""
    found = studio.relationship_history(conversation_id, character_id)
    return HistoryList(items=[HistoryOut(**item) for item in found])
