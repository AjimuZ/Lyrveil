"""Scenario values and rules that hold without a database (docs/data-model.md, `scenarios`)."""

from dataclasses import dataclass
from enum import StrEnum

MAX_TITLE_CHARS = 200
MAX_DESCRIPTION_CHARS = 2000
MAX_SETTING_CHARS = 2000
MAX_OPENING_CHARS = 2000
# The texts of a scenario: the field, the Italian name that the refusals use and the longest value.
TEXT_FIELDS = (
    ("title", "titolo", MAX_TITLE_CHARS),
    ("description", "descrizione", MAX_DESCRIPTION_CHARS),
    ("setting", "ambientazione", MAX_SETTING_CHARS),
    ("opening_message", "messaggio iniziale", MAX_OPENING_CHARS),
)


class ScenarioStatus(StrEnum):
    ACTIVE = "active"
    ARCHIVED = "archived"


@dataclass(frozen=True)
class Scenario:
    """One scenario row. `character_id` None means usable with any character; `language` None inherits the character's.

    `description`, `setting` and `opening_message` are never None, only empty. `persona_id` is the persona the new-chat
    picker preselects (ADR 0048), None when the scenario names none; it is not part of `snapshot`.
    """

    id: str
    title: str
    description: str
    setting: str
    opening_message: str
    character_id: str | None
    language: str | None
    status: ScenarioStatus
    created_at: str
    updated_at: str
    persona_id: str | None = None

    def snapshot(self, lead: str | None = None) -> dict[str, object]:
        """Returns the copy a conversation stores when it starts from this scenario (`scenario_snapshot_json`).

        Holds only what the story reads, so later edits, archiving or deleting of the scenario never change a running
        conversation. The copy of a group also names `lead`, the character that `{{char}}` means for everybody in it
        (ADR 0120); that of a chat with one character has no such key.
        """
        copy: dict[str, object] = {
            "id": self.id,
            "title": self.title,
            "description": self.description,
            "setting": self.setting,
            "opening_message": self.opening_message,
            "language": self.language,
        }
        return copy if lead is None else {**copy, "character_id": lead}
