"""T-CHR-23: PictureReader and the adapter of ONNX Runtime. The package is a stand-in here: test_engine_packages.py runs
a tiny model on the real one."""

import os
import sys
import threading
import time
from collections.abc import Callable, Mapping
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pytest

from lyrveil_speech.errors import EngineFailedError, ModelMissingError, PictureInvalidError
from lyrveil_speech.look import PICTURE_BYTES, SIDE, PictureReader, Pixels, Scores, TaggerEngine, load_engine
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.worker import THREADS

TELEMETRY = "ORT_DISABLE_TELEMETRY"
# Read while pytest collects, before any test makes an engine, which sets the variable too.
TELEMETRY_OF_THE_IMAGE = os.environ.get(TELEMETRY)
SCORES = np.array([[0.25, 0.0, 1.0]], dtype=np.float32)


class StubPackage(ModuleType):
    """The part of onnxruntime that the adapter uses. `work` is what a run does with its options."""

    def __init__(self) -> None:
        super().__init__("onnxruntime")
        self.takes = [SimpleNamespace(name="a picture", type="tensor(float)", shape=["batch", SIDE, SIDE, 3])]
        self.gives = [SimpleNamespace(name="its scores", type="tensor(float)", shape=["batch", 3])]
        self.work: Callable[[SimpleNamespace], Any] = lambda _options: SCORES
        self.sessions: list[tuple[str, dict[str, object], list[str]]] = []
        self.runs: list[tuple[list[str], dict[str, Pixels]]] = []
        self.SessionOptions = SimpleNamespace
        self.RunOptions = lambda: SimpleNamespace(terminate=False)
        self.ExecutionMode = SimpleNamespace(ORT_SEQUENTIAL="sequential")
        package = self

        class InferenceSession:
            def __init__(self, path: str, options: SimpleNamespace, *, providers: list[str]) -> None:
                package.sessions.append((path, vars(options), providers))

            def get_inputs(self) -> list[SimpleNamespace]:
                return package.takes

            def get_outputs(self) -> list[SimpleNamespace]:
                return package.gives

            def run(self, names: list[str], feeds: dict[str, Pixels], options: SimpleNamespace) -> list[Any]:
                package.runs.append((names, feeds))
                return [package.work(options)]

        self.InferenceSession = InferenceSession


@pytest.fixture
def package(monkeypatch: pytest.MonkeyPatch) -> StubPackage:
    stub = StubPackage()
    monkeypatch.setitem(sys.modules, "onnxruntime", stub)
    return stub


@pytest.fixture
def pixels() -> Pixels:
    return np.zeros((1, SIDE, SIDE, 3), dtype=np.float32)


def never() -> bool:
    return False


def always() -> bool:
    return True


def test_the_image_switches_the_telemetry_off() -> None:
    assert TELEMETRY_OF_THE_IMAGE == "1"


def test_the_code_switches_the_telemetry_off_before_the_library_loads(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[str | None] = []

    class Watcher:
        """Sees the import of onnxruntime before anything of it runs, and ends it there."""

        def find_spec(self, name: str, path: object = None, target: object = None) -> None:
            if name == "onnxruntime":
                seen.append(os.environ.get(TELEMETRY))
                raise ImportError(name)

    monkeypatch.setenv(TELEMETRY, "0")
    monkeypatch.delitem(sys.modules, "onnxruntime", raising=False)
    monkeypatch.setattr(sys, "meta_path", [Watcher(), *sys.meta_path])
    with pytest.raises(ImportError):
        TaggerEngine(Path("model.onnx"))
    assert seen == ["1"]


def test_the_model_loads_for_the_processor_only(package: StubPackage) -> None:
    load_engine({"model.onnx": Path("/models/vision/eyes/model.onnx")})
    ((path, options, providers),) = package.sessions
    assert path == str(Path("/models/vision/eyes/model.onnx"))
    assert providers == ["CPUExecutionProvider"]
    assert options == {
        "intra_op_num_threads": THREADS,
        "inter_op_num_threads": 1,
        "execution_mode": "sequential",
        "enable_cpu_mem_arena": False,
        "log_severity_level": 3,
    }


@pytest.mark.parametrize(
    "changes",
    [{"shape": ["batch", 3, SIDE, SIDE]}, {"shape": ["batch", 224, 224, 3]}, {"shape": []}, {"type": "tensor(uint8)"}],
    ids=["colors first", "another size", "no shape", "another type"],
)
def test_a_model_for_another_picture_is_refused(package: StubPackage, changes: dict[str, object]) -> None:
    vars(package.takes[0]).update(changes)
    with pytest.raises(EngineFailedError, match="expected shape"):
        TaggerEngine(Path("model.onnx"))


def test_a_model_with_other_inputs_or_outputs_is_refused(package: StubPackage) -> None:
    package.gives *= 2
    with pytest.raises(EngineFailedError, match="output"):
        TaggerEngine(Path("model.onnx"))
    package.takes *= 2
    with pytest.raises(EngineFailedError, match="shape"):
        TaggerEngine(Path("model.onnx"))


def test_a_run_uses_the_names_of_the_model_and_gives_its_row(package: StubPackage, pixels: Pixels) -> None:
    scores = TaggerEngine(Path("model.onnx")).run(pixels, never)
    assert scores.tolist() == [0.25, 0.0, 1.0]
    ((names, feeds),) = package.runs
    assert names == ["its scores"]
    assert list(feeds) == ["a picture"]
    assert feeds["a picture"] is pixels


@pytest.mark.parametrize(
    "output",
    [SCORES[0], np.zeros((2, 3), np.float32), np.zeros((1, 0), np.float32), SCORES.astype(np.float64)],
    ids=["one dimension", "two pictures", "nothing", "another type"],
)
def test_an_output_that_is_not_one_row_of_scores_is_a_failure(
    package: StubPackage, pixels: Pixels, output: Scores
) -> None:
    package.work = lambda _options: output
    with pytest.raises(EngineFailedError, match="one row"):
        TaggerEngine(Path("model.onnx")).run(pixels, never)


def test_a_run_that_must_end_is_told_so(package: StubPackage, pixels: Pixels) -> None:
    def work(options: SimpleNamespace) -> None:
        end = time.monotonic() + 5
        while not options.terminate:
            assert time.monotonic() < end, "the run was never told to end"
            time.sleep(0.01)
        raise RuntimeError("Exiting due to terminate flag being set to true.")

    package.work = work
    with pytest.raises(EngineFailedError, match="stopped"):
        TaggerEngine(Path("model.onnx")).run(pixels, always)


def test_a_failure_of_the_engine_stays_its_own(package: StubPackage, pixels: Pixels) -> None:
    def work(_options: SimpleNamespace) -> None:
        raise RuntimeError("the engine's own words")

    package.work = work
    # ModelWorker makes it a code without the words, and loads the model again for the next picture.
    with pytest.raises(RuntimeError, match="own words"):
        TaggerEngine(Path("model.onnx")).run(pixels, never)


class FakeEngine:
    """An engine that answers at once and remembers what it was given."""

    def __init__(self) -> None:
        self.given: list[Pixels] = []
        self.was_over: list[bool] = []

    def run(self, pixels: Pixels, over: Callable[[], bool]) -> Scores:
        self.given.append(pixels)
        self.was_over.append(over())
        row: Scores = SCORES[0]
        return row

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
async def test_the_bytes_become_the_pixels_of_the_model_and_the_scores_become_bytes(full_store: ModelStore) -> None:
    load = FakeLoader()
    reader = PictureReader(full_store, load)
    # Two rows that differ, and three colors that differ: the order of both must stay the one of the body.
    picture = bytes([10, 20, 255]) * SIDE + bytes([1, 2, 3]) * (SIDE * (SIDE - 1))
    answer = await reader.read(picture, threading.Event())
    reader.close()
    assert load.loaded == [["model.onnx"]]
    (given,) = load.engine.given
    assert (given.shape, given.dtype) == ((1, SIDE, SIDE, 3), np.dtype(np.float32))
    assert given[0, 0, 0].tolist() == given[0, 0, SIDE - 1].tolist() == [10.0, 20.0, 255.0]
    assert given[0, 1, 0].tolist() == given[0, SIDE - 1, SIDE - 1].tolist() == [1.0, 2.0, 3.0]
    assert np.frombuffer(answer, dtype="<f4").tolist() == [0.25, 0.0, 1.0]


@pytest.mark.anyio
@pytest.mark.parametrize("size", [0, PICTURE_BYTES - 1, PICTURE_BYTES + 1])
async def test_a_body_of_another_length_is_refused_before_the_model_is_looked_for(
    empty_store: ModelStore, size: int
) -> None:
    reader = PictureReader(empty_store, FakeLoader())
    with pytest.raises(PictureInvalidError):
        await reader.read(bytes(size), threading.Event())
    reader.close()


@pytest.mark.anyio
async def test_a_missing_model_is_reported(empty_store: ModelStore) -> None:
    load = FakeLoader()
    reader = PictureReader(empty_store, load)
    with pytest.raises(ModelMissingError):
        await reader.read(bytes(PICTURE_BYTES), threading.Event())
    reader.close()
    assert load.loaded == []


@pytest.mark.anyio
async def test_a_run_beyond_the_time_limit_is_told_to_end(full_store: ModelStore) -> None:
    load = FakeLoader()
    reader = PictureReader(full_store, load, limit_s=0.0)
    await reader.read(bytes(PICTURE_BYTES), threading.Event())
    reader.close()
    assert load.engine.was_over == [True]
