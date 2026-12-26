"""Diagnostic mode (P04.9b, T-MEM-21 diagnostics): the prompt assembly of a delivered reply is stored, shown through the
API only while `app.diagnostic_mode` is on, keeps the prompt text only for replies built while it was on, is trimmed to
the newest 200 per conversation, and no message text reaches the logs. The memories behind a reply are named in the chat
with the mode off too (T-MSG-21), and only those of the version on screen. It also shows how the reply was made
(T-MSG-19), and the facts of the user's profile among the memories, marked as such (T-MEM-31).

The reply is produced by the real ChatInferenceService and ContextBuilder on a migrated database; only the text runtime
is the fake of test_reply_streaming. The origin of the memories (ADR 0063) is checked on assemblies the test writes.
"""

import io
import json
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from integration.test_reply_streaming import MARKER, FakeRuntime, Ticks, new_chat, worker_for
from lyrveil.context.builder import BLOCK_NAMES, Assembly, ContextSettings
from lyrveil.domain.errors import NotFoundError
from lyrveil.events.hub import EventHub
from lyrveil.jobs.policy import JobStatus
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import configure_logging
from lyrveil.main import create_app
from lyrveil.memory.profile import HOME, WORK, ProfileFact
from lyrveil.persistence import assemblies
from lyrveil.persistence.assemblies import NewAssembly
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.memory_retriever import RetrievedMemory, ScoreParts
from lyrveil.prompts.formatter import FormattedPrompt
from lyrveil.services.conversations import ConversationService
from lyrveil.services.diagnostics import DiagnosticsService
from lyrveil.services.memory_studio import MemoryStudioService
from lyrveil.services.messages import MessageService
from lyrveil.settings import Settings

API = "/api/v1"
CAT = "Ha un gatto di nome Briciola."


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    yield
    configure_logging("INFO")


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


async def reply_to(engine: Engine, conversation_id: str, content: str) -> str:
    """Sends `content`, lets the real reply handler answer it with a fake runtime, and returns the reply's id."""
    reply = MessageService(engine).send(conversation_id, content).reply
    _, scheduler = worker_for(engine, FakeRuntime(), EventHub("boot"), Ticks())
    finished = await scheduler.run_once()
    assert finished is not None
    assert finished.status is JobStatus.COMPLETED
    return reply.id


def assembly_count(engine: Engine, conversation_id: str) -> int:
    return read(
        engine,
        lambda connection: int(
            connection.execute(
                text("SELECT count(*) FROM prompt_assemblies WHERE conversation_id = :id"), {"id": conversation_id}
            ).scalar_one()
        ),
    )


@pytest.mark.anyio
async def test_a_reply_shows_its_stored_assembly_only_while_diagnostic_mode_is_on(
    migrated: Engine, settings: Settings
) -> None:
    buffer = io.StringIO()
    configure_logging("DEBUG", buffer)
    chat = new_chat(migrated)
    MemoryStudioService(migrated).create(chat, CAT, "character_fact", 4)
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")

    off = await reply_to(migrated, chat, f"Come sta Briciola il gatto? {MARKER}")
    defaults = {
        "app.diagnostic_mode": False,
        "chat.real_time": True,
        "proactive.enabled": False,
        "proactive.max_per_day_global": 6,
        "images.auto_detect_requests": True,
        "images.contextual_enabled": False,
        "voice.enabled": True,
        "voice.replies": "mirror",
    }
    assert client.get(f"{API}/settings").json() == defaults, (
        "the documented defaults: diagnostic mode off, real time, photo requests and voice messages on, proactive "
        "messages off, at most 6 a day, photos offered by the characters off"
    )
    assert client.get(f"{API}/messages/{off}/diagnostics").status_code == 404
    assert client.get(f"{API}/conversations/{chat}/diagnostics").status_code == 404
    assert assembly_count(migrated, chat) == 1, "the counts are recorded even while the mode is off"

    assert client.patch(f"{API}/settings", json={"app.diagnostic_mode": True}).json() == {
        **defaults,
        "app.diagnostic_mode": True,
    }
    assert client.patch(f"{API}/settings", json={"chat.real_time": False}).json() == {
        **defaults,
        "app.diagnostic_mode": True,
        "chat.real_time": False,
        "images.auto_detect_requests": True,
    }, "ADR 0061: real time can be turned off"
    assert client.patch(f"{API}/settings", json={"chat.real_time": True}).json()["chat.real_time"] is True
    assert client.patch(f"{API}/settings", json={"unknown.key": 1}).status_code == 422
    on = await reply_to(migrated, chat, f"Ricordi Briciola il gatto? {MARKER}")

    earlier = client.get(f"{API}/messages/{off}/diagnostics").json()
    assert earlier["prompt_text"] is None, "a reply built while the mode was off keeps no prompt text"
    shown = client.get(f"{API}/messages/{on}/diagnostics")
    assert shown.status_code == 200, shown.text
    diagnostics: dict[str, Any] = shown.json()
    assert (diagnostics["message_id"], diagnostics["conversation_id"]) == (on, chat)
    assert set(diagnostics["blocks"]) == set(BLOCK_NAMES)
    assert diagnostics["blocks"]["memories"] > 0
    budgets = diagnostics["budgets"]
    assert budgets["context_limit"] == diagnostics["context_limit"] == 8192
    assert budgets["reply_reserve"] == 120, "the card's default band `brevi`"
    assert budgets["available"] == 8192 - 120 - budgets["safety_margin"]
    assert (budgets["memory_target"], budgets["summary_target"]) == (900, 600)
    assert 0 < diagnostics["token_total"] <= budgets["available"]
    [used] = diagnostics["memories"]
    assert (used["content"], used["type"], used["kind"], used["label"]) == (CAT, "memory", "character_fact", "[sicuro]")
    assert used["place"] == "recalled"
    assert used["quoted"] is False
    assert used["score"] > 0
    assert used["token_cost"] > 0
    assert set(used["parts"]) == {
        "fts",
        "importance",
        "recency",
        "topic",
        "kind",
        "confidence",
        "status_factor",
        "locked_bonus",
        "previous_bonus",
    }
    assert diagnostics["summaries"] == []
    made = diagnostics["generation"]
    assert (made["model"], made["template"], made["context_limit"]) == ("fake-model.gguf", "mistral_v3_tekken", 8192)
    assert (made["prompt_tokens"], made["max_length"]) == (diagnostics["token_total"], budgets["reply_reserve"])
    assert made["sampler"]["temperature"] == 0.8
    assert made["reply_tokens"] > 0
    assert MARKER not in json.dumps(made)
    assert CAT in diagnostics["prompt_text"]
    assert MARKER in diagnostics["prompt_text"]

    listed = client.get(f"{API}/conversations/{chat}/diagnostics").json()["items"]
    assert [item["message_id"] for item in listed] == [on, off], "newest first"
    assert listed[0]["excerpt"].startswith("Risposta a ")
    assert client.get(f"{API}/messages/unknown/diagnostics").status_code == 404

    output = buffer.getvalue()
    assert "assembly_recorded" in output, "the record was not logged, so its path was not checked"
    assert MARKER not in output
    assert CAT not in output


@pytest.mark.anyio
async def test_turning_the_mode_off_hides_the_records_and_stops_keeping_prompt_text(migrated: Engine) -> None:
    chat = new_chat(migrated)
    service = DiagnosticsService(migrated)
    service.set_enabled(True)
    first = await reply_to(migrated, chat, "Ciao")
    assert service.reply(first)["prompt_text"] is not None
    service.set_enabled(False)
    second = await reply_to(migrated, chat, "Come stai?")
    with pytest.raises(NotFoundError):
        service.reply(first)
    service.set_enabled(True)
    assert service.reply(second)["prompt_text"] is None
    assert service.reply(first)["prompt_text"] is not None, "turning the mode off does not erase the earlier rows"
    assert service.reply(second)["generation"]["model"] == "fake-model.gguf", "recorded whatever the mode is"


@pytest.mark.anyio
async def test_a_reply_written_before_its_model_was_recorded_still_shows_its_assembly(migrated: Engine) -> None:
    """T-MSG-19."""
    reply = await reply_to(migrated, new_chat(migrated), "Ciao")
    service = DiagnosticsService(migrated)
    service.set_enabled(True)
    write(
        migrated,
        lambda connection: connection.execute(text("UPDATE message_variants SET generation_params_json = NULL")),
    )
    shown = service.reply(reply)
    assert shown["generation"] is None
    assert shown["token_total"] > 0


@pytest.mark.anyio
async def test_only_the_newest_two_hundred_assemblies_of_a_conversation_are_kept(migrated: Engine) -> None:
    chat = new_chat(migrated)
    reply = await reply_to(migrated, chat, "Ciao")
    row = read(
        migrated,
        lambda connection: connection.execute(
            text("SELECT active_variant_id FROM messages WHERE id = :id"), {"id": reply}
        ).scalar_one(),
    )

    def new(number: int) -> NewAssembly:
        return NewAssembly(f"extra-{number:04d}", chat, reply, row, {"blocks": {}}, [], [], number, 8192, None)

    def store(number: int) -> None:
        stamp = f"2099-01-01T00:{number // 60:02d}:{number % 60:02d}.000Z"
        write(migrated, lambda connection: assemblies.insert(connection, new(number), stamp))

    for number in range(assemblies.RETENTION + 5):
        store(number)
    assert assembly_count(migrated, chat) == assemblies.RETENTION
    kept = read(
        migrated,
        lambda connection: connection.execute(
            text("SELECT prompt_assembly_id FROM message_variants WHERE id = :id"), {"id": row}
        ).scalar_one(),
    )
    assert kept == f"extra-{assemblies.RETENTION + 4:04d}", "the variant points at its newest assembly"
    oldest = read(
        migrated,
        lambda connection: connection.execute(
            text("SELECT min(token_total) FROM prompt_assemblies WHERE conversation_id = :id"), {"id": chat}
        ).scalar_one(),
    )
    assert oldest == 5, "the first five extra rows and the reply's own were trimmed"


def assembly_with(*memories: tuple[str, str | None], profile: tuple[ProfileFact, ...] = ()) -> Assembly:
    """Returns an assembly whose prompt holds the memories `(id, conversation id)` and the facts of `profile`."""
    used = tuple(
        RetrievedMemory(
            id=memory_id,
            item_type="memory",
            kind="user_fact",
            content=CAT,
            status="active",
            label="[sicuro]",
            line=f"- [sicuro] {CAT}",
            score=0.5,
            parts=ScoreParts(1, 0, 0, 0, 0, 0, 1, 0, 0),
            token_cost=10,
            subject_key=None,
            conflict_group_id=None,
            conversation_id=origin,
        )
        for memory_id, origin in memories
    )
    return Assembly(
        prompt=FormattedPrompt(text=f"Ricordi pertinenti:\n- [sicuro] {CAT}", prefix=""),
        max_length=120,
        context_limit=8192,
        available=8008,
        token_total=20,
        blocks={"memories": 10},
        example_count=0,
        memories=used,
        summary_ids=(),
        gaps=(),
        history_seqs=(),
        reductions=(),
        current_truncated=False,
        profile=profile,
    )


@pytest.mark.anyio
async def test_a_memory_of_another_chat_names_the_chat_it_was_learned_in(migrated: Engine) -> None:
    chat = new_chat(migrated)
    character = ConversationService(migrated).get(chat).character_id
    other = ConversationService(migrated).create(character, title="Vacanze").id
    studio = MemoryStudioService(migrated)
    own_memory = studio.create(chat, CAT, "character_fact", 4)["id"]
    other_memory = studio.create(other, "Vuole tornare a Genova.", "user_fact", 4)["id"]
    service = DiagnosticsService(migrated)
    service.set_enabled(True)
    reply = await reply_to(migrated, chat, "Ciao")
    variant = service.reply(reply)["variant_id"]

    kept = service.record(
        assembly_with((own_memory, chat), (other_memory, other), ("shared", None)),
        ContextSettings(),
        conversation_id=chat,
        message_id=reply,
        variant_id=variant,
        notes=(),
    )

    assert kept
    shown = service.reply(reply)
    assert [(ref["content"], ref["origin_title"]) for ref in shown["memories"]] == [
        (CAT, None),
        ("Vuole tornare a Genova.", "Vacanze"),
        (None, None),
    ]

    # An assembly stored before P21.6 names no chat for its memories.
    def forget_origins(connection: Connection) -> None:
        stored = connection.execute(
            text("SELECT memory_refs_json FROM prompt_assemblies WHERE prompt_text LIKE 'Ricordi pertinenti%'")
        ).scalar_one()
        refs = [{key: value for key, value in ref.items() if key != "conversation_id"} for ref in json.loads(stored)]
        connection.execute(
            text("UPDATE prompt_assemblies SET memory_refs_json = :refs WHERE prompt_text LIKE 'Ricordi pertinenti%'"),
            {"refs": json.dumps(refs)},
        )

    write(migrated, forget_origins)
    assert [ref["origin_title"] for ref in service.reply(reply)["memories"]] == [None, None, None]


@pytest.mark.anyio
async def test_the_chat_names_the_memories_behind_a_reply_without_diagnostic_mode(
    migrated: Engine, settings: Settings
) -> None:
    """T-MSG-21: the route gives the memories and nothing else of the record."""
    chat = new_chat(migrated)
    cat = MemoryStudioService(migrated).create(chat, CAT, "character_fact", 4)["id"]
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")
    reply = await reply_to(migrated, chat, "Come sta Briciola il gatto?")

    shown = client.get(f"{API}/messages/{reply}/memories")
    assert shown.status_code == 200, shown.text
    named = {
        "id": cat,
        "type": "memory",
        "kind": "character_fact",
        "place": "recalled",
        "quoted": False,
        "content": CAT,
        "conversation_id": chat,
        "origin_title": None,
    }
    assert shown.json() == {"recorded": True, "memories": [named]}
    assert client.get(f"{API}/messages/{reply}/diagnostics").status_code == 404, "the mode is off"

    assert client.delete(f"{API}/memories/{cat}").status_code == 204
    assert client.get(f"{API}/messages/{reply}/memories").json() == {
        "recorded": True,
        "memories": [{**named, "content": None}],
    }, "a deleted memory is counted without its words"

    nothing = {"recorded": False, "memories": []}
    question = MessageService(migrated).history(chat).items[0].id
    assert client.get(f"{API}/messages/{question}/memories").json() == nothing, "a message of the user"
    assert client.patch(f"{API}/messages/{reply}", json={"content": "Scritta da me."}).status_code == 200
    assert client.get(f"{API}/messages/{reply}/memories").json() == nothing, "the version on screen was written by hand"

    assert client.delete(f"{API}/messages/{reply}").status_code == 204
    assert client.get(f"{API}/messages/{reply}/memories").status_code == 404
    assert client.get(f"{API}/messages/unknown/memories").status_code == 404


@pytest.mark.anyio
async def test_the_facts_of_the_profile_follow_the_recalled_memories_without_a_score(
    migrated: Engine, settings: Settings
) -> None:
    """T-MEM-31: both answers say which memories stood in the profile of the user, with the chat they come from, and a
    record stored before the profile existed calls every memory recalled."""
    chat = new_chat(migrated)
    character = ConversationService(migrated).get(chat).character_id
    other = ConversationService(migrated).create(character, title="Vacanze").id
    studio = MemoryStudioService(migrated)
    cat = studio.create(chat, CAT, "character_fact", 4)["id"]
    home = studio.create(chat, "Vive a Genova.", "user_fact", 4)["id"]
    work = studio.create(other, "Lavora come cuoca.", "user_fact", 4)["id"]
    service = DiagnosticsService(migrated)
    service.set_enabled(True)
    reply = await reply_to(migrated, chat, "Ciao")
    assembly = assembly_with(
        (cat, chat),
        profile=(
            ProfileFact(home, "user_fact", "Vive a Genova.", HOME, chat),
            ProfileFact(work, "user_fact", "Lavora come cuoca.", WORK, other),
        ),
    )
    quoted = replace(assembly.memories[0], quote="  Parole di Utente, sabato 7 novembre: «Dorme sul termosifone.»")
    kept = service.record(
        replace(assembly, memories=(quoted,)),
        ContextSettings(),
        conversation_id=chat,
        message_id=reply,
        variant_id=service.reply(reply)["variant_id"],
        notes=(),
    )
    assert kept
    client = TestClient(create_app(settings, migrated), base_url="http://localhost:4200")

    shown = client.get(f"{API}/messages/{reply}/diagnostics").json()["memories"]
    assert [(ref["id"], ref["place"], ref["origin_title"]) for ref in shown] == [
        (cat, "recalled", None),
        (work, "profile", "Vacanze"),
        (home, "profile", None),
    ], "the profile in the order of the prompt"
    assert shown[0]["score"] == 0.5
    assert [(ref["score"], ref["parts"], ref["label"]) for ref in shown[1:]] == [(None, {}, "")] * 2
    assert all(ref["token_cost"] > 0 for ref in shown)
    behind = client.get(f"{API}/messages/{reply}/memories").json()["memories"]
    for answer in (shown, behind):
        assert [memory["quoted"] for memory in answer] == [True, False, False]
        assert "termosifone" not in json.dumps(answer), "the record says that words were there, and not which ones"
    assert [(memory["id"], memory["place"], memory["content"]) for memory in behind] == [
        (cat, "recalled", CAT),
        (work, "profile", "Lavora come cuoca."),
        (home, "profile", "Vive a Genova."),
    ]

    def forget_places(connection: Connection) -> None:
        rows = connection.execute(text("SELECT id, memory_refs_json FROM prompt_assemblies")).all()
        for row in rows:
            stored = json.loads(row.memory_refs_json)
            refs = [{k: v for k, v in ref.items() if k not in ("place", "quoted")} for ref in stored]
            connection.execute(
                text("UPDATE prompt_assemblies SET memory_refs_json = :refs WHERE id = :id"),
                {"refs": json.dumps(refs), "id": row.id},
            )

    write(migrated, forget_places)
    assert {(ref["place"], ref["quoted"]) for ref in service.reply(reply)["memories"]} == {("recalled", False)}


@pytest.mark.anyio
async def test_a_deleted_chat_takes_the_words_of_its_profile_fact_out_of_the_prompt_text(migrated: Engine) -> None:
    """T-MEM-31 with ADR 0063: a fact of the profile learned in a deleted chat clears the stored prompt text, whether
    the reply was recorded before or after the purge."""
    chat = new_chat(migrated)
    character = ConversationService(migrated).get(chat).character_id
    service = DiagnosticsService(migrated)
    service.set_enabled(True)

    async def recorded(deleted_first: bool) -> dict[str, Any]:
        other = ConversationService(migrated).create(character).id
        reply = await reply_to(migrated, chat, "Ciao")
        variant = service.reply(reply)["variant_id"]
        if deleted_first:
            ConversationService(migrated).delete(other)
        kept = service.record(
            assembly_with(profile=(ProfileFact("gone", "user_fact", "Vive a Genova.", HOME, other),)),
            ContextSettings(),
            conversation_id=chat,
            message_id=reply,
            variant_id=variant,
            notes=(),
        )
        assert kept is not deleted_first
        if not deleted_first:
            assert service.reply(reply)["prompt_text"] is not None
            ConversationService(migrated).delete(other)
        return service.reply(reply)

    for deleted_first in (False, True):
        assert (await recorded(deleted_first))["prompt_text"] is None


@pytest.mark.anyio
async def test_each_version_of_a_reply_names_its_own_memories(migrated: Engine) -> None:
    """T-MSG-21."""
    chat = new_chat(migrated)
    character = ConversationService(migrated).get(chat).character_id
    other = ConversationService(migrated).create(character, title="Vacanze").id
    studio = MemoryStudioService(migrated)
    cat = studio.create(chat, CAT, "character_fact", 4)["id"]
    trip = studio.create(other, "Vuole tornare a Genova.", "user_fact", 4)["id"]
    messages = MessageService(migrated)
    service = DiagnosticsService(migrated)

    def behind() -> list[tuple[str, str | None]]:
        found = service.memories_behind(reply)
        assert found["recorded"]
        return [(memory["id"], memory["origin_title"]) for memory in found["memories"]]

    reply = await reply_to(migrated, chat, "Come sta Briciola il gatto?")
    [first] = messages.variants(reply)
    assert behind() == [(cat, None)]

    messages.regenerate(reply)
    _, scheduler = worker_for(migrated, FakeRuntime(), EventHub("boot"), Ticks())
    finished = await scheduler.run_once()
    assert finished is not None
    second = messages.variants(reply)[-1]
    service.record(
        assembly_with((trip, other)),
        ContextSettings(),
        conversation_id=chat,
        message_id=reply,
        variant_id=second.id,
        notes=(),
    )
    assert behind() == [(trip, "Vacanze")]

    messages.activate_variant(reply, first.id)
    assert behind() == [(cat, None)]


@pytest.mark.anyio
async def test_a_chat_deleted_while_a_reply_was_written_leaves_no_words_in_its_prompt_text(migrated: Engine) -> None:
    """ADR 0063: the purge of the other chat ran before the reply was recorded, so it could not clear this row."""
    chat = new_chat(migrated)
    character = ConversationService(migrated).get(chat).character_id
    other = ConversationService(migrated).create(character).id
    service = DiagnosticsService(migrated)
    service.set_enabled(True)
    reply = await reply_to(migrated, chat, "Ciao")
    variant = service.reply(reply)["variant_id"]
    ConversationService(migrated).delete(other)

    kept = service.record(
        assembly_with(("gone", other)),
        ContextSettings(),
        conversation_id=chat,
        message_id=reply,
        variant_id=variant,
        notes=(),
    )

    assert not kept
    shown = service.reply(reply)
    assert shown["prompt_text"] is None
    assert shown["token_total"] == 20
    assert [(ref["content"], ref["origin_title"]) for ref in shown["memories"]] == [(None, None)]
