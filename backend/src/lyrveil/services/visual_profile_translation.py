"""The English tags of a character's Italian look (ADR 0035, ADR 0110): the text model generates VisualIdentityResult
under a grammar built from the tag vocabulary, and only the fields that wait for tags (lyrveil.domain.card_tags) take
them, so neither a locked slot nor a tag the user chose is touched.

VisualProfileTranslationService keeps the tags of stored characters in step with their texts. A save queues its
`visual_profile_translate` job, which runs while nobody is chatting and gives way to a reply; an image whose character
still waits runs the same translation in its `prompt` stage. The assisted draft calls translate_visual_profile on a card
that is not stored. No look, prompt or generated text is ever logged.
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from anyio import to_thread
from pydantic import ValidationError
from sqlalchemy import Connection, Engine

from lyrveil.catalog import TemplateSource, TextTemplate, current_template
from lyrveil.domain.card import VisualProfile
from lyrveil.domain.card_tags import (
    EXTRA,
    TagRecord,
    copy_tags,
    fields_to_translate,
    has_tags,
    look_texts,
    without_tags,
)
from lyrveil.domain.errors import ContentPolicyBlockedError, ValidationFailedError
from lyrveil.domain.messages import JobRef
from lyrveil.images.tags import TagVocabulary, load_vocabulary
from lyrveil.jobs.handlers import INTERNAL, JobDone, JobFailedError, JobOutcome, RunContext
from lyrveil.jobs.policy import JobKind
from lyrveil.jobs.queue import Job, JobQueue, QueueFullError
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.ports.text_runtime import TextRuntime
from lyrveil.prompts import visual_profile
from lyrveil.prompts.structured import (
    STRUCTURED_OUTPUT_INVALID,
    OutputRejectedError,
    StructuredOutputInvalidError,
    generate_structured,
)
from lyrveil.prompts.visual_profile import VisualIdentityResult, identity_grammar
from lyrveil.services.card_rules import describe_error, validate_tags
from lyrveil.services.characters import CharacterService

_IDENTITY_SLOTS = (*visual_profile.SINGLE_SLOTS, *visual_profile.LIST_SLOTS, EXTRA)
_REPEATED_OUTFIT = "La risposta elenca due volte lo stesso abito."
_UNKNOWN_OUTFIT = "La risposta nomina un abito che la scheda non ha."

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True)
class TranslatedLook:
    """The look with the tags its translation wrote, and the generations it took: 1, 2 after a repair, or 0 when every
    text that waited was empty."""

    visual: VisualProfile
    attempts: int


@dataclass(frozen=True)
class RefreshedLook:
    """The look of a stored character with the tags that waited, and the version they were stored as: None when the tags
    did not change or the user changed the look meanwhile."""

    visual: VisualProfile
    version_no: int | None


def apply_identity_result(visual: VisualProfile, result: VisualIdentityResult) -> VisualProfile:
    """Returns `visual` with every tag of `result`, whatever it locks: the caller takes the fields that may change.

    A named outfit takes the tags listed under its key; an outfit the result leaves out keeps its tags. Raises
    OutputRejectedError when the result lists a key twice or a key the card does not have. Vocabulary membership is not
    checked here: validate_tags does it.
    """
    keys = [outfit.key for outfit in result.outfits]
    if len(set(keys)) != len(keys):
        raise OutputRejectedError(_REPEATED_OUTFIT)
    tags_by_key = {outfit.key: outfit.tags_en for outfit in result.outfits}
    if set(tags_by_key) - {outfit.key for outfit in visual.outfits}:
        raise OutputRejectedError(_UNKNOWN_OUTFIT)
    outfits = [
        outfit.model_copy(update={"tags_en": tags_by_key[outfit.key]}) if outfit.key in tags_by_key else outfit
        for outfit in visual.outfits
    ]
    slots = {slot: getattr(result, slot) for slot in _IDENTITY_SLOTS}
    return visual.model_copy(
        update={
            "identity_en": visual.identity_en.model_copy(update=slots),
            "usual_outfit_en": result.usual_outfit_en,
            "outfits": outfits,
        }
    )


async def translate_visual_profile(
    runtime: TextRuntime,
    visual: VisualProfile,
    fields: Sequence[str],
    *,
    template: TextTemplate,
    genkey: str,
    vocabulary: TagVocabulary | None = None,
) -> TranslatedLook:
    """Returns `visual` with new tags for `fields`, which fields_to_translate gave; every other tag stays.

    The model reads the whole look and writes under identity_grammar, so its slots can only hold vocabulary tags and its
    outfits only the card's keys. A field whose text is empty loses its tags, unless the look had no tag at all: then
    the model may fill it from another text. The tags taken from the output are still validated by validate_tags, which
    sanitizes them and refuses a slot outside the vocabulary, a free tag over 4 words, a tag that no picture draws and
    one that names somebody famous or asks for a likeness. A refusal gets the one repair of generate_structured, with an
    Italian reason that names fields and never values.
    Requires the caller's llm lease. Raises StructuredOutputInvalidError when the output and its repair are both
    refused, and lets a TextRuntimeError through for the scheduler to retry.
    """
    texts, bare = look_texts(visual), without_tags(visual)
    emptied = copy_tags(bare, visual, fields)
    if not any(texts.get(field) for field in fields):
        return TranslatedLook(emptied, attempts=0)
    taken = [field for field in fields if not has_tags(visual) or field == EXTRA or texts[field]]
    words = vocabulary or load_vocabulary()

    def validate(raw: dict[str, Any]) -> VisualProfile:
        try:
            result = VisualIdentityResult.model_validate(raw)
        except ValidationError as error:
            raise OutputRejectedError(describe_error(error)) from None
        translated = apply_identity_result(visual, result)
        try:
            return validate_tags(copy_tags(translated, bare, taken))
        except (ValidationFailedError, ContentPolicyBlockedError) as error:
            raise OutputRejectedError(error.detail) from None

    generated = await generate_structured(
        runtime,
        prompt=lambda repair: visual_profile.render_prompt(template, visual, words, repair),
        grammar=identity_grammar(words, [outfit.key for outfit in visual.outfits]),
        validate=validate,
        genkey=genkey,
        max_length=visual_profile.MAX_LENGTH,
        temperature=visual_profile.TEMPERATURE,
    )
    return TranslatedLook(copy_tags(generated.value, emptied, taken), generated.attempts)


class VisualProfileTranslationService:
    """Queues the translations of stored characters on `engine` and, with a `runtime`, runs them as the JobHandler of
    `visual_profile_translate`.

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
        self._characters = CharacterService(engine, clock)

    def queue_waiting(self, character_id: str) -> JobRef | None:
        """Queues the translation of the character's look when a field of it waits for tags, and returns the job; a job
        that already waits for the character is returned instead of a second one. Returns None when nothing waits, when
        no character has that id and when the queue is full: the look still waits then, and the character's next image
        or save translates it. Call it after the save has committed."""

        def work(connection: Connection) -> JobRef | None:
            if not self._waiting(connection, character_id):
                return None
            kind = JobKind.VISUAL_PROFILE_TRANSLATE
            job = self._queue.queued_for_character(connection, kind, character_id)
            if job is None:
                job = self._queue.enqueue(connection, kind, character_id=character_id)
            return JobRef(
                id=job.id,
                kind=job.kind.value,
                status=job.status.value,
                queue_position=message_repository.queue_position(connection, job.id),
            )

        try:
            return write(self._engine, work)
        except QueueFullError:
            logger.warning("visual_profile_translation_not_queued", character_id=character_id, error_code="CONFLICT")
            return None

    async def refresh(self, character_id: str, genkey: str) -> RefreshedLook | None:
        """Translates what waits in the stored look of the character and stores the new tags as a version
        (CharacterService.store_tags). Returns None when nothing waits.

        Requires the caller's llm lease. Raises StructuredOutputInvalidError when the output and its repair are both
        refused, ContentPolicyBlockedError when a text of the stored card describes a minor, and lets a TextRuntimeError
        through. Nothing is stored in those cases, so the look still waits.
        """
        if self._runtime is None:
            raise RuntimeError("the translation needs a text runtime")
        found = await to_thread.run_sync(self._read, character_id)
        fields = [] if found is None else fields_to_translate(*found)
        if found is None or not fields:
            return None
        look = found[0]
        translated = await translate_visual_profile(
            self._runtime, look, fields, template=current_template(self._template_source), genkey=genkey
        )
        version_no = await to_thread.run_sync(
            self._characters.store_tags, character_id, look, translated.visual, fields
        )
        logger.info("visual_profile_translated", character_id=character_id, attempt_count=translated.attempts)
        return RefreshedLook(translated.visual, version_no)

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Translates what still waits in the look of the job's character and returns JobDone with `version_no`, the
        version that holds the new tags, or None when none was needed: an image may have done the work first.

        Raises JobFailedError, not retried, with the Italian reason: STRUCTURED_OUTPUT_INVALID when the output and its
        repair are both refused, CONTENT_POLICY_BLOCKED when a text of the card describes a minor. The look still waits
        after a failure, so the next image or save tries again. A TextRuntimeError goes through for the scheduler to
        retry.
        """
        if job.character_id is None:
            raise JobFailedError(INTERNAL, None, retryable=False)
        try:
            refreshed = await self.refresh(job.character_id, context.genkey)
        except StructuredOutputInvalidError as invalid:
            raise self._failure(job, STRUCTURED_OUTPUT_INVALID, invalid.detail) from None
        except ContentPolicyBlockedError as blocked:
            raise self._failure(job, blocked.code, blocked.detail) from None
        return JobDone({"version_no": None if refreshed is None else refreshed.version_no})

    @staticmethod
    def _failure(job: Job, code: str, detail: str) -> JobFailedError:
        logger.info("visual_profile_translation_failed", job_id=job.id, error_code=code)
        return JobFailedError(code, detail, retryable=False)

    def _waiting(self, connection: Connection, character_id: str) -> bool:
        found = self._look(connection, character_id)
        return found is not None and bool(fields_to_translate(*found))

    @staticmethod
    def _look(connection: Connection, character_id: str) -> tuple[VisualProfile, TagRecord | None] | None:
        stored = character_repository.get_card(connection, character_id)
        if stored is None:
            return None
        return stored.card.visual, character_repository.get_tag_record(connection, character_id)

    def _read(self, character_id: str) -> tuple[VisualProfile, TagRecord | None] | None:
        return read(self._engine, lambda connection: self._look(connection, character_id))
