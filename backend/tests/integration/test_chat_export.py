"""T-MSG-22: the Markdown files of one chat and of every chat, on a migrated database, and who may download them."""

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import Connection, Engine, text

from integration.chats import SECOND, Group
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services import chat_export
from lyrveil.settings import Settings

API = "/api/v1/conversations"
NOW = "2026-11-01T10:00:00.000Z"
LAN_KEY = "cd" * 32


def add_chat(engine: Engine, chat: str, title: str, *, name: str = "Alba", status: str = "active") -> None:
    """Adds an empty chat of its own character `name`, with the default persona."""

    def work(connection: Connection) -> None:
        params = {"chat": chat, "title": title, "name": name, "status": status, "now": NOW}
        for sql in (
            "INSERT INTO characters (id, first_name, age, created_at, updated_at) "
            "VALUES (:chat || '-c', :name, 30, :now, :now)",
            "INSERT INTO conversations (id, character_id, title, status, persona_id, created_at, updated_at) "
            "SELECT :chat, :chat || '-c', :title, :status, id, :now, :now FROM user_personas WHERE is_default = 1",
        ):
            connection.execute(text(sql), params)

    write(engine, work)


def add_message(
    engine: Engine,
    chat: str,
    seq: int,
    content: str,
    at: str,
    *,
    author: str = "character",
    kind: str = "text",
    status: str = "complete",
    deleted: bool = False,
) -> None:
    """Adds a message whose shown text is `content`, with an older version that says something else."""

    def work(connection: Connection) -> None:
        message = f"{chat}-{seq}"
        params = {
            "id": message,
            "chat": chat,
            "seq": seq,
            "author": author,
            "kind": kind,
            "status": status,
            "content": content,
            "at": at,
            "deleted": at if deleted else None,
        }
        connection.execute(
            text(
                "INSERT INTO messages (id, conversation_id, seq, author, kind, status, active_variant_id, content, "
                "created_at, deleted_at) VALUES (:id, :chat, :seq, :author, :kind, :status, :id || '-2', :content, "
                ":at, :deleted)"
            ),
            params,
        )
        for number, words in ((1, "versione vecchia"), (2, content)):
            connection.execute(
                text(
                    "INSERT INTO message_variants (id, message_id, variant_no, content, content_hash, source, status, "
                    "created_at) VALUES (:variant, :id, :number, :words, 'h', 'generated', 'complete', :at)"
                ),
                {"variant": f"{message}-{number}", "id": message, "number": number, "words": words, "at": at},
            )

    write(engine, work)


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    write(engine, lambda connection: connection.execute(text("UPDATE user_personas SET name = 'Marco'")))
    return engine


@pytest.fixture
def client(settings: Settings, migrated: Engine) -> TestClient:
    return TestClient(create_app(settings, migrated), base_url="http://localhost:4200")


def test_a_chat_is_downloaded_with_its_days_authors_and_captions(
    client: TestClient, migrated: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(chat_export, "PAGE", 2)
    add_chat(migrated, "k1", "Serata al lago")
    add_message(migrated, "k1", 1, "Ciao", "2026-11-07T10:00:00.000Z", author="user")
    add_message(migrated, "k1", 2, "Ciao a te", "2026-11-07T10:01:00.000Z")
    add_message(migrated, "k1", 3, "segreto", "2026-11-07T10:02:00.000Z", author="user", deleted=True)
    # 23:30 UTC is already the next day in Rome.
    add_message(migrated, "k1", 4, "Il mare", "2026-11-07T23:30:00.000Z", kind="mixed")
    add_message(migrated, "k1", 5, "mai arrivata", "2026-11-07T23:31:00.000Z", status="failed")
    add_message(migrated, "k1", 6, "A met", "2026-11-07T23:32:00.000Z", status="interrupted")

    answer = client.get(f"{API}/k1/export")
    assert answer.status_code == 200
    assert answer.headers["content-type"] == "text/markdown; charset=utf-8"
    assert answer.headers["cache-control"] == "no-store"
    assert answer.headers["content-disposition"].startswith('attachment; filename="chat-alba-')
    heading, _, messages = answer.text.partition("## sabato 7 novembre 2026\n\n")
    assert heading.startswith("# Serata al lago\n\nChat con Alba. Tu sei Marco.\n\nScaricato da Lyrveil ")
    assert "Questo file non è cifrato" in heading
    assert messages == (
        "**Marco**, 11:00\n\nCiao\n\n"
        "**Alba**, 11:01\n\nCiao a te\n\n"
        "## domenica 8 novembre 2026\n\n"
        "**Alba**, 00:30\n\n*Foto eliminata*\n\nIl mare\n\n"
        "**Alba**, 00:32\n\nA met\n\n"
    )
    english = client.get(f"{API}/k1/export", params={"language": "en"}).text
    assert "## Saturday 7 November 2026" in english
    assert client.get(f"{API}/k1/export", params={"language": "fr"}).status_code == 422


def test_who_left_a_group_keeps_its_name_on_its_messages(client: TestClient, migrated: Engine) -> None:
    """T-GRP-17: the heading and the name of the file are of who is there now."""
    group = Group(migrated)
    group.join("Tessa")
    [reply] = group.send("Chiara, vieni?")
    group.finish(reply, "Non posso.")
    write(migrated, lambda c: conversation_repository.remove_member(c, group.conversation_id, SECOND))

    answer = client.get(f"{API}/{group.conversation_id}/export")

    assert answer.headers["content-disposition"].startswith('attachment; filename="chat-dario-tessa-')
    assert "\n\nChat con Dario Venturi e Tessa Neri. Tu sei Marco.\n\n" in answer.text
    [line] = [line for line in answer.text.splitlines() if line.startswith("**Chiara Riva**, ")]
    assert answer.text.endswith(f"{line}\n\nNon posso.\n\n")


def test_every_chat_is_in_one_file_by_character(client: TestClient, migrated: Engine) -> None:
    add_chat(migrated, "k1", "Con Zoe", name="Zoe")
    add_chat(migrated, "k2", "Con Alba", status="archived")
    add_chat(migrated, "k3", "Cancellata", name="Bea", status="deleted")
    add_message(migrated, "k1", 1, "Ci sei?", "2026-11-07T10:00:00.000Z")

    answer = client.get(f"{API}/export")
    assert answer.status_code == 200
    assert answer.headers["content-disposition"].startswith('attachment; filename="lyrveil-chat-')
    assert answer.text.startswith("# Le tue chat\n\nScaricato da Lyrveil ")
    assert [line for line in answer.text.splitlines() if line.startswith("## ")] == ["## Con Alba", "## Con Zoe"]
    assert "## Con Alba\n\nChat con Alba. Tu sei Marco.\n\nNessun messaggio.\n\n## Con Zoe" in answer.text
    assert answer.text.endswith("### sabato 7 novembre 2026\n\n**Zoe**, 11:00\n\nCi sei?\n\n")


def test_a_missing_or_deleted_chat_is_not_found_before_the_download_starts(
    client: TestClient, migrated: Engine
) -> None:
    add_chat(migrated, "k3", "Cancellata", status="deleted")
    for chat in ("k3", "none"):
        answer = client.get(f"{API}/{chat}/export")
        assert (answer.status_code, answer.json()["code"]) == (404, "NOT_FOUND")


def test_a_device_of_the_home_network_downloads_one_chat_at_a_time(migrated: Engine) -> None:
    add_chat(migrated, "k1", "Serata al lago")
    settings = Settings(control_token=SecretStr("ab" * 32), lan_address="home-pc.local", lan_key=SecretStr(LAN_KEY))
    app = create_app(settings, migrated)
    phone = TestClient(app, base_url="http://home-pc.local:4200", follow_redirects=False)
    assert phone.get(f"/api/v1/lan/pair/{LAN_KEY}").status_code == 303
    refused = phone.get(f"{API}/export")
    # Not FORBIDDEN_ORIGIN, which the app would take for a device that is not paired.
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert phone.get(f"{API}/k1/export").status_code == 200
    assert TestClient(app, base_url="http://localhost:4200").get(f"{API}/export").status_code == 200
