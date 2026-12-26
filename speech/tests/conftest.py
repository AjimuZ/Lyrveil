"""Fixtures shared by the speech tests: sounds made of numbers, and a models volume with three tiny profiles."""

import io
import wave
from collections.abc import Mapping
from pathlib import Path

import numpy as np
import pytest

from lyrveil_speech.profiles import LISTS, ModelProfile, ModelStore, Task
from lyrveil_speech.speech import FILES
from lyrveil_speech.wav import RECORDING_RATE, Samples


@pytest.fixture
def anyio_backend() -> str:
    """The service runs on asyncio only."""
    return "asyncio"


def _recording(samples: Samples) -> bytes:
    target = io.BytesIO()
    with wave.open(target, "wb") as sink:
        sink.setnchannels(1)
        sink.setsampwidth(2)
        sink.setframerate(RECORDING_RATE)
        sink.writeframes((samples * 32767.0).astype("<i2").tobytes())
    return target.getvalue()


@pytest.fixture
def silent_recording() -> bytes:
    """Two seconds of nothing."""
    return _recording(np.zeros(2 * RECORDING_RATE, dtype=np.float32))


@pytest.fixture
def spoken_recording() -> bytes:
    """Two seconds, the second of which holds a loud tone in the place of a voice."""
    samples = np.zeros(2 * RECORDING_RATE, dtype=np.float32)
    time = np.arange(RECORDING_RATE) / RECORDING_RATE
    samples[RECORDING_RATE:] = 0.5 * np.sin(2 * np.pi * 220 * time)
    return _recording(samples)


@pytest.fixture
def profiles() -> Mapping[Task, ModelProfile]:
    """The three tasks with files of a few bytes in the place of the models."""
    return {
        "transcription": ModelProfile(id="tiny-ears", files={"model.gguf": 5}),
        "speech": ModelProfile(id="tiny-voice", files=dict.fromkeys(FILES.values(), 5)),
        "look": ModelProfile(id="tiny-eyes", files={"model.onnx": 5}),
    }


@pytest.fixture
def empty_store(tmp_path: Path, profiles: Mapping[Task, ModelProfile]) -> ModelStore:
    """A models volume without any file."""
    return ModelStore(tmp_path, profiles)


@pytest.fixture
def full_store(tmp_path: Path, profiles: Mapping[Task, ModelProfile]) -> ModelStore:
    """A models volume with every file of the three profiles at its exact size."""
    for task, profile in profiles.items():
        folder = tmp_path / LISTS[task] / profile.id
        folder.mkdir(parents=True)
        for name, size in profile.files.items():
            (folder / name).write_bytes(b"x" * size)
    return ModelStore(tmp_path, profiles)
