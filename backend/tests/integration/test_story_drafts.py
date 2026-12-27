"""T-LOR-14, the cleanup of T-LOR-15 and the drafts of T-LOR-17 with `fake_kobold`, over real HTTP, through the job
worker and the API: the text model proposes a world, more entries for one that exists, or the empty fields of a
scenario, and nothing is saved by the job.

The draft is queued by `POST /lore/drafts` or `POST /scenarios/drafts`, run by the real JobScheduler under an llm lease
with StoryDraftService and KoboldCppRuntime, and read back with `GET /jobs/{id}`. What a proposal leaves out or refuses
is in tests/unit/test_story_draft.py, and the routes that save one are in test_lore_api.py and test_scenarios.py.
"""

import json
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from fakes.fake_kobold import FakeKobold
from integration.test_character_drafts import Leases, answer, generations, job_count
from lyrveil.domain.identifiers import new_id
from lyrveil.domain.lore import MAX_ENTRIES_PER_BOOK, BookKind
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.main import create_app
from lyrveil.persistence import lore as repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.prompts.scenario_draft import EXAMPLE_SCENARIO
from lyrveil.prompts.world_draft import EXAMPLE_ENTRIES, EXAMPLE_WORLD, MAX_LENGTH
from lyrveil.runtimes.koboldcpp import KoboldCppRuntime
from lyrveil.services.lore_rules import checked_entry
from lyrveil.services.story_drafts import ENTRIES_GRAMMAR, WORLD_GRAMMAR, StoryDraftService
from lyrveil.settings import Settings

API = "/api/v1"
NOW = "2026-12-27T10:00:00.000Z"
DESCRIPTION = "Un arcipelago di pescatori dove il mare si ritira ogni sette anni."
MINOR_TEXT = "Una bambina di sette anni abita al faro."
AGE_ON_ITS_LINE = "Mira\n16 anni\nserve ai tavoli della locanda e balla per i marinai."
NOTHING = {"blocked": 0, "repeated": 0, "unusable": 0, "keys": 0}
IN_PERSON = "Siediti qui accanto a me, ti verso un bicchiere."


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def client(settings: Settings, engine: Engine) -> TestClient:
    upgrade_to_head(engine)
    return TestClient(create_app(settings, engine), base_url="http://localhost:4200")


@pytest.fixture
def fake() -> Iterator[FakeKobold]:
    with FakeKobold() as running:
        yield running


async def run_draft(engine: Engine, fake: FakeKobold, leases: Leases | None = None) -> Job:
    """Runs the next job with the handler of the story drafts under a granted llm lease and returns it as it ended."""
    async with KoboldCppRuntime(fake.url) as runtime:
        handlers = {JobKind.STORY_DRAFT: StoryDraftService(engine, runtime)}
        scheduler = JobScheduler(engine, JobQueue(), handlers, leases or Leases(), lambda: RequiredMode.LLM)
        finished = await scheduler.run_once()
    assert finished is not None
    return finished


def ask(client: TestClient, **body: object) -> str:
    """Asks for a world, or with `book_id` for more entries, and returns the id of the job."""
    response = client.post(f"{API}/lore/drafts", json={"description": DESCRIPTION, **body})
    assert response.status_code == 202, response.text
    job = response.json()
    assert (job["kind"], job["status"], job["queue_position"]) == ("story_draft", "queued", 1)
    return str(job["id"])


def ask_scenario(client: TestClient, **body: object) -> str:
    """Asks for the empty fields of a scenario and returns the id of the job."""
    response = client.post(f"{API}/scenarios/drafts", json={"description": "Ci siamo persi in stazione.", **body})
    assert response.status_code == 202, response.text
    assert response.json()["kind"] == "story_draft"
    return str(response.json()["id"])


def result_of(client: TestClient, job_id: str) -> dict[str, Any]:
    result: dict[str, Any] = client.get(f"{API}/jobs/{job_id}").json()["result"]
    return result


def written(answered: dict[str, Any]) -> str:
    return json.dumps(answered, ensure_ascii=False)


def make_world(client: TestClient, *titles: str, **body: object) -> str:
    entries = [{"title": title, "content": f"{title}: un fatto.", "keys": [title]} for title in titles]
    response = client.post(f"{API}/lore/worlds", json={"name": "Aldara", "entries": entries, **body})
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def add_character(engine: Engine) -> str:
    character_id = new_id()
    write(
        engine,
        lambda connection: connection.execute(
            text(
                "INSERT INTO characters (id, first_name, age, status, created_at, updated_at) "
                "VALUES (:id, 'Alba', 30, 'active', :now, :now)"
            ),
            {"id": character_id, "now": NOW},
        ),
    )
    return character_id


@pytest.mark.anyio
async def test_a_world_is_proposed_from_a_description_and_nothing_is_saved(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    job_id = ask(client, language="en")
    fake.script("POST /api/v1/generate", answer(written(EXAMPLE_WORLD)))
    leases = Leases()

    finished = await run_draft(engine, fake, leases)

    assert finished.status is JobStatus.COMPLETED
    assert leases.acquired == [("llm", job_id)]
    [request] = generations(fake)
    assert (request["grammar"], request["max_length"]) == (WORLD_GRAMMAR, MAX_LENGTH)
    assert "Scrivi tutti i testi in inglese." in request["prompt"]
    result = result_of(client, job_id)
    assert result == {
        "task": "world",
        **EXAMPLE_WORLD,
        "description_left_out": False,
        "left_out": NOTHING,
        "attempts": 1,
    }
    assert client.get(f"{API}/lore/worlds").json() == {"items": []}, "a proposal is never a saved world"

    body = {key: result[key] for key in ("name", "description", "entries")}
    saved = client.post(f"{API}/lore/worlds", json=body)
    assert (saved.status_code, saved.json()["entry_count"]) == (201, len(EXAMPLE_WORLD["entries"]))


@pytest.mark.anyio
async def test_an_entry_about_a_minor_is_left_out_of_the_proposal_and_counted(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    job_id = ask(client)
    refused = {"title": "Il faro", "content": MINOR_TEXT, "keys": ["faro"]}
    fake.script(
        "POST /api/v1/generate", answer(written({**EXAMPLE_WORLD, "entries": [refused, *EXAMPLE_WORLD["entries"]]}))
    )

    await run_draft(engine, fake)

    result = result_of(client, job_id)
    assert (result["entries"], result["attempts"]) == (EXAMPLE_WORLD["entries"], 1)
    assert result["left_out"] == {**NOTHING, "blocked": 1}


@pytest.mark.anyio
async def test_an_answer_with_too_few_entries_is_asked_once_more_with_the_reason(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    job_id = ask(client)
    few = written({**EXAMPLE_WORLD, "entries": EXAMPLE_WORLD["entries"][:1] * 3})
    fake.script("POST /api/v1/generate", answer(few), answer(written(EXAMPLE_WORLD)))

    finished = await run_draft(engine, fake)

    assert finished.status is JobStatus.COMPLETED
    first, repair = generations(fake)
    reason = "Servono almeno 3 voci diverse, ognuna con un testo e le sue parole chiave."
    assert reason not in first["prompt"]
    assert reason in repair["prompt"]
    assert few in repair["prompt"], "the repair shows the refused output"
    assert result_of(client, job_id)["attempts"] == 2


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("last", "code"),
    [
        pytest.param("non è JSON", "STRUCTURED_OUTPUT_INVALID", id="no JSON"),
        pytest.param(
            written(
                {
                    **EXAMPLE_WORLD,
                    "entries": [{**entry, "content": MINOR_TEXT} for entry in EXAMPLE_WORLD["entries"]],
                }
            ),
            "CONTENT_POLICY_BLOCKED",
            id="entries about a minor",
        ),
    ],
)
async def test_a_second_refusal_fails_the_job_without_a_retry(
    client: TestClient, engine: Engine, fake: FakeKobold, last: str, code: str
) -> None:
    job_id = ask(client)
    fake.script("POST /api/v1/generate", answer("{}"), answer(last))

    finished = await run_draft(engine, fake)

    assert (finished.status, finished.error_code) == (JobStatus.FAILED, code)
    assert len(generations(fake)) == 2, "the repair is the only second generation; the job is not run again"
    detail = client.get(f"{API}/jobs/{job_id}").json()
    assert (detail["status"], detail["result"]) == ("failed", None)
    assert "bambina" not in detail["error_detail"]


@pytest.mark.anyio
async def test_more_entries_are_written_for_a_world_that_the_model_knows_and_repeat_no_title(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    world = make_world(client, "La torre", "Porto ambra", description="Un regno di mare.")
    job_id = ask(client, description="Il porto e chi tiene il faro.", book_id=world)
    fake.script("POST /api/v1/generate", answer(written(EXAMPLE_ENTRIES)))

    await run_draft(engine, fake)

    [request] = generations(fake)
    assert request["grammar"] == ENTRIES_GRAMMAR
    assert "Mondo: Aldara\nUn regno di mare.\nVoci che ci sono già: Porto ambra; La torre\n" in request["prompt"]
    assert result_of(client, job_id) == {
        "task": "entries",
        "entries": EXAMPLE_ENTRIES["entries"][1:],
        "left_out": {**NOTHING, "repeated": 1},
        "attempts": 1,
    }
    assert client.get(f"{API}/lore/books/{world}").json()["entry_count"] == 2, "nothing is saved by the job"


def test_a_request_that_is_refused_queues_nothing(client: TestClient, engine: Engine) -> None:
    own = client.get(f"{API}/characters/{add_character(engine)}/lore").json()["id"]
    full = make_world(client)
    columns = checked_entry({"content": "Un fatto."}, "it")

    def fill(connection: Connection) -> None:
        for _ in range(MAX_ENTRIES_PER_BOOK):
            repository.insert_entry(connection, new_id(), full, columns, NOW)

    write(engine, fill)
    old = new_id()
    stored = {"name": "Brume", "description": MINOR_TEXT, "scan_depth": 4, "token_budget": None}
    write(engine, lambda connection: repository.insert_book(connection, old, BookKind.WORLD, None, stored, NOW))

    for body, status, code in (
        ({"description": "  "}, 422, "VALIDATION_ERROR"),
        ({"description": "x" * 2001}, 422, "VALIDATION_ERROR"),
        ({"description": MINOR_TEXT}, 422, "CONTENT_POLICY_BLOCKED"),
        ({"description": AGE_ON_ITS_LINE}, 422, "CONTENT_POLICY_BLOCKED"),
        ({"description": DESCRIPTION, "book_id": new_id()}, 404, "NOT_FOUND"),
        ({"description": DESCRIPTION, "book_id": own}, 409, "CONFLICT"),
        ({"description": DESCRIPTION, "book_id": full}, 409, "CONFLICT"),
        ({"description": DESCRIPTION, "book_id": old}, 422, "CONTENT_POLICY_BLOCKED"),
    ):
        refused = client.post(f"{API}/lore/drafts", json=body)
        assert (refused.status_code, refused.json()["code"]) == (status, code), body
    for body in ({}, {"description": DESCRIPTION, "language": "tlh"}, {"description": DESCRIPTION, "task": "world"}):
        assert client.post(f"{API}/lore/drafts", json=body).status_code == 422, body
    assert job_count(engine) == 0


@pytest.mark.anyio
async def test_a_queued_text_that_is_refused_today_and_a_world_that_is_gone_end_before_the_model_runs(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    """A job can reach the queue before a list entry of the guard exists, and its world can be deleted meanwhile."""
    payload = {"task": "world", "description": MINOR_TEXT, "language": "it", "book_id": None}
    write(engine, lambda connection: JobQueue().enqueue(connection, JobKind.STORY_DRAFT, payload))
    finished = await run_draft(engine, fake)
    assert (finished.status, finished.error_code) == (JobStatus.FAILED, "CONTENT_POLICY_BLOCKED")

    world = make_world(client, "La torre")
    ask(client, book_id=world)
    assert client.delete(f"{API}/lore/books/{world}").status_code == 204
    finished = await run_draft(engine, fake)
    assert (finished.status, finished.error_code, finished.error_detail) == (
        JobStatus.FAILED,
        "INTERNAL",
        "Mondo non trovato.",
    )
    assert generations(fake) == []


@pytest.mark.anyio
async def test_a_draft_leaves_the_job_table_a_day_after_it_ended(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    ended = ask(client)
    fake.script("POST /api/v1/generate", answer(written(EXAMPLE_WORLD)))
    await run_draft(engine, fake)
    waiting = ask(client)
    other = write(engine, lambda connection: JobQueue().enqueue(connection, JobKind.CHARACTER_DRAFT, {}))
    write(engine, lambda connection: JobQueue().cancel_queued(connection, other.id))

    def remove_after(hours: int) -> int:
        return StoryDraftService(engine, clock=lambda: datetime.now(UTC) + timedelta(hours=hours)).remove_ended()

    assert remove_after(23) == 0
    assert remove_after(25) == 1
    left = read(engine, lambda connection: connection.execute(text("SELECT id FROM generation_jobs")).scalars().all())
    assert sorted(left) == sorted([waiting, other.id]), "a draft that waits stays, and so does another kind"
    assert client.get(f"{API}/jobs/{ended}").status_code == 404


@pytest.mark.anyio
async def test_a_scenario_is_proposed_from_a_description_and_nothing_is_saved(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    job_id = ask_scenario(client)
    fake.script("POST /api/v1/generate", answer(written(EXAMPLE_SCENARIO)))

    await run_draft(engine, fake)

    assert result_of(client, job_id) == {"task": "scenario", "fields": EXAMPLE_SCENARIO, "attempts": 1}
    assert client.get(f"{API}/scenarios").json() == {"items": []}
    assert client.post(f"{API}/scenarios", json=EXAMPLE_SCENARIO).status_code == 201, "it can be saved as it is"


@pytest.mark.anyio
async def test_only_the_empty_fields_are_written_in_the_voice_of_the_character(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    """The opening message acts in person at first, so it is asked for once more."""
    character = add_character(engine)
    current = {"title": "  Il faro ", "description": "Si scrivono da un mese."}
    job_id = ask_scenario(client, description="", current=current, character_id=character)
    missing = {name: EXAMPLE_SCENARIO[name] for name in ("setting", "opening_message")}
    fake.script(
        "POST /api/v1/generate",
        answer(written({**missing, "opening_message": IN_PERSON})),
        answer(written(missing)),
    )

    await run_draft(engine, fake)

    first, repair = generations(fake)
    assert '"opening_message"' in first["grammar"].replace("\\", "")
    assert '"title"' not in first["grammar"].replace("\\", "")
    assert "Personaggio, {{char}}: Alba, 30 anni" in first["prompt"]
    assert '{"title":"Il faro","description":"Si scrivono da un mese."}' in first["prompt"]
    assert "Non era valida: Il messaggio iniziale mette i due nello stesso posto" in repair["prompt"]
    assert result_of(client, job_id) == {"task": "scenario", "fields": missing, "attempts": 2}

    owner = "SELECT character_id FROM generation_jobs WHERE id = :id"
    stored = read(engine, lambda connection: connection.execute(text(owner), {"id": job_id}).scalar_one())
    assert stored == character, "the draft goes with the character"


def describe_as_a_minor(engine: Engine, character_id: str) -> None:
    """Gives a stored card a text that no save accepts, like one from before a term of the content guard."""
    change = text("UPDATE characters SET narrative_identity = :text WHERE id = :id")
    write(engine, lambda connection: connection.execute(change, {"text": MINOR_TEXT, "id": character_id}))


@pytest.mark.anyio
async def test_the_card_of_the_character_is_checked_again_before_the_model_reads_it(
    client: TestClient, engine: Engine, fake: FakeKobold
) -> None:
    character = add_character(engine)
    ask_scenario(client, character_id=character)
    describe_as_a_minor(engine, character)
    finished = await run_draft(engine, fake)
    assert (finished.status, finished.error_code) == (JobStatus.FAILED, "CONTENT_POLICY_BLOCKED")
    assert "identity.narrative_identity" in str(finished.error_detail)
    assert "bambina" not in str(finished.error_detail)
    assert generations(fake) == []


def test_a_scenario_that_cannot_be_drafted_queues_nothing(client: TestClient, engine: Engine) -> None:
    refused_today = add_character(engine)
    describe_as_a_minor(engine, refused_today)
    for body, status, code in (
        ({}, 422, "VALIDATION_ERROR"),
        ({"description": " ", "current": {"title": "  "}}, 422, "VALIDATION_ERROR"),
        ({"description": "Al faro.", "current": EXAMPLE_SCENARIO}, 422, "VALIDATION_ERROR"),
        ({"description": "Al faro.", "current": {"title": "x" * 201}}, 422, "VALIDATION_ERROR"),
        ({"description": MINOR_TEXT}, 422, "CONTENT_POLICY_BLOCKED"),
        ({"description": "Al faro.", "current": {"setting": MINOR_TEXT}}, 422, "CONTENT_POLICY_BLOCKED"),
        ({"description": AGE_ON_ITS_LINE}, 422, "CONTENT_POLICY_BLOCKED"),
        ({"description": "Al faro.", "current": {"title": AGE_ON_ITS_LINE}}, 422, "CONTENT_POLICY_BLOCKED"),
        ({"description": "Al faro.", "character_id": refused_today}, 422, "CONTENT_POLICY_BLOCKED"),
        ({"description": "Al faro.", "character_id": new_id()}, 404, "NOT_FOUND"),
    ):
        refused = client.post(f"{API}/scenarios/drafts", json=body)
        assert (refused.status_code, refused.json()["code"]) == (status, code), body
    for body in ({"description": "Al faro.", "language": "tlh"}, {"description": "Al faro.", "title": "Il faro"}):
        assert client.post(f"{API}/scenarios/drafts", json=body).status_code == 422, body
    assert job_count(engine) == 0
