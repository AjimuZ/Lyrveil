"""SQL of `application_settings`: the settings the backend reads (docs/configuration.md, Application settings).

Every function works on a connection the caller owns and never commits. A key with no row holds its documented default,
so a fresh database needs no seeding.
"""

import json
from typing import Any

from sqlalchemy import Connection, text

# docs/configuration.md: shows a reply's prompt assembly in the Memory Studio and stores `prompt_text`. Off by default.
DIAGNOSTIC_MODE = "app.diagnostic_mode"
# docs/configuration.md (ADR 0061): characters live in real time, so prompts carry the date and the part of the day. On
# by default; off leaves every time line out.
CHAT_REAL_TIME = "chat.real_time"
# docs/configuration.md: a chat message that asks for an image replaces the text reply with an image (on by default).
IMAGES_AUTO_DETECT_REQUESTS = "images.auto_detect_requests"
# docs/configuration.md: the character may propose an image on its own, which the user must accept (off by default).
IMAGES_CONTEXTUAL_ENABLED = "images.contextual_enabled"
# docs/configuration.md (Proactive): the global switch of proactive messages. Off by default (ADR 0020).
PROACTIVE_ENABLED = "proactive.enabled"
# docs/configuration.md (Proactive): the most proactive messages of all conversations in a local day. Default 6.
PROACTIVE_MAX_PER_DAY_GLOBAL = "proactive.max_per_day_global"
# docs/configuration.md (Voice): whether the user can send a voice message. On by default.
VOICE_ENABLED = "voice.enabled"
# docs/configuration.md (Voice): when a character answers with its own voice (lyrveil.domain.voice.VoiceReplies).
VOICE_REPLIES = "voice.replies"
# Not a user setting: true while `python -m lyrveil.cli drain` holds the job queue for a shutdown (JobQueue.paused,
# lyrveil.jobs.drain). The backend sets it back to false when it starts.
JOBS_PAUSED = "jobs.paused"
# docs/configuration.md (Models): the active text profile, a catalog identifier or `custom-<12 hex>`. No row means the
# default text profile of the machine's tier.
LLM_PROFILE_ID = "llm.profile_id"
# docs/configuration.md (Models, ADR 0088): the active image profile of the anime characters, a catalog identifier or
# `custom-<12 hex>`. No row means the default image profile of the machine's tier.
IMAGES_PROFILE_ID = "images.profile_id"
# docs/configuration.md (Models, ADR 0104): the active image profile of the realistic characters. No row means the
# catalog's realistic default.
IMAGES_REALISTIC_PROFILE_ID = "images.realistic_profile_id"
# docs/configuration.md (Models, ADR 0088): the quality of an image whose request names none, `alta` (the default) or
# `rapida`.
IMAGES_QUALITY = "images.quality"
# docs/configuration.md (Models): the registered custom profiles, a JSON list (lyrveil.services.model_profiles).
MODELS_CUSTOM = "models.custom"
# Not a user setting: the model licenses the user accepted in the app before a download, a JSON list of the profile, the
# license, its link and the day (ADR 0107, lyrveil.services.model_downloads).
MODELS_ACCEPTED_LICENSES = "models.accepted_licenses"


def get_value(connection: Connection, key: str) -> Any | None:
    """Returns the decoded JSON stored under `key`, or None when there is no row or the row is not valid JSON."""
    row = connection.execute(text("SELECT value_json FROM application_settings WHERE key = :key"), {"key": key})
    value = row.scalar()
    if value is None:
        return None
    try:
        return json.loads(value)
    except ValueError:
        return None


def get_flag(connection: Connection, key: str, default: bool) -> bool:
    """Returns the boolean stored under `key`, or `default` when there is no row or the row is not a JSON boolean."""
    stored = get_value(connection, key)
    return stored if isinstance(stored, bool) else default


def set_flag(connection: Connection, key: str, value: bool, now: str) -> None:
    """Stores `value` under `key`, replacing any earlier value. `now` is the UTC text of the change."""
    set_value(connection, key, value, now)


def set_value(connection: Connection, key: str, value: Any, now: str) -> None:
    """Stores the JSON of `value` under `key`, replacing any earlier value. `now` is the UTC text of the change.
    Raises TypeError for a value JSON cannot encode."""
    connection.execute(
        text(
            "INSERT INTO application_settings (key, value_json, updated_at) VALUES (:key, :value, :now) "
            "ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at"
        ),
        {"key": key, "value": json.dumps(value), "now": now},
    )
