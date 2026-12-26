"""Checks, cleans and re-encodes uploaded images with Pillow, crops stored ones and writes their thumbnails
(docs/security.md, Input validation; docs/character-system.md, Avatars and images). It also turns an upload that is not
stored into the pixels that a picture reader takes (ADR 0116)."""

import hashlib
import io
import logging
import warnings
from dataclasses import dataclass

from PIL import Image, ImageOps, PngImagePlugin

from lyrveil.domain.errors import PayloadTooLargeError, UnsupportedMediaError, ValidationFailedError

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_SIDE = 8192
CROP_SIDE = 512
THUMBNAIL_SIDE = 512
# Pillow warns when an image declares more pixels than this and refuses twice as many. The warning is turned into a
# refusal below, so no image over 8192 x 8192 pixels is ever decoded, whatever its file size.
Image.MAX_IMAGE_PIXELS = MAX_SIDE * MAX_SIDE
# At DEBUG, Pillow writes the values of a picture's EXIF in the log: a place, a name, a description. No level of the log
# may hold them (docs/backend.md, Logging).
logging.getLogger("PIL").setLevel(logging.INFO)

TOO_LARGE_BYTES = "L'immagine supera i 15 MB."
_TOO_LARGE_PIXELS = "L'immagine supera 8192 x 8192 pixel."
_UNSUPPORTED = "Il file non è un'immagine PNG, JPEG o WebP valida."
_CROP_OUTSIDE = "Il ritaglio deve stare dentro l'immagine."
# Keys a decoder reports for the container itself; they are no personal metadata and the encoders write them again.
_CONTAINER_INFO = frozenset({"jfif", "jfif_version", "jfif_unit", "jfif_density", "dpi", "progressive", "progression"})
_ENCODE_QUALITY = 92
_THUMBNAIL_QUALITY = 85


@dataclass(frozen=True)
class ImageFormat:
    """A format uploads may have: Pillow's name for it, its media type and the file extension it is stored with."""

    pillow_name: str
    media_type: str
    extension: str


PNG = ImageFormat("PNG", "image/png", "png")
JPEG = ImageFormat("JPEG", "image/jpeg", "jpg")
WEBP = ImageFormat("WEBP", "image/webp", "webp")
FORMATS = {item.media_type: item for item in (PNG, JPEG, WEBP)}


@dataclass(frozen=True)
class EncodedImage:
    """An image ready to store: the re-encoded file, which holds no metadata, its WebP thumbnail (longest side at most
    THUMBNAIL_SIDE) and what the asset row keeps. `sha256` is the hex hash of `data`."""

    data: bytes
    thumbnail: bytes
    format: ImageFormat
    width: int
    height: int
    sha256: str


def sniff(data: bytes) -> ImageFormat | None:
    """Returns the format the magic bytes at the start of `data` announce, or None when they announce none of the
    three. Pillow is then told to decode that format only, so a file cannot pass as another one."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return PNG
    if data.startswith(b"\xff\xd8\xff"):
        return JPEG
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return WEBP
    return None


def _eight_bits(image: Image.Image) -> Image.Image:
    """Returns a grey `image` of 16 bits a pixel, as a PNG can be, with 8 bits, and any other as it is. Pillow's own
    conversion would not scale the values but cut them at 255, and leave a white picture."""
    if not image.mode.startswith("I"):
        return image
    grey = image.point(lambda value: value / 256).convert("L")
    # The one shade that a PNG calls transparent has 16 bits too.
    if isinstance(grey.info.get("transparency"), int):
        grey.info["transparency"] //= 256
    return grey


def _open_clean(data: bytes, image_format: ImageFormat) -> Image.Image:
    """Returns the first frame of `data` decoded as `image_format`, turned upright by its EXIF orientation, in a new RGB
    or RGBA image whose metadata is empty: no EXIF, ICC profile, XMP or text chunks survive.

    Raises PayloadTooLargeError when the declared size is over MAX_SIDE on a side or over Image.MAX_IMAGE_PIXELS,
    before any pixel is decoded, and UnsupportedMediaError when Pillow cannot decode the whole frame.
    """
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            image = Image.open(io.BytesIO(data), formats=[image_format.pillow_name])
            width, height = image.size
            if width > MAX_SIDE or height > MAX_SIDE:
                raise PayloadTooLargeError(_TOO_LARGE_PIXELS)
            image.load()
            upright = _eight_bits(ImageOps.exif_transpose(image))
            mode = "RGBA" if upright.has_transparency_data else "RGB"
            converted = upright.convert(mode)
        except PayloadTooLargeError:
            raise
        except (Image.DecompressionBombError, Image.DecompressionBombWarning):
            raise PayloadTooLargeError(_TOO_LARGE_PIXELS) from None
        # A hostile file can make a decoder raise almost anything (OSError, SyntaxError, ValueError, struct.error...);
        # each one means the bytes are not an image this service accepts.
        except Exception:
            raise UnsupportedMediaError(_UNSUPPORTED) from None
    # A new image starts with empty `info` and no EXIF, so nothing of the original file but its pixels is kept.
    clean = Image.new(mode, converted.size)
    clean.paste(converted)
    return clean


def _thumbnail(image: Image.Image) -> bytes:
    """Returns the WebP thumbnail of `image`, whose longest side is at most THUMBNAIL_SIDE."""
    thumbnail = image.copy()
    thumbnail.thumbnail((THUMBNAIL_SIDE, THUMBNAIL_SIDE), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    thumbnail.save(buffer, "WEBP", quality=_THUMBNAIL_QUALITY)
    return buffer.getvalue()


def _encode(image: Image.Image, image_format: ImageFormat) -> EncodedImage:
    """Returns `image` encoded as `image_format` with its thumbnail. No metadata is passed to the encoders."""
    buffer = io.BytesIO()
    if image_format is PNG:
        image.save(buffer, "PNG")
    else:
        image.save(buffer, image_format.pillow_name, quality=_ENCODE_QUALITY)
    data = buffer.getvalue()
    return EncodedImage(
        data=data,
        thumbnail=_thumbnail(image),
        format=image_format,
        width=image.width,
        height=image.height,
        sha256=hashlib.sha256(data).hexdigest(),
    )


def _open_upload(data: bytes, declared_type: str | None) -> tuple[Image.Image, ImageFormat]:
    """Returns the image of the upload `data`, as `_open_clean` does, with its format.

    `declared_type` is the media type the client sent, or None when it sent none; the magic bytes decide the format,
    and a declared type must agree with them. Raises PayloadTooLargeError over MAX_UPLOAD_BYTES or over the pixel
    limits, and UnsupportedMediaError for bytes that are not PNG, JPEG or WebP, a declared type that disagrees, or a
    file Pillow cannot decode.
    """
    if len(data) > MAX_UPLOAD_BYTES:
        raise PayloadTooLargeError(TOO_LARGE_BYTES)
    image_format = sniff(data)
    if image_format is None or (declared_type is not None and declared_type != image_format.media_type):
        raise UnsupportedMediaError(_UNSUPPORTED)
    return _open_clean(data, image_format), image_format


def prepare_upload(data: bytes, declared_type: str | None) -> EncodedImage:
    """Returns the upload `data` re-encoded in its own format without metadata, with its thumbnail. An animated file
    keeps its first frame only. Raises what `_open_upload` raises."""
    return _encode(*_open_upload(data, declared_type))


def reader_pixels(data: bytes, declared_type: str | None, side: int) -> bytes:
    """Returns the upload `data` as the pixels of a square of `side`: the rows from the top, each pixel as blue, green
    and red from 0 to 255. The whole picture is in it, upright, centred on white, and never stretched; what was
    transparent is white. The tagging model expects a picture like that. Raises what prepare_upload raises, and writes
    nothing."""
    image, _ = _open_upload(data, declared_type)
    longest = max(image.size)
    square = Image.new("RGB", (longest, longest), "white")
    corner = ((longest - image.width) // 2, (longest - image.height) // 2)
    square.paste(image, corner, image if image.mode == "RGBA" else None)
    red, green, blue = square.resize((side, side), Image.Resampling.BICUBIC).split()
    return Image.merge("RGB", (blue, green, red)).tobytes()


def thumbnail(data: bytes) -> bytes:
    """Returns the WebP thumbnail of the image `data`, whose longest side is at most THUMBNAIL_SIDE.

    Raises UnsupportedMediaError for bytes that are not PNG, JPEG or WebP or do not decode, and PayloadTooLargeError
    over the pixel limits.
    """
    image_format = sniff(data)
    if image_format is None:
        raise UnsupportedMediaError(_UNSUPPORTED)
    return _thumbnail(_open_clean(data, image_format))


def to_png_with_itxt(data: bytes, keyword: str, text: str) -> bytes:
    """Returns the PNG of the image `data`, whatever its format, whose only metadata is one compressed `iTXt` chunk
    `keyword` holding the UTF-8 `text`. The image is decoded with the upload limits and keeps no metadata of its own.

    Raises UnsupportedMediaError for bytes that are not PNG, JPEG or WebP or do not decode, and PayloadTooLargeError
    over the upload limits.
    """
    image_format = sniff(data)
    if image_format is None:
        raise UnsupportedMediaError(_UNSUPPORTED)
    info = PngImagePlugin.PngInfo()
    info.add_itxt(keyword, text, zip=True)
    buffer = io.BytesIO()
    _open_clean(data, image_format).save(buffer, "PNG", pnginfo=info)
    return buffer.getvalue()


def _carries_metadata(data: bytes, image_format: ImageFormat) -> bool:
    """Returns whether re-encoding `data` would change more than its encoding: EXIF, an ICC profile, text chunks, a
    comment or further frames. Any doubt answers True."""
    try:
        image = Image.open(io.BytesIO(data), formats=[image_format.pillow_name])
        return bool(set(image.info) - _CONTAINER_INFO) or bool(image.getexif()) or getattr(image, "n_frames", 1) > 1
    except Exception:
        return True


def prepare_import(data: bytes, declared_type: str | None) -> EncodedImage:
    """Returns the image of an imported file, validated like an upload (prepare_upload).

    A file that already is what prepare_upload would produce, that is one without metadata, keeps its exact bytes, so
    the hash an export recorded survives the round trip even for the lossy JPEG and WebP. A file with metadata is
    re-encoded without it, and its hash then differs from the recorded one. Raises what prepare_upload raises.
    """
    encoded = prepare_upload(data, declared_type)
    digest = hashlib.sha256(data).hexdigest()
    if encoded.sha256 == digest or _carries_metadata(data, encoded.format):
        return encoded
    image = _open_clean(data, encoded.format)
    return EncodedImage(
        data=data,
        thumbnail=_thumbnail(image),
        format=encoded.format,
        width=image.width,
        height=image.height,
        sha256=digest,
    )


def crop(data: bytes, image_format: ImageFormat, *, x: int, y: int, width: int, height: int) -> EncodedImage:
    """Returns the rectangle at (`x`, `y`) of `width` x `height` pixels of the stored image `data`, scaled to
    CROP_SIDE x CROP_SIDE in the same format. A rectangle that is not square is centred and trimmed to a square
    first, so the picture is never stretched.

    Requires non-negative `x` and `y` and positive sizes. Raises ValidationFailedError when the rectangle leaves the
    image, and the errors of prepare_upload when `data` does not decode.
    """
    image = _open_clean(data, image_format)
    if x + width > image.width or y + height > image.height:
        raise ValidationFailedError(_CROP_OUTSIDE)
    region = image.crop((x, y, x + width, y + height))
    square = ImageOps.fit(region, (CROP_SIDE, CROP_SIDE), method=Image.Resampling.LANCZOS)
    return _encode(square, image_format)
