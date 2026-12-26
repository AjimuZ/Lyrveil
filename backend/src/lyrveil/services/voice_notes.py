"""How the wait of a voice note ends (ADR 0094): its transcript is there, the transcription failed, the user stopped it
or deleted the note, or a restart lost its job; and what then becomes of the replies that wait for it, one in a private
chat and one for each member in a group (ADR 0090).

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
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence import voice as voice_repository
from lyrveil.persistence.voice import StoredClip
from lyrveil.ports.events import MESSAGE_DELETED, MESSAGE_UPDATED, Announcement
from lyrveil.services.rounds import called_for_nothing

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
    transcribed again or write it. A reply that nothing else asks for goes (drop_replies)."""
    repository.update_variant(connection, clip.variant_id, status=VariantStatus.FAILED.value)
    repository.update_message(connection, clip.message_id, status=MessageStatus.FAILED.value)
    voice_repository.set_state(connection, clip.id, VoiceStatus.FAILED, now, error_code=code)
    note = _message(connection, clip.message_id)
    updated: Announcement = (MESSAGE_UPDATED, {"message": message_document(note)})
    return [updated, *drop_replies(connection, queue, note, now)]


def note_cancelled(connection: Connection, queue: JobQueue, job: Job, now: datetime) -> list[Announcement]:
    """Ends the note of a `voice_transcription` job that the user stopped, as a failure with JOB_CANCELLED."""
    clip = waiting_for(connection, job)
    return [] if clip is None else fail_note(connection, queue, clip, JOB_CANCELLED, to_utc_text(now))


def waiting_replies(connection: Connection, note: Message) -> list[Message]:
    """Returns the replies that are still to answer `note`, in the order of the chat: for each member, the first text
    after the note while its first version is being produced. One that was written, stopped or removed is not there."""
    return [
        reply
        for reply in repository.pending_replies(connection, note.conversation_id, note.seq)
        if reply.variant_count == 1 and repository.answers_from(connection, reply) < note.seq
    ]


def drop_replies(
    connection: Connection, queue: JobQueue, note: Message, now: str, *, answered: bool = False
) -> list[Announcement]:
    """Removes, with its job, each reply that waits for `note` and that no message asks for any more
    (called_for_nothing): it would answer an older message a second time, or one that is for another member. That
    happens when the note fails or is deleted, when its transcript calls other members of the group or, where two answer
    at a time, nobody by name, and with `answered` when a photo answers it. A reply whose run has begun stays, because
    it began for another message."""
    conversation = conversation_repository.get(connection, note.conversation_id)
    assert conversation is not None, "a note's conversation cannot be removed while the note exists"
    besides = note.id if answered else None
    events: list[Announcement] = []
    for reply in called_for_nothing(connection, conversation, waiting_replies(connection, note), besides=besides):
        if reply.status is not MessageStatus.QUEUED:
            continue
        if reply.job_id is not None and queue.cancel_queued(connection, reply.job_id) is None:
            continue
        repository.update_message(connection, reply.id, deleted_at=now)
        events.append((MESSAGE_DELETED, {"message_id": reply.id}))
    return events


def forget_note(connection: Connection, queue: JobQueue, note: Message, now: str) -> list[Announcement]:
    """Ends what still works for `note`, which the user deletes: its transcription is cancelled, or stopped by its
    worker when it runs, and its replies go as in drop_replies. The caller marks the message and its sound deleted, in
    the same transaction and before this call."""
    if note.status in PENDING:
        repository.update_message(connection, note.id, status=MessageStatus.FAILED.value)
        if note.active_variant_id is not None:
            repository.update_variant(connection, note.active_variant_id, status=VariantStatus.FAILED.value)
    if note.job_id is not None and queue.cancel_queued(connection, note.job_id) is None:
        queue.request_cancel(connection, note.job_id)
    return drop_replies(connection, queue, note, now)


def recover_notes(engine: Engine, queue: JobQueue) -> int:
    """Startup step 5 of docs/backend.md, the notes: a note that waits for a transcript no job will write is marked
    `failed` with JOB_INTERRUPTED, so the user can repeat it, and no reply waits for it for ever. Returns how many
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
