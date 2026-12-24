"""Reads and writes the one sound format of the service, WAV with 16-bit mono samples, and finds speech in a recording.

Nothing here decodes a compressed format: the browser converts what it recorded, so no decoder ever sees a file from
outside (ADR 0092).
"""

import io
import wave
from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from lyrveil_speech.errors import AudioInvalidError, EngineFailedError

Samples = NDArray[np.float32]

# The transcription model hears 16 kHz only.
RECORDING_RATE = 16_000
MIN_RECORDING_S = 1
MAX_RECORDING_S = 180
# 180 seconds are 5,760,044 bytes. The rest is room for the extra header chunks some encoders write.
MAX_RECORDING_BYTES = 6_000_000

_SAMPLE_BYTES = 2
_FULL_SCALE = 32768.0

# The gate on the energy of the signal. A frame is loud when it stands out from the quiet of the same recording, whose
# level is the tenth percentile of the frames, by a factor of 2 (6 dB). The two bounds keep the limit sensible at the
# extremes: below -50 dB a frame is never speech, and above -30 dB it always counts, so a recording with no pause at all
# still passes. The values are not measured on real recordings yet.
FRAME_MS = 30
MIN_SPEECH_MS = 250
_QUIET_PERCENTILE = 10.0
_OVER_QUIET = 2.0
_LOWEST_LIMIT = 0.003
_HIGHEST_LIMIT = 0.03


def read_recording(data: bytes) -> Samples:
    """Returns the samples of the WAV in data, from -1 to 1. Raises AudioInvalidError unless it is an uncompressed WAV
    with 16-bit mono samples at 16 kHz, complete, and from 1 to 180 seconds long."""
    try:
        with wave.open(io.BytesIO(data), "rb") as source:
            layout = (source.getnchannels(), source.getsampwidth(), source.getframerate())
            count = source.getnframes()
            # The length is checked before the samples are read, and it is the header's: a cut file has fewer.
            if layout != (1, _SAMPLE_BYTES, RECORDING_RATE):
                raise AudioInvalidError("the recording is not 16-bit mono at 16 kHz")
            if not MIN_RECORDING_S * RECORDING_RATE <= count <= MAX_RECORDING_S * RECORDING_RATE:
                raise AudioInvalidError("the recording is too short or too long")
            frames = source.readframes(count)
    except (wave.Error, EOFError, ValueError, RuntimeError):
        # The reader raises these four for a damaged file, depending on where the damage is.
        raise AudioInvalidError("the recording is not a WAV file") from None
    if len(frames) != count * _SAMPLE_BYTES:
        raise AudioInvalidError("the recording is cut short")
    return (np.frombuffer(frames, dtype="<i2") / _FULL_SCALE).astype(np.float32)


def speech_ms(samples: Samples) -> int:
    """Returns how many milliseconds of a recording at 16 kHz stand out from its quiet, or 0 when they are fewer than
    MIN_SPEECH_MS. A recording without speech must not reach the model, which can write words that nobody said."""
    size = RECORDING_RATE * FRAME_MS // 1000
    count = len(samples) // size
    if count == 0:
        return 0
    # Cheap microphones add a constant to every sample, which is no sound but would count as energy.
    centred = samples - samples.mean()
    levels = np.sqrt(np.square(centred[: count * size].reshape(count, size)).mean(axis=1))
    quiet = float(np.percentile(levels, _QUIET_PERCENTILE))
    limit = min(max(quiet * _OVER_QUIET, _LOWEST_LIMIT), _HIGHEST_LIMIT)
    active = int(np.count_nonzero(levels > limit)) * FRAME_MS
    return active if active >= MIN_SPEECH_MS else 0


def join(parts: Sequence[Samples], rate: int, pause_s: float) -> Samples:
    """Returns the parts one after the other with pause_s seconds of silence between them."""
    silence: Samples = np.zeros(int(rate * pause_s), dtype=np.float32)
    pieces: list[Samples] = []
    for part in parts:
        if pieces:
            pieces.append(silence)
        pieces.append(part)
    return np.concatenate(pieces) if pieces else np.zeros(0, dtype=np.float32)


def write_wav(samples: Samples, rate: int) -> bytes:
    """Returns the samples as a WAV with 16-bit mono samples at rate. Samples outside -1 to 1 are clipped. Raises
    EngineFailedError when there is no sample or one is not a number, which no engine means as a sound."""
    if len(samples) == 0 or not np.isfinite(samples).all():
        raise EngineFailedError("the engine returned no sound")
    target = io.BytesIO()
    with wave.open(target, "wb") as sink:
        sink.setnchannels(1)
        sink.setsampwidth(_SAMPLE_BYTES)
        sink.setframerate(rate)
        sink.writeframes((np.clip(samples, -1.0, 1.0) * 32767.0).astype("<i2").tobytes())
    return target.getvalue()
