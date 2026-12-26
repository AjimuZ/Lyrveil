"""Voice routes of docs/api.md (Voice messages, The voice of a character): `GET /voice`, what the voice messages can do
now, the upload of a voice note, the second chance of one that got no transcript, the sound of a character's message,
and the voice that a character speaks with, with a preview of it.

Not in the committed OpenAPI document yet, for the reason given in lyrveil.api.conversations. The sounds are served by
lyrveil.api.media, outside `/api/v1`.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import partial

import anyio
from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from python_multipart.exceptions import FormParserError
from sqlalchemy import Engine
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import FormData, UploadFile
from starlette.exceptions import HTTPException
from starlette.requests import ClientDisconnect
from starlette.types import Message as AsgiMessage

from lyrveil.api.diagnostics import Switches
from lyrveil.api.jobs import notify_workers, wake_worker
from lyrveil.api.messages import JobOut, MessageOut, _job, _message
from lyrveil.domain.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationFailedError
from lyrveil.domain.voice import MAX_RECORDING_BYTES, VoiceReplies
from lyrveil.media.wav import MEDIA_TYPE, NOT_WAV, TOO_LARGE
from lyrveil.ports.speech_runtime import SpeechRuntime, SpeechRuntimeError, SpeechState, SpeechVoice
from lyrveil.services.app_settings import AppSettingsService
from lyrveil.services.character_voices import CharacterVoiceService, VoiceView, preview_sound
from lyrveil.services.spoken_messages import SpokenMessageService
from lyrveil.services.voice_messages import SentNote, VoiceMessageService
from lyrveil.voice.catalog import USER_SPEED, Energy, Tone, VoiceAge, VoiceChoice, VoiceGender, VoiceModel, Warmth
from lyrveil.voice.matching import Reason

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
    now, the transcription first, null once it is over. `others` holds the replies of a group that follow `reply`, each
    with its own `job_id` (ADR 0090)."""

    message: MessageOut
    reply: MessageOut | None
    job: JobOut | None
    others: list[MessageOut] = Field(default_factory=list)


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
        others=[_message(reply) for reply in note.others],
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


class SoundBody(BaseModel):
    """`replace` makes a sound that is already there again, for example after a change of voice."""

    model_config = ConfigDict(extra="forbid")

    replace: bool = False


class SpokenMessageResult(BaseModel):
    """`job` makes the sound, and is null when the message had it already."""

    message: MessageOut
    job: JobOut | None


def get_spoken_messages(request: Request) -> SpokenMessageService:
    """Returns the service on the application's engine and media store, for the voice model of the catalog."""
    engine: Engine | None = request.app.state.engine
    model: VoiceModel | None = request.app.state.voice_model
    if engine is None or model is None:
        raise RuntimeError("a spoken message needs a database and the model catalog")
    return SpokenMessageService(engine, request.app.state.media, model)


SpokenMessages = Depends(get_spoken_messages)


@router.post("/messages/{message_id}/voice", response_model=SpokenMessageResult, status_code=202)
def speak_message(
    message_id: str, body: SoundBody, request: Request, service: SpokenMessageService = SpokenMessages
) -> SpokenMessageResult:
    """Queues the sound of a character's message, in the voice of the character. A message that has its sound, or waits
    for it, is answered as it is, unless `replace` asks for a ready one again. 404 for a missing message, 409 for one of
    the user, a photo, one that is not finished, an archived chat, a full queue or while voice messages are off, and 422
    for a text that cannot be said or a chat that is neither Italian nor English."""
    spoken = service.speak(message_id, replace=body.replace)
    wake_worker(request)
    return SpokenMessageResult(message=_message(spoken.message), job=None if spoken.job is None else _job(spoken.job))


class VoiceUserOut(BaseModel):
    """Another character that speaks with the voice, archived ones included."""

    id: str
    name: str


class OfferedVoiceOut(BaseModel):
    """One of the ten voices: how it sounds, in closed values that the page writes in words, and how it suits the
    character. `fits` is false only for a voice of the other gender than the card says. `reasons` can be empty."""

    voice: SpeechVoice
    gender: VoiceGender
    energy: Energy
    warmth: Warmth
    tone: Tone
    age: VoiceAge
    fits: bool
    reasons: list[Reason]
    used_by: list[VoiceUserOut]


class CurrentVoiceOut(BaseModel):
    """The voice the character speaks with. `chosen_by` is `rules` or `user`."""

    voice: SpeechVoice
    speed: float
    chosen_by: VoiceChoice
    created_at: str


class SuggestedVoiceOut(BaseModel):
    voice: SpeechVoice
    speed: float


class CharacterVoicesOut(BaseModel):
    """`current` is null until the character speaks for the first time or the user chooses. `suggested` is what the
    rules would choose now, and `voices` has all ten, that one first."""

    current: CurrentVoiceOut | None
    suggested: SuggestedVoiceOut
    voices: list[OfferedVoiceOut]


class VoiceBody(BaseModel):
    """Without a `speed` the character keeps its own, or gets that of the rules."""

    model_config = ConfigDict(extra="forbid")

    voice: SpeechVoice
    speed: float | None = Field(default=None, ge=USER_SPEED[0], le=USER_SPEED[1], allow_inf_nan=False)


def get_character_voices(request: Request) -> CharacterVoiceService:
    """Returns the service on the application's engine."""
    engine: Engine | None = request.app.state.engine
    if engine is None:
        raise RuntimeError("the voice routes need a database")
    return CharacterVoiceService(engine)


CharacterVoices = Depends(get_character_voices)


def _voices(view: VoiceView) -> CharacterVoicesOut:
    current = view.current
    return CharacterVoicesOut(
        current=None
        if current is None
        else CurrentVoiceOut(
            voice=current.voice, speed=current.speed, chosen_by=current.chosen_by, created_at=current.created_at
        ),
        suggested=SuggestedVoiceOut(voice=view.voices[0].ranked.voice.id, speed=view.suggested_speed),
        voices=[
            OfferedVoiceOut(
                voice=offered.ranked.voice.id,
                gender=offered.ranked.voice.gender,
                energy=offered.ranked.voice.energy,
                warmth=offered.ranked.voice.warmth,
                tone=offered.ranked.voice.tone,
                age=offered.ranked.voice.age,
                fits=offered.ranked.fits,
                reasons=list(offered.ranked.reasons),
                used_by=[VoiceUserOut(id=user.character_id, name=user.name) for user in offered.used_by],
            )
            for offered in view.voices
        ],
    )


@router.get("/characters/{character_id}/voice", response_model=CharacterVoicesOut)
def read_character_voice(character_id: str, service: CharacterVoiceService = CharacterVoices) -> CharacterVoicesOut:
    """Returns the voice of the character and the ten it can have, the best first. Reading gives it none. 404 for an
    unknown character."""
    return _voices(service.view(character_id))


@router.put("/characters/{character_id}/voice", response_model=CharacterVoicesOut)
def choose_character_voice(
    character_id: str, body: VoiceBody, request: Request, service: CharacterVoiceService = CharacterVoices
) -> CharacterVoicesOut:
    """Gives the character a voice, for the messages it speaks from now on, and answers as the read. 404 for an unknown
    character, 422 for a voice that is not one of the ten or a speed outside 0.8 to 1.2."""
    model: VoiceModel | None = request.app.state.voice_model
    if model is None:
        raise RuntimeError("the choice of a voice needs the model catalog")
    return _voices(service.choose(character_id, body.voice, body.speed, model))


@router.post("/characters/{character_id}/voice/preview")
async def preview_character_voice(
    character_id: str, body: VoiceBody, request: Request, service: CharacterVoiceService = CharacterVoices
) -> Response:
    """Returns one fixed sentence in that voice as a WAV, and stores nothing. It waits while another sound is made. 404
    and 422 as the choice, and 503 with the code of the speech service when it gives no sound."""
    wanted = await run_in_threadpool(service.preview_request, character_id, body.voice, body.speed)
    sound = await preview_sound(request.app.state.speech, wanted)
    return Response(sound, media_type=MEDIA_TYPE, headers={"Cache-Control": "no-store"})


@asynccontextmanager
async def upload_form(request: Request, max_bytes: int, *, too_large: str, incomplete: str) -> AsyncIterator[FormData]:
    """Yields the multipart form of `request`, one file and one other field at most, and closes it at the end. The body
    is counted as it arrives and refused past `max_bytes`, whatever length it declares, so a larger one is never kept,
    in memory or on disk. Raises PayloadTooLargeError with the detail `too_large` for such a body, and
    ValidationFailedError with `incomplete` for one that is no such form or stops halfway."""
    received = 0

    async def receive() -> AsgiMessage:
        nonlocal received
        part = await request.receive()
        received += len(part.get("body", b""))
        if received > max_bytes:
            raise PayloadTooLargeError(too_large)
        return part

    try:
        async with Request(request.scope, receive).form(max_files=1, max_fields=1) as form:
            yield form
    except (HTTPException, FormParserError, ClientDisconnect):
        raise ValidationFailedError(incomplete) from None


async def _upload(request: Request) -> tuple[bytes, str]:
    """Returns the recording and the `client_message_id` of the form."""
    async with upload_form(request, MAX_UPLOAD_BODY_BYTES, too_large=TOO_LARGE, incomplete=_BAD_FORM) as form:
        audio, sent_id = form.get("audio"), form.get("client_message_id")
        if not isinstance(audio, UploadFile) or not isinstance(sent_id, str):
            raise ValidationFailedError(_BAD_FORM)
        if not 1 <= len(sent_id) <= MAX_CLIENT_ID_CHARS:
            raise ValidationFailedError(_BAD_FORM)
        if audio.content_type != MEDIA_TYPE:
            raise UnsupportedMediaError(NOT_WAV)
        return await audio.read(), sent_id
