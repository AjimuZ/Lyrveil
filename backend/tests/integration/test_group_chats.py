"""A group as a chat of the list (T-GRP-09; ADR 0090) on a real database: what nobody does in it without being asked."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine

from integration.chats import Group, add_second_member
from integration.test_image_job import Harness, conversation_of
from integration.test_image_modes import Proposals, set_flag
from integration.test_proactive_settings import API, DEFAULTS, change_global
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings

NOW = "2026-11-07T10:00:00.000Z"


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def test_nobody_writes_first_in_a_group(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    change_global(client, {"proactive.enabled": True})
    refused = client.patch(f"{API}/conversations/{group.conversation_id}/proactive", json={"enabled": True})
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert client.get(f"{API}/conversations/{group.conversation_id}/proactive").json() == DEFAULTS


def test_nobody_proposes_a_photo_in_a_group(engine: Engine, tmp_path: Path) -> None:
    upgrade_to_head(engine)
    proposals = Proposals(Harness(engine, MediaStore(tmp_path / "media"), []))
    chat = conversation_of(engine)
    set_flag(engine, settings_repository.IMAGES_CONTEXTUAL_ENABLED, True)
    # Enough messages for a proposal, as in test_image_modes.py, were it not for the second member.
    proposals.fill(chat, 3)
    write(engine, lambda connection: add_second_member(connection, chat, NOW))
    assert proposals.queue(chat) is None
