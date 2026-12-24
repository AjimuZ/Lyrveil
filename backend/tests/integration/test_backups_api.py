"""Checks `GET` and `POST /backups` on a real database (ADR 0089): the list, a backup that is started and followed, and
the refusal while another one is being written."""

import time
from pathlib import Path
from threading import Event
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from lyrveil.main import create_app
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services import backups
from lyrveil.services.backup_archive import check_backup, create_backup
from lyrveil.services.backups import BackupService
from lyrveil.settings import Settings

URL = "/api/v1/backups"


@pytest.fixture
def service(engine: Engine, database_path: Path) -> BackupService:
    upgrade_to_head(engine)
    return BackupService(database_path.parents[1])


@pytest.fixture
def client(settings: Settings, engine: Engine, service: BackupService) -> TestClient:
    return TestClient(create_app(settings, engine, backups=service), base_url="http://localhost:4200")


def ended(client: TestClient) -> dict[str, Any]:
    """Reads the list until no backup is being written, as the page does, or fails after 30 s."""
    deadline = time.monotonic() + 30
    while True:
        answer: dict[str, Any] = client.get(URL).json()
        if not answer["running"]:
            return answer
        assert time.monotonic() < deadline, "the backup never ended"
        time.sleep(0.02)


def test_a_backup_is_started_followed_and_listed(client: TestClient, service: BackupService) -> None:
    assert client.get(URL).json() == {"items": [], "running": False, "failure": None}
    assert client.post(URL).status_code == 202
    answer = ended(client)
    assert answer["failure"] is None
    [item] = answer["items"]
    path = service.folder / item["name"]
    check_backup(path)
    assert (item["bytes"], item["stale"]) == (path.stat().st_size, False)
    # The list tells when the backup was written, never where: the page shows the folder as text.
    assert sorted(item) == ["bytes", "created_at", "name", "stale"]


def test_a_second_request_is_refused_while_a_backup_is_written(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    go = Event()

    def slow(*args: object, **options: object) -> object:
        assert go.wait(30)
        return create_backup(*args, **options)  # type: ignore[arg-type]

    monkeypatch.setattr(backups, "create_backup", slow)
    try:
        first = client.post(URL)
        assert (first.status_code, first.json()["running"]) == (202, True)
        refused = client.post(URL)
        assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
        assert refused.json()["detail"] == "È già in corso un backup. Aspetta che finisca."
    finally:
        go.set()
    assert len(ended(client)["items"]) == 1


@pytest.mark.parametrize("method", ["PUT", "PATCH", "DELETE"])
def test_no_route_changes_or_removes_a_backup(client: TestClient, method: str) -> None:
    assert client.request(method, URL).status_code == 405
