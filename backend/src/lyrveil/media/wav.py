"""Reads the header of an uploaded recording and draws its waveform.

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

_NOT_WAV = "Il vocale deve essere un file WAV non compresso, mono, a 16 bit e 16 kHz."
_DAMAGED = "Il vocale è incompleto o danneggiato. Registralo di nuovo."
_TOO_SHORT = "Il vocale dura meno di un secondo."
_TOO_LONG = f"Il vocale dura più di {MAX_RECORDING_S // 60} minuti."
_TOO_LARGE = f"Il vocale supera i {MAX_RECORDING_BYTES // 1_000_000} MB."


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
        raise PayloadTooLargeError(_TOO_LARGE)
    if len(data) < _RIFF_HEADER or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        raise UnsupportedMediaError(_NOT_WAV)
    if int.from_bytes(data[4:8], "little") + _CHUNK_HEADER != len(data):
        raise ValidationFailedError(_DAMAGED)
    samples = _samples(data)
    count = len(samples)
    if count < MIN_RECORDING_S * RECORDING_RATE:
        raise ValidationFailedError(_TOO_SHORT)
    if count > MAX_RECORDING_S * RECORDING_RATE:
        raise ValidationFailedError(_TOO_LONG)
    return Recording(duration_ms=count * 1000 // RECORDING_RATE, waveform=_waveform(samples))


def _samples(data: bytes) -> "array[int]":
    """Returns the samples of the one `data` chunk, which must follow the one `fmt ` chunk. Every chunk must end inside
    the file."""
    offset = _RIFF_HEADER
    described = False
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
            if described or found is not None:
                raise ValidationFailedError(_DAMAGED)
            _check_format(data[start : start + size])
            described = True
        elif name == b"data":
            if not described or found is not None or size % _SAMPLE_BYTES:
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
    return samples


def _check_format(chunk: bytes) -> None:
    """Raises UnsupportedMediaError unless the `fmt ` chunk describes 16-bit mono PCM at 16 kHz."""
    if len(chunk) < _FORMAT_BYTES:
        raise UnsupportedMediaError(_NOT_WAV)
    expected = (_PCM, 1, RECORDING_RATE, RECORDING_RATE * _SAMPLE_BYTES, _SAMPLE_BYTES, 8 * _SAMPLE_BYTES)
    if struct.unpack_from("<HHIIHH", chunk) != expected:
        raise UnsupportedMediaError(_NOT_WAV)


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
