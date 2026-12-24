"""Transcriber: turns a recording into text with Cohere Transcribe 2 Nano on transcribe.cpp.

A recording without speech gets an empty text and never reaches the model. The engine splits the sound into pieces of at
most 35 seconds and writes at most 512 tokens for each, so a run ends by itself; a time limit and the caller's stop end
it earlier, at the next step of the decoder.
"""

import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from starlette.concurrency import run_in_threadpool

from lyrveil_speech.errors import EngineFailedError
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.wav import Samples, read_recording, speech_ms
from lyrveil_speech.worker import IDLE_S, THREADS, ModelWorker, until

# Counted from the start of the run, without the load and the wait. The published times are about 2 s for 35 s of sound
# on an 8-core laptop (ADR 0092), so 180 s of sound stay far below it. Not measured on the owner's computer yet.
LIMIT_S = 120.0
# How often a run looks whether it must end.
_POLL_S = 0.25


@dataclass(frozen=True)
class Transcript:
    """What was said. `speech_ms` is how much of the recording stood out as sound, 0 when no speech was found.
    `truncated` means the text lacks some of the recording: its end, or the rest of a piece at the engine's limit."""

    text: str
    speech_ms: int
    truncated: bool


class TranscriptionEngine(Protocol):
    """A loaded transcription model."""

    def run(self, samples: Samples, language: str, over: Callable[[], bool]) -> tuple[str, bool]:
        """Returns the text of the samples and whether it is incomplete. Ends soon after `over` returns true."""

    def close(self) -> None:
        """Frees the model."""


class CohereEngine:
    """The GGUF at `path`, loaded for the processor.

    The package is imported here and not with the module, because its import loads the native library: when that fails,
    the request fails and /health still answers.
    """

    def __init__(self, path: Path) -> None:
        import transcribe_cpp

        # Without a handler the native code writes to standard error by itself.
        transcribe_cpp.set_log_callback(None)
        self._api = transcribe_cpp
        self._model = transcribe_cpp.Model(str(path), backend="cpu")

    def run(self, samples: Samples, language: str, over: Callable[[], bool]) -> tuple[str, bool]:
        """Returns the text and whether it is incomplete: the engine reached its own limit in a piece, or `over` ended
        the run after some text was written. Raises EngineFailedError when it ended without any."""
        session = self._model.session(n_threads=THREADS)
        done = threading.Event()
        guard = threading.Thread(target=_cancel_when_over, args=(session.cancel, over, done), daemon=True)
        guard.start()
        try:
            # The words' times are not used, and without them the engine skips a pass.
            return session.run(samples.data, language=language, timestamps="none").text.strip(), False
        except (self._api.Aborted, self._api.OutputTruncated) as error:
            partial = error.partial_result.text.strip() if error.partial_result is not None else ""
            if not partial:
                raise EngineFailedError("the transcription ended without a text") from None
            return partial, True
        finally:
            # The guard must be gone before the session is freed, because it holds a function of it.
            done.set()
            guard.join()
            session.close()

    def close(self) -> None:
        self._model.close()


def _cancel_when_over(cancel: Callable[[], None], over: Callable[[], bool], done: threading.Event) -> None:
    # Cancels again and again until the run ends: the engine forgets a cancellation that came before its run began.
    while not done.wait(_POLL_S):
        if over():
            cancel()


def load_engine(files: Mapping[str, Path]) -> TranscriptionEngine:
    """Loads the only file of the transcription profile."""
    (path,) = files.values()
    return CohereEngine(path)


class Transcriber:
    """Transcribes recordings, one at a time. `load` makes the engine from the paths of the profile's files."""

    def __init__(
        self,
        store: ModelStore,
        load: Callable[[Mapping[str, Path]], TranscriptionEngine] = load_engine,
        *,
        limit_s: float = LIMIT_S,
        idle_s: float = IDLE_S,
    ) -> None:
        self._store = store
        self._limit_s = limit_s
        self._worker: ModelWorker[TranscriptionEngine] = ModelWorker(
            "transcription", lambda: load(store.require("transcription")), idle_s
        )

    async def transcribe(self, recording: bytes, language: str, stop: threading.Event) -> Transcript:
        """Returns what is said in recording, a WAV. Raises AudioInvalidError for another format or length,
        ModelMissingError when the model's files are not there, and EngineFailedError when the engine fails or `stop`
        is set."""
        samples, heard_ms = await run_in_threadpool(self._listen, recording)
        if heard_ms == 0:
            return Transcript(text="", speech_ms=0, truncated=False)

        def work(engine: TranscriptionEngine) -> tuple[str, bool]:
            return engine.run(samples, language, until(stop, self._limit_s))

        text, truncated = await self._worker.run(work, stop)
        return Transcript(text=text, speech_ms=heard_ms, truncated=truncated)

    def close(self) -> None:
        """Takes no more recordings."""
        self._worker.close()

    def _listen(self, recording: bytes) -> tuple[Samples, int]:
        # A missing model is reported also for a silent recording, so the caller learns it at the first try.
        samples = read_recording(recording)
        self._store.require("transcription")
        return samples, speech_ms(samples)
