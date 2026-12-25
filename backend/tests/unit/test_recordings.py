"""T-VOC-04 and T-VOC-10, the part without a database: which uploads, and which sounds of the speech service, are the
documented WAV, and their length and waveform."""

import io
import struct
import wave

import pytest

from lyrveil.domain.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationFailedError
from lyrveil.domain.voice import MAX_RECORDING_BYTES, WAVEFORM_BARS
from lyrveil.media.wav import read_recording, read_speech

SECOND = 16_000
FORMAT = struct.pack("<HHIIHH", 1, 1, SECOND, 2 * SECOND, 2, 16)


def recording(samples: bytes | None = None, *, seconds: int = 1, rate: int = SECOND, channels: int = 1) -> bytes:
    """Returns `samples`, or `seconds` of a square wave, as a WAV file with 16-bit samples."""
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(channels)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(samples if samples is not None else struct.pack("<2h", 8000, -8000) * (rate * seconds // 2))
    return out.getvalue()


def riff(*chunks: tuple[bytes, bytes]) -> bytes:
    """Returns a RIFF/WAVE file with `chunks`, each a name and its bytes."""
    body = b"WAVE"
    for name, data in chunks:
        body += name + struct.pack("<I", len(data)) + data + b"\0" * (len(data) % 2)
    return b"RIFF" + struct.pack("<I", len(body)) + body


def test_the_length_and_the_waveform_come_from_the_samples() -> None:
    quarter = SECOND // 4
    samples = struct.pack(
        f"<{SECOND}h", *([0] * quarter), *([10_000] * quarter), *([-20_000] * quarter), *[0] * quarter
    )
    found = read_recording(recording(samples))
    assert found.duration_ms == 1000
    assert len(found.waveform) == WAVEFORM_BARS
    assert found.waveform == (0,) * 16 + (50,) * 16 + (100,) * 16 + (0,) * 16


def test_a_nearly_silent_recording_draws_a_low_waveform() -> None:
    assert set(read_recording(recording(bytes(2 * SECOND))).waveform) == {0}
    assert set(read_recording(recording(struct.pack("<h", 164) * SECOND)).waveform) == {10}
    # The lowest sample has no positive twin in 16 bits.
    assert set(read_recording(recording(struct.pack("<h", -32768) * SECOND)).waveform) == {100}


def test_the_limits_of_the_length_are_included() -> None:
    assert read_recording(recording(bytes(2 * SECOND * 180))).duration_ms == 180_000
    for samples in (bytes(2 * SECOND - 2), bytes(2 * SECOND * 180 + 2)):
        with pytest.raises(ValidationFailedError):
            read_recording(recording(samples))


def test_other_chunks_around_the_samples_are_passed_over() -> None:
    samples = bytes(2 * SECOND)
    found = read_recording(riff((b"fmt ", FORMAT), (b"LIST", b"abc"), (b"data", samples), (b"id3 ", b"x")))
    assert found.duration_ms == 1000


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"", id="nothing"),
        pytest.param(b"\x1aE\xdf\xa3" + bytes(100), id="WebM"),
        pytest.param(b"RIFF" + struct.pack("<I", 40) + b"AVI " + bytes(36), id="another RIFF"),
        pytest.param(recording(rate=44_100), id="another rate"),
        pytest.param(recording(channels=2), id="stereo"),
        pytest.param(
            riff((b"fmt ", struct.pack("<HHIIHH", 3, 1, SECOND, 4 * SECOND, 4, 32)), (b"data", bytes(4 * SECOND))),
            id="floating point",
        ),
        pytest.param(riff((b"fmt ", FORMAT[:10]), (b"data", bytes(2 * SECOND))), id="a short format"),
    ],
)
def test_any_other_format_is_refused(data: bytes) -> None:
    with pytest.raises(UnsupportedMediaError):
        read_recording(data)


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(recording()[:-2], id="cut"),
        pytest.param(recording() + b"\0\0", id="more bytes than declared"),
        pytest.param(riff((b"data", bytes(2 * SECOND))), id="no format"),
        pytest.param(riff((b"fmt ", FORMAT)), id="no samples"),
        pytest.param(riff((b"fmt ", FORMAT), (b"data", bytes(2 * SECOND + 1))), id="half a sample"),
        pytest.param(riff((b"fmt ", FORMAT), *[(b"data", bytes(2 * SECOND))] * 2), id="samples twice"),
        pytest.param(
            b"RIFF" + struct.pack("<I", 36 + 2 * SECOND) + recording()[8:40] + b"\xff" * 4 + bytes(2 * SECOND),
            id="samples longer than the file",
        ),
    ],
)
def test_a_file_whose_sizes_do_not_agree_is_refused(data: bytes) -> None:
    with pytest.raises(ValidationFailedError):
        read_recording(data)


def test_a_file_over_the_size_limit_is_refused_before_it_is_read() -> None:
    with pytest.raises(PayloadTooLargeError):
        read_recording(bytes(MAX_RECORDING_BYTES + 1))


@pytest.mark.parametrize("rate", [16_000, 24_000, 44_100, 48_000])
def test_a_sound_of_the_speech_service_has_the_rate_of_its_model(rate: int) -> None:
    found = read_speech(recording(rate=rate, seconds=2))
    assert (found.duration_ms, set(found.waveform), len(found.waveform)) == (2000, {100}, WAVEFORM_BARS)


def test_a_spoken_word_can_be_shorter_than_a_recording() -> None:
    assert read_speech(recording(bytes(2 * 11_025), rate=44_100)).duration_ms == 250
    with pytest.raises(ValidationFailedError):
        read_speech(recording(b"", rate=44_100))


@pytest.mark.parametrize(
    "data",
    [
        pytest.param(b"", id="nothing"),
        pytest.param(recording(rate=96_000), id="a rate over the limit"),
        pytest.param(recording(channels=2, rate=44_100), id="stereo"),
        pytest.param(riff((b"fmt ", struct.pack("<HHIIHH", 1, 1, 0, 0, 2, 16)), (b"data", bytes(200))), id="no rate"),
        pytest.param(
            riff((b"fmt ", struct.pack("<HHIIHH", 1, 1, 44_100, 44_100, 2, 16)), (b"data", bytes(200))),
            id="a rate that does not agree with the bytes of one second",
        ),
    ],
)
def test_a_sound_in_another_format_is_refused(data: bytes) -> None:
    with pytest.raises(UnsupportedMediaError):
        read_speech(data)
