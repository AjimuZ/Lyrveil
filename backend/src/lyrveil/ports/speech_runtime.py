"""SpeechRuntime: the port through which services turn a recording into text and a text into a voice.

Its two models run on the processor, in a service that is optional (ADR 0092), so callers hold no lease and must expect
every call to fail: nothing that Lyrveil keeps may depend on it. No error message carries a recording, a transcript or a
text to speak: they hold only endpoint paths, status codes and reasons.
"""

from dataclasses import dataclass
from typing import ClassVar, Literal, Protocol

# The languages of the application. Both models know them.
SpeechLanguage = Literal["it", "en"]
# The ten fixed voices: F for the female ones, M for the male ones. A voice is only a name: nothing takes a sample.
SpeechVoice = Literal["F1", "F2", "F3", "F4", "F5", "M1", "M2", "M3", "M4", "M5"]
# "ready" means that every file of the model is there with the size of the catalog. It does not mean "loaded".
SpeechModelState = Literal["ready", "missing"]


@dataclass(frozen=True)
class SpeechState:
    """Which of the two models are there: the one that writes what it hears, and the one that speaks."""

    transcription: SpeechModelState
    speech: SpeechModelState


@dataclass(frozen=True)
class Transcript:
    """The text of a recording.

    `text` is empty and `speech_ms` is 0 when nobody spoke. `speech_ms` is how much of the recording stood out from its
    quiet. `truncated` is True when the text lacks some of the recording, at its end or in the middle.
    """

    text: str
    speech_ms: int
    truncated: bool


@dataclass(frozen=True)
class SpeakRequest:
    """One text to speak, within the limits of docs/runtime-contracts.md (Speech endpoints).

    `text` has 1 to 900 characters. `speed` is 0.5 to 2.0, and more is faster. `steps` is 2 to 16, and more is slower to
    make. `seed` is 0 to 2147483647: the same request with the same seed is meant to give the same sound.
    """

    text: str
    language: SpeechLanguage
    voice: SpeechVoice
    speed: float
    steps: int
    seed: int


class SpeechRuntimeError(Exception):
    """Base of every failure of a SpeechRuntime. `code` is what a caller stores or reports."""

    code: ClassVar[str] = "SPEECH_UNAVAILABLE"


class SpeechUnavailableError(SpeechRuntimeError):
    """The service did not answer, refused or dropped the connection, or answered with an undocumented status. It may
    not be installed at all."""


class SpeechResponseInvalidError(SpeechUnavailableError):
    """An answer lacks what docs/runtime-contracts.md documents."""


class SpeechModelMissingError(SpeechRuntimeError):
    """The files of the model are not there, or one has another size. Only a download changes that."""

    code: ClassVar[str] = "SPEECH_MODEL_MISSING"


class SpeechTimeoutError(SpeechRuntimeError):
    """The service gave no answer in the total time. The adapter has closed the connection, which ends the work."""

    code: ClassVar[str] = "SPEECH_TIMEOUT"


class SpeechFailedError(SpeechRuntimeError):
    """The model failed, or did not finish within the limit of the service."""

    code: ClassVar[str] = "SPEECH_FAILED"


class SpeechRefusedError(SpeechFailedError):
    """The service refused the recording or the request. Lyrveil checks both before it asks, so this is a defect, and
    the same call fails again."""


class SpeechRuntime(Protocol):
    """Listens and speaks. Every method raises a SpeechRuntimeError subclass on failure."""

    async def state(self) -> SpeechState:
        """Returns which models are there. Loads nothing."""
        ...

    async def transcribe(self, recording: bytes, language: SpeechLanguage) -> Transcript:
        """Returns the text of `recording`, a WAV with 16-bit mono samples at 16 kHz, from 1 to 180 seconds."""
        ...

    async def speak(self, request: SpeakRequest) -> bytes:
        """Returns the text of `request` as a WAV with 16-bit mono samples at the rate of the model."""
        ...
