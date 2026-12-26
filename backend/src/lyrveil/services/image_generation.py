"""ImageGenerationService: the handler of `image_request`, which runs the `prompt`, `render` and `persist` stages of
one image (docs/image-generation.md, Job stages and Persistence).

`prompt` runs ImagePromptStage under the llm lease: the caption, the scene, the final prompt and the size. A character
whose look still waits for its English tags gets them first, stored as a save would (ADR 0110). The stage also
chooses the seed, that of the card's policy or a new one, unless the request gave one, so a retried `render` reproduces
the same request. `render` builds the
workflow of the quality preset, follows ComfyUI's progress under the image lease and stages the file at
`.staging/<job id>/render`. `persist` validates the staged file with Pillow, writes the thumbnail and the original,
then stores `generated_images`, links the variant and completes the message in one transaction. Each stage hands the
next one the whole payload, so a restart continues from the last finished stage. The first stage that runs reads the
image settings, which follow the user's choice of quality and of profile for the character's style (ADR 0104), and
saves them there: the tags, the checkpoint and the stored row of one image always belong to one profile (ADR 0088).
Since P06.4 an out of memory on Alta that the tiled retry did not cure gets one last tiled try with Rapida
(render_retry).

A portrait (ADR 0109) shows a card that is not saved yet, whose look is in the payload (PortraitService). Its `prompt`
stage, skipped when no text of the look waits, only gives the look its tags. `render` builds the prompt from the fixed
scene of lyrveil.images.portrait, without the text model. `persist` leaves the checked file staged and writes no row,
until the card is saved.

The message stays `queued` while its job works, so the startup rule that interrupts `streaming` messages never touches
it. Persistence is idempotent: `generated_images.job_id` is unique and the file names derive from the job id, so a
`persist` that runs twice leaves one image. No prompt, scene, caption or request text is ever logged.
"""

import json
import secrets
import uuid
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime, tzinfo
from typing import Any, Literal

import anyio
from anyio import to_thread
from sqlalchemy import Connection, Engine, RowMapping

from lyrveil.context.builder import ContextRequest, ContextSettings
from lyrveil.domain.assets import GENERATED_KINDS
from lyrveil.domain.card import CharacterCard, RenderStyle, VisualProfile
from lyrveil.domain.card_tags import fields_to_translate, has_tags, record_after_translation
from lyrveil.domain.conversations import MemberKey
from lyrveil.domain.errors import ContentPolicyBlockedError, DomainError
from lyrveil.domain.identifiers import from_utc_text, to_utc_text
from lyrveil.domain.image_proposals import OFFER_BY_BUTTON
from lyrveil.domain.messages import Message, MessageStatus, VariantStatus, content_hash, message_document
from lyrveil.images.portrait import PORTRAIT_SCENE, portrait_prompt
from lyrveil.images.seeds import policy_seed
from lyrveil.images.settings import ImageSettings, ImageSettingsSource, current_image_settings
from lyrveil.images.workflows import (
    ALTA_SCALE,
    MAX_SEED,
    TEMPLATES,
    Aspect,
    QualityPreset,
    RequestedAspect,
    WorkflowError,
    build_workflow,
)
from lyrveil.jobs.handlers import (
    INTERNAL,
    JobDone,
    JobFailedError,
    JobOutcome,
    JobPreemptedError,
    NextStage,
    RunContext,
)
from lyrveil.jobs.queue import Job
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.media.images import PNG, EncodedImage, prepare_upload
from lyrveil.media.store import MediaPathError, MediaStore
from lyrveil.persistence import assets as asset_repository
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import images as image_repository
from lyrveil.persistence import messages as repository
from lyrveil.persistence.images import NewImage
from lyrveil.policy.forbidden import MIN_CFG
from lyrveil.ports.events import (
    IMAGE_COMPLETED,
    IMAGE_PROGRESS,
    MESSAGE_COMPLETED,
    MESSAGE_FAILED,
    Announcement,
    EventPublisher,
)
from lyrveil.ports.image_runtime import (
    ImageOutOfMemoryError,
    ImageProgress,
    ImageRequest,
    ImageRuntime,
    ImageRuntimeError,
    ImageRuntimeUnavailableError,
    RenderFinished,
    RenderStalledError,
    RenderTimeoutError,
)
from lyrveil.ports.memory_retriever import MemoryRetriever
from lyrveil.ports.text_runtime import TextRuntime, TextRuntimeError
from lyrveil.prompts.image_scene import PreviousPhoto
from lyrveil.prompts.structured import STRUCTURED_OUTPUT_INVALID, StructuredOutputInvalidError
from lyrveil.services.chat_inference import ReplySource, current_settings, load_context_request
from lyrveil.services.image_prompt import ImagePromptRequest, ImagePromptStage
from lyrveil.services.memory_retrieval import FtsMemoryRetriever
from lyrveil.services.model_profiles import MODEL_FILE_MISSING, ProfileUnavailableError
from lyrveil.services.shown_jobs import remove_placeholder
from lyrveil.services.visual_profile_translation import VisualProfileTranslationService, translate_visual_profile

STAGE_PROMPT = "prompt"
STAGE_RENDER = "render"
STAGE_PERSIST = "persist"
# The purpose of a job that draws a card not saved yet. No image row has it: a portrait that is kept becomes an avatar.
PORTRAIT_PURPOSE = "portrait"
# docs/api.md (Errors): the job error of a request the card cannot satisfy, such as an outfit it does not offer.
VALIDATION_ERROR = "VALIDATION_ERROR"
_NO_TAGS = (
    "Non sono riuscito a ricavare i tag inglesi dall'aspetto scritto nella scheda, e senza di loro l'immagine "
    "mostrerebbe un'altra persona. Riprova, oppure scrivi i tag nella scheda, in Aspetto."
)
# The media type of the runtime's SaveImage node, which `persist` validates the staged file as.
_MEDIA_TYPE = "image/png"
_RETRYABLE_RUNTIME_ERRORS = (
    ImageOutOfMemoryError,
    ImageRuntimeUnavailableError,
    RenderStalledError,
    RenderTimeoutError,
)
Phase = Literal["prompt", "loading", "sampling", "refining", "saving"]

logger = get_logger(__name__)


def _utc_now() -> datetime:
    return datetime.now(UTC)


def random_seed() -> int:
    """Returns a seed drawn from the operating system's randomness, in the range ComfyUI accepts."""
    return secrets.randbelow(MAX_SEED + 1)


@dataclass(frozen=True)
class _Target:
    """What the `prompt` stage reads once: the card, the reply context of the image's message, if it has one, and the
    character's previous photo in the chat before that message, if any (ADR 0070)."""

    card: CharacterCard
    chat: ContextRequest | None
    previous: PreviousPhoto | None = None


def _sampling(payload: Mapping[str, Any], settings: ImageSettings) -> tuple[int, float]:
    """Returns the step count and CFG of a job: the request's own when the form gave them, else the settings'. A CFG
    under MIN_CFG, which a job or an image from before ADR 0103 may hold, is raised to it."""
    steps = payload.get("steps")
    cfg = payload.get("cfg")
    return (settings.steps if steps is None else steps), max(settings.cfg if cfg is None else cfg, MIN_CFG)


def is_portrait(job: Job) -> bool:
    """Whether the `image_request` job draws the portrait of a card that is not saved yet (ADR 0109)."""
    return job.payload.get("purpose") == PORTRAIT_PURPOSE


def staged_image(media: MediaStore, job: Job) -> EncodedImage:
    """Returns the staged file of `job`, checked and re-encoded without metadata (prepare_upload, whose errors pass
    through). Raises JobFailedError when nothing is staged."""
    data = media.read_staged(job.id)
    if data is None:
        raise JobFailedError(INTERNAL, "Il file dell'immagine non è più disponibile.", retryable=False)
    return prepare_upload(data, _MEDIA_TYPE)


def image_location(job: Job, moment: datetime) -> tuple[str, str, str]:
    """Returns the identifier, the file path and the thumbnail path of the image of `job` stored at `moment`. They
    derive from the job id and the month, so storing it again overwrites the same files."""
    image_id = str(uuid.uuid5(uuid.UUID(job.id), "image"))
    folder = f"{moment:%Y}/{moment:%m}"
    return image_id, f"images/{folder}/{image_id}.{PNG.extension}", f"thumbs/{folder}/{image_id}.webp"


def store_image(
    media: MediaStore,
    job: Job,
    encoded: EncodedImage,
    settings: ImageSettings,
    *,
    character_id: str,
    purpose: str,
    moment: datetime,
) -> NewImage:
    """Writes the thumbnail and then the original of `encoded`, the staged_image of `job`, and returns the row to
    insert, whose values come from the payload that `render` left and from `settings`."""
    payload = job.payload
    quality: QualityPreset = payload["quality"]
    image_id, file_path, thumb_path = image_location(job, moment)
    media.save(thumb_path, encoded.thumbnail)
    media.save(file_path, encoded.data)
    # A model in several files draws in one pass at Alta too (ADR 0108).
    refined = quality == "alta" and settings.architecture == "sdxl"
    steps, cfg = _sampling(payload, settings)
    return NewImage(
        id=image_id,
        job_id=job.id,
        message_id=job.message_id,
        conversation_id=job.conversation_id,
        character_id=character_id,
        purpose=purpose,
        render_style=settings.render_style,
        file_path=file_path,
        thumb_path=thumb_path,
        media_type=encoded.format.media_type,
        width=encoded.width,
        height=encoded.height,
        byte_size=len(encoded.data),
        sha256=encoded.sha256,
        user_request=payload["request"],
        scene=payload["scene"],
        aspect=payload["aspect"],
        outfit_key=payload["outfit_key"],
        prompt_positive=payload["positive"],
        prompt_negative=payload["negative"],
        seed=payload["seed"],
        steps=steps,
        cfg=cfg,
        sampler=settings.sampler,
        scheduler=settings.scheduler,
        clip_skip=settings.clip_skip,
        checkpoint_file=settings.checkpoint_file,
        checkpoint_sha256=settings.checkpoint_sha256,
        model_version=None,
        profile_id=settings.profile_id,
        quality_preset=quality,
        hires_denoise=settings.refine_denoise if refined else None,
        hires_scale=ALTA_SCALE if refined else None,
        hires_steps=settings.refine_steps if refined else None,
        workflow_id=payload["workflow_id"],
        workflow=payload["workflow"],
        comfyui_version=payload.get("comfyui_version"),
        created_at=to_utc_text(moment),
    )


def job_error(error: Exception) -> Exception:
    """Returns the exception the scheduler should record for `error`.

    A JobFailedError, a TextRuntimeError (which the scheduler retries with its code) and anything unknown pass through.
    A blocked scene is `CONTENT_POLICY_BLOCKED` and never retried; a missing checkpoint is `MODEL_FILE_MISSING`, with
    the command that brings it back; a request the card cannot satisfy is `VALIDATION_ERROR`; a runtime that is out of
    memory, stopped answering or stalled is retried with the code of the port's error; a node that failed, a file Pillow
    refuses and a defect of the templates are not. A disk error is retried. No detail carries private text.
    """
    if isinstance(error, JobFailedError | TextRuntimeError):
        return error
    if isinstance(error, ContentPolicyBlockedError):
        return JobFailedError("CONTENT_POLICY_BLOCKED", retryable=False)
    if isinstance(error, ProfileUnavailableError):
        return JobFailedError(MODEL_FILE_MISSING, error.detail, retryable=False)
    if isinstance(error, ImageRuntimeError):
        return JobFailedError(error.code, retryable=isinstance(error, _RETRYABLE_RUNTIME_ERRORS))
    if isinstance(error, WorkflowError | DomainError | MediaPathError):
        return JobFailedError(INTERNAL, retryable=False)
    if isinstance(error, ValueError):
        return JobFailedError(VALIDATION_ERROR, "La richiesta non è valida per questo personaggio.", retryable=False)
    if isinstance(error, OSError):
        return JobFailedError(INTERNAL, retryable=True)
    return error


def render_retry(job: Job, error: Exception) -> Exception:
    """Returns the failure to record for a `render` run of `job`, following docs/image-generation.md (Failures).

    An out of memory on **Alta** with the kind's attempts used up, the second being the tiled retry of the same preset,
    becomes one last try with **Rapida**: a retryable failure whose fallback payload sets `quality` to `rapida` and
    `fallback_from` to `alta`, so the preset stored with the image is the one that produced the file. That try runs
    once: any failure of it is not retried. Every other failure, and every other stage, passes through.
    """
    if job.stage != STAGE_RENDER or not isinstance(error, JobFailedError):
        return error
    payload = job.payload
    if payload.get("fallback_from") is not None:
        return JobFailedError(error.code, error.detail, retryable=False) if error.retryable else error
    if (
        error.code == ImageOutOfMemoryError.code
        and payload.get("quality") == "alta"
        and job.attempt >= job.max_attempts
    ):
        fallback = {**payload, "quality": "rapida", "fallback_from": "alta"}
        return JobFailedError(error.code, error.detail, retryable=True, fallback=fallback)
    return error


class ImageGenerationService:
    """Runs one stage of an `image_request` job per call, as the JobHandler of that kind (lyrveil.jobs.handlers).

    `text_runtime` serves the `prompt` stage and `image_runtime` the `render` stage; each must be used only under the
    stage's lease, which the scheduler holds. `media` keeps the staged and final files, `events` receives each event
    after the change it announces was committed. `settings` and `replies` give the image and reply defaults, fixed or
    read again for each job, `retriever` finds the caption's memories (by default an FtsMemoryRetriever on `engine`),
    and `seed_source` and `clock` are replaced in tests. `zone` is LYRVEIL_TZ: with it the caption and the scene read
    the time lines of a reply while `chat.real_time` is on (ADR 0061); without it they have none.
    """

    def __init__(
        self,
        engine: Engine,
        text_runtime: TextRuntime,
        image_runtime: ImageRuntime,
        media: MediaStore,
        events: EventPublisher,
        settings: ImageSettingsSource | None = None,
        replies: ReplySource | None = None,
        *,
        context: ContextSettings | None = None,
        retriever: MemoryRetriever | None = None,
        seed_source: Callable[[], int] = random_seed,
        clock: Callable[[], datetime] = _utc_now,
        zone: tzinfo | None = None,
    ) -> None:
        self._engine = engine
        self._zone = zone
        self._text = text_runtime
        self._replies = replies
        self._images = image_runtime
        self._media = media
        self._events = events
        self._settings: ImageSettingsSource = settings or ImageSettings()
        self._stage = ImagePromptStage(text_runtime, retriever or FtsMemoryRetriever(engine), replies, context=context)
        self._tags = VisualProfileTranslationService(
            engine, text_runtime, template=lambda: current_settings(replies).template, clock=clock
        )
        self._seed_source = seed_source
        self._clock = clock

    async def __call__(self, job: Job, context: RunContext) -> JobOutcome:
        """Runs the stage the job waits in and returns its outcome: NextStage with the whole payload for `prompt` and
        `render`, JobDone with the image and message ids for `persist`, or `skipped` when the message is gone. A
        portrait ends with its `width`, `height` and `seed`.

        On a failure the message and its variant become `failed` and `message.failed` is published, unless the
        scheduler will retry the stage; then the failure is raised as job_error gives it. A preempted or cancelled
        run (a lost lease, a shutdown, the user's cancellation) changes nothing here; after the user's cancellation the
        scheduler calls `cancelled`.
        """
        try:
            if job.stage == STAGE_PROMPT:
                return await (self._tag_portrait(job, context) if is_portrait(job) else self._prompt(job, context))
            if job.stage == STAGE_RENDER:
                # The job itself changes, so render_retry finds the quality in the payload too.
                job = await to_thread.run_sync(self._with_portrait_prompt, job)
                return await self._render(job)
            if job.stage == STAGE_PERSIST:
                return await self._persist(job)
            raise JobFailedError(INTERNAL, retryable=False)
        except JobPreemptedError:
            raise
        except Exception as error:
            converted = render_retry(job, job_error(error))
            await self._failed(job, converted)
            if converted is error:
                raise
            raise converted from error

    async def abandon(self, job: Job, error: JobFailedError) -> None:
        """Ends the image of `job` with `error` before its stage ran (AbandoningHandler): the message and its variant
        become `failed`, any staged file is removed, and `message.failed` carries the error's code."""
        await self._failed(job, error)

    async def cancelled(self, job: Job) -> None:
        """Removes the image of a job the user cancelled while a stage ran, or that a run left with a cancellation
        request (CancellingHandler): the staged file, and the placeholder message while it is still `queued`, which
        `message.deleted` announces. A cancelled stage records nothing itself, so this is the only change."""
        announcements = await to_thread.run_sync(self._remove, job)
        for event_type, data in announcements:
            self._events.publish(event_type, data)
        logger.info("image_cancelled", job_id=job.id)

    def _remove(self, job: Job) -> list[Announcement]:
        """Deletes the staged file, then removes the placeholder in one transaction. Blocks: run it in a thread."""
        self._media.discard_staged(job.id)
        return write(self._engine, lambda connection: remove_placeholder(connection, job, self._clock()))

    def _settings_of(self, payload: Mapping[str, Any], style: RenderStyle | None = None) -> ImageSettings:
        """Returns the image settings of a job: those its first stage saved in the payload, or, in that stage, what the
        source gives now for `style`, the character's. A regeneration has no `prompt` stage and names the profile and
        the style of its image; the source falls back to the active profile of that style when the profile is gone. A
        job from before the styles names none, and is anime. Blocks: run it in a thread. Raises
        ProfileUnavailableError as ModelProfiles does."""
        saved = payload.get("image_settings")
        if saved is not None:
            return ImageSettings(**saved)
        return current_image_settings(
            self._settings, payload.get("profile_id"), style or payload.get("render_style") or "anime"
        )

    async def _prompt(self, job: Job, context: RunContext) -> JobOutcome:
        target = await to_thread.run_sync(self._load_target, job)
        if target is None:
            return JobDone({"skipped": True})
        payload = job.payload
        settings = await to_thread.run_sync(self._settings_of, payload, target.card.visual.render_style)
        self._progress(job, "prompt")
        quality: QualityPreset = payload.get("quality") or settings.quality
        aspect: RequestedAspect = payload.get("aspect") or "auto"
        request = ImagePromptRequest(
            card=await self._tagged_card(job, target.card, context.genkey),
            request=payload["request"],
            preset=settings.preset,
            quality=quality,
            aspect=aspect,
            outfit=payload.get("outfit"),
            previous=target.previous,
            offered=payload.get("offer") is not None,
        )
        prepared = await self._stage.run(request, target.chat, context.genkey)
        seed = payload.get("seed")
        saved: dict[str, Any] = {
            **payload,
            "image_settings": asdict(settings),
            "quality": quality,
            "seed": await to_thread.run_sync(self._seed, job, target.card) if seed is None else seed,
            "caption": prepared.caption.text,
            "caption_failure": prepared.caption.failure,
            "caption_checks": dict(prepared.caption.checks),
            "scene": prepared.scene.scene.model_dump(mode="json"),
            "scene_fallback": prepared.scene.fallback,
            "positive": prepared.prompt.positive,
            "negative": prepared.prompt.negative,
            "outfit_key": prepared.prompt.outfit_key,
            "aspect": prepared.aspect,
            "width": prepared.width,
            "height": prepared.height,
        }
        logger.info(
            "image_prompt_ready",
            job_id=job.id,
            caption_present=int(prepared.caption.text is not None),
            scene_fallback=int(prepared.scene.fallback),
        )
        return NextStage(STAGE_RENDER, saved)

    def _seed(self, job: Job, card: CharacterCard) -> int:
        """Returns the seed of a picture whose request named none: that of the card's policy (policy_seed), or a new
        one. An avatar always gets a new one, because asking for another means another face to choose from. Blocks:
        run it in a thread."""
        character_id = job.character_id
        if character_id is None or job.payload.get("purpose") == "avatar" or card.visual.seed_policy == "random":
            return self._seed_source()
        drawn = read(self._engine, lambda connection: image_repository.drawn_of_character(connection, character_id))
        chosen = policy_seed(card.visual, drawn)
        return self._seed_source() if chosen is None else chosen

    async def _tagged_card(self, job: Job, card: CharacterCard, genkey: str) -> CharacterCard:
        """Returns `card` with the English tags that its look still waits for, translated and stored first
        (VisualProfileTranslationService.refresh), or `card` itself when nothing waits.

        When the translation and its repair are both refused, a card that has tags is drawn with them. A card with none
        raises JobFailedError STRUCTURED_OUTPUT_INVALID, not retried, with an Italian reason: only the subject and the
        age would reach the prompt, and the image would show someone else.
        """
        assert job.character_id is not None, "an image job names its character"
        try:
            refreshed = await self._tags.refresh(job.character_id, genkey)
        except StructuredOutputInvalidError:
            if not has_tags(card.visual):
                raise JobFailedError(STRUCTURED_OUTPUT_INVALID, _NO_TAGS, retryable=False) from None
            logger.info("image_tags_not_refreshed", job_id=job.id, error_code=STRUCTURED_OUTPUT_INVALID)
            return card
        return card if refreshed is None else card.model_copy(update={"visual": refreshed.visual})

    async def _tag_portrait(self, job: Job, context: RunContext) -> JobOutcome:
        """Gives the look of a portrait the English tags that it waits for and keeps them in the payload, where
        PortraitService finds them for the card. When the translation and its repair are both refused, a look that has
        tags is drawn with them and one that has none fails, as in _tagged_card."""
        self._progress(job, "prompt")
        payload = job.payload
        look, record = VisualProfile.model_validate(payload["visual"]), payload["tag_record"]
        fields = fields_to_translate(look, record)
        try:
            translated = await translate_visual_profile(
                self._text, look, fields, template=current_settings(self._replies).template, genkey=context.genkey
            )
        except StructuredOutputInvalidError:
            if not has_tags(look):
                raise JobFailedError(STRUCTURED_OUTPUT_INVALID, _NO_TAGS, retryable=False) from None
            logger.info("image_tags_not_refreshed", job_id=job.id, error_code=STRUCTURED_OUTPUT_INVALID)
            return NextStage(STAGE_RENDER, payload)
        tagged: dict[str, Any] = {
            **payload,
            "visual": translated.visual.model_dump(mode="json"),
            "tag_record": dict(record_after_translation(record, look, translated.visual, fields)),
        }
        return NextStage(STAGE_RENDER, tagged)

    def _with_portrait_prompt(self, job: Job) -> Job:
        """Returns `job` with the image settings of now, the scene and the prompts of its portrait in the payload, or
        `job` itself when it draws no portrait or an earlier run saved them. Blocks: run it in a thread. Raises
        ProfileUnavailableError as ModelProfiles does."""
        payload = job.payload
        if not is_portrait(job) or "positive" in payload:
            return job
        visual = VisualProfile.model_validate(payload["visual"])
        settings = self._settings_of(payload, visual.render_style)
        built = portrait_prompt(visual, payload["age"], settings.preset)
        drawn = {
            "image_settings": asdict(settings),
            "quality": settings.quality,
            "scene": PORTRAIT_SCENE.model_dump(mode="json"),
            "positive": built.positive,
            "negative": built.negative,
            "outfit_key": built.outfit_key,
        }
        return replace(job, payload={**payload, **drawn})

    def _load_target(self, job: Job) -> _Target | None:
        """Returns the card and reply context of the job's message, or None when the message is gone. Blocks: run it in
        a thread.

        No message of the user asks for a photo that the character offered and that the button accepted
        (OFFER_BY_BUTTON, ADR 0117). Its context is that of a proactive message: every readable message before the
        image is history, the one that led to the offer included, and what the image shows joins the memory query."""
        unasked = job.payload.get("offer") == OFFER_BY_BUTTON

        def load(connection: Connection) -> _Target | None:
            message = None if job.message_id is None else repository.get_message(connection, job.message_id)
            if job.message_id is not None and (message is None or message.deleted_at is not None):
                return None
            if message is not None:
                chat = load_context_request(
                    connection,
                    message.conversation_id,
                    message.seq,
                    now=self._clock(),
                    instruction="" if unasked else None,
                    hint=job.payload["request"] if unasked else "",
                    zone=self._zone,
                    character_id=message.character_id,
                )
                if chat is not None:
                    sender = MemberKey(chat.conversation_id, chat.character_id)
                    previous = image_repository.previous_chat_image(connection, sender, message.seq)
                    return _Target(chat.card, chat, None if previous is None else self._previous(previous))
            assert job.character_id is not None, "an image job names its character"
            stored = character_repository.get_card(connection, job.character_id)
            assert stored is not None, "a character with a job cannot be removed"
            return _Target(stored.card, None)

        return read(self._engine, load)

    def _previous(self, row: RowMapping) -> PreviousPhoto:
        """The previous photo of ADR 0070 from its image row: the stored scene's outfit, clothes, location and time of
        day, and the whole minutes since its message was sent, by this service's clock."""
        scene = json.loads(row["scene_json"])
        elapsed = self._clock() - from_utc_text(row["sent_at"])
        return PreviousPhoto(
            outfit=str(scene.get("outfit") or ""),
            scene_clothing=tuple(scene.get("scene_clothing") or ()),
            location=tuple(scene.get("location") or ()),
            time_of_day=scene.get("time_of_day"),
            minutes_ago=int(elapsed.total_seconds() // 60),
        )

    async def _render(self, job: Job) -> JobOutcome:
        payload = job.payload
        settings = await to_thread.run_sync(self._settings_of, payload)
        quality: QualityPreset = payload["quality"]
        aspect: Aspect = payload["aspect"]
        # The second attempt follows an out-of-memory failure or a stall, so it decodes in tiles (docs/backend.md,
        # Retry policy), and so does the Rapida try after a second out of memory on Alta (render_retry), since the
        # card has already run out twice. The preset used is the one stored with the image.
        tiled = job.attempt > 1 or payload.get("fallback_from") is not None
        steps, cfg = _sampling(payload, settings)
        workflow = build_workflow(
            settings.workflow_spec(
                quality=quality,
                aspect=aspect,
                positive=payload["positive"],
                negative=payload["negative"],
                seed=payload["seed"],
                tiled=tiled,
                steps=steps,
                cfg=cfg,
            )
        )
        version = (await self._images.info()).version
        # The Rapida try counts its attempts from 1 again, so its name differs from the first attempt's.
        fallback = "" if payload.get("fallback_from") is None else f"-{quality}"
        prompt_id = str(uuid.uuid5(uuid.UUID(job.id), f"render-{job.attempt}{fallback}"))
        finished: RenderFinished | None = None
        async for event in self._images.render(ImageRequest(workflow=workflow, prompt_id=prompt_id)):
            if isinstance(event, ImageProgress):
                self._progress(job, event.phase, event.value, event.max)
            else:
                finished = event
        if finished is None or finished.status != "success":
            # Someone else interrupted the render, or the runtime closed without a result: the stage runs again.
            raise JobFailedError("RUNTIME_UNAVAILABLE", retryable=True)
        data = await self._images.download(finished.images[0])
        await to_thread.run_sync(self._media.stage_job_file, job.id, data)
        return NextStage(
            STAGE_PERSIST,
            {
                **payload,
                "image_settings": asdict(settings),
                "workflow": workflow,
                "workflow_id": TEMPLATES[(settings.architecture, quality, tiled)],
                "comfyui_version": version,
            },
        )

    async def _persist(self, job: Job) -> JobOutcome:
        self._progress(job, "saving")
        if is_portrait(job):
            kept = await to_thread.run_sync(self._keep_portrait, job)
            logger.info("portrait_drawn", job_id=job.id)
            return JobDone(kept)
        image, message = await to_thread.run_sync(self._store, job)
        await to_thread.run_sync(self._media.discard_staged, job.id)
        self._events.publish(IMAGE_COMPLETED, {"image": image, "message_id": None if message is None else message.id})
        if message is not None:
            self._events.publish(MESSAGE_COMPLETED, {"message": message_document(message)})
        logger.info("image_persisted", job_id=job.id, image_id=image["id"])
        return JobDone({"image_id": image["id"], "message_id": job.message_id})

    def _keep_portrait(self, job: Job) -> dict[str, Any]:
        """Checks the staged file of a portrait and stages it again without metadata, its only copy until the card is
        saved. Returns the result of the job. Running it twice changes nothing. Blocks: run it in a thread."""
        encoded = staged_image(self._media, job)
        self._media.stage_job_file(job.id, encoded.data)
        return {"width": encoded.width, "height": encoded.height, "seed": job.payload["seed"]}

    def _store(self, job: Job) -> tuple[dict[str, Any], Message | None]:
        """Persists the staged file of `job` once and returns the image's metadata and its completed message.

        Writes nothing again when `generated_images` already holds the job's image (a restart after the commit); it
        then only completes the message, which is idempotent. Blocks: run it in a thread. Raises JobFailedError when
        the staged file is missing and nothing was persisted, and the errors of prepare_upload for a file that is not
        a valid image.
        """
        engine = self._engine
        already = read(engine, lambda connection: image_repository.find_by_job(connection, job.id)) is not None
        new = None if already else self._write_files(job)
        payload = job.payload
        variant_id: str | None = payload.get("variant_id")

        def commit(connection: Connection) -> tuple[RowMapping, Message | None]:
            if new is not None:
                image_repository.insert(connection, new)
            found = image_repository.find_by_job(connection, job.id)
            assert found is not None
            if found["purpose"] in GENERATED_KINDS:
                asset_repository.link_generated(connection, found)
            if job.message_id is None or variant_id is None:
                return found, None
            caption: str = payload.get("caption") or ""
            checks = payload.get("caption_checks") or None
            image_repository.link_variant(connection, variant_id, found["id"])
            repository.update_variant(
                connection,
                variant_id,
                content=caption,
                content_hash=content_hash(caption),
                status=VariantStatus.COMPLETE.value,
                checks_json=None if checks is None else json.dumps(checks, ensure_ascii=False, separators=(",", ":")),
            )
            repository.update_message(
                connection,
                job.message_id,
                kind="mixed" if caption else "image",
                content=caption,
                status=MessageStatus.COMPLETE.value,
                active_variant_id=variant_id,
            )
            return found, repository.get_message(connection, job.message_id)

        found, message = write(engine, commit)
        return image_repository.document(found), message

    def _write_files(self, job: Job) -> NewImage:
        """Stores the staged file of a job that names its character (store_image) and returns the row to insert.
        Raises JobFailedError when nothing is staged."""
        encoded = staged_image(self._media, job)
        assert job.character_id is not None, "an image job names its character"
        return store_image(
            self._media,
            job,
            encoded,
            self._settings_of(job.payload),
            character_id=job.character_id,
            purpose=job.payload.get("purpose") or "chat",
            moment=self._clock(),
        )

    async def _failed(self, job: Job, error: Exception) -> None:
        """Marks the message and its variant `failed` and announces it, unless the scheduler will run the stage again.

        A retry is expected for a retryable error with attempts left, and for one with a fallback payload. The staged
        file is removed with the last attempt. A failure while recording is logged and never replaces the original
        error.
        """
        retryable = isinstance(error, TextRuntimeError) or (isinstance(error, JobFailedError) and error.retryable)
        fallback = isinstance(error, JobFailedError) and error.retryable and error.fallback is not None
        if fallback or (retryable and job.attempt < job.max_attempts):
            return
        code = error.code if isinstance(error, JobFailedError | TextRuntimeError) else INTERNAL
        try:
            with anyio.CancelScope(shield=True):
                await to_thread.run_sync(self._mark_failed, job)
            if job.message_id is not None:
                self._events.publish(MESSAGE_FAILED, {"message_id": job.message_id, "error_code": code})
        except Exception:
            logger.error("image_failure_not_recorded", job_id=job.id, exc_info=True)
        logger.info("image_failed", job_id=job.id, error_code=code)

    def _mark_failed(self, job: Job) -> None:
        """Removes the staged file and sets the message and its variant `failed`. Blocks: run it in a thread."""
        self._media.discard_staged(job.id)
        message_id = job.message_id
        if message_id is None:
            return
        variant_id: str | None = job.payload.get("variant_id")

        def mark(connection: Connection) -> None:
            if variant_id is not None:
                repository.update_variant(connection, variant_id, status=VariantStatus.FAILED.value)
            repository.update_message(connection, message_id, status=MessageStatus.FAILED.value)

        write(self._engine, mark)

    def _progress(self, job: Job, phase: Phase, value: int | None = None, maximum: int | None = None) -> None:
        self._events.publish(
            IMAGE_PROGRESS,
            {"job_id": job.id, "message_id": job.message_id, "phase": phase, "value": value, "max": maximum},
        )
