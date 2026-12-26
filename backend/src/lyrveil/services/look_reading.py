"""Reads the look of a character from a picture that the user gives (ADR 0116): the picture becomes pixels, a
PictureReader scores them, and the rules of lyrveil.images.look turn the scores into words for the card.

The picture, its pixels and its scores live only in the memory of the call. Nothing here writes a file, a row or a log
line, so nothing tells later what a picture showed.
"""

from functools import partial
from typing import Literal

import anyio
from anyio import to_thread

from lyrveil.domain.errors import DomainError
from lyrveil.images.look import Look, LookLanguage, read_look
from lyrveil.media.images import reader_pixels
from lyrveil.ports.picture_reader import PICTURE_SIDE, PictureModelMissingError, PictureReader, PictureReaderError

# "missing" means that the service answers and a download is needed, "unavailable" that nobody can tell now.
ReadingState = Literal["ready", "missing", "unavailable"]
# How long the answer about the model waits for the service, which is optional.
STATE_TIMEOUT_S = 3.0
_FAILURES = {
    PictureReaderError.code: "Il servizio che legge le immagini non risponde. Riprova tra poco.",
    PictureModelMissingError.code: "Il modello che legge le immagini non è stato scaricato.",
}


class LookNotReadError(DomainError):
    """The picture is fine and nobody read it (503). `code` is that of the port, `LOOK_MODEL_MISSING` when only a
    download helps and `LOOK_UNAVAILABLE` for the rest, also when there is no service at all."""

    status = 503

    def __init__(self, code: str = PictureReaderError.code) -> None:
        super().__init__(_FAILURES.get(code, _FAILURES[PictureReaderError.code]))
        self.code = code


async def reading_state(reader: PictureReader | None) -> ReadingState:
    """Returns whether a picture can be read now, and why not. A service that is not there, fails or takes too long is a
    normal state, "unavailable"."""
    if reader is not None:
        with anyio.move_on_after(STATE_TIMEOUT_S):
            try:
                return await reader.look_state()
            except PictureModelMissingError:
                return "missing"
            except PictureReaderError:
                return "unavailable"
    return "unavailable"


async def look_of_picture(
    reader: PictureReader | None, data: bytes, declared_type: str | None, language: LookLanguage
) -> Look:
    """Returns what the picture `data` proposes for a card, with the texts in `language`.

    `declared_type` is the media type that the browser sent. Raises the errors of an upload for a file that is not an
    accepted picture (lyrveil.media.images), PictureRefusedError for one that Lyrveil does not use for a character, and
    LookNotReadError when `reader` gives no scores, or not those of the model that the list of the tags belongs to.
    """
    # Decoding up to 8192 x 8192 pixels takes a while, so the event loop does not wait for it.
    pixels = await to_thread.run_sync(partial(reader_pixels, data, declared_type, PICTURE_SIDE))
    if reader is None:
        raise LookNotReadError
    try:
        scores = await reader.read_picture(pixels)
    except PictureReaderError as error:
        raise LookNotReadError(error.code) from error
    try:
        return read_look(scores, language)
    except ValueError as error:
        raise LookNotReadError from error
