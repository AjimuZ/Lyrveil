"""T-CHR-15 without a database: the character picture's container (ADR 0073) and the portrait the Forgia personaggi app
draws. A picture is a PNG of the image with one compressed `iTXt` chunk `lyrveil.character`; reading it gives back the
image without text chunks and the document; a broken PNG, a PNG without the chunk or with two, a chunk that does not
inflate and a document over 64 MB are refused; the portrait is square, in the house style, says `adult` and keeps the
safety negative."""

import io
import json
import struct
import zlib
from typing import Any

import pytest
from PIL import Image

from lyrveil.domain.card import CharacterCard
from lyrveil.domain.errors import ImportInvalidError
from lyrveil.images.portrait import PORTRAIT_SCENE, portrait
from lyrveil.images.workflows import MAX_SEED
from lyrveil.media.character_picture import (
    CHUNK_KEYWORD,
    PNG_SIGNATURE,
    is_png,
    read_picture,
    write_picture,
)
from lyrveil.policy.allowed import HOUSE_STYLE
from lyrveil.policy.forbidden import SAFETY_NEGATIVE

DOCUMENT: dict[str, Any] = {"format": "lyrveil.character", "format_version": 1, "character": {"nome": "Nerea è qui"}}


def image(image_format: str = "PNG", size: tuple[int, int] = (40, 30)) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", size, (200, 40, 40)).save(buffer, image_format)
    return buffer.getvalue()


def chunk(kind: bytes, body: bytes) -> bytes:
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))


def itxt(text: bytes, compressed: bool = True, keyword: str = CHUNK_KEYWORD) -> bytes:
    payload = zlib.compress(text) if compressed else text
    return chunk(b"iTXt", keyword.encode() + b"\0" + bytes([int(compressed), 0]) + b"\0\0" + payload)


def with_chunks(png: bytes, *extra: bytes) -> bytes:
    """`png` with `extra` chunks inserted right before IEND."""
    end = png.rindex(b"IEND") - 4
    return png[:end] + b"".join(extra) + png[end:]


def chunk_kinds(png: bytes) -> list[bytes]:
    kinds, offset = [], len(PNG_SIGNATURE)
    while offset < len(png):
        (length,) = struct.unpack(">I", png[offset : offset + 4])
        kinds.append(png[offset + 4 : offset + 8])
        offset += 12 + length
    return kinds


def test_a_picture_holds_the_image_and_the_document_in_one_compressed_chunk() -> None:
    written = write_picture(image("JPEG"), DOCUMENT)
    assert is_png(written)
    assert chunk_kinds(written).count(b"iTXt") == 1
    assert b"Nerea" not in written  # compressed, not plain text
    read = read_picture(written)
    assert json.loads(read.document) == DOCUMENT
    assert b"iTXt" not in chunk_kinds(read.image)
    decoded = Image.open(io.BytesIO(read.image))
    assert (decoded.format, decoded.size) == ("PNG", (40, 30))


def test_other_text_chunks_and_bytes_after_iend_are_ignored() -> None:
    written = with_chunks(write_picture(image(), DOCUMENT), chunk(b"tEXt", b"chara\0e30="), itxt(b"x", keyword="other"))
    read = read_picture(written + b"trailing")
    assert json.loads(read.document) == DOCUMENT
    assert set(chunk_kinds(read.image)) == {b"IHDR", b"IDAT", b"IEND"}


def test_an_uncompressed_chunk_is_read_too() -> None:
    read = read_picture(with_chunks(image(), itxt(json.dumps(DOCUMENT).encode(), compressed=False)))
    assert json.loads(read.document) == DOCUMENT


@pytest.mark.parametrize(
    ("data", "detail"),
    [
        (b"not a png", "non è un'immagine PNG valida"),
        (image("JPEG"), "non è un'immagine PNG valida"),
        (image()[:-20], "non è un'immagine PNG valida"),
        (image(), "non contiene un personaggio"),
        (with_chunks(image(), itxt(b"{}"), itxt(b"{}")), "più di un personaggio"),
        (with_chunks(image(), chunk(b"iTXt", CHUNK_KEYWORD.encode() + b"\0\1\0\0\0not zlib")), "danneggiato"),
        (with_chunks(image(), chunk(b"iTXt", CHUNK_KEYWORD.encode() + b"\0\2")), "danneggiato"),
    ],
)
def test_a_broken_or_foreign_png_is_refused(data: bytes, detail: str) -> None:
    with pytest.raises(ImportInvalidError) as raised:
        read_picture(data)
    assert detail in raised.value.detail


def test_a_wrong_crc_is_refused() -> None:
    data = bytearray(write_picture(image(), DOCUMENT))
    data[-1] ^= 0xFF  # the CRC of IEND
    with pytest.raises(ImportInvalidError):
        read_picture(bytes(data))


def test_a_document_that_inflates_past_64_mb_is_refused() -> None:
    bomb = zlib.compress(b"0" * (64 * 1024 * 1024 + 10), 9)
    data = with_chunks(image(), chunk(b"iTXt", CHUNK_KEYWORD.encode() + b"\0\1\0\0\0" + bomb))
    with pytest.raises(ImportInvalidError) as raised:
        read_picture(data)
    assert "64 MB" in raised.value.detail


def card() -> CharacterCard:
    return CharacterCard.model_validate(
        {
            "identity": {"first_name": "Nerea", "age": 27, "primary_language": "it"},
            "traits": [],
            "communication": {},
            "visual": {
                "subject_tag": "1girl",
                "identity_en": {"hair_color": "red hair", "eye_color": "green eyes"},
                "usual_outfit_en": ["canvas jacket"],
            },
        }
    )


def test_the_portrait_is_a_square_close_up_in_the_house_style() -> None:
    drawn = portrait(card(), 1234)
    assert drawn.seed == 1234
    tags = [tag.strip() for tag in drawn.positive.split(",")]
    assert tags[tags.index("1girl") : tags.index("1girl") + 3] == ["1girl", "solo", "adult"]
    assert all(tag in tags for tag in HOUSE_STYLE)
    assert {"(red hair:1.1)", "(green eyes:1.1)", "canvas jacket", "smile", "looking at viewer", "close-up"} <= set(
        tags
    )
    assert all(term in drawn.negative for term in SAFETY_NEGATIVE)
    nodes = {node["class_type"]: node["inputs"] for node in drawn.workflow.values()}
    assert (nodes["EmptyLatentImage"]["width"], nodes["EmptyLatentImage"]["height"]) == (1024, 1024)
    assert nodes["CheckpointLoaderSimple"]["ckpt_name"] == "NoobAI-XL-v1.1.safetensors"
    assert {node["inputs"]["seed"] for node in drawn.workflow.values() if node["class_type"] == "KSampler"} == {1234}
    assert PORTRAIT_SCENE.framing == "close-up"


def test_the_portrait_of_a_realistic_character_names_the_realistic_checkpoint() -> None:
    anime = card()
    realistic = anime.model_copy(update={"visual": anime.visual.model_copy(update={"render_style": "realistic"})})
    drawn = portrait(realistic, 1234)
    nodes = {node["class_type"]: node["inputs"] for node in drawn.workflow.values()}
    assert nodes["CheckpointLoaderSimple"]["ckpt_name"] == "juggernautXL_ragnarok.safetensors"
    assert drawn.positive.startswith("photograph, ")
    assert all(term in drawn.negative for term in SAFETY_NEGATIVE)


def test_the_portrait_refuses_a_seed_outside_comfyui_range() -> None:
    with pytest.raises(ValueError, match="seed"):
        portrait(card(), MAX_SEED + 1)
