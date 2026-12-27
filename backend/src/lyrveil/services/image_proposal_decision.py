"""ImageProposalDecisionService: the handler of `image_proposal`, which asks the model whether the character would like
to send a photo of what the chat is about, and offers it when it does (docs/image-generation.md, Contextual mode; ADR
0117).

The decision rests on the newest messages, the character's state in the chat and its last photo. It is stored as a
waiting proposal (ImageProposalService.record) only while those messages are still the newest of the chat: a proposal
about words that were changed, deleted or left behind would come out of nowhere. For the same reason the model is not
asked about a talk that ended while the question waited. Nothing is drawn here: the image is queued by the user's yes.
No scene, reason, message or prompt is ever logged.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, tzinfo
from typing import Any

from anyio import to_thread
from pydantic import ValidationError
from sqlalchemy import Connection, Engine

from lyrveil.catalog import TemplateSource, current_template
from lyrveil.consistency.content_guard import find_violation
from lyrveil.context.builder import ContextRequest
from lyrveil.domain.identifiers import from_utc_text
from lyrveil.domain.image_proposals import PROPOSAL_COOLDOWN_MINUTES, ImageProposalResult
from lyrveil.domain.messages import Author, Message
from lyrveil.jobs.handlers import INTERNAL, JobDone, JobFailedError, JobOutcome, RunContext
from lyrveil.jobs.queue import Job
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.persistence import image_proposals as repository
from lyrveil.persistence import messages as message_repository
from lyrveil.ports.events import IMAGE_PROPOSED, EventPublisher
from lyrveil.ports.text_runtime import TextRuntime
from lyrveil.prompts import image_proposal as prompts
from lyrveil.prompts.extraction import PromptMessage
from lyrveil.prompts.gbnf import schema_to_gbnf
from lyrveil.prompts.structured import (
    STRUCTURED_OUTPUT_INVALID,
    OutputRejectedError,
    StructuredOutputInvalidError,
    generate_structured,
)
from lyrveil.services.chat_inference import load_context_request
from lyrveil.services.image_proposal_rules import open_to_proposals
from lyrveil.services.image_proposals import ImageProposalService

# Generated once from the schema, so the grammar always follows the model.
DECISION_GRAMMAR = schema_to_gbnf(ImageProposalResult)
# The decision shows this many newest messages.
DECISION_MESSAGES = 8
# Every message of the chat comes before the proposal: no message is "current".
_BEFORE_ALL = 2**62

# How a run ended, the `status` of the job's result.
PROPOSED = "proposed"
DECLINED = "declined"
REFUSED = "refused"
MOVED_ON = "moved_on"

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class _Moment:
    """What the chat shows when the model is asked: the `seq` of its last photo, the id of its newest message in any
    state, also one without words such as a voice note that waits for its transcript, and its newest readable messages,
    oldest first."""

    photo_seq: int
    last_id: str | None
    messages: tuple[Message, ...]

    @property
    def shown(self) -> tuple[int, str | None, tuple[tuple[str, str], ...]]:
        """What must still be the same when the decision is stored: the photo, the newest message, and the readable
        messages with their words."""
        return self.photo_seq, self.last_id, tuple((message.id, message.content) for message in self.messages)

    def is_over(self, now: datetime) -> bool:
        """Tells whether the messages are no longer what the two are speaking of at `now`: there are none, a message
        without words came after them, or the newest is more than PROPOSAL_COOLDOWN_MINUTES old, as when the question
        waited in the queue while the application was closed."""
        if not self.messages or self.messages[-1].id != self.last_id:
            return True
        written = from_utc_text(self.messages[-1].created_at)
        return now - written > timedelta(minutes=PROPOSAL_COOLDOWN_MINUTES)


@dataclass(frozen=True)
class _Ready:
    """A chat that the model can be asked about: the moment, and what the prompt is built from."""

    moment: _Moment
    chat: ContextRequest


def _moment_of(connection: Connection, conversation_id: str) -> _Moment:
    newest = message_repository.prompt_messages(connection, conversation_id, _BEFORE_ALL, DECISION_MESSAGES)
    last = message_repository.last_visible(connection, conversation_id)
    return _Moment(
        repository.last_photo_seq(connection, conversation_id),
        None if last is None else last.id,
        tuple(message for message in newest if message.author is not Author.SYSTEM),
    )


def validate_decision(raw: dict[str, Any]) -> ImageProposalResult:
    """Returns the parsed output as an ImageProposalResult. Raises OutputRejectedError with an Italian detail that
    names the field and never the value when it does not match the schema."""
    try:
        return ImageProposalResult.model_validate(raw)
    except ValidationError as error:
        first = error.errors()[0]
        path = ".".join(str(part) for part in first["loc"])
        if not path:
            raise OutputRejectedError("La risposta non è una decisione valida.") from None
        if first["type"] == "missing":
            raise OutputRejectedError(f"Manca il campo «{path}».") from None
        raise OutputRejectedError(f"Il campo «{path}» non è valido.") from None


def clean_scene(scene: str) -> str:
    """Returns the scene on one line and without a final period, since it is shown and prompted inside a sentence."""
    return " ".join(scene.split()).rstrip(" .")


class ImageProposalDecisionService:
    """Runs one decision per call, as the JobHandler of `image_proposal` (lyrveil.jobs.handlers).

    `runtime` must be used only under the run's lease, which the scheduler holds. `proposals` stores the decision and
    `events` receives `image.proposed` after the commit. `template` is the prompt family of the loaded text model,
    `clock` returns the aware current time and `zone` is `LYRVEIL_TZ`, for the age of the last photo; tests pass a fake
    clock.
    """

    def __init__(
        self,
        engine: Engine,
        runtime: TextRuntime,
        proposals: ImageProposalService,
        events: EventPublisher,
        *,
        template: TemplateSource = "mistral_v3_tekken",
        clock: Callable[[], datetime] = _utc_now,
        zone: tzinfo = UTC,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._proposals = proposals
        self._events = events
        self._template_source = template
        self._clock = clock
        self._zone = zone

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Asks about the job's conversation and returns JobDone with a `status`.

        `status` is `proposed` (with `proposal_id`), `declined` (the model has nothing to show), `moved_on` (a photo
        followed the message that led to the question, the talk is over, or the messages the model read are no longer
        the newest of the chat, with the same words) or `refused` (the scene may not be offered, or the chat takes no
        proposal now: open_to_proposals, or one that already waits). Raises JobFailedError STRUCTURED_OUTPUT_INVALID,
        not retried, when the decision and its repair are both refused, INTERNAL for a job without a conversation, and
        lets a TextRuntimeError through. Nothing is stored in those cases, and the next question comes with the usual
        pause.
        """
        if job.conversation_id is None:
            raise JobFailedError(INTERNAL, None, retryable=False)
        status, proposal = await self._run(job, job.conversation_id, context.genkey)
        logger.info("image_proposal_decided", job_id=job.id, conversation_id=job.conversation_id, state=status)
        if proposal is None:
            return JobDone({"status": status})
        self._events.publish(IMAGE_PROPOSED, {"proposal": proposal})
        return JobDone({"status": status, "proposal_id": proposal["id"]})

    async def _run(self, job: Job, conversation_id: str, genkey: str) -> tuple[str, dict[str, Any] | None]:
        prepared = await to_thread.run_sync(self._prepare, conversation_id, job.message_id)
        if isinstance(prepared, str):
            return prepared, None
        decision = await self._decide(job, prepared, genkey)
        if decision.propose and find_violation(decision.scene) is not None:
            # Read before the lines are joined: an age alone on its line would no longer read as one.
            logger.info("image_proposal_blocked", conversation_id=conversation_id)
            return REFUSED, None
        decision = decision.model_copy(update={"scene": clean_scene(decision.scene)})
        if not decision.propose or not decision.scene:
            return DECLINED, None
        return await to_thread.run_sync(self._store, conversation_id, prepared.moment, decision)

    def _prepare(self, conversation_id: str, asked_after: str | None) -> _Ready | str:
        """Reads what the prompt shows, or returns the status of a run that has nothing to ask. `asked_after` is the
        message that led to the question. Blocks."""

        def work(connection: Connection) -> _Ready | str:
            if open_to_proposals(connection, conversation_id) is None:
                return REFUSED
            if repository.pending(connection, conversation_id) is not None:
                return REFUSED
            now = self._clock()
            moment = _moment_of(connection, conversation_id)
            asked = None if asked_after is None else message_repository.get_message(connection, asked_after)
            if moment.is_over(now) or (asked is not None and moment.photo_seq > asked.seq):
                return MOVED_ON
            chat = load_context_request(
                connection, conversation_id, _BEFORE_ALL, now=now, instruction="", zone=self._zone
            )
            assert chat is not None, "a request with an instruction always loads"
            return _Ready(moment, chat)

        return read(self._engine, work)

    async def _decide(self, job: Job, prepared: _Ready, genkey: str) -> ImageProposalResult:
        """Asks the model. Raises JobFailedError STRUCTURED_OUTPUT_INVALID when the decision and its one repair are
        refused."""
        chat = prepared.chat
        names = {Author.USER: chat.persona.name, Author.CHARACTER: chat.card.identity.first_name}
        data = prompts.ProposalPrompt(
            user_name=chat.persona.name,
            character_name=chat.card.identity.first_name,
            language=chat.language,
            state=chat.state.lines,
            photo=chat.photo,
            recent=[
                PromptMessage(message.seq, names.get(message.author, message.author.value), message.content)
                for message in prepared.moment.messages
            ],
        )
        template = current_template(self._template_source)
        try:
            result = await generate_structured(
                self._runtime,
                prompt=lambda repair: prompts.render_prompt(template, data, repair),
                grammar=DECISION_GRAMMAR,
                validate=validate_decision,
                genkey=genkey,
                max_length=prompts.MAX_LENGTH,
                temperature=prompts.TEMPERATURE,
            )
        except StructuredOutputInvalidError as invalid:
            logger.info("image_proposal_decision_failed", job_id=job.id, error_code=STRUCTURED_OUTPUT_INVALID)
            raise JobFailedError(STRUCTURED_OUTPUT_INVALID, invalid.detail, retryable=False) from None
        return result.value

    def _store(
        self, conversation_id: str, moment: _Moment, decision: ImageProposalResult
    ) -> tuple[str, dict[str, Any] | None]:
        """Stores the proposal after the newest message the model read, unless the chat shows something else by now,
        and returns the status of the run and the proposal's document. Blocks."""

        def work(connection: Connection) -> tuple[str, dict[str, Any] | None]:
            if _moment_of(connection, conversation_id).shown != moment.shown:
                return MOVED_ON, None
            proposal = self._proposals.record(connection, conversation_id, moment.messages[-1].id, decision)
            return (REFUSED if proposal is None else PROPOSED), proposal

        return write(self._engine, work)
