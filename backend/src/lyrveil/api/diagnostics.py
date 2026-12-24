"""Diagnostic routes of docs/api.md: the prompt assembly of a reply, the conversation's replies that have one, and the
application settings the settings hub writes (`GET` and `PATCH /settings`: `app.diagnostic_mode` and, since ADR 0061,
`chat.real_time`).

Like the other routes of this phase they stay out of the committed OpenAPI document until it is next regenerated with
the Docker `openapi` target, so `include_in_schema` is off. Both diagnostic reads answer 404 while the mode is off.
"""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine

from lyrveil.services.app_settings import AppSettingsService
from lyrveil.services.diagnostics import DiagnosticsService

router = APIRouter(tags=["diagnostics"], include_in_schema=False)


class MemoryUsed(BaseModel):
    """A memory or episode that was in the prompt, with its score and the parts of the score (each 0 to 1, before
    weighting). `content` is its text now, null once it was deleted. `origin_title` is the title of the chat it was
    learned in when that is not the reply's own, else null."""

    id: str
    type: str
    kind: str
    status: str
    label: str
    score: float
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


class Diagnostics(BaseModel):
    """The stored assembly of one reply. `blocks` maps each prompt block to its token count; `budgets` holds
    `context_limit`, `reply_reserve`, `safety_margin`, `available`, `memory_target` and `summary_target`. `notes`
    are the corrective notes of the anchor, `gaps` the message ranges no summary covers. `prompt_text` is null
    unless it was stored while diagnostic mode was on."""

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


class Settings(BaseModel):
    """The application settings delivered so far."""

    model_config = ConfigDict(populate_by_name=True)

    diagnostic_mode: bool = Field(alias="app.diagnostic_mode")
    real_time: bool = Field(alias="chat.real_time")


class SettingsPatch(BaseModel):
    """Only the keys present change; an unknown key is refused with 422."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    diagnostic_mode: bool | None = Field(default=None, alias="app.diagnostic_mode")
    real_time: bool | None = Field(default=None, alias="chat.real_time")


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


@router.get("/settings", response_model=Settings, response_model_by_alias=True)
def get_settings(service: DiagnosticsService = Service, switches: AppSettingsService = Switches) -> Settings:
    """Returns the application settings that exist: `app.diagnostic_mode`, false by default, and `chat.real_time`, true
    by default."""
    return Settings(diagnostic_mode=service.enabled(), real_time=switches.real_time())


@router.patch("/settings", response_model=Settings, response_model_by_alias=True)
def patch_settings(
    body: SettingsPatch, service: DiagnosticsService = Service, switches: AppSettingsService = Switches
) -> Settings:
    """Changes the settings present in the body and returns all of them. 422 for a key that does not exist."""
    if body.diagnostic_mode is not None:
        service.set_enabled(body.diagnostic_mode)
    if body.real_time is not None:
        switches.set_real_time(body.real_time)
    return Settings(diagnostic_mode=service.enabled(), real_time=switches.real_time())
