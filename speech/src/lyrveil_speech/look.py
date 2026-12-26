"""PictureReader: gives the pixels of a picture to WD SwinV2 Tagger v3 on ONNX Runtime and returns the model's scores.

The service does not know what a score means: the list of the tags is in the backend, which also makes the pixels. So a
picture arrives in one size and without a name or metadata, and nothing here decodes an image file (ADR 0116).
"""

import os
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Protocol

import numpy as np
from numpy.typing import NDArray
from starlette.concurrency import run_in_threadpool

from lyrveil_speech.errors import EngineFailedError, PictureInvalidError
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.worker import IDLE_S, THREADS, ModelWorker, end_when, until

# Shape (1, SIDE, SIDE, 3): the rows from the top, each pixel as blue, green and red from 0 to 255.
Pixels = NDArray[np.float32]
Scores = NDArray[np.float32]

# The only size the model takes.
SIDE = 448
PICTURE_BYTES = SIDE * SIDE * 3
# Counted from the start of the run, without the load and the wait. The backend gives up after 55 s in all and closes
# the connection, which ends the run too, so this limit only holds for another caller. A run should take about a second
# on a desktop processor; not measured yet.
LIMIT_S = 60.0


class PictureEngine(Protocol):
    """A loaded model that reads pictures."""

    def run(self, pixels: Pixels, over: Callable[[], bool]) -> Scores:
        """Returns the outputs of the model in its own order, one dimension. Ends soon after `over` returns true."""

    def close(self) -> None:
        """Frees the model."""


class TaggerEngine:
    """The ONNX file at `path`, loaded for the processor.

    The package is imported here and not with the module, because its import loads the native library: when that fails,
    the request fails and /health still answers. Raises EngineFailedError for a model that does not take one picture of
    SIDE x SIDE pixels with 3 colors, or that has more than one output.
    """

    def __init__(self, path: Path) -> None:
        # ONNX Runtime sends usage data to its maker unless this is set before its library loads. The image sets it too.
        os.environ["ORT_DISABLE_TELEMETRY"] = "1"
        import onnxruntime

        # The package has no types.
        api: Any = onnxruntime
        options = api.SessionOptions()
        options.intra_op_num_threads = THREADS
        options.inter_op_num_threads = 1
        options.execution_mode = api.ExecutionMode.ORT_SEQUENTIAL
        # The arena would keep the memory of a run until the model is freed.
        options.enable_cpu_mem_arena = False
        # Errors only.
        options.log_severity_level = 3
        self._api = api
        self._session: Any = api.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
        inputs, outputs = self._session.get_inputs(), self._session.get_outputs()
        if len(inputs) != 1 or inputs[0].type != "tensor(float)" or list(inputs[0].shape[1:]) != [SIDE, SIDE, 3]:
            raise EngineFailedError("the model does not take a picture of the expected shape")
        if len(outputs) != 1:
            raise EngineFailedError("the model has more than one output")
        self._input, self._output = inputs[0].name, outputs[0].name

    def run(self, pixels: Pixels, over: Callable[[], bool]) -> Scores:
        """Returns the outputs of the model. Raises EngineFailedError when `over` ended the run or the output is not one
        row of 32-bit floats."""
        options = self._api.RunOptions()

        def end() -> None:
            options.terminate = True

        try:
            with end_when(over, end):
                (scores,) = self._session.run([self._output], {self._input: pixels}, options)
        except Exception:
            # The engine has no error of its own for a run that was told to end.
            if options.terminate:
                raise EngineFailedError("the reading was stopped or took too long") from None
            raise
        if scores.dtype != np.float32 or scores.ndim != 2 or len(scores) != 1 or scores.size == 0:
            raise EngineFailedError("the model gave something else than one row of scores")
        row: Scores = scores[0]
        return row

    def close(self) -> None:
        # The binding has no close: the native model goes with its last reference.
        self._session = None


def load_engine(files: Mapping[str, Path]) -> PictureEngine:
    """Loads the only file of the vision profile."""
    (path,) = files.values()
    return TaggerEngine(path)


class PictureReader:
    """Reads pictures, one at a time. `load` makes the engine from the paths of the profile's files."""

    def __init__(
        self,
        store: ModelStore,
        load: Callable[[Mapping[str, Path]], PictureEngine] = load_engine,
        *,
        limit_s: float = LIMIT_S,
        idle_s: float = IDLE_S,
    ) -> None:
        self._store = store
        self._limit_s = limit_s
        self._worker: ModelWorker[PictureEngine] = ModelWorker("look", lambda: load(store.require("look")), idle_s)

    async def read(self, picture: bytes, stop: threading.Event) -> bytes:
        """Returns the model's scores for picture as little-endian 32-bit floats, in the model's order. Raises
        PictureInvalidError when picture is not PICTURE_BYTES long, ModelMissingError when the model's file is not
        there, and EngineFailedError when the engine fails or `stop` is set."""
        if len(picture) != PICTURE_BYTES:
            raise PictureInvalidError(f"the picture has {len(picture)} bytes")
        await run_in_threadpool(self._store.require, "look")

        def work(engine: PictureEngine) -> bytes:
            # The model takes the plain values of the bytes: its own first step scales them.
            pixels = np.frombuffer(picture, dtype=np.uint8).reshape(1, SIDE, SIDE, 3).astype(np.float32)
            return engine.run(pixels, until(stop, self._limit_s)).astype("<f4").tobytes()

        return await self._worker.run(work, stop)

    def close(self) -> None:
        """Takes no more pictures."""
        self._worker.close()
