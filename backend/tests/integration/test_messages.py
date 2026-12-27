"""Checks messages on a real database: T-MSG-02, T-MSG-04 to T-MSG-06, T-MSG-08, T-MSG-14, T-MSG-15 and the sends of
T-MSG-16, and the directions of T-MSG-20 (integration level)."""

import json
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from lyrveil.domain.errors import ConflictError
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.messages import Author, MessageStatus, message_document
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.persistence.messages import get_message, insert_message, take_seq
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.conversations import ConversationService
from lyrveil.services.messages import MessageService
from lyrveil.settings import Settings

NOW = "2026-11-07T10:00:00.000Z"
API = "/api/v1"


def add_character(engine: Engine) -> str:
    character_id = new_id()

    def work(connection: Connection) -> None:
        connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, status, created_at, updated_at) "
                "VALUES (:id, 'Alba', 30, 'active', :now, :now)"
            ),
            {"id": character_id, "now": NOW},
        )

    write(engine, work)
    return character_id


def count(engine: Engine, table: str) -> int:
    with engine.connect() as connection:
        return int(connection.execute(text(f"SELECT count(*) FROM {table}")).scalar_one())


def finish_reply(engine: Engine, message: dict[str, Any], content: str) -> None:
    """Does what the reply job will do: writes the text into the message's active variant and completes both."""

    def work(connection: Connection) -> None:
        params = {"content": content, "message": message["id"], "variant": message["active_variant_id"]}
        connection.execute(
            text("UPDATE message_variants SET content = :content, status = 'complete' WHERE id = :variant"), params
        )
        connection.execute(
            text("UPDATE messages SET content = :content, status = 'complete' WHERE id = :message"), params
        )

    write(engine, work)


def execute(engine: Engine, sql: str) -> None:
    write(engine, lambda connection: connection.execute(text(sql)))


@pytest.fixture
def chat(settings: Settings, engine: Engine) -> str:
    upgrade_to_head(engine)
    return ConversationService(engine).create(add_character(engine)).id


@pytest.fixture
def client(settings: Settings, engine: Engine, chat: str) -> TestClient:
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def send(client: TestClient, chat: str, content: str = "Ciao", **body: object) -> dict[str, Any]:
    response = client.post(f"{API}/conversations/{chat}/messages", json={"content": content, **body})
    assert response.status_code == 202, response.text
    result: dict[str, Any] = response.json()
    return result


def history(client: TestClient, chat: str, **query: object) -> dict[str, Any]:
    response = client.get(f"{API}/conversations/{chat}/messages", params=query)
    assert response.status_code == 200, response.text
    page: dict[str, Any] = response.json()
    return page


def test_a_send_saves_the_message_and_queues_one_reply_job(client: TestClient, engine: Engine, chat: str) -> None:
    sent = send(client, chat, "Com'è andata?", client_message_id="c-1")
    assert (sent["message"]["seq"], sent["message"]["author"], sent["message"]["status"]) == (1, "user", "complete")
    assert sent["message"]["read_state"] == "sent"
    assert (sent["reply"]["seq"], sent["reply"]["author"], sent["reply"]["status"]) == (2, "character", "queued")
    assert sent["reply"]["content"] == ""
    assert (sent["job"]["kind"], sent["job"]["status"], sent["job"]["queue_position"]) == ("chat_reply", "queued", 1)
    with engine.connect() as connection:
        job = connection.execute(text("SELECT message_id, conversation_id FROM generation_jobs")).one()
    assert tuple(job) == (sent["reply"]["id"], chat)


def test_the_history_holds_every_field_of_a_message_that_its_events_have(
    client: TestClient, engine: Engine, chat: str
) -> None:
    """A field of the events alone would be lost at the next reload of the page."""
    sent = send(client, chat, "Com'è andata?")
    with engine.connect() as connection:
        stored = [get_message(connection, sent[name]["id"]) for name in ("message", "reply")]
    documents = [message_document(message) for message in stored if message is not None]
    assert client.get(f"{API}/conversations/{chat}/messages").json()["items"] == documents
    assert [sent["message"], sent["reply"]] == documents


def test_sending_twice_with_one_client_id_returns_the_first_result_and_writes_nothing(
    client: TestClient, engine: Engine, chat: str
) -> None:
    first = send(client, chat, client_message_id="c-1")
    again = send(client, chat, "Testo diverso", client_message_id="c-1")
    assert again == first
    assert (count(engine, "messages"), count(engine, "message_variants"), count(engine, "generation_jobs")) == (2, 2, 1)
    finish_reply(engine, first["reply"], "Ciao a te")
    other = send(client, chat, client_message_id="c-2")
    assert other["message"]["seq"] == 3


def test_the_message_is_saved_before_its_job_and_a_retry_queues_the_missing_job(engine: Engine, chat: str) -> None:
    full = MessageService(engine, JobQueue(max_active=0))
    with pytest.raises(ConflictError):
        full.send(chat, "Salvami", client_message_id="c-1")
    assert count(engine, "generation_jobs") == 0
    saved = full.history(chat).items
    assert [(item.author.value, item.status.value) for item in saved] == [("user", "complete"), ("character", "failed")]
    assert saved[0].content == "Salvami"
    retried = MessageService(engine).send(chat, "Salvami", client_message_id="c-1")
    assert (retried.message.id, retried.reply.id) == (saved[0].id, saved[1].id)
    assert retried.reply.status.value == "queued"
    assert (count(engine, "messages"), count(engine, "generation_jobs")) == (2, 1)


def test_a_message_sent_while_the_reply_waits_or_has_shown_nothing_joins_it(
    client: TestClient, engine: Engine, chat: str
) -> None:
    """T-MSG-16: one reply and one job stand after the last message, whichever send is repeated."""
    first = send(client, chat, "Ciao", client_message_id="c-1")
    second = send(client, chat, "Com'è andata?", client_message_id="c-2")
    assert (second["message"]["seq"], second["reply"]["seq"]) == (2, 3)
    assert (second["reply"]["id"], second["job"]) == (first["reply"]["id"], first["job"])

    # The run has claimed the reply and still shows no text.
    execute(engine, "UPDATE messages SET status = 'streaming' WHERE author = 'character'")
    execute(engine, "UPDATE generation_jobs SET status = 'running'")
    third = send(client, chat, "Ci sei?", client_message_id="c-3")
    assert (third["message"]["seq"], third["reply"]["seq"], third["job"]["id"]) == (3, 4, first["job"]["id"])
    shown = [(item["seq"], item["id"]) for item in history(client, chat)["items"]]
    assert shown == [
        (1, first["message"]["id"]),
        (2, second["message"]["id"]),
        (3, third["message"]["id"]),
        (4, first["reply"]["id"]),
    ]

    for number, sent in enumerate((first, second, third), start=1):
        again = send(client, chat, "Testo diverso", client_message_id=f"c-{number}")
        assert again["message"]["id"] == sent["message"]["id"]
        assert (again["reply"], again["job"]) == (third["reply"], third["job"])
    assert (count(engine, "messages"), count(engine, "message_variants"), count(engine, "generation_jobs")) == (4, 4, 1)


@pytest.mark.parametrize(
    "change",
    [
        "UPDATE messages SET status = 'streaming', content = 'Be' WHERE author = 'character'",
        "UPDATE messages SET status = 'failed' WHERE author = 'character'",
        "UPDATE messages SET kind = 'image' WHERE author = 'character'",
        "UPDATE generation_jobs SET status = 'running', cancel_requested_at = '2026-11-07T10:00:00.000Z'",
        "UPDATE generation_jobs SET status = 'failed'",
    ],
    ids=["shown", "failed", "image", "stopping", "ended"],
)
def test_a_message_never_joins_a_reply_that_shows_text_or_will_not_be_made(
    client: TestClient, engine: Engine, chat: str, change: str
) -> None:
    """T-MSG-16."""
    first = send(client, chat)
    execute(engine, change)
    second = send(client, chat)
    assert (second["message"]["seq"], second["reply"]["seq"]) == (3, 4)
    assert second["job"]["id"] != first["job"]["id"]


def test_a_message_never_joins_a_new_version_of_an_earlier_reply(client: TestClient, engine: Engine, chat: str) -> None:
    """T-MSG-16: the version answers the message before it, and the new message gets its own reply."""
    first = send(client, chat)
    finish_reply(engine, first["reply"], "Ciao a te")
    assert client.post(f"{API}/messages/{first['reply']['id']}/regenerate").status_code == 202
    second = send(client, chat)
    assert (second["message"]["seq"], second["reply"]["seq"]) == (3, 4)
    assert count(engine, "generation_jobs") == 3


def test_a_message_that_joins_a_reply_without_a_job_queues_the_job(engine: Engine, chat: str) -> None:
    """T-MSG-16: the first send died between its two transactions."""
    service = MessageService(engine)
    first = service.send(chat, "Ciao", client_message_id="c-1")
    execute(engine, "DELETE FROM generation_jobs")
    second = service.send(chat, "Ci sei?")
    assert (second.reply.id, second.job.status) == (first.reply.id, "queued")
    assert service.send(chat, "Ciao", client_message_id="c-1").job.id == second.job.id
    assert count(engine, "generation_jobs") == 1


def test_a_send_is_refused_for_blank_or_oversized_text_and_unusable_chats(
    client: TestClient, engine: Engine, chat: str
) -> None:
    url = f"{API}/conversations/{chat}/messages"
    blank = client.post(url, json={"content": "  "})
    assert (blank.status_code, blank.json()["code"]) == (422, "VALIDATION_ERROR")
    large = client.post(url, json={"content": "x" * 8001})
    assert (large.status_code, large.json()["code"]) == (413, "PAYLOAD_TOO_LARGE")
    assert client.post(url, json={"content": "x" * 8000}).status_code == 202
    assert client.post(f"{API}/conversations/missing/messages", json={"content": "a"}).status_code == 404
    client.patch(f"{API}/conversations/{chat}", json={"archived": True})
    assert client.post(url, json={"content": "a"}).status_code == 409
    client.patch(f"{API}/conversations/{chat}", json={"archived": False})
    client.delete(f"{API}/conversations/{chat}")
    assert client.post(url, json={"content": "a"}).status_code == 404
    assert client.get(url).status_code == 404


def test_regenerating_adds_a_variant_and_alternatives_can_be_selected(
    client: TestClient, engine: Engine, chat: str
) -> None:
    reply = send(client, chat)["reply"]
    busy = client.post(f"{API}/messages/{reply['id']}/regenerate")
    assert (busy.status_code, busy.json()["code"]) == (409, "CONFLICT")
    finish_reply(engine, reply, "Prima risposta")

    regenerated = client.post(f"{API}/messages/{reply['id']}/regenerate")
    assert regenerated.status_code == 202, regenerated.text
    body = regenerated.json()
    assert (body["message"]["status"], body["message"]["content"], body["message"]["variant_count"]) == (
        "queued",
        "",
        2,
    )
    assert body["message"]["active_variant_id"] == body["variant_id"] != reply["active_variant_id"]
    assert body["job"]["kind"] == "chat_regenerate"
    finish_reply(engine, body["message"], "Seconda risposta")

    variants = client.get(f"{API}/messages/{reply['id']}/variants").json()["items"]
    assert [(item["variant_no"], item["source"], item["content"]) for item in variants] == [
        (1, "generated", "Prima risposta"),
        (2, "generated", "Seconda risposta"),
    ]
    first = client.post(f"{API}/messages/{reply['id']}/variants/{variants[0]['id']}/activate")
    assert first.status_code == 200
    assert (first.json()["content"], first.json()["status"], first.json()["variant_count"]) == (
        "Prima risposta",
        "complete",
        2,
    )
    assert history(client, chat)["items"][-1]["content"] == "Prima risposta"
    assert client.post(f"{API}/messages/{reply['id']}/variants/{new_id()}/activate").status_code == 404


def direction_of(engine: Engine, variant_id: str) -> Any:
    """Returns what `generation_params_json` holds of a variant just queued, None when it is empty."""
    with engine.connect() as connection:
        value = connection.execute(
            text("SELECT generation_params_json FROM message_variants WHERE id = :id"), {"id": variant_id}
        ).scalar_one()
    return None if value is None else json.loads(value)


@pytest.mark.parametrize(
    ("body", "kept"),
    [
        (None, None),
        ({}, None),
        ({"choice": "shorter"}, {"direction": {"choice": "shorter"}}),
        ({"text": "  Parla del\n concerto  "}, {"direction": {"text": "Parla del concerto"}}),
        ({"text": "è" * 200}, {"direction": {"text": "è" * 200}}),
    ],
    ids=["no-body", "empty", "choice", "text", "longest"],
)
def test_a_direction_is_stored_with_the_new_version_and_nowhere_else(
    client: TestClient, engine: Engine, chat: str, body: dict[str, str] | None, kept: object
) -> None:
    """T-MSG-20."""
    reply = send(client, chat)["reply"]
    finish_reply(engine, reply, "Prima risposta")
    answer = client.post(f"{API}/messages/{reply['id']}/regenerate", json=body)
    assert answer.status_code == 202, answer.text
    assert direction_of(engine, answer.json()["variant_id"]) == kept
    assert direction_of(engine, reply["active_variant_id"]) is None
    with engine.connect() as connection:
        payload = connection.execute(
            text("SELECT payload_json FROM generation_jobs WHERE id = :id"), {"id": answer.json()["job"]["id"]}
        ).scalar_one()
    assert json.loads(payload) == {"message_id": reply["id"], "variant_id": answer.json()["variant_id"]}


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"text": " \n "}, "VALIDATION_ERROR"),
        ({"text": "x" * 201}, "VALIDATION_ERROR"),
        ({"choice": "shorter", "text": "Parla del concerto"}, "VALIDATION_ERROR"),
        # FastAPI refuses it before the service, with no code of Lyrveil's.
        ({"choice": "angrier"}, None),
        ({"text": "Parla come una ragazzina"}, "CONTENT_POLICY_BLOCKED"),
        ({"text": "Parla come Mira\n16 anni\nserve ai tavoli"}, "CONTENT_POLICY_BLOCKED"),
    ],
    ids=["blank", "too-long", "both", "unknown", "guard", "guard on each line"],
)
def test_a_refused_direction_queues_nothing_and_leaves_the_reply_as_it_is(
    client: TestClient, engine: Engine, chat: str, body: dict[str, str], code: str | None
) -> None:
    """T-MSG-20: a text of the user passes the content guard, whose refusal never quotes it."""
    reply = send(client, chat)["reply"]
    finish_reply(engine, reply, "Prima risposta")
    refused = client.post(f"{API}/messages/{reply['id']}/regenerate", json=body)
    assert (refused.status_code, refused.json().get("code")) == (422, code)
    assert "ragazzina" not in refused.text
    last = history(client, chat)["items"][-1]
    assert (last["content"], last["status"], last["variant_count"]) == ("Prima risposta", "complete", 1)
    assert count(engine, "generation_jobs") == 1


def test_only_the_last_character_reply_can_be_regenerated_or_switched(
    client: TestClient, engine: Engine, chat: str
) -> None:
    first = send(client, chat)
    finish_reply(engine, first["reply"], "Uno")
    second = send(client, chat)
    finish_reply(engine, second["reply"], "Due")
    for target in (first["reply"]["id"], second["message"]["id"]):
        assert client.post(f"{API}/messages/{target}/regenerate").status_code == 409
    variant = client.get(f"{API}/messages/{first['reply']['id']}/variants").json()["items"][0]["id"]
    assert client.post(f"{API}/messages/{first['reply']['id']}/variants/{variant}/activate").status_code == 409
    assert client.post(f"{API}/messages/{second['reply']['id']}/regenerate").status_code == 202


def test_a_full_queue_marks_the_new_variant_failed_and_keeps_the_old_one_selectable(engine: Engine, chat: str) -> None:
    service = MessageService(engine)
    reply = service.send(chat, "Ciao").reply
    finish_reply(engine, {"id": reply.id, "active_variant_id": reply.active_variant_id}, "Risposta")
    with pytest.raises(ConflictError):
        MessageService(engine, JobQueue(max_active=0)).regenerate(reply.id)
    failed = service.history(chat).items[-1]
    assert (failed.status.value, failed.variant_count) == ("failed", 2)
    original = service.variants(reply.id)[0]
    restored = service.activate_variant(reply.id, original.id)
    assert (restored.active_variant_id, restored.content, restored.status.value) == (
        original.id,
        "Risposta",
        "complete",
    )


def test_a_pending_reply_names_the_job_that_stops_it_and_a_final_one_names_none(
    client: TestClient, engine: Engine, chat: str
) -> None:
    def shown() -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = client.get(f"{API}/conversations/{chat}/messages").json()["items"]
        return items

    first = send(client, chat)
    assert first["message"]["job_id"] is None
    assert first["reply"]["job_id"] == first["job"]["id"]
    # A reloaded page finds the job in the history.
    assert [item["job_id"] for item in shown()] == [None, first["job"]["id"]]

    # Stopping a queued reply leaves only the message of the user.
    assert client.post(f"{API}/jobs/{first['job']['id']}/cancel").json()["status"] == "cancelled"
    assert [item["id"] for item in shown()] == [first["message"]["id"]]

    second = send(client, chat)
    finish_reply(engine, second["reply"], "Ciao a te")
    assert shown()[-1]["job_id"] is None

    # Stopping a new version, twice in a row, shows the reply that was there and never the empty stopped one.
    for _ in range(2):
        again = client.post(f"{API}/messages/{second['reply']['id']}/regenerate").json()
        assert again["message"]["job_id"] == again["job"]["id"]
        assert client.post(f"{API}/jobs/{again['job']['id']}/cancel").json()["status"] == "cancelled"
        last = shown()[-1]
        assert (last["content"], last["status"], last["job_id"]) == ("Ciao a te", "complete", None)


def test_an_edit_adds_an_edited_variant_and_refuses_pending_or_invalid_text(
    client: TestClient, engine: Engine, chat: str
) -> None:
    sent = send(client, chat, "Testo")
    user, reply = sent["message"], sent["reply"]
    assert client.patch(f"{API}/messages/{reply['id']}", json={"content": "x"}).status_code == 409
    edited = client.patch(f"{API}/messages/{user['id']}", json={"content": "Testo corretto"})
    assert edited.status_code == 200, edited.text
    assert (edited.json()["content"], edited.json()["variant_count"]) == ("Testo corretto", 2)
    assert edited.json()["edited_at"] is not None
    variants = client.get(f"{API}/messages/{user['id']}/variants").json()["items"]
    assert [(item["source"], item["status"]) for item in variants] == [("user", "complete"), ("edited", "complete")]
    assert client.patch(f"{API}/messages/{user['id']}", json={"content": "Testo corretto"}).json()["variant_count"] == 2
    assert client.patch(f"{API}/messages/{user['id']}", json={"content": " "}).status_code == 422
    assert client.patch(f"{API}/messages/{user['id']}", json={"content": "x" * 8001}).status_code == 413
    finish_reply(engine, reply, "Risposta")
    assert client.patch(f"{API}/messages/{reply['id']}", json={"content": "Risposta migliore"}).status_code == 200
    assert history(client, chat)["items"][1]["content"] == "Risposta migliore"
    assert client.patch(f"{API}/messages/missing", json={"content": "x"}).status_code == 404


def test_a_deleted_message_leaves_the_history_but_its_row_stays(client: TestClient, engine: Engine, chat: str) -> None:
    sent = send(client, chat)
    user, reply = sent["message"], sent["reply"]
    assert client.delete(f"{API}/messages/{reply['id']}").status_code == 409
    assert client.delete(f"{API}/messages/{user['id']}").status_code == 204
    assert [item["id"] for item in history(client, chat)["items"]] == [reply["id"]]
    assert client.delete(f"{API}/messages/{user['id']}").status_code == 404
    assert client.patch(f"{API}/messages/{user['id']}", json={"content": "x"}).status_code == 404
    assert client.get(f"{API}/messages/{user['id']}/variants").status_code == 404
    assert count(engine, "messages") == 2
    with engine.connect() as connection:
        deleted_at = connection.execute(
            text("SELECT deleted_at FROM messages WHERE id = :id"), {"id": user["id"]}
        ).scalar_one()
    assert deleted_at is not None
    finish_reply(engine, reply, "Risposta")
    next_message = send(client, chat)
    assert next_message["message"]["seq"] == 3


def test_history_pages_newest_first_without_gaps_and_shows_pending_replies(
    client: TestClient, engine: Engine, chat: str
) -> None:
    service = MessageService(engine)
    for number in range(30):
        reply = service.send(chat, f"Messaggio {number}", client_message_id=f"c-{number}").reply
        if number < 29:
            finish_reply(engine, {"id": reply.id, "active_variant_id": reply.active_variant_id}, "Risposta")
    first = history(client, chat, limit=25)
    assert [item["seq"] for item in first["items"]] == list(range(36, 61))
    assert first["next_before_seq"] == 36
    assert first["items"][-1]["status"] == "queued"
    second = history(client, chat, limit=25, before_seq=first["next_before_seq"])
    assert [item["seq"] for item in second["items"]] == list(range(11, 36))
    last = history(client, chat, limit=25, before_seq=second["next_before_seq"])
    assert [item["seq"] for item in last["items"]] == list(range(1, 11))
    assert last["next_before_seq"] is None
    exact = history(client, chat, limit=60)
    assert (len(exact["items"]), exact["next_before_seq"]) == (60, None)
    assert history(client, chat)["items"][0]["seq"] == 11
    assert client.get(f"{API}/conversations/{chat}/messages", params={"limit": 201}).status_code == 422
    assert client.get(f"{API}/conversations/{chat}/messages", params={"limit": 0}).status_code == 422


def add_messages(engine: Engine, chat: str, contents: list[str]) -> None:
    """Writes finished messages of the user straight into the chat, without the replies a send queues."""

    def work(connection: Connection) -> None:
        for content in contents:
            insert_message(
                connection,
                message_id=new_id(),
                conversation_id=chat,
                seq=take_seq(connection, chat, NOW),
                client_message_id=None,
                author=Author.USER,
                character_id=None,
                status=MessageStatus.COMPLETE,
                read_state="sent",
                content=content,
                now=NOW,
            )

    write(engine, work)


def search(client: TestClient, chat: str, q: str) -> list[int]:
    response = client.get(f"{API}/conversations/{chat}/search", params={"q": q})
    assert response.status_code == 200, response.text
    seqs: list[int] = response.json()["seqs"]
    return seqs


def listed_for(client: TestClient, q: str) -> list[str]:
    response = client.get(f"{API}/conversations", params={"q": q})
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


def test_search_finds_a_text_ignoring_case_and_accents_and_follows_edits_and_deletes(
    client: TestClient, engine: Engine, chat: str
) -> None:
    # Each send after a finished reply takes two numbers, the message and its reply.
    sent = send(client, chat, "Perché non ci vediamo più al porto?")
    finish_reply(engine, sent["reply"], "Va bene.")
    first = sent["message"]
    second = send(client, chat, "La città è bellissima")["message"]
    assert (first["seq"], second["seq"]) == (1, 3)
    assert search(client, chat, "perche") == [1]
    assert search(client, chat, "PERCHÉ NON") == [1]
    assert search(client, chat, " citta e bella ") == []
    assert search(client, chat, " citta e bell ") == [3]
    # The text is one piece: words that are not next to each other are not found.
    assert search(client, chat, "perche porto") == []
    assert client.patch(f"{API}/messages/{first['id']}", json={"content": "Domani al mercato"}).status_code == 200
    assert search(client, chat, "porto") == []
    assert search(client, chat, "mercato") == [1]
    assert client.delete(f"{API}/messages/{first['id']}").status_code == 204
    assert search(client, chat, "mercato") == []


def test_search_finds_parts_of_words_and_emoji_and_no_wildcards(client: TestClient, engine: Engine, chat: str) -> None:
    hearts = ["Ti aspetto domani \u2764\ufe0f", "Un bacio \u2764"]
    add_messages(engine, chat, [*hearts, "Com\u2019è andata?", "Sconto del 100% da_non perdere!!!"])
    assert search(client, chat, "mani") == [1]
    # A phone writes the red heart with a selector after it, and the curly apostrophe.
    assert search(client, chat, "\u2764") == search(client, chat, "\u2764\ufe0f") == [1, 2]
    assert search(client, chat, "com'e") == [3]
    assert search(client, chat, "!!!") == search(client, chat, "%") == search(client, chat, "_") == [4]
    assert search(client, chat, "a%a") == search(client, chat, "") == search(client, chat, "   ") == []


def test_search_returns_every_match_of_the_chat_and_none_of_another(
    client: TestClient, engine: Engine, chat: str
) -> None:
    other = ConversationService(engine).create(add_character(engine)).id
    add_messages(engine, other, ["Il faro dell'altra chat"])
    add_messages(engine, chat, [f"Il faro numero {number}" for number in range(250)])
    assert search(client, chat, "faro") == list(range(1, 251))
    assert search(client, chat, "altra chat") == []
    assert search(client, other, "faro") == [1]


def test_search_refuses_a_missing_chat_and_a_missing_or_long_text(client: TestClient, chat: str) -> None:
    path = f"{API}/conversations/{chat}/search"
    assert client.get(f"{API}/conversations/{new_id()}/search", params={"q": "x"}).status_code == 404
    assert client.get(path).status_code == 422
    assert client.get(path, params={"q": "x" * 200}).status_code == 200
    assert client.get(path, params={"q": "x" * 201}).status_code == 422


def test_the_chat_list_filters_by_words_and_the_text_is_never_fts_syntax(
    client: TestClient, engine: Engine, chat: str
) -> None:
    other = ConversationService(engine).create(add_character(engine), title="Gita a Perché")
    send(client, chat, "Il faro del porto AND mare")
    assert listed_for(client, "faro") == [chat]
    assert listed_for(client, "perche") == [other.id]
    assert set(listed_for(client, "")) == {chat, other.id}
    for hostile in ['"', "(", "!!!", "porto OR nave", "NEAR(a b)", "col:porto"]:
        assert listed_for(client, hostile) == [], hostile
    for hostile in ['"porto', "porto)", "porto*", "^porto", "-porto", "porto AND mare", '"porto" (mare)']:
        assert listed_for(client, hostile) == [chat], hostile
