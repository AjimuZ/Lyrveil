"""Voice messages: the sound that belongs to a message, as the chat shows it (ADR 0094)."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Literal

# The limits of a recording, which are those of the speech service (docs/runtime-contracts.md, Speech endpoints).
# 180 seconds are 5,760,044 bytes, and the rest is room for the extra header chunks some encoders write.
RECORDING_RATE = 16_000
MIN_RECORDING_S = 1
MAX_RECORDING_S = 180
MAX_RECORDING_BYTES = 6_000_000
# How many bars the bubble draws, each from 0 to 100.
WAVEFORM_BARS = 64

VoiceReplies = Literal["never", "mirror", "sometimes"]
"""When a character answers with its own voice: never, after a voice note of the user, or also now and then."""

ChatVoiceReplies = Literal["default", "never", "mirror", "sometimes"]
"""The same for one chat. `default` follows the setting `voice.replies`."""

VOICE_REPLIES_DEFAULT: VoiceReplies = "mirror"

# Why a note has no transcript, beside the codes of the speech runtime (lyrveil.ports.speech_runtime) and of the job
# queue. Nobody spoke in the recording, or its file is gone or damaged.
TRANSCRIPT_EMPTY = "TRANSCRIPT_EMPTY"
AUDIO_UNREADABLE = "AUDIO_UNREADABLE"


class VoiceSource(StrEnum):
    RECORDED = "recorded"  # The user's own voice.
    SYNTHESIZED = "synthesized"  # A character's message, spoken by the speech model.


class VoiceStatus(StrEnum):
    """Where the speech model is with the clip. A recorded clip can be played in every state: `queued` means that its
    transcript is on its way. A synthesized one has a sound only when it is `ready`."""

    QUEUED = "queued"
    READY = "ready"
    FAILED = "failed"


@dataclass(frozen=True)
class Voice:
    """The sound of a message.

    `waveform` holds WAVEFORM_BARS peaks from 0 to 100, and is empty while there is no sound. `truncated` tells that the
    transcript lacks some of the recording. `error_code` says why a `failed` clip failed.
    """

    id: str
    source: VoiceSource
    status: VoiceStatus
    duration_ms: int | None
    waveform: tuple[int, ...]
    truncated: bool
    error_code: str | None


def voice_document(voice: Voice) -> dict[str, object]:
    """Returns the `voice` of a message document. The sound is at `/media/voice/{id}`."""
    return {
        "id": voice.id,
        "source": voice.source.value,
        "status": voice.status.value,
        "duration_ms": voice.duration_ms,
        "waveform": list(voice.waveform),
        "truncated": voice.truncated,
        "error_code": voice.error_code,
    }
