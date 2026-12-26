"""The failures the service answers with, each with its code and HTTP status of docs/runtime-contracts.md."""

from typing import ClassVar


class SpeechError(Exception):
    """A failure with a code for the caller. Its message is for the log: it never holds a text, a transcript, a
    sound, a pixel or a score."""

    code: ClassVar[str]
    status: ClassVar[int]


class AudioInvalidError(SpeechError):
    """The recording is not the documented WAV, or its length or language is not accepted."""

    code = "AUDIO_INVALID"
    status = 400


class TextInvalidError(SpeechError):
    """The request to speak breaks a limit: the text, the language, the voice, the speed, the steps or the seed."""

    code = "TEXT_INVALID"
    status = 400


class PictureInvalidError(SpeechError):
    """The body is not exactly the pixels of one picture of the documented size."""

    code = "PICTURE_INVALID"
    status = 400


class ModelMissingError(SpeechError):
    """A file of the model is missing or has another size than the catalog says."""

    code = "MODEL_MISSING"
    status = 503


class EngineFailedError(SpeechError):
    """An engine failed, was stopped, or did not finish in time."""

    code = "FAILED"
    status = 500
