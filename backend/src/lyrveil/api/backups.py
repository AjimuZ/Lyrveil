"""Backup routes of docs/api.md (Jobs, scheduling, notifications, settings, data): `GET` and `POST /backups` (ADR 0089).

There is no route that restores, downloads or deletes a backup: a backup is every chat, memory and photo at once, and
restoring stops the services. Not in the committed OpenAPI document yet, for the reason given in
lyrveil.api.conversations.
"""

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from lyrveil.domain.identifiers import to_utc_text
from lyrveil.services.backups import BackupFailure, BackupService

router = APIRouter(prefix="/backups", tags=["data"], include_in_schema=False)


class BackupOut(BaseModel):
    """One backup of the data volume. `stale` is true when something was deleted for good after it was written."""

    name: str
    created_at: str
    bytes: int
    stale: bool


class BackupList(BaseModel):
    """The backups, newest first. `running` is true while one is being written, the daily one included. `failure` says
    why the last one failed, null when it did not and while one is being written."""

    items: list[BackupOut]
    running: bool
    failure: BackupFailure | None


def get_service(request: Request) -> BackupService:
    """Returns the application's BackupService, which `main` builds."""
    service: BackupService | None = request.app.state.backups
    if service is None:
        raise RuntimeError("the backup routes need a BackupService")
    return service


Service = Depends(get_service)


def _list(service: BackupService) -> BackupList:
    overview = service.overview()
    return BackupList(
        items=[
            BackupOut(name=item.name, created_at=to_utc_text(item.created_at), bytes=item.size, stale=item.stale)
            for item in overview.backups
        ],
        running=overview.running,
        failure=overview.failure,
    )


@router.get("", response_model=BackupList)
def list_backups(service: BackupService = Service) -> BackupList:
    """Returns the backups kept in the data volume."""
    return _list(service)


@router.post("", status_code=202, response_model=BackupList)
def make_backup(service: BackupService = Service) -> BackupList:
    """Starts a backup and answers at once with the same list; `running` goes back to false when it ended. 409
    `CONFLICT` while another backup, the daily one included, is being written."""
    service.request()
    return _list(service)
