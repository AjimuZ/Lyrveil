"""Voice routes of docs/api.md (Voice messages): `GET /voice`, what the voice messages can do now, the upload of a
voice note, and the second chance of one that got no transcript.

Not in the committed OpenAPI document yet, for the reason given in lyrveil.api.conversations. The sounds are served by
lyrveil.api.media, outside `/api/v1`.
"""

from functools import partial

import anyio
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict
from python_multipart.exceptions import FormParserError
from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from starlette.types import Message as AsgiMessage

from lyrveil.api.diagnostics import Switches
from lyrveil.api.jobs import notify_workers, wake_worker
from lyrveil.api.messages import JobOut, MessageOut, _job, _message
from lyrveil.domain.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationFailedError
from lyrveil.domain.voice import MAX_RECORDING_BYTES, VoiceReplies
from lyrveil.media.wav import MEDIA_TYPE, NOT_WAV, TOO_LARGE
from lyrveil.ports.speech_runtime import SpeechRuntime, SpeechRuntimeError, SpeechState
from lyrveil.services.app_settings import AppSettingsService
from lyrveil.services.voice_messages import SentNote, VoiceMessageService

router = APIRouter(tags=["voice"], include_in_schema=False)

# How long the answer waits for the speech service, which is optional: the page asks before it shows a microphone.
STATE_TIMEOUT_S = 3.0
# The largest body of an upload: the recording, and room for the other field and the lines between the parts.
MAX_UPLOAD_BODY_BYTES = MAX_RECORDING_BYTES + 64 * 1024
MAX_CLIENT_ID_CHARS = 100
_BAD_FORM = "Il vocale non è arrivato completo. Invialo di nuovo."


class VoiceAbilities(BaseModel):
    """`enabled` and `replies` are the settings `voice.enabled` and `voice.replies`. `transcription_ready` and
    `speech_ready` tell whether each model is there now: false too while the speech service does not answer."""

    enabled: bool
    replies: VoiceReplies
    transcription_ready: bool
    speech_ready: bool


@router.get("/voice", response_model=VoiceAbilities)
async def read_voice(request: Request, switches: AppSettingsService = Switches) -> VoiceAbilities:
    """Returns whether voice messages are on and which of the two models can work now. Always answers 200, within a few
    seconds: a speech service that is not installed is a normal state."""
    enabled = await run_in_threadpool(switches.voice_enabled)
    replies = await run_in_threadpool(switches.voice_replies)
    state = await _models(request.app.state.speech)
    return VoiceAbilities(
        enabled=enabled,
        replies=replies,
        transcription_ready=state.transcription == "ready",
        speech_ready=state.speech == "ready",
    )


async def _models(runtime: SpeechRuntime | None) -> SpeechState:
    """Returns the state of the two models, both missing when `runtime` is None, fails or takes too long."""
    state = SpeechState(transcription="missing", speech="missing")
    if runtime is not None:
        with anyio.move_on_after(STATE_TIMEOUT_S):
            try:
                state = await runtime.state()
            except SpeechRuntimeError:
                return state
    return state


class VoiceMessageResult(BaseModel):
    """`reply` is the message that answers the note, null once there is none, and `job` the job that works on the two
    now, the transcription first, null once it is over."""

    message: MessageOut
    reply: MessageOut | None
    job: JobOut | None


def get_service(request: Request) -> VoiceMessageService:
    """Returns the service on the application's engine and media store."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the voice routes need a database")
    return VoiceMessageService(engine, request.app.state.media)


Service = Depends(get_service)


def _sent(note: SentNote) -> VoiceMessageResult:
    return VoiceMessageResult(
        message=_message(note.message),
        reply=None if note.reply is None else _message(note.reply),
        job=None if note.job is None else _job(note.job),
    )


@router.post("/conversations/{conversation_id}/voice-messages", response_model=VoiceMessageResult, status_code=202)
async def send_voice_message(
    conversation_id: str, request: Request, service: VoiceMessageService = Service
) -> VoiceMessageResult:
    """Saves the recording of a multipart body (`audio`, an `audio/wav` file, and `client_message_id`) as a voice note
    of the user, and queues its transcription and the reply that waits for it. Sending the same `client_message_id`
    again returns the note as it is now. 404 for a missing or deleted chat or a deleted note, 409 for an archived chat,
    while voice messages are off or for a full queue, 413 over the size of 180 seconds, 415 for any other sound format
    and 422 for a damaged, short or long recording or an incomplete form."""
    data, client_message_id = await _upload(request)
    note = await run_in_threadpool(partial(service.send, conversation_id, data, client_message_id=client_message_id))
    notify_workers(request.app)
    return _sent(note)


class TranscriptBody(BaseModel):
    """`content` is the text that the user typed. Without it the recording is transcribed again."""

    model_config = ConfigDict(extra="forbid")

    content: str | None = None


@router.post("/messages/{message_id}/transcript", response_model=VoiceMessageResult, status_code=202)
def repeat_transcript(
    message_id: str, body: TranscriptBody, request: Request, service: VoiceMessageService = Service
) -> VoiceMessageResult:
    """Sends a voice note that got no transcript again, at the end of the chat: transcribed once more, or with the text
    of the body, which the service checks as a written message. 404 for a missing message, 409 for one that is no voice
    note or has its text, an archived chat or a full queue; for `{}` also while voice messages are off, and for a text
    while the note is being transcribed."""
    if body.content is None:
        note = service.transcribe_again(message_id)
    else:
        note = service.write_text(message_id, body.content)
    wake_worker(request)
    return _sent(note)


async def _upload(request: Request) -> tuple[bytes, str]:
    """Returns the recording and the `client_message_id` of the form. The body is counted as it arrives and refused
    past MAX_UPLOAD_BODY_BYTES, whatever length it declares, so a larger one is never kept, in memory or on disk."""
    received = 0

    async def receive() -> AsgiMessage:
        nonlocal received
        part = await request.receive()
        received += len(part.get("body", b""))
        if received > MAX_UPLOAD_BODY_BYTES:
            raise PayloadTooLargeError(TOO_LARGE)
        return part

    try:
        async with Request(request.scope, receive).form(max_files=1, max_fields=1) as form:
            audio, sent_id = form.get("audio"), form.get("client_message_id")
            if not isinstance(audio, UploadFile) or not isinstance(sent_id, str):
                raise ValidationFailedError(_BAD_FORM)
            if not 1 <= len(sent_id) <= MAX_CLIENT_ID_CHARS:
                raise ValidationFailedError(_BAD_FORM)
            if audio.content_type != MEDIA_TYPE:
                raise UnsupportedMediaError(NOT_WAV)
            return await audio.read(), sent_id
    except (HTTPException, FormParserError, ClientDisconnect):
        raise ValidationFailedError(_BAD_FORM) from None
