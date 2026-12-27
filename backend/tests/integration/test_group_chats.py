"""A group as a chat of the list (T-GRP-09; ADR 0090) on a real database: how it starts, who is in it, who wrote last
and who writes now, and what nobody does in it without being asked. Then up to six characters, and who answers in the
group by the choice of the user (T-GRP-13; ADR 0120), the route that makes one of them write (T-GRP-15), those that add
and remove characters (T-GRP-18), and a group that starts from a scenario (T-GRP-19)."""

import json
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
from integration.test_scenarios import make_scenario
from lyrveil.domain.messages import MessageStatus
from lyrveil.jobs.scheduler import write
from lyrveil.main import create_app
from lyrveil.media.store import MediaStore
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence import settings as settings_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.lore import LoreService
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
        (["bruno"], {"scenario_id": "unknown"}, (404, "NOT_FOUND")),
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


@pytest.mark.parametrize(("made_for", "lead"), [(None, "Dario"), ("Dario", "Dario"), ("Chiara", "Chiara")])
def test_a_scenario_starts_a_group(client: TestClient, engine: Engine, made_for: str | None, lead: str) -> None:
    """T-GRP-19: who it was made for writes the opening message, in any place of the group, else the first one."""
    ids = {name: add_character(engine, name) for name in ("Dario", "Chiara", "Tessa")}
    marco = client.post(f"{API}/personas", json={"name": "Marco Rossi"}).json()["id"]
    opening = "Ciao {{user}}, sono {{char}}."
    only = None if made_for is None else ids[made_for]
    scenario = make_scenario(client, character_id=only, opening_message=opening, persona_id=marco, language="en")
    lore = LoreService(engine)
    aldara, brume = (lore.create_world({"name": name}).id for name in ("Aldara", "Brume"))
    lore.add_link(aldara, scenario_id=scenario["id"])
    dario, *others = ids.values()
    body = {"character_id": dario, "other_character_ids": others, "scenario_id": scenario["id"], "world_ids": [brume]}
    answer = client.post(f"{API}/conversations", json=body)
    assert answer.status_code == 201, answer.text
    chat = answer.json()
    assert (chat["title"], chat["scenario_title"]) == ("Dario, Chiara, Tessa", "Sera al faro")
    assert (chat["language"], chat["persona_id"], chat["unread_count"]) == ("en", marco, 1)
    # Everybody reads the worlds of the scenario and those of the chat.
    links = lore.list_target_links(conversation_id=chat["id"])
    assert sorted(link.book_id for link, _ in links) == sorted([aldara, brume])

    messages = f"{API}/conversations/{chat['id']}/messages"
    [first] = client.get(messages).json()["items"]
    assert (first["character_id"], first["status"]) == (ids[lead], "complete")
    assert first["content"] == f"Ciao Marco Rossi, sono {lead}."
    with engine.connect() as connection:
        stored = connection.execute(text("SELECT scenario_snapshot_json FROM conversations")).scalar_one()
    # The copy keeps the text as written and says whom its placeholder means.
    assert (json.loads(stored)["opening_message"], json.loads(stored)["character_id"]) == (opening, ids[lead])

    # The user answers who has opened the story, so that one goes first, and somebody else follows.
    sent = client.post(messages, json={"content": "Arrivo tra poco."}).json()
    follower = next(character_id for name, character_id in ids.items() if name != lead)
    assert [reply["character_id"] for reply in (sent["reply"], *sent["others"])] == [ids[lead], follower]


def test_two_characters_keep_their_order_after_the_opening_of_a_scenario(client: TestClient, engine: Engine) -> None:
    """T-GRP-19: the opening message answers nobody, so it takes no turn from who wrote it."""
    dario, chiara = add_character(engine, "Dario"), add_character(engine, "Chiara")
    for lead in (dario, chiara):
        scenario = make_scenario(client, character_id=lead)["id"]
        body = {"character_id": dario, "other_character_ids": [chiara], "scenario_id": scenario}
        chat = client.post(f"{API}/conversations", json=body).json()
        sent = client.post(f"{API}/conversations/{chat['id']}/messages", json={"content": "Arrivo tra poco."}).json()
        assert [reply["character_id"] for reply in (sent["reply"], *sent["others"])] == [dario, chiara]


def test_a_scenario_that_does_not_fit_the_group_starts_no_chat(client: TestClient, engine: Engine) -> None:
    dario, chiara, marco = (add_character(engine, name) for name in ("Dario", "Chiara", "Marco"))
    namesake = client.post(f"{API}/personas", json={"name": "Marco Rossi"}).json()["id"]
    for_marco, with_a_namesake = make_scenario(client, character_id=marco), make_scenario(client, persona_id=namesake)
    archived = make_scenario(client)
    client.post(f"{API}/scenarios/{archived['id']}/archive")
    for other, scenario, refusal in (
        (chiara, for_marco, (409, "CONFLICT")),
        (chiara, archived, (409, "CONFLICT")),
        # The user of that story is called like one of the characters.
        (marco, with_a_namesake, (422, "VALIDATION_ERROR")),
    ):
        body = {"character_id": dario, "other_character_ids": [other], "scenario_id": scenario["id"]}
        answer = client.post(f"{API}/conversations", json=body)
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


def members_path(group: Group) -> str:
    return f"{API}/conversations/{group.conversation_id}/members"


def names(chat: dict[str, Any], key: str = "members") -> list[tuple[str, int, int | None]]:
    """Returns the first name of each character with the numbers between which it was there."""
    return [(who["first_name"], who["joined_seq"], who["left_seq"]) for who in chat[key]]


def answered(group: Group, content: str) -> None:
    """Sends a message of the user and ends every reply to it."""
    for reply in group.send(content):
        group.finish(reply, "Bene.")


def test_characters_are_added_and_removed(client: TestClient, engine: Engine) -> None:
    """T-GRP-18: each stays where it came and where it left, and the title made of names follows who is there."""
    group = Group(engine)
    path, tessa = members_path(group), add_character(engine, "Tessa")
    client.patch(f"{API}/conversations/{group.conversation_id}", json={"title": None})
    answered(group, "Come va?")

    added = client.post(path, json={"character_id": tessa})
    assert added.status_code == 201, added.text
    chat = added.json()
    assert (chat["title"], chat["group_reply_mode"], chat["group_cross_replies"]) == (
        "Dario, Chiara, Tessa",
        "some",
        True,
    )
    assert names(chat) == [("Dario", 0, None), ("Chiara", 0, None), ("Tessa", 3, None)]
    # She is called like the others from now on, and her chat is listed with her.
    [hers] = group.send("Tessa, ci sei?")
    assert hers.character_id == tessa
    group.finish(hers, "Eccomi.")
    assert listed(client, character_id=tessa) == [group.conversation_id]

    removed = client.delete(f"{path}/{SECOND}")
    assert removed.status_code == 200, removed.text
    chat = removed.json()
    assert (chat["title"], chat["group_reply_mode"]) == ("Dario, Tessa", "all")
    assert (names(chat), names(chat, "past_members")) == ([("Dario", 0, None), ("Tessa", 3, None)], [("Chiara", 0, 5)])
    assert listed(client, character_id=SECOND) == []
    assert listed(client, character_id=SECOND, include_past="true") == [group.conversation_id]
    # Nobody has that name any more, so everybody who is there answers.
    assert [reply.character_id for reply in group.send("Chiara, e tu?")] == [group.first, tessa]
    assert client.get(f"{API}/conversations/{group.conversation_id}").json()["members"] == chat["members"]


def test_a_title_of_the_user_stays_when_the_group_changes(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    client.patch(f"{API}/conversations/{group.conversation_id}", json={"title": "Il giro del lago"})
    tessa = add_character(engine, "Tessa")
    assert client.post(members_path(group), json={"character_id": tessa}).json()["title"] == "Il giro del lago"
    assert client.delete(f"{members_path(group)}/{SECOND}").json()["title"] == "Il giro del lago"


def test_a_removal_is_undone_until_somebody_writes(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    path, tessa = members_path(group), group.join("Tessa")
    answered(group, "Come va?")
    before = client.get(f"{API}/conversations/{group.conversation_id}").json()["members"]

    assert client.delete(f"{path}/{tessa}").status_code == 200
    back = client.post(path, json={"character_id": tessa})
    assert (back.status_code, back.json()["members"], back.json()["past_members"]) == (201, before, [])

    assert client.delete(f"{path}/{tessa}").status_code == 200
    answered(group, "Siamo rimasti in due.")
    refused = client.post(path, json={"character_id": tessa})
    assert (refused.status_code, refused.json()["code"]) == (409, "CONFLICT")
    assert refused.json()["detail"].startswith("Ha già fatto parte di questo gruppo")
    assert names(row(client), "past_members") == [("Tessa", 0, 3)]


def test_a_character_that_cannot_come_or_go_changes_nothing(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    path, tessa = members_path(group), group.join("Tessa")
    answered(group, "Come va?")
    client.delete(f"{path}/{tessa}")
    write(engine, lambda connection: connection.execute(text("UPDATE user_personas SET name = 'Marco Neri'")))
    ids = {
        "first": group.first,
        "second": SECOND,
        "namesake": add_character(engine, "CHIARA", last_name="Bianchi"),
        # Her messages are still in the transcript under that name.
        "gone": add_character(engine, "Tessa", last_name="Altra"),
        "yours": add_character(engine, "Marco"),
        "archived": add_character(engine, "Dora", status="archived"),
    }
    before = row(client)
    for who, status in (
        ("second", 409),
        ("namesake", 422),
        ("gone", 422),
        ("yours", 422),
        ("archived", 409),
        ("nobody", 404),
    ):
        answer = client.post(path, json={"character_id": ids.get(who, who)})
        assert answer.status_code == status, who
    # The first one stays, and so do the last two.
    for who, status in (("first", 409), ("second", 409), ("gone", 404), ("nobody", 404)):
        assert client.delete(f"{path}/{ids.get(who, who)}").status_code == status, who
    assert client.post(path, json={}).status_code == 422
    assert client.post(f"{API}/conversations/nobody/members", json={"character_id": SECOND}).status_code == 404
    assert row(client) == before


def test_a_full_group_an_archived_one_and_a_private_chat_take_nobody(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    others = [group.join(name) for name in ("Elio", "Fulvia", "Gino", "Ida")]
    nerea = add_character(engine, "Nerea")
    full = client.post(members_path(group), json={"character_id": nerea})
    assert (full.status_code, full.json()["code"]) == (422, "VALIDATION_ERROR")
    assert client.delete(f"{members_path(group)}/{others[0]}").status_code == 200
    # The place of who left is free for somebody else, although nobody takes its number.
    added = client.post(members_path(group), json={"character_id": nerea}).json()
    assert [member["place"] for member in added["members"]] == [0, 1, 3, 4, 5, 6]

    client.patch(f"{API}/conversations/{group.conversation_id}", json={"archived": True})
    assert client.delete(f"{members_path(group)}/{nerea}").status_code == 409
    alone = client.post(f"{API}/conversations", json={"character_id": nerea}).json()
    assert client.post(f"{API}/conversations/{alone['id']}/members", json={"character_id": SECOND}).status_code == 409
    assert client.delete(f"{API}/conversations/{alone['id']}/members/{nerea}").status_code == 409


def test_nobody_comes_or_goes_while_a_message_is_still_to_come(client: TestClient, engine: Engine) -> None:
    """The numbers between which a character was there are final only when no message can still take one of them."""
    group = Group(engine)
    path, tessa, nerea = members_path(group), group.join("Tessa"), add_character(engine, "Nerea")
    first, second = group.send("Come va?")

    def refused() -> bool:
        answers = (client.post(path, json={"character_id": nerea}), client.delete(f"{path}/{tessa}"))
        return [(answer.status_code, answer.json()["code"]) for answer in answers] == [(409, "CONFLICT")] * 2

    assert refused()
    group.finish(first, "Bene.")
    assert refused(), "the other one still writes"
    group.finish(second, "Anche io.")
    write(engine, lambda c: message_repository.update_message(c, first.id, status=MessageStatus.STREAMING.value))
    assert refused(), "a new version is being written"
    write(engine, lambda c: message_repository.update_message(c, first.id, status=MessageStatus.COMPLETE.value))
    assert client.post(path, json={"character_id": nerea}).status_code == 201
    assert client.delete(f"{path}/{tessa}").status_code == 200


def test_every_change_of_a_chat_is_announced_and_a_refused_one_never(settings: Settings, engine: Engine) -> None:
    """T-GRP-18: another open page reads the chat again."""
    upgrade_to_head(engine)
    app = create_app(settings, engine)
    client = TestClient(app, base_url="http://localhost:4200")
    group = Group(engine)
    path, tessa = members_path(group), add_character(engine, "Tessa")
    chat = f"{API}/conversations/{group.conversation_id}"

    assert client.patch(chat, json={"group_reply_mode": "some"}).status_code == 200
    assert client.post(path, json={"character_id": tessa}).status_code == 201
    assert client.delete(f"{path}/{tessa}").status_code == 200
    assert client.post(path, json={"character_id": SECOND}).status_code == 409
    assert client.delete(f"{path}/{group.first}").status_code == 409
    assert client.patch(chat, json={"persona_id": "altra"}).status_code == 422

    events = app.state.events.missed(0, app.state.boot_id)
    assert events is not None
    assert [(event.type, event.data) for event in events] == [
        ("conversation.updated", {"conversation_id": group.conversation_id})
    ] * 3


def test_a_group_without_a_title_has_the_names_of_its_members(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    renamed = client.patch(f"{API}/conversations/{group.conversation_id}", json={"title": "  "}).json()
    assert renamed["title"] == "Dario, Chiara"


def test_a_title_made_of_names_follows_a_character_that_changes_its_name(client: TestClient, engine: Engine) -> None:
    """T-GRP-18: in the groups that it is in and in its own chats, while the user has given no title."""
    group = Group(engine)
    tessa = group.join("Tessa")
    chat = f"{API}/conversations/{group.conversation_id}"
    assert client.patch(chat, json={"title": ""}).status_code == 200
    created = [
        client.post(f"{API}/conversations", json={"character_id": SECOND, **title}).json()["id"]
        for title in ({}, {"title": "Noi"})
    ]

    def titles() -> list[str]:
        paths = [chat, *(f"{API}/conversations/{conversation_id}" for conversation_id in created)]
        return [client.get(path).json()["title"] for path in paths]

    assert titles() == ["Dario, Chiara, Tessa", "Chiara Riva", "Noi"]
    renamed = client.put(f"{API}/characters/{SECOND}", json={"first_name": "Clara", "last_name": "Riva", "age": 34})
    assert renamed.status_code == 200, renamed.text
    assert titles() == ["Dario, Clara, Tessa", "Clara Riva", "Noi"]
    # It still follows who is there, and a character that has left is in it no more.
    assert client.delete(f"{members_path(group)}/{tessa}").json()["title"] == "Dario, Clara"
    assert client.put(f"{API}/characters/{tessa}", json={"first_name": "Teresa", "age": 34}).status_code == 200
    assert titles() == ["Dario, Clara", "Clara Riva", "Noi"]


def test_the_user_chooses_who_answers_in_a_group(client: TestClient, engine: Engine) -> None:
    group = Group(engine)
    path = f"{API}/conversations/{group.conversation_id}"

    def chosen(chat: dict[str, Any]) -> tuple[str | None, bool | None]:
        return chat["group_reply_mode"], chat["group_cross_replies"]

    def by_the_user(chat: dict[str, Any]) -> tuple[bool, bool]:
        return chat["group_reply_mode_chosen"], chat["group_cross_replies_chosen"]

    # Until the user chooses, the number of characters does.
    assert chosen(client.get(path).json()) == ("all", False)
    assert by_the_user(client.get(path).json()) == (False, False)
    # A choice that is what the rule says is a choice all the same: it stays when the group changes.
    assert by_the_user(client.patch(path, json={"group_reply_mode": "all"}).json()) == (True, False)
    assert chosen(client.patch(path, json={"group_reply_mode": "some"}).json()) == ("some", False)
    assert chosen(client.patch(path, json={"group_cross_replies": True}).json()) == ("some", True)
    assert (chosen(row(client)), by_the_user(row(client))) == (("some", True), (True, True))
    assert chosen(client.patch(path, json={"group_reply_mode": None, "group_cross_replies": None}).json()) == (
        "all",
        False,
    )
    for wrong in ({"group_reply_mode": "called"}, {"group_cross_replies": "forse"}):
        assert client.patch(path, json=wrong).status_code == 422

    assert by_the_user(client.get(path).json()) == (False, False)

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
    assert (chat["group_reply_mode_chosen"], chat["group_cross_replies_chosen"]) == (False, False)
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
