"""Voice routes of docs/api.md (Voice messages): `GET /voice`, what the voice messages can do now.

Not in the committed OpenAPI document yet, for the reason given in lyrveil.api.conversations. The sounds are served by
lyrveil.api.media, outside `/api/v1`.
"""

import anyio
from fastapi import APIRouter, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from lyrveil.api.diagnostics import Switches
from lyrveil.domain.voice import VoiceReplies
from lyrveil.ports.speech_runtime import SpeechRuntime, SpeechRuntimeError, SpeechState
from lyrveil.services.app_settings import AppSettingsService

router = APIRouter(tags=["voice"], include_in_schema=False)

# How long the answer waits for the speech service, which is optional: the page asks before it shows a microphone.
STATE_TIMEOUT_S = 3.0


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
