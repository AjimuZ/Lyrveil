"""T-SCH-08, the API side: the proactive settings of a chat and the global switch and daily maximum are read and changed
through the routes, and SchedulerService follows them.

The first test is the path of AC-17: from both switches off, through the two PATCH calls the screens send, to one queued
job. The others check the documented defaults, what a refused change leaves, and which waiting events a switch-off
forgets.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_proactive_evaluation import NOW, FakeClock, add_chat, events, jobs, service
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.main import create_app
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.scheduling import store
from lyrveil.scheduling.rules import EventKind, MissedPolicy
from lyrveil.scheduling.service import Evaluation
from lyrveil.settings import Settings

API = "/api/v1"
DEFAULTS = {
    "enabled": False,
    "min_interval_minutes": 360,
    "max_per_day": 2,
    "max_unanswered": 2,
    "windows": [{"from": "08:30", "to": "22:30"}],
    "inactivity_hours": 24,
    "kinds": ["scheduled_message", "inactivity_check", "follow_up", "contextual_initiative"],
    "missed_policy": "skip",
}
# 00:00 and 09:00 in Rome on the day after NOW: outside the default window, then inside it.
NIGHT = datetime(2026, 11, 9, 23, 0, tzinfo=UTC)
MORNING = datetime(2026, 11, 10, 8, 0, tzinfo=UTC)


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


def change_chat(client: TestClient, chat: str, **changes: object) -> dict[str, object]:
    response = client.patch(f"{API}/conversations/{chat}/proactive", json=changes)
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def change_global(client: TestClient, changes: dict[str, object]) -> dict[str, object]:
    response = client.patch(f"{API}/settings", json=changes)
    assert response.status_code == 200, response.text
    body: dict[str, object] = response.json()
    return body


def stored(engine: Engine, chat: str) -> str | None:
    return read(engine, lambda connection: store.stored_settings(connection, chat))


def add_event(engine: Engine, chat: str, kind: EventKind, *, created_by: str = "scheduler") -> None:
    """Inserts a pending event of the chat that is due a month after NOW, so no pass of these tests takes it."""

    def work(connection: Connection) -> None:
        character = connection.execute(
            text("SELECT character_id FROM conversations WHERE id = :id"), {"id": chat}
        ).scalar_one()
        store.insert_event(
            connection,
            conversation_id=chat,
            character_id=character,
            kind=kind,
            due_at=to_utc_text(NOW + timedelta(days=30)),
            note=None,
            missed_policy=MissedPolicy.SKIP,
            created_by=created_by,
            now=to_utc_text(NOW),
        )

    write(engine, work)


def states(engine: Engine) -> list[tuple[str, str]]:
    return sorted((kind, status) for kind, status, _ in events(engine))


def test_both_switches_turned_on_through_the_routes_let_the_scheduler_queue_a_message(
    client: TestClient, engine: Engine, clock: FakeClock
) -> None:
    """AC-17: the chat has been silent for three days, and only the user's two switches decide."""
    chat = add_chat(engine, proactive_json=None)
    scheduler = service(engine, clock)
    assert scheduler.evaluate() == Evaluation(), "a new installation: both switches are off"

    assert change_global(client, {"proactive.enabled": True})["proactive.enabled"] is True
    assert scheduler.evaluate() == Evaluation(), "the switch of the chat is still off"

    change_global(client, {"proactive.enabled": False})
    assert change_chat(client, chat, enabled=True)["enabled"] is True
    assert scheduler.evaluate() == Evaluation(), "the global switch is off again"

    change_global(client, {"proactive.enabled": True})
    assert scheduler.evaluate() == Evaluation(events_created=1, jobs_queued=1)
    assert states(engine) == [("inactivity_check", "running")]
    assert jobs(engine) == [("proactive_message", "queued", "decide", "llm")]


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"inactivity_hours": 96}, Evaluation()),
        ({"kinds": ["follow_up"]}, Evaluation()),
        ({"windows": [{"from": "14:00", "to": "18:00"}]}, Evaluation(events_created=1)),
        ({"windows": [{"from": "14:00", "to": "18:00"}, {"from": "10:00", "to": "12:00"}]}, Evaluation(1, 1)),
    ],
)
def test_the_scheduler_follows_the_rules_changed_through_the_route(
    client: TestClient, engine: Engine, clock: FakeClock, changes: dict[str, object], expected: Evaluation
) -> None:
    chat = add_chat(engine, proactive_json=None)
    change_global(client, {"proactive.enabled": True})
    change_chat(client, chat, enabled=True, **changes)

    assert service(engine, clock).evaluate() == expected


def test_the_daily_maximum_changed_through_the_route_holds_for_all_chats(
    client: TestClient, engine: Engine, clock: FakeClock
) -> None:
    for _ in range(2):
        change_chat(client, add_chat(engine, proactive_json=None), enabled=True)
    answer = change_global(client, {"proactive.enabled": True, "proactive.max_per_day_global": 1})
    assert (answer["proactive.enabled"], answer["proactive.max_per_day_global"]) == (True, 1)

    assert service(engine, clock).evaluate() == Evaluation(events_created=2, jobs_queued=1)
    assert states(engine) == [("inactivity_check", "pending"), ("inactivity_check", "running")]


@pytest.mark.parametrize(
    "value", [None, "{}", '"garbage"', '{"enabled": true, "max_per_day": 99}', '{"enabled": true, "kinds": []}']
)
def test_a_chat_with_no_valid_settings_reads_as_the_documented_defaults(
    client: TestClient, engine: Engine, value: str | None
) -> None:
    chat = add_chat(engine, proactive_json=value)

    assert client.get(f"{API}/conversations/{chat}/proactive").json() == DEFAULTS
    # The first change writes a whole, valid document, so nothing damaged stays behind it.
    assert change_chat(client, chat, max_per_day=3) == {**DEFAULTS, "max_per_day": 3}
    assert json.loads(stored(engine, chat) or "") == {**DEFAULTS, "max_per_day": 3}


def test_a_patch_changes_only_the_fields_it_names(client: TestClient, engine: Engine) -> None:
    chat = add_chat(engine, proactive_json=None)
    assert change_chat(client, chat) == DEFAULTS
    assert stored(engine, chat) is None, "an empty change writes nothing"

    change_chat(client, chat, enabled=True, min_interval_minutes=60)
    windows = [{"from": "20:00", "to": "02:00"}, {"from": "08:00", "to": "09:30"}]
    # The kinds are stored once each, in the documented order, whatever the order sent.
    last = change_chat(client, chat, windows=windows, kinds=["follow_up", "inactivity_check", "follow_up"])

    assert last == {
        **DEFAULTS,
        "enabled": True,
        "min_interval_minutes": 60,
        "windows": windows,
        "kinds": ["inactivity_check", "follow_up"],
    }
    assert client.get(f"{API}/conversations/{chat}/proactive").json() == last


@pytest.mark.parametrize(
    "changes",
    [
        {"unknown": 1},
        {"enabled": None},
        {"min_interval_minutes": 59},
        {"min_interval_minutes": 10081},
        {"max_per_day": 0},
        {"max_per_day": 7},
        {"max_unanswered": 0},
        {"max_unanswered": 6},
        {"inactivity_hours": 0},
        {"inactivity_hours": 721},
        {"kinds": []},
        {"kinds": ["birthday"]},
        {"missed_policy": "always"},
        {"windows": []},
        {"windows": [{"from": "08:00", "to": "09:00"}] * 5},
        {"windows": [{"from": "24:00", "to": "09:00"}]},
        {"windows": [{"from": "8:00", "to": "09:00"}]},
        {"windows": [{"from": "08:00"}]},
    ],
)
def test_a_value_out_of_range_is_refused_and_nothing_changes(
    client: TestClient, engine: Engine, changes: dict[str, object]
) -> None:
    chat = add_chat(engine, proactive_json=None)
    change_chat(client, chat, max_per_day=4)

    refused = client.patch(f"{API}/conversations/{chat}/proactive", json={"enabled": True, **changes})

    assert refused.status_code == 422
    assert client.get(f"{API}/conversations/{chat}/proactive").json() == {**DEFAULTS, "max_per_day": 4}


def test_a_window_with_equal_times_is_refused_with_its_reason(client: TestClient, engine: Engine) -> None:
    chat = add_chat(engine, proactive_json=None)

    refused = client.patch(
        f"{API}/conversations/{chat}/proactive", json={"windows": [{"from": "09:00", "to": "09:00"}]}
    )

    assert (refused.status_code, refused.json()["code"]) == (422, "VALIDATION_ERROR")
    assert refused.json()["detail"] == "Una fascia oraria deve avere due orari diversi."
    assert stored(engine, chat) is None


def test_an_unknown_chat_has_no_proactive_settings(client: TestClient) -> None:
    path = f"{API}/conversations/{new_id()}/proactive"

    assert (client.get(path).status_code, client.get(path).json()["code"]) == (404, "NOT_FOUND")
    assert client.patch(path, json={"enabled": True}).status_code == 404


def test_the_row_of_a_chat_says_whether_its_switch_is_on(client: TestClient, engine: Engine) -> None:
    chat = add_chat(engine, proactive_json=None)

    def shown() -> list[bool]:
        [row] = client.get(f"{API}/conversations").json()["items"]
        return [row["proactive_enabled"], client.get(f"{API}/conversations/{chat}").json()["proactive_enabled"]]

    assert shown() == [False, False]
    change_chat(client, chat, enabled=True)
    assert shown() == [True, True]
    change_chat(client, chat, enabled=False)
    assert shown() == [False, False]


@pytest.mark.parametrize("value", [0, 25, True, "3", 2.5])
def test_a_daily_maximum_out_of_range_is_refused(client: TestClient, value: object) -> None:
    refused = client.patch(f"{API}/settings", json={"proactive.enabled": True, "proactive.max_per_day_global": value})

    assert refused.status_code == 422
    settings = client.get(f"{API}/settings").json()
    assert (settings["proactive.enabled"], settings["proactive.max_per_day_global"]) == (False, 6)


@pytest.mark.parametrize("switch", ["chat", "global"])
def test_a_switch_off_forgets_the_waiting_events_and_a_switch_on_looks_at_the_silence_again(
    client: TestClient, engine: Engine, clock: FakeClock, switch: str
) -> None:
    chat = add_chat(engine, proactive_json=None)

    def turn(on: bool) -> None:
        if switch == "chat":
            change_chat(client, chat, enabled=on)
        else:
            change_global(client, {"proactive.enabled": on})

    change_global(client, {"proactive.enabled": True})
    change_chat(client, chat, enabled=True)
    add_event(engine, chat, EventKind.SCHEDULED_MESSAGE, created_by="user")
    clock.now = NIGHT
    assert service(engine, clock).evaluate() == Evaluation(events_created=1)
    assert states(engine) == [("inactivity_check", "pending"), ("scheduled_message", "pending")]

    turn(False)
    assert states(engine) == [("scheduled_message", "pending")], "what the user scheduled is not the scheduler's"

    turn(True)
    clock.now = MORNING
    assert service(engine, clock).evaluate() == Evaluation(events_created=1, jobs_queued=1)


def test_a_switch_off_leaves_the_message_being_written_and_the_other_chats(
    client: TestClient, engine: Engine, clock: FakeClock
) -> None:
    chat, other = add_chat(engine, proactive_json=None), add_chat(engine, proactive_json=None)
    change_global(client, {"proactive.enabled": True})
    change_chat(client, chat, enabled=True)
    assert service(engine, clock).evaluate() == Evaluation(events_created=1, jobs_queued=1)
    add_event(engine, chat, EventKind.FOLLOW_UP)
    add_event(engine, other, EventKind.CONTEXTUAL_INITIATIVE)

    change_chat(client, chat, enabled=False)

    assert states(engine) == [("contextual_initiative", "pending"), ("inactivity_check", "running")]


def test_a_reason_taken_out_forgets_its_waiting_events_only(client: TestClient, engine: Engine) -> None:
    chat = add_chat(engine, proactive_json=None)
    change_chat(client, chat, enabled=True)
    add_event(engine, chat, EventKind.INACTIVITY_CHECK)
    add_event(engine, chat, EventKind.FOLLOW_UP)

    change_chat(client, chat, max_per_day=3)
    assert states(engine) == [("follow_up", "pending"), ("inactivity_check", "pending")]

    change_chat(client, chat, kinds=["scheduled_message", "inactivity_check"])
    assert states(engine) == [("inactivity_check", "pending")]


def test_a_longer_silence_forgets_the_event_of_the_shorter_one_and_waits_for_the_new_length(
    client: TestClient, engine: Engine, clock: FakeClock
) -> None:
    """The chat has been silent for three days; the event waits for quiet hours to end when the limit changes."""
    chat = add_chat(engine, proactive_json=None)
    change_global(client, {"proactive.enabled": True})
    change_chat(client, chat, enabled=True)
    clock.now = NIGHT
    assert service(engine, clock).evaluate() == Evaluation(events_created=1)

    change_chat(client, chat, inactivity_hours=12)
    assert states(engine) == [("inactivity_check", "pending")], "a shorter silence is over too"
    change_chat(client, chat, inactivity_hours=168)
    assert states(engine) == []

    clock.now = MORNING
    assert service(engine, clock).evaluate() == Evaluation()
    clock.now = NOW + timedelta(days=4)  # a week after the last message
    assert service(engine, clock).evaluate() == Evaluation(events_created=1, jobs_queued=1)
