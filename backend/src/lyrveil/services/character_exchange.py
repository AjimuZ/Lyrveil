"""CharacterExchangeService: writes a character as a `lyrveil.character` file or character picture and creates a new
character from either (docs/character-system.md, Exchange format; ADR 0021 and ADR 0073).

A file holds the card and its assets, never conversations or memories. The character picture is a PNG of the primary
avatar with the same document in a chunk (lyrveil.media.character_picture). An import validates the whole file before
it writes anything, and always creates a new character: it never overwrites one.
"""

import base64
import binascii
import hashlib
import json
import re
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from pydantic import ValidationError
from sqlalchemy import Engine

from lyrveil import __version__
from lyrveil.domain.assets import StoredAsset
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.characters import CharacterSummary
from lyrveil.domain.errors import (
    CharacterCardError,
    ConflictError,
    ImportInvalidError,
    NotFoundError,
    PayloadTooLargeError,
    UnsupportedMediaError,
    ValidationFailedError,
)
from lyrveil.domain.exchange import (
    FILE_KEYS,
    FILE_SUFFIX,
    FORMAT_NAME,
    FORMAT_VERSION,
    MAX_IMPORT_BYTES,
    ExchangeAsset,
    ExchangeEnvelope,
    ExchangeFile,
)
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.media import images
from lyrveil.media.ai_card_file import read_card_file
from lyrveil.media.character_picture import PICTURE_MEDIA_TYPE, PICTURE_SUFFIX, is_png, read_picture, write_picture
from lyrveil.media.images import EncodedImage
from lyrveil.media.store import MediaPathError, MediaStore
from lyrveil.services.assets import CharacterAssetService
from lyrveil.services.card_rules import describe_error, validate_card
from lyrveil.services.characters import CharacterService

_TOO_LARGE = "Il file supera i 64 MB."
_NOT_JSON = "Il file non è un JSON valido."
_NOT_A_CHARACTER = "Il file non è un personaggio di Lyrveil."
_BAD_VERSION = "La versione del formato non è valida."
_NEWER_VERSION = "Il file usa una versione del formato più recente di quella supportata. Aggiorna Lyrveil."
_NO_CARD = "Manca il campo «character»."
_AI_CARD = (
    "Questa è una character card di un'altra app: Lyrveil la usa per scrivere un personaggio nuovo, in «Nuovo "
    "personaggio»."
)
_BAD_BASE64 = "Un'immagine del file non è codificata correttamente."
_BAD_HASH = "L'impronta di un'immagine non corrisponde ai suoi dati."
_BAD_PRIMARY = "Il file indica un avatar principale non valido."
_MISSING_FILE = "Un'immagine del personaggio non è disponibile."
_NO_AVATAR = "Il personaggio non ha un avatar principale: scegline uno, oppure esporta il file JSON."
_BAD_PICTURE = "L'immagine del personaggio non è valida"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def file_stem(first_name: str) -> str:
    """Returns the ASCII, lower-case file name stem for an export of the character named `first_name`; `personaggio`
    when the name has no ASCII letter or digit."""
    ascii_name = unicodedata.normalize("NFKD", first_name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", ascii_name.lower()).strip("-") or "personaggio"


def _file_name(first_name: str, suffix: str = FILE_SUFFIX) -> str:
    """Returns an ASCII file name for the export of the character named `first_name`, ending in `suffix`."""
    return f"{file_stem(first_name)}{suffix}"


def _is_ai_card(data: bytes) -> bool:
    """Returns whether the bytes hold a Character Card of another application that can be read. Whether its character
    can be used is judged where it starts one."""
    try:
        read_card_file(data)
    except (ImportInvalidError, PayloadTooLargeError):
        return False
    return True


@dataclass(frozen=True)
class ExportedCharacter:
    """The file of an export: `document` is the JSON object in the order of the documented example, and `file_name` an
    ASCII name ending in `.lyrveil-character.json`."""

    document: dict[str, Any]
    file_name: str


@dataclass(frozen=True)
class ExportedPicture:
    """The character picture of an export: the PNG bytes and an ASCII name ending in `.lyrveil.png`."""

    content: bytes
    file_name: str
    media_type: str = PICTURE_MEDIA_TYPE


@dataclass(frozen=True)
class ImportResult:
    """What an import created. `assets_imported` counts the images stored; `assets_without_data` those the file listed
    without bytes (an export made without assets), which have nothing to import."""

    character: CharacterSummary
    assets_imported: int
    assets_without_data: int


class CharacterExchangeService:
    """Exports and imports characters of `engine`, with their asset files in `media`. `clock` returns the aware current
    time and stamps `exported_at`."""

    def __init__(self, engine: Engine, media: MediaStore, clock: Callable[[], datetime] = _utc_now) -> None:
        self._media = media
        self._clock = clock
        self._characters = CharacterService(engine, clock, media)
        self._assets = CharacterAssetService(engine, media, clock)

    def export(self, character_id: str, include_assets: bool) -> ExportedCharacter:
        """Returns the file of the character: its current card and its live assets, the primary avatar first and the
        others oldest first. Each asset lists its kind, media type and the SHA-256 of its bytes; with `include_assets`
        it also carries the bytes in `data_base64`.

        Raises NotFoundError for an unknown character, or when an asset file is missing and the bytes were asked for.
        """
        stored = self._characters.get(character_id)
        live = self._assets.list_assets(character_id)
        live.sort(key=lambda asset: (not asset.is_primary, asset.created_at, asset.id))
        return ExportedCharacter(
            self._document(stored.card, live, include_assets), _file_name(stored.card.identity.first_name)
        )

    def export_picture(self, character_id: str, include_assets: bool) -> ExportedPicture:
        """Returns the character picture of the character (ADR 0073): the PNG of its primary avatar with the file of
        `export` in its chunk, minus the primary avatar, which the picture itself is. The other live assets are listed
        oldest first, with their bytes when `include_assets` is set.

        Raises NotFoundError for an unknown character or a missing asset file, and ConflictError when the character has
        no primary avatar.
        """
        stored = self._characters.get(character_id)
        live = self._assets.list_assets(character_id)
        primary = next((asset for asset in live if asset.is_primary), None)
        if primary is None:
            raise ConflictError(_NO_AVATAR)
        try:
            avatar = self._media.read(primary.file_path)
        except (OSError, MediaPathError):
            raise NotFoundError(_MISSING_FILE) from None
        others = sorted(
            (asset for asset in live if not asset.is_primary), key=lambda asset: (asset.created_at, asset.id)
        )
        document = self._document(stored.card, others, include_assets)
        return ExportedPicture(
            write_picture(avatar, document), _file_name(stored.card.identity.first_name, PICTURE_SUFFIX)
        )

    def _document(self, card: CharacterCard, live: list[StoredAsset], include_assets: bool) -> dict[str, Any]:
        """Returns the `lyrveil.character` document of `card` with `live` assets in the given order, validated against
        the published schema and in the order of FILE_KEYS. Raises NotFoundError when an asset file is missing and the
        bytes were asked for."""
        assets: list[dict[str, Any]] = []
        for asset in live:
            entry: dict[str, Any] = {
                "kind": asset.kind,
                "is_primary": asset.is_primary,
                "media_type": asset.media_type,
                "sha256": asset.sha256,
            }
            if include_assets:
                try:
                    data = self._media.read(asset.file_path)
                except (OSError, MediaPathError):
                    raise NotFoundError(_MISSING_FILE) from None
                entry["sha256"] = hashlib.sha256(data).hexdigest()
                entry["data_base64"] = base64.b64encode(data).decode("ascii")
            assets.append(entry)
        # Validating what is about to be written keeps the export inside the published schema.
        file = ExchangeFile.model_validate(
            {
                "format": FORMAT_NAME,
                "format_version": FORMAT_VERSION,
                "exported_at": to_utc_text(self._clock()),
                "generator": {"app": "lyrveil", "version": __version__},
                "character": card,
                "assets": assets,
            }
        )
        dumped = file.model_dump(mode="json")
        for entry in dumped["assets"]:
            if entry["data_base64"] is None:
                del entry["data_base64"]
        return {key: dumped[key] for key in FILE_KEYS}

    def import_file(self, data: bytes) -> ImportResult:
        """Creates a new active character at version 1, actor `import`, from the bytes of a character file or of a
        character picture (ADR 0073), and stores its images. The whole file is validated first, so a refusal writes
        nothing. The image of a character picture becomes the primary avatar, re-encoded without metadata; its document
        may then flag no asset as primary.

        Raises PayloadTooLargeError over 64 MB, and ImportInvalidError, with an Italian detail, for text that is not
        JSON, another or a newer format, a card the card rules refuse (an age under 18, an unknown field...), an
        unknown field in the file, an image that is not valid base64, does not match its hash or is not a PNG, JPEG or
        WebP that decodes, or an avatar flagged primary twice. Raises ContentPolicyBlockedError, not ImportInvalidError,
        when a text of the card describes a minor or a tag is one that no picture draws. An image whose bytes carry
        metadata is stored without it, so its hash then differs from the recorded one. A character picture is also
        refused, with ImportInvalidError, for a PNG that is broken, holds no character or two, or whose image does not
        pass the upload checks. Raises CharacterCardError for the Character Card of another application (ADR 0119).
        """
        if len(data) > MAX_IMPORT_BYTES:
            raise PayloadTooLargeError(_TOO_LARGE)
        try:
            parts = read_picture(data) if is_png(data) else None
            raw = self._parse(data if parts is None else parts.document)
        except ImportInvalidError:
            if _is_ai_card(data):
                raise CharacterCardError(_AI_CARD) from None
            raise
        picture: EncodedImage | None = None
        if parts is not None:
            try:
                picture = images.prepare_upload(parts.image, PICTURE_MEDIA_TYPE)
            except (UnsupportedMediaError, PayloadTooLargeError) as error:
                raise ImportInvalidError(f"{_BAD_PICTURE}: {error.detail}") from None
        try:
            card = validate_card(raw["character"])
        except ValidationFailedError as error:
            raise ImportInvalidError(error.detail) from None
        try:
            envelope = ExchangeEnvelope.model_validate({key: value for key, value in raw.items() if key != "character"})
        except ValidationError as error:
            raise ImportInvalidError(describe_error(error)) from None
        if picture is not None and any(asset.is_primary for asset in envelope.assets):
            raise ImportInvalidError(_BAD_PRIMARY)
        prepared, without_data = self._prepare_assets(envelope.assets)

        created = self._characters.create_imported(card)
        try:
            if picture is not None:
                self._assets.import_asset(created.id, "avatar", picture, primary=True)
            for asset, image in prepared:
                self._assets.import_asset(created.id, asset.kind, image, primary=asset.is_primary)
        except BaseException:
            self._characters.purge(created.id)
            raise
        imported = len(prepared) + (picture is not None)
        return ImportResult(character=created, assets_imported=imported, assets_without_data=without_data)

    @staticmethod
    def _parse(data: bytes) -> dict[str, Any]:
        """Returns the top-level object of a character file after the checks that come before any field is read: JSON,
        `format`, `format_version` and a `character` object."""
        try:
            raw = json.loads(data)
        except (ValueError, RecursionError):
            raise ImportInvalidError(_NOT_JSON) from None
        if not isinstance(raw, dict) or raw.get("format") != FORMAT_NAME:
            raise ImportInvalidError(_NOT_A_CHARACTER)
        version = raw.get("format_version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise ImportInvalidError(_BAD_VERSION)
        if version > FORMAT_VERSION:
            raise ImportInvalidError(_NEWER_VERSION)
        if not isinstance(raw.get("character"), dict):
            raise ImportInvalidError(_NO_CARD)
        return raw

    @staticmethod
    def _prepare_assets(assets: list[ExchangeAsset]) -> tuple[list[tuple[ExchangeAsset, EncodedImage]], int]:
        """Returns the images of the file ready to store, with the count of assets that carry no bytes. Raises
        ImportInvalidError as `import_file` documents."""
        if sum(1 for asset in assets if asset.is_primary) > 1 or any(
            asset.is_primary and asset.kind != "avatar" for asset in assets
        ):
            raise ImportInvalidError(_BAD_PRIMARY)
        prepared: list[tuple[ExchangeAsset, EncodedImage]] = []
        without_data = 0
        for asset in assets:
            if asset.data_base64 is None:
                without_data += 1
                continue
            try:
                data = base64.b64decode(asset.data_base64, validate=True)
            except (binascii.Error, ValueError):
                raise ImportInvalidError(_BAD_BASE64) from None
            if hashlib.sha256(data).hexdigest() != asset.sha256:
                raise ImportInvalidError(_BAD_HASH)
            try:
                prepared.append((asset, images.prepare_import(data, asset.media_type)))
            except (UnsupportedMediaError, PayloadTooLargeError) as error:
                raise ImportInvalidError(f"Un'immagine del file non è valida: {error.detail}") from None
        return prepared, without_data
