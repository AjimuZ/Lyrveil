"""Speaker: reads a text aloud with Supertonic 3 on sherpa-onnx, in one of its ten fixed voices.

The voice is a name of VOICES and nothing else: no field, route or setting takes a sample of a voice, so nobody can be
imitated (R-VOC-06).
"""

import threading
import unicodedata
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, Literal, Protocol, get_args

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from starlette.concurrency import run_in_threadpool

from lyrveil_speech.errors import EngineFailedError, TextInvalidError
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.wav import Samples, join, write_wav
from lyrveil_speech.worker import IDLE_S, THREADS, ModelWorker, until

Voice = Literal["F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5"]
# In the order of the model's voice file, where the position is the speaker number: five female voices, then five male
# ones. The order follows from the script that writes the file, which sorts the names. It has to be checked by ear.
VOICES: tuple[Voice, ...] = get_args(Voice)
MAX_TEXT = 900
# A request of MAX_TEXT characters stays far below it, even with every character escaped.
MAX_REQUEST_BYTES = 16_384
# The engine's own pause between the parts of a long text.
PAUSE_S = 0.3
# Counted from the start of the run, without the load and the wait. The engine looks at it between the parts of a text,
# at most 300 characters each, so a run can go on for the length of one part more. Not measured yet.
LIMIT_S = 120.0

# The arguments of the engine's configuration and the profile's file for each.
FILES = {
    "duration_predictor": "duration_predictor.int8.onnx",
    "text_encoder": "text_encoder.int8.onnx",
    "vector_estimator": "vector_estimator.int8.onnx",
    "vocoder": "vocoder.int8.onnx",
    "tts_json": "tts.json",
    "unicode_indexer": "unicode_indexer.bin",
    "voice_style": "voice.bin",
}


class SpeakRequest(BaseModel):
    """What to say and how. Every field is required, so the same request always gives the same sound.

    `speed` is 1 for the model's own pace and larger for a faster one. `steps` is how often the model refines the sound:
    more steps take longer. `seed` starts its random numbers.
    """

    model_config = ConfigDict(strict=True, frozen=True, extra="forbid")

    text: str = Field(min_length=1, max_length=MAX_TEXT)
    language: Literal["it", "en"]
    voice: Voice
    speed: float = Field(ge=0.5, le=2.0, allow_inf_nan=False)
    steps: int = Field(ge=2, le=16)
    seed: int = Field(ge=0, le=2**31 - 1)

    @field_validator("text")
    @classmethod
    def _can_be_spoken(cls, value: str) -> str:
        """Returns the text with single spaces. Refuses one without a letter or a digit, for which the engine returns no
        sound, and one with a control character."""
        text = " ".join(value.split())
        if not any(character.isalnum() for character in text):
            raise ValueError("has nothing to say")
        if any(unicodedata.category(character) == "Cc" for character in text):
            raise ValueError("has a control character")
        return text


def parse_request(body: bytes) -> SpeakRequest:
    """Returns the request in body, a JSON object. Raises TextInvalidError, which never quotes the body."""
    try:
        return SpeakRequest.model_validate_json(body)
    except ValidationError as error:
        fields = sorted({str(item["loc"][0]) for item in error.errors(include_input=False) if item["loc"]})
        # A field the caller invented is part of the body, so only the known names are logged.
        known = [name for name in fields if name in SpeakRequest.model_fields]
        raise TextInvalidError(f"the request is not valid: {', '.join(known) or 'its shape'}") from None


class SpeechEngine(Protocol):
    """A loaded voice model."""

    def run(self, request: SpeakRequest, over: Callable[[], bool]) -> tuple[Samples, int]:
        """Returns the samples of the spoken text and their rate. Ends soon after `over` returns true."""

    def close(self) -> None:
        """Frees the model."""


class SupertonicEngine:
    """The seven files of the profile, loaded for the processor.

    The package is imported here and not with the module, because its import loads the native library: when that fails,
    the request fails and /health still answers. The files must be complete (ModelStore.require): the engine ends the
    process on one it cannot parse.
    """

    def __init__(self, files: Mapping[str, Path]) -> None:
        import sherpa_onnx

        # The package has no types.
        api: Any = sherpa_onnx
        config = api.OfflineTtsConfig(
            model=api.OfflineTtsModelConfig(
                supertonic=api.OfflineTtsSupertonicModelConfig(
                    **{argument: str(files[name]) for argument, name in FILES.items()}
                ),
                num_threads=THREADS,
                debug=False,
                provider="cpu",
            )
        )
        if not config.validate():
            raise EngineFailedError("the voice engine refuses its files")
        self._api = api
        self._engine: Any = api.OfflineTts(config)
        if self._engine.num_speakers != len(VOICES):
            # The engine answers an unknown speaker with the first one, so another file would mix the voices up.
            raise EngineFailedError("the voice file has another number of voices")

    def run(self, request: SpeakRequest, over: Callable[[], bool]) -> tuple[Samples, int]:
        """Returns the samples and their rate. Raises EngineFailedError when `over` ended the run or the engine returned
        nothing."""
        config = self._api.GenerationConfig()
        config.sid = VOICES.index(request.voice)
        config.num_steps = request.steps
        config.speed = request.speed
        # The whole dictionary at once: an assignment to config.extra["lang"] changes a copy that the engine never sees,
        # and it would read the text as English with a random seed.
        config.extra = {"lang": request.language, "seed": str(request.seed)}
        parts: list[Samples] = []

        def keep(samples: Samples, _progress: float) -> int:
            # Called after each part of the text. 0 ends the run. The parts are kept here, as arrays, because the
            # engine's result gives the whole sound as a list of Python numbers.
            parts.append(samples)
            return 0 if over() else 1

        self._engine.generate(request.text, config, keep)
        if over():
            raise EngineFailedError("the speech was stopped or took too long")
        rate = int(self._engine.sample_rate)
        return join(parts, rate, PAUSE_S), rate

    def close(self) -> None:
        # The binding has no close: the native model goes with its last reference.
        self._engine = None


class Speaker:
    """Speaks texts, one at a time. `load` makes the engine from the paths of the profile's files."""

    def __init__(
        self,
        store: ModelStore,
        load: Callable[[Mapping[str, Path]], SpeechEngine] = SupertonicEngine,
        *,
        limit_s: float = LIMIT_S,
        idle_s: float = IDLE_S,
    ) -> None:
        self._store = store
        self._limit_s = limit_s
        self._worker: ModelWorker[SpeechEngine] = ModelWorker("speech", lambda: load(store.require("speech")), idle_s)

    async def speak(self, request: SpeakRequest, stop: threading.Event) -> bytes:
        """Returns the spoken text as a WAV at the model's rate. Raises ModelMissingError when the model's files are not
        there, and EngineFailedError when the engine fails or `stop` is set."""
        await run_in_threadpool(self._store.require, "speech")

        def work(engine: SpeechEngine) -> bytes:
            samples, rate = engine.run(request, until(stop, self._limit_s))
            return write_wav(samples, rate)

        return await self._worker.run(work, stop)

    def close(self) -> None:
        """Takes no more texts."""
        self._worker.close()
