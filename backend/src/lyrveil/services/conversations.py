"""ConversationService: creates, lists, changes, reads and deletes conversations.

Deletion follows docs/data-model.md (Deletion policy) and ADR 0063: a delete removes the conversation for good, with
everything written from it and, when asked, its images, and nothing can bring it back.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.consistency.checks import fold
from lyrveil.consistency.written_language import READ_MESSAGES, written_language
from lyrveil.domain.card_placeholders import render_text
from lyrveil.domain.conversations import (
    MAX_MEMBERS,
    CharacterRef,
    Conversation,
    ConversationStatus,
    names_as_title,
)
from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.messages import Author, MessageStatus, VariantSource, VariantStatus, content_hash
from lyrveil.domain.personas import MAX_NOTE_CHARS, PersonaStatus
from lyrveil.domain.scenarios import Scenario, ScenarioStatus
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import conversations as repository
from lyrveil.persistence import image_proposals as proposal_repository
from lyrveil.persistence import lore as lore_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence import personas as persona_repository
from lyrveil.persistence import scenarios as scenario_repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.search import match_query
from lyrveil.services.erasure import Erasure
from lyrveil.services.image_proposal_rules import waiting_proposal
from lyrveil.services.personas import NO_PERSONA, guard_text
from lyrveil.services.world_links import link_worlds

# The fields PATCH may change (docs/api.md, Conversations). `persona_id` is not one of them: it never changes.
PATCHABLE = frozenset(
    {
        "title",
        "pinned",
        "archived",
        "language",
        "shares_memory",
        "persona_note",
        "debug_mode",
        "voice_replies",
        "group_reply_mode",
        "group_cross_replies",
    }
)
# Those of them that only a group has.
_OF_A_GROUP = frozenset({"group_reply_mode", "group_cross_replies"})
_NO_CHAT = "Conversazione non trovata."
_JOB_RUNNING = "Lyrveil sta ancora lavorando su questa chat (una risposta, una foto o i ricordi): riprova tra poco."
_NOTE_LABEL = "nota sulla persona"
_TOO_MANY = f"In un gruppo ci sono al massimo {MAX_MEMBERS} personaggi."
_TWICE = "Lo stesso personaggio non può stare due volte in un gruppo."
_SAME_NAME = "In un gruppo ognuno deve avere un nome diverso, anche tu: dal nome si capisce chi scrive."
_ONLY_GROUPS = "Vale solo per le chat di gruppo."
_ARCHIVED = "La conversazione è archiviata."
_STAYS_PRIVATE = "Una chat con un solo personaggio non diventa un gruppo: iniziane uno da «Nuova conversazione»."
_ALREADY_IN = "È già nel gruppo."
_NOT_BACK = "Ha già fatto parte di questo gruppo: per riaverlo inizia un gruppo nuovo."
_NOT_IN = "Questo personaggio non è nel gruppo."
_FIRST_STAYS = "La chat è nata con questo personaggio: può uscire solo chi si è aggiunto."
_LAST_TWO = "In un gruppo restano almeno due personaggi: per parlare con uno solo inizia una nuova chat."
_STILL_WRITING = "Aspetta che finiscano di rispondere, poi puoi cambiare chi c'è nel gruppo."


def _checked_note(note: str | None) -> str:
    """Returns the persona note trimmed. Raises ValidationFailedError over MAX_NOTE_CHARS and ContentPolicyBlockedError
    when the note fails the content guard, as the text of a persona does: the model reads both."""
    value = (note or "").strip()
    if len(value) > MAX_NOTE_CHARS:
        raise ValidationFailedError(f"Il campo «{_NOTE_LABEL}» supera {MAX_NOTE_CHARS} caratteri.")
    guard_text(value, _NOTE_LABEL)
    return value


def _check_group(others: Sequence[str], character_id: str) -> None:
    """Raises ValidationFailedError when `others` cannot join `character_id` in a new group: too many, or somebody
    twice."""
    if len(others) >= MAX_MEMBERS:
        raise ValidationFailedError(_TOO_MANY)
    if len({character_id, *others}) <= len(others):
        raise ValidationFailedError(_TWICE)


def _find_member(connection: Connection, character_id: str) -> CharacterRef:
    """Returns the character of a new chat. Raises NotFoundError when it does not exist and ConflictError when it is
    archived."""
    character = repository.find_character(connection, character_id)
    if character is None:
        raise NotFoundError("Personaggio non trovato.")
    if not character.active:
        raise ConflictError("Il personaggio è archiviato.")
    return character


def _find_scenario(connection: Connection, scenario_id: str, members: Sequence[CharacterRef]) -> Scenario:
    """Returns the scenario of a new chat of `members`. Raises NotFoundError when it does not exist, and ConflictError
    when it is archived or made for a character that is not one of them."""
    scenario = scenario_repository.get(connection, scenario_id)
    if scenario is None:
        raise NotFoundError("Scenario non trovato.")
    if scenario.status is ScenarioStatus.ARCHIVED:
        raise ConflictError("Lo scenario è archiviato.")
    if scenario.character_id is not None and scenario.character_id not in {member.id for member in members}:
        raise ConflictError("Lo scenario è pensato per un altro personaggio.")
    return scenario


def _your_names(persona_name: str) -> set[str]:
    """Returns the names that no member of a group may have as its first name, because they are the user's: the whole
    name of the persona and its first word."""
    return {fold(persona_name), *fold(persona_name).split()[:1]}


def _check_names(connection: Connection, members: Sequence[CharacterRef], persona_id: str) -> None:
    """Raises ValidationFailedError when two in the group, the user included, have the same first name: every line of
    its transcript opens with a name, and a message calls a member by it (ADR 0090)."""
    persona = persona_repository.get(connection, persona_id)
    assert persona is not None, "the persona of a new chat was just read"
    names = [fold(member.first_name) for member in members]
    if len(set(names)) < len(names) or not _your_names(persona.name).isdisjoint(names):
        raise ValidationFailedError(_SAME_NAME)


def _check_joins(conversation: Conversation, character: CharacterRef) -> None:
    """Raises ConflictError when `character` is in the group already, and ValidationFailedError when there is no room
    or its first name is somebody else's: of the user, of a member, or of one that left, whose messages keep it."""
    if character.id in conversation.member_ids:
        raise ConflictError(_ALREADY_IN)
    if len(conversation.members) >= MAX_MEMBERS:
        raise ValidationFailedError(_TOO_MANY)
    taken = {fold(member.first_name) for member in conversation.everyone if member.character_id != character.id}
    if fold(character.first_name) in taken | _your_names(conversation.persona_name or ""):
        raise ValidationFailedError(_SAME_NAME)


def _persona_for_new_chat(connection: Connection, requested: str | None, scenario: Scenario | None) -> str:
    """Returns the id of the persona a new conversation takes: `requested` when given, else the scenario's persona, else
    the default one.

    An archived persona is never chosen for a new conversation: a `requested` one raises ConflictError, and one that
    only the scenario names is skipped for the default persona, because the user did not pick it. Raises NotFoundError
    when `requested` names no persona.
    """
    if requested is not None:
        persona = persona_repository.get(connection, requested)
        if persona is None:
            raise NotFoundError(NO_PERSONA)
        if persona.status is PersonaStatus.ARCHIVED:
            raise ConflictError("La persona è archiviata.")
        return persona.id
    if scenario is not None and scenario.persona_id is not None:
        named = persona_repository.get(connection, scenario.persona_id)
        if named is not None and named.status is PersonaStatus.ACTIVE:
            return named.id
    default = persona_repository.default_id(connection)
    if default is None:
        raise RuntimeError("no default persona: migration 0020 has not run")
    return default


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _opened(connection: Connection, conversation: Conversation, now: datetime) -> Conversation:
    """Returns the conversation with what only an open chat shows: the language the user's newest messages are written
    in (ADR 0099), None when they do not tell, and the photo that waits for the user's answer at `now` (ADR 0117)."""
    texts = message_repository.newest_user_texts(connection, conversation.id, READ_MESSAGES)
    waiting = waiting_proposal(connection, conversation, now)
    return replace(
        conversation,
        written_language=written_language(texts),
        image_proposal=None if waiting is None else proposal_repository.document(waiting),
    )


def _write_opening_message(
    connection: Connection, conversation_id: str, character_id: str, content: str, now: str
) -> None:
    """Adds the scenario's opening message as the chat's first message: a complete character message with one
    generated variant, as a reply leaves it, so history, search and the prompt treat it like any other turn."""
    message_id, variant_id = new_id(), new_id()
    message_repository.insert_message(
        connection,
        message_id=message_id,
        conversation_id=conversation_id,
        seq=message_repository.take_seq(connection, conversation_id, now),
        client_message_id=None,
        author=Author.CHARACTER,
        character_id=character_id,
        status=MessageStatus.COMPLETE,
        read_state=None,
        content=content,
        now=now,
    )
    message_repository.insert_variant(
        connection,
        variant_id=variant_id,
        message_id=message_id,
        content=content,
        content_hash=content_hash(content),
        source=VariantSource.GENERATED,
        status=VariantStatus.COMPLETE,
        now=now,
    )
    message_repository.update_message(connection, message_id, active_variant_id=variant_id)


class ConversationService:
    """Reads and changes conversations of `engine`. `clock` returns the aware current time; tests pass a fake one.
    `erasure` finishes a delete after its commit (files, database scrub, backup mark); without it, as in tests that
    only read, a delete removes the rows alone.

    Every method that finds no visible conversation raises NotFoundError; a row left in the old `deleted` status is
    invisible until purge_leftovers removes it.
    """

    def __init__(
        self, engine: Engine, clock: Callable[[], datetime] = _utc_now, erasure: Erasure | None = None
    ) -> None:
        self._engine = engine
        self._clock = clock
        self._erasure = erasure

    def create(
        self,
        character_id: str,
        *,
        others: Sequence[str] = (),
        scenario_id: str | None = None,
        title: str | None = None,
        language: str | None = None,
        shares_memory: bool = False,
        persona_id: str | None = None,
        persona_note: str | None = None,
        world_ids: Sequence[str] = (),
    ) -> Conversation:
        """Returns a new active conversation with the character. The title defaults to its name (names_as_title) and the
        language to the scenario's, else to inheriting the character's. A character can have any number of
        conversations; each one has its own history, so none reads another's. With `shares_memory` it and the others of
        the same character and persona that have it too read each other's memories (ADR 0079).

        `others` are the ids of the other characters of a group, in their order after the first (ADR 0090). add_member
        and remove_member change them later. A group has at most MAX_MEMBERS characters and a different first name for
        everybody in it, the user included; else ValidationFailedError.

        With a `scenario_id` the conversation stores a copy of the scenario (Scenario.snapshot) and a copy of its world
        links (ADR 0049), and a non-empty opening message becomes its first message, written by the character, with
        `{{char}}` and `{{user}}` replaced by the names of the character and of the persona. In a group that character
        is the one that the scenario was made for, in any place, or the first one when it is for anybody, and the copy
        says which (ADR 0120).

        `world_ids` are worlds linked to this conversation alone, beside those of the scenario; one that the scenario
        already gave is linked once (ADR 0118). Every member of a group reads them.

        The conversation's persona is fixed here (ADR 0048): `persona_id`, else the scenario's persona, else the
        default one. `persona_note` (up to MAX_NOTE_CHARS) is what the character knows of the user at the start; it
        can be edited later, the persona cannot. Raises NotFoundError when the character, the scenario, the persona or
        a world does not exist, ConflictError when a character, the scenario, the requested persona or a world is
        archived or the scenario is for a character that is not in the chat, and ValidationFailedError or
        ContentPolicyBlockedError for a refused note. Nothing is stored then.
        """
        now = to_utc_text(self._clock())
        note = _checked_note(persona_note)
        _check_group(others, character_id)

        def work(connection: Any) -> Conversation:
            character = _find_member(connection, character_id)
            members = [character, *(_find_member(connection, other) for other in others)]
            scenario = None if scenario_id is None else _find_scenario(connection, scenario_id, members)
            made_for = None if scenario is None else scenario.character_id
            lead = next((member for member in members if member.id == made_for), character)
            chosen_persona = _persona_for_new_chat(connection, persona_id, scenario)
            if others:
                _check_names(connection, members, chosen_persona)
            conversation_id = new_id()
            repository.insert(
                connection,
                conversation_id=conversation_id,
                character_id=character.id,
                title=(title or "").strip() or names_as_title(members),
                language=language or (scenario.language if scenario else None),
                shares_memory=shares_memory,
                now=now,
                scenario_id=scenario_id,
                scenario_snapshot=None if scenario is None else scenario.snapshot(lead.id if others else None),
                persona_id=chosen_persona,
                persona_note=note,
            )
            repository.add_members(connection, conversation_id, others)
            if scenario is not None:
                # ADR 0049: the conversation keeps its own copy of the scenario's world links from here on.
                lore_repository.copy_scenario_links(connection, scenario.id, conversation_id, now, new_id)
            link_worlds(connection, world_ids, "conversation_id", conversation_id, now)
            if scenario is not None and scenario.opening_message:
                persona = persona_repository.get(connection, chosen_persona)
                assert persona is not None, "the persona of a new chat was just read"
                opening = render_text(scenario.opening_message, lead.first_name, persona.name)
                _write_opening_message(connection, conversation_id, lead.id, opening, now)
            created = repository.get(connection, conversation_id)
            assert created is not None
            return created

        return write(self._engine, work)

    def list_conversations(
        self,
        status: ConversationStatus = ConversationStatus.ACTIVE,
        character_id: str | None = None,
        q: str | None = None,
        world_id: str | None = None,
        *,
        include_past: bool = False,
    ) -> list[Conversation]:
        """Returns the conversations in `status`, pinned first and then by latest activity. With a `character_id` they
        are those that the character is in and, with `include_past`, those that it left (ADR 0120).

        A non-blank `q` keeps those whose title or message text contains every word of it, with accents ignored. `q`
        is plain text: it never acts as search syntax. A `q` with no letter or digit matches nothing. A `world_id`
        keeps those linked to that world or with a character linked to it; an unknown one matches nothing.
        """
        match = None if q is None or not q.strip() else match_query(q)
        if q is not None and q.strip() and match is None:
            return []

        def work(connection: Connection) -> list[Conversation]:
            return repository.list_all(connection, status, character_id, match, world_id, include_past=include_past)

        return read(self._engine, work)

    def get(self, conversation_id: str) -> Conversation:
        """Returns the conversation unless it is deleted; raises NotFoundError otherwise."""

        def work(connection: Connection) -> Conversation:
            found = repository.get(connection, conversation_id)
            if found is None or found.status is ConversationStatus.DELETED:
                raise NotFoundError(_NO_CHAT)
            return _opened(connection, found, self._clock())

        return read(self._engine, work)

    def update(self, conversation_id: str, changes: Mapping[str, Any]) -> Conversation:
        """Applies the PATCH `changes` and returns the conversation.

        `changes` holds only the fields to change, from PATCHABLE: `title` (blank restores Conversation.default_title),
        `pinned` (a new pin takes the current time and an existing one is kept), `archived`, `language` (None
        inherits), `shares_memory` (ADR 0079), `persona_note` (blank clears it), `debug_mode` (ADR 0063) and
        `voice_replies`, a ChatVoiceReplies (ADR 0095). These four apply from the next reply. `group_reply_mode`, a
        GroupReplyMode, applies from the next message and `group_cross_replies` from the next reply that ends, and None
        gives the choice back to the number of characters (ADR 0120). Raises ValidationFailedError for `persona_id`,
        which never changes, or an invalid note, ConflictError for a choice of the groups in a chat with one character,
        and ValueError for any other key.
        """
        if "persona_id" in changes:
            raise ValidationFailedError("La persona di una conversazione non si cambia dopo la creazione.")
        unknown = set(changes) - PATCHABLE
        if unknown:
            raise ValueError(f"not patchable: {sorted(unknown)}")
        now = to_utc_text(self._clock())
        note = _checked_note(changes["persona_note"]) if "persona_note" in changes else None

        def work(connection: Any) -> Conversation:
            current = repository.get(connection, conversation_id)
            if current is None or current.status is ConversationStatus.DELETED:
                raise NotFoundError(_NO_CHAT)
            if not current.is_group and not _OF_A_GROUP.isdisjoint(changes):
                raise ConflictError(_ONLY_GROUPS)
            columns: dict[str, object] = {}
            if note is not None:
                columns["persona_note"] = note
            if "title" in changes:
                columns["title"] = (changes["title"] or "").strip() or current.default_title
            if "pinned" in changes:
                columns["pinned_at"] = (current.pinned_at or now) if changes["pinned"] else None
            if "archived" in changes:
                columns["status"] = (
                    ConversationStatus.ARCHIVED if changes["archived"] else ConversationStatus.ACTIVE
                ).value
            if "language" in changes:
                columns["language"] = changes["language"]
            if "shares_memory" in changes:
                columns["shares_memory"] = int(bool(changes["shares_memory"]))
            if "debug_mode" in changes:
                columns["debug_mode"] = int(bool(changes["debug_mode"]))
            if "voice_replies" in changes:
                columns["voice_replies"] = changes["voice_replies"]
            if "group_reply_mode" in changes:
                columns["group_reply_mode"] = changes["group_reply_mode"]
            if "group_cross_replies" in changes:
                chosen = changes["group_cross_replies"]
                columns["group_cross_replies"] = None if chosen is None else int(chosen)
            if columns:
                repository.update(connection, conversation_id, now, **columns)
            updated = repository.get(connection, conversation_id)
            assert updated is not None
            return _opened(connection, updated, self._clock())

        return write(self._engine, work)

    def add_member(self, conversation_id: str, character_id: str) -> Conversation:
        """Puts one more character in a group and returns the conversation (ADR 0120). It comes after the last message:
        it reads the older ones, and none of them ever becomes a memory of its own. In a chat that shares its memories
        it brings what it remembers of its other chats that share them with the same persona.

        One that left comes back only while nobody has written since, as if it had never left. A title made of the names
        follows who is there.

        Raises NotFoundError for a missing or deleted conversation and for an unknown character, ConflictError for an
        archived conversation, one with a single character, an archived character, one that is there already or that
        left before other messages, and while a message is still to come (persistence.messages.is_producing), and
        ValidationFailedError for one over MAX_MEMBERS and for a first name that somebody has, or had, in the group.
        Nothing changes then.
        """
        now = to_utc_text(self._clock())

        def change(connection: Connection, conversation: Conversation) -> None:
            if not conversation.is_group:
                raise ConflictError(_STAYS_PRIVATE)
            _check_joins(conversation, _find_member(connection, character_id))
            if message_repository.is_producing(connection, conversation_id):
                raise ConflictError(_STILL_WRITING)
            if not repository.add_member(connection, conversation_id, character_id):
                raise ConflictError(_NOT_BACK)

        return write(self._engine, lambda connection: self._change_members(connection, conversation_id, change, now))

    def remove_member(self, conversation_id: str, character_id: str) -> Conversation:
        """Takes a character out of a group and returns the conversation (ADR 0120). Its messages stay under its name,
        and so do its memories; it reads and writes nothing more there. One that was there for no message leaves no
        trace. A title made of the names follows who is there.

        Raises NotFoundError for a missing or deleted conversation and for a character that is not there now, and
        ConflictError for an archived conversation, the character that the chat started with, one of the last two, and
        while a message is still to come. Nothing changes then.
        """
        now = to_utc_text(self._clock())

        def change(connection: Connection, conversation: Conversation) -> None:
            if character_id not in conversation.member_ids:
                raise NotFoundError(_NOT_IN)
            if character_id == conversation.character_id:
                raise ConflictError(_FIRST_STAYS)
            if len(conversation.members) <= 2:
                raise ConflictError(_LAST_TWO)
            if message_repository.is_producing(connection, conversation_id):
                raise ConflictError(_STILL_WRITING)
            repository.remove_member(connection, conversation_id, character_id)

        return write(self._engine, lambda connection: self._change_members(connection, conversation_id, change, now))

    def _change_members(
        self,
        connection: Connection,
        conversation_id: str,
        change: Callable[[Connection, Conversation], None],
        now: str,
    ) -> Conversation:
        """Runs `change`, which adds or removes a member or raises, on the active chat and returns it as it is then."""
        current = repository.get(connection, conversation_id)
        if current is None or current.status is ConversationStatus.DELETED:
            raise NotFoundError(_NO_CHAT)
        if current.status is ConversationStatus.ARCHIVED:
            raise ConflictError(_ARCHIVED)
        change(connection, current)
        changed = repository.get(connection, conversation_id)
        assert changed is not None
        named = {"title": changed.default_title} if current.title == current.default_title else {}
        repository.update(connection, conversation_id, now, **named)
        updated = repository.get(connection, conversation_id)
        assert updated is not None
        return _opened(connection, updated, self._clock())

    def mark_read(self, conversation_id: str, up_to_seq: int) -> Conversation:
        """Records that the user has read the chat up to message number `up_to_seq` and returns the conversation with
        its new unread count.

        The mark only moves forward: an older `up_to_seq` changes nothing, and one beyond the last message is cut to
        it, so a message that arrives later still counts as unread. Raises NotFoundError when the conversation does
        not exist or is deleted.
        """

        def work(connection: Any) -> Conversation:
            current = repository.get(connection, conversation_id)
            if current is None or current.status is ConversationStatus.DELETED:
                raise NotFoundError(_NO_CHAT)
            repository.mark_read(connection, conversation_id, up_to_seq)
            updated = repository.get(connection, conversation_id)
            assert updated is not None
            return _opened(connection, updated, self._clock())

        return write(self._engine, work)

    def delete(self, conversation_id: str, *, delete_images: bool = False) -> None:
        """Deletes the conversation for good (ADR 0063): its messages, everything written from them (memories that
        came only from it, summaries, state, prompts, proposals, scheduled events, notifications, jobs) and, with
        `delete_images`, its images and their files. Without it, the images stay in the gallery with no conversation.
        Its voice messages and their files always go (ADR 0094).
        An image that the user made a photo of the character stays in either case. Then `erasure` scrubs the database
        and marks the backups written before as stale.

        Raises NotFoundError when it does not exist or is in the old `deleted` status, and ConflictError, deleting
        nothing, while a job of the conversation is running (a reply or an image being produced). The paths of the files
        are checked inside the transaction, so one outside the media root (MediaPathError) rolls the delete back.
        """
        self._purge(conversation_id, delete_images=delete_images, leftover=False)

    def purge_leftovers(self) -> int:
        """Deletes for good the conversations still in the `deleted` status of the soft delete before ADR 0063, keeping
        their images in the gallery as that delete did, and returns how many it removed. Run it once at startup, before
        the job worker; a conversation with a running job is left for the next start."""
        ids = read(self._engine, repository.deleted_ids)
        removed = 0
        for conversation_id in ids:
            try:
                self._purge(conversation_id, delete_images=False, leftover=True)
            except ConflictError:
                continue
            removed += 1
        return removed

    def _purge(self, conversation_id: str, *, delete_images: bool, leftover: bool) -> None:
        erasure = self._erasure

        def work(connection: Any) -> list[str]:
            current = repository.get(connection, conversation_id)
            # A delete finds only visible conversations, purge_leftovers only those in the old `deleted` status.
            if current is None or (current.status is ConversationStatus.DELETED) is not leftover:
                raise NotFoundError(_NO_CHAT)
            if repository.has_running_job(connection, conversation_id):
                raise ConflictError(_JOB_RUNNING)
            images = repository.doomed_images(connection, conversation_id, delete_images=delete_images)
            paths = [path for row in images for path in (row["file_path"], row["thumb_path"])]
            paths.extend(voice_repository.conversation_files(connection, conversation_id))
            if erasure is not None:
                erasure.check(paths)
            repository.purge(connection, conversation_id, [row["id"] for row in images])
            return paths

        paths = write(self._engine, work)
        if erasure is not None:
            erasure.finish(paths)
