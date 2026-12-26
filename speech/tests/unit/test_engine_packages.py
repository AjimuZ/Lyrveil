"""The three engine packages as they are installed: their native libraries load in one process, and they have the names
and arguments that the adapters use. No model of the catalog is needed, so nothing is transcribed or spoken. ONNX
Runtime runs a model of one node, which this module writes byte by byte."""

import inspect
import threading
from pathlib import Path
from typing import Any

import numpy as np
import onnxruntime
import pytest
import sherpa_onnx
import transcribe_cpp

from lyrveil_speech.errors import EngineFailedError
from lyrveil_speech.look import PICTURE_BYTES, SIDE, PictureReader, Pixels, TaggerEngine
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.speech import FILES, SupertonicEngine

voice_api: Any = sherpa_onnx
picture_api: Any = onnxruntime


def varint(number: int) -> bytes:
    """Returns number as protobuf writes it."""
    written = bytearray()
    while number > 0x7F:
        written.append(number & 0x7F | 0x80)
        number >>= 7
    return bytes([*written, number])


def field(number: int, content: int | bytes) -> bytes:
    """Returns one field of a protobuf message: a number, or bytes such as a text or another message."""
    if isinstance(content, int):
        return varint(number << 3) + varint(content)
    return varint(number << 3 | 2) + varint(len(content)) + content


def floats(name: bytes, *sides: int) -> bytes:
    """Returns the ValueInfoProto of an array of 32-bit floats, with one more side of any length before `sides`."""
    shape = field(1, field(2, b"batch")) + b"".join(field(1, field(1, side)) for side in sides)
    return field(1, name) + field(2, field(1, field(1, 1) + field(2, shape)))


def averaging_model(*sides: int) -> bytes:
    """Returns an ONNX file whose only node, ReduceMean, answers the average over the first two of `sides`: the average
    of each color, for a picture as the service sends it. The numbers are those of onnx.proto."""
    axes = field(1, b"axes") + field(8, 1) + field(8, 2) + field(20, 7)
    keep = field(1, b"keepdims") + field(3, 0) + field(20, 2)
    node = field(1, b"input") + field(2, b"output") + field(4, b"ReduceMean") + field(5, axes) + field(5, keep)
    values = field(11, floats(b"input", *sides)) + field(12, floats(b"output", sides[-1]))
    graph = field(1, node) + field(2, b"average") + values
    # Version 8 of the format, version 13 of the operators.
    return field(1, 8) + field(7, graph) + field(8, field(1, b"") + field(2, 13))


@pytest.fixture
def pixels() -> Pixels:
    """A picture of one color: blue 10, green 20, red 30."""
    return np.full((1, SIDE, SIDE, 3), [10, 20, 30], dtype=np.float32)


def test_the_picture_engine_gives_the_row_of_the_model(tmp_path: Path, pixels: Pixels) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(averaging_model(SIDE, SIDE, 3))
    engine = TaggerEngine(model)
    scores = engine.run(pixels, lambda: False)
    assert (scores.shape, scores.dtype) == ((3,), np.dtype(np.float32))
    assert scores.tolist() == pytest.approx([10.0, 20.0, 30.0], rel=1e-3)
    engine.close()


@pytest.mark.parametrize("sides", [(3, SIDE, SIDE), (224, 224, 3)], ids=["colors first", "another size"])
def test_the_picture_engine_refuses_a_model_for_another_picture(tmp_path: Path, sides: tuple[int, ...]) -> None:
    model = tmp_path / "model.onnx"
    model.write_bytes(averaging_model(*sides))
    with pytest.raises(EngineFailedError, match="expected shape"):
        TaggerEngine(model)


def test_a_reading_that_is_told_to_end_raises(pixels: Pixels) -> None:
    session = picture_api.InferenceSession(averaging_model(SIDE, SIDE, 3), providers=["CPUExecutionProvider"])
    options = picture_api.RunOptions()
    assert options.terminate is False
    options.terminate = True
    with pytest.raises(Exception, match="terminate"):
        session.run(["output"], {"input": pixels}, options)


def test_the_image_holds_none_of_the_example_models_of_the_package() -> None:
    package = Path(onnxruntime.__file__).parent
    assert [path.name for path in package.rglob("*.onnx")] == []


@pytest.mark.anyio
async def test_a_damaged_picture_model_is_a_code_and_not_the_end_of_the_process(full_store: ModelStore) -> None:
    reader = PictureReader(full_store)
    with pytest.raises(EngineFailedError, match="look engine"):
        await reader.read(bytes(PICTURE_BYTES), threading.Event())
    reader.close()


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
