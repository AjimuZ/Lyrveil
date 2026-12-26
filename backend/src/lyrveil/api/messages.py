"""Message routes of docs/api.md (Messages): send, history, edit, delete, regenerate, variants and activation.

Like the conversation routes they stay out of the committed OpenAPI document until it is next regenerated with the
Docker `openapi` target, so `include_in_schema` is off. `remember` belongs to a later phase; `diagnostics` is in
lyrveil.api.diagnostics.
"""

from typing import Literal

import anyio.from_thread
from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine

from lyrveil.api.jobs import wake_worker
from lyrveil.domain.messages import (
    DEFAULT_PAGE_SIZE,
    MAX_PAGE_SIZE,
    DirectionChoice,
    JobRef,
    Message,
    Variant,
    message_document,
)
from lyrveil.services.images import ImageService
from lyrveil.services.messages import MessageService

router = APIRouter(tags=["messages"], include_in_schema=False)


class VoiceOut(BaseModel):
    """The sound of a message, at `/media/voice/{id}`. For a `recorded` one, `status` tells about its transcript only:
    the sound is there in every state. `waveform` has 64 values from 0 to 100, or none while there is no sound."""

    id: str
    source: str
    status: str
    duration_ms: int | None
    waveform: list[int]
    truncated: bool
    error_code: str | None


class MessageOut(BaseModel):
    """A message as the chat shows it. `character_id` is the character that wrote it, null for the user (ADR 0090).
    `content` is the active variant's text, empty while a reply is queued. `job_id` names the job that still produces
    it, which `POST /jobs/{id}/cancel` stops; null once the message is final. `voice` is the sound of a voice message
    (lyrveil.domain.voice), whose `content` is the transcript."""

    id: str
    conversation_id: str
    seq: int
    author: str
    character_id: str | None
    kind: str
    status: str
    read_state: str | None
    active_variant_id: str | None
    content: str
    variant_count: int
    image_id: str | None = None
    job_id: str | None = None
    voice: VoiceOut | None = None
    edited_at: str | None
    created_at: str


class MessagePage(BaseModel):
    """`items` ascend by `seq`; `next_before_seq` is the `before_seq` of the next older page, null at the start."""

    items: list[MessageOut]
    next_before_seq: int | None


class MessageSearch(BaseModel):
    """`seqs` are the numbers of every matching message, ascending. The texts are not repeated here: the page reads them
    from the history."""

    seqs: list[int]


class JobOut(BaseModel):
    id: str
    kind: str
    status: str
    queue_position: int


class SendResult(BaseModel):
    """`others` holds the replies of a group that follow `reply`, each with its own `job_id` (ADR 0090)."""

    message: MessageOut
    reply: MessageOut
    job: JobOut
    others: list[MessageOut] = Field(default_factory=list)


class SpeakResult(BaseModel):
    """The reply of the character that the user chose, and the job that fills it."""

    reply: MessageOut
    job: JobOut


class RegenerateResult(BaseModel):
    message: MessageOut
    variant_id: str
    job: JobOut


class VariantOut(BaseModel):
    id: str
    message_id: str
    variant_no: int
    content: str
    source: str
    status: str
    created_at: str


class VariantList(BaseModel):
    items: list[VariantOut]


class SendMessage(BaseModel):
    """The text limit is checked by the service, which answers 413 over 8000 characters and 422 for blank text."""

    model_config = ConfigDict(extra="forbid")

    client_message_id: str | None = Field(default=None, min_length=1, max_length=100)
    content: str
    intent: Literal["auto", "text", "image"] = "auto"


class EditMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str


class RegenerateMessage(BaseModel):
    """A direction for the new version only (ADR 0101): a ready `choice`, or a `text` of the user's own. The service
    checks the text, and refuses both at once."""

    model_config = ConfigDict(extra="forbid")

    choice: DirectionChoice | None = None
    text: str | None = None


def _message(message: Message) -> MessageOut:
    # The same document as the `message` of the message events, so REST and the WebSocket never disagree on shape.
    return MessageOut.model_validate(message_document(message))


def _job(job: JobRef) -> JobOut:
    return JobOut(id=job.id, kind=job.kind, status=job.status, queue_position=job.queue_position)


def _variant(variant: Variant) -> VariantOut:
    return VariantOut(
        id=variant.id,
        message_id=variant.message_id,
        variant_no=variant.variant_no,
        content=variant.content,
        source=variant.source.value,
        status=variant.status.value,
        created_at=variant.created_at,
    )


def _wake_worker(request: Request) -> None:
    """Lets the workers see the job just queued at once (lyrveil.api.jobs.wake_worker)."""
    wake_worker(request)


def get_service(request: Request) -> MessageService:
    """Returns the service on the application's engine, in the deployment time zone, with the image service that
    `intent` `image` and the request detector queue their jobs through; startup always opens the database and the media
    store before it serves routes."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the message routes need a database")
    media = request.app.state.media
    return MessageService(engine, zone=request.app.state.settings.zone, images=ImageService(engine, media), media=media)


Service = Depends(get_service)


@router.get("/conversations/{conversation_id}/messages", response_model=MessagePage)
def list_messages(
    conversation_id: str,
    before_seq: int | None = Query(default=None, ge=1),
    limit: int = Query(default=DEFAULT_PAGE_SIZE, ge=1, le=MAX_PAGE_SIZE),
    service: MessageService = Service,
) -> MessagePage:
    """Returns one page of history: the newest messages below `before_seq`, oldest first. 404 for a missing or deleted
    chat."""
    page = service.history(conversation_id, before_seq, limit)
    return MessagePage(items=[_message(item) for item in page.items], next_before_seq=page.next_before_seq)


@router.get("/conversations/{conversation_id}/search", response_model=MessageSearch)
def search_messages(
    conversation_id: str,
    q: str = Query(max_length=200),
    service: MessageService = Service,
) -> MessageSearch:
    """Finds every message of one chat that contains `q` as one piece, case and accents ignored. `q` is plain text,
    never search syntax. 404 for a missing or deleted chat."""
    return MessageSearch(seqs=service.search(conversation_id, q))


@router.post("/conversations/{conversation_id}/messages", response_model=SendResult, status_code=202)
def send_message(
    conversation_id: str, body: SendMessage, request: Request, service: MessageService = Service
) -> SendResult:
    """Saves the user's message and queues the character's reply, which is an image when `intent` is `image` or, for
    `auto`, when the request detector reads the message as an image request, or when it asks to send the photo that the
    character offers. In a group every member that the message calls gets a reply of its own. Sending the same
    `client_message_id` again returns the first result. 404 for a missing or deleted chat, 409 for an archived chat or a
    full queue, 413 over 8000 characters and 422 for blank text, or for an `image` intent over 1000 characters."""
    sent = service.send(conversation_id, body.content, client_message_id=body.client_message_id, intent=body.intent)
    _wake_worker(request)
    return SendResult(
        message=_message(sent.message),
        reply=_message(sent.reply),
        job=_job(sent.job),
        others=[_message(other) for other in sent.others],
    )


@router.post(
    "/conversations/{conversation_id}/members/{character_id}/speak", response_model=SpeakResult, status_code=202
)
def make_speak(
    conversation_id: str, character_id: str, request: Request, service: MessageService = Service
) -> SpeakResult:
    """Makes one character of a group write now, without a message of the user, and returns its reply with the job that
    fills it. A character that already waits or writes keeps its one reply, which is returned. 404 for a missing or
    deleted chat and for a character that is not in it; 409 for an archived chat, one with a single character or without
    a message of the user, a character that is writing a new version of its reply, 12 messages of characters after the
    user's newest one, or a full queue."""
    reply, job = service.speak(conversation_id, character_id)
    _wake_worker(request)
    return SpeakResult(reply=_message(reply), job=_job(job))


@router.patch("/messages/{message_id}", response_model=MessageOut)
def edit_message(message_id: str, body: EditMessage, request: Request, service: MessageService = Service) -> MessageOut:
    """Edits a message by adding an `edited` variant, and invalidates what was derived from the old text. 404 for a
    missing message, 409 while it is being produced."""
    edited = service.edit(message_id, body.content)
    _wake_worker(request)
    return _message(edited)


@router.delete("/messages/{message_id}", status_code=204)
def delete_message(message_id: str, request: Request, service: MessageService = Service) -> Response:
    """Soft-deletes a message and invalidates what was derived from it; 404 when it does not exist or is already
    deleted, 409 while it is being produced. A voice note goes at any time: its transcription ends, and
    `message.deleted` tells of the reply that waited for that note alone."""
    for event_type, data in service.delete(message_id):
        anyio.from_thread.run_sync(request.app.state.events.publish, event_type, data)
    _wake_worker(request)
    return Response(status_code=204)


@router.post("/messages/{message_id}/regenerate", response_model=RegenerateResult, status_code=202)
def regenerate_message(
    message_id: str, request: Request, body: RegenerateMessage | None = None, service: MessageService = Service
) -> RegenerateResult:
    """Adds a variant to the last character message and queues its generation, with a direction when the optional body
    gives one. 409 for any other message, 422 for a direction that is blank, over 200 characters, given twice or
    refused by the content guard."""
    direction = body or RegenerateMessage()
    result = service.regenerate(message_id, choice=direction.choice, text=direction.text)
    _wake_worker(request)
    return RegenerateResult(message=_message(result.message), variant_id=result.variant_id, job=_job(result.job))


@router.get("/messages/{message_id}/variants", response_model=VariantList)
def list_variants(message_id: str, service: MessageService = Service) -> VariantList:
    """Returns every version of a message, in creation order."""
    return VariantList(items=[_variant(item) for item in service.variants(message_id)])


@router.post("/messages/{message_id}/variants/{variant_id}/activate", response_model=MessageOut)
def activate_variant(
    message_id: str, variant_id: str, request: Request, service: MessageService = Service
) -> MessageOut:
    """Shows another version of the last character message, and invalidates what was derived from the one shown
    before. 409 for any other message."""
    switched = service.activate_variant(message_id, variant_id)
    _wake_worker(request)
    return _message(switched)
