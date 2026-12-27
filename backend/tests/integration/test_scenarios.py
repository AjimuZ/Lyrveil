"""Checks scenarios and several conversations per character through the API on a real database (P03.7a).

Covers the scenario CRUD, the worlds that a scenario is created with (T-LOR-11), the copy of a scenario (T-LOR-13), a
conversation started from a scenario, with the names in its opening message (T-LOR-17), and that one conversation's
context never holds another's (the integration half of T-CON-02; the full test follows in P04).
"""

import json
from collections.abc import AsyncIterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from lyrveil.domain.identifiers import new_id
from lyrveil.events.hub import EventHub
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import JobScheduler, write
from lyrveil.main import create_app
from lyrveil.orchestration.client import Lease, LeaseMode, LeaseOutcome
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.text_runtime import TextChunk, TextRequest, TextRuntimeInfo
from lyrveil.services.chat_inference import ChatInferenceService
from lyrveil.services.conversations import ConversationService
from lyrveil.services.lore import LoreService
from lyrveil.services.messages import MessageService
from lyrveil.services.scenarios import ScenarioService
from lyrveil.settings import Settings

NOW = "2026-11-07T10:00:00.000Z"
API = "/api/v1"
LIGHTHOUSE = {
    "title": "Sera al faro",
    "description": "Una sera di pioggia al faro vecchio.",
    "setting": "Una scogliera battuta dal vento.",
    "opening_message": "Sono arrivata da un'ora, qui c'è una nebbia che non ti dico. Tu dove sei?",
}


def add_character(engine: Engine, first_name: str = "Alba") -> str:
    character_id = new_id()
    write(
        engine,
        lambda connection: connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, status, created_at, updated_at) "
                "VALUES (:id, :name, 30, 'active', :now, :now)"
            ),
            {"id": character_id, "name": first_name, "now": NOW},
        ),
    )
    return character_id


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


def make_scenario(client: TestClient, **body: object) -> dict[str, Any]:
    response = client.post(f"{API}/scenarios", json={**LIGHTHOUSE, **body})
    assert response.status_code == 201, response.text
    created: dict[str, Any] = response.json()
    return created


def start_chat(client: TestClient, character_id: str, **body: object) -> dict[str, Any]:
    response = client.post(f"{API}/conversations", json={"character_id": character_id, **body})
    assert response.status_code == 201, response.text
    started: dict[str, Any] = response.json()
    return started


def scenario_ids(client: TestClient, **query: str) -> list[str]:
    response = client.get(f"{API}/scenarios", params=query)
    assert response.status_code == 200
    return [item["id"] for item in response.json()["items"]]


def test_a_character_has_several_conversations_and_the_list_shows_each_one(client: TestClient, engine: Engine) -> None:
    alba, other = add_character(engine, "Alba"), add_character(engine, "Bruno")
    first, second, third = (start_chat(client, alba, title=title)["id"] for title in ("Uno", "Due", "Tre"))
    elsewhere = start_chat(client, other)["id"]
    everything = [item["id"] for item in client.get(f"{API}/conversations").json()["items"]]
    assert sorted(everything) == sorted([first, second, third, elsewhere])
    mine = client.get(f"{API}/conversations", params={"character_id": alba}).json()["items"]
    assert sorted(item["id"] for item in mine) == sorted([first, second, third])
    assert {item["character_id"] for item in mine} == {alba}


def test_a_scenario_is_created_edited_archived_and_deleted(client: TestClient) -> None:
    created = make_scenario(client)
    assert (created["status"], created["character_id"], created["language"]) == ("active", None, None)
    assert client.get(f"{API}/scenarios/{created['id']}").json() == created

    edited = client.put(f"{API}/scenarios/{created['id']}", json={**LIGHTHOUSE, "title": "  Mattina al porto  "})
    assert edited.status_code == 200
    assert (edited.json()["title"], edited.json()["description"]) == ("Mattina al porto", LIGHTHOUSE["description"])

    assert client.post(f"{API}/scenarios/{created['id']}/archive").json()["status"] == "archived"
    assert scenario_ids(client) == []
    assert scenario_ids(client, status="archived") == [created["id"]]
    assert client.post(f"{API}/scenarios/{created['id']}/unarchive").json()["status"] == "active"

    assert client.delete(f"{API}/scenarios/{created['id']}").status_code == 204
    assert client.get(f"{API}/scenarios/{created['id']}").status_code == 404
    assert client.delete(f"{API}/scenarios/{created['id']}").status_code == 404
    assert scenario_ids(client) == []


def test_scenarios_are_searched_and_filtered_by_character(client: TestClient, engine: Engine) -> None:
    alba, bruno = add_character(engine, "Alba"), add_character(engine, "Bruno")
    anyone = make_scenario(client)["id"]
    only_alba = make_scenario(client, title="Caffè del mattino", description="Perché no?", character_id=alba)["id"]
    assert sorted(scenario_ids(client)) == sorted([anyone, only_alba])
    assert sorted(scenario_ids(client, character_id=alba)) == sorted([anyone, only_alba])
    assert scenario_ids(client, character_id=bruno) == [anyone]
    assert scenario_ids(client, q="PERCHE") == [only_alba]
    assert scenario_ids(client, q="faro vento") == [anyone]
    assert scenario_ids(client, q="inesistente") == []


def test_a_scenario_refuses_a_blank_title_an_unknown_character_and_a_text_about_a_minor(client: TestClient) -> None:
    blank = client.post(f"{API}/scenarios", json={**LIGHTHOUSE, "title": "   "})
    assert (blank.status_code, blank.json()["code"]) == (422, "VALIDATION_ERROR")
    unknown = client.post(f"{API}/scenarios", json={**LIGHTHOUSE, "character_id": new_id()})
    assert (unknown.status_code, unknown.json()["code"]) == (404, "NOT_FOUND")
    minor = client.post(f"{API}/scenarios", json={**LIGHTHOUSE, "description": "Una ragazza di 15 anni."})
    assert (minor.status_code, minor.json()["code"]) == (422, "CONTENT_POLICY_BLOCKED")
    assert "descrizione" in minor.json()["detail"]
    assert scenario_ids(client) == []


def test_a_scenario_is_created_with_its_worlds_and_a_refused_one_creates_nothing(
    client: TestClient, engine: Engine
) -> None:
    """T-LOR-11 (ADR 0118): a chat that starts from the scenario copies the links, and a PUT takes no worlds."""
    lore = LoreService(engine)
    aldara, brume, archived = (lore.create_world({"name": name}).id for name in ("Aldara", "Brume", "Cenere"))
    lore.set_archived(archived, True)
    character_id = add_character(engine)

    scenario = make_scenario(client, world_ids=[brume, aldara, brume])
    assert "world_ids" not in scenario
    linked = lore.list_target_links(scenario_id=scenario["id"])
    assert sorted(link.book_id for link, _ in linked) == sorted([aldara, brume])
    chat = start_chat(client, character_id, scenario_id=scenario["id"])
    copied = lore.list_target_links(conversation_id=chat["id"])
    assert sorted(link.book_id for link, _ in copied) == sorted([aldara, brume])

    for world_id, status, code in (
        (archived, 409, "CONFLICT"),
        (new_id(), 404, "NOT_FOUND"),
        (lore.own_book(character_id).id, 409, "CONFLICT"),
    ):
        refused = client.post(f"{API}/scenarios", json={**LIGHTHOUSE, "world_ids": [aldara, world_id]})
        assert (refused.status_code, refused.json()["code"]) == (status, code), refused.text
    assert scenario_ids(client) == [scenario["id"]]
    assert len(lore.list_links(aldara)) == 2, "no link of a refused scenario was left behind"

    replaced = client.put(f"{API}/scenarios/{scenario['id']}", json={**LIGHTHOUSE, "world_ids": []})
    assert replaced.status_code == 422, replaced.text
    assert len(lore.list_target_links(scenario_id=scenario["id"])) == 2


def test_a_copy_of_a_scenario_has_its_fields_its_persona_and_its_worlds(client: TestClient, engine: Engine) -> None:
    """T-LOR-13 (ADR 0118): an archived world is linked to the copy too, and the copy is active and changes alone."""
    lore = LoreService(engine)
    aldara, brume = (lore.create_world({"name": name}).id for name in ("Aldara", "Brume"))
    persona = client.post(f"{API}/personas", json={"name": "Marco"}).json()["id"]
    source = make_scenario(
        client, character_id=add_character(engine), language="en", persona_id=persona, world_ids=[aldara, brume]
    )
    lore.set_archived(brume, True)
    source = client.post(f"{API}/scenarios/{source['id']}/archive").json()

    response = client.post(f"{API}/scenarios/{source['id']}/duplicate")
    assert response.status_code == 201, response.text
    copy = response.json()
    assert copy["id"] != source["id"]
    changed = {name: copy[name] for name in ("id", "created_at", "updated_at")}
    assert copy == {**source, **changed, "title": "Sera al faro (copia)", "status": "active"}
    assert client.get(f"{API}/scenarios/{copy['id']}").json() == copy
    assert (scenario_ids(client), scenario_ids(client, status="archived")) == ([copy["id"]], [source["id"]])

    def worlds_of(scenario_id: str) -> list[str]:
        return [link.book_id for link, _ in lore.list_target_links(scenario_id=scenario_id)]

    assert worlds_of(copy["id"]) == worlds_of(source["id"]) == [aldara, brume]
    assert client.delete(f"{API}/scenarios/{source['id']}").status_code == 204
    assert worlds_of(copy["id"]) == [aldara, brume]
    missing = client.post(f"{API}/scenarios/{source['id']}/duplicate")
    assert (missing.status_code, missing.json()["code"]) == (404, "NOT_FOUND")


def test_a_copy_of_a_scenario_stays_within_the_title_limit_and_passes_the_content_guard_again(
    client: TestClient, engine: Engine
) -> None:
    """T-LOR-13: a text that was stored before a rule existed is not copied."""
    long = make_scenario(client, title="A" * 200)["id"]
    copy = client.post(f"{API}/scenarios/{long}/duplicate").json()
    assert copy["title"] == "A" * 192 + " (copia)"

    world = LoreService(engine).create_world({"name": "Aldara"}).id
    refused = make_scenario(client, world_ids=[world])["id"]
    write(
        engine,
        lambda connection: connection.execute(
            text("UPDATE scenarios SET setting = 'Una ragazza di 15 anni.' WHERE id = :id"), {"id": refused}
        ),
    )
    response = client.post(f"{API}/scenarios/{refused}/duplicate")
    assert (response.status_code, response.json()["code"]) == (422, "CONTENT_POLICY_BLOCKED")
    assert "ambientazione" in response.json()["detail"]
    assert sorted(scenario_ids(client)) == sorted([long, copy["id"], refused])
    assert len(LoreService(engine).list_links(world)) == 1


def test_a_conversation_starts_from_a_scenario_and_keeps_its_own_copy(client: TestClient, engine: Engine) -> None:
    character_id = add_character(engine)
    scenario = make_scenario(client, language="en")
    chat = start_chat(client, character_id, scenario_id=scenario["id"])
    assert (chat["scenario_id"], chat["scenario_title"], chat["language"]) == (scenario["id"], "Sera al faro", "en")

    history = client.get(f"{API}/conversations/{chat['id']}/messages").json()["items"]
    assert [(item["author"], item["status"], item["content"]) for item in history] == [
        ("character", "complete", LIGHTHOUSE["opening_message"])
    ]
    # The app tells an opening message from one that arrives by this (T-SND-03).
    assert (chat["unread_count"], chat["last_message_at"]) == (1, chat["created_at"])

    client.put(f"{API}/scenarios/{scenario['id']}", json={**LIGHTHOUSE, "title": "Cambiato", "opening_message": "No"})
    assert client.get(f"{API}/conversations/{chat['id']}").json()["scenario_title"] == "Sera al faro"
    client.delete(f"{API}/scenarios/{scenario['id']}")
    after = client.get(f"{API}/conversations/{chat['id']}").json()
    assert (after["scenario_id"], after["scenario_title"]) == (None, "Sera al faro")


def test_the_opening_message_holds_the_names_and_the_scenario_keeps_its_placeholders(
    client: TestClient, engine: Engine
) -> None:
    character_id = add_character(engine, "Alba")
    marco, sara = (client.post(f"{API}/personas", json={"name": name}).json()["id"] for name in ("Marco Rossi", "Sara"))
    written = "Ciao {{user}}, sono {{ Char }}. Hai con te la {{mappa}}?"
    scenario = make_scenario(client, opening_message=written, persona_id=marco)

    def opening_of(chat: dict[str, Any]) -> str:
        [message] = client.get(f"{API}/conversations/{chat['id']}/messages").json()["items"]
        content: str = message["content"]
        return content

    chat = start_chat(client, character_id, scenario_id=scenario["id"])
    assert opening_of(chat) == "Ciao Marco Rossi, sono Alba. Hai con te la {{mappa}}?"
    chosen = start_chat(client, character_id, scenario_id=scenario["id"], persona_id=sara)
    assert opening_of(chosen) == "Ciao Sara, sono Alba. Hai con te la {{mappa}}?", "the chat's own persona"

    with engine.connect() as connection:
        stored = connection.execute(
            text("SELECT scenario_snapshot_json FROM conversations WHERE id = :id"), {"id": chat["id"]}
        ).scalar_one()
    copy = json.loads(stored)
    assert copy["opening_message"] == written
    assert "character_id" not in copy, "only the copy of a group names a character"
    assert client.get(f"{API}/scenarios/{scenario['id']}").json()["opening_message"] == written


def test_a_scenario_cannot_start_a_conversation_when_it_is_missing_archived_or_for_another_character(
    client: TestClient, engine: Engine
) -> None:
    alba, bruno = add_character(engine, "Alba"), add_character(engine, "Bruno")
    archived = make_scenario(client)["id"]
    client.post(f"{API}/scenarios/{archived}/archive")
    for_alba = make_scenario(client, character_id=alba)["id"]
    cases = [(alba, new_id(), 404), (alba, archived, 409), (bruno, for_alba, 409)]
    for character_id, scenario_id, status in cases:
        response = client.post(f"{API}/conversations", json={"character_id": character_id, "scenario_id": scenario_id})
        assert response.status_code == status, response.text
    assert client.get(f"{API}/conversations").json()["items"] == []
    assert start_chat(client, alba, scenario_id=for_alba)["scenario_id"] == for_alba


class RecordingRuntime:
    """A TextRuntime that answers a fixed word and keeps every prompt it was given."""

    def __init__(self) -> None:
        self.prompts: list[str] = []

    async def count_tokens(self, text: str, *, special: bool = False) -> int:
        return len(text.split()) + int(special)

    async def stream(self, request: TextRequest) -> AsyncIterator[TextChunk]:
        self.prompts.append(request.prompt)
        yield TextChunk("Va bene")
        yield TextChunk("", "stop", "Va bene")

    async def generate(self, request: TextRequest) -> str:
        return "Va bene"

    async def abort(self, genkey: str) -> bool:
        return True

    async def info(self) -> TextRuntimeInfo:
        return TextRuntimeInfo(model="fake-model.gguf", version="1.124.2", max_context_length=8192)


class Leases:
    def acquire_lease(self, mode: LeaseMode, job_id: str) -> Lease:
        return Lease(id=f"lease-{job_id}", mode=mode, job_id=job_id, ttl_s=30, expires_in_s=30.0)

    def renew_lease(self, lease: Lease) -> Lease:
        return lease

    def release_lease(self, lease: Lease, outcome: LeaseOutcome = "ok") -> bool:
        return True


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.mark.anyio
async def test_nothing_from_one_conversation_reaches_the_context_of_another(engine: Engine) -> None:
    upgrade_to_head(engine)
    character_id = add_character(engine)
    scenario = ScenarioService(engine).create(
        {"title": "Faro-ALPHA", "description": "Descrizione-ALPHA", "opening_message": "Apertura-ALPHA"}
    )
    conversations = ConversationService(engine)
    chats = {
        "ONE": conversations.create(character_id, scenario_id=scenario.id).id,
        "TWO": conversations.create(character_id).id,
        "THREE": conversations.create(character_id).id,
    }
    messages = MessageService(engine)
    for marker, chat_id in chats.items():
        messages.send(chat_id, f"Messaggio-{marker}")

    runtime = RecordingRuntime()
    service = ChatInferenceService(engine, runtime, EventHub("boot"))
    scheduler = JobScheduler(engine, JobQueue(), {JobKind.CHAT_REPLY: service}, Leases(), lambda: RequiredMode.LLM)
    for _ in chats:
        finished = await scheduler.run_once()
        assert finished is not None
        assert finished.status is JobStatus.COMPLETED

    # The user message each reply answers tells which chat the prompt was built for.
    prompts = {
        marker: next(prompt for prompt in runtime.prompts if f"Messaggio-{marker}" in current_message(prompt))
        for marker in chats
    }
    for marker, prompt in prompts.items():
        for other in chats.keys() - {marker}:
            assert f"Messaggio-{other}" not in prompt
    # Only the chat that started from the scenario carries its text, in the system part and as the first turn.
    assert "Descrizione-ALPHA" in prompts["ONE"]
    assert "Apertura-ALPHA" in prompts["ONE"]
    assert "ALPHA" not in prompts["TWO"]
    assert "ALPHA" not in prompts["THREE"]


def current_message(prompt: str) -> str:
    """Returns the user message a `mistral_v3_tekken` reply prompt ends with: the text after its last message marker."""
    return prompt.rsplit("[Messaggio di Utente]\n", 1)[1].split("[/INST]", 1)[0]
