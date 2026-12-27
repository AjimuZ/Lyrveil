"""CharacterService: creates, reads, saves and lists characters with their whole card, keeps their versions, and
duplicates, archives and purges them.

A saved change appends a version, restoring appends one too, and so do the English tags a translation gives the look
(ADR 0110); history is never rewritten. A purge is the only operation that deletes a character's rows
(docs/data-model.md, Deletion policy). Every card the service stores, a restored one included, passes the content guard
first (ADR 0018), so no text that describes a minor is written.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.consistency.content_guard import check_card
from lyrveil.domain.card import MAX_NAME_LENGTH, CharacterCard, VisualProfile
from lyrveil.domain.card_diff import FieldChange, diff_cards
from lyrveil.domain.card_locks import keep_locked
from lyrveil.domain.card_tags import (
    DraftedLook,
    PastLook,
    TagRecord,
    copy_tags,
    fields_to_translate,
    keep_newer_tags,
    look_texts,
    record_after_replacement,
    record_after_save,
    record_after_translation,
    record_of_edited_draft,
    record_of_version,
    with_drafted_tags,
)
from lyrveil.domain.characters import CharacterSummary, PurgeCounts, StoredCharacter, StoredVersion, VersionSummary
from lyrveil.domain.copies import copy_name
from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.media.store import MediaStore
from lyrveil.persistence import assets as asset_repository
from lyrveil.persistence import characters as repository
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import images as image_repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.services.card_rules import validate_card
from lyrveil.services.erasure import Erasure

STATUSES = frozenset({"active", "archived"})
_SECTION_NAMES = {"identity": "identità", "traits": "tratti", "communication": "comunicazione", "visual": "aspetto"}
_NO_CHARACTER = "Il personaggio non esiste."
_NO_VERSION = "La versione non esiste."
_JOB_RUNNING = "Un'operazione del personaggio è ancora in corso. Riprova tra poco."
# What the history says of a version that only a translation of the look made (ADR 0110).
_TAGS_SUMMARY = "Tag inglesi ricavati dall'aspetto"


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _like_pattern(text_value: str) -> str:
    escaped = text_value.strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def _full_name(card: CharacterCard) -> tuple[str, str | None]:
    return card.identity.first_name, card.identity.last_name


def _change_summary(changes: list[FieldChange]) -> str:
    """Returns the Italian summary of a version: the card sections that changed, in card order."""
    sections = list(dict.fromkeys(change.field.split(".")[0] for change in changes))
    return "Modificati: " + ", ".join(_SECTION_NAMES.get(section, section) for section in sections)


def save_card(
    connection: Connection,
    character_id: str,
    build: Callable[[CharacterCard], CharacterCard],
    *,
    actor: str,
    now: str,
    force_version: bool = False,
    note: str | None = None,
    past_record: TagRecord | None = None,
    drafted: DraftedLook | None = None,
) -> StoredCharacter:
    """Stores `build(current card)` in the caller's write transaction and returns the character. It appends version
    `current + 1` with `actor`, and the tag record that follows from the change, when the card changes or
    `force_version` is set, and otherwise writes nothing. The record is record_after_save, or record_after_replacement
    when the built card is an older version, whose record was `past_record`, or was edited from the draft that proposed
    `drafted`. The chats whose title is made of the names take the new name.

    Raises NotFoundError for an unknown character and ContentPolicyBlockedError when a text of the built card describes
    a minor; what `build` raises passes through. The caller's transaction must roll back then.
    """
    current = repository.get_card(connection, character_id)
    if current is None:
        raise NotFoundError(_NO_CHARACTER)
    card = build(current.card)
    check_card(card)
    changes = diff_cards(current.card, card)
    if not changes and not force_version:
        return current
    version_no = current.current_version_no + 1
    stored = repository.get_tag_record(connection, character_id)
    own = past_record if drafted is None else record_of_edited_draft(drafted, card.visual)
    if own is None:
        record = record_after_save(stored, current.card.visual, card.visual)
    else:
        record = record_after_replacement(stored, current.card.visual, card.visual, own)
    renamed = _full_name(card) != _full_name(current.card)
    # Asked before the change: afterwards a title made of the old names looks like one of the user.
    chats = conversation_repository.titled_by_names(connection, character_id) if renamed else []
    repository.replace_card(connection, character_id=character_id, card=card, version_no=version_no, now=now)
    for conversation_id in chats:
        conversation_repository.title_by_names(connection, conversation_id, now)
    repository.set_tag_record(connection, character_id, record)
    repository.insert_version(
        connection,
        character_id=character_id,
        version_no=version_no,
        card=card,
        change_summary=note or _change_summary(changes),
        actor=actor,
        now=now,
    )
    saved = repository.get_card(connection, character_id)
    assert saved is not None
    return saved


def _with_drafted_tags(card: CharacterCard, drafted: DraftedLook | None) -> CharacterCard:
    """Returns `card`, which was edited from `drafted` when given, with the tags a portrait wrote for it meanwhile."""
    if drafted is None:
        return card
    return card.model_copy(update={"visual": with_drafted_tags(drafted, card.visual)})


def _past_look(version: StoredVersion) -> PastLook:
    """Returns the look of `version` with what made it, as record_of_version follows it."""
    made = version.summary
    return PastLook(
        version.card.visual,
        translated=made.actor == "proposal" and made.change_summary == _TAGS_SUMMARY,
        restored=made.actor == "restore",
    )


class CharacterService:
    """Reads and writes characters of `engine`. `clock` returns the aware current time; tests pass a fake one. `media`
    holds the asset files a purge removes; without it a purge leaves them for the orphan cleanup."""

    def __init__(
        self,
        engine: Engine,
        clock: Callable[[], datetime] = _utc_now,
        media: MediaStore | None = None,
        erasure: Erasure | None = None,
    ) -> None:
        self._engine = engine
        self._clock = clock
        # A purge finishes with an Erasure (ADR 0063); without one given, it removes the files of `media` and scrubs
        # the database, but writes no backup mark.
        self._erasure = erasure if erasure is not None else Erasure(engine, media)

    def create(self, raw_card: Mapping[str, Any], drafted: DraftedLook | None = None) -> CharacterSummary:
        """Returns a new active character at version 1. `raw_card` holds `identity` and, when given, `traits`,
        `communication` and `visual`; only the first name and the age are required. `drafted` is the look of the draft
        or of the portrait that the card was edited from: its tags do not fit a text that the user rewrote since, so
        that text waits for new ones, and the card takes those the portrait wrote (lyrveil.domain.card_tags).

        Raises ValidationFailedError, with an Italian detail, for anything validate_card refuses: an age under 18 or
        over 120, an empty or over-long name, a value outside the closed lists, an unknown field, a slot tag the
        vocabulary lacks, or an outfit with a reserved key. Raises ContentPolicyBlockedError when a text describes a
        minor or a free tag is one that no picture draws. Nothing is written in either case.
        """
        card = _with_drafted_tags(validate_card(raw_card), drafted)
        record = None if drafted is None else record_of_edited_draft(drafted, card.visual)
        return self._insert_new(card, actor="user", summary="Creazione", tag_record=record)

    def create_imported(self, card: CharacterCard) -> CharacterSummary:
        """Returns a new active character at version 1 with actor `import`, holding `card`, which the caller has
        already validated with validate_card. An import never overwrites: the character always has a new id."""
        return self._insert_new(card, actor="import", summary="Importazione")

    def duplicate(self, character_id: str) -> CharacterSummary:
        """Returns a new active character holding a copy of the current card of `character_id`, at version 1 with actor
        `duplicate`. Conversations, memories and the version history are not copied. The first name gets the suffix
        " (copia)" (the name is cut to stay within its limit), so the two are told apart in every list. A look field
        that waits for English tags waits in the copy too.

        Raises NotFoundError for an unknown character. An archived source can be duplicated; the copy is active. The
        copy passes validate_card again, so a stored card that the content policy now refuses (its lists grow) raises
        ContentPolicyBlockedError instead of being copied.
        """
        source = self.get(character_id)
        raw = source.card.model_dump(mode="json")
        raw["identity"]["first_name"] = copy_name(source.card.identity.first_name, MAX_NAME_LENGTH)
        return self._insert_new(
            validate_card(raw),
            actor="duplicate",
            summary=f"Duplicato da {source.card.identity.first_name}",
            tag_record=read(self._engine, lambda connection: repository.get_tag_record(connection, character_id)),
        )

    def archive(self, character_id: str) -> CharacterSummary:
        """Hides the character from the active list; nothing is deleted. Archiving an archived character changes
        nothing. Raises NotFoundError for an unknown character."""
        return self._set_status(character_id, "archived")

    def unarchive(self, character_id: str) -> CharacterSummary:
        """Brings an archived character back to the active list. Raises NotFoundError for an unknown character."""
        return self._set_status(character_id, "active")

    def purge_preview(self, character_id: str) -> PurgeCounts:
        """Returns the counts of what `purge` would remove. Raises NotFoundError for an unknown character."""

        def work(connection: Connection) -> PurgeCounts | None:
            if repository.get(connection, character_id) is None:
                return None
            return repository.count_purge(connection, character_id)

        found = read(self._engine, work)
        if found is None:
            raise NotFoundError(_NO_CHARACTER)
        return found

    def purge(self, character_id: str) -> None:
        """Hard-deletes the character with its conversations, messages, memories, versions, assets, images, voice
        messages and notifications in one transaction, then finishes the deletion with the Erasure (files, database
        scrub, backup mark; ADR 0063). Nothing asks for the name any more: the interface confirms once. The groups it is
        in go with it (ADR 0090), with what the other members remember of them; the pictures of the other members stay
        in the gallery.

        Raises NotFoundError for an unknown character and ConflictError, deleting nothing, while a job of the character
        or of one of its groups is running. The paths of its files are checked inside the transaction, so a path outside
        the media root (MediaPathError) rolls the purge back.
        """
        erasure = self._erasure

        def work(connection: Connection) -> list[str]:
            character = repository.get(connection, character_id)
            if character is None:
                raise NotFoundError(_NO_CHARACTER)
            groups = conversation_repository.groups_of(connection, character_id)
            if repository.has_running_job(connection, character_id) or any(
                conversation_repository.has_running_job(connection, group) for group in groups
            ):
                raise ConflictError(_JOB_RUNNING)
            paths = [
                *asset_repository.file_paths(connection, character_id),
                *image_repository.file_paths(connection, character_id),
                *voice_repository.character_files(connection, character_id),
            ]
            for group in groups:
                paths.extend(voice_repository.conversation_files(connection, group))
                gone = conversation_repository.doomed_images(connection, group, delete_images=False)
                paths.extend(path for row in gone for path in (row["file_path"], row["thumb_path"]))
                conversation_repository.purge(connection, group, [row["id"] for row in gone])
            paths = list(dict.fromkeys(paths))
            erasure.check(paths)
            repository.purge(connection, character_id)
            return paths

        erasure.finish(write(self._engine, work))

    def create_demo(self, card: CharacterCard) -> CharacterSummary:
        """Returns a new active character flagged `is_demo`, at version 1 with actor `import`, holding `card`, which the
        caller has already validated with validate_card. The flag and the card are written in one transaction."""
        return self._insert_new(card, actor="import", summary="Personaggio dimostrativo", demo=True)

    def demo_names(self) -> set[tuple[str, str | None]]:
        """Returns the (first name, last name) of every demo character, whatever its status."""
        return read(self._engine, repository.demo_names)

    def _insert_new(
        self,
        card: CharacterCard,
        *,
        actor: str,
        summary: str,
        demo: bool = False,
        tag_record: TagRecord | None = None,
    ) -> CharacterSummary:
        """Stores `card` as a new active character at version 1 and returns it, flagged as a demo when `demo` and with
        `tag_record` when its tags have one. Raises ContentPolicyBlockedError, writing nothing, when a text of `card`
        describes a minor."""
        # This service is the only writer of cards, so all its write paths check every card, whatever the caller did.
        check_card(card)
        character_id = new_id()
        now = to_utc_text(self._clock())

        def work(connection: Any) -> CharacterSummary:
            repository.insert(connection, character_id=character_id, card=card, now=now)
            if demo:
                repository.mark_demo(connection, character_id)
            if tag_record is not None:
                repository.set_tag_record(connection, character_id, tag_record)
            repository.insert_version(
                connection,
                character_id=character_id,
                version_no=1,
                card=card,
                change_summary=summary,
                actor=actor,
                now=now,
            )
            created = repository.get(connection, character_id)
            assert created is not None
            return created

        return write(self._engine, work)

    def _set_status(self, character_id: str, status: str) -> CharacterSummary:
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> CharacterSummary:
            current = repository.get(connection, character_id)
            if current is None:
                raise NotFoundError(_NO_CHARACTER)
            if current.status == status:
                return current
            repository.set_status(connection, character_id=character_id, status=status, now=now)
            changed = repository.get(connection, character_id)
            assert changed is not None
            return changed

        return write(self._engine, work)

    def get(self, character_id: str) -> StoredCharacter:
        """Returns the character with its whole card. Raises NotFoundError when no character has that id."""
        found = read(self._engine, lambda connection: repository.get_card(connection, character_id))
        if found is None:
            raise NotFoundError(_NO_CHARACTER)
        return found

    def update(
        self,
        character_id: str,
        raw_card: Mapping[str, Any],
        base_version_no: int | None = None,
        drafted: DraftedLook | None = None,
    ) -> StoredCharacter:
        """Saves `raw_card` as the character's card, the user's own edit. It is authoritative: the locks it carries
        are the new locks, so a locked trait or field changes only when the same save unlocks it.

        `base_version_no` is the version the user was editing. With it, the English tags that `raw_card` still holds
        as that version had them take their current value, so a save does not undo the tags that a translation stored
        meanwhile (keep_newer_tags). `drafted` is the look that the card was edited from, as in `create`.

        Returns the character. A card equal to the stored one writes nothing and keeps the version number; any other
        appends a version with actor `user` and a summary of the sections that changed.

        Raises NotFoundError for an unknown character or base version, ValidationFailedError for what validate_card
        refuses and ContentPolicyBlockedError when a text describes a minor or a free tag is one that no picture draws;
        the stored card stays as it was in every case.
        """
        card = _with_drafted_tags(validate_card(raw_card), drafted)
        if base_version_no is None:
            return self._save(character_id, lambda _current: card, actor="user", drafted=drafted)
        base = self.get_version(character_id, base_version_no).card.visual

        def with_newer_tags(current: CharacterCard) -> CharacterCard:
            return card.model_copy(update={"visual": keep_newer_tags(base, current.visual, card.visual)})

        return self._save(character_id, with_newer_tags, actor="user", drafted=drafted)

    def store_tags(
        self, character_id: str, read_look: VisualProfile, translated: VisualProfile, fields: Sequence[str]
    ) -> int | None:
        """Stores the tags that a translation of `read_look`, the look as it was read, gave to `fields`
        (lyrveil.domain.card_tags), and returns the number of the version it appended, with actor `proposal`.

        Returns None and appends nothing when the tags are the stored ones, when the character is gone, and when the
        look changed since it was read, because the user wrote another text, chose tags or locked a field: the look of
        today still waits then, for a translation of its own. Raises ContentPolicyBlockedError, writing nothing, when a
        text of the stored card describes a minor.
        """
        now = to_utc_text(self._clock())
        read_texts = look_texts(read_look)

        def work(connection: Connection) -> int | None:
            current = repository.get_card(connection, character_id)
            if current is None:
                return None
            look, record = current.card.visual, repository.get_tag_record(connection, character_id)
            texts = look_texts(look)
            if fields_to_translate(look, record) != list(fields) or any(
                texts.get(field) != read_texts.get(field) for field in fields
            ):
                return None
            tagged = copy_tags(translated, look, fields)
            card = current.card.model_copy(update={"visual": tagged})
            check_card(card)
            repository.set_tag_record(connection, character_id, record_after_translation(record, look, tagged, fields))
            if not diff_cards(current.card, card):
                return None
            version_no = current.current_version_no + 1
            repository.replace_tags(
                connection, character_id=character_id, visual=tagged, version_no=version_no, now=now
            )
            repository.insert_version(
                connection,
                character_id=character_id,
                version_no=version_no,
                card=card,
                change_summary=_TAGS_SUMMARY,
                actor="proposal",
                now=now,
            )
            return version_no

        return write(self._engine, work)

    def apply_proposal(self, character_id: str, raw_card: Mapping[str, Any]) -> StoredCharacter:
        """Saves a whole card that an automatic source proposes. Locked traits and locked visual fields of the stored
        card survive (`keep_locked`), and the version has actor `proposal`. A memory that proposes one field goes
        through ProfileProposalService instead (ADR 0081), which refuses a locked field rather than dropping it.

        Returns the character, unchanged when the proposal changes nothing once the locks are applied. Raises
        NotFoundError, ValidationFailedError and ContentPolicyBlockedError as `update` does: a proposal goes through
        the same content guard as the user's own save.
        """
        proposed = validate_card(raw_card)
        return self._save(character_id, lambda current: keep_locked(current, proposed), actor="proposal")

    def restore(self, character_id: str, version_no: int) -> StoredCharacter:
        """Appends a new version, actor `restore`, holding the card of version `version_no`, and makes it current.
        History is not rewritten. The version is appended even when the card equals the current one. A look field whose
        tags waited for a translation in that version waits again (lyrveil.domain.card_tags).

        Raises NotFoundError for an unknown character or version, and ContentPolicyBlockedError, writing nothing, when
        the old card holds text that the content guard refuses today, since an old version may predate a list entry.
        """
        history = read(self._engine, lambda connection: repository.list_version_cards(connection, character_id))
        numbers = [version.summary.version_no for version in history]
        if version_no not in numbers:
            self.get(character_id)
            raise NotFoundError(_NO_VERSION)
        position = numbers.index(version_no)
        card, summary = history[position].card, f"Ripristinata la versione {version_no}"
        past = record_of_version([_past_look(version) for version in history], position)
        return self._save(
            character_id, lambda _current: card, actor="restore", force_version=True, note=summary, past_record=past
        )

    def list_versions(self, character_id: str) -> list[VersionSummary]:
        """Returns the versions of the character, newest first. Raises NotFoundError for an unknown character."""

        def work(connection: Connection) -> list[VersionSummary] | None:
            if repository.get(connection, character_id) is None:
                return None
            return repository.list_versions(connection, character_id)

        found = read(self._engine, work)
        if found is None:
            raise NotFoundError(_NO_CHARACTER)
        return found

    def get_version(self, character_id: str, version_no: int) -> StoredVersion:
        """Returns one version with its card. Raises NotFoundError for an unknown character or version."""
        found = read(self._engine, lambda connection: repository.get_version(connection, character_id, version_no))
        if found is None:
            self.get(character_id)
            raise NotFoundError(_NO_VERSION)
        return found

    def diff(self, character_id: str, from_no: int, to_no: int) -> list[FieldChange]:
        """Returns the fields whose value differs between versions `from_no` and `to_no`, in card order. Raises
        NotFoundError for an unknown character or version."""
        before = self.get_version(character_id, from_no)
        after = self.get_version(character_id, to_no)
        return diff_cards(before.card, after.card)

    def _save(
        self,
        character_id: str,
        build: Callable[[CharacterCard], CharacterCard],
        *,
        actor: str,
        force_version: bool = False,
        note: str | None = None,
        past_record: TagRecord | None = None,
        drafted: DraftedLook | None = None,
    ) -> StoredCharacter:
        """Runs `save_card` in a write transaction of its own, at the clock's time."""
        now = to_utc_text(self._clock())

        def work(connection: Connection) -> StoredCharacter:
            return save_card(
                connection,
                character_id,
                build,
                actor=actor,
                now=now,
                force_version=force_version,
                note=note,
                past_record=past_record,
                drafted=drafted,
            )

        return write(self._engine, work)

    def list_characters(self, status: str = "active", q: str | None = None) -> list[CharacterSummary]:
        """Returns the characters in `status`, newest update first. A non-blank `q` keeps those whose full name
        contains it, ignoring case; it is plain text, so `%` and `_` match themselves.

        Raises ValidationFailedError for a status outside STATUSES.
        """
        if status not in STATUSES:
            raise ValidationFailedError("Lo stato richiesto non è valido.")
        like = _like_pattern(q) if q is not None and q.strip() else None
        return read(self._engine, lambda connection: repository.list_all(connection, status, like))
