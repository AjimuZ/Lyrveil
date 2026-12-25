"""How the wait of a voice note ends (ADR 0094): its transcript is there, the transcription failed, the user stopped it
or deleted the note, or a restart lost its job; and what then becomes of the reply that waits for it.

Every function but `recover_notes` works in the caller's write transaction and never commits. Those that return events
leave the caller to publish them after the commit.
"""

from datetime import datetime

from sqlalchemy import Connection, Engine

from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import (
    PENDING,
    Message,
    MessageStatus,
    VariantStatus,
    content_hash,
    message_document,
)
from lyrveil.domain.voice import VoiceStatus
from lyrveil.jobs.queue import JOB_CANCELLED, JOB_INTERRUPTED, Job, JobQueue
from lyrveil.jobs.scheduler import write
from lyrveil.logs import get_logger
from lyrveil.persistence import messages as repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.voice import StoredClip
from lyrveil.ports.events import MESSAGE_DELETED, MESSAGE_UPDATED, Announcement

logger = get_logger(__name__)


def waiting_for(connection: Connection, job: Job) -> StoredClip | None:
    """Returns the recording that waits for the transcript of `job`, or None when it does not any more: the note was
    deleted, has its text, or was given to a later job."""
    clip = None if job.message_id is None else voice_repository.recording_of(connection, job.message_id)
    if clip is None or clip.status is not VoiceStatus.QUEUED or clip.job_id != job.id:
        return None
    return clip


def write_transcript(
    connection: Connection, clip: StoredClip, content: str, now: str, *, truncated: bool = False
) -> Message:
    """Gives the note its text, which makes it a message like the others, and returns it."""
    repository.update_variant(
        connection,
        clip.variant_id,
        content=content,
        content_hash=content_hash(content),
        status=VariantStatus.COMPLETE.value,
    )
    repository.update_message(connection, clip.message_id, content=content, status=MessageStatus.COMPLETE.value)
    voice_repository.set_state(connection, clip.id, VoiceStatus.READY, now, truncated=truncated)
    return _message(connection, clip.message_id)


def fail_note(connection: Connection, queue: JobQueue, clip: StoredClip, code: str, now: str) -> list[Announcement]:
    """Marks the note `failed` with `code`, without a text, and keeps its sound, so the user can listen to it, have it
    transcribed again or write it. Its reply goes when it has nothing else to answer (drop_reply)."""
    repository.update_variant(connection, clip.variant_id, status=VariantStatus.FAILED.value)
    repository.update_message(connection, clip.message_id, status=MessageStatus.FAILED.value)
    voice_repository.set_state(connection, clip.id, VoiceStatus.FAILED, now, error_code=code)
    note = _message(connection, clip.message_id)
    updated: Announcement = (MESSAGE_UPDATED, {"message": message_document(note)})
    return [updated, *drop_reply(connection, queue, note, now)]


def note_cancelled(connection: Connection, queue: JobQueue, job: Job, now: datetime) -> list[Announcement]:
    """Ends the note of a `voice_transcription` job that the user stopped, as a failure with JOB_CANCELLED."""
    clip = waiting_for(connection, job)
    return [] if clip is None else fail_note(connection, queue, clip, JOB_CANCELLED, to_utc_text(now))


def waiting_reply(connection: Connection, note: Message) -> Message | None:
    """Returns the reply that is still to answer `note`, or None when it was written, stopped or removed: the first
    message of the character after the note, while its first version is being produced."""
    reply = repository.next_character_message(connection, note.conversation_id, note.seq)
    if (
        reply is None
        or reply.deleted_at is not None
        or reply.kind != "text"
        or reply.status not in PENDING
        or reply.variant_count != 1
    ):
        return None
    return reply


def drop_reply(connection: Connection, queue: JobQueue, note: Message, now: str) -> list[Announcement]:
    """Removes the reply that waits for `note`, with its job, unless it has another message to answer: it would answer
    an older message a second time. One whose run has begun stays, because it began for another message."""
    reply = waiting_reply(connection, note)
    if (
        reply is None
        or reply.status is not MessageStatus.QUEUED
        or repository.answers_others(connection, note.conversation_id, reply.seq, note.id)
    ):
        return []
    if reply.job_id is not None and queue.cancel_queued(connection, reply.job_id) is None:
        return []
    repository.update_message(connection, reply.id, deleted_at=now)
    return [(MESSAGE_DELETED, {"message_id": reply.id})]


def forget_note(connection: Connection, queue: JobQueue, note: Message, now: str) -> list[Announcement]:
    """Ends what still works for `note`, which the user deletes: its transcription is cancelled, or stopped by its
    worker when it runs, and its reply goes as in drop_reply. The caller marks the message and its sound deleted, in the
    same transaction and before this call."""
    if note.status in PENDING:
        repository.update_message(connection, note.id, status=MessageStatus.FAILED.value)
        if note.active_variant_id is not None:
            repository.update_variant(connection, note.active_variant_id, status=VariantStatus.FAILED.value)
    if note.job_id is not None and queue.cancel_queued(connection, note.job_id) is None:
        queue.request_cancel(connection, note.job_id)
    return drop_reply(connection, queue, note, now)


def recover_notes(engine: Engine, queue: JobQueue) -> int:
    """Startup step 5 of docs/backend.md, the notes: a note that waits for a transcript no job will write is marked
    `failed` with JOB_INTERRUPTED, so the user can repeat it, and its reply does not wait for ever. Returns how many
    there were. Must run after recover_interrupted_jobs, which queues again the transcriptions a restart cut, and
    before any worker. Runs in one transaction."""

    def work(connection: Connection) -> int:
        now = to_utc_text(queue.now())
        lost = [
            clip
            for clip in voice_repository.waiting_recordings(connection)
            if _message(connection, clip.message_id).job_id is None
        ]
        for clip in lost:
            fail_note(connection, queue, clip, JOB_INTERRUPTED, now)
        return len(lost)

    count = write(engine, work)
    if count:
        logger.info("voice_notes_recovered", message_count=count)
    return count


def _message(connection: Connection, message_id: str) -> Message:
    message = repository.get_message(connection, message_id)
    assert message is not None, "a clip's message cannot be removed while the clip exists"
    return message
