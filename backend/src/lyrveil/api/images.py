"""Image routes of docs/api.md (Images): the explicit request, the answers to a contextual proposal and the metadata
of a generated image. The files are served by api/media.py.

Delivered with P05.4b: `GET /images/{id}`. Delivered with P05.5a: `POST /conversations/{id}/images` and `POST
/image-proposals/{id}/accept` and `/reject`.
Delivered with P05.6: `GET /images` (the gallery), `POST /images/{id}/regenerate` and `DELETE /images/{id}`.
Since ADR 0117 the two answers to a proposal are announced with `image.proposal_closed`.
"""

from typing import Any

import anyio.from_thread
from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Engine

from lyrveil.api.messages import RegenerateResult, SendResult, _job, _message, _wake_worker
from lyrveil.media.store import MediaStore
from lyrveil.persistence.image_proposals import ACCEPTED
from lyrveil.ports.events import IMAGE_PROPOSAL_CLOSED
from lyrveil.services.image_proposals import ImageProposalService
from lyrveil.services.images import (
    GALLERY_MAX_PAGE_SIZE,
    GALLERY_PAGE_SIZE,
    MAX_CFG,
    MAX_REQUEST_CHARS,
    MAX_STEPS,
    MIN_CFG,
    MIN_STEPS,
    ImageService,
)

router = APIRouter(tags=["images"], include_in_schema=False)


class ImageRequestBody(BaseModel):
    """The explicit request of docs/api.md (Images). Aspect, quality and the outfit are checked by the service, which
    answers 422 `VALIDATION_ERROR`; the ranges of `seed`, `steps` and `cfg` too."""

    model_config = ConfigDict(extra="forbid")

    request: str = Field(max_length=MAX_REQUEST_CHARS)
    aspect: str = "auto"
    outfit: str | None = None
    quality: str | None = None
    seed: int | None = None
    steps: int | None = Field(default=None, ge=MIN_STEPS, le=MAX_STEPS)
    cfg: float | None = Field(default=None, ge=MIN_CFG, le=MAX_CFG)


def get_image_service(request: Request) -> ImageService:
    """Returns the service on the application's engine and media store; startup always opens both first."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the image routes need a database")
    media: MediaStore = request.app.state.media
    return ImageService(engine, media)


ImageApiService = Depends(get_image_service)


def get_proposal_service(request: Request) -> ImageProposalService:
    """Returns the proposal service on the application's engine and media store."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the image routes need a database")
    return ImageProposalService(engine, ImageService(engine, request.app.state.media))


ProposalService = Depends(get_proposal_service)


def _announce_closed(request: Request, proposal_id: str, conversation_id: str, status: str) -> None:
    """Publishes `image.proposal_closed`, so that the chat open on another device takes the proposal away."""
    data = {"proposal_id": proposal_id, "conversation_id": conversation_id, "status": status}
    anyio.from_thread.run_sync(request.app.state.events.publish, IMAGE_PROPOSAL_CLOSED, data)


@router.post("/conversations/{conversation_id}/images", response_model=SendResult, status_code=202)
def request_image(
    conversation_id: str, body: ImageRequestBody, request: Request, service: ImageService = ImageApiService
) -> SendResult:
    """Saves the request as the user's message and queues the `image_request` job that answers it, in one
    transaction. 404 for a missing or deleted chat, 409 for an archived chat or a full queue, and 422 for a blank
    request, one that describes a minor, one that asks for the likeness of a real person (`REAL_PERSON_REFUSED`), an
    unknown aspect or quality, a value out of range or an outfit the character does not have."""
    sent = service.request(
        conversation_id,
        body.request,
        aspect=body.aspect,
        outfit=body.outfit,
        quality=body.quality,
        seed=body.seed,
        steps=body.steps,
        cfg=body.cfg,
    )
    _wake_worker(request)
    return SendResult(message=_message(sent.message), reply=_message(sent.reply), job=_job(sent.job))


@router.post("/image-proposals/{proposal_id}/accept", response_model=SendResult, status_code=202)
def accept_proposal(proposal_id: str, request: Request, service: ImageProposalService = ProposalService) -> SendResult:
    """Answers yes to a contextual proposal: queues its image and publishes `image.proposal_closed`. `message` and
    `reply` are the image placeholder. 404 for an unknown proposal, 409 for one already answered or expired, an archived
    chat or a full queue."""
    sent = service.accept(proposal_id)
    _announce_closed(request, proposal_id, sent.reply.conversation_id, ACCEPTED)
    _wake_worker(request)
    return SendResult(message=_message(sent.message), reply=_message(sent.reply), job=_job(sent.job))


@router.post("/image-proposals/{proposal_id}/reject")
def reject_proposal(
    proposal_id: str, request: Request, service: ImageProposalService = ProposalService
) -> dict[str, Any]:
    """Answers no to a contextual proposal, publishes `image.proposal_closed` and returns the proposal. 404 for an
    unknown proposal, 409 for one already answered or expired."""
    proposal = service.reject(proposal_id)
    _announce_closed(request, proposal_id, proposal["conversation_id"], proposal["status"])
    return proposal


def _with_urls(metadata: dict[str, Any]) -> dict[str, Any]:
    image_id = metadata["id"]
    return {
        **metadata,
        "url": f"/media/images/{image_id}/original",
        "thumbnail_url": f"/media/images/{image_id}/thumbnail",
    }


@router.get("/images")
def list_images(
    character_id: str | None = None,
    conversation_id: str | None = None,
    purpose: str | None = None,
    cursor: str | None = None,
    limit: int = Query(GALLERY_PAGE_SIZE, ge=1, le=GALLERY_MAX_PAGE_SIZE),
    service: ImageService = ImageApiService,
) -> dict[str, Any]:
    """The gallery: live images, newest first, as `GET /images/{id}` shows them. `next_cursor` is the `cursor` of the
    next page, null on the last. 422 `VALIDATION_ERROR` for an unknown `purpose` or a `cursor` the server did not
    issue."""
    items, next_cursor = service.list_page(
        character_id=character_id, conversation_id=conversation_id, purpose=purpose, cursor=cursor, limit=limit
    )
    return {"items": [_with_urls(item) for item in items], "next_cursor": next_cursor}


@router.get("/images/{image_id}")
def read_image(image_id: str, service: ImageService = ImageApiService) -> dict[str, Any]:
    """Returns the metadata of a live image: its size, the request, the scene, the final prompts, the seed and the
    sampler values, the profile and the preset that produced the file, and when. The submitted workflow stays out.
    Answers 404 `NOT_FOUND` for an id that names no live image."""
    return _with_urls(service.get(image_id))


class RegenerateImageBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    keep_seed: bool = False


@router.post("/images/{image_id}/regenerate", response_model=RegenerateResult, status_code=202)
def regenerate_image(
    image_id: str, request: Request, body: RegenerateImageBody | None = None, service: ImageService = ImageApiService
) -> RegenerateResult:
    """Draws the image again as a new variant of its message, from the stored prompts: a new seed unless `keep_seed`.
    404 for an unknown image; 409 when the image has no chat, the chat is archived, the message is not the last one or
    is still being produced, or the queue is full; 422 `CONTENT_POLICY_BLOCKED` when the stored prompt holds a tag that
    no picture draws."""
    result = service.regenerate(image_id, keep_seed=body.keep_seed if body is not None else False)
    _wake_worker(request)
    return RegenerateResult(message=_message(result.message), variant_id=result.variant_id, job=_job(result.job))


@router.delete("/images/{image_id}", status_code=204)
def delete_image(image_id: str, service: ImageService = ImageApiService) -> Response:
    """Deletes the image and its files. 404 for an unknown or deleted image, 409 while it is a character's primary
    image."""
    service.delete(image_id)
    return Response(status_code=204)
