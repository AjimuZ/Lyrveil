"""Media routes of docs/api.md (Images, Voice messages): the files of character assets, generated images and voice
messages, and the portraits of cards that are not saved yet, served outside the JSON API under `/media`.

A route takes an identifier and looks the path up in the database; no part of the request path becomes a file path
(docs/security.md, File safety). The image routes read the stored files only, so they work with ComfyUI off.
"""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, Response
from sqlalchemy import Engine

from lyrveil.api.assets import Service
from lyrveil.api.characters import Portraits
from lyrveil.api.images import ImageApiService
from lyrveil.media.wav import MEDIA_TYPE as VOICE_TYPE
from lyrveil.services.assets import CharacterAssetService
from lyrveil.services.images import ImageService
from lyrveil.services.portraits import PortraitService
from lyrveil.services.voice_clips import VoiceClipService

router = APIRouter(prefix="/media", tags=["media"], include_in_schema=False)

# ADR 0063: the browser keeps no copy of a file on disk, so deleting a chat or a character leaves none on the PC.
# The files come from this machine or the LAN, so reading them again costs little.
_CACHE_CONTROL = "no-store"


def _file(service: CharacterAssetService, asset_id: str, *, thumbnail: bool) -> FileResponse:
    path, media_type = service.media_file(asset_id, thumbnail=thumbnail)
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": _CACHE_CONTROL})


@router.get("/assets/{asset_id}")
def read_asset_file(asset_id: str, service: CharacterAssetService = Service) -> FileResponse:
    """Serves the file of a live asset with its media type. Answers 404 `NOT_FOUND` for an id that names no live
    asset."""
    return _file(service, asset_id, thumbnail=False)


@router.get("/assets/{asset_id}/thumbnail")
def read_asset_thumbnail(asset_id: str, service: CharacterAssetService = Service) -> FileResponse:
    """Serves the WebP thumbnail of a live asset, longest side at most 512 pixels. Answers 404 `NOT_FOUND` for an id
    that names no live asset."""
    return _file(service, asset_id, thumbnail=True)


def _image_file(service: ImageService, image_id: str, *, thumbnail: bool) -> FileResponse:
    path, media_type = service.media_file(image_id, thumbnail=thumbnail)
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": _CACHE_CONTROL})


@router.get("/images/{image_id}/original")
def read_image_original(image_id: str, service: ImageService = ImageApiService) -> FileResponse:
    """Serves the original file of a live generated image with its media type. Answers 404 `NOT_FOUND` for an id that
    names no live image."""
    return _image_file(service, image_id, thumbnail=False)


@router.get("/images/{image_id}/thumbnail")
def read_image_thumbnail(image_id: str, service: ImageService = ImageApiService) -> FileResponse:
    """Serves the WebP thumbnail of a live generated image, longest side at most 512 pixels. Answers 404 `NOT_FOUND`
    for an id that names no live image."""
    return _image_file(service, image_id, thumbnail=True)


@router.get("/portraits/{job_id}/original")
def read_portrait(job_id: str, portraits: PortraitService = Portraits) -> Response:
    """Serves the PNG of a portrait that is drawn and not saved (ADR 0109). Answers 404 `NOT_FOUND` for any other id, a
    portrait that became an avatar included."""
    return Response(portraits.picture(job_id), media_type="image/png", headers={"Cache-Control": _CACHE_CONTROL})


@router.get("/portraits/{job_id}/thumbnail")
def read_portrait_thumbnail(job_id: str, portraits: PortraitService = Portraits) -> Response:
    """Serves the WebP thumbnail of the same portrait, longest side at most 512 pixels. Answers as the route above."""
    picture = portraits.picture(job_id, small=True)
    return Response(picture, media_type="image/webp", headers={"Cache-Control": _CACHE_CONTROL})


def get_voice_clips(request: Request) -> VoiceClipService:
    """Returns the service on the application's engine and media store; startup always opens both before it serves
    routes."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the voice routes need a database")
    return VoiceClipService(engine, request.app.state.media)


VoiceClips = Depends(get_voice_clips)


@router.get("/voice/{clip_id}")
def read_voice_file(clip_id: str, service: VoiceClipService = VoiceClips) -> FileResponse:
    """Serves the sound of a voice message as WAV. A `Range` header gets that part with 206, which a player needs to
    jump ahead. Answers 404 `NOT_FOUND` for an id that names no live clip and for a clip without a sound yet."""
    return FileResponse(service.media_file(clip_id), media_type=VOICE_TYPE, headers={"Cache-Control": _CACHE_CONTROL})
