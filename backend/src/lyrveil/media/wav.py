"""Reads the header of an uploaded recording, or of a sound that the speech model made, and draws its waveform.

The one sound format of Lyrveil is WAV with 16-bit mono samples (ADR 0092). The browser converts what it recorded, so
nothing here decodes a compressed file, and a file that is anything else is refused before it is stored.
"""

import struct
import sys
from array import array
from dataclasses import dataclass

from lyrveil.domain.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationFailedError
from lyrveil.domain.voice import (
    MAX_RECORDING_BYTES,
    MAX_RECORDING_S,
    MIN_RECORDING_S,
    RECORDING_RATE,
    WAVEFORM_BARS,
)

MEDIA_TYPE = "audio/wav"
_SAMPLE_BYTES = 2
_PCM = 1
_CHUNK_HEADER = 8
_RIFF_HEADER = 12
_FORMAT_BYTES = 16
# A recording whose loudest sample is below 5% of the full scale is drawn low, because it is nearly silent.
_QUIETEST_PEAK = 1638
_RECORDING_RATES = range(RECORDING_RATE, RECORDING_RATE + 1)
# The voice model gives its own rate, 44.1 kHz. A browser plays each of these.
_SPEECH_RATES = range(8_000, 48_001)

NOT_WAV = "Il vocale deve essere un file WAV non compresso, mono, a 16 bit e 16 kHz."
_DAMAGED = "Il vocale è incompleto o danneggiato. Registralo di nuovo."
_TOO_SHORT = "Il vocale dura meno di un secondo."
_TOO_LONG = f"Il vocale dura più di {MAX_RECORDING_S // 60} minuti."
TOO_LARGE = f"Il vocale supera i {MAX_RECORDING_BYTES // 1_000_000} MB."


@dataclass(frozen=True)
class Recording:
    """What the chat shows of a recording: its length, and WAVEFORM_BARS peaks from 0 to 100."""

    duration_ms: int
    waveform: tuple[int, ...]


def read_recording(data: bytes) -> Recording:
    """Returns the length and the waveform of the WAV in `data`.

    Raises PayloadTooLargeError over MAX_RECORDING_BYTES, UnsupportedMediaError unless it is an uncompressed WAV with
    16-bit mono samples at 16 kHz, and ValidationFailedError when its sizes do not agree with its bytes or it lasts less
    than MIN_RECORDING_S or more than MAX_RECORDING_S seconds. Blocks for up to some tenths of a second.
    """
    if len(data) > MAX_RECORDING_BYTES:
        raise PayloadTooLargeError(TOO_LARGE)
    samples, _ = _samples(data, _RECORDING_RATES)
    count = len(samples)
    if count < MIN_RECORDING_S * RECORDING_RATE:
        raise ValidationFailedError(_TOO_SHORT)
    if count > MAX_RECORDING_S * RECORDING_RATE:
        raise ValidationFailedError(_TOO_LONG)
    return Recording(duration_ms=count * 1000 // RECORDING_RATE, waveform=_waveform(samples))


def read_speech(data: bytes) -> Recording:
    """Returns the length and the waveform of a sound of the speech service: a WAV with 16-bit mono samples, at the rate
    of its model. Raises UnsupportedMediaError or ValidationFailedError when it is not one, or holds no sound to draw.
    Blocks for up to some tenths of a second."""
    samples, rate = _samples(data, _SPEECH_RATES)
    if len(samples) < WAVEFORM_BARS:
        raise ValidationFailedError(_TOO_SHORT)
    return Recording(duration_ms=len(samples) * 1000 // rate, waveform=_waveform(samples))


def _samples(data: bytes, rates: range) -> tuple["array[int]", int]:
    """Returns the samples of the one `data` chunk, which must follow the one `fmt ` chunk, and their rate, one of
    `rates`. Every chunk must end inside the file."""
    if len(data) < _RIFF_HEADER or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise UnsupportedMediaError(NOT_WAV)
    if int.from_bytes(data[4:8], "little") + _CHUNK_HEADER != len(data):
        raise ValidationFailedError(_DAMAGED)
    offset = _RIFF_HEADER
    rate = 0  # 0 until the `fmt ` chunk was read.
    found: bytes | None = None
    while offset < len(data):
        if offset + _CHUNK_HEADER > len(data):
            raise ValidationFailedError(_DAMAGED)
        name = data[offset : offset + 4]
        size = int.from_bytes(data[offset + 4 : offset + _CHUNK_HEADER], "little")
        start = offset + _CHUNK_HEADER
        if start + size > len(data):
            raise ValidationFailedError(_DAMAGED)
        if name == b"fmt ":
            if rate or found is not None:
                raise ValidationFailedError(_DAMAGED)
            rate = _rate(data[start : start + size], rates)
        elif name == b"data":
            if not rate or found is not None or size % _SAMPLE_BYTES:
                raise ValidationFailedError(_DAMAGED)
            found = data[start : start + size]
        # A chunk of an odd size is followed by one byte that fills the pair.
        offset = start + size + size % 2
    if found is None:
        raise ValidationFailedError(_DAMAGED)
    samples = array("h")
    samples.frombytes(found)
    if sys.byteorder == "big":
        samples.byteswap()
    return samples, rate


def _rate(chunk: bytes, rates: range) -> int:
    """Returns the rate of the `fmt ` chunk. Raises UnsupportedMediaError unless it describes 16-bit mono PCM at one of
    `rates`."""
    if len(chunk) < _FORMAT_BYTES:
        raise UnsupportedMediaError(NOT_WAV)
    encoding, channels, rate, *sizes = struct.unpack_from("<HHIIHH", chunk)
    if (encoding, channels, *sizes) != (_PCM, 1, rate * _SAMPLE_BYTES, _SAMPLE_BYTES, 8 * _SAMPLE_BYTES):
        raise UnsupportedMediaError(NOT_WAV)
    if rate not in rates:
        raise UnsupportedMediaError(NOT_WAV)
    return int(rate)


def _waveform(samples: "array[int]") -> tuple[int, ...]:
    """Returns the loudest sample of each of WAVEFORM_BARS equal parts, from 0 to 100 of the loudest of all, so a low
    voice draws a shape too."""
    count = len(samples)
    peaks: list[int] = []
    for bar in range(WAVEFORM_BARS):
        part = samples[bar * count // WAVEFORM_BARS : (bar + 1) * count // WAVEFORM_BARS]
        peaks.append(max(max(part), -min(part)))
    scale = max(*peaks, _QUIETEST_PEAK)
    return tuple(round(peak * 100 / scale) for peak in peaks)
