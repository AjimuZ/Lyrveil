"""T-VOC-04 (integration level): the voice settings, and `GET /voice` with a speech service there, away or slow."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import anyio
import httpx
import pytest
from sqlalchemy import Engine

from integration.test_reply_streaming import API, APP_URL, DEADLINE_S, FakeRuntime, Leases, opened, running
from lyrveil.api import voice as voice_api
from lyrveil.main import Worker, create_app
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.speech_runtime import (
    SpeakRequest,
    SpeechLanguage,
    SpeechRuntime,
    SpeechState,
    SpeechUnavailableError,
    Transcript,
)
from lyrveil.settings import Settings


class SpeechDouble:
    """A SpeechRuntime that knows only its state: `found` is the answer, None for a service that is not there, and
    `slow` makes it never come."""

    def __init__(self, found: SpeechState | None, *, slow: bool = False) -> None:
        self.found = found
        self.slow = slow

    async def state(self) -> SpeechState:
        if self.slow:
            await anyio.sleep_forever()
        if self.found is None:
            raise SpeechUnavailableError("no service")
        return self.found

    async def transcribe(self, recording: bytes, language: SpeechLanguage) -> Transcript:
        raise NotImplementedError

    async def speak(self, request: SpeakRequest) -> bytes:
        raise NotImplementedError


@asynccontextmanager
async def opened_speech(runtime: SpeechRuntime) -> AsyncIterator[SpeechRuntime]:
    yield runtime


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.mark.anyio
async def test_the_page_knows_which_model_can_work(
    settings: Settings, migrated: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(voice_api, "STATE_TIMEOUT_S", 0.05)
    speech = SpeechDouble(SpeechState(transcription="ready", speech="missing"))
    worker = Worker(
        text_runtime=lambda: opened(FakeRuntime()), leases=Leases(), speech_runtime=lambda: opened_speech(speech)
    )
    with anyio.fail_after(DEADLINE_S):
        async with running(create_app(settings, migrated, worker=worker)) as client:
            expected = {"enabled": True, "replies": "mirror", "transcription_ready": True, "speech_ready": False}
            assert (await client.get(f"{API}/voice")).json() == expected

            changed = {"voice.enabled": False, "voice.replies": "never"}
            patched = (await client.patch(f"{API}/settings", json=changed)).json()
            assert {key: patched[key] for key in changed} == changed
            assert (await client.get(f"{API}/voice")).json() == {**expected, "enabled": False, "replies": "never"}

            speech.found = None
            away = (await client.get(f"{API}/voice")).json()
            assert (away["transcription_ready"], away["speech_ready"]) == (False, False)
            speech.found, speech.slow = SpeechState(transcription="ready", speech="ready"), True
            slow = (await client.get(f"{API}/voice")).json()
            assert (slow["transcription_ready"], slow["speech_ready"]) == (False, False)


@pytest.mark.anyio
async def test_without_a_speech_service_no_model_is_ready(settings: Settings, migrated: Engine) -> None:
    transport = httpx.ASGITransport(app=create_app(settings, migrated))
    async with httpx.AsyncClient(transport=transport, base_url=APP_URL) as client:
        answer = await client.get(f"{API}/voice")
        assert answer.status_code == 200, answer.text
        assert (answer.json()["transcription_ready"], answer.json()["speech_ready"]) == (False, False)
        refused = await client.patch(f"{API}/settings", json={"voice.replies": "always"})
        assert refused.status_code == 422
