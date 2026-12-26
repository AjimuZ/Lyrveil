"""The character picture of ADR 0073: a PNG whose image is a character's primary avatar and whose one `iTXt` chunk,
keyword `lyrveil.character`, holds the character's `lyrveil.character` document as JSON. This module reads and writes
the container only; the exchange service validates the document. It imports no database code, so the Forgia
personaggi app writes the file with this same code. lyrveil.media.ai_card_file reads another application's PNG with the
same walk over the chunks."""

import json
import struct
import zlib
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from typing import Any

from lyrveil.domain.errors import ImportInvalidError
from lyrveil.domain.exchange import MAX_IMPORT_BYTES
from lyrveil.media.images import to_png_with_itxt

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHUNK_KEYWORD = "lyrveil.character"
PICTURE_SUFFIX = ".lyrveil.png"
PICTURE_MEDIA_TYPE = "image/png"
TEXT_CHUNKS = frozenset({b"tEXt", b"zTXt", b"iTXt"})
_MAX_CHUNK_LENGTH = 2**31 - 1

_NOT_PNG = "Il file non è un'immagine PNG valida."
_NO_CHARACTER = "L'immagine non contiene un personaggio di Lyrveil."
_TWICE = "L'immagine contiene più di un personaggio."
_BROKEN = "Il personaggio dentro l'immagine è danneggiato."
_TOO_LARGE = "Il personaggio dentro l'immagine supera i 64 MB."


@dataclass(frozen=True)
class ReadPicture:
    """A character picture taken apart: `image` is the PNG without any text chunk, the picture alone, and `document` the
    UTF-8 text of the `lyrveil.character` chunk, not yet parsed."""

    image: bytes
    document: bytes


def is_png(data: bytes) -> bool:
    """Returns whether `data` starts with the PNG signature; it says nothing of the rest."""
    return data.startswith(PNG_SIGNATURE)


def write_picture(image: bytes, document: Mapping[str, Any]) -> bytes:
    """Returns the character picture of `document` with the image `image` (PNG, JPEG or WebP bytes): the image decoded
    with the upload limits and saved as PNG without metadata of its own, plus one compressed `iTXt` chunk
    `lyrveil.character` with `document` as compact UTF-8 JSON, its keys in their order.

    Raises UnsupportedMediaError for an image that is not PNG, JPEG or WebP or does not decode, and PayloadTooLargeError
    over the upload limits. `document` is written as given; the caller validates it.
    """
    return to_png_with_itxt(image, CHUNK_KEYWORD, json.dumps(document, ensure_ascii=False, separators=(",", ":")))


def png_chunks(data: bytes) -> Iterator[tuple[bytes, bytes, bytes]]:
    """Yields the type, the body and the whole bytes of each chunk of the PNG `data`, up to `IEND` included. The length
    and the CRC of a chunk are checked before it is given, and bytes after `IEND` are ignored. Raises
    ImportInvalidError, with an Italian detail, where the bytes stop being a PNG."""
    if not is_png(data):
        raise ImportInvalidError(_NOT_PNG)
    offset = len(PNG_SIGNATURE)
    kind = b""
    while kind != b"IEND":
        if offset + 12 > len(data):
            raise ImportInvalidError(_NOT_PNG)
        length, kind = struct.unpack(">I4s", data[offset : offset + 8])
        end = offset + 12 + length
        if length > _MAX_CHUNK_LENGTH or end > len(data):
            raise ImportInvalidError(_NOT_PNG)
        body = data[offset + 8 : offset + 8 + length]
        (crc,) = struct.unpack(">I", data[offset + 8 + length : end])
        if zlib.crc32(kind + body) != crc:
            raise ImportInvalidError(_NOT_PNG)
        yield kind, body, data[offset:end]
        offset = end


def read_picture(data: bytes) -> ReadPicture:
    """Returns the picture and the document text of the character picture `data`. Every chunk's length and CRC are
    checked up to `IEND`; bytes after it are ignored, and so are the image's other text chunks.

    Raises ImportInvalidError, with an Italian detail, for bytes that are not a whole PNG, a PNG without a
    `lyrveil.character` chunk or with two, a chunk that does not decompress, and a document over 64 MB once inflated.
    """
    kept = [PNG_SIGNATURE]
    document: bytes | None = None
    keyword = CHUNK_KEYWORD.encode("latin-1")
    for kind, body, whole in png_chunks(data):
        if kind not in TEXT_CHUNKS:
            kept.append(whole)
        elif kind == b"iTXt" and body.split(b"\0", 1)[0] == keyword:
            if document is not None:
                raise ImportInvalidError(_TWICE)
            document = itxt_text(body)
    if document is None:
        raise ImportInvalidError(_NO_CHARACTER)
    return ReadPicture(b"".join(kept), document)


def itxt_text(body: bytes) -> bytes:
    """Returns the text of an `iTXt` chunk body (keyword, NUL, flag, method, language, NUL, translated keyword, NUL,
    text), inflated when the flag says so. Raises ImportInvalidError as read_picture documents."""
    try:
        _, rest = body.split(b"\0", 1)
        flag, method = rest[0], rest[1]
        _, rest = rest[2:].split(b"\0", 1)
        _, text = rest.split(b"\0", 1)
    except (ValueError, IndexError):
        raise ImportInvalidError(_BROKEN) from None
    if flag == 0:
        return text
    if flag != 1 or method != 0:
        raise ImportInvalidError(_BROKEN)
    return inflated(text)


def inflated(compressed: bytes) -> bytes:
    """Returns what the zlib stream `compressed` holds. Raises ImportInvalidError when it is broken or holds more than
    64 MB; no more than that is ever kept in memory."""
    inflater = zlib.decompressobj()
    try:
        whole = inflater.decompress(compressed, MAX_IMPORT_BYTES + 1)
    except zlib.error:
        raise ImportInvalidError(_BROKEN) from None
    if len(whole) > MAX_IMPORT_BYTES or inflater.unconsumed_tail:
        raise ImportInvalidError(_TOO_LARGE)
    return whole
