"""SpeechServiceRuntime: the SpeechRuntime and PictureReader adapter for Lyrveil's speech service, over
docs/runtime-contracts.md.

Every request goes to a path of ENDPOINTS, and tests/unit/test_speech_runtime.py fails when the module names a path that
the contract page does not list. The client ignores proxy settings and follows no redirect, so a recording, a text and
a picture only reach the service on the internal network.
"""

import dataclasses
import math
import struct
from collections.abc import Iterator
from contextlib import contextmanager
from types import TracebackType
from typing import Any, Self, TypeGuard

import anyio
import httpx

from lyrveil.ports.picture_reader import PictureModelMissingError, PictureReaderError, PictureReaderState
from lyrveil.ports.speech_runtime import (
    SpeakRequest,
    SpeechFailedError,
    SpeechLanguage,
    SpeechModelMissingError,
    SpeechModelState,
    SpeechRefusedError,
    SpeechResponseInvalidError,
    SpeechRuntimeError,
    SpeechState,
    SpeechTimeoutError,
    SpeechUnavailableError,
    Transcript,
)

# The service on the internal network (compose.yaml).
SPEECH_URL = "http://lyrveil-speech:8200"

HEALTH_PATH = "/health"
TRANSCRIBE_PATH = "/v1/transcribe"
SPEAK_PATH = "/v1/speak"
LOOK_PATH = "/v1/look"
# Every call the adapter makes: the whole table of the service.
ENDPOINTS = frozenset({("GET", HEALTH_PATH), ("POST", TRANSCRIBE_PATH), ("POST", SPEAK_PATH), ("POST", LOOK_PATH)})

# The service ends a run by itself 120 s after its start. The rest is for what it does not count: the load of the model,
# and the run of an earlier request that has the turn.
TOTAL_TIMEOUT_S = 300.0
# The same for a picture, which somebody waits for on the page. It is below the 60 s after which nginx gives up on an
# answer of the API (frontend/nginx.conf), so that the page hears LOOK_UNAVAILABLE from the backend.
LOOK_TIMEOUT_S = 55.0
# The health check, and the connection and each write of the other calls.
REQUEST_TIMEOUT_S = 10.0

_WAV = "audio/wav"
_BYTES = "application/octet-stream"
_WAV_START = b"RIFF"
# The codes of the contract page, and the error of each.
_ERRORS: dict[str, type[SpeechRuntimeError]] = {
    "AUDIO_INVALID": SpeechRefusedError,
    "TEXT_INVALID": SpeechRefusedError,
    "PICTURE_INVALID": SpeechRefusedError,
    "MODEL_MISSING": SpeechModelMissingError,
    "FAILED": SpeechFailedError,
}


class SpeechServiceRuntime:
    """Listens, speaks and reads pictures through the service at `base_url`. Use it as an async context manager, or call
    `aclose`.

    A recording or a text may take `total_timeout_s`, and a picture `look_timeout_s`; past it, the adapter closes the
    connection, which ends the run in the service, and raises. A cancelled call ends the run in the same way. The state
    waits `request_timeout_s`. Errors are the SpeechRuntimeError subclasses of lyrveil.ports.speech_runtime, and for
    `look_state` and `read_picture` those of lyrveil.ports.picture_reader.
    """

    def __init__(
        self,
        base_url: str = SPEECH_URL,
        *,
        total_timeout_s: float = TOTAL_TIMEOUT_S,
        look_timeout_s: float = LOOK_TIMEOUT_S,
        request_timeout_s: float = REQUEST_TIMEOUT_S,
    ) -> None:
        self._client = httpx.AsyncClient(base_url=base_url, trust_env=False, follow_redirects=False)
        self._total_timeout_s = total_timeout_s
        self._look_timeout_s = look_timeout_s
        self._short_timeout = httpx.Timeout(request_timeout_s)
        # The answer of a run is bounded by an AnyIO deadline instead, which covers the whole call.
        self._run_timeout = httpx.Timeout(request_timeout_s, read=None)

    async def aclose(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        await self.aclose()

    async def state(self) -> SpeechState:
        """Returns the states of the two speech models in `GET /health`."""
        body = await self._health()
        transcription, speech = body.get("transcription"), body.get("speech")
        if not _model_state(transcription) or not _model_state(speech):
            raise SpeechResponseInvalidError(f"the speech service sent no state to {HEALTH_PATH}")
        return SpeechState(transcription=transcription, speech=speech)

    async def transcribe(self, recording: bytes, language: SpeechLanguage) -> Transcript:
        """Returns the answer of `POST /v1/transcribe` for `recording`."""
        request = self._client.build_request(
            "POST",
            TRANSCRIBE_PATH,
            params={"language": language},
            content=recording,
            headers={"Content-Type": _WAV},
            timeout=self._run_timeout,
        )
        body = _json_object(TRANSCRIBE_PATH, await self._run(request, self._total_timeout_s))
        text, speech_ms, truncated = body.get("text"), body.get("speech_ms"), body.get("truncated")
        if not isinstance(text, str) or not _count(speech_ms) or not isinstance(truncated, bool):
            raise SpeechResponseInvalidError(f"the speech service sent no transcript to {TRANSCRIBE_PATH}")
        return Transcript(text=text, speech_ms=speech_ms, truncated=truncated)

    async def speak(self, request: SpeakRequest) -> bytes:
        """Returns the WAV of `POST /v1/speak` for `request`. Only its type and its first bytes are checked here:
        reading it is the caller's job."""
        response = await self._run(
            self._client.build_request("POST", SPEAK_PATH, json=dataclasses.asdict(request), timeout=self._run_timeout),
            self._total_timeout_s,
        )
        if _media_type(response) != _WAV or not response.content.startswith(_WAV_START):
            raise SpeechResponseInvalidError(f"the speech service sent no sound to {SPEAK_PATH}")
        return response.content

    async def look_state(self) -> PictureReaderState:
        """Returns the state of the picture model in `GET /health`. A service that names none is of an older image and
        cannot read a picture, so its model counts as missing."""
        with _picture_errors():
            state = (await self._health()).get("look", "missing")
            if not _model_state(state):
                raise SpeechResponseInvalidError(f"the speech service sent no state to {HEALTH_PATH}")
            return state

    async def read_picture(self, pixels: bytes) -> tuple[float, ...]:
        """Returns the scores of `POST /v1/look` for `pixels`, which are little-endian 32-bit floats."""
        request = self._client.build_request(
            "POST", LOOK_PATH, content=pixels, headers={"Content-Type": _BYTES}, timeout=self._run_timeout
        )
        with _picture_errors():
            response = await self._run(request, self._look_timeout_s)
            count, rest = divmod(len(response.content), 4)
            if _media_type(response) != _BYTES or count == 0 or rest != 0:
                raise SpeechResponseInvalidError(f"the speech service sent no scores to {LOOK_PATH}")
            scores: tuple[float, ...] = struct.unpack(f"<{count}f", response.content)
            if not all(map(math.isfinite, scores)):
                raise SpeechResponseInvalidError(f"the speech service sent a score that is no number to {LOOK_PATH}")
            return scores

    async def _health(self) -> dict[str, Any]:
        """Returns the answer of `GET /health`. Raises SpeechResponseInvalidError when its `status` is not "ok"."""
        response = await self._send(self._client.build_request("GET", HEALTH_PATH, timeout=self._short_timeout))
        body = _json_object(HEALTH_PATH, response)
        if body.get("status") != "ok":
            raise SpeechResponseInvalidError(f"the speech service sent no state to {HEALTH_PATH}")
        return body

    async def _run(self, request: httpx.Request, limit_s: float) -> httpx.Response:
        """Returns the answer to `request`, as `_send` does. Raises SpeechTimeoutError after `limit_s` seconds."""
        try:
            with anyio.fail_after(limit_s):
                return await self._send(request)
        except TimeoutError:
            raise SpeechTimeoutError(
                f"the speech service gave no answer to {request.url.path} in {limit_s} s"
            ) from None

    async def _send(self, request: httpx.Request) -> httpx.Response:
        """Returns the 200 answer to `request`. Raises SpeechUnavailableError when none arrives, and the error of
        `_status_error` for another status."""
        try:
            response = await self._client.send(request)
        except httpx.RequestError as error:
            raise SpeechUnavailableError(f"the speech service did not answer {request.url.path}") from error
        if response.status_code != 200:
            raise _status_error(request.url.path, response)
        return response


@contextmanager
def _picture_errors() -> Iterator[None]:
    """Turns an error of the speech port into the one of the picture port that a caller of the latter expects."""
    try:
        yield
    except SpeechModelMissingError as error:
        raise PictureModelMissingError(str(error)) from error
    except SpeechRuntimeError as error:
        raise PictureReaderError(str(error)) from error


def _media_type(response: httpx.Response) -> str:
    """Returns the type of the body without its parameters, or an empty text."""
    header: str = response.headers.get("Content-Type", "")
    return header.partition(";")[0].strip().lower()


def _json_object(path: str, response: httpx.Response) -> dict[str, Any]:
    """Returns the JSON object of `response`. Raises SpeechResponseInvalidError for any other body."""
    try:
        parsed = response.json()
    except ValueError:
        raise SpeechResponseInvalidError(f"the speech service sent invalid JSON to {path}") from None
    if not isinstance(parsed, dict):
        raise SpeechResponseInvalidError(f"the speech service sent no JSON object to {path}")
    return parsed


def _status_error(path: str, response: httpx.Response) -> SpeechRuntimeError:
    """Returns the error of the documented `code` of `response`, or SpeechUnavailableError for any other answer."""
    status = response.status_code
    try:
        code = _json_object(path, response).get("code")
    except SpeechResponseInvalidError:
        code = None
    error = _ERRORS.get(code) if isinstance(code, str) else None
    if error is None:
        return SpeechUnavailableError(f"the speech service answered {status} to {path}")
    return error(f"the speech service answered {status} {code} to {path}")


def _model_state(value: object) -> TypeGuard[SpeechModelState]:
    return value in ("ready", "missing")


def _count(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0
