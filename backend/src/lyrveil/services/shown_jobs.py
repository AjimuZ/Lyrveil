"""What the chat shows of a job: its reference (`job_ref`) and, when it is cancelled, the end of its placeholder
(`remove_placeholder`). The user's cancellation, the messages and the handlers of replies and images share them. They
have a module of their own, which imports none of those, because two modules cannot import each other.
"""

from datetime import datetime

from sqlalchemy import Connection

from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import JobRef, MessageStatus, VariantStatus, message_document
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue
from lyrveil.persistence import messages as repository
from lyrveil.ports.events import MESSAGE_DELETED, MESSAGE_UPDATED, Announcement
from lyrveil.services.invalidation import InvalidationService

# The kinds whose job fills a message: a new one, or a new variant of one.
_MESSAGE_KINDS = frozenset({JobKind.CHAT_REPLY, JobKind.CHAT_REGENERATE, JobKind.IMAGE_REQUEST})


def job_ref(connection: Connection, job_id: str) -> JobRef | None:
    """Returns the job as the chat shows it, or None when no row has that id."""
    job = JobQueue().get(connection, job_id)
    if job is None:
        return None
    position = repository.queue_position(connection, job_id)
    return JobRef(id=job.id, kind=job.kind.value, status=job.status.value, queue_position=position)


def remove_placeholder(
    connection: Connection, job: Job, now: datetime, invalidation: InvalidationService | None = None
) -> list[Announcement]:
    """Removes the placeholder that the cancelled `job` showed, in the caller's write transaction, and returns the
    events that announce it, to publish after the commit.

    Acts only while the job's message is still `queued`, so a reply that the cancellation interrupted, one that is
    already finished and a deleted message are left as they are. The reply of a `chat_reply` and the image of an
    `image_request` are soft-deleted (`message.deleted`): an empty placeholder supports no memory or summary, so nothing
    is invalidated. The new variant of a regeneration, a `chat_regenerate` or an `image_request` for a message that
    already showed an image, is marked `failed`, and the message shows again the newest variant before it that did not
    fail, or the newest of all when each did (`message.updated`). A text goes through `invalidation` for that change
    when given; an image does not, because its regeneration invalidated nothing. Never commits.
    """
    if job.message_id is None:
        return []
    message = repository.get_message(connection, job.message_id)
    if message is None or message.deleted_at is not None or message.status is not MessageStatus.QUEUED:
        return []
    if job.kind not in _MESSAGE_KINDS:
        return []
    cancelled_variant = job.payload.get("variant_id")
    earlier = [
        variant for variant in repository.list_variants(connection, message.id) if variant.id != cancelled_variant
    ]
    if job.kind is JobKind.CHAT_REPLY or (job.kind is JobKind.IMAGE_REQUEST and not earlier):
        repository.update_message(connection, message.id, deleted_at=to_utc_text(now))
        return [(MESSAGE_DELETED, {"message_id": message.id})]
    if isinstance(cancelled_variant, str):
        repository.update_variant(connection, cancelled_variant, status=VariantStatus.FAILED.value)
    if not earlier:
        repository.update_message(connection, message.id, status=MessageStatus.FAILED.value)
    else:
        # Skipping the failed ones matters when the user stops two regenerations in a row: the first left an empty one.
        finished = [variant for variant in earlier if variant.status is not VariantStatus.FAILED]
        shown = (finished or earlier)[-1]
        repository.update_message(
            connection,
            message.id,
            content=shown.content,
            active_variant_id=shown.id,
            status=MessageStatus(shown.status.value).value,
        )
    restored = repository.get_message(connection, message.id)
    assert restored is not None
    if invalidation is not None and job.kind is JobKind.CHAT_REGENERATE:
        invalidation.message_changed(connection, restored, now)
    return [(MESSAGE_UPDATED, {"message": message_document(restored)})]
