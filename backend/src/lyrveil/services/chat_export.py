"""ChatExportService: one chat, or every chat, as a Markdown file for reading (docs/operations.md, Downloading a chat).

The file holds what the chat shows: the messages that are finished and not deleted, each in the version on screen, with
their days, their authors and the words that go with a photo or a voice note. It holds no other version, memory, prompt,
photo or sound, and nothing imports it. It is written while it is sent, in pages of PAGE messages that each open a read
transaction of their own, so a long chat is never whole in memory and no transaction lasts as long as a download.
Nothing is kept or logged.
"""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, tzinfo

from sqlalchemy import Connection, Engine

from lyrveil.domain.conversations import Conversation, ConversationStatus
from lyrveil.domain.errors import NotFoundError
from lyrveil.domain.identifiers import from_utc_text
from lyrveil.domain.messages import Author, Message
from lyrveil.jobs.scheduler import read
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.services import chat_markdown as markdown
from lyrveil.services.character_exchange import file_stem
from lyrveil.services.chat_markdown import FileLanguage

PAGE = 500
_PHOTO_KINDS = ("image", "mixed")
_NO_CHAT = "Conversazione non trovata."


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class ChatExport:
    """A file to send: its ASCII name and its text in parts, which are written as they are read."""

    file_name: str
    parts: Iterator[str]


class ChatExportService:
    """Writes the chats of `engine` with the days and times of `zone`. `clock` returns the aware current time.

    Taking the next part reads the database, so it belongs in a worker thread.
    """

    def __init__(self, engine: Engine, zone: tzinfo, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._zone = zone
        self._clock = clock

    def one(self, conversation_id: str, language: FileLanguage) -> ChatExport:
        """Returns the file of one chat, archived ones included. Raises NotFoundError at once, before any part, when it
        does not exist."""
        chat = self._chat(conversation_id)
        if chat is None:
            raise NotFoundError(_NO_CHAT)
        made = self._now()

        def parts() -> Iterator[str]:
            yield from self._written(chat, language, level=1, note=markdown.file_note(made, language))

        who = " ".join(member.first_name for member in chat.members) if chat.is_group else chat.character_name
        return ChatExport(file_name=f"chat-{file_stem(who)}-{made:%Y%m%d}.md", parts=parts())

    def everything(self, language: FileLanguage) -> ChatExport:
        """Returns the file of every chat, archived ones and those of an archived character included, by character and
        then from the first chat to the last."""
        made = self._now()

        def parts() -> Iterator[str]:
            yield markdown.everything_heading(language) + markdown.file_note(made, language)
            for conversation_id in read(self._engine, conversation_repository.ids_by_character):
                chat = self._chat(conversation_id)
                # A chat deleted while the file is being written is left out.
                if chat is not None:
                    yield from self._written(chat, language, level=2)

        return ChatExport(file_name=f"lyrveil-chat-{made:%Y%m%d}.md", parts=parts())

    def _now(self) -> datetime:
        return self._clock().astimezone(self._zone)

    def _chat(self, conversation_id: str) -> Conversation | None:
        chat = read(self._engine, lambda connection: conversation_repository.get(connection, conversation_id))
        return None if chat is None or chat.status is ConversationStatus.DELETED else chat

    def _page(self, conversation_id: str, after_seq: int) -> list[Message]:
        def work(connection: Connection) -> list[Message]:
            return message_repository.finished_after(connection, conversation_id, after_seq, PAGE)

        return read(self._engine, work)

    def _written(self, chat: Conversation, language: FileLanguage, *, level: int, note: str = "") -> Iterator[str]:
        """Yields the heading of `chat`, at `level`, with the `note` under it, then a part for each page of messages.
        The heading names who is in the chat now, and each message whoever wrote it, also a character that left."""
        names = {member.character_id: member.name for member in chat.everyone}
        everybody = tuple(member.name for member in chat.members)
        yield markdown.chat_heading(chat.title, everybody, chat.persona_name, language, level=level) + note
        day: date | None = None
        page = self._page(chat.id, 0)
        if not page:
            yield markdown.no_messages(language)
        while page:
            blocks: list[str] = []
            for message in page:
                at = from_utc_text(message.created_at).astimezone(self._zone)
                if at.date() != day:
                    day = at.date()
                    blocks.append(markdown.day_heading(day, language, level=level + 1))
                author = chat.persona_name
                if message.author is Author.CHARACTER:
                    author = names.get(message.character_id or "", chat.character_name)
                photo = message.image_id is not None if message.kind in _PHOTO_KINDS else None
                sound_ms = None if message.voice is None else message.voice.duration_ms
                blocks.append(markdown.message_block(author, at, message.content, photo, language, sound_ms=sound_ms))
            yield "".join(blocks)
            page = self._page(chat.id, page[-1].seq) if len(page) == PAGE else []
