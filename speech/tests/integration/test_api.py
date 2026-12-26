"""The HTTP routes with engines that need no model: the answers, the codes, the limits and a caller that leaves."""

import asyncio
import logging
import struct
import threading
import time
from collections.abc import AsyncIterator, Callable, Mapping, MutableMapping
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import pytest
from fastapi import FastAPI

from lyrveil_speech.api import create_app
from lyrveil_speech.errors import EngineFailedError
from lyrveil_speech.look import PICTURE_BYTES, PictureReader, Pixels, Scores
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.speech import MAX_REQUEST_BYTES, Speaker, SpeakRequest
from lyrveil_speech.transcription import Transcriber
from lyrveil_speech.wav import MAX_RECORDING_BYTES, Samples

pytestmark = pytest.mark.anyio

PRIVATE = "una frase segretissima"
PICTURE = bytes([10, 20, 30]) * (PICTURE_BYTES // 3)
SPEAK = {"text": PRIVATE, "language": "it", "voice": "F1", "speed": 1.0, "steps": 8, "seed": 1}


class FakeEars:
    """Answers PRIVATE, or raises `failure`."""

    def __init__(self, failure: Exception | None = None) -> None:
        self._failure = failure

    def run(self, samples: Samples, language: str, over: Callable[[], bool]) -> tuple[str, bool]:
        if self._failure is not None:
            raise self._failure
        return PRIVATE, False

    def close(self) -> None:
        pass


class WaitingEars:
    """Works until it is told to end, for 5 seconds at most."""

    def __init__(self) -> None:
        self.started = threading.Event()
        self.told_to_end = False

    def run(self, samples: Samples, language: str, over: Callable[[], bool]) -> tuple[str, bool]:
        self.started.set()
        end = time.monotonic() + 5
        while time.monotonic() < end and not self.told_to_end:
            self.told_to_end = over()
            time.sleep(0.005)
        raise EngineFailedError("the transcription ended without a text")

    def close(self) -> None:
        pass


class FakeVoice:
    def __init__(self, failure: Exception | None = None) -> None:
        self._failure = failure

    def run(self, request: SpeakRequest, over: Callable[[], bool]) -> tuple[Samples, int]:
        if self._failure is not None:
            raise self._failure
        return np.zeros(4_410, dtype=np.float32), 44_100

    def close(self) -> None:
        pass


class FakeEyes:
    """Answers the first pixel, or raises `failure`."""

    def __init__(self, failure: Exception | None = None) -> None:
        self._failure = failure

    def run(self, pixels: Pixels, over: Callable[[], bool]) -> Scores:
        if self._failure is not None:
            raise self._failure
        pixel: Scores = pixels[0, 0, 0]
        return pixel

    def close(self) -> None:
        pass


def application(
    store: ModelStore,
    ears: FakeEars | WaitingEars | None = None,
    voice: FakeVoice | None = None,
    eyes: FakeEyes | None = None,
) -> FastAPI:
    return create_app(
        store,
        Transcriber(store, lambda _files: ears or FakeEars()),
        Speaker(store, lambda _files: voice or FakeVoice()),
        PictureReader(store, lambda _files: eyes or FakeEyes()),
    )


def client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://speech:8200")


async def test_health_says_which_model_is_there_and_loads_none(empty_store: ModelStore, tmp_path: Path) -> None:
    async with client(application(empty_store)) as http:
        answer = await http.get("/health")
        assert answer.status_code == 200
        assert answer.json() == {"status": "ok", "transcription": "missing", "speech": "missing", "look": "missing"}
        model = tmp_path / "speech" / "tiny-ears" / "model.gguf"
        model.parent.mkdir(parents=True)
        model.write_bytes(b"xxxxx")
        assert (await http.get("/health")).json()["transcription"] == "ready"
        model = tmp_path / "vision" / "tiny-eyes" / "model.onnx"
        model.parent.mkdir(parents=True)
        model.write_bytes(b"xxxxx")
        assert (await http.get("/health")).json() == {
            "status": "ok",
            "transcription": "ready",
            "speech": "missing",
            "look": "ready",
        }


async def test_health_answers_while_a_model_loads(full_store: ModelStore, spoken_recording: bytes) -> None:
    loading, release = threading.Event(), threading.Event()

    def load(_files: Mapping[str, Path]) -> FakeEars:
        loading.set()
        release.wait(5)
        return FakeEars()

    app = create_app(full_store, Transcriber(full_store, load), Speaker(full_store), PictureReader(full_store))
    async with client(app) as http:
        running = asyncio.create_task(http.post("/v1/transcribe?language=it", content=spoken_recording))
        await asyncio.to_thread(loading.wait, 5)
        assert (await http.get("/health")).status_code == 200
        assert not running.done()
        release.set()
        assert (await running).status_code == 200


async def test_a_recording_is_answered_with_its_text(full_store: ModelStore, spoken_recording: bytes) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post("/v1/transcribe?language=it", content=spoken_recording)
    assert answer.status_code == 200
    document = answer.json()
    assert set(document) == {"text", "speech_ms", "truncated"}
    assert (document["text"], document["truncated"]) == (PRIVATE, False)
    assert 990 <= document["speech_ms"] <= 1050


async def test_silence_is_answered_with_an_empty_text(full_store: ModelStore, silent_recording: bytes) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post("/v1/transcribe?language=en", content=silent_recording)
    assert (answer.status_code, answer.json()) == (200, {"text": "", "speech_ms": 0, "truncated": False})


async def test_a_text_is_answered_with_a_wav(full_store: ModelStore) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post("/v1/speak", json=SPEAK)
    assert (answer.status_code, answer.headers["content-type"]) == (200, "audio/wav")
    assert answer.content[:4] == b"RIFF"
    # 44 bytes of header and two for each sample.
    assert len(answer.content) == 44 + 2 * 4_410


async def test_a_picture_is_answered_with_the_scores_as_little_endian_floats(full_store: ModelStore) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post("/v1/look", content=PICTURE)
    assert (answer.status_code, answer.headers["content-type"]) == (200, "application/octet-stream")
    assert answer.content == struct.pack("<3f", 10.0, 20.0, 30.0)


@pytest.mark.parametrize("query", ["", "?language=", "?language=fr", "?language=IT"])
async def test_a_transcription_needs_one_of_the_two_languages(
    full_store: ModelStore, spoken_recording: bytes, query: str
) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post(f"/v1/transcribe{query}", content=spoken_recording)
    assert (answer.status_code, answer.json()) == (400, {"code": "AUDIO_INVALID"})


@pytest.mark.parametrize(
    "recording", [b"", b"no sound", b"\x00" * (MAX_RECORDING_BYTES + 1)], ids=["empty", "text", "too large"]
)
async def test_a_body_that_is_no_recording_is_refused(full_store: ModelStore, recording: bytes) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post("/v1/transcribe?language=it", content=recording)
    assert (answer.status_code, answer.json()) == (400, {"code": "AUDIO_INVALID"})


@pytest.mark.parametrize("body", [b"", b"{}", b" " * (MAX_REQUEST_BYTES + 1)], ids=["empty", "no field", "too large"])
async def test_a_body_that_is_no_text_to_speak_is_refused(full_store: ModelStore, body: bytes) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post("/v1/speak", content=body)
    assert (answer.status_code, answer.json()) == (400, {"code": "TEXT_INVALID"})


@pytest.mark.parametrize("size", [0, PICTURE_BYTES - 1, PICTURE_BYTES + 1])
async def test_a_body_that_is_not_one_picture_is_refused(full_store: ModelStore, size: int) -> None:
    async with client(application(full_store)) as http:
        answer = await http.post("/v1/look", content=bytes(size))
    assert (answer.status_code, answer.json()) == (400, {"code": "PICTURE_INVALID"})


async def test_a_body_that_never_ends_is_refused_after_the_length_of_a_picture(full_store: ModelStore) -> None:
    sent = 0

    async def endless() -> AsyncIterator[bytes]:
        nonlocal sent
        while True:
            sent += 65_536
            yield bytes(65_536)

    async with client(application(full_store)) as http:
        answer = await http.post("/v1/look", content=endless())
    assert (answer.status_code, answer.json()) == (400, {"code": "PICTURE_INVALID"})
    assert sent <= PICTURE_BYTES + 2 * 65_536


async def test_missing_models_are_a_code_for_each_route(empty_store: ModelStore, spoken_recording: bytes) -> None:
    async with client(application(empty_store)) as http:
        heard = await http.post("/v1/transcribe?language=it", content=spoken_recording)
        spoken = await http.post("/v1/speak", json=SPEAK)
        seen = await http.post("/v1/look", content=PICTURE)
    assert (heard.status_code, heard.json()) == (503, {"code": "MODEL_MISSING"})
    assert (spoken.status_code, spoken.json()) == (503, {"code": "MODEL_MISSING"})
    assert (seen.status_code, seen.json()) == (503, {"code": "MODEL_MISSING"})


async def test_neither_an_answer_nor_the_log_quotes_a_failure_or_a_text(
    full_store: ModelStore, spoken_recording: bytes, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    failure = RuntimeError(f"cannot read: {PRIVATE}")
    async with client(application(full_store, FakeEars(failure), FakeVoice(failure), FakeEyes(failure))) as http:
        heard = await http.post("/v1/transcribe?language=it", content=spoken_recording)
        spoken = await http.post("/v1/speak", json=SPEAK)
        refused = await http.post("/v1/speak", json={**SPEAK, "voice": PRIVATE})
        seen = await http.post("/v1/look", content=PICTURE)
    async with client(application(full_store)) as http:
        assert (await http.post("/v1/transcribe?language=it", content=spoken_recording)).json()["text"] == PRIVATE
        assert (await http.post("/v1/speak", json=SPEAK)).status_code == 200
        assert (await http.post("/v1/look", content=PICTURE)).status_code == 200
    assert (heard.status_code, heard.json()) == (500, {"code": "FAILED"})
    assert (spoken.status_code, spoken.json()) == (500, {"code": "FAILED"})
    assert (seen.status_code, seen.json()) == (500, {"code": "FAILED"})
    assert (refused.status_code, refused.json()) == (400, {"code": "TEXT_INVALID"})
    messages = [record.getMessage() for record in caplog.records if record.name.startswith("lyrveil_speech")]
    assert any("FAILED" in message for message in messages)
    assert any("transcribed" in message for message in messages)
    assert any("read a picture" in message for message in messages)
    assert PRIVATE not in caplog.text


async def test_a_caller_that_leaves_ends_the_work(full_store: ModelStore, spoken_recording: bytes) -> None:
    ears = WaitingEars()
    app = application(full_store, ears)
    body_sent = False

    async def receive() -> MutableMapping[str, Any]:
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": spoken_recording, "more_body": False}
        await asyncio.to_thread(ears.started.wait, 5)
        return {"type": "http.disconnect"}

    async def send(_message: MutableMapping[str, Any]) -> None:
        pass

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/v1/transcribe",
        "raw_path": b"/v1/transcribe",
        "query_string": b"language=it",
        "root_path": "",
        "headers": [],
        "client": ("127.0.0.1", 50_000),
        "server": ("speech", 8200),
    }
    await app(scope, receive, send)
    assert ears.told_to_end


async def test_a_caller_that_gives_up_ends_the_work(full_store: ModelStore, spoken_recording: bytes) -> None:
    ears = WaitingEars()
    async with client(application(full_store, ears)) as http:
        running = asyncio.create_task(http.post("/v1/transcribe?language=it", content=spoken_recording))
        await asyncio.to_thread(ears.started.wait, 5)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        end = time.monotonic() + 5
        while not ears.told_to_end:
            assert time.monotonic() < end, "the work never ended"
            await asyncio.sleep(0.01)


async def test_the_application_closes_the_three_workers_when_it_stops(
    full_store: ModelStore, spoken_recording: bytes
) -> None:
    transcriber = Transcriber(full_store, lambda _files: FakeEars())
    speaker = Speaker(full_store, lambda _files: FakeVoice())
    reader = PictureReader(full_store, lambda _files: FakeEyes())
    app = create_app(full_store, transcriber, speaker, reader)
    async with app.router.lifespan_context(app):
        await transcriber.transcribe(spoken_recording, "it", threading.Event())
    with pytest.raises(RuntimeError, match="shutdown"):
        await transcriber.transcribe(spoken_recording, "it", threading.Event())
    with pytest.raises(RuntimeError, match="shutdown"):
        await speaker.speak(SpeakRequest.model_validate(SPEAK), threading.Event())
    with pytest.raises(RuntimeError, match="shutdown"):
        await reader.read(PICTURE, threading.Event())
