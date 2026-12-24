"""ProfileProposalService: the memories that ask to change the character, as proposals the user applies to one field of
the card (ADR 0081).

An extraction stores such a request as an `identity_candidate` memory, which no prompt ever shows, so it changes nothing
by itself. The list suggests a field and a value for each, by the rules of lyrveil.services.proposal_rules, and applying
writes what the user reviewed. Refusing a proposal is deleting its memory (MemoryService.delete).
"""

from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine

from lyrveil.domain.errors import ConflictError, NotFoundError, ValidationFailedError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.images.tags import load_vocabulary
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import memories as stored_memories
from lyrveil.persistence import memory_studio as repository
from lyrveil.services.card_rules import validate_card
from lyrveil.services.characters import save_card
from lyrveil.services.memories import leave_tombstone
from lyrveil.services.memory_studio import memory_detail
from lyrveil.services.proposal_rules import PROPOSAL_FIELDS, change_field, current_text, is_locked, suggest

MAX_PROPOSALS = 200
_NO_CHARACTER = "Il personaggio non esiste."
_NO_MEMORY = "Il ricordo non esiste."
_NOT_A_PROPOSAL = "Questo ricordo non è una proposta per la scheda."
_CLOSED = "Questa proposta è già stata chiusa."


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class AppliedProposal:
    """The character whose card holds the proposal now, the card's version, and whether that version is new."""

    character_id: str
    version_no: int
    changed: bool


class ProfileProposalService:
    """Lists and applies the proposals for the card on `engine`. `clock` returns the aware current time."""

    def __init__(self, engine: Engine, clock: Callable[[], datetime] = _utc_now) -> None:
        self._engine = engine
        self._clock = clock

    def list_proposals(self, character_id: str, conversation_id: str | None = None) -> dict[str, Any]:
        """Returns the proposals that wait for the user, or those of one conversation, the newest first and up to 200,
        and the card fields they can change.

        `items` holds for each the `memory` (as MemoryStudioService.get_memory returns it) with the suggested `field`,
        `value` and `photo_tag`. `fields` holds, in the order to show them, the `path`, the `mode`, the `current` text
        (None for the traits) and whether the card locks it. Raises NotFoundError for an unknown character.
        """
        vocabulary = load_vocabulary()

        def work(connection: Connection) -> dict[str, Any]:
            character = character_repository.get_card(connection, character_id)
            if character is None:
                raise NotFoundError(_NO_CHARACTER)
            items = []
            for memory_id in repository.proposal_ids(connection, character_id, conversation_id, MAX_PROPOSALS):
                memory = memory_detail(connection, memory_id)
                suggestion = suggest(
                    memory["subject_key"], memory["value_text"], memory["content"], memory["language"], vocabulary
                )
                items.append({"memory": memory, **asdict(suggestion)})
            fields = [
                {
                    "path": path,
                    "mode": mode,
                    "current": current_text(character.card, path),
                    "locked": is_locked(character.card, path),
                }
                for path, mode in PROPOSAL_FIELDS.items()
            ]
            return {"items": items, "fields": fields}

        return read(self._engine, work)

    def apply(
        self, memory_id: str, field: str, value: str, photo_tag: str | None, current: str | None
    ) -> AppliedProposal:
        """Writes `value` in one `field` of the character's card and closes the proposal, in one transaction.

        The card gets a new version with actor `proposal`, or none when it already says so. The memory becomes
        `superseded` with a revision by `user` (`applied_to_profile`) and leaves a tombstone, so the same messages do
        not propose it again. Its text and history stay. `photo_tag` is the English tag to give the photos too, and
        `current` the text the user saw in the field; `change_field` tells what each may be.

        Raises NotFoundError for an unknown memory, ValidationFailedError for a memory that is no proposal and for a
        field, value or tag the card cannot take, ConflictError when the proposal is closed, the field is locked or the
        card changed meanwhile, and ContentPolicyBlockedError when the new text describes a minor. Nothing is written
        in any of these cases.
        """
        now = to_utc_text(self._clock())
        vocabulary = load_vocabulary()

        def work(connection: Connection) -> AppliedProposal:
            memory = repository.get_memory(connection, memory_id)
            if memory is None:
                raise NotFoundError(_NO_MEMORY)
            if memory["kind"] != "identity_candidate":
                raise ValidationFailedError(_NOT_A_PROPOSAL)
            if memory["status"] not in ("active", "uncertain"):
                raise ConflictError(_CLOSED)
            character = character_repository.get_card(connection, memory["character_id"])
            assert character is not None, "a memory's character exists"
            saved = save_card(
                connection,
                character.id,
                lambda card: validate_card(change_field(card, field, value, photo_tag, current, vocabulary)),
                actor="proposal",
                now=now,
            )
            stored = stored_memories.get(connection, memory_id)
            assert stored is not None, "the memory was read in this transaction"
            repository.close_proposal(connection, memory_id, now)
            leave_tombstone(connection, stored, now)
            return AppliedProposal(
                character_id=saved.id,
                version_no=saved.current_version_no,
                changed=saved.current_version_no != character.current_version_no,
            )

        return write(self._engine, work)
