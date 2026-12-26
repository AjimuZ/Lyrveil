"""T-CHR-24, integration part (ADR 0116): the routes of the look from a picture, on a migrated database. What they
answer for each kind of picture and of failure, and that they leave nothing behind: no file, no row, no log line.

The model is a fake with the scores of tests/fakes/fake_speech.py, behind the real client or a scripted reader. The
pictures are squares of plain colour made here.
"""

import io
import json
import logging
from collections.abc import Iterator, Sequence
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import anyio
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import Engine, text

from fakes.fake_speech import LOOK, LOOK_OUTPUTS, LOOK_SCORES, FakeSpeech
from fakes.scripted_server import Step
from integration.test_avatars import jpeg_with_metadata, png_header_only
from integration.test_reply_streaming import API, APP_URL, DEADLINE_S, FakeRuntime, Leases, opened, running
from lyrveil.api.look import MAX_LOOK_BODY_BYTES
from lyrveil.logs import configure_logging
from lyrveil.main import Worker, create_app
from lyrveil.media.images import MAX_UPLOAD_BYTES
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.picture_reader import (
    PICTURE_BYTES,
    PictureModelMissingError,
    PictureReaderError,
    PictureReaderState,
)
from lyrveil.ports.speech_runtime import SpeechRuntime
from lyrveil.runtimes.speech import SpeechServiceRuntime
from lyrveil.services import look_reading
from lyrveil.services.look_reading import ReadingState
from lyrveil.settings import Settings

LOOK_URL = f"{API}/look"
NOTHING: dict[str, Any] = {
    "hair": "",
    "eyes": "",
    "face": "",
    "distinctive_marks": "",
    "accessories": "",
    "clothing": "",
    "identity_en": {
        "hair_color": None,
        "hair_length": None,
        "hairstyle": [],
        "eye_color": None,
        "skin": None,
        "face": [],
        "marks": [],
        "accessories": [],
    },
    "usual_outfit_en": [],
}
# What LOOK_SCORES say, in Italian.
SEEN: dict[str, Any] = {
    "people": "one",
    "fields": ["hair", "eyes", "accessories", "clothing"],
    "visual": {
        "hair": "Capelli castani, lunghi, mossi.",
        "eyes": "Occhi marroni.",
        "face": "",
        "distinctive_marks": "",
        "accessories": "Occhiali.",
        "clothing": "Camicia bianca, jeans.",
        "identity_en": {
            "hair_color": "brown hair",
            "hair_length": "long hair",
            "hairstyle": ["wavy hair"],
            "eye_color": "brown eyes",
            "skin": None,
            "face": [],
            "marks": [],
            "accessories": ["glasses"],
        },
        "usual_outfit_en": ["white shirt", "jeans"],
    },
}
# Places in the list of the model that LOOK_SCORES leave at 0.
EXPLICIT, TWO_GIRLS, CHILD = 3, 38, 690


class Reader:
    """A PictureReader that gives `scores`, as pairs of a place and a score, to every picture and keeps the pictures in
    `seen`. With `failure`, every call raises it. With `slow`, the answer about the state never comes."""

    def __init__(self) -> None:
        self.scores: Sequence[tuple[int, float]] = LOOK_SCORES
        self.outputs = LOOK_OUTPUTS
        self.found: PictureReaderState = "ready"
        self.failure: Exception | None = None
        self.slow = False
        self.seen: list[bytes] = []

    async def look_state(self) -> PictureReaderState:
        if self.slow:
            await anyio.sleep_forever()
        if self.failure is not None:
            raise self.failure
        return self.found

    async def read_picture(self, pixels: bytes) -> tuple[float, ...]:
        self.seen.append(pixels)
        if self.failure is not None:
            raise self.failure
        scores = [0.0] * self.outputs
        for place, score in self.scores:
            scores[place] = score
        return tuple(scores)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    yield
    configure_logging("INFO")


@pytest.fixture
def media(tmp_path: Path) -> Path:
    return tmp_path / "data" / "media"


@pytest.fixture
def reader() -> Reader:
    return Reader()


@pytest.fixture
def app(settings: Settings, engine: Engine, media: Path, reader: Reader) -> FastAPI:
    """The application without its worker, so nothing else writes on the database, with `reader` in place of the
    service."""
    upgrade_to_head(engine)
    created = create_app(settings, engine, media_store=MediaStore(media))
    created.state.picture_reader = reader
    return created


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    return TestClient(app, base_url=APP_URL, raise_server_exceptions=False)


def picture(colour: str = "navy") -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (60, 90), colour).save(buffer, "PNG")
    return buffer.getvalue()


def send(
    client: TestClient,
    data: bytes | None = None,
    media_type: str = "image/png",
    *,
    name: str = "foto.png",
    language: str = "it",
) -> Any:
    files = {"picture": (name, picture() if data is None else data, media_type)}
    return client.post(LOOK_URL, files=files, data={"language": language})


def refusal(response: Any) -> tuple[int, str]:
    assert response.headers["content-type"] == "application/problem+json", response.text
    # Every code of these routes has a title of its own.
    assert response.json()["title"] != "Richiesta rifiutata"
    return response.status_code, response.json()["code"]


def stored(engine: Engine, media: Path) -> tuple[dict[str, int], list[Path]]:
    """How many rows each table holds, and every file of the media folder."""
    with engine.connect() as connection:
        tables = connection.execute(text("SELECT name FROM sqlite_master WHERE type = 'table'")).scalars().all()
        rows = {name: connection.execute(text(f'SELECT count(*) FROM "{name}"')).scalar_one() for name in tables}
    return rows, sorted(media.rglob("*"))


@pytest.mark.anyio
async def test_the_model_of_the_speech_service_reads_the_picture(settings: Settings, engine: Engine) -> None:
    upgrade_to_head(engine)
    with FakeSpeech() as fake:

        def speech() -> AbstractAsyncContextManager[SpeechRuntime]:
            return SpeechServiceRuntime(fake.url)

        worker = Worker(text_runtime=lambda: opened(FakeRuntime()), leases=Leases(), speech_runtime=speech)
        app = create_app(settings, engine, worker=worker)
        with anyio.fail_after(DEADLINE_S):
            async with running(app) as client:
                assert (await client.get(LOOK_URL)).json() == {"state": "ready"}
                files = {"picture": ("foto.png", picture(), "image/png")}
                read = await client.post(LOOK_URL, files=files, data={"language": "it"})
                assert (read.status_code, read.json()) == (200, SEEN), read.text
                assert [len(asked.raw) for asked in fake.requests if asked.route == LOOK] == [PICTURE_BYTES]

                fake.look = "missing"
                assert (await client.get(LOOK_URL)).json() == {"state": "missing"}
                files = {"picture": ("foto.png", picture(), "image/png")}
                missing = await client.post(LOOK_URL, files=files, data={"language": "it"})
                assert refusal(missing) == (503, "LOOK_MODEL_MISSING")

                fake.look = "ready"
                fake.script(LOOK.key, Step(status=500, body={"code": "FAILED"}))
                files = {"picture": ("foto.png", picture(), "image/png")}
                failed = await client.post(LOOK_URL, files=files, data={"language": "it"})
                assert refusal(failed) == (503, "LOOK_UNAVAILABLE")
        # The client of the service is closed with the application.
        assert app.state.picture_reader is None


def test_the_texts_follow_the_language_and_the_tags_stay_english(client: TestClient) -> None:
    english = send(client, language="en").json()
    assert english["fields"] == SEEN["fields"]
    assert english["visual"]["hair"] == "Long, wavy brown hair."
    assert english["visual"]["clothing"] == "White shirt, jeans."
    for tags in ("identity_en", "usual_outfit_en"):
        assert english["visual"][tags] == SEEN["visual"][tags]


def test_a_card_accepts_what_a_picture_proposes(client: TestClient) -> None:
    visual = send(client).json()["visual"]
    card = {"identity": {"first_name": "Alba", "age": 30}, "visual": visual}
    created = client.post(f"{API}/characters", json=card)
    assert created.status_code == 201, created.text
    kept = client.get(f"{API}/characters/{created.json()['id']}").json()["card"]["visual"]
    assert {name: kept[name] for name in ("hair", "eyes", "clothing", "usual_outfit_en")} == {
        name: visual[name] for name in ("hair", "eyes", "clothing", "usual_outfit_en")
    }
    assert visual["identity_en"].items() <= kept["identity_en"].items()


@pytest.mark.parametrize(
    ("scores", "people"),
    [
        (((0, 0.9), (20, 0.9)), "none"),
        (((0, 0.9), (4, 0.9), (TWO_GIRLS, 0.9), (20, 0.9)), "several"),
        (((0, 0.9), (4, 0.9)), "one"),
    ],
    ids=["nobody", "two people", "nothing read"],
)
def test_a_picture_that_proposes_nothing_is_an_answer(
    client: TestClient, reader: Reader, scores: Sequence[tuple[int, float]], people: str
) -> None:
    reader.scores = scores
    answer = send(client)
    assert answer.status_code == 200
    assert answer.json() == {"people": people, "fields": [], "visual": NOTHING}


def test_a_refused_picture_does_not_say_why(client: TestClient, reader: Reader) -> None:
    reader.scores = (*LOOK_SCORES, (CHILD, 0.27))
    child = send(client)
    reader.scores = (*LOOK_SCORES, (EXPLICIT, 0.95))
    explicit = send(client)
    assert refusal(child) == refusal(explicit) == (422, "LOOK_PICTURE_REFUSED")
    assert child.json() == explicit.json()
    assert child.json()["detail"] == "Questa immagine non si può usare per un personaggio. Scegline un'altra."


@pytest.mark.parametrize(
    ("data", "media_type", "expected"),
    [
        (b"<svg xmlns='http://www.w3.org/2000/svg'></svg>", "image/svg+xml", (415, "UNSUPPORTED_MEDIA")),
        (b"GIF89a" + b"\x00" * 64, "image/gif", (415, "UNSUPPORTED_MEDIA")),
        (b"\x89PNG\r\n\x1a\n" + b"no picture", "image/png", (415, "UNSUPPORTED_MEDIA")),
        (picture(), "image/jpeg", (415, "UNSUPPORTED_MEDIA")),
        (png_header_only(8193, 10), "image/png", (413, "PAYLOAD_TOO_LARGE")),
        (picture() + bytes(MAX_UPLOAD_BYTES), "image/png", (413, "PAYLOAD_TOO_LARGE")),
        (bytes(MAX_LOOK_BODY_BYTES), "image/png", (413, "PAYLOAD_TOO_LARGE")),
    ],
    ids=["svg", "gif", "broken", "another type", "too many pixels", "too large", "body too large"],
)
def test_a_file_that_is_no_accepted_picture_never_reaches_the_model(
    client: TestClient, app: FastAPI, reader: Reader, data: bytes, media_type: str, expected: tuple[int, str]
) -> None:
    assert refusal(send(client, data, media_type)) == expected
    assert reader.seen == []
    # The reason is the same when there is no service at all.
    app.state.picture_reader = None
    assert refusal(send(client, data, media_type)) == expected


def test_an_incomplete_form_is_refused(client: TestClient, reader: Reader) -> None:
    file = {"picture": ("foto.png", picture(), "image/png")}
    answers = [
        send(client, language="fr"),
        client.post(LOOK_URL, files=file),
        client.post(LOOK_URL, files={"file": file["picture"]}, data={"language": "it"}),
        client.post(LOOK_URL, files=file, data={"language": "it", "other": "x"}),
        client.post(LOOK_URL, data={"language": "it", "picture": "foto.png"}),
        client.post(LOOK_URL, json={"language": "it"}),
        client.post(LOOK_URL),
    ]
    assert [refusal(answer) for answer in answers] == [(422, "VALIDATION_ERROR")] * len(answers)
    assert reader.seen == []


@pytest.mark.parametrize(
    ("failure", "code"),
    [
        (PictureReaderError("no service"), "LOOK_UNAVAILABLE"),
        (PictureModelMissingError("no model"), "LOOK_MODEL_MISSING"),
    ],
    ids=["away", "missing"],
)
def test_a_picture_that_nobody_read_says_what_can_help(
    client: TestClient, reader: Reader, failure: Exception, code: str
) -> None:
    reader.failure = failure
    assert refusal(send(client)) == (503, code)


def test_the_scores_of_another_model_are_not_read(client: TestClient, reader: Reader) -> None:
    reader.outputs = LOOK_OUTPUTS + 1
    assert refusal(send(client)) == (503, "LOOK_UNAVAILABLE")


def test_the_page_knows_whether_a_picture_can_be_read_and_what_can_help(
    client: TestClient, app: FastAPI, reader: Reader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(look_reading, "STATE_TIMEOUT_S", 0.05)

    def answers(state: ReadingState) -> bool:
        answer = client.get(LOOK_URL)
        assert (answer.status_code, answer.headers["cache-control"]) == (200, "no-store")
        return bool(answer.json() == {"state": state})

    assert answers("ready")
    reader.found = "missing"
    assert answers("missing")
    reader.found, reader.failure = "ready", PictureModelMissingError("no model")
    assert answers("missing")
    reader.failure = PictureReaderError("no service")
    assert answers("unavailable")
    reader.failure, reader.slow = None, True
    assert answers("unavailable")
    app.state.picture_reader = None
    assert answers("unavailable")
    assert refusal(send(client)) == (503, "LOOK_UNAVAILABLE")


def test_nothing_of_a_picture_is_kept(client: TestClient, reader: Reader, engine: Engine, media: Path) -> None:
    before = stored(engine, media)
    answer = send(client)
    assert (answer.status_code, answer.headers["cache-control"]) == (200, "no-store")
    reader.scores = ((EXPLICIT, 0.95),)
    assert send(client).status_code == 422
    reader.failure = PictureReaderError("no service")
    assert send(client).status_code == 503
    assert stored(engine, media) == before


def test_no_log_line_tells_what_a_picture_showed(client: TestClient, reader: Reader) -> None:
    buffer = io.StringIO()
    configure_logging("DEBUG", buffer)
    photo = jpeg_with_metadata()
    assert send(client, photo, "image/jpeg", name="nonna-al-mare.jpg").status_code == 200
    reader.scores = (*LOOK_SCORES, (CHILD, 0.27))
    assert send(client, photo, "image/jpeg", name="nonna-al-mare.jpg").status_code == 422
    reader.failure = RuntimeError("brown hair 0.93")
    assert send(client, photo, "image/jpeg", name="nonna-al-mare.jpg").status_code == 500

    assert logging.getLogger().isEnabledFor(logging.DEBUG)
    lines = [json.loads(line) for line in buffer.getvalue().splitlines()]
    # Without its time, whose digits can look like a score.
    output = "\n".join(str({name: value for name, value in line.items() if name != "ts"}) for line in lines)
    # The test client logs its requests, so what the log holds was really looked at.
    assert output.count(LOOK_URL) == 3
    for secret in ("Via Roma", "nonna", "brown", "castani", "glasses", "0.93", "0.27", "LOOK_PICTURE_REFUSED"):
        assert secret not in output, secret
