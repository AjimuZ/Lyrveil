"""The avatar an import leaves to draw: a character that an import creates without an avatar gets one queued at once
(ADR 0066)."""

from sqlalchemy import Engine

from lyrveil.domain.errors import ConflictError
from lyrveil.domain.messages import JobRef
from lyrveil.logs import get_logger
from lyrveil.media.store import MediaStore
from lyrveil.services.assets import CharacterAssetService
from lyrveil.services.images import ImageService

logger = get_logger(__name__)


def queue_missing_avatar(engine: Engine, media: MediaStore, character_id: str) -> JobRef | None:
    """Queues the drawing of an avatar for `character_id`, a character an import has just created, when it has no live
    avatar, and returns the job. It is the job of `POST /characters/{id}/assets/generate` with the `avatar` purpose, so
    its image becomes the primary avatar when it ends.

    Returns None when the character already has an avatar, and when the queue is full: the import stands either way,
    and the avatar can still be drawn from the avatar tools. Raises NotFoundError for an unknown character.
    """
    if CharacterAssetService(engine, media).list_assets(character_id, "avatar"):
        return None
    try:
        return ImageService(engine, media).request_asset(character_id, "avatar")
    except ConflictError:
        logger.warning("import_avatar_not_queued", character_id=character_id, error_code="CONFLICT")
        return None
