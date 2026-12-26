"""The HTTP routes of the speech service, documented in docs/runtime-contracts.md: health, transcribe, speak and look.

A failure is only its code, and no log line carries a text, a transcript, a sound, a picture or a score.
"""

import asyncio
import logging
import threading
import time
from collections.abc import AsyncIterator, Awaitable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from starlette.concurrency import run_in_threadpool
from starlette.requests import ClientDisconnect

from lyrveil_speech.errors import AudioInvalidError, PictureInvalidError, SpeechError, TextInvalidError
from lyrveil_speech.look import PICTURE_BYTES, PictureReader
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.speech import MAX_REQUEST_BYTES, Speaker, parse_request
from lyrveil_speech.transcription import Transcriber
from lyrveil_speech.wav import MAX_RECORDING_BYTES

HEALTH_PATH = "/health"
TRANSCRIBE_PATH = "/v1/transcribe"
SPEAK_PATH = "/v1/speak"
LOOK_PATH = "/v1/look"
# The two languages of the application. Both speech models know them.
LANGUAGES = ("it", "en")

logger = logging.getLogger(__name__)


def create_app(store: ModelStore, transcriber: Transcriber, speaker: Speaker, reader: PictureReader) -> FastAPI:
    """Returns the application. It closes the three workers when it stops."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        yield
        transcriber.close()
        speaker.close()
        reader.close()

    app = FastAPI(title="Lyrveil speech", openapi_url=None, docs_url=None, redoc_url=None, lifespan=lifespan)

    @app.exception_handler(SpeechError)
    async def answer_failure(request: Request, error: SpeechError) -> JSONResponse:
        logger.warning("%s failed with %s: %s", request.url.path, error.code, error)
        return JSONResponse({"code": error.code}, status_code=error.status)

    @app.get(HEALTH_PATH)
    async def health() -> dict[str, str]:
        """Answers whether the service runs, and whether the files of each model are there. Loads nothing."""
        return await run_in_threadpool(
            lambda: {
                "status": "ok",
                "transcription": store.state("transcription"),
                "speech": store.state("speech"),
                "look": store.state("look"),
            }
        )

    @app.post(TRANSCRIBE_PATH, response_model=None)
    async def transcribe(request: Request) -> JSONResponse:
        """Answers the text of the WAV in the body, spoken in the language of the query."""
        language = request.query_params.get("language")
        if language not in LANGUAGES:
            raise AudioInvalidError("the language is not one of the service")
        recording = await _read_body(request, MAX_RECORDING_BYTES, AudioInvalidError("the recording is too large"))
        started = time.monotonic()
        stop = threading.Event()
        transcript = await _until_the_caller_leaves(request, stop, transcriber.transcribe(recording, language, stop))
        logger.info(
            "transcribed %d ms of speech in %d ms, truncated: %s",
            transcript.speech_ms,
            (time.monotonic() - started) * 1000,
            transcript.truncated,
        )
        return JSONResponse(
            {"text": transcript.text, "speech_ms": transcript.speech_ms, "truncated": transcript.truncated}
        )

    @app.post(SPEAK_PATH, response_model=None)
    async def speak(request: Request) -> Response:
        """Answers the text of the JSON body as a spoken WAV."""
        body = await _read_body(request, MAX_REQUEST_BYTES, TextInvalidError("the request is too large"))
        wanted = parse_request(body)
        started = time.monotonic()
        stop = threading.Event()
        sound = await _until_the_caller_leaves(request, stop, speaker.speak(wanted, stop))
        logger.info("spoke %d bytes of sound in %d ms", len(sound), (time.monotonic() - started) * 1000)
        return Response(sound, media_type="audio/wav")

    @app.post(LOOK_PATH, response_model=None)
    async def look(request: Request) -> Response:
        """Answers the scores of the model for the pixels in the body, as little-endian 32-bit floats."""
        picture = await _read_body(request, PICTURE_BYTES, PictureInvalidError("the picture is too large"))
        started = time.monotonic()
        stop = threading.Event()
        scores = await _until_the_caller_leaves(request, stop, reader.read(picture, stop))
        logger.info("read a picture in %d ms", (time.monotonic() - started) * 1000)
        return Response(scores, media_type="application/octet-stream")

    return app


async def _read_body(request: Request, limit: int, too_large: SpeechError) -> bytes:
    """Returns the body, reading at most limit bytes of it. Raises too_large for a longer one, before the rest arrives,
    and also when the caller leaves in the middle, which nobody is left to read."""
    body = bytearray()
    try:
        async for chunk in request.stream():
            body += chunk
            if len(body) > limit:
                raise too_large
    except ClientDisconnect:
        raise too_large from None
    return bytes(body)


async def _until_the_caller_leaves[Result](request: Request, stop: threading.Event, work: Awaitable[Result]) -> Result:
    """Returns the result of work. Sets `stop` when the caller closes the connection, and when this call is cancelled,
    which is how the server ends a request at shutdown. The body of request must have been read to its end."""

    async def watch() -> None:
        # After the body, the only message left is the one that says the caller is gone.
        while (await request.receive())["type"] != "http.disconnect":
            pass
        stop.set()

    watcher = asyncio.create_task(watch())
    try:
        return await work
    finally:
        stop.set()
        watcher.cancel()
