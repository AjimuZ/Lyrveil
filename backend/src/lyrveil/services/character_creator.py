"""CharacterCreatorService: assisted creation, the `character_draft` job from a description to a card to review.

docs/character-system.md (Assisted creation). `start_draft` queues the job; the service is also the job's handler,
which the scheduler runs under an llm lease. The handler generates CharacterDraft under the grammar of its schema,
validates it as a card, repairs it once (lyrveil.prompts.structured), translates its look into English tags under the
same lease (ADR 0110) and stores the card in the job's `result_json`. It never writes a character: a draft becomes one
only when the user saves it through `POST /characters` or `PUT /characters/{id}`. A draft can also change a card, that
of a stored character or one not saved yet, and then keeps what the card locks (`keep_locked`). It can start from the
text of a card of another application instead (ADR 0119), with a prompt and an answer of its own
(lyrveil.services.ai_card_draft). `start_tags` queues the second half alone, for a card whose look still waits for tags.
The result carries the tag record of the look, which `drafted_look` reads back when the card is saved, as it does that
of a portrait (ADR 0109).
The content guard (ADR 0018) checks the description before the job is queued, and the draft's text as part of its
validation. No description, prompt or generated text is ever logged.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from anyio import to_thread
from sqlalchemy import Connection, Engine

from lyrveil.catalog import TemplateSource, TextTemplate, current_template
from lyrveil.consistency import likeness
from lyrveil.consistency.content_guard import check_draft_description
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.card_draft import CharacterDraft, DraftLanguage, card_as_draft, proposed_fields
from lyrveil.domain.card_tags import (
    EXTRA,
    DraftedLook,
    TagRecord,
    copy_tags,
    fields_to_translate,
    record_after_save,
    record_after_translation,
    record_of_edited_draft,
    record_of_present_tags,
    with_drafted_tags,
    without_tags,
)
from lyrveil.domain.errors import ConflictError, ContentPolicyBlockedError, NotFoundError, ValidationFailedError
from lyrveil.domain.messages import JobRef
from lyrveil.jobs.handlers import INTERNAL, JobDone, JobFailedError, JobOutcome, RunContext
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.ports.text_runtime import TextRuntime
from lyrveil.prompts import ai_card_draft, character_draft
from lyrveil.prompts.gbnf import schema_to_gbnf
from lyrveil.prompts.structured import (
    STRUCTURED_OUTPUT_INVALID,
    Repair,
    StructuredOutputInvalidError,
    StructuredResult,
    generate_structured,
)
from lyrveil.services.ai_card import check_card_text
from lyrveil.services.ai_card_draft import AI_CARD_GRAMMAR, check_ai_card_draft, fitting
from lyrveil.services.card_rules import validate_card
from lyrveil.services.draft_rules import DraftBlockedError, check_draft
from lyrveil.services.portraits import portrait_look
from lyrveil.services.visual_profile_translation import translate_visual_profile

MAX_DESCRIPTION_CHARS = 2000
# The job error code of a draft whose output and repair the content guard refused (docs/api.md, Errors).
CONTENT_POLICY_BLOCKED = ContentPolicyBlockedError.code
_BLANK = "Scrivi una descrizione del personaggio."
_TOO_LONG = f"La descrizione può avere al massimo {MAX_DESCRIPTION_CHARS} caratteri."
_NOTHING_TO_TAG = "Nessun testo dell'aspetto aspetta i tag inglesi."
_TWO_CARDS = "Indica un personaggio salvato oppure una scheda, non entrambi."
_ONLY_A_NEW_ONE = "Una character card crea un personaggio nuovo: non si può usare per cambiarne uno."
_NO_CHARACTER = "Il personaggio non esiste."
_QUEUE_FULL = "Troppe richieste in coda: riprova tra poco."
_CHARACTER_GONE = "Il personaggio non esiste più."

logger = get_logger(__name__)

# Generated once from the schema, so the grammar always follows the model.
DRAFT_GRAMMAR = schema_to_gbnf(CharacterDraft)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class _TaggedCard:
    """A card after the translation of its look, with its tag record and the code of a refused translation."""

    card: CharacterCard
    record: TagRecord
    error: str | None


class CharacterCreatorService:
    """Queues drafts on `engine` and, with a `runtime`, runs them as the JobHandler of `character_draft`.

    `runtime` must be used only under the run's lease, which the scheduler holds. `template` is the prompt family of
    the loaded text model. `clock` returns the aware current time; tests pass a fake one.
    """

    def __init__(
        self,
        engine: Engine,
        runtime: TextRuntime | None = None,
        *,
        template: TemplateSource = "mistral_v3_tekken",
        queue: JobQueue | None = None,
        clock: Callable[[], datetime] = _utc_now,
    ) -> None:
        self._engine = engine
        self._runtime = runtime
        self._template_source = template
        self._queue = queue or JobQueue(clock=clock)

    @property
    def _template(self) -> TextTemplate:
        """The prompt format of this job: read again each time, so it follows the loaded text profile."""
        return current_template(self._template_source)

    def start_draft(
        self,
        description: str,
        character_id: str | None = None,
        raw_card: Mapping[str, Any] | None = None,
        draft_job_id: str | None = None,
        *,
        ai_card_text: str | None = None,
        language: DraftLanguage = "it",
    ) -> JobRef:
        """Queues a `character_draft` job for `description` and returns it. Nothing else is written.

        With `character_id` the draft changes the stored card of that character, and with `raw_card` that unsaved card;
        it keeps what the card locks. `draft_job_id` is the draft or the portrait that `raw_card` was edited from: a
        text the user rewrote since gets new tags in the same job. With `ai_card_text`, the text of a card of another
        application, the draft is a new character written in `language`, and the description, which can be blank then,
        says what the user wants different.

        Raises ValidationFailedError for a blank description, one over MAX_DESCRIPTION_CHARS and a character given
        with a card, ContentPolicyBlockedError when the description describes a minor, and its RealPersonRefusedError
        when it asks for the likeness of a real person (both checked before anything is queued, so the model never
        reads it), all three for a card that validate_card refuses and for a text that check_card_text refuses,
        ValidationFailedError for that text beside a character or a card, NotFoundError for an unknown character, and
        ConflictError when the queue is full.
        """
        text_value = description.strip()
        if not text_value and ai_card_text is None:
            raise ValidationFailedError(_BLANK)
        if len(text_value) > MAX_DESCRIPTION_CHARS:
            raise ValidationFailedError(_TOO_LONG)
        check_draft_description(text_value)
        if ai_card_text is not None:
            if character_id is not None or raw_card is not None:
                raise ValidationFailedError(_ONLY_A_NEW_ONE)
            read_text = check_card_text(ai_card_text, text_value)
            return self._enqueue({"description": text_value, "ai_card": read_text, "language": language}, None)
        likeness.check_description(text_value)
        if raw_card is None:
            return self._enqueue({"description": text_value}, character_id)
        if character_id is not None:
            raise ValidationFailedError(_TWO_CARDS)
        card, record = self._edited(raw_card, draft_job_id)
        payload = {"description": text_value, "card": card.model_dump(mode="json")}
        return self._enqueue(payload if record is None else {**payload, "tag_record": dict(record)}, None)

    def start_tags(self, raw_card: Mapping[str, Any], draft_job_id: str | None = None) -> JobRef:
        """Queues a `character_draft` job that only writes the English tags of `raw_card`, an unsaved card, and returns
        it. Nothing else is written.

        `draft_job_id` is the draft or the portrait that the card was edited from: the look fields that waited then, or
        whose text the user rewrote since, get tags. Without it, or when that job is gone, the fields that hold a text
        and no tag do. Raises ValidationFailedError and ContentPolicyBlockedError for a card that validate_card refuses,
        ValidationFailedError when no field waits for tags, and ConflictError when the queue is full.
        """
        card, record = self._edited(raw_card, draft_job_id)
        if record is None:
            record = record_of_present_tags(card.visual)
        if not fields_to_translate(card.visual, record):
            raise ValidationFailedError(_NOTHING_TO_TAG)
        return self._enqueue({"card": card.model_dump(mode="json"), "tag_record": dict(record)}, None)

    def _edited(self, raw_card: Mapping[str, Any], draft_job_id: str | None) -> tuple[CharacterCard, TagRecord | None]:
        """Returns the card of `raw_card`, which the user edited from the draft or the portrait `draft_job_id`, with the
        tags the portrait wrote, and its tag record; None without that job. Raises as validate_card does."""
        card, drafted = validate_card(raw_card), self.drafted_look(draft_job_id)
        if drafted is None:
            return card, None
        look = with_drafted_tags(drafted, card.visual)
        return card.model_copy(update={"visual": look}), record_of_edited_draft(drafted, look)

    def drafted_look(self, job_id: str | None) -> DraftedLook | None:
        """Returns the look that the completed draft job `job_id` proposed, or that the portrait `job_id` draws, or None
        when `job_id` is None or names no such job: a card is saved also when its draft is gone."""
        if job_id is None:
            return None
        job = read(self._engine, lambda connection: self._queue.get(connection, job_id))
        if job is not None and job.kind is JobKind.IMAGE_REQUEST:
            return portrait_look(job)
        if job is None or job.kind is not JobKind.CHARACTER_DRAFT or job.result is None:
            return None
        record = job.result.get("tag_record")
        if record is None:  # A draft from before the records.
            return None
        return DraftedLook(CharacterCard.model_validate(job.result["card"]).visual, record)

    def _enqueue(self, payload: Mapping[str, Any], character_id: str | None) -> JobRef:
        def work(connection: Connection) -> JobRef:
            if character_id is not None and character_repository.get(connection, character_id) is None:
                raise NotFoundError(_NO_CHARACTER)
            job = self._queue.enqueue(connection, JobKind.CHARACTER_DRAFT, payload, character_id=character_id)
            return JobRef(
                id=job.id,
                kind=job.kind.value,
                status=job.status.value,
                queue_position=message_repository.queue_position(connection, job.id),
            )

        try:
            return write(self._engine, work)
        except QueueFullError:
            raise ConflictError(_QUEUE_FULL) from None

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Generates the draft of `job` and returns JobDone with `card`, the whole card to review with the English tags
        of its look, `proposed_fields`, the dotted paths the draft filled in or, over a card, changed, `character_id`,
        `attempts`, the generations of the draft without those of its tags, `tags_error` and `tag_record`, the record of
        the card's look (lyrveil.domain.card_tags).

        `tags_error` is None, or STRUCTURED_OUTPUT_INVALID when the translation of the look and its repair were both
        refused: the draft stands, and the look fields that wait have no tags. A job of `start_tags` runs the
        translation alone, over its own card, and answers the same shape with `attempts` 0. A draft from a card of
        another application also answers `opening`, how a chat can begin (DraftOpening) or None, and `card_shortened`,
        whether the model read only the beginning of that card.

        The description passes the content guard again before any generation, since a queued job may predate a list
        entry; a refusal raises JobFailedError CONTENT_POLICY_BLOCKED, not retried, and the model reads nothing. A
        draft whose text describes a minor is refused by the content guard like any invalid output, so the repair
        prompt carries the guard's reason. Raises JobFailedError, not retried, with the Italian reason of the last
        refusal when the first output and its repair are both refused: CONTENT_POLICY_BLOCKED when the content guard
        refused the last one, STRUCTURED_OUTPUT_INVALID otherwise (an age under 18 among them). Raises INTERNAL when
        the job has no description or its character no longer exists. A card of another application fails the job in
        the same ways, and at once when the model reads in it an age under 18; VALIDATION_ERROR says that the context
        has no room for it. A TextRuntimeError goes through for the scheduler to retry.
        """
        if self._runtime is None:
            raise RuntimeError("the draft handler needs a text runtime")
        raw_card, description = job.payload.get("card"), job.payload.get("description")
        base = None if raw_card is None else self._validated(job, raw_card)
        record: TagRecord | None = job.payload.get("tag_record")
        if base is not None and description is None:
            tagged = await self._with_tags(self._runtime, base, record, context.genkey)
            return self._done(job, tagged, base, 0)
        if not isinstance(description, str):
            raise JobFailedError(INTERNAL, None, retryable=False)
        try:
            check_draft_description(description)
            if "ai_card" not in job.payload:  # Beside a card, `check_card_text` knows the character's own name.
                likeness.check_description(description)
        except ContentPolicyBlockedError as error:
            raise self._refused(job, error) from None
        if "ai_card" in job.payload:
            return await self._from_ai_card(self._runtime, job, description, context.genkey)
        if job.character_id is not None:
            found = await to_thread.run_sync(self._current, job.character_id)
            if found is None:
                raise JobFailedError(INTERNAL, _CHARACTER_GONE, retryable=False)
            base, record = found
        shown = None if base is None else card_as_draft(base).model_dump(mode="json")
        result = await self._generated(
            self._runtime,
            job,
            prompt=lambda repair: character_draft.render_prompt(self._template, description, shown, repair),
            grammar=DRAFT_GRAMMAR,
            validate=lambda raw: check_draft(raw, base),
            genkey=context.genkey,
            max_length=character_draft.MAX_LENGTH,
            temperature=character_draft.TEMPERATURE,
        )
        drafted = result.value
        if base is not None:
            record = record_after_save(record, base.visual, drafted.visual)
        tagged = await self._with_tags(self._runtime, drafted, record, context.genkey)
        return self._done(job, tagged, base, result.attempts)

    async def _from_ai_card(self, runtime: TextRuntime, job: Job, wishes: str, genkey: str) -> JobDone:
        """Drafts a new character from the card of another application in the payload, which is judged again as the
        description is. The model reads as much of it as the context has room for."""
        language: DraftLanguage = job.payload["language"]

        def render(card_text: str, repair: Repair | None = None) -> str:
            return ai_card_draft.render_prompt(self._template, card_text, wishes, language, repair)

        try:
            card_text = await to_thread.run_sync(check_card_text, job.payload["ai_card"], wishes)
            read_text = await fitting(runtime, card_text, render)
            result = await self._generated(
                runtime,
                job,
                prompt=lambda repair: render(read_text, repair),
                grammar=AI_CARD_GRAMMAR,
                validate=lambda raw: check_ai_card_draft(raw, language),
                genkey=genkey,
                max_length=ai_card_draft.MAX_LENGTH,
                temperature=ai_card_draft.TEMPERATURE,
            )
        except ContentPolicyBlockedError as error:
            raise self._refused(job, error) from None
        except ValidationFailedError as error:
            raise JobFailedError(ValidationFailedError.code, error.detail, retryable=False) from None
        written = result.value
        tagged = await self._with_tags(runtime, written.card, None, genkey)
        return self._done(
            job,
            tagged,
            None,
            result.attempts,
            opening=None if written.opening is None else written.opening.model_dump(mode="json"),
            card_shortened=read_text != card_text,
        )

    async def _generated[T](
        self,
        runtime: TextRuntime,
        job: Job,
        *,
        prompt: Callable[[Repair | None], str],
        grammar: str,
        validate: Callable[[dict[str, Any]], T],
        genkey: str,
        max_length: int,
        temperature: float,
    ) -> StructuredResult[T]:
        """Returns what generate_structured does. When the output and its repair are both refused, the job fails with
        the reason of the last refusal, as `__call__` says."""
        # The guard's details; a parse failure never reaches `validate`, so the last refusal is known by its detail.
        blocked: set[str] = set()

        def checked(raw: dict[str, Any]) -> T:
            try:
                return validate(raw)
            except DraftBlockedError as error:
                blocked.add(error.detail)
                raise

        try:
            return await generate_structured(
                runtime,
                prompt=prompt,
                grammar=grammar,
                validate=checked,
                genkey=genkey,
                max_length=max_length,
                temperature=temperature,
            )
        except StructuredOutputInvalidError as invalid:
            code = CONTENT_POLICY_BLOCKED if invalid.detail in blocked else STRUCTURED_OUTPUT_INVALID
            logger.info("draft_failed", job_id=job.id, error_code=code)
            raise JobFailedError(code, invalid.detail, retryable=False) from None

    async def _with_tags(
        self, runtime: TextRuntime, card: CharacterCard, record: TagRecord | None, genkey: str
    ) -> _TaggedCard:
        """Returns `card` with new tags for the look fields that wait under `record`. When the translation and its
        repair are both refused those fields have no tags and still wait: the old ones would describe another look.
        `extra` stays then, since its tags may belong to a text that did not change."""
        fields = fields_to_translate(card.visual, record)
        try:
            translated = await translate_visual_profile(
                runtime, card.visual, fields, template=self._template, genkey=genkey
            )
        except StructuredOutputInvalidError:
            own = [field for field in fields if field != EXTRA]
            visual = copy_tags(without_tags(card.visual), card.visual, own)
            return _TaggedCard(card.model_copy(update={"visual": visual}), record or {}, STRUCTURED_OUTPUT_INVALID)
        written = record_after_translation(record, card.visual, translated.visual, fields)
        return _TaggedCard(card.model_copy(update={"visual": translated.visual}), written, None)

    @staticmethod
    def _done(job: Job, tagged: _TaggedCard, base: CharacterCard | None, attempts: int, **more: Any) -> JobDone:
        if tagged.error is not None:
            logger.info("draft_tags_failed", job_id=job.id, error_code=tagged.error)
        logger.info("draft_finished", job_id=job.id, attempt_count=attempts)
        return JobDone(
            {
                "card": tagged.card.model_dump(mode="json"),
                "proposed_fields": proposed_fields(tagged.card, base),
                "character_id": job.character_id,
                "attempts": attempts,
                "tags_error": tagged.error,
                "tag_record": dict(tagged.record),
                **more,
            }
        )

    @staticmethod
    def _refused(job: Job, error: ContentPolicyBlockedError) -> JobFailedError:
        logger.info("draft_failed", job_id=job.id, error_code=CONTENT_POLICY_BLOCKED)
        return JobFailedError(CONTENT_POLICY_BLOCKED, error.detail, retryable=False)

    def _validated(self, job: Job, raw_card: Mapping[str, Any]) -> CharacterCard:
        """Returns the card of the payload, checked again as the description is: the rules may have changed while the
        job waited, as after an update."""
        try:
            return validate_card(raw_card)
        except ContentPolicyBlockedError as error:
            raise self._refused(job, error) from None
        except ValidationFailedError as error:
            raise JobFailedError(ValidationFailedError.code, error.detail, retryable=False) from None

    def _current(self, character_id: str) -> tuple[CharacterCard, TagRecord | None] | None:
        """The stored card of the character with its tag record, or None when it is gone. Blocks: run it in a thread."""

        def work(connection: Connection) -> tuple[CharacterCard, TagRecord | None] | None:
            found = character_repository.get_card(connection, character_id)
            if found is None:
                return None
            return found.card, character_repository.get_tag_record(connection, character_id)

        return read(self._engine, work)
