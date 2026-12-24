"""Tests of tests/fakes/fake_speech.py: each route of the contract, its codes and each scripted behavior, over HTTP."""

import io
import json
import wave
from collections.abc import Iterator

import httpx
import pytest

from fakes.fake_speech import HEALTH, RECORDING_RATE, SPEAK, SPOKEN_RATE, TRANSCRIBE, FakeSpeech, wav
from fakes.scripted_server import Step, refuses_connections, wait_for

REQUEST = {"text": "Ciao, sono qui.", "language": "it", "voice": "F1", "speed": 1.0, "steps": 8, "seed": 7}


@pytest.fixture
def fake() -> Iterator[FakeSpeech]:
    with FakeSpeech() as running:
        yield running


def recording(seconds: float = 2.0, sample: bytes = b"\x00\x10", rate: int = RECORDING_RATE) -> bytes:
    return wav(sample * int(seconds * rate), rate)


def transcribe(fake: FakeSpeech, body: bytes, language: str = "it") -> httpx.Response:
    return httpx.post(f"{fake.url}{TRANSCRIBE.pattern}", params={"language": language}, content=body)


def speak(fake: FakeSpeech, **changes: object) -> httpx.Response:
    return httpx.post(f"{fake.url}{SPEAK.pattern}", json=REQUEST | changes)


def seconds_of(sound: bytes) -> float:
    with wave.open(io.BytesIO(sound), "rb") as reader:
        assert (reader.getnchannels(), reader.getsampwidth(), reader.getframerate()) == (1, 2, SPOKEN_RATE)
        return reader.getnframes() / SPOKEN_RATE


def test_health_reports_the_state_of_each_model(fake: FakeSpeech) -> None:
    fake.speech = "missing"
    answer = httpx.get(f"{fake.url}{HEALTH.pattern}")
    assert (answer.status_code, answer.json()) == (
        200,
        {"status": "ok", "transcription": "ready", "speech": "missing"},
    )


def test_a_recording_becomes_the_transcript_and_a_silent_one_becomes_nothing(fake: FakeSpeech) -> None:
    fake.transcript = "Buongiorno."
    assert transcribe(fake, recording()).json() == {"text": "Buongiorno.", "speech_ms": 2000, "truncated": False}
    silent = transcribe(fake, recording(sample=b"\0\0"))
    assert (silent.status_code, silent.json()) == (200, {"text": "", "speech_ms": 0, "truncated": False})


@pytest.mark.parametrize(
    ("body", "language"),
    [
        (b"not a sound", "it"),
        (recording(seconds=0.5), "it"),
        (recording(seconds=181), "it"),
        (recording(rate=44_100), "it"),
        (recording(), "fr"),
    ],
    ids=["no WAV", "too short", "too long", "another rate", "another language"],
)
def test_a_recording_outside_the_contract_is_refused(fake: FakeSpeech, body: bytes, language: str) -> None:
    answer = transcribe(fake, body, language)
    assert (answer.status_code, answer.json()) == (400, {"code": "AUDIO_INVALID"})


def test_a_text_becomes_a_sound_that_is_longer_for_a_longer_text_and_a_slower_voice(fake: FakeSpeech) -> None:
    answer = speak(fake)
    assert (answer.status_code, answer.headers["Content-Type"]) == (200, "audio/wav")
    length = seconds_of(answer.content)
    assert length > 0.5
    assert seconds_of(speak(fake, speed=0.5).content) == pytest.approx(2 * length, rel=0.05)
    assert seconds_of(speak(fake, text="Ciao, sono qui. " * 4).content) > 3 * length


@pytest.mark.parametrize(
    "changes",
    [
        {"text": ""},
        {"text": "..."},
        {"text": "a" * 901},
        {"text": "Ciao\a"},
        {"language": "fr"},
        {"voice": "F6"},
        {"speed": 2.5},
        {"speed": True},
        {"steps": 1},
        {"seed": -1},
        {"reference": "a voice"},
    ],
)
def test_a_request_outside_the_contract_is_refused(fake: FakeSpeech, changes: dict[str, object]) -> None:
    answer = speak(fake, **changes)
    assert (answer.status_code, answer.json()) == (400, {"code": "TEXT_INVALID"})


def test_a_text_of_more_lines_is_spoken(fake: FakeSpeech) -> None:
    assert speak(fake, text="Ciao.\n\tSono qui.").status_code == 200


def test_a_missing_model_refuses_its_own_route_only(fake: FakeSpeech) -> None:
    fake.transcription = "missing"
    answer = transcribe(fake, recording())
    assert (answer.status_code, answer.json()) == (503, {"code": "MODEL_MISSING"})
    assert speak(fake).status_code == 200


def test_the_scripted_steps_answer_once_each(fake: FakeSpeech) -> None:
    fake.script(
        TRANSCRIBE.key,
        Step(action="oom"),
        Step(body={"text": "a metà", "speech_ms": 900, "truncated": True}),
        Step(action="invalid_json"),
    )
    failed = transcribe(fake, recording())
    assert (failed.status_code, failed.json()) == (500, {"code": "FAILED"})
    assert transcribe(fake, recording()).json()["truncated"] is True
    with pytest.raises(json.JSONDecodeError):
        transcribe(fake, recording()).json()
    assert transcribe(fake, recording()).json()["text"] == fake.transcript


def test_a_crash_drops_the_connection_and_stops_the_fake() -> None:
    with FakeSpeech() as fake:
        fake.script(SPEAK.key, Step(action="crash"))
        with pytest.raises(httpx.TransportError):
            speak(fake)
        assert wait_for(lambda: fake.crashed and refuses_connections(fake.port))
