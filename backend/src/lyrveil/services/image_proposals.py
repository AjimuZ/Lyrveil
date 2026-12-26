"""ImageProposalService: contextual image proposals, which stay off until the user switches them on and never draw
anything without an answer (docs/image-generation.md, Contextual mode).

`record` stores a validated decision of the model (lyrveil.services.image_proposal_decision) as a `pending` proposal;
only a decision that says `propose`, whose text passes the content guard and asks for no real person, and whose
conversation and message still exist, is stored. `accept` queues the `image_request` job together with the status
change, and `reject` closes the proposal; an answer to a proposal that is not pending, or that sat unanswered for
PROPOSAL_TTL_HOURS, changes nothing and raises ConflictError. When the model is asked, while a proposal waits, and what
a photo asked for in words does to it, is in lyrveil.services.image_proposal_rules.
"""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Connection, Engine, RowMapping

from lyrveil.consistency.content_guard import find_violation
from lyrveil.consistency.likeness import wants_a_real_person
from lyrveil.domain.errors import ConflictError, NotFoundError
from lyrveil.domain.identifiers import new_id, to_utc_text
from lyrveil.domain.image_proposals import OFFER_BY_BUTTON, ImageProposalResult
from lyrveil.domain.messages import SentMessage
from lyrveil.jobs.queue import QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.persistence import image_proposals as repository
from lyrveil.persistence import messages as message_repository
from lyrveil.services.image_proposal_rules import expiry_cutoff, open_to_proposals
from lyrveil.services.images import ImageService

_NO_PROPOSAL = "Proposta non trovata."
_DECIDED = "La proposta ha già una risposta."
_EXPIRED = "La proposta è scaduta."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _require_waiting(row: RowMapping) -> None:
    """Raises ConflictError, which tells an answer from an expiry, when the stored proposal no longer waits."""
    if row["status"] == repository.EXPIRED:
        raise ConflictError(_EXPIRED)
    if row["status"] != repository.PENDING:
        raise ConflictError(_DECIDED)


class ImageProposalService:
    """Stores and answers the contextual image proposals of `engine`. `images` queues the image of an accepted
    proposal and `clock` returns the aware current time; tests pass a fake. The caller publishes the events, once the
    change has committed."""

    def __init__(
        self,
        engine: Engine,
        images: ImageService,
        *,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._images = images
        self._clock = clock

    def record(
        self, connection: Connection, conversation_id: str, message_id: str, result: ImageProposalResult
    ) -> dict[str, Any] | None:
        """Stores `result` as a `pending` proposal after the message `message_id`, in the caller's write transaction,
        and returns its document; returns None and stores nothing when it may not be offered.

        Nothing is stored when contextual mode was switched off meanwhile, `result.propose` is false or its scene is
        blank, the content guard refuses the scene or the reason, the scene asks for the likeness of a real person, the
        conversation is not active or is a group, the message is not a live message of it, or a proposal already waits
        for an answer. The refusal never logs the text.
        """
        if not result.propose or not result.scene or open_to_proposals(connection, conversation_id) is None:
            return None
        blocked = any(find_violation(text) is not None for text in (result.scene, result.reason))
        if blocked or wants_a_real_person(result.scene):
            logger.info("image_proposal_blocked", conversation_id=conversation_id)
            return None
        message = message_repository.get_message(connection, message_id)
        if message is None or message.deleted_at is not None or message.conversation_id != conversation_id:
            return None
        if repository.pending(connection, conversation_id) is not None:
            return None
        proposal_id = new_id()
        repository.insert(
            connection,
            proposal_id=proposal_id,
            conversation_id=conversation_id,
            message_id=message_id,
            scene_json=result.model_dump_json(),
            reason=result.reason,
            now=to_utc_text(self._clock()),
        )
        row = repository.get(connection, proposal_id)
        assert row is not None
        return repository.document(row)

    def accept(self, proposal_id: str) -> SentMessage:
        """Answers yes: queues the proposal's image as an `image_request` job and marks the proposal `accepted`, in one
        transaction. Returns the image placeholder (as `message` and `reply`) and the job.

        Raises NotFoundError for an unknown proposal, and ConflictError when it was already answered or expired, when
        its conversation is archived or deleted, and when the queue is full; then the proposal stays as it was, except
        that one older than PROPOSAL_TTL_HOURS becomes `expired`.
        """
        moment = self._clock()
        now = to_utc_text(moment)
        cutoff = expiry_cutoff(moment)

        def work(connection: Connection) -> SentMessage | None:
            row = repository.get(connection, proposal_id)
            if row is None:
                raise NotFoundError(_NO_PROPOSAL)
            _require_waiting(row)
            if row["created_at"] < cutoff:
                # Recorded and committed, then refused below: raising here would roll the expiry back.
                repository.decide(connection, proposal_id, repository.EXPIRED, now)
                return None
            scene: str = json.loads(row["scene_json"])["scene"]
            sent = self._images.queue_proposed(
                connection, row["conversation_id"], scene, key=f"image_proposal:{proposal_id}", offer=OFFER_BY_BUTTON
            )
            repository.decide(connection, proposal_id, repository.ACCEPTED, now, sent.job.id)
            return sent

        try:
            sent = write(self._engine, work)
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None
        if sent is None:
            raise ConflictError(_EXPIRED)
        return sent

    def reject(self, proposal_id: str) -> dict[str, Any]:
        """Answers no: marks the pending proposal `rejected` and returns its document. Nothing is queued.

        Raises NotFoundError for an unknown proposal and ConflictError when it was already answered or expired; one
        older than PROPOSAL_TTL_HOURS becomes `expired` instead.
        """
        moment = self._clock()
        now = to_utc_text(moment)
        cutoff = expiry_cutoff(moment)

        def work(connection: Connection) -> dict[str, Any] | None:
            row = repository.get(connection, proposal_id)
            if row is None:
                raise NotFoundError(_NO_PROPOSAL)
            _require_waiting(row)
            if row["created_at"] < cutoff:
                repository.decide(connection, proposal_id, repository.EXPIRED, now)
                return None
            repository.decide(connection, proposal_id, repository.REJECTED, now)
            changed = repository.get(connection, proposal_id)
            assert changed is not None
            return repository.document(changed)

        document = write(self._engine, work)
        if document is None:
            raise ConflictError(_EXPIRED)
        return document

    def get(self, proposal_id: str) -> dict[str, Any]:
        """Returns the proposal's document. Raises NotFoundError for an unknown proposal."""
        row = read(self._engine, lambda connection: repository.get(connection, proposal_id))
        if row is None:
            raise NotFoundError(_NO_PROPOSAL)
        return repository.document(row)
