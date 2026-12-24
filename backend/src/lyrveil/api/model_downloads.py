"""Routes of docs/api.md that download catalog models from the app (ADR 0107), over ModelDownloads.

`GET`, `POST` and `DELETE /settings/models/download`, `POST /settings/models/download/pause` and `.../resume`. Every
one answers the same document, and the event `model.download` carries its `download` part whenever it changes. A paired
device may use them like the other settings. Not in the committed OpenAPI document yet, for the reason given in
lyrveil.api.conversations.
"""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field

from lyrveil.catalog import ID_PATTERN
from lyrveil.orchestration.download_files import MAX_PROFILES
from lyrveil.services.model_downloads import ModelDownloads

router = APIRouter(prefix="/settings/models/download", tags=["settings"], include_in_schema=False)


class DownloadStart(BaseModel):
    """The catalog profiles to download, one after the other, and that the user accepted the license of each. There is
    no field for an address, a file name or a size: they come from the catalog of the container that downloads."""

    model_config = ConfigDict(extra="forbid")

    profiles: list[Annotated[str, Field(pattern=ID_PATTERN)]] = Field(min_length=1, max_length=MAX_PROFILES)
    accept_licenses: bool = False


def get_service(request: Request) -> ModelDownloads:
    """Returns the application's ModelDownloads, which `main` builds."""
    service: ModelDownloads | None = request.app.state.model_downloads
    if service is None:
        raise RuntimeError("the download routes need ModelDownloads")
    return service


Service = Depends(get_service)


@router.get("")
def read_download(service: ModelDownloads = Service) -> dict[str, Any]:
    """Returns the open download, null when there is none, the bytes that a download may use and every catalog profile
    with its state, size and license. Never waits for the container."""
    return service.overview()


@router.post("", status_code=202)
def start_download(body: DownloadStart, service: ModelDownloads = Service) -> dict[str, Any]:
    """Starts the download of the profiles that are not there yet. 404 for an identifier that is not of the catalog, 422
    `LICENSE_NOT_ACCEPTED`, 409 `DOWNLOAD_OPEN`, `MODEL_PROFILE_UNAVAILABLE` (a larger machine is needed),
    `INSUFFICIENT_SPACE`, `DOWNLOADER_MISSING` (setup must run once) or `CONFLICT` (all there already), and 503
    `ORCHESTRATOR_UNAVAILABLE`."""
    service.start(body.profiles, body.accept_licenses)
    return service.overview()


@router.post("/pause", status_code=202)
def pause_download(service: ModelDownloads = Service) -> dict[str, Any]:
    """Pauses the open download, which keeps what arrived. 409 `CONFLICT` when none is open."""
    service.pause()
    return service.overview()


@router.post("/resume", status_code=202)
def resume_download(service: ModelDownloads = Service) -> dict[str, Any]:
    """Goes on with a paused, interrupted or failed download. 409 `CONFLICT` when none is open, and
    `INSUFFICIENT_SPACE` when the disk filled up meanwhile."""
    service.resume()
    return service.overview()


@router.delete("", status_code=202)
def cancel_download(service: ModelDownloads = Service) -> dict[str, Any]:
    """Cancels the open download and deletes what it left unfinished. The state is `cancelling` until that is done. 409
    `CONFLICT` when none is open."""
    service.cancel()
    return service.overview()
