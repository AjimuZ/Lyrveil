"""T-VOC-03: lyrveil/runtimes/speech.py against tests/fakes/fake_speech.py over real HTTP, and its scope. T-CHR-23: the
same for the pictures."""

import ast
import re
import struct
from collections.abc import Iterator
from pathlib import Path
from typing import get_args

import pytest

from fakes.fake_speech import (
    HEALTH,
    LOOK,
    LOOK_OUTPUTS,
    LOOK_SCORES,
    RECORDING_RATE,
    SPEAK,
    SPOKEN_RATE,
    TRANSCRIBE,
    FakeSpeech,
    wav,
)
from fakes.scripted_server import Reply, Route, Step, refuses_connections, wait_for
from lyrveil.ports.picture_reader import PICTURE_BYTES, PictureModelMissingError, PictureReader, PictureReaderError
from lyrveil.ports.speech_runtime import (
    SpeakRequest,
    SpeechFailedError,
    SpeechLanguage,
    SpeechModelMissingError,
    SpeechRefusedError,
    SpeechResponseInvalidError,
    SpeechRuntime,
    SpeechRuntimeError,
    SpeechState,
    SpeechTimeoutError,
    SpeechUnavailableError,
    SpeechVoice,
    Transcript,
)
from lyrveil.runtimes import speech
from lyrveil.runtimes.speech import ENDPOINTS, LOOK_TIMEOUT_S, SpeechServiceRuntime

CONTRACT_NAME = "runtime-contracts.md"
ENDPOINT_ROW = re.compile(r"^\| `(GET|POST|WS) ([^`\s]+)` \|")
CODE_ROW = re.compile(r"^\| `([A-Z_]+)` \| (\d{3}) \|")
RECORDING = wav(b"\x00\x10" * (2 * RECORDING_RATE), RECORDING_RATE)
SILENCE = wav(b"\0\0" * (2 * RECORDING_RATE), RECORDING_RATE)
PICTURE = bytes([10, 20, 30]) * (PICTURE_BYTES // 3)
SECRET = "un segreto da non scrivere"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def fake() -> Iterator[FakeSpeech]:
    with FakeSpeech() as running:
        yield running


def request(text: str = "Ciao.", language: SpeechLanguage = "it", voice: SpeechVoice = "F1") -> SpeakRequest:
    return SpeakRequest(text=text, language=language, voice=voice, speed=1.0, steps=8, seed=7)


async def call(runtime: SpeechRuntime, route: Route) -> object:
    """Runs the adapter method that requests `route`."""
    if route == HEALTH:
        return await runtime.state()
    if route == TRANSCRIBE:
        return await runtime.transcribe(RECORDING, "it")
    return await runtime.speak(request(SECRET))


def contract_section() -> list[str]:
    """Returns the lines of the `## Speech service` part of the contract page: in the repository's docs/, or in
    /app/docs in the test image."""
    here = Path(__file__).resolve()
    pages = [here.parents[3] / "docs" / CONTRACT_NAME, here.parents[2] / "docs" / CONTRACT_NAME]
    page = next(candidate for candidate in pages if candidate.is_file()).read_text(encoding="utf-8")
    return page.split("\n## Speech service\n")[1].split("\n## ")[0].splitlines()


def documented_endpoints() -> set[tuple[str, str]]:
    rows = [match for line in contract_section() if (match := ENDPOINT_ROW.match(line))]
    return {(match.group(1), match.group(2).split("?")[0]) for match in rows}


def documented_codes() -> dict[str, int]:
    return {match.group(1): int(match.group(2)) for line in contract_section() if (match := CODE_ROW.match(line))}


def test_the_adapter_calls_exactly_the_documented_endpoints() -> None:
    documented = documented_endpoints()
    assert len(documented) == 4, "the table format of the contract page changed"
    assert documented == ENDPOINTS
    source = ast.parse(Path(speech.__file__).read_text(encoding="utf-8"))
    constants = [node.value for node in ast.walk(source) if isinstance(node, ast.Constant)]
    paths = {value for value in constants if isinstance(value, str) and value.startswith("/")}
    assert paths == {path for _, path in documented}


@pytest.mark.anyio
async def test_the_state_says_which_models_are_there(fake: FakeSpeech) -> None:
    fake.speech = "missing"
    async with SpeechServiceRuntime(fake.url) as runtime:
        assert await runtime.state() == SpeechState(transcription="ready", speech="missing")


@pytest.mark.anyio
async def test_a_recording_becomes_its_text(fake: FakeSpeech) -> None:
    async with SpeechServiceRuntime(fake.url) as runtime:
        assert await runtime.transcribe(RECORDING, "it") == Transcript("Ciao, sono qui.", 2000, truncated=False)
        assert await runtime.transcribe(SILENCE, "en") == Transcript("", 0, truncated=False)
        fake.script(TRANSCRIBE.key, Step(body={"text": "a metà", "speech_ms": 900, "truncated": True}))
        assert await runtime.transcribe(RECORDING, "it") == Transcript("a metà", 900, truncated=True)
    assert [sent.query for sent in fake.requests[:2]] == [{"language": ["it"]}, {"language": ["en"]}]
    assert fake.requests[0].raw == RECORDING


@pytest.mark.anyio
async def test_a_text_becomes_a_sound(fake: FakeSpeech) -> None:
    async with SpeechServiceRuntime(fake.url) as runtime:
        sound = await runtime.speak(request("Ciao, sono qui."))
    assert sound.startswith(b"RIFF")
    assert len(sound) > SPOKEN_RATE
    assert fake.requests[0].body == {
        "text": "Ciao, sono qui.",
        "language": "it",
        "voice": "F1",
        "speed": 1.0,
        "steps": 8,
        "seed": 7,
    }


@pytest.mark.anyio
async def test_every_voice_and_language_of_the_port_is_one_of_the_service(fake: FakeSpeech) -> None:
    voices: tuple[SpeechVoice, ...] = get_args(SpeechVoice)
    languages: tuple[SpeechLanguage, ...] = get_args(SpeechLanguage)
    assert len(voices) == 10
    async with SpeechServiceRuntime(fake.url) as runtime:
        for voice in voices:
            assert await runtime.speak(request(voice=voice))
        for language in languages:
            assert await runtime.speak(request(language=language))
            assert await runtime.transcribe(RECORDING, language)


@pytest.mark.anyio
async def test_each_documented_code_has_its_error(fake: FakeSpeech) -> None:
    expected: dict[str, tuple[type[SpeechRuntimeError], str]] = {
        "AUDIO_INVALID": (SpeechRefusedError, "SPEECH_FAILED"),
        "TEXT_INVALID": (SpeechRefusedError, "SPEECH_FAILED"),
        "PICTURE_INVALID": (SpeechRefusedError, "SPEECH_FAILED"),
        "MODEL_MISSING": (SpeechModelMissingError, "SPEECH_MODEL_MISSING"),
        "FAILED": (SpeechFailedError, "SPEECH_FAILED"),
    }
    documented = documented_codes()
    assert documented.keys() == expected.keys()
    async with SpeechServiceRuntime(fake.url) as runtime:
        for code, status in documented.items():
            fake.script(SPEAK.key, Step(status=status, body={"code": code}))
            with pytest.raises(SpeechRuntimeError) as raised:
                await runtime.speak(request(SECRET))
            assert (type(raised.value), raised.value.code) == expected[code]
            assert SECRET not in str(raised.value)


@pytest.mark.anyio
@pytest.mark.parametrize("route", [HEALTH, TRANSCRIBE, SPEAK], ids=["state", "transcribe", "speak"])
@pytest.mark.parametrize(
    ("step", "error"),
    [
        (Step(action="invalid_json"), SpeechResponseInvalidError),
        (Step(body=["a", "list"]), SpeechResponseInvalidError),
        (Step(body={"status": "ok", "transcription": "maybe", "speech": "ready"}), SpeechResponseInvalidError),
        (Step(body={"text": "Ciao", "speech_ms": True, "truncated": False}), SpeechResponseInvalidError),
        (Step(status=502, body={"detail": "Bad Gateway"}), SpeechUnavailableError),
        (Step(status=500, body={"code": "SOMETHING_ELSE"}), SpeechUnavailableError),
        (Step(status=307, body={}), SpeechUnavailableError),
        (Step(action="crash"), SpeechUnavailableError),
    ],
    ids=["cut", "list", "state", "count", "status", "code", "redirect", "crash"],
)
async def test_any_other_answer_means_that_the_service_is_unavailable(
    route: Route, step: Step, error: type[SpeechRuntimeError]
) -> None:
    with FakeSpeech() as fake:
        fake.script(route.key, step)
        async with SpeechServiceRuntime(fake.url) as runtime:
            with pytest.raises(error) as raised:
                await call(runtime, route)
    assert type(raised.value) is error
    assert raised.value.code == "SPEECH_UNAVAILABLE"


@pytest.mark.anyio
async def test_a_service_that_is_not_there_is_unavailable() -> None:
    with FakeSpeech() as fake:
        fake.stop()
        assert wait_for(lambda: refuses_connections(fake.port))
        async with SpeechServiceRuntime(fake.url) as runtime:
            for route in (HEALTH, TRANSCRIBE, SPEAK):
                with pytest.raises(SpeechUnavailableError):
                    await call(runtime, route)


@pytest.mark.anyio
@pytest.mark.parametrize("route", [TRANSCRIBE, SPEAK], ids=["transcribe", "speak"])
async def test_a_run_that_never_answers_ends_with_a_timeout(fake: FakeSpeech, route: Route) -> None:
    fake.script(route.key, Step(delay_s=30))
    async with SpeechServiceRuntime(fake.url, total_timeout_s=0.2) as runtime:
        with pytest.raises(SpeechTimeoutError) as raised:
            await call(runtime, route)
    assert raised.value.code == "SPEECH_TIMEOUT"


@pytest.mark.anyio
async def test_the_state_never_waits_as_long_as_a_run(fake: FakeSpeech) -> None:
    fake.script(HEALTH.key, Step(delay_s=30))
    async with SpeechServiceRuntime(fake.url, request_timeout_s=0.2) as runtime:
        with pytest.raises(SpeechUnavailableError):
            await runtime.state()


async def look_up(reader: PictureReader, route: Route) -> object:
    """Runs the method of the picture port that requests `route`."""
    return await (reader.look_state() if route == HEALTH else reader.read_picture(PICTURE))


@pytest.mark.anyio
async def test_the_state_of_the_picture_model_is_its_own(fake: FakeSpeech) -> None:
    fake.speech = fake.transcription = "missing"
    async with SpeechServiceRuntime(fake.url) as runtime:
        assert await runtime.look_state() == "ready"
        fake.look = "missing"
        assert await runtime.look_state() == "missing"
        # The answer of an image from before this model.
        fake.script(HEALTH.key, Step(body={"status": "ok", "transcription": "ready", "speech": "ready"}))
        assert await runtime.look_state() == "missing"
        # The voice messages do not depend on what the service says of the pictures.
        fake.script(HEALTH.key, Step(body={"status": "ok", "transcription": "ready", "speech": "ready", "look": "?"}))
        assert await runtime.state() == SpeechState(transcription="ready", speech="ready")


@pytest.mark.anyio
async def test_a_picture_becomes_the_scores_in_the_order_of_the_model(fake: FakeSpeech) -> None:
    async with SpeechServiceRuntime(fake.url) as runtime:
        scores = await runtime.read_picture(PICTURE)
    assert len(scores) == LOOK_OUTPUTS
    assert {place: score for place, score in enumerate(scores) if score} == pytest.approx(dict(LOOK_SCORES), rel=1e-6)
    assert fake.requests[0].raw == PICTURE


@pytest.mark.anyio
async def test_a_missing_picture_model_has_its_own_error(fake: FakeSpeech) -> None:
    fake.look = "missing"
    async with SpeechServiceRuntime(fake.url) as runtime:
        with pytest.raises(PictureModelMissingError) as raised:
            await runtime.read_picture(PICTURE)
    assert raised.value.code == "LOOK_MODEL_MISSING"


@pytest.mark.anyio
@pytest.mark.parametrize("route", [HEALTH, LOOK], ids=["state", "read"])
@pytest.mark.parametrize(
    "step",
    [
        Step(action="invalid_json"),
        Step(body=["a", "list"]),
        Step(body={"status": "ok", "transcription": "ready", "speech": "ready", "look": "maybe"}),
        Step(status=400, body={"code": "PICTURE_INVALID"}),
        Step(status=500, body={"code": "FAILED"}),
        Step(status=502, body={"detail": "Bad Gateway"}),
        Step(action="crash"),
    ],
    ids=["cut", "list", "state", "refused", "failed", "status", "crash"],
)
async def test_any_other_answer_means_that_no_picture_can_be_read(route: Route, step: Step) -> None:
    with FakeSpeech() as fake:
        fake.script(route.key, step)
        async with SpeechServiceRuntime(fake.url) as runtime:
            with pytest.raises(PictureReaderError) as raised:
                await look_up(runtime, route)
    assert type(raised.value) is PictureReaderError
    assert raised.value.code == "LOOK_UNAVAILABLE"


@pytest.mark.anyio
@pytest.mark.parametrize(
    "body",
    [b"", b"\0" * 5, struct.pack("<2f", 0.5, float("nan")), struct.pack("<2f", float("inf"), 0.5)],
    ids=["nothing", "not whole numbers", "nan", "infinite"],
)
async def test_scores_that_are_no_numbers_are_refused(
    fake: FakeSpeech, monkeypatch: pytest.MonkeyPatch, body: bytes
) -> None:
    reply = Reply(200, [body], "application/octet-stream")
    monkeypatch.setattr(fake, "build", lambda _request, _step: reply)
    async with SpeechServiceRuntime(fake.url) as runtime:
        with pytest.raises(PictureReaderError):
            await runtime.read_picture(PICTURE)


def test_the_backend_gives_up_on_a_picture_before_nginx_does() -> None:
    # nginx waits 60 s for an answer of the API, since frontend/nginx.conf names no other time for it. The rest is for
    # the picture, which is decoded first.
    assert LOOK_TIMEOUT_S == 55


@pytest.mark.anyio
async def test_a_reading_that_never_answers_ends_with_an_error(fake: FakeSpeech) -> None:
    fake.script(LOOK.key, Step(delay_s=30))
    async with SpeechServiceRuntime(fake.url, look_timeout_s=0.2) as runtime:
        with pytest.raises(PictureReaderError) as raised:
            await runtime.read_picture(PICTURE)
    assert raised.value.code == "LOOK_UNAVAILABLE"


@pytest.mark.anyio
async def test_a_service_that_is_not_there_reads_no_picture() -> None:
    with FakeSpeech() as fake:
        fake.stop()
        assert wait_for(lambda: refuses_connections(fake.port))
        async with SpeechServiceRuntime(fake.url) as runtime:
            for route in (HEALTH, LOOK):
                with pytest.raises(PictureReaderError):
                    await look_up(runtime, route)
