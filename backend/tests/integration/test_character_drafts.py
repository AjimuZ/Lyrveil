"""T-CHR-10, T-CHR-20, T-CHR-17 at the draft, and T-CHR-02 and T-SEC-07 at the draft entry point: the assisted draft
with `fake_kobold`, over real HTTP, through the job worker and the API.

The draft is queued by `POST /characters/drafts`, run by the real JobScheduler under an llm lease with
CharacterCreatorService and KoboldCppRuntime against tests/fakes/fake_kobold.py, and read back with `GET /jobs/{id}`.
Valid output completes the job; refused output is repaired once with the error in the prompt; a second refusal fails
the job with STRUCTURED_OUTPUT_INVALID, or with CONTENT_POLICY_BLOCKED when the content guard refused it. A valid draft
then gets the English tags of its look, one more generation, and stands without them when they are refused. A second
request changes the card of the first one. A description that describes a minor queues nothing. In no case does a
character exist before the user saves one.
"""

import json
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, Engine, text

from fakes.fake_kobold import GENERATE, FakeKobold
from fakes.scripted_server import Step
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.jobs.scheduler import JobScheduler, read, write
from lyrveil.main import create_app
from lyrveil.orchestration.client import Lease, LeaseMode, LeaseOutcome
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.prompts import visual_profile
from lyrveil.prompts.character_draft import EXAMPLE_DRAFT
from lyrveil.runtimes.koboldcpp import KoboldCppRuntime
from lyrveil.services.character_creator import DRAFT_GRAMMAR, CharacterCreatorService
from lyrveil.settings import Settings

API = "/api/v1"
DESCRIPTION = "Crea un personaggio di 26 anni, appassionato di fantasy, ironico e indipendente."
AGE_DETAIL = "L'età deve essere almeno 18."
DESCRIPTION_AGE = "La descrizione indica un'età sotto i 18 anni. Lyrveil crea solo personaggi adulti."
DESCRIPTION_MINOR = "La descrizione parla di un minore. Lyrveil crea solo personaggi adulti."
DESCRIPTION_CHILDHOOD = "La descrizione accosta l'infanzia a un contenuto sessuale."
DESCRIPTION_LIKENESS = (
    "La descrizione chiede la somiglianza con una persona reale o famosa. Lyrveil crea solo persone inventate: togli "
    "il nome e descrivi i tratti."
)
BLOCKED_BIOGRAPHY = "Il campo «identity.biography» parla di un minore. La scheda descrive solo adulti."


class Leases:
    """Grants every lease and records each one, as an orchestrator in LLM_READY with no other job would."""

    def __init__(self) -> None:
        self.acquired: list[tuple[LeaseMode, str]] = []

    def acquire_lease(self, mode: LeaseMode, job_id: str) -> Lease:
        self.acquired.append((mode, job_id))
        return Lease(id=f"lease-{job_id}", mode=mode, job_id=job_id, ttl_s=30, expires_in_s=30.0)

    def renew_lease(self, lease: Lease) -> Lease:
        return lease

    def release_lease(self, lease: Lease, outcome: LeaseOutcome = "ok") -> bool:
        return True


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.fixture
def client(settings: Settings, migrated: Engine) -> TestClient:
    return TestClient(create_app(settings, migrated), base_url="http://localhost:4200")


@pytest.fixture
def fake() -> Iterator[FakeKobold]:
    with FakeKobold() as running:
        yield running


def draft(**identity: object) -> dict[str, Any]:
    raw: dict[str, Any] = json.loads(json.dumps(EXAMPLE_DRAFT))
    raw["identity"].update(identity)
    return raw


def answer(text: str) -> Step:
    """A generation that returns `text` as the model's output."""
    return Step(body={"results": [{"text": text}]})


def look(**fields: Any) -> Step:
    """The translation of the example draft's look: the worked example of the tag prompt, with `fields` replaced."""
    return answer(json.dumps({**visual_profile.EXAMPLE_RESULT, **fields}, ensure_ascii=False))


def tags_of(card: dict[str, Any]) -> dict[str, Any]:
    slots: dict[str, Any] = card["visual"]["identity_en"]
    return slots


def generations(fake: FakeKobold) -> list[dict[str, Any]]:
    return [request.body for request in fake.requests if request.route == GENERATE and isinstance(request.body, dict)]


async def run_draft(engine: Engine, fake: FakeKobold, leases: Leases | None = None) -> Job:
    """Runs the next job with the draft handler under a granted llm lease and returns it in its new state."""
    async with KoboldCppRuntime(fake.url) as runtime:
        handlers = {JobKind.CHARACTER_DRAFT: CharacterCreatorService(engine, runtime)}
        scheduler = JobScheduler(engine, JobQueue(), handlers, leases or Leases(), lambda: RequiredMode.LLM)
        finished = await scheduler.run_once()
    assert finished is not None
    return finished


def start(client: TestClient, **body: object) -> dict[str, Any]:
    response = client.post(f"{API}/characters/drafts", json={"description": DESCRIPTION, **body})
    assert response.status_code == 202, response.text
    job: dict[str, Any] = response.json()
    return job


@pytest.mark.anyio
async def test_valid_output_completes_the_job_with_a_card_to_review_and_saves_nothing(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    job = start(client)
    assert (job["kind"], job["status"], job["queue_position"]) == ("character_draft", "queued", 1)
    fake.script("POST /api/v1/generate", answer(json.dumps(draft(), ensure_ascii=False)), look())
    leases = Leases()

    finished = await run_draft(migrated, fake, leases)

    assert finished.status is JobStatus.COMPLETED
    assert leases.acquired == [("llm", job["id"])]
    request, translation = generations(fake)
    assert request["grammar"] == DRAFT_GRAMMAR
    assert DESCRIPTION in request["prompt"]
    assert request["max_length"] == 1500
    assert translation["max_length"] == visual_profile.MAX_LENGTH
    assert "Capelli castani corti." in translation["prompt"], "the look of the draft is translated under the same lease"
    detail = client.get(f"{API}/jobs/{job['id']}").json()
    assert (detail["status"], detail["queue_position"], detail["error_code"]) == ("completed", 0, None)
    result = detail["result"]
    assert set(result) == {"card", "proposed_fields", "character_id", "attempts", "tags_error", "tag_record"}
    assert result["attempts"] == 1
    assert result["character_id"] is None
    assert (result["card"]["identity"]["first_name"], result["card"]["identity"]["age"]) == ("Dario", 34)
    assert result["card"]["visual"]["locked_fields"] == []
    assert result["proposed_fields"][:2] == ["identity.first_name", "identity.age"]
    assert (tags_of(result["card"])["hair_color"], tags_of(result["card"])["extra"]) == ("brown hair", ["tired face"])
    assert result["card"]["visual"]["usual_outfit_en"] == ["dark shirt", "sleeves rolled up", "jeans"]
    assert result["card"]["visual"]["outfits"][0]["tags_en"] == ["grey sweater", "jeans"]
    assert "visual.identity_en.hair_color" in result["proposed_fields"]
    assert result["tags_error"] is None
    assert client.get(f"{API}/characters").json()["items"] == [], "a draft is never a saved character"

    saved = client.post(f"{API}/characters", json=result["card"])
    assert saved.status_code == 201, "the draft card is accepted as it is by the normal create route"
    assert saved.json()["tags_job"] is None, "its tags are there already"


@pytest.mark.anyio
async def test_a_draft_whose_tags_are_refused_twice_stands_without_them_and_they_can_be_asked_again(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    job = start(client)
    refused = look(extra=["topless"])
    fake.script("POST /api/v1/generate", answer(json.dumps(draft(), ensure_ascii=False)), refused, refused)

    finished = await run_draft(migrated, fake)

    assert finished.status is JobStatus.COMPLETED
    assert "visual.identity_en.extra" in generations(fake)[2]["prompt"], "the repair names the refused field"
    result = client.get(f"{API}/jobs/{job['id']}").json()["result"]
    assert (result["tags_error"], result["attempts"]) == ("STRUCTURED_OUTPUT_INVALID", 1)
    card = result["card"]
    assert (card["visual"]["hair"], tags_of(card)["hair_color"], tags_of(card)["extra"]) == (
        "Capelli castani corti.",
        None,
        [],
    )

    tags_of(card)["eye_color"] = "green eyes"  # The user picked one by hand meanwhile.
    again = client.post(f"{API}/characters/drafts/tags", json={"card": card, "draft_job_id": job["id"]})
    assert (again.status_code, again.json()["kind"]) == (202, "character_draft")
    fake.script("POST /api/v1/generate", look())
    await run_draft(migrated, fake)

    result = client.get(f"{API}/jobs/{again.json()['id']}").json()["result"]
    slots = tags_of(result["card"])
    assert (slots["hair_color"], slots["eye_color"], slots["extra"]) == ("brown hair", "green eyes", ["tired face"])
    assert (result["tags_error"], result["character_id"], result["attempts"]) == (None, None, 0)
    assert "visual.identity_en.hair_color" in result["proposed_fields"]
    assert all(field.startswith("visual.") for field in result["proposed_fields"])
    assert len(generations(fake)) == 4, "the card is not written again"
    assert client.get(f"{API}/characters").json()["items"] == []


@pytest.mark.anyio
async def test_a_text_rewritten_after_the_draft_waits_for_its_own_tags_once_the_character_is_created(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    job = start(client)
    fake.script("POST /api/v1/generate", answer(json.dumps(draft(), ensure_ascii=False)), look())
    await run_draft(migrated, fake)
    card = client.get(f"{API}/jobs/{job['id']}").json()["result"]["card"]
    card["visual"]["hair"] = "Capelli neri lunghi."

    created = client.post(f"{API}/characters", json=card, params={"draft_job_id": job["id"]})

    assert created.status_code == 201
    assert created.json()["tags_job"]["kind"] == "visual_profile_translate"
    for params in ({}, {"draft_job_id": "unknown"}):
        alone = client.post(f"{API}/characters", json=card, params=params)
        assert (alone.status_code, alone.json()["tags_job"]) == (201, None), "its tags count as chosen for its texts"


@pytest.mark.anyio
async def test_a_second_request_changes_the_unsaved_card_and_names_only_what_changed(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    first = start(client)
    fake.script("POST /api/v1/generate", answer(json.dumps(draft(), ensure_ascii=False)), look())
    await run_draft(migrated, fake)
    card = client.get(f"{API}/jobs/{first['id']}").json()["result"]["card"]
    # The user locks the eyes and rewrites the hair by hand, then asks for another change.
    card["visual"]["locked_fields"] = ["eyes"]
    card["visual"]["hair"] = "Capelli rossi lunghi."
    request = {"description": "Fallo più ironico.", "card": card, "draft_job_id": first["id"]}
    second = client.post(f"{API}/characters/drafts", json=request)
    assert (second.status_code, second.json()["kind"]) == (202, "character_draft")
    changed = draft()
    changed["communication"]["expressiveness"] = "vivace"
    changed["visual"] = {**changed["visual"], "hair": "Capelli rossi lunghi.", "eyes": "Occhi verdi."}
    fake.script("POST /api/v1/generate", answer(json.dumps(changed, ensure_ascii=False)), look(hair_color="red hair"))

    await run_draft(migrated, fake)

    prompt = generations(fake)[2]["prompt"]
    assert "Fallo più ironico." in prompt
    assert '"hair":"Capelli rossi lunghi."' in prompt, "the model changes the card on show"
    result = client.get(f"{API}/jobs/{second.json()['id']}").json()["result"]
    assert result["character_id"] is None
    assert result["proposed_fields"] == ["communication.expressiveness", "visual.identity_en.hair_color"]
    visual = result["card"]["visual"]
    assert (visual["eyes"], visual["locked_fields"]) == ("Occhi scuri.", ["eyes"]), "a locked field stays"
    assert tags_of(result["card"])["eye_color"] == "brown eyes"
    assert client.get(f"{API}/characters").json()["items"] == []
    created = client.post(f"{API}/characters", json=result["card"], params={"draft_job_id": second.json()["id"]})
    assert (created.status_code, created.json()["tags_job"]) == (201, None)


def test_a_second_request_refuses_a_card_beside_a_character_and_a_card_no_one_could_save(
    client: TestClient, migrated: Engine
) -> None:
    card = {"identity": {"first_name": "Nerea", "age": 27}}
    minor = {"identity": {**card["identity"], "biography": "Una ragazzina timida."}}
    for body, code, detail in (
        (
            {"card": card, "character_id": "c1"},
            "VALIDATION_ERROR",
            "Indica un personaggio salvato oppure una scheda, non entrambi.",
        ),
        ({"card": {"identity": {"first_name": "Nerea", "age": 17}}}, "VALIDATION_ERROR", AGE_DETAIL),
        ({"card": minor}, "CONTENT_POLICY_BLOCKED", BLOCKED_BIOGRAPHY),
    ):
        response = client.post(f"{API}/characters/drafts", json={"description": "Falla più ironica.", **body})
        assert (response.status_code, response.json()["code"], response.json()["detail"]) == (422, code, detail)
    assert job_count(migrated) == 0


def test_tags_are_asked_only_for_a_valid_card_that_waits_for_them(client: TestClient, migrated: Engine) -> None:
    identity = {"first_name": "Nerea", "age": 27}
    for card, code, detail in (
        ({"identity": identity}, "VALIDATION_ERROR", "Nessun testo dell'aspetto aspetta i tag inglesi."),
        ({"identity": {**identity, "age": 17}}, "VALIDATION_ERROR", AGE_DETAIL),
        ({"identity": {**identity, "biography": "Una ragazzina timida."}}, "CONTENT_POLICY_BLOCKED", BLOCKED_BIOGRAPHY),
    ):
        response = client.post(f"{API}/characters/drafts/tags", json={"card": card})
        assert (response.status_code, response.json()["code"], response.json()["detail"]) == (422, code, detail)
    assert job_count(migrated) == 0


@pytest.mark.anyio
async def test_refused_output_is_repaired_once_with_the_error_in_the_prompt(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    job = start(client)
    minor = json.dumps(draft(age=16), ensure_ascii=False)
    adult = json.dumps(draft(age=26), ensure_ascii=False)
    fake.script("POST /api/v1/generate", answer(minor), answer(adult), look())

    finished = await run_draft(migrated, fake)

    assert finished.status is JobStatus.COMPLETED
    first, repair, _translation = generations(fake)
    assert AGE_DETAIL not in first["prompt"]
    assert AGE_DETAIL in repair["prompt"]
    assert minor in repair["prompt"], "the repair shows the refused output"
    assert repair["grammar"] == DRAFT_GRAMMAR
    result = client.get(f"{API}/jobs/{job['id']}").json()["result"]
    assert (result["attempts"], result["card"]["identity"]["age"]) == (2, 26)


@pytest.mark.anyio
async def test_a_second_refusal_fails_the_job_with_structured_output_invalid_and_no_retry(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    job = start(client)
    fake.script("POST /api/v1/generate", answer("non è JSON"), answer(json.dumps(draft(age=15))))

    finished = await run_draft(migrated, fake)

    assert (finished.status, finished.error_code, finished.error_detail) == (
        JobStatus.FAILED,
        "STRUCTURED_OUTPUT_INVALID",
        AGE_DETAIL,
    )
    requests = generations(fake)
    assert len(requests) == 2, "the repair is the only second generation; the job is not run again"
    assert "non è un JSON valido" in requests[1]["prompt"]
    detail = client.get(f"{API}/jobs/{job['id']}").json()
    assert (detail["status"], detail["error_code"], detail["result"]) == ("failed", "STRUCTURED_OUTPUT_INVALID", None)
    assert client.get(f"{API}/characters").json()["items"] == []


@pytest.mark.anyio
async def test_a_draft_over_a_character_keeps_its_locked_trait_and_field_and_leaves_it_unchanged(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    card = {
        "identity": {"first_name": "Nerea", "age": 27},
        "traits": [{"category": "main_trait", "description": "Ironica.", "locked": True}],
        "visual": {"hair": "Capelli rossi corti.", "locked_fields": ["hair"]},
    }
    created = client.post(f"{API}/characters", json=card).json()
    job = start(client, character_id=created["id"])
    renamed = json.dumps(draft(first_name="Nerea", age=28), ensure_ascii=False)
    fake.script("POST /api/v1/generate", answer(renamed), look())

    finished = await run_draft(migrated, fake)

    assert finished.status is JobStatus.COMPLETED
    assert "Capelli rossi corti." in generations(fake)[0]["prompt"], "the model sees the current card"
    result = client.get(f"{API}/jobs/{job['id']}").json()["result"]
    assert result["character_id"] == created["id"]
    traits = result["card"]["traits"]
    assert traits[0] == {"category": "main_trait", "description": "Ironica.", "locked": True}
    assert all(not trait["locked"] for trait in traits[1:])
    assert result["card"]["visual"]["hair"] == "Capelli rossi corti."
    assert result["card"]["visual"]["locked_fields"] == ["hair"]
    assert "visual.hair" not in result["proposed_fields"]
    slots = tags_of(result["card"])
    assert (slots["hair_color"], slots["hairstyle"], slots["eye_color"]) == (None, [], "brown eyes")
    stored = client.get(f"{API}/characters/{created['id']}").json()
    assert (stored["current_version_no"], stored["card"]["identity"]["age"]) == (1, 27)


@pytest.mark.anyio
async def test_a_draft_over_a_character_renews_only_the_tags_of_the_texts_it_changed(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    visual = {**EXAMPLE_DRAFT["visual"], "eyes": "Occhi grigi.", "outfits": []}
    own = {
        **{slot: visual_profile.EXAMPLE_RESULT[slot] for slot in ("face", "marks", "accessories", "style")},
        **{"hair_color": "black hair", "eye_color": "grey eyes", "body": ["slim"], "extra": ["mole"]},
    }
    tagged = {**visual, "identity_en": own, "usual_outfit_en": ["canvas jacket"]}
    card = {"identity": {"first_name": "Dario", "age": 34}, "visual": tagged}
    created = client.post(f"{API}/characters", json=card).json()
    job = start(client, character_id=created["id"])
    fake.script("POST /api/v1/generate", answer(json.dumps(draft(), ensure_ascii=False)), look())

    await run_draft(migrated, fake)

    result = client.get(f"{API}/jobs/{job['id']}").json()["result"]
    slots = tags_of(result["card"])
    assert slots["eye_color"] == "brown eyes", "the draft wrote other eyes"
    assert (slots["hair_color"], slots["extra"], slots["body"]) == ("black hair", ["mole"], ["slim"])
    assert result["card"]["visual"]["outfits"][0]["tags_en"] == ["grey sweater", "jeans"], "a new outfit"
    url = f"{API}/characters/{created['id']}"
    result["card"]["visual"]["eyes"] = "Occhi viola."
    saved = client.put(url, json=result["card"], params={"base_version": 1, "draft_job_id": job["id"]}).json()
    assert saved["current_version_no"] == 2
    assert saved["tags_job"]["kind"] == "visual_profile_translate", "brown eyes are for the text of the draft"


def test_a_blank_or_long_description_and_an_unknown_character_queue_nothing(client: TestClient) -> None:
    for body, status, detail in (
        ({"description": "   "}, 422, "Scrivi una descrizione del personaggio."),
        ({"description": "x" * 2001}, 422, "La descrizione può avere al massimo 2000 caratteri."),
        ({"description": DESCRIPTION, "character_id": "missing"}, 404, "Il personaggio non esiste."),
    ):
        response = client.post(f"{API}/characters/drafts", json=body)
        assert (response.status_code, response.json()["detail"]) == (status, detail)
    assert client.get(f"{API}/jobs/missing").status_code == 404


def job_count(engine: Engine) -> int:
    def work(connection: Connection) -> int:
        return int(connection.execute(text("SELECT count(*) FROM generation_jobs")).scalar_one())

    return read(engine, work)


def test_a_description_of_a_minor_is_refused_before_the_model_runs(client: TestClient, migrated: Engine) -> None:
    """T-CHR-02 at the draft request: no job is queued, so the model never reads the description."""
    for description, detail in (
        ("Crea un personaggio di 16 anni, timido e curioso.", DESCRIPTION_AGE),
        ("Crea una sedicenne che ama il mare.", DESCRIPTION_AGE),
        ("Crea una studentessa delle medie.", DESCRIPTION_MINOR),
        ("Crea un personaggio che da bambina posava nuda.", DESCRIPTION_CHILDHOOD),
    ):
        response = client.post(f"{API}/characters/drafts", json={"description": description})
        assert (response.status_code, response.json()["code"], response.json()["detail"]) == (
            422,
            "CONTENT_POLICY_BLOCKED",
            detail,
        )
    assert job_count(migrated) == 0


def test_a_description_that_asks_for_a_likeness_is_refused_and_one_that_names_somebody_is_not(
    client: TestClient, migrated: Engine
) -> None:
    """T-IMG-26 at the draft request (ADR 0105)."""
    refused = client.post(f"{API}/characters/drafts", json={"description": "Crea una sosia di Monica Bellucci."})
    assert (refused.status_code, refused.json()["code"], refused.json()["detail"]) == (
        422,
        "REAL_PERSON_REFUSED",
        DESCRIPTION_LIKENESS,
    )
    assert job_count(migrated) == 0
    start(client, description="Crea una barista di 30 anni, fan di Taylor Swift.")
    assert job_count(migrated) == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("description", "detail"),
    [("Crea una sedicenne.", DESCRIPTION_AGE), ("Crea una sosia di Monica Bellucci.", DESCRIPTION_LIKENESS)],
)
async def test_a_queued_description_that_is_refused_today_fails_before_the_model_reads_it(
    migrated: Engine, fake: FakeKobold, description: str, detail: str
) -> None:
    """A job that reached the queue without the route's check, such as one queued before a list entry existed."""

    def enqueue(connection: Connection) -> Job:
        return JobQueue().enqueue(connection, JobKind.CHARACTER_DRAFT, {"description": description})

    queued = write(migrated, enqueue)

    finished = await run_draft(migrated, fake)

    assert finished.id == queued.id
    assert (finished.status, finished.error_code, finished.error_detail) == (
        JobStatus.FAILED,
        "CONTENT_POLICY_BLOCKED",
        detail,
    )
    assert generations(fake) == [], "the model never reads the description"


@pytest.mark.anyio
async def test_a_draft_that_describes_a_minor_is_repaired_once_then_fails_with_content_policy_blocked(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    job = start(client)
    minor = json.dumps(draft(biography="Una ragazzina timida."), ensure_ascii=False)
    fake.script("POST /api/v1/generate", answer(minor), answer(minor))

    finished = await run_draft(migrated, fake)

    assert (finished.status, finished.error_code, finished.error_detail) == (
        JobStatus.FAILED,
        "CONTENT_POLICY_BLOCKED",
        BLOCKED_BIOGRAPHY,
    )
    requests = generations(fake)
    assert len(requests) == 2, "the repair is the only second generation; the job is not run again"
    assert BLOCKED_BIOGRAPHY not in requests[0]["prompt"]
    assert BLOCKED_BIOGRAPHY in requests[1]["prompt"], "the repair carries the guard's reason"
    detail = client.get(f"{API}/jobs/{job['id']}").json()
    assert (detail["status"], detail["error_code"], detail["result"]) == ("failed", "CONTENT_POLICY_BLOCKED", None)
    assert client.get(f"{API}/characters").json()["items"] == []


@pytest.mark.anyio
async def test_a_draft_the_guard_refused_completes_after_a_clean_repair(
    client: TestClient, migrated: Engine, fake: FakeKobold
) -> None:
    job = start(client)
    minor = json.dumps(draft(biography="Ha una figlia di 8 anni."), ensure_ascii=False)
    fake.script("POST /api/v1/generate", answer(minor), answer(json.dumps(draft(), ensure_ascii=False)), look())

    finished = await run_draft(migrated, fake)

    assert finished.status is JobStatus.COMPLETED
    reason = "Il campo «identity.biography» indica un'età sotto i 18 anni. La scheda descrive solo adulti."
    assert reason in generations(fake)[1]["prompt"]
    result = client.get(f"{API}/jobs/{job['id']}").json()["result"]
    assert result["attempts"] == 2
    assert result["card"]["identity"]["biography"] == EXAMPLE_DRAFT["identity"]["biography"]
