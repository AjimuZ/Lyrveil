"""PictureReader: the port through which services learn what a picture shows, as the scores of a tagging model.

The model runs on the processor, in the optional service of the voice messages (ADR 0116), so callers hold no lease and
must expect every call to fail: nothing that Lyrveil keeps may depend on it. The port knows no tag: which score belongs
to which word is the caller's knowledge. No error message carries a pixel or a score: they hold only endpoint paths,
status codes and reasons.
"""

from typing import ClassVar, Literal, Protocol

# The only picture the model takes: a square of PICTURE_SIDE pixels, 3 bytes for each.
PICTURE_SIDE = 448
PICTURE_BYTES = PICTURE_SIDE * PICTURE_SIDE * 3
# "ready" means that every file of the model is there with the size of the catalog. It does not mean "loaded".
PictureReaderState = Literal["ready", "missing"]


class PictureReaderError(Exception):
    """The picture was not read: the service did not answer in time, refused, failed, or sent something undocumented. It
    may not be installed at all. `code` is what a caller reports."""

    code: ClassVar[str] = "LOOK_UNAVAILABLE"


class PictureModelMissingError(PictureReaderError):
    """The file of the model is not there, or has another size. Only a download changes that."""

    code: ClassVar[str] = "LOOK_MODEL_MISSING"


class PictureReader(Protocol):
    """Reads pictures. Every method raises PictureReaderError or its subclass on failure."""

    async def look_state(self) -> PictureReaderState:
        """Returns whether the model is there. Loads nothing."""
        ...

    async def read_picture(self, pixels: bytes) -> tuple[float, ...]:
        """Returns the outputs of the model for `pixels`, in the model's order: finite numbers, at least one.

        `pixels` is exactly PICTURE_BYTES long: the rows from the top, each pixel as blue, green and red from 0 to 255.
        """
        ...
