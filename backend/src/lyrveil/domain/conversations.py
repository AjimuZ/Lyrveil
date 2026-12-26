"""Conversation values and rules that hold without a database (docs/data-model.md, conversations)."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from lyrveil.domain.voice import ChatVoiceReplies

# The most characters of one chat. The code works with three: the limit goes up only after a run with three passes the
# measurement of ADR 0090.
MAX_MEMBERS = 2


class ConversationStatus(StrEnum):
    """`deleted` is what a delete set before ADR 0063: a delete now removes the conversation for good, and the backend
    purges the rows still in that status at its start (ConversationService.purge_leftovers)."""

    ACTIVE = "active"
    ARCHIVED = "archived"
    DELETED = "deleted"


@dataclass(frozen=True)
class CharacterRef:
    """What a conversation needs from its character: the first name, the display name, the language it inherits and
    whether new chats may start (an archived character accepts none)."""

    id: str
    first_name: str
    name: str
    primary_language: str
    active: bool


@dataclass(frozen=True)
class MemberKey:
    """One character in one chat: the owner of a conversation memory, an episode, a relationship state and an extraction
    cursor (ADR 0090). Whoever reads or writes one of them names both, so no member of a group gets another's."""

    conversation_id: str
    character_id: str


@dataclass(frozen=True)
class Member:
    """One character of a chat. `name` is its display name, and `first_name` what the others call it by and what tells
    who wrote a message of a group (ADR 0090). `avatar_asset_id` is its picture, None without one."""

    character_id: str
    first_name: str
    name: str
    avatar_asset_id: str | None = None


def names_as_title(members: Sequence[CharacterRef | Member]) -> str:
    """Returns the title of a chat of `members`, one at least, to which the user gave none: the name of its character,
    or the first names of a group."""
    return members[0].name if len(members) == 1 else ", ".join(member.first_name for member in members)


class Activity(StrEnum):
    """What the character is doing in a chat right now, for the list row and the header."""

    TYPING = "typing"
    DRAWING = "drawing"
    QUEUED = "queued"


# The preview of the last message is cut to this many characters, so a long reply never bloats the chat list.
PREVIEW_CHARS = 140


@dataclass(frozen=True)
class LastMessage:
    """The newest visible message of a chat that has finished, or that the user sent, as the list previews it. `kind` is
    the message kind (`text`, `image` or `mixed`); `text` is its text cut to PREVIEW_CHARS and may be empty for an
    image. `voice` tells that it has a sound: a voice note without its transcript has an empty text too. `character_id`
    is the member that wrote it, None for the user."""

    author: str
    kind: str
    text: str
    voice: bool = False
    character_id: str | None = None


@dataclass(frozen=True)
class Conversation:
    """One conversation row with its character's name. Timestamps are stored UTC text (data-model.md, Conventions).

    `language` is what the row stores, None meaning "inherit"; `effective_language` is the one in force.
    `unread_count` is the finished, visible character messages after `last_read_seq`, so the user's own messages and a
    reply still being produced never count; it is 0 while a chat has none. `last_message` is None until a message has
    finished. `activity` is None while no character does anything in the chat, and `activity_character_id` is the member
    it is about: the one that writes or draws, else the next one that will. `scenario_title` is the title
    in the copy taken when the chat started from a scenario; `scenario_id` is None once that scenario is deleted.
    `persona_id` is the user's persona (ADR 0048), fixed at creation and None only for a row written outside the
    service; `persona_name` is its current name; `persona_note` is what the character knows of the user at the start.
    `debug_mode` makes the character agree to everything the user asks in this chat (ADR 0063); it is off by default.
    `proactive_enabled` lets the character write first in this chat (ADR 0020); it is off by default, and the global
    switch and the limits still apply.
    `recording` is True while the reply that `activity` calls `typing` is a voice message, and `voice_replies` says when
    the character answers by voice in this chat (ADR 0095); `default` follows the setting.
    `written_language` is the code of the language the user's newest messages are written in (ADR 0099), None when they
    do not tell. The service fills it in for one open chat, never for the list.
    `image_proposal` is the photo that the character has offered and that waits for the user's answer (ADR 0117), as the
    API shows it, else None; it is filled in like `written_language`.
    `members` are the characters of the chat in their order; the first one is `character_id`. A chat with more than one
    is a group (ADR 0090).
    """

    id: str
    character_id: str
    character_name: str
    title: str
    language: str | None
    effective_language: str
    status: ConversationStatus
    pinned_at: str | None
    shares_memory: bool
    unread_count: int
    last_message_at: str | None
    created_at: str
    updated_at: str
    deleted_at: str | None
    avatar_asset_id: str | None = None
    scenario_id: str | None = None
    scenario_title: str | None = None
    last_message: LastMessage | None = None
    activity: Activity | None = None
    activity_character_id: str | None = None
    recording: bool = False
    persona_id: str | None = None
    persona_name: str | None = None
    persona_note: str = ""
    debug_mode: bool = False
    proactive_enabled: bool = False
    voice_replies: ChatVoiceReplies = "default"
    written_language: str | None = None
    image_proposal: Mapping[str, Any] | None = None
    members: tuple[Member, ...] = ()

    @property
    def pinned(self) -> bool:
        return self.pinned_at is not None

    @property
    def is_group(self) -> bool:
        return len(self.members) > 1

    @property
    def default_title(self) -> str:
        """The title that a chat has until the user gives it one (names_as_title)."""
        return names_as_title(self.members)

    @property
    def member_ids(self) -> tuple[str, ...]:
        """The ids of the characters of the chat, in their order."""
        return tuple(member.character_id for member in self.members)

    @property
    def member_keys(self) -> tuple[MemberKey, ...]:
        """The owners of what each character of the chat remembers, in their order."""
        return tuple(MemberKey(self.id, character_id) for character_id in self.member_ids)
