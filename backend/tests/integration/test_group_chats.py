"""A group as a chat of the list (T-GRP-09; ADR 0090) on a real database: how it starts, who is in it, who wrote last
and who writes now, and what nobody does in it without being asked. Then up to six characters, and who answers in the
group by the choice of the user (T-GRP-13; ADR 0120), and the route that makes one of them write (T-GRP-15)."""

from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from integration.chats import SECOND, Group, add_second_member
from integration.test_conversations import add_character, listed
from integration.test_image_job import Harness, conversation_of
from integration.test_image_modes import Proposals, set_flag
from integration.test_proactive_settings import API, DEFAULTS, change_global
from lyrveil.domain.messages import MessageStatus
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.settings import Settings

NOW = "2026-11-07T10:00:00.000Z"
SIX = ("Alba", "Bruno", "Carla", "Dora", "Elio", "Fulvia")


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def test_a_group_starts_with_its_characters_in_order(client: TestClient, engine: Engine) -> None:
    alba, bruno = add_character(engine, "Alba", last_name="Rossi"), add_character(engine, "Bruno")
    answer = client.post(f"{API}/conversations", json={"character_id": bruno, "other_character_ids": [alba]})
    assert answer.status_code == 201, answer.text
    group = answer.json()
    assert (group["title"], group["character_id"]) == ("Bruno, Alba", bruno)
    assert [member["name"] for member in group["members"]] == ["Bruno", "Alba Rossi"]
    # It is a chat of each of them, and both answer a message that names nobody.
    assert listed(client, character_id=alba) == listed(client, character_id=bruno) == [group["id"]]
    sent = client.post(f"{API}/conversations/{group['id']}/messages", json={"content": "Come va?"}).json()
    assert [reply["character_id"] for reply in (sent["reply"], *sent["others"])] == [bruno, alba]
    # A page that loads the chat again knows who wrote each message too.
    history = client.get(f"{API}/conversations/{group['id']}/messages").json()["items"]
    assert [message["character_id"] for message in history] == [None, bruno, alba]
    # The same two can also talk alone with the user, and in another group.
    assert client.post(f"{API}/conversations", json={"character_id": alba}).json()["title"] == "Alba Rossi"
    assert client.post(f"{API}/conversations", json={"character_id": alba, "title": "Noi"}).json()["title"] == "Noi"


def test_six_characters_start_a_group_where_two_answer_at_a_time(client: TestClient, engine: Engine) -> None:
    ids = [add_character(engine, name) for name in SIX]
    answer = client.post(f"{API}/conversations", json={"character_id": ids[0], "other_character_ids": ids[1:]})
    assert answer.status_code == 201, answer.text
    group = answer.json()
    assert group["title"] == ", ".join(SIX)
    assert [(member["character_id"], member["place"]) for member in group["members"]] == [
        (character_id, place) for place, character_id in enumerate(ids)
    ]
    assert (group["group_reply_mode"], group["group_cross_replies"], group["past_members"]) == ("some", True, [])

    def answered(content: str) -> list[str]:
        sent = client.post(f"{API}/conversations/{group['id']}/messages", json={"content": content}).json()
        return [reply["character_id"] for reply in (sent["reply"], *sent["others"])]

    assert answered("Come va?") == ids[:2]
    assert answered("Ragazzi, ci siete?") == ids


@pytest.mark.parametrize(
    ("others", "extra", "refusal"),
    [
        (["alba"], {}, (422, "VALIDATION_ERROR")),
        (["bruno", "carla", "elio", "fulvia", "gino", "ida"], {}, (422, "VALIDATION_ERROR")),
        (["bruno", "carla", "bruno"], {}, (422, "VALIDATION_ERROR")),
        (["bruno", "carla", "namesake"], {}, (422, "VALIDATION_ERROR")),
        (["bruno"], {"scenario_id": "any"}, (422, "VALIDATION_ERROR")),
        # The first name is what tells who speaks, whatever its accents and case and whatever follows it.
        (["namesake"], {}, (422, "VALIDATION_ERROR")),
        (["yours"], {}, (422, "VALIDATION_ERROR")),
        (["archived"], {}, (409, "CONFLICT")),
        (["nobody"], {}, (404, "NOT_FOUND")),
    ],
)
def test_a_group_that_cannot_start_leaves_no_chat(
    client: TestClient, engine: Engine, others: list[str], extra: dict[str, str], refusal: tuple[int, str]
) -> None:
    ids = {
        "alba": add_character(engine, "Alba", last_name="Rossi"),
        "bruno": add_character(engine, "Bruno"),
        "carla": add_character(engine, "Carla"),
        "namesake": add_character(engine, "ÀLBA", last_name="Bianchi"),
        "yours": add_character(engine, "Marco"),
        "archived": add_character(engine, "Dora", status="archived"),
        **{name.lower(): add_character(engine, name) for name in ("Elio", "Fulvia", "Gino", "Ida")},
    }
    write(engine, lambda connection: connection.execute(text("UPDATE user_personas SET name = 'Marco Neri'")))
    wanted = [ids.get(name, name) for name in others]
    answer = client.post(
        f"{API}/conversations", json={"character_id": ids["alba"], "other_character_ids": wanted, **extra}
    )
    assert (answer.status_code, answer.json()["code"]) == refusal
    assert listed(client) == []


def row(client: TestClient) -> dict[str, Any]:
    """Returns the one chat of the list."""
    [found] = client.get(f"{API}/conversations").json()["items"]
    chat: dict[str, Any] = found
    return chat


def test_the_list_tells_who_is_in_a_group_who_wrote_last_and_who_writes_now(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    first, second = group.send("Come va?")
    chat = row(client)
    here = {"avatar_url": None, "joined_seq": 0, "left_seq": None}
    assert chat["members"] == [
        {"character_id": group.first, "first_name": "Dario", "name": "Dario Venturi", "place": 0, **here},
        {"character_id": SECOND, "first_name": "Chiara", "name": "Chiara Riva", "place": 1, **here},
    ]
    assert (chat["last_message"]["author"], chat["last_message"]["character_id"]) == ("user", None)
    # Both wait, and Dario writes first.
    assert (chat["activity"], chat["activity_character_id"]) == ("queued", group.first)

    streaming = MessageStatus.STREAMING.value
    write(engine, lambda c: message_repository.update_message(c, first.id, status=streaming))
    chat = row(client)
    assert (chat["activity"], chat["activity_character_id"]) == ("typing", group.first)
    group.finish(first, "Tutto bene!")
    chat = row(client)
    assert (chat["last_message"]["text"], chat["last_message"]["character_id"]) == ("Tutto bene!", group.first)
    assert (chat["activity"], chat["activity_character_id"]) == ("queued", SECOND)
    group.finish(second, "Anche io.")
    chat = row(client)
    assert (chat["last_message"]["character_id"], chat["unread_count"]) == (SECOND, 2)
    assert (chat["activity"], chat["activity_character_id"]) == (None, None)
    assert client.get(f"{API}/conversations/{group.conversation_id}").json()["members"] == chat["members"]


def test_a_chat_tells_who_came_later_and_who_left(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    for reply in group.send("Come va?"):
        group.finish(reply, "Bene.")
    tessa = group.join("Tessa")
    path = f"{API}/conversations/{group.conversation_id}"

    def places(chat: dict[str, Any], key: str) -> list[tuple[str, int, int, int | None]]:
        return [(who["character_id"], who["place"], who["joined_seq"], who["left_seq"]) for who in chat[key]]

    chat = client.get(path).json()
    assert places(chat, "members") == [(group.first, 0, 0, None), (SECOND, 1, 0, None), (tessa, 2, 3, None)]
    assert chat["past_members"] == []
    write(engine, lambda c: conversation_repository.remove_member(c, group.conversation_id, SECOND))
    for chat in (client.get(path).json(), row(client)):
        assert places(chat, "members") == [(group.first, 0, 0, None), (tessa, 2, 3, None)]
        assert places(chat, "past_members") == [(SECOND, 1, 0, 3)]


def test_a_group_without_a_title_has_the_names_of_its_members(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    renamed = client.patch(f"{API}/conversations/{group.conversation_id}", json={"title": "  "}).json()
    assert renamed["title"] == "Dario, Chiara"


def test_the_user_chooses_who_answers_in_a_group(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    path = f"{API}/conversations/{group.conversation_id}"

    def chosen(chat: dict[str, Any]) -> tuple[str | None, bool | None]:
        return chat["group_reply_mode"], chat["group_cross_replies"]

    # Until the user chooses, the number of characters does.
    assert chosen(client.get(path).json()) == ("all", False)
    assert chosen(client.patch(path, json={"group_reply_mode": "some"}).json()) == ("some", False)
    assert chosen(client.patch(path, json={"group_cross_replies": True}).json()) == ("some", True)
    assert chosen(row(client)) == ("some", True)
    assert chosen(client.patch(path, json={"group_reply_mode": None, "group_cross_replies": None}).json()) == (
        "all",
        False,
    )
    for wrong in ({"group_reply_mode": "called"}, {"group_cross_replies": "forse"}):
        assert client.patch(path, json=wrong).status_code == 422

    tessa = group.join("Tessa")
    assert chosen(client.get(path).json()) == ("some", True)
    assert len(group.send("Come va?")) == 2
    everybody = client.patch(path, json={"group_reply_mode": "all", "group_cross_replies": False})
    assert chosen(everybody.json()) == ("all", False)
    for reply in group.send("Che si dice?"):
        group.finish(reply, "Niente.")
    assert {reply.character_id for reply in group.send("E domani?")} == {group.first, SECOND, tessa}


def test_the_user_makes_one_character_of_a_group_write(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    tessa = group.join("Tessa")
    path = f"{API}/conversations/{group.conversation_id}/members"
    refused = client.post(f"{path}/{tessa}/speak")
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    for reply in group.send("Come va?"):
        group.finish(reply, "Bene.")
    answer = client.post(f"{path}/{tessa}/speak")
    assert answer.status_code == 202, answer.text
    reply, job = answer.json()["reply"], answer.json()["job"]
    assert (reply["character_id"], reply["status"], reply["content"]) == (tessa, "queued", "")
    assert (job["id"], job["kind"], job["status"]) == (reply["job_id"], "chat_reply", "queued")
    assert client.post(f"{path}/{tessa}/speak").json()["reply"]["id"] == reply["id"]
    assert (row(client)["activity"], row(client)["activity_character_id"]) == ("queued", tessa)
    missing = client.post(f"{path}/nobody/speak")
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")


def test_a_chat_with_one_character_has_no_choice_of_the_groups(client: TestClient, engine: Engine) -> None:
    chat = client.post(f"{API}/conversations", json={"character_id": add_character(engine)}).json()
    assert (chat["group_reply_mode"], chat["group_cross_replies"]) == (None, None)
    path = f"{API}/conversations/{chat['id']}"
    for change in ({"group_reply_mode": "all"}, {"group_cross_replies": None}):
        refused = client.patch(path, json={"title": "Altro", **change})
        assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert client.get(path).json()["title"] == chat["title"]


def test_the_downloaded_file_says_who_wrote_each_message(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    first, second = group.send("Come va?")
    group.finish(first, "Tutto bene!")
    group.finish(second, "Anche io.")
    answer = client.get(f"{API}/conversations/{group.conversation_id}/export", params={"language": "en"})
    assert answer.headers["content-disposition"].startswith('attachment; filename="chat-dario-chiara-')
    assert "Chat with Dario Venturi and Chiara Riva." in answer.text
    authors = [line.split("**")[1] for line in answer.text.splitlines() if line.startswith("**")]
    assert authors[1:] == ["Dario Venturi", "Chiara Riva"]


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
    # Enough messages for a proposal, as in test_image_proposals.py, were it not for the second member.
    proposals.fill(chat, 12)
    write(engine, lambda connection: add_second_member(connection, chat, NOW))
    assert proposals.ask(chat) is None
