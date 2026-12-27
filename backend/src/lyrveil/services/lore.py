"""LoreService: creates, copies, lists, edits and deletes lore books, worlds, entries and links (ADR 0049).

A book is a character's own book or a world. This service owns the rows and the rules the database cannot hold: every
title, content, name and description passes the content guard of ADR 0037, keys are stemmed when an entry is saved and a
key with no stem is refused, a book holds at most 500 entries, and a link has exactly one target and only a world is
linked. Several entries given together are saved together or not at all. `match` runs the keyword matcher of
`lore_matcher` on a pasted text. A reply reads its books in lyrveil.services.chat_inference.load_context_request, and
lyrveil.context.builder places them in blocks 11 and 12.
"""

import json
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.exc import IntegrityError

from lyrveil.domain.ai_card import own_names
from lyrveil.domain.copies import copy_name
from lyrveil.domain.errors import (
    ConflictError,
    ContentPolicyBlockedError,
    ImportInvalidError,
    NotFoundError,
    ValidationFailedError,
)
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.lore import (
    DEFAULT_SCAN_DEPTH,
    MAX_BOOK_NAME_CHARS,
    MAX_ENTRIES_PER_BOOK,
    WORLD_KEY_LANGUAGE,
    BookKind,
    BookStatus,
    ChatBook,
    ChatBookReason,
    ChatBookReasonKind,
    LoreBook,
    LoreEntry,
    LoreLink,
)
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import lore as repository
from lyrveil.services.ai_card import accepted_card, usable_lore
from lyrveil.services.character_exchange import file_stem
from lyrveil.services.lore_matcher import EntryMatch, match_entries
from lyrveil.services.lore_rules import checked_book, checked_entry, guard_text
from lyrveil.services.lorebook import (
    DEFAULT_WORLD_NAME,
    ImportedBook,
    convert_book,
    lorebook_document,
    parse_lorebook,
)
from lyrveil.services.world_links import ONLY_WORLDS

NO_BOOK = "Libro di lore non trovato."
NO_ENTRY = "Voce di lore non trovata."
NO_CHARACTER = "Personaggio non trovato."
NO_LINK = "Collegamento non trovato."
_HAS_ENTRIES = "Il personaggio ha già delle voci di lore: aggiungi le nuove a mano."
_NO_LORE = "In questa card non ci sono voci di lore."
_NO_USABLE_LORE = "Nessuna voce di lore di questa card si può usare."
_NO_TARGETS = {
    "character_id": NO_CHARACTER,
    "scenario_id": "Scenario non trovato.",
    "conversation_id": "Conversazione non trovata.",
}


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _source_json(source: dict[str, Any]) -> str:
    """Returns `source` as JSON text with ASCII escapes, which keep a lone surrogate of an imported file storable."""
    return json.dumps(source, ensure_ascii=True)


def _guard_entry(entry: LoreEntry) -> None:
    """Raises ContentPolicyBlockedError when the content guard refuses the title or the content of a stored entry."""
    guard_text(entry.title, "titolo")
    guard_text(entry.content, "contenuto")


def _checked_entries(entries: Sequence[Mapping[str, Any]], language: str) -> list[dict[str, Any]]:
    """Returns the columns of each of `entries`, as `checked_entry` does. Raises what it raises, with the number of the
    refused entry, from 1, before its detail."""
    checked: list[dict[str, Any]] = []
    for number, fields in enumerate(entries, start=1):
        try:
            checked.append(checked_entry(fields, language))
        except (ValidationFailedError, ContentPolicyBlockedError) as error:
            raise type(error)(f"Voce {number}: {error.detail}") from None
    return checked


def _insert_entries(connection: Any, book_id: str, imported: ImportedBook, now: str) -> None:
    for entry in imported.entries:
        repository.insert_entry(connection, new_id(), book_id, entry.columns, now, _source_json(entry.source))


def _fold(value: str) -> str:
    """Returns `value` lowercase with accents removed, the form search compares."""
    decomposed = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def _contains_every_word(q: str | None, *texts: str) -> bool:
    """Returns whether every word of `q` appears in the texts, ignoring case and accents. A blank or missing `q`
    matches everything."""
    words = _fold(q or "").split()
    if not words:
        return True
    haystack = _fold(" ".join(texts))
    return all(word in haystack for word in words)


class LoreService:
    """Reads and changes the lore of `engine`. `clock` returns the aware current time; tests pass a fake one."""

    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._clock = clock

    def create_world(self, fields: dict[str, Any], entries: Sequence[Mapping[str, Any]] = ()) -> LoreBook:
        """Returns a new active world with `entries`, in their order. `fields` holds `name` (required) and optionally
        `description`, `scan_depth` and `token_budget`, and each entry what `checked_entry` reads. Raises what
        `checked_book` and `_checked_entries` raise, and nothing is stored then."""
        clean, columns = checked_book(fields), _checked_entries(entries, WORLD_KEY_LANGUAGE)
        now = to_utc_text(self._clock())

        def work(connection: Any) -> LoreBook:
            book_id = new_id()
            repository.insert_book(connection, book_id, BookKind.WORLD, None, clean, now)
            self._add_entries(connection, book_id, columns, now)
            return self._book(connection, book_id)

        return write(self._engine, work)

    def own_book(self, character_id: str) -> LoreBook:
        """Returns the character's own book, created empty on first use with the character's first name as its name and
        the default scan depth. A character has at most one, so a second call returns the same book. Raises
        NotFoundError for an unknown character."""
        now = to_utc_text(self._clock())
        return write(self._engine, lambda connection: self._own_book_in(connection, character_id, now))

    def _own_book_in(self, connection: Any, character_id: str, now: str) -> LoreBook:
        existing = repository.get_character_book(connection, character_id)
        if existing is not None:
            return existing
        name = repository.character_first_name(connection, character_id)
        if name is None:
            raise NotFoundError(NO_CHARACTER)
        book_id = new_id()
        fields = {"name": name, "description": "", "scan_depth": DEFAULT_SCAN_DEPTH, "token_budget": None}
        repository.insert_book(connection, book_id, BookKind.CHARACTER, character_id, fields, now)
        return self._book(connection, book_id)

    def import_card_lore(self, character_id: str, content: bytes) -> tuple[LoreBook, dict[str, int]]:
        """Fills the character's own book with the lore of the Character Card of another application in the bytes of a
        file (ADR 0119), and returns it with how many `entries` it got, how many of them are `disabled` and how many
        of the card's were `left_out`. The entries are those of lyrveil.services.ai_card.usable_lore, with their keys
        stemmed in the character's language. A book that was opened before keeps its name and its settings.

        Raises NotFoundError for an unknown character, ConflictError when its own book has entries, which are never
        mixed with those of a file, ImportInvalidError for a card without an entry that can be used, and what
        `accepted_card` and `usable_lore` raise; nothing is written then."""

        def character(connection: Any) -> tuple[str, str]:
            found = repository.character_name_and_language(connection, character_id)
            if found is None:
                raise NotFoundError(NO_CHARACTER)
            book = repository.get_character_book(connection, character_id)
            if book is not None and book.entry_count > 0:
                raise ConflictError(_HAS_ENTRIES)
            return found

        name, language = read(self._engine, character)
        card = accepted_card(content).card
        if not card.lore:
            raise ImportInvalidError(_NO_LORE)
        imported = convert_book({"entries": list(usable_lore(card, own_names(name)))}, language, name)
        if not imported.entries:
            raise ImportInvalidError(_NO_USABLE_LORE)
        now = to_utc_text(self._clock())

        def work(connection: Any) -> LoreBook:
            book = self._own_book_in(connection, character_id, now)
            if book.entry_count > 0:  # Somebody wrote one while the card was read.
                raise ConflictError(_HAS_ENTRIES)
            _insert_entries(connection, book.id, imported, now)
            return self._book(connection, book.id)

        book = write(self._engine, work)
        report = imported.report_json()
        left_out = len(card.lore) - report["entries"]
        return book, {"entries": report["entries"], "disabled": report["disabled"], "left_out": left_out}

    def import_world(self, content: bytes) -> tuple[LoreBook, dict[str, Any]]:
        """Returns the new active world made from the bytes of a `lorebook_v3` file, with its import report
        (lyrveil.services.lorebook): keys stemmed in Italian, at most 500 entries, the disabled and left-out ones
        listed.

        Raises what `parse_lorebook` raises (PayloadTooLargeError, ImportInvalidError, ContentPolicyBlockedError naming
        the path); nothing is written then."""
        imported = convert_book(parse_lorebook(content), WORLD_KEY_LANGUAGE, DEFAULT_WORLD_NAME)
        now = to_utc_text(self._clock())

        def work(connection: Any) -> LoreBook:
            book_id = new_id()
            repository.insert_book(
                connection, book_id, BookKind.WORLD, None, imported.columns, now, _source_json(imported.source)
            )
            _insert_entries(connection, book_id, imported, now)
            return self._book(connection, book_id)

        return write(self._engine, work), imported.report_json()

    def duplicate_world(self, book_id: str) -> LoreBook:
        """Returns a new active world with the description, the settings and every entry of `book_id`, in the same
        order, and with what an import kept. " (copia)" follows its name, which is cut to stay within its limit. The
        links stay with the source: two worlds with the same entries on one character would write each line twice in its
        prompt.

        The entries are copied as they are stored, so a key that today's rules refuse does not stop the copy. The name,
        the description, the titles and the contents pass the content guard again: ContentPolicyBlockedError when it now
        refuses one.
        Raises NotFoundError for an unknown book and ConflictError for an own book, which follows its character; an
        archived world can be copied. Nothing is stored when it raises.

        The guard reads the texts before the write transaction opens: on a full world it takes seconds, and every other
        write of the app would wait for them. Inside, it reads only the texts that changed in the meantime."""
        now = to_utc_text(self._clock())
        accepted: set[tuple[str, str]] = set()
        for entry in read(self._engine, lambda connection: repository.list_entries(connection, book_id)):
            _guard_entry(entry)
            accepted.add((entry.title, entry.content))

        def work(connection: Any) -> LoreBook:
            source = self._book(connection, book_id)
            if source.kind is not BookKind.WORLD:
                raise ConflictError("Si duplicano solo i mondi: il libro di un personaggio segue il personaggio.")
            name = copy_name(source.name, MAX_BOOK_NAME_CHARS)
            guard_text(name, "nome")
            guard_text(source.description, "descrizione")
            fields = {
                "name": name,
                "description": source.description,
                "scan_depth": source.scan_depth,
                "token_budget": source.token_budget,
            }
            copy_id = new_id()
            repository.insert_book(connection, copy_id, BookKind.WORLD, None, fields, now, _source_json(source.source))
            # Entries of one `insertion_order` are read by id, and new ids only grow, so the copies keep the order.
            for entry in repository.list_entries(connection, book_id):
                if (entry.title, entry.content) not in accepted:
                    _guard_entry(entry)
                repository.copy_entry(connection, entry.id, new_id(), copy_id, now)
            return self._book(connection, copy_id)

        return write(self._engine, work)

    @staticmethod
    def store_own_book_in(connection: Any, character_id: str, imported: ImportedBook, now: str) -> str | None:
        """Writes `imported` as the character's own book inside the caller's transaction and returns its id, or None
        when the character's own book already has entries, which it never replaces. An empty own book, made by opening
        the editor, takes the imported settings and entries. Migration 0023 calls it for the `character_book` of each
        card imported before it."""
        existing = repository.get_character_book(connection, character_id)
        source_json = _source_json(imported.source)
        if existing is None:
            book_id = new_id()
            repository.insert_book(
                connection, book_id, BookKind.CHARACTER, character_id, imported.columns, now, source_json
            )
        elif existing.entry_count == 0:
            book_id = existing.id
            repository.update_book(connection, book_id, now, **imported.columns, source_json=source_json)
        else:
            return None
        _insert_entries(connection, book_id, imported, now)
        return book_id

    def export_book(self, book_id: str) -> tuple[str, bytes]:
        """Returns the file name and the UTF-8 JSON of the book, a world or an own book, as a `lorebook_v3` file
        (lyrveil.services.lorebook.lorebook_document). Raises NotFoundError for an unknown book."""

        def work(connection: Any) -> tuple[LoreBook, list[LoreEntry]]:
            return self._book(connection, book_id), repository.list_entries(connection, book_id, None)

        book, entries = read(self._engine, work)
        document = lorebook_document(book, entries)
        try:
            content = json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
        except UnicodeEncodeError:  # A lone surrogate kept from an imported file cannot be UTF-8.
            content = json.dumps(document, ensure_ascii=True, indent=2).encode("ascii")
        return f"{file_stem(book.name)}.lorebook.json", content

    def list_worlds(self, status: BookStatus = BookStatus.ACTIVE, q: str | None = None) -> list[LoreBook]:
        """Returns the worlds in `status`, by name. A non-blank `q` keeps those whose name or description contains every
        word of it, with case and accents ignored; it is plain text."""
        found = read(self._engine, lambda connection: repository.list_worlds(connection, status))
        return [book for book in found if _contains_every_word(q, book.name, book.description)]

    def get_book(self, book_id: str) -> LoreBook:
        """Returns the book in any status; raises NotFoundError when none has that id."""
        return read(self._engine, lambda connection: self._book(connection, book_id))

    def update_book(self, book_id: str, fields: dict[str, Any]) -> LoreBook:
        """Replaces the name, description, scan depth and token budget (PUT) and returns the book. Raises NotFoundError
        for an unknown book, and what `checked_book` raises."""
        clean = checked_book(fields)
        now = to_utc_text(self._clock())

        def work(connection: Any) -> LoreBook:
            self._book(connection, book_id)
            repository.update_book(connection, book_id, now, **clean)
            return self._book(connection, book_id)

        return write(self._engine, work)

    def set_archived(self, book_id: str, archived: bool) -> LoreBook:
        """Archives or restores a world and returns it. Raises NotFoundError for an unknown book and ConflictError for
        an own book, which follows its character."""
        now = to_utc_text(self._clock())
        status = BookStatus.ARCHIVED if archived else BookStatus.ACTIVE

        def work(connection: Any) -> LoreBook:
            current = self._book(connection, book_id)
            if current.kind is not BookKind.WORLD:
                raise ConflictError("Il libro di un personaggio non si archivia.")
            if current.status is not status:
                repository.update_book(connection, book_id, now, status=status.value)
            return self._book(connection, book_id)

        return write(self._engine, work)

    def delete_world(self, book_id: str) -> None:
        """Removes a world with its entries and links. Raises NotFoundError for an unknown book and ConflictError for
        an own book, which goes only with its character."""

        def work(connection: Any) -> None:
            if self._book(connection, book_id).kind is not BookKind.WORLD:
                raise ConflictError("Il libro di un personaggio si elimina solo con il personaggio.")
            repository.delete_book(connection, book_id)

        write(self._engine, work)

    def create_entry(self, book_id: str, fields: dict[str, Any]) -> LoreEntry:
        """Returns a new entry in the book. `fields` is what `checked_entry` reads. The keys are stemmed with the
        language of the book: the character's primary language for an own book, Italian for a world.

        Raises NotFoundError for an unknown book, what `checked_entry` raises, and ConflictError when the book already
        holds 500 entries. An entry over its block's maximum is stored, with `never_inserted` true."""
        now = to_utc_text(self._clock())

        def work(connection: Any) -> LoreEntry:
            book = self._book(connection, book_id)
            clean = checked_entry(fields, self._language(connection, book))
            [entry_id] = self._add_entries(connection, book_id, [clean], now)
            return self._entry(connection, entry_id)

        return write(self._engine, work)

    def create_entries(self, book_id: str, entries: Sequence[Mapping[str, Any]]) -> list[LoreEntry]:
        """Returns the new entries of the book, one for each of `entries`, which hold what `checked_entry` reads.

        Raises what `create_entry` raises, with the number of a refused entry before the detail, and nothing is stored
        then. The texts are checked before the write transaction opens, because the content guard takes its time on
        long ones."""
        language = read(self._engine, lambda connection: self._language(connection, self._book(connection, book_id)))
        columns = _checked_entries(entries, language)
        now = to_utc_text(self._clock())

        def work(connection: Any) -> list[LoreEntry]:
            self._book(connection, book_id)
            added = self._add_entries(connection, book_id, columns, now)
            return [self._entry(connection, entry_id) for entry_id in added]

        return write(self._engine, work)

    @staticmethod
    def _add_entries(connection: Any, book_id: str, columns: Sequence[dict[str, Any]], now: str) -> list[str]:
        """Adds an entry for each checked `columns` and returns their ids. Raises ConflictError when the book would hold
        more than 500."""
        full = ConflictError(f"Un libro può avere al massimo {MAX_ENTRIES_PER_BOOK} voci.")
        if repository.count_entries(connection, book_id) + len(columns) > MAX_ENTRIES_PER_BOOK:
            raise full
        added: list[str] = []
        try:
            for one in columns:
                added.append(new_id())
                repository.insert_entry(connection, added[-1], book_id, one, now)
        except IntegrityError as error:  # The trigger of revision 0021 is the last guard against a racing writer.
            raise full from error
        return added

    def list_entries(self, book_id: str, enabled: bool | None = None, q: str | None = None) -> list[LoreEntry]:
        """Returns the entries of a book by `insertion_order`, only the enabled or the disabled ones when `enabled` is
        given. A non-blank `q` keeps those whose title, content, keys or note contains every word of it, with case and
        accents ignored. Raises NotFoundError for an unknown book."""

        def work(connection: Any) -> list[LoreEntry]:
            self._book(connection, book_id)
            return repository.list_entries(connection, book_id, enabled)

        found = read(self._engine, work)
        return [
            entry
            for entry in found
            if _contains_every_word(
                q, entry.title, entry.content, entry.note, *entry.keys, *entry.secondary_keys, *entry.exclude_keys
            )
        ]

    def get_entry(self, entry_id: str) -> LoreEntry:
        """Returns the entry; raises NotFoundError when none has that id."""
        return read(self._engine, lambda connection: self._entry(connection, entry_id))

    def update_entry(self, entry_id: str, fields: dict[str, Any]) -> LoreEntry:
        """Replaces every editable field (PUT) and stems the keys again. Raises NotFoundError for an unknown entry, and
        what `checked_entry` raises."""
        now = to_utc_text(self._clock())

        def work(connection: Any) -> LoreEntry:
            current = self._entry(connection, entry_id)
            clean = checked_entry(fields, self._language(connection, self._book(connection, current.book_id)))
            repository.update_entry(connection, entry_id, now, clean)
            return self._entry(connection, entry_id)

        return write(self._engine, work)

    def delete_entry(self, entry_id: str) -> None:
        """Removes an entry. Raises NotFoundError for an unknown entry."""

        def work(connection: Any) -> None:
            self._entry(connection, entry_id)
            repository.delete_entry(connection, entry_id)

        write(self._engine, work)

    def list_links(self, book_id: str) -> list[LoreLink]:
        """Returns the links of a book, oldest first; an own book has none. Raises NotFoundError for an unknown book."""

        def work(connection: Any) -> list[LoreLink]:
            self._book(connection, book_id)
            return repository.list_links(connection, book_id)

        return read(self._engine, work)

    def add_link(
        self,
        book_id: str,
        *,
        character_id: str | None = None,
        scenario_id: str | None = None,
        conversation_id: str | None = None,
    ) -> LoreLink:
        """Links the world to exactly one character, scenario or conversation and returns the link.

        Raises ValidationFailedError unless exactly one target is given, NotFoundError for an unknown book or target (a
        conversation in the trash is unknown), and ConflictError for an own book, which is never linked, and for a
        target the world is already linked to. A link added to a scenario reaches only the conversations that start
        afterwards: each copies the scenario's links once, when it starts.
        """
        target, target_id = self._one_target(character_id, scenario_id, conversation_id)
        now = to_utc_text(self._clock())

        def work(connection: Any) -> LoreLink:
            if self._book(connection, book_id).kind is not BookKind.WORLD:
                raise ConflictError(ONLY_WORLDS)
            if not repository.target_exists(connection, target, target_id):
                raise NotFoundError(_NO_TARGETS[target])
            link_id = new_id()
            try:
                repository.insert_link(connection, link_id, book_id, target, target_id, now)
            except IntegrityError as error:  # The unique index of revision 0021 holds one link per world and target.
                raise ConflictError("Il mondo è già collegato a questa destinazione.") from error
            link = repository.get_link(connection, link_id)
            assert link is not None
            return link

        return write(self._engine, work)

    def list_target_links(
        self,
        *,
        character_id: str | None = None,
        scenario_id: str | None = None,
        conversation_id: str | None = None,
    ) -> list[tuple[LoreLink, LoreBook]]:
        """Returns the links that point at one character, scenario or conversation, oldest first, each with its world
        (in any status: an archived world keeps its links, which work again once it is restored).

        Raises ValidationFailedError unless exactly one target is given and NotFoundError for an unknown target.
        """
        target, target_id = self._one_target(character_id, scenario_id, conversation_id)

        def work(connection: Any) -> list[tuple[LoreLink, LoreBook]]:
            if not repository.target_exists(connection, target, target_id):
                raise NotFoundError(_NO_TARGETS[target])
            pairs: list[tuple[LoreLink, LoreBook]] = []
            for link in repository.list_target_links(connection, target, target_id):
                book = repository.get_book(connection, link.book_id)
                if book is not None:  # The foreign key makes a link without its world impossible; skip defensively.
                    pairs.append((link, book))
            return pairs

        return read(self._engine, work)

    def books_of_conversation(self, conversation_id: str) -> list[ChatBook]:
        """Returns the books that the replies of a chat read, with the reasons: the worlds linked to the chat or to one
        of its characters, by name, then the own books that have an entry, in the order of the characters. An archived
        world is there with `read` False, because its links work again once it is restored. In a group each character
        reads the worlds of the chat, its own worlds and its own book. Nothing is created. Raises NotFoundError for an
        unknown conversation."""

        def work(connection: Any) -> list[ChatBook]:
            if not repository.target_exists(connection, "conversation_id", conversation_id):
                raise NotFoundError(_NO_TARGETS["conversation_id"])

            def reason(kind: ChatBookReasonKind, character_id: str | None, link_id: str | None) -> ChatBookReason:
                name = None if character_id is None else repository.character_first_name(connection, character_id)
                return ChatBookReason(kind, link_id, character_id, name)

            reasons: dict[str, list[ChatBookReason]] = {}
            for link in repository.conversation_world_links(connection, conversation_id):
                linked_to = ChatBookReasonKind.CHARACTER if link.character_id else ChatBookReasonKind.CONVERSATION
                reasons.setdefault(link.book_id, []).append(reason(linked_to, link.character_id, link.id))
            worlds = [self._book(connection, book_id) for book_id in reasons]
            worlds.sort(key=lambda world: (world.name.casefold(), world.id))
            return [
                ChatBook(world, world.status is BookStatus.ACTIVE, tuple(reasons[world.id])) for world in worlds
            ] + [
                ChatBook(book, True, (reason(ChatBookReasonKind.OWN, book.character_id, None),))
                for book in repository.member_books(connection, conversation_id)
                if book.entry_count > 0
            ]

        return read(self._engine, work)

    @staticmethod
    def _one_target(character_id: str | None, scenario_id: str | None, conversation_id: str | None) -> tuple[str, str]:
        """Returns the one given target as (column, id); raises ValidationFailedError for none or several."""
        given = {
            name: value
            for name, value in (
                ("character_id", character_id),
                ("scenario_id", scenario_id),
                ("conversation_id", conversation_id),
            )
            if value is not None
        }
        if len(given) != 1:
            raise ValidationFailedError(
                "Un collegamento ha una sola destinazione: indica un personaggio, uno scenario o una conversazione."
            )
        target, target_id = next(iter(given.items()))
        return target, target_id

    def delete_link(self, link_id: str) -> str:
        """Removes a link and returns the id of the world it linked; the world, its entries and the target stay. A
        conversation that already read the world stops reading it from its next reply. Raises NotFoundError for an
        unknown link."""

        def work(connection: Any) -> str:
            link = repository.get_link(connection, link_id)
            if link is None:
                raise NotFoundError(NO_LINK)
            repository.delete_link(connection, link_id)
            return link.book_id

        return write(self._engine, work)

    def match(self, book_id: str, text: str, language: str | None = None) -> list[tuple[LoreEntry, EntryMatch]]:
        """Runs the matcher of ADR 0049 on `text` as the only message of the window and returns every entry of the book
        with its outcome, by `insertion_order`. It reads no model and writes nothing. `language` stems the text; when
        blank, the language of the book's keys is used. The window holds one message, so the book's `scan_depth` does
        not limit it here. Raises NotFoundError for an unknown book."""

        def work(connection: Any) -> tuple[list[LoreEntry], str]:
            book = self._book(connection, book_id)
            return repository.list_entries(connection, book_id, None), self._language(connection, book)

        entries, book_language = read(self._engine, work)
        results = match_entries(entries, [text], 1, language or book_language)
        return list(zip(entries, results, strict=True))

    @staticmethod
    def _language(connection: Any, book: LoreBook) -> str:
        """Returns the language that stems the keys of `book`: its character's primary language, else Italian."""
        if book.character_id is not None:
            return repository.character_language(connection, book.character_id) or WORLD_KEY_LANGUAGE
        return WORLD_KEY_LANGUAGE

    @staticmethod
    def _book(connection: Any, book_id: str) -> LoreBook:
        found = repository.get_book(connection, book_id)
        if found is None:
            raise NotFoundError(NO_BOOK)
        return found

    @staticmethod
    def _entry(connection: Any, entry_id: str) -> LoreEntry:
        found = repository.get_entry(connection, entry_id)
        if found is None:
            raise NotFoundError(NO_ENTRY)
        return found
