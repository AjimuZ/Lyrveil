"""The request to speak, Speaker and the adapter of sherpa-onnx. The package is a stand-in here: test_engine_packages.py
holds the calls to the real one."""

import io
import json
import sys
import threading
import wave
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pytest

from lyrveil_speech.errors import EngineFailedError, ModelMissingError, TextInvalidError
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.speech import (
    FILES,
    MAX_REQUEST_BYTES,
    MAX_TEXT,
    VOICES,
    Speaker,
    SpeakRequest,
    SupertonicEngine,
    parse_request,
)
from lyrveil_speech.wav import Samples
from lyrveil_speech.worker import THREADS

VALID: dict[str, Any] = {"text": "Ciao", "language": "it", "voice": "F2", "speed": 1.05, "steps": 8, "seed": 7}


def body(**changes: object) -> bytes:
    return json.dumps({**VALID, **changes}).encode()


def request(**changes: object) -> SpeakRequest:
    return parse_request(body(**changes))


def test_a_valid_request_is_read_and_its_spaces_are_single() -> None:
    assert request(text="  Ciao,\n come\tstai? ").text == "Ciao, come stai?"
    assert request(speed=1).speed == 1.0


@pytest.mark.parametrize("changes", [{"text": "a" * MAX_TEXT}, {"text": "7"}, {"voice": "M5"}, {"language": "en"}])
def test_the_limits_themselves_are_accepted(changes: dict[str, object]) -> None:
    request(**changes)


@pytest.mark.parametrize(
    "changes",
    [
        {"text": ""},
        {"text": "a" * (MAX_TEXT + 1)},
        {"text": "... !?"},
        {"text": "ciao\u0000"},
        {"text": 7},
        {"language": "fr"},
        {"voice": "F6"},
        {"voice": "/data/voice.wav"},
        {"speed": 0.4},
        {"speed": 2.1},
        {"speed": "1"},
        {"steps": 1},
        {"steps": 17},
        {"steps": 2.5},
        {"seed": -1},
        {"seed": 2**31},
        {"reference_audio": "AAAA"},
    ],
    ids=lambda changes: "-".join(changes),
)
def test_a_request_outside_the_limits_is_refused(changes: dict[str, object]) -> None:
    with pytest.raises(TextInvalidError):
        request(**changes)


@pytest.mark.parametrize("missing", sorted(VALID))
def test_every_field_is_required(missing: str) -> None:
    data = json.dumps({name: value for name, value in VALID.items() if name != missing}).encode()
    with pytest.raises(TextInvalidError, match=missing):
        parse_request(data)


@pytest.mark.parametrize("data", [b"", b"[]", b"ciao", b"\xff"])
def test_a_body_that_is_no_request_is_refused(data: bytes) -> None:
    with pytest.raises(TextInvalidError):
        parse_request(data)


def test_a_refusal_names_the_field_and_never_quotes_the_request() -> None:
    with pytest.raises(TextInvalidError) as raised:
        parse_request(body(voice="a private sentence", **{"another private sentence": 1}))
    assert str(raised.value) == "the request is not valid: voice"


def test_the_longest_text_fits_in_a_request_with_every_character_escaped() -> None:
    # 12 bytes for each character outside the first Unicode plane, such as an emoji.
    assert len(body(text="\U0001f600" * MAX_TEXT)) <= MAX_REQUEST_BYTES


def test_a_voice_is_a_name_and_no_field_takes_a_sample() -> None:
    # R-VOC-06: nobody can be imitated, because a request has no place for a recording of a voice.
    assert set(SpeakRequest.model_fields) == {"text", "language", "voice", "speed", "steps", "seed"}
    assert VOICES == ("F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5")


class GenerationConfig:
    """Like the real one: `extra` gives a copy, so a change to the copy is lost."""

    def __init__(self) -> None:
        self.sid = 0
        self.num_steps = 5
        self.speed = 1.0
        self._extra: dict[str, str] = {}

    @property
    def extra(self) -> dict[str, str]:
        return dict(self._extra)

    @extra.setter
    def extra(self, value: dict[str, str]) -> None:
        self._extra = dict(value)


class StubPackage(ModuleType):
    """The part of sherpa_onnx that the adapter uses. A run gives `parts` to the callback, until it returns 0."""

    def __init__(self) -> None:
        super().__init__("sherpa_onnx")
        self.files_are_valid = True
        self.speakers = len(VOICES)
        self.parts: list[Samples] = [np.full(10, 0.5, dtype=np.float32), np.full(5, 0.25, dtype=np.float32)]
        self.configs: list[SimpleNamespace] = []
        self.runs: list[tuple[str, GenerationConfig]] = []
        self.parts_given = 0
        self.GenerationConfig = GenerationConfig
        self.OfflineTtsSupertonicModelConfig = SimpleNamespace
        self.OfflineTtsModelConfig = SimpleNamespace
        package = self

        class OfflineTtsConfig(SimpleNamespace):
            def validate(self) -> bool:
                return package.files_are_valid

        class OfflineTts:
            sample_rate = 100

            def __init__(self, config: OfflineTtsConfig) -> None:
                package.configs.append(config)
                self.num_speakers = package.speakers

            def generate(self, text: str, config: GenerationConfig, callback: Callable[[Samples, float], int]) -> None:
                package.runs.append((text, config))
                for part in package.parts:
                    package.parts_given += 1
                    if callback(part, 0.5) == 0:
                        return

        self.OfflineTtsConfig = OfflineTtsConfig
        self.OfflineTts = OfflineTts


@pytest.fixture
def package(monkeypatch: pytest.MonkeyPatch) -> StubPackage:
    stub = StubPackage()
    monkeypatch.setitem(sys.modules, "sherpa_onnx", stub)
    return stub


@pytest.fixture
def files() -> dict[str, Path]:
    return {name: Path("voice") / name for name in FILES.values()}


def never() -> bool:
    return False


def always() -> bool:
    return True


def test_the_engine_gets_the_seven_files_and_the_processor(package: StubPackage, files: dict[str, Path]) -> None:
    SupertonicEngine(files)
    (config,) = package.configs
    assert vars(config.model.supertonic) == {argument: str(files[name]) for argument, name in FILES.items()}
    assert (config.model.num_threads, config.model.provider, config.model.debug) == (THREADS, "cpu", False)


def test_files_the_engine_refuses_are_a_failure(package: StubPackage, files: dict[str, Path]) -> None:
    package.files_are_valid = False
    with pytest.raises(EngineFailedError):
        SupertonicEngine(files)
    assert package.configs == []


def test_a_voice_file_with_another_number_of_voices_is_a_failure(package: StubPackage, files: dict[str, Path]) -> None:
    package.speakers = 9
    with pytest.raises(EngineFailedError):
        SupertonicEngine(files)


def test_a_run_gives_the_voice_the_language_and_the_seed(package: StubPackage, files: dict[str, Path]) -> None:
    samples, rate = SupertonicEngine(files).run(request(voice="M1", speed=1.2, steps=12, seed=9), never)
    ((text, config),) = package.runs
    assert text == "Ciao"
    assert (config.sid, config.speed, config.num_steps) == (5, 1.2, 12)
    assert config.extra == {"lang": "it", "seed": "9"}
    assert rate == 100
    # Two parts with 0.3 seconds of silence between them.
    assert samples.tolist() == [0.5] * 10 + [0.0] * 30 + [0.25] * 5


def test_a_run_that_must_end_stops_after_the_part_in_progress(package: StubPackage, files: dict[str, Path]) -> None:
    with pytest.raises(EngineFailedError):
        SupertonicEngine(files).run(request(), always)
    assert package.parts_given == 1


class FakeEngine:
    def __init__(self, samples: Samples) -> None:
        self._samples = samples

    def run(self, request: SpeakRequest, over: Callable[[], bool]) -> tuple[Samples, int]:
        return self._samples, 44_100

    def close(self) -> None:
        pass


def loader(samples: Samples) -> Callable[[Mapping[str, Path]], FakeEngine]:
    return lambda _files: FakeEngine(samples)


@pytest.mark.anyio
async def test_a_text_becomes_a_wav_at_the_rate_of_the_model(full_store: ModelStore) -> None:
    speaker = Speaker(full_store, loader(np.zeros(4_410, dtype=np.float32)))
    sound = await speaker.speak(request(), threading.Event())
    speaker.close()
    with wave.open(io.BytesIO(sound), "rb") as source:
        assert (source.getframerate(), source.getnframes()) == (44_100, 4_410)


@pytest.mark.anyio
async def test_an_engine_without_a_sound_is_a_failure(full_store: ModelStore) -> None:
    # What the engine gives for a text in which it can speak no character.
    speaker = Speaker(full_store, loader(np.zeros(0, dtype=np.float32)))
    with pytest.raises(EngineFailedError):
        await speaker.speak(request(), threading.Event())
    speaker.close()


@pytest.mark.anyio
async def test_a_missing_voice_model_is_reported(empty_store: ModelStore) -> None:
    speaker = Speaker(empty_store, loader(np.zeros(1, dtype=np.float32)))
    with pytest.raises(ModelMissingError):
        await speaker.speak(request(), threading.Event())
    speaker.close()
