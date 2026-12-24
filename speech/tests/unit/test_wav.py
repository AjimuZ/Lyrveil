"""The WAV reader and writer, and the gate that keeps a recording without speech away from the model."""

import io
import wave

import numpy as np
import pytest

from lyrveil_speech.errors import AudioInvalidError, EngineFailedError
from lyrveil_speech.wav import (
    MAX_RECORDING_BYTES,
    MAX_RECORDING_S,
    RECORDING_RATE,
    Samples,
    join,
    read_recording,
    speech_ms,
    write_wav,
)


def wav(seconds: float = 2.0, *, rate: int = RECORDING_RATE, channels: int = 1, width: int = 2) -> bytes:
    """Returns a silent WAV with the given layout."""
    target = io.BytesIO()
    with wave.open(target, "wb") as sink:
        sink.setnchannels(channels)
        sink.setsampwidth(width)
        sink.setframerate(rate)
        sink.writeframes(b"\x00" * (int(seconds * rate) * channels * width))
    return target.getvalue()


def tone(seconds: float, level: float) -> Samples:
    """Returns a 220 Hz tone whose highest sample is level."""
    time = np.arange(int(seconds * RECORDING_RATE)) / RECORDING_RATE
    return (level * np.sin(2 * np.pi * 220 * time)).astype(np.float32)


def silence(seconds: float) -> Samples:
    return np.zeros(int(seconds * RECORDING_RATE), dtype=np.float32)


def noise(seconds: float, level: float) -> Samples:
    """Returns an even noise with the given mean level, the same at every call."""
    values = np.random.default_rng(7).normal(0.0, level, int(seconds * RECORDING_RATE))
    return values.astype(np.float32)


def test_a_recording_becomes_samples_from_minus_one_to_one() -> None:
    target = io.BytesIO()
    with wave.open(target, "wb") as sink:
        sink.setnchannels(1)
        sink.setsampwidth(2)
        sink.setframerate(RECORDING_RATE)
        sink.writeframes(np.tile(np.array([-32768, 0, 16384], dtype="<i2"), RECORDING_RATE).tobytes())
    samples = read_recording(target.getvalue())
    assert samples.dtype == np.float32
    assert samples[:3].tolist() == [-1.0, 0.0, 0.5]


@pytest.mark.parametrize("seconds", [1, MAX_RECORDING_S], ids=["shortest", "longest"])
def test_the_shortest_and_the_longest_recording_are_accepted(seconds: int) -> None:
    data = wav(seconds)
    assert len(data) <= MAX_RECORDING_BYTES
    assert len(read_recording(data)) == seconds * RECORDING_RATE


@pytest.mark.parametrize(
    "data",
    [
        b"",
        b"RIFF",
        b"not a sound at all, only some text",
        b"\x1aE\xdf\xa3" + b"\x00" * 64,
        wav(rate=44_100),
        wav(channels=2),
        wav(width=1),
        wav(0.99),
        wav(MAX_RECORDING_S + 0.01),
        wav()[:-2],
        wav()[:30],
    ],
    ids=["empty", "header-cut", "text", "webm", "rate", "stereo", "8-bit", "short", "long", "cut", "format-cut"],
)
def test_anything_else_is_refused(data: bytes) -> None:
    with pytest.raises(AudioInvalidError):
        read_recording(data)


def test_silence_has_no_speech() -> None:
    assert speech_ms(silence(3)) == 0


def test_an_even_noise_has_no_speech() -> None:
    assert speech_ms(noise(3, 0.01)) == 0


def test_a_constant_added_by_the_microphone_is_no_speech() -> None:
    assert speech_ms(silence(3) + np.float32(0.2)) == 0


def test_a_sound_between_two_pauses_is_measured() -> None:
    heard = speech_ms(np.concatenate([silence(1), tone(1, 0.3), silence(1)]))
    assert 990 <= heard <= 1050


def test_a_quiet_voice_over_a_quiet_noise_is_heard() -> None:
    room = noise(3, 0.002)
    room[RECORDING_RATE : 2 * RECORDING_RATE] += tone(1, 0.03)
    assert 900 <= speech_ms(room) <= 1100


def test_a_recording_without_any_pause_is_heard() -> None:
    assert speech_ms(tone(3, 0.3)) == 3000


def test_a_click_is_no_speech() -> None:
    assert speech_ms(np.concatenate([silence(1), tone(0.1, 0.8), silence(1)])) == 0


def test_the_parts_of_a_text_are_joined_with_a_pause() -> None:
    part: Samples = np.ones(2, dtype=np.float32)
    assert join([part, part], rate=10, pause_s=0.3).tolist() == [1.0, 1.0, 0.0, 0.0, 0.0, 1.0, 1.0]
    assert join([part], rate=10, pause_s=0.3).tolist() == [1.0, 1.0]
    assert len(join([], rate=10, pause_s=0.3)) == 0


def test_the_answer_is_a_16_bit_mono_wav_and_loud_samples_are_clipped() -> None:
    with wave.open(io.BytesIO(write_wav(np.array([0.0, 2.0, -2.0], dtype=np.float32), 44_100)), "rb") as source:
        assert (source.getnchannels(), source.getsampwidth(), source.getframerate()) == (1, 2, 44_100)
        assert np.frombuffer(source.readframes(3), dtype="<i2").tolist() == [0, 32767, -32767]


@pytest.mark.parametrize("samples", [[], [0.1, float("nan")], [float("inf")]], ids=["nothing", "nan", "infinite"])
def test_samples_that_are_no_sound_are_an_engine_failure(samples: list[float]) -> None:
    with pytest.raises(EngineFailedError):
        write_wav(np.array(samples, dtype=np.float32), 44_100)
