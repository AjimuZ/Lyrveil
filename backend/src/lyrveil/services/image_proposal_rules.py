"""When the model is asked whether the character would like to send a photo, while such a proposal waits for its answer,
and what a photo that the user asks for in words does to it (docs/image-generation.md, Contextual mode).

The trigger runs after a reply (lyrveil.services.chat_inference), which also tells the character about a waiting
proposal, the open chat shows it (lyrveil.services.conversations), and a written or dictated request can answer it
(lyrveil.services.images). They cannot use ImageProposalService, which queues images and so depends on the replies;
these functions need only the database.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import Connection, RowMapping

from lyrveil.domain.conversations import Conversation, ConversationStatus
from lyrveil.domain.identifiers import from_utc_text, to_utc_text
from lyrveil.domain.image_proposals import (
    DEFAULT_MIN_MESSAGES,
    PROPOSAL_COOLDOWN_MINUTES,
    PROPOSAL_NEAR_REPLIES,
    PROPOSAL_TTL_HOURS,
)
from lyrveil.images.offer_answer import takes_offer
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.logs import get_logger
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import image_proposals as repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence import settings as settings_repository

logger = get_logger(__name__)


def contextual_enabled(connection: Connection) -> bool:
    """Returns `images.contextual_enabled`, off until the user switches it on."""
    return settings_repository.get_flag(connection, settings_repository.IMAGES_CONTEXTUAL_ENABLED, False)


def open_to_proposals(connection: Connection, conversation_id: str) -> Conversation | None:
    """Returns the conversation when its character may offer a photo, or None: `images.contextual_enabled` is off, the
    conversation is not active, or it is a group, where a photo comes only when it is asked for (ADR 0090)."""
    if not contextual_enabled(connection):
        return None
    conversation = conversation_repository.get(connection, conversation_id)
    if conversation is None or conversation.status is not ConversationStatus.ACTIVE or conversation.is_group:
        return None
    return conversation


def expiry_cutoff(now: datetime) -> str:
    """Returns the stored time before which a proposal nobody answered has expired at `now`."""
    return to_utc_text(now - timedelta(hours=PROPOSAL_TTL_HOURS))


def queue_proposal_if_due(
    connection: Connection,
    queue: JobQueue,
    conversation_id: str,
    *,
    now: datetime,
    min_messages: int = DEFAULT_MIN_MESSAGES,
) -> Job | None:
    """Queues an `image_proposal` job for the conversation when it is time to ask, in the caller's write transaction,
    and returns it; None most of the times.

    It is time when the conversation is open to proposals (open_to_proposals); no proposal waits for an answer, after
    those older than PROPOSAL_TTL_HOURS have expired, and no `image_proposal` job is queued or running; the last
    question is at least PROPOSAL_COOLDOWN_MINUTES old, also when the model answered no; and `min_messages` messages
    came after it and after the last photo of the chat. A full queue queues nothing and raises nothing: the next reply
    tries again.
    """
    conversation = open_to_proposals(connection, conversation_id)
    if conversation is None:
        return None
    repository.expire_before(connection, expiry_cutoff(now), to_utc_text(now))
    waiting = repository.pending(connection, conversation_id) is not None
    if waiting or repository.job_active(connection, conversation_id):
        return None
    after = repository.last_photo_seq(connection, conversation_id)
    question = repository.last_question(connection, conversation_id)
    if question is not None:
        asked_at, seq = question
        if now - from_utc_text(asked_at) < timedelta(minutes=PROPOSAL_COOLDOWN_MINUTES):
            return None
        after = max(after, seq)
    if repository.messages_after(connection, conversation_id, after) < min_messages:
        return None
    last = message_repository.last_visible(connection, conversation_id)
    if last is None:
        return None
    try:
        return queue.enqueue(
            connection,
            JobKind.IMAGE_PROPOSAL,
            {"message_id": last.id},
            conversation_id=conversation_id,
            character_id=conversation.character_id,
            message_id=last.id,
            idempotency_key=f"image_proposal:{last.id}",
        )
    except QueueFullError:
        logger.info("image_proposal_not_queued", conversation_id=conversation_id, state="queue_full")
        return None


def waiting_proposal(connection: Connection, conversation: Conversation, now: datetime) -> RowMapping | None:
    """Returns the proposal of the conversation that the user can answer at `now`, with the `message_seq` it followed,
    or None: nothing waits, it is older than PROPOSAL_TTL_HOURS, the chat is not active or
    `images.contextual_enabled` is off. Only reads, so an expired proposal keeps its status until the next question or
    answer."""
    if conversation.status is not ConversationStatus.ACTIVE or not contextual_enabled(connection):
        return None
    row = repository.pending(connection, conversation.id)
    return None if row is None or row["created_at"] < expiry_cutoff(now) else row


def takes_waiting(connection: Connection, conversation: Conversation, waiting: RowMapping, content: str) -> bool:
    """Tells whether `content`, a message of the user in the conversation, asks to send the photo of `waiting`, its
    waiting_proposal (lyrveil.images.offer_answer). Words that do not name the photo take it only while at most
    PROPOSAL_NEAR_REPLIES messages of the character came after the one that it followed."""
    replies = repository.replies_after(connection, conversation.id, waiting["message_seq"])
    return takes_offer(
        content,
        conversation.effective_language,
        scene=json.loads(waiting["scene_json"])["scene"],
        name=conversation.members[0].first_name,
        near=replies <= PROPOSAL_NEAR_REPLIES,
    )


@dataclass(frozen=True)
class AskedPhoto:
    """The photo that the user asks for in words. `scene` is what is drawn: the words themselves, or what the waiting
    proposal shows when they take it. `proposal_id` is the proposal that waited, which this photo answers (`takes_it`)
    or replaces, or None."""

    scene: str
    proposal_id: str | None = None
    takes_it: bool = False


def asked_photo(connection: Connection, conversation: Conversation, content: str, now: datetime) -> AskedPhoto:
    """Returns the photo that `content`, a request of the user in the conversation, asks for at `now`: the one that
    waits for an answer when the words take it (takes_waiting), else the one that they describe. Only reads: the
    caller queues the photo, then calls close_asked in the same transaction."""
    waiting = waiting_proposal(connection, conversation, now)
    if waiting is None:
        return AskedPhoto(content)
    if takes_waiting(connection, conversation, waiting, content):
        return AskedPhoto(json.loads(waiting["scene_json"])["scene"], waiting["id"], takes_it=True)
    return AskedPhoto(content, waiting["id"])


def close_asked(connection: Connection, asked: AskedPhoto, job_id: str, now: str) -> None:
    """Closes the proposal that waited when the photo of the job `job_id` was asked for: `accepted` by the words that
    took it, `expired` by a request of another photo. Does nothing when none waited."""
    if asked.proposal_id is None:
        return
    if asked.takes_it:
        repository.decide(connection, asked.proposal_id, repository.ACCEPTED, now, job_id)
    else:
        repository.decide(connection, asked.proposal_id, repository.EXPIRED, now)
