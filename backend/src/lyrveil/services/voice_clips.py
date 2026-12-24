"""VoiceClipService: the files of the voice messages, for the media route and for the cleanup at startup (ADR 0094).

A sound is private like a photo: it is found by the id of its clip, never by a path from a request, and no log names it.
"""

from datetime import datetime
from pathlib import Path

from sqlalchemy import Engine

from lyrveil.domain.errors import NotFoundError
from lyrveil.jobs.scheduler import read
from lyrveil.logs import get_logger
from lyrveil.media.store import MediaPathError, MediaStore
from lyrveil.persistence import voice as repository

# The folder of the media store that holds the sounds.
FOLDER = "voice"
_NO_CLIP = "Il vocale non esiste."

logger = get_logger(__name__)


def clip_path(clip_id: str, moment: datetime) -> str:
    """Returns where the sound of a clip made at `moment` is kept: `voice/YYYY/MM/<clip id>.wav`."""
    return f"{FOLDER}/{moment:%Y}/{moment:%m}/{clip_id}.wav"


def remove_files(media: MediaStore, paths: list[str]) -> None:
    """Removes the sounds of clips whose deletion is committed. A failure is logged, never raised: the row is gone for
    the user, and remove_orphans tries again at the next start."""
    for path in paths:
        try:
            media.delete(path)
        except (MediaPathError, OSError):
            logger.warning("voice_file_not_removed", exc_info=True)


class VoiceClipService:
    """Finds the sounds of the clips of `engine` in `media`."""

    def __init__(self, engine: Engine, media: MediaStore) -> None:
        self._engine = engine
        self._media = media

    def media_file(self, clip_id: str) -> Path:
        """Returns the real path of the sound of a live clip. Raises NotFoundError for an unknown or deleted clip, one
        without a sound yet, a missing file, or a stored path that leaves the media root, which is also logged as
        `media_read_refused`."""
        clip = read(self._engine, lambda connection: repository.get(connection, clip_id))
        if clip is None or clip.file_path is None:
            raise NotFoundError(_NO_CLIP)
        try:
            path = self._media.resolve(clip.file_path)
        except MediaPathError:
            logger.warning("media_read_refused")
            raise NotFoundError(_NO_CLIP) from None
        if not path.is_file():
            raise NotFoundError(_NO_CLIP)
        return path

    def remove_orphans(self) -> int:
        """Removes the sounds that no live clip names, and returns how many: a stop during an upload leaves one, and so
        does a backup made in that moment. Call it at startup only, before a route or a job can write: a sound is
        saved before its row."""
        files = self._media.named_files(FOLDER)
        if not files:
            return 0
        known = read(self._engine, repository.live_ids)
        orphans = [path for path, clip_id in files if clip_id not in known]
        for path in orphans:
            self._media.delete(path)
        return len(orphans)
