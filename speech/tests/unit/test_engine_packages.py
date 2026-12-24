"""The two engine packages as they are installed: their native libraries load, and they have the names and arguments
that the adapters use. No model is needed, so nothing is transcribed or spoken."""

import inspect
from pathlib import Path
from typing import Any

import pytest
import sherpa_onnx
import transcribe_cpp

from lyrveil_speech.errors import EngineFailedError
from lyrveil_speech.speech import FILES, SupertonicEngine

voice_api: Any = sherpa_onnx


def test_the_transcription_package_takes_the_arguments_of_the_adapter() -> None:
    # bind raises TypeError for an argument that the function does not have.
    inspect.signature(transcribe_cpp.Model.__init__).bind(None, "model.gguf", backend="cpu")
    inspect.signature(transcribe_cpp.Model.session).bind(None, n_threads=4)
    inspect.signature(transcribe_cpp.Session.run).bind(None, b"", language="it", timestamps="none")
    inspect.signature(transcribe_cpp.Session.cancel).bind(None)
    inspect.signature(transcribe_cpp.Session.close).bind(None)
    inspect.signature(transcribe_cpp.Model.close).bind(None)


def test_a_run_that_ends_early_carries_its_text() -> None:
    assert transcribe_cpp.Aborted("stopped").partial_result is None
    assert transcribe_cpp.OutputTruncated("full").partial_result is None
    assert issubclass(transcribe_cpp.OutputRepetition, transcribe_cpp.OutputTruncated)


def test_the_transcription_log_can_be_silenced() -> None:
    transcribe_cpp.set_log_callback(None)


def test_a_missing_model_is_an_error_and_not_the_end_of_the_process(tmp_path: Path) -> None:
    with pytest.raises(transcribe_cpp.TranscribeError):
        transcribe_cpp.Model(str(tmp_path / "model.gguf"), backend="cpu")


def test_the_generation_settings_keep_what_the_adapter_assigns() -> None:
    config = voice_api.GenerationConfig()
    config.sid = 7
    config.num_steps = 8
    config.speed = 1.25
    config.extra = {"lang": "it", "seed": "7"}
    assert (config.sid, config.num_steps, config.speed) == (7, 8, 1.25)
    assert dict(config.extra) == {"lang": "it", "seed": "7"}


def test_the_voice_engine_refuses_missing_files_without_ending_the_process(tmp_path: Path) -> None:
    with pytest.raises(EngineFailedError, match="refuses its files"):
        SupertonicEngine({name: tmp_path / name for name in FILES.values()})


@pytest.mark.parametrize("name", ["generate", "sample_rate", "num_speakers"])
def test_the_voice_engine_has_the_members_the_adapter_uses(name: str) -> None:
    assert hasattr(voice_api.OfflineTts, name)
