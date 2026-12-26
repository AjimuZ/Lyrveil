"""The files that hold a Character Card of another application (ADR 0119): a JSON object, or a PNG with that object in
one of its text chunks. From the bytes to the card and to the picture that comes with it; lyrveil.domain.ai_card reads
the object.

Nothing is written, no address in a card is ever opened, and the name of a file says nothing: the bytes do. The
container follows the specification of V3, which puts the JSON as base64 in a `tEXt` chunk `ccv3`, and that of V2, which
calls the chunk `chara`.
"""

import base64
import binascii
import codecs
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from lyrveil.domain.ai_card import AiCard, read_card
from lyrveil.domain.errors import ImportInvalidError, PayloadTooLargeError
from lyrveil.domain.exchange import FORMAT_NAME, MAX_IMPORT_BYTES
from lyrveil.domain.lorebook_format import MAX_JSON_DEPTH, depth_over
from lyrveil.media.character_picture import (
    CHUNK_KEYWORD,
    PNG_SIGNATURE,
    TEXT_CHUNKS,
    inflated,
    is_png,
    itxt_text,
    png_chunks,
)
from lyrveil.media.images import sniff

# The longest JSON of a card. Reading one takes many times its size in memory, and a card of text is far below it; only
# pictures written inside the JSON come near.
MAX_JSON_BYTES = 32 * 1024 * 1024
# In the order in which they are tried: a V3 card repeats itself as V2 for older applications.
_CARD_KEYWORDS = (b"ccv3", b"chara")

TOO_LARGE = "Il file supera i 64 MB."
_JSON_TOO_LARGE = "Il testo della card supera i 32 MB."
_NOT_A_CARD = "Questo file non è una character card. Vanno bene le card V1, V2 e V3 in PNG o JSON."
_ZIP = "I file CHARX non si possono leggere. Nell'app da cui viene, salva la card come PNG o JSON e scegli quel file."
_NO_CARD_IN_PICTURE = (
    "In questa immagine non c'è una card. Succede quando un sito o il telefono la ricomprime: scarica il PNG "
    "originale, senza passare dalla galleria, oppure il file JSON."
)
_BROKEN_CARD = "La card dentro questo file è danneggiata. Scaricala di nuovo, o prova con il file JSON."
_OF_LYRVEIL = "Questo è un personaggio di Lyrveil: aprilo con «Importa un personaggio»."


@dataclass(frozen=True)
class AiCardFile:
    """A file taken apart: `card`, and `picture`, the bytes of the picture that comes with it, not decoded and without
    the card inside, or None."""

    card: AiCard
    picture: bytes | None


def read_card_file(data: bytes) -> AiCardFile:
    """Returns the card and the picture in the bytes of a file.

    Raises PayloadTooLargeError over 64 MB, and ImportInvalidError, whose Italian detail says what to do, for a file
    that holds no card, a card that cannot be read, a `.charx` file and a character of Lyrveil's own.
    """
    if len(data) > MAX_IMPORT_BYTES:
        raise PayloadTooLargeError(TOO_LARGE)
    if is_png(data):
        return _from_png(data)
    if data.startswith(b"PK"):
        raise ImportInvalidError(_ZIP)
    if sniff(data) is not None:
        raise ImportInvalidError(_NO_CARD_IN_PICTURE)
    if not data.removeprefix(codecs.BOM_UTF8).lstrip().startswith(b"{"):
        raise ImportInvalidError(_NOT_A_CARD)
    if len(data) > MAX_JSON_BYTES:
        raise PayloadTooLargeError(_JSON_TOO_LARGE)
    raw = _json_object(data)
    if raw is None:
        raise ImportInvalidError(_BROKEN_CARD)
    if raw.get("format") == FORMAT_NAME:
        raise ImportInvalidError(_OF_LYRVEIL)
    card = read_card(raw)
    if card is None:
        raise ImportInvalidError(_NOT_A_CARD)
    return AiCardFile(card, _main_icon(raw))


def _from_png(data: bytes) -> AiCardFile:
    """Returns the first card that can be read in the chunks of a PNG, `ccv3` before `chara`: a chunk that is broken
    does not spoil a good one. The picture is the PNG without any text chunk."""
    kept = [PNG_SIGNATURE]
    found: list[tuple[bytes, bytes, bytes]] = []
    try:
        for kind, body, whole in png_chunks(data):
            if kind in TEXT_CHUNKS:
                found.append((body.split(b"\0", 1)[0].lower(), kind, body))
            else:
                kept.append(whole)
    except ImportInvalidError:
        raise ImportInvalidError(_BROKEN_CARD) from None
    chunks = [(kind, body) for wanted in _CARD_KEYWORDS for keyword, kind, body in found if keyword == wanted]
    for kind, body in chunks:
        raw = _json_object(_plain_json(_chunk_text(kind, body)))
        card = None if raw is None else read_card(raw)
        if card is not None:
            return AiCardFile(card, b"".join(kept))
    if chunks:
        raise ImportInvalidError(_BROKEN_CARD)
    own = any(keyword == CHUNK_KEYWORD.encode("latin-1") for keyword, _, _ in found)
    raise ImportInvalidError(_OF_LYRVEIL if own else _NO_CARD_IN_PICTURE)


def _chunk_text(kind: bytes, body: bytes) -> bytes:
    """Returns the text of a text chunk, or nothing when it is broken. The specifications want `tEXt`; image editors
    write it again as one of the other two."""
    try:
        if kind == b"iTXt":
            return itxt_text(body)
        text = body.partition(b"\0")[2]
        # A `zTXt` chunk says how it is compressed in one byte, and zlib is the only way there is.
        return inflated(text[1:]) if kind == b"zTXt" else text
    except ImportInvalidError:
        return b""


def _plain_json(text: bytes) -> bytes:
    """Returns the JSON behind the base64 of a chunk, or nothing when it is no base64. Some applications break it into
    lines, leave out the padding, or write the JSON as it is."""
    compact = b"".join(text.split())
    if compact.startswith(b"{"):
        return text
    try:
        return base64.b64decode(compact + b"=" * (-len(compact) % 4), validate=True)
    except binascii.Error:
        return b""


def _json_object(text: bytes) -> dict[str, Any] | None:
    """Returns the object that the UTF-8 `text` holds, or None when it holds none, is longer than MAX_JSON_BYTES or
    nests more than MAX_JSON_DEPTH levels. NaN and the infinities, which JSON does not have, read as null."""
    if len(text) > MAX_JSON_BYTES:
        return None
    try:
        value = json.loads(text.decode("utf-8-sig"), parse_constant=lambda _: None)
    except (ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) and not depth_over(value, MAX_JSON_DEPTH) else None


_PICTURE_DATA = re.compile(r"data:image/[a-z+.-]+;base64,", re.IGNORECASE)


def _main_icon(raw: Mapping[str, Any]) -> bytes | None:
    """Returns the picture that a V3 card holds as text: the asset of type `icon` called `main`, else the first icon.
    None when there is none, or only an address."""
    inner = raw.get("data")
    assets = inner.get("assets") if isinstance(inner, dict) else None
    icons = [
        asset
        for asset in (assets if isinstance(assets, list) else [])
        if isinstance(asset, dict) and asset.get("type") == "icon" and isinstance(asset.get("uri"), str)
    ]
    for icon in sorted(icons, key=lambda asset: asset.get("name") != "main"):
        written = _PICTURE_DATA.match(icon["uri"])
        if written is not None:
            try:
                return base64.b64decode(icon["uri"][written.end() :], validate=True)
            except (binascii.Error, ValueError):
                continue
    return None
