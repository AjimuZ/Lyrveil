"""Transcriber and the adapter of transcribe.cpp. The package is a stand-in here: test_engine_packages.py holds the
calls to the real one."""

import sys
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from lyrveil_speech.errors import AudioInvalidError, EngineFailedError, ModelMissingError
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.transcription import CohereEngine, Transcriber, Transcript, load_engine
from lyrveil_speech.wav import Samples, read_recording
from lyrveil_speech.worker import THREADS

Work = Callable[["StubSession"], str]


class PartialError(Exception):
    """What the engine raises when it ends early: the text so far is on the exception."""

    def __init__(self, text: str | None) -> None:
        super().__init__("the engine's own words")
        self.partial_result = None if text is None else SimpleNamespace(text=text)


class AbortedError(PartialError):
    pass


class OutputTruncatedError(PartialError):
    pass


class StubSession:
    def __init__(self, module: "StubPackage", n_threads: int) -> None:
        self._module = module
        self.n_threads = n_threads
        self.cancelled = threading.Event()
        self.closed = False

    def run(self, pcm: memoryview, *, language: str, timestamps: str) -> SimpleNamespace:
        self._module.runs.append((len(pcm), pcm.format, language, timestamps))
        return SimpleNamespace(text=self._module.work(self))

    def cancel(self) -> None:
        self.cancelled.set()

    def close(self) -> None:
        self.closed = True


class StubPackage(ModuleType):
    """The part of transcribe_cpp that the adapter uses. `work` is what a run does."""

    def __init__(self) -> None:
        super().__init__("transcribe_cpp")
        self.work: Work = lambda _session: " Ciao, come stai? "
        self.loads: list[tuple[str, str]] = []
        self.runs: list[tuple[int, str, str, str]] = []
        self.sessions: list[StubSession] = []
        self.log_handlers: list[object] = []
        self.models_closed = 0
        self.Aborted = AbortedError
        self.OutputTruncated = OutputTruncatedError
        package = self

        class Model:
            def __init__(self, path: str, *, backend: str) -> None:
                package.loads.append((path, backend))

            def session(self, *, n_threads: int) -> StubSession:
                package.sessions.append(StubSession(package, n_threads))
                return package.sessions[-1]

            def close(self) -> None:
                package.models_closed += 1

        self.Model = Model

    def set_log_callback(self, handler: object) -> None:
        self.log_handlers.append(handler)


@pytest.fixture
def package(monkeypatch: pytest.MonkeyPatch) -> StubPackage:
    stub = StubPackage()
    monkeypatch.setitem(sys.modules, "transcribe_cpp", stub)
    return stub


@pytest.fixture
def samples(spoken_recording: bytes) -> Samples:
    return read_recording(spoken_recording)


def never() -> bool:
    return False


def always() -> bool:
    return True


def test_the_model_loads_for_the_processor_and_writes_no_log(package: StubPackage) -> None:
    engine = load_engine({"model.gguf": Path("/models/speech/ears/model.gguf")})
    assert package.loads == [(str(Path("/models/speech/ears/model.gguf")), "cpu")]
    assert package.log_handlers == [None]
    engine.close()
    assert package.models_closed == 1


def test_a_run_gives_the_samples_the_language_and_the_threads(package: StubPackage, samples: Samples) -> None:
    engine = CohereEngine(Path("model.gguf"))
    assert engine.run(samples, "it", never) == ("Ciao, come stai?", False)
    assert package.runs == [(len(samples), "f", "it", "none")]
    assert [(session.n_threads, session.closed) for session in package.sessions] == [(THREADS, True)]


def test_a_run_that_must_end_is_cancelled_and_keeps_its_text(package: StubPackage, samples: Samples) -> None:
    def work(session: StubSession) -> str:
        assert session.cancelled.wait(5)
        raise AbortedError("Ciao, ")

    package.work = work
    assert CohereEngine(Path("model.gguf")).run(samples, "it", always) == ("Ciao,", True)
    assert package.sessions[0].closed


def test_a_text_that_the_engine_cut_is_truncated(package: StubPackage, samples: Samples) -> None:
    def work(_session: StubSession) -> str:
        raise OutputTruncatedError("Allora")

    package.work = work
    assert CohereEngine(Path("model.gguf")).run(samples, "it", never) == ("Allora", True)


@pytest.mark.parametrize("partial", [None, "  "])
def test_a_run_that_ended_without_a_text_is_a_failure(
    package: StubPackage, samples: Samples, partial: str | None
) -> None:
    def work(_session: StubSession) -> str:
        raise AbortedError(partial)

    package.work = work
    with pytest.raises(EngineFailedError):
        CohereEngine(Path("model.gguf")).run(samples, "it", never)
    assert package.sessions[0].closed


class FakeEngine:
    """An engine that answers at once and remembers what it was asked."""

    def __init__(self) -> None:
        self.runs: list[tuple[int, str]] = []

    def run(self, samples: Samples, language: str, over: Callable[[], bool]) -> tuple[str, bool]:
        self.runs.append((len(samples), language))
        return "Ciao", over()

    def close(self) -> None:
        pass


class FakeLoader:
    def __init__(self) -> None:
        self.engine = FakeEngine()
        self.loaded: list[list[str]] = []

    def __call__(self, files: Mapping[str, Path]) -> FakeEngine:
        self.loaded.append(sorted(files))
        return self.engine


@pytest.mark.anyio
async def test_a_recording_becomes_its_text_and_the_length_of_the_speech(
    full_store: ModelStore, spoken_recording: bytes
) -> None:
    load = FakeLoader()
    transcriber = Transcriber(full_store, load)
    transcript = await transcriber.transcribe(spoken_recording, "en", threading.Event())
    transcriber.close()
    assert (transcript.text, transcript.truncated) == ("Ciao", False)
    assert 990 <= transcript.speech_ms <= 1050
    assert load.loaded == [["model.gguf"]]
    assert load.engine.runs == [(32_000, "en")]


@pytest.mark.anyio
async def test_silence_is_an_empty_text_and_never_reaches_the_model(
    full_store: ModelStore, silent_recording: bytes
) -> None:
    load = FakeLoader()
    transcriber = Transcriber(full_store, load)
    transcript = await transcriber.transcribe(silent_recording, "it", threading.Event())
    transcriber.close()
    assert transcript == Transcript(text="", speech_ms=0, truncated=False)
    assert load.loaded == []


@pytest.mark.anyio
async def test_a_missing_model_is_reported_also_for_silence(empty_store: ModelStore, silent_recording: bytes) -> None:
    transcriber = Transcriber(empty_store, FakeLoader())
    with pytest.raises(ModelMissingError):
        await transcriber.transcribe(silent_recording, "it", threading.Event())
    transcriber.close()


@pytest.mark.anyio
async def test_a_damaged_recording_is_refused_before_the_model_is_looked_for(empty_store: ModelStore) -> None:
    transcriber = Transcriber(empty_store, FakeLoader())
    with pytest.raises(AudioInvalidError):
        await transcriber.transcribe(b"no sound", "it", threading.Event())
    transcriber.close()


@pytest.mark.anyio
async def test_a_run_beyond_the_time_limit_is_told_to_end(full_store: ModelStore, spoken_recording: bytes) -> None:
    transcriber = Transcriber(full_store, FakeLoader(), limit_s=0.0)
    transcript = await transcriber.transcribe(spoken_recording, "it", threading.Event())
    transcriber.close()
    assert transcript.truncated
