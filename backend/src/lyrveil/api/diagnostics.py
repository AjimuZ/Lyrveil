"""Diagnostic routes of docs/api.md: the prompt assembly of a reply, the conversation's replies that have one, the
memories behind a reply for the chat, and the application settings the settings hub writes (`GET` and `PATCH
/settings`: `app.diagnostic_mode`, `chat.real_time` since ADR 0061, `proactive.enabled` and
`proactive.max_per_day_global` since ADR 0086, `images.auto_detect_requests`, `images.contextual_enabled` since ADR
0117, and `voice.enabled` and `voice.replies` since ADR 0094).

Like the other routes of this phase they stay out of the committed OpenAPI document until it is next regenerated with
the Docker `openapi` target, so `include_in_schema` is off. Both diagnostic reads answer 404 while the mode is off; the
memories behind a reply are read in any case, because the chat shows them.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine

from lyrveil.domain.voice import VoiceReplies
from lyrveil.scheduling.rules import MAX_MAX_PER_DAY_GLOBAL, MIN_MAX_PER_DAY_GLOBAL
from lyrveil.services.app_settings import AppSettingsService
from lyrveil.services.diagnostics import DiagnosticsService

router = APIRouter(tags=["diagnostics"], include_in_schema=False)


class MemoryUsed(BaseModel):
    """A memory or episode that was in the prompt, with its score and the parts of the score (each 0 to 1, before
    weighting). `place` is `recalled` for one of the recalled memories, or `profile` for a fact of the short profile of
    the user, which nothing scored: its `score` is null and its `parts` are empty. `quoted` tells that the user's own
    words stood under it. `content` is its text now, null once
    it was deleted. `origin_title` is the title of the chat it was learned in when that is not the reply's own, else
    null."""

    id: str
    type: str
    kind: str
    status: str
    label: str
    place: Literal["recalled", "profile"]
    quoted: bool
    score: float | None
    token_cost: int
    parts: dict[str, float]
    content: str | None
    origin_title: str | None


class LoreUsed(BaseModel):
    """A lore entry that was active for the reply. `block` is `lore_constant` or `lore_activated`; `status` is `kept`
    (it is in the prompt) or `cut` (a budget, its block's maximum or a reduction left it out). `content_hash` is the
    SHA-256 of its content then; `title` and `book_name` are the current ones, null once the entry is deleted."""

    entry_id: str
    book_id: str
    content_hash: str
    matched_key: str | None
    block: str
    status: str
    title: str | None
    book_name: str | None


class SummaryUsed(BaseModel):
    id: str
    level: int
    from_seq: int
    to_seq: int
    version: int
    status: str
    token_count: int


class GenerationUsed(BaseModel):
    """How the reply was made: the `model` the runtime had loaded, the `template` of its prompt, the `sampler` values
    sent, the window (`context_limit`), the most tokens it could write (`max_length`), the tokens read and written, how
    many `generations` it took, and the times in milliseconds. `reply_tokens` is null when the runtime did not count
    them."""

    model: str
    template: str
    context_limit: int
    max_length: int
    sampler: dict[str, float]
    prompt_tokens: int
    reply_tokens: int | None
    generations: int
    wait_ms: int
    prompt_ms: int
    writing_ms: int
    total_ms: int


class Diagnostics(BaseModel):
    """The stored assembly of one reply. `blocks` maps each prompt block to its token count; `budgets` holds
    `context_limit`, `reply_reserve`, `safety_margin`, `available`, `memory_target` and `summary_target`. `notes`
    are the corrective notes of the anchor, `gaps` the message ranges no summary covers. `generation` is null for a
    reply written before it was recorded. `prompt_text` is null unless it was stored while diagnostic mode was on."""

    message_id: str
    conversation_id: str
    variant_id: str | None
    created_at: str
    token_total: int
    context_limit: int
    blocks: dict[str, int]
    budgets: dict[str, int]
    example_count: int
    notes: list[str]
    reductions: list[str]
    gaps: list[list[int]]
    history_count: int
    current_truncated: bool
    memories: list[MemoryUsed]
    lore_refs: list[LoreUsed]
    summaries: list[SummaryUsed]
    generation: GenerationUsed | None
    prompt_text: str | None


class DiagnosticReply(BaseModel):
    """A reply with a stored assembly: `excerpt` is the start of its text."""

    message_id: str
    seq: int
    excerpt: str
    token_total: int
    context_limit: int
    created_at: str


class DiagnosticReplies(BaseModel):
    items: list[DiagnosticReply]


class MemoryBehind(BaseModel):
    """A memory or episode that was in the prompt of a reply, in plain words. `content` is its text now, null once it
    was deleted. `place` is `profile` for a basic fact about the user that every reply of the chat has, and `recalled`
    for a memory this reply recalled; `quoted` tells that the user's own words stood under it. `conversation_id` is the
    chat it was learned in, and `origin_title` that chat's title when it is not the reply's own."""

    id: str
    type: Literal["memory", "episode"]
    kind: str
    place: Literal["recalled", "profile"]
    quoted: bool
    content: str | None
    conversation_id: str
    origin_title: str | None


class ReplyMemories(BaseModel):
    """The memories behind the version of a message that is shown now. `recorded` is false when nothing is stored for
    it, which is not the same as a reply that had no memory."""

    recorded: bool
    memories: list[MemoryBehind]


class Settings(BaseModel):
    """The application settings delivered so far."""

    model_config = ConfigDict(populate_by_name=True)

    diagnostic_mode: bool = Field(alias="app.diagnostic_mode")
    real_time: bool = Field(alias="chat.real_time")
    proactive_enabled: bool = Field(alias="proactive.enabled")
    proactive_daily_cap: int = Field(alias="proactive.max_per_day_global")
    photo_requests: bool = Field(alias="images.auto_detect_requests")
    contextual_photos: bool = Field(alias="images.contextual_enabled")
    voice_enabled: bool = Field(alias="voice.enabled")
    voice_replies: VoiceReplies = Field(alias="voice.replies")


class SettingsPatch(BaseModel):
    """Only the keys present change; an unknown key is refused with 422. The daily maximum is strict, so `true` is not
    read as 1."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    diagnostic_mode: bool | None = Field(default=None, alias="app.diagnostic_mode")
    real_time: bool | None = Field(default=None, alias="chat.real_time")
    proactive_enabled: bool | None = Field(default=None, alias="proactive.enabled")
    proactive_daily_cap: (
        Annotated[int, Field(strict=True, ge=MIN_MAX_PER_DAY_GLOBAL, le=MAX_MAX_PER_DAY_GLOBAL)] | None
    ) = Field(default=None, alias="proactive.max_per_day_global")
    photo_requests: bool | None = Field(default=None, alias="images.auto_detect_requests")
    contextual_photos: bool | None = Field(default=None, alias="images.contextual_enabled")
    voice_enabled: bool | None = Field(default=None, alias="voice.enabled")
    voice_replies: VoiceReplies | None = Field(default=None, alias="voice.replies")


def get_service(request: Request) -> DiagnosticsService:
    """Returns the service on the application's engine; startup always opens one before it serves routes."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the diagnostic routes need a database")
    return DiagnosticsService(engine)


def get_app_settings(request: Request) -> AppSettingsService:
    """Returns the switches on the application's engine; startup always opens one before it serves routes."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the settings routes need a database")
    return AppSettingsService(engine)


Service = Depends(get_service)
Switches = Depends(get_app_settings)


@router.get("/messages/{message_id}/diagnostics", response_model=Diagnostics)
def message_diagnostics(message_id: str, service: DiagnosticsService = Service) -> Diagnostics:
    """Returns the prompt assembly stored for the reply. 404 while diagnostic mode is off and for a reply with none."""
    return Diagnostics.model_validate(service.reply(message_id))


@router.get("/conversations/{conversation_id}/diagnostics", response_model=DiagnosticReplies)
def conversation_diagnostics(conversation_id: str, service: DiagnosticsService = Service) -> DiagnosticReplies:
    """Lists the replies of the conversation that have a stored assembly, newest first. 404 while diagnostic mode is off
    and for an unknown conversation."""
    return DiagnosticReplies(items=[DiagnosticReply(**item) for item in service.replies(conversation_id)])


@router.get("/messages/{message_id}/memories", response_model=ReplyMemories)
def message_memories(message_id: str, service: DiagnosticsService = Service) -> ReplyMemories:
    """Returns the memories the shown version of the reply had in its prompt, without the prompt, the scores or the
    other parts of the record. Works with diagnostic mode off. 404 for a message that does not exist or was deleted."""
    return ReplyMemories.model_validate(service.memories_behind(message_id))


def _settings(service: DiagnosticsService, switches: AppSettingsService) -> Settings:
    return Settings(
        diagnostic_mode=service.enabled(),
        real_time=switches.real_time(),
        proactive_enabled=switches.proactive_enabled(),
        proactive_daily_cap=switches.proactive_daily_cap(),
        photo_requests=switches.photo_requests(),
        contextual_photos=switches.contextual_photos(),
        voice_enabled=switches.voice_enabled(),
        voice_replies=switches.voice_replies(),
    )


@router.get("/settings", response_model=Settings, response_model_by_alias=True)
def get_settings(service: DiagnosticsService = Service, switches: AppSettingsService = Switches) -> Settings:
    """Returns the application settings that exist: `app.diagnostic_mode`, false by default, `chat.real_time`,
    `images.auto_detect_requests` and `voice.enabled`, true by default, `proactive.enabled` and
    `images.contextual_enabled`, false by default, `proactive.max_per_day_global`, 6 by default, and `voice.replies`,
    `mirror` by default."""
    return _settings(service, switches)


@router.patch("/settings", response_model=Settings, response_model_by_alias=True)
def patch_settings(
    body: SettingsPatch, service: DiagnosticsService = Service, switches: AppSettingsService = Switches
) -> Settings:
    """Changes the settings present in the body and returns all of them. 422 for a key that does not exist, for a
    daily maximum outside 1 to 24 and for an unknown `voice.replies`."""
    if body.diagnostic_mode is not None:
        service.set_enabled(body.diagnostic_mode)
    if body.real_time is not None:
        switches.set_real_time(body.real_time)
    if body.proactive_daily_cap is not None:
        switches.set_proactive_daily_cap(body.proactive_daily_cap)
    if body.proactive_enabled is not None:
        switches.set_proactive_enabled(body.proactive_enabled)
    if body.photo_requests is not None:
        switches.set_photo_requests(body.photo_requests)
    if body.contextual_photos is not None:
        switches.set_contextual_photos(body.contextual_photos)
    if body.voice_enabled is not None:
        switches.set_voice_enabled(body.voice_enabled)
    if body.voice_replies is not None:
        switches.set_voice_replies(body.voice_replies)
    return _settings(service, switches)
