"""Composition root: loads settings, opens and migrates the database, builds the FastAPI application and serves it."""

import sys
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

import anyio
import uvicorn
from fastapi import FastAPI
from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from lyrveil import __version__
from lyrveil.api import (
    ai_card,
    assets,
    characters,
    conversations,
    diagnostics,
    events,
    health,
    images,
    jobs,
    lan,
    look,
    lore,
    media,
    memories,
    messages,
    model_settings,
    notifications,
    personas,
    scenarios,
    system,
    voice,
)
from lyrveil.api import backups as backups_api
from lyrveil.api import model_downloads as model_downloads_api
from lyrveil.api.security import (
    LanAccess,
    LocalOnlyMiddleware,
    SecurityHeadersMiddleware,
    documented_headers,
    domain_error_handler,
    internal_error_handler,
)
from lyrveil.catalog import CatalogError, TemplateSource, load_catalog
from lyrveil.context.builder import ContextSettings
from lyrveil.domain.errors import DomainError
from lyrveil.events.hub import EventHub
from lyrveil.images.settings import ImageSettings, ImageSettingsSource
from lyrveil.jobs.drain import resume_queue
from lyrveil.jobs.handlers import JobHandler
from lyrveil.jobs.policy import JobKind, RequiredMode
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import JobScheduler, LeaseProvider, ModeSwitch, read, recover_interrupted_jobs
from lyrveil.lan_certificate import DEFAULT_CERTIFICATE_FOLDER
from lyrveil.logs import configure_logging, get_logger
from lyrveil.media.store import DEFAULT_MEDIA_ROOT, MediaPathError, MediaStore
from lyrveil.memory.summaries import SummarySettings
from lyrveil.memory.window import ExtractionSettings
from lyrveil.model_files import DEFAULT_MODELS_ROOT, ModelFiles
from lyrveil.orchestration.client import GpuStatus, OrchestratorClient
from lyrveil.orchestration.gpu_state import GpuStateFollower, GpuStateSource, text_model_ready
from lyrveil.orchestration.health import probe_control_api
from lyrveil.orchestration.launch_file import ensure_cache_folder, ensure_image_launch_file
from lyrveil.orchestration.launch_levels import LaunchLevels
from lyrveil.orchestration.lifecycle_events import EventSource, LifecycleEventRecorder, each
from lyrveil.persistence.database import (
    DEFAULT_DATABASE_PATH,
    DatabaseCapabilityError,
    create_database_engine,
    verify_capabilities,
)
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.image_runtime import ImageRuntime
from lyrveil.ports.picture_reader import PictureReader
from lyrveil.ports.speech_runtime import SpeechRuntime
from lyrveil.ports.text_runtime import TextRuntime
from lyrveil.runtimes.comfyui import ComfyUiRuntime
from lyrveil.runtimes.koboldcpp import KoboldCppRuntime
from lyrveil.runtimes.speech import SpeechServiceRuntime
from lyrveil.scheduling.service import SchedulerService
from lyrveil.services.active_prompting import ActivePrompting
from lyrveil.services.ai_resources import AiResources
from lyrveil.services.backups import BackupService
from lyrveil.services.character_creator import CharacterCreatorService
from lyrveil.services.chat_inference import (
    ChatInferenceService,
    ReplySettings,
    ReplySource,
    recover_interrupted_replies,
)
from lyrveil.services.conversations import ConversationService
from lyrveil.services.daily_backup import DailyBackup
from lyrveil.services.erasure import Erasure
from lyrveil.services.image_generation import ImageGenerationService
from lyrveil.services.image_proposal_decision import ImageProposalDecisionService
from lyrveil.services.image_proposals import ImageProposalService
from lyrveil.services.images import ImageService
from lyrveil.services.memory_extraction import MemoryExtractionService
from lyrveil.services.migration_backup import MigrationRefusedError, back_up_before_migration
from lyrveil.services.model_downloads import ModelDownloads, ModelDownloadWatcher
from lyrveil.services.model_maintenance import ModelMaintenance
from lyrveil.services.model_profiles import ModelProfiles, machine_tier
from lyrveil.services.portraits import PortraitService
from lyrveil.services.proactive_messages import ProactiveMessageService
from lyrveil.services.spoken_messages import SpokenMessageService
from lyrveil.services.spoken_replies import SpokenReplies
from lyrveil.services.story_drafts import StoryDraftService
from lyrveil.services.summaries import SummaryService
from lyrveil.services.visual_profile_translation import VisualProfileTranslationService
from lyrveil.services.voice_clips import VoiceClipService
from lyrveil.services.voice_notes import recover_notes
from lyrveil.services.voice_synthesis import VoiceSynthesisService, recover_sounds
from lyrveil.services.voice_transcription import VoiceTranscriptionService
from lyrveil.settings import Settings, SettingsError, load_settings
from lyrveil.voice.catalog import VoiceModel, voice_model

API_PREFIX = "/api/v1"
LISTEN_HOST = "0.0.0.0"  # Inside the container only; Compose publishes no backend port.
LISTEN_PORT = 8000
# The Host of the container's own health check, which connects to the loopback of the backend container. A browser
# can never send it: the backend publishes no port, and nginx passes on the browser's Host, which names the app's port.
INTERNAL_HOST = f"127.0.0.1:{LISTEN_PORT}"
# EX_CONFIG from sysexits.h, the status the runtime entrypoints use for a configuration error.
EXIT_INVALID_SETTINGS = 78
# EX_UNAVAILABLE: the database is missing WAL or FTS5, or cannot be opened, backed up before a migration, or migrated.
EXIT_DATABASE_UNAVAILABLE = 69
DATABASE_PATH = DEFAULT_DATABASE_PATH
MEDIA_ROOT = DEFAULT_MEDIA_ROOT
# The data volume, which holds db/, media/, runtime/ and the backups in backups/ (docs/operations.md).
DATA_ROOT = Path("/data")
# The runtimes' launch files in that volume (docs/configuration.md), and the model catalog the image ships.
LAUNCH_FILE = DATA_ROOT / "runtime" / "llm-launch.env"
IMAGE_LAUNCH_FILE = DATA_ROOT / "runtime" / "image-launch.env"
# The text runtime's CUDA kernel cache, a volume subpath that must exist before it starts (ADR 0067).
CUDA_CACHE_FOLDER = DATA_ROOT / "cache" / "cuda-llm"
CATALOG_PATH = Path("/app/config/model-catalog.json")
# The one folder of the data volume that the container which downloads models reads (ADR 0107).
DOWNLOADS_FOLDER = DATA_ROOT / "downloads"


def _llm_mode() -> RequiredMode:
    # Without a mode switch the worker does not follow the GPU state: it assumes the llm mode, and a refused lease
    # (NOT_READY) keeps a reply queued until the runtime is ready.
    return RequiredMode.LLM


def _no_mode() -> RequiredMode:
    # The speech needs no GPU (ADR 0094), so its worker follows no mode and takes no lease.
    return RequiredMode.NONE


@dataclass(frozen=True)
class Worker:
    """What the job worker takes from outside the application: a factory of the text runtime, opened for the
    application's life, the lease calls, the GPU mode whose jobs may run, the reply settings, the memory extraction,
    summary and prompt budget settings, and optionally a factory of the image runtime with the image settings and the
    mode calls of the orchestrator.

    Without `image_runtime` the worker has no `image_request` handler and such jobs wait in the queue, and no character
    offers a photo (ADR 0117). With
    `mode_switch`, the scheduler reads the GPU mode from the orchestrator and asks for the mode its queue needs,
    instead of calling `current_mode` (JobScheduler). With `gpu_states`, GpuStateFollower publishes each GPU state as
    `gpu.state`. With `launch_levels`, a text run out of memory and a failed load the orchestrator classified as out
    of memory lower the launch level. With `gpu_states` and `lifecycle_events`, LifecycleEventRecorder copies the
    orchestrator's events into `model_lifecycle_events` at each new state. With `maintenance`, the worker runs
    `maintenance` jobs with it: the model reload and the custom file hash of ModelMaintenance. `speech_runtime` is a
    factory of the optional speech service (ADR 0092); without it no voice model is ready, the voice notes wait in the
    queue and no picture is read. `main` passes ComfyUiRuntime, SpeechServiceRuntime, the OrchestratorClient for the
    four orchestrator ports, the LaunchLevels of the data volume and ModelMaintenance; tests pass fakes.
    """

    text_runtime: Callable[[], AbstractAsyncContextManager[TextRuntime]]
    leases: LeaseProvider
    current_mode: Callable[[], RequiredMode] = _llm_mode
    mode_switch: ModeSwitch | None = None
    gpu_states: GpuStateSource | None = None
    lifecycle_events: EventSource | None = None
    launch_levels: LaunchLevels | None = None
    maintenance: JobHandler | None = None
    image_runtime: Callable[[], AbstractAsyncContextManager[ImageRuntime]] | None = None
    speech_runtime: Callable[[], AbstractAsyncContextManager[SpeechRuntime]] | None = None
    # Set by main(): each image job starts from the user's quality and profile for its style (ADR 0088, ADR 0104).
    # Fixed in tests.
    images: ImageSettingsSource = field(default_factory=ImageSettings)
    replies: ReplySettings = field(default_factory=ReplySettings)
    # Set by main(): the prompts follow the loaded text model (ADR 0055). Without it, `replies` is fixed.
    prompting: ActivePrompting | None = None
    memory: ExtractionSettings = field(default_factory=ExtractionSettings)
    summaries: SummarySettings = field(default_factory=SummarySettings)
    context: ContextSettings = field(default_factory=ContextSettings)


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Runs the daily backup, when `app.state.daily_backup` holds one, the proactive evaluation, when
    `app.state.proactive` holds a SchedulerService, the watch over a model download, when `app.state.model_downloads`
    holds ModelDownloads, and the job worker for the life of the application. On shutdown a backup being written is
    finished before the application ends. A model download goes on in its container, and the next start finds it."""
    daily_backup: DailyBackup | None = app.state.daily_backup
    proactive: SchedulerService | None = app.state.proactive
    model_downloads: ModelDownloads | None = app.state.model_downloads
    async with anyio.create_task_group() as group:
        if daily_backup is not None:
            group.start_soon(daily_backup.run_forever)
        if proactive is not None:
            group.start_soon(proactive.run_forever)
        if model_downloads is not None:
            group.start_soon(ModelDownloadWatcher(model_downloads, app.state.events).run_forever)
        try:
            async with _job_worker(app):
                yield
        finally:
            group.cancel_scope.cancel()


@asynccontextmanager
async def _job_worker(app: FastAPI) -> AsyncIterator[None]:
    """Runs the job worker while the context is open (startup step 7), when the app has a database and a Worker.

    The worker runs `chat_reply` and `chat_regenerate` with ChatInferenceService, `proactive_message` with
    ProactiveMessageService, `character_draft` with CharacterCreatorService, `story_draft` with StoryDraftService,
    `visual_profile_translate` with VisualProfileTranslationService, `memory_extraction` and `memory_reevaluation` with
    MemoryExtractionService and `summary_checkpoint` with SummaryService. When the Worker has an image runtime, it also
    runs `image_request` with ImageGenerationService and `image_proposal` with ImageProposalDecisionService. It is kept
    in `app.state.scheduler` meanwhile. The speech runtime, when the Worker has one, is in `app.state.speech` for the
    same time, and in `app.state.picture_reader` when it reads pictures too (ADR 0116). A second JobScheduler on the
    same queue, in `app.state.speech_scheduler`, runs `voice_transcription` with it (VoiceTranscriptionService) and
    `voice_synthesis` (VoiceSynthesisService), beside the first (ADR 0094, ADR 0095). With the speech runtime and
    `app.state.voice_model` a reply can be a voice message (SpokenReplies). The first scheduler aborts a stopped run's
    work through the same runtimes (preemption and cancellation). When the Worker has `gpu_states`, the GpuStateFollower
    runs beside it and reports the depth of the same queue, and with `lifecycle_events` it also has
    LifecycleEventRecorder store the orchestrator's events. The portraits that nobody saved and the story drafts are
    removed beside it, a day after they ended (PortraitService.run_forever, StoryDraftService.run_forever). On shutdown
    the running reply keeps its flushed text and stays `streaming` for the next start (recover_interrupted_replies);
    since P06.5 the scheduler aborts the run's generation and releases its lease first.
    """
    worker: Worker | None = app.state.worker
    engine: Engine | None = app.state.engine
    if worker is None or engine is None:
        yield
        return
    async with AsyncExitStack() as stack:
        runtime = await stack.enter_async_context(worker.text_runtime())
        image_runtime: ImageRuntime | None = None
        if worker.image_runtime is not None:
            image_runtime = await stack.enter_async_context(worker.image_runtime())
        speech_runtime: SpeechRuntime | None = None
        if worker.speech_runtime is not None:
            speech_runtime = await stack.enter_async_context(worker.speech_runtime())
        # One service holds the three models, so its client reads the pictures too. The speech doubles of tests do not.
        picture_reader: PictureReader | None = (
            speech_runtime if isinstance(speech_runtime, SpeechServiceRuntime) else None
        )
        reply_source: ReplySource = worker.replies
        template_source: TemplateSource = worker.replies.template
        before_text: Callable[[], Awaitable[None]] | None = None
        if worker.prompting is not None:
            reply_source = worker.prompting.replies
            template_source = worker.prompting.template
            before_text = partial(worker.prompting.observe, runtime)
        speaking_model: VoiceModel | None = app.state.voice_model
        spoken: SpokenReplies | None = None
        if speech_runtime is not None and speaking_model is not None:
            sounds = SpokenMessageService(engine, app.state.media, speaking_model)
            spoken = SpokenReplies(engine, speech_runtime, sounds)
        replies = ChatInferenceService(
            engine,
            runtime,
            app.state.events,
            reply_source,
            extraction=worker.memory,
            summaries=worker.summaries,
            context=worker.context,
            spoken=spoken,
            proposals=image_runtime is not None,
            zone=app.state.settings.zone,
        )
        drafts = CharacterCreatorService(engine, runtime, template=template_source)
        story_drafts = StoryDraftService(engine, runtime, template=template_source)
        memories = MemoryExtractionService(
            engine,
            runtime,
            template=template_source,
            settings=worker.memory,
            events=app.state.events,
            zone=app.state.settings.zone,
        )
        summaries = SummaryService(engine, runtime, template=template_source, settings=worker.summaries)
        proactive_messages = ProactiveMessageService(
            engine, runtime, app.state.events, reply_source, context=worker.context, zone=app.state.settings.zone
        )
        handlers: dict[JobKind, JobHandler] = {
            JobKind.CHAT_REPLY: replies,
            JobKind.CHAT_REGENERATE: replies,
            JobKind.PROACTIVE_MESSAGE: proactive_messages,
            JobKind.CHARACTER_DRAFT: drafts,
            JobKind.STORY_DRAFT: story_drafts,
            JobKind.VISUAL_PROFILE_TRANSLATE: VisualProfileTranslationService(
                engine, runtime, template=template_source
            ),
            JobKind.MEMORY_EXTRACTION: memories,
            JobKind.MEMORY_REEVALUATION: memories,
            JobKind.SUMMARY_CHECKPOINT: summaries,
        }
        if worker.maintenance is not None:
            handlers[JobKind.MAINTENANCE] = worker.maintenance
        if image_runtime is not None:
            handlers[JobKind.IMAGE_REQUEST] = ImageGenerationService(
                engine,
                runtime,
                image_runtime,
                app.state.media,
                app.state.events,
                worker.images,
                reply_source,
                context=worker.context,
                zone=app.state.settings.zone,
            )
            handlers[JobKind.IMAGE_PROPOSAL] = ImageProposalDecisionService(
                engine,
                runtime,
                ImageProposalService(engine, ImageService(engine, app.state.media)),
                app.state.events,
                template=template_source,
                zone=app.state.settings.zone,
            )
        speech_scheduler: JobScheduler | None = None

        def wake_speech() -> None:
            # The run can have queued the sound of its reply.
            if speech_scheduler is not None:
                speech_scheduler.notify()

        queue = JobQueue()
        scheduler = JobScheduler(
            engine,
            queue,
            handlers,
            worker.leases,
            worker.current_mode,
            mode_switch=worker.mode_switch,
            text_runtime=runtime,
            image_runtime=image_runtime,
            launch_levels=worker.launch_levels,
            before_text=before_text,
            after_run=wake_speech,
        )
        if speech_runtime is not None:
            media = app.state.media
            transcriptions = VoiceTranscriptionService(
                engine, speech_runtime, media, app.state.events, queue, ImageService(engine, media, queue)
            )
            speech_scheduler = JobScheduler(
                engine,
                queue,
                {
                    JobKind.VOICE_TRANSCRIPTION: transcriptions,
                    JobKind.VOICE_SYNTHESIS: VoiceSynthesisService(engine, speech_runtime, media, app.state.events),
                },
                worker.leases,
                _no_mode,
                # The reply that waited for the transcript can run now.
                after_run=scheduler.notify,
            )
        async with anyio.create_task_group() as group:
            group.start_soon(scheduler.run_forever)
            group.start_soon(PortraitService(engine, app.state.media).run_forever)
            group.start_soon(story_drafts.run_forever)
            if speech_scheduler is not None:
                group.start_soon(speech_scheduler.run_forever)
            if worker.gpu_states is not None:
                observers: list[Callable[[GpuStatus], object]] = []
                if worker.launch_levels is not None:
                    observers.append(worker.launch_levels.observe)
                if worker.lifecycle_events is not None:
                    observers.append(LifecycleEventRecorder(engine, worker.lifecycle_events).observe)
                follower = GpuStateFollower(
                    worker.gpu_states,
                    app.state.events,
                    lambda: read(engine, queue.depth),
                    on_state=each(*observers) if observers else None,
                )
                group.start_soon(follower.run_forever)
            app.state.scheduler = scheduler
            app.state.speech_scheduler = speech_scheduler
            app.state.speech = speech_runtime
            app.state.picture_reader = picture_reader
            try:
                yield
            finally:
                app.state.scheduler = None
                app.state.speech_scheduler = None
                app.state.speech = None
                app.state.picture_reader = None
                replies.close()
                group.cancel_scope.cancel()


def lan_access(settings: Settings) -> LanAccess | None:
    """The LAN access of ADR 0053, with the HTTPS address of ADR 0093 when it is on, or None when `.env` leaves it
    off."""
    if settings.lan_host is None or settings.lan_key is None:
        return None
    return LanAccess(
        host=settings.lan_host, key=settings.lan_key.get_secret_value(), https_host=settings.lan_https_host
    )


def create_app(
    settings: Settings,
    engine: Engine | None = None,
    control_probe: Callable[[], bool] = probe_control_api,
    worker: Worker | None = None,
    media_store: MediaStore | None = None,
    daily_backup: DailyBackup | None = None,
    backups: BackupService | None = None,
    model_profiles: ModelProfiles | None = None,
    ai_resources: AiResources | None = None,
    proactive: SchedulerService | None = None,
    lan_certificate_folder: Path = DEFAULT_CERTIFICATE_FOLDER,
    model_downloads: ModelDownloads | None = None,
    voice_model: VoiceModel | None = None,
) -> FastAPI:
    """Returns the FastAPI application for the given settings, which it keeps in `app.state.settings`.

    `proactive`, kept in `app.state.proactive`, is evaluated every minute by the lifespan, which also has it queue the
    memories of a chat that went quiet, and publishes its `notification.created` on the app's event hub; tests leave it
    out.

    `model_profiles`, kept in `app.state.model_profiles`, serves the /settings/models routes; without it they answer
    500 `INTERNAL`. `ai_resources`, kept in `app.state.ai_resources`, serves GET /system/resources the same way, and
    `backups`, kept in `app.state.backups`, the /backups routes. `model_downloads`, kept in
    `app.state.model_downloads`, serves the /settings/models/download routes, and the lifespan publishes its
    `model.download` on the app's event hub. `lan_certificate_folder`, kept in
    `app.state.lan_certificate_folder`, is read on each request to the /lan routes, so a certificate made while the
    app runs shows at once. `voice_model`, kept in `app.state.voice_model`, names the speech model that the voices of
    the characters belong to (ADR 0095); without it the choice of a voice answers 500 `INTERNAL`.

    `engine` is the verified and migrated database, kept in `app.state.engine`; without it `/health/ready` answers
    503. `media_store` holds the asset files, in `app.state.media`; by default it is the store at `/data/media`, which
    is touched only when a route writes or reads a file. `control_probe` tells whether the control API answers and may
    be replaced in tests. With `worker` and an `engine`, the application's lifespan runs the job worker; without them
    queued jobs wait. With `daily_backup`, kept in `app.state.daily_backup`, the lifespan also writes the daily
    backup of the data volume; tests leave it out. `app.state.events` is
    the EventHub that `/ws` serves. The OpenAPI document is served at /api/v1/openapi.json. The interactive
    documentation pages are disabled, because they load scripts from a CDN and the application works offline.

    Every request, REST or WebSocket, must name an allowed Host, and a write or a handshake an allowed Origin, or it
    gets 403 `FORBIDDEN_ORIGIN` (docs/security.md). Every answer carries the documented security headers, and an
    unexpected exception becomes a generic 500 `INTERNAL`.
    """
    app = FastAPI(
        title="Lyrveil",
        version=__version__,
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=None,
        redoc_url=None,
        lifespan=_lifespan,
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.control_probe = control_probe
    app.state.boot_id = str(uuid.uuid4())
    app.state.events = EventHub(app.state.boot_id)
    app.state.worker = worker
    app.state.daily_backup = daily_backup
    app.state.backups = backups
    app.state.scheduler = None
    app.state.speech_scheduler = None
    app.state.speech = None
    app.state.picture_reader = None
    app.state.proactive = proactive
    if proactive is not None:
        proactive.publish_to(app.state.events)
    app.state.model_profiles = model_profiles
    app.state.model_downloads = model_downloads
    app.state.ai_resources = ai_resources
    app.state.lan_certificate_folder = lan_certificate_folder
    app.state.voice_model = voice_model
    app.state.media = media_store if media_store is not None else MediaStore(DEFAULT_MEDIA_ROOT)
    app.include_router(health.router, prefix=API_PREFIX)
    app.include_router(characters.router, prefix=API_PREFIX)
    app.include_router(assets.router, prefix=API_PREFIX)
    app.include_router(scenarios.router, prefix=API_PREFIX)
    app.include_router(personas.router, prefix=API_PREFIX)
    app.include_router(lore.router, prefix=API_PREFIX)
    app.include_router(conversations.router, prefix=API_PREFIX)
    app.include_router(messages.router, prefix=API_PREFIX)
    app.include_router(memories.router, prefix=API_PREFIX)
    app.include_router(diagnostics.router, prefix=API_PREFIX)
    app.include_router(images.router, prefix=API_PREFIX)
    app.include_router(jobs.router, prefix=API_PREFIX)
    app.include_router(lan.router, prefix=API_PREFIX)
    app.include_router(notifications.router, prefix=API_PREFIX)
    app.include_router(model_settings.router, prefix=API_PREFIX)
    app.include_router(model_downloads_api.router, prefix=API_PREFIX)
    app.include_router(system.router, prefix=API_PREFIX)
    app.include_router(backups_api.router, prefix=API_PREFIX)
    app.include_router(voice.router, prefix=API_PREFIX)
    app.include_router(look.router, prefix=API_PREFIX)
    app.include_router(ai_card.router, prefix=API_PREFIX)
    app.include_router(events.router)
    app.include_router(media.router)
    headers = documented_headers(settings.http_port)
    app.add_exception_handler(DomainError, domain_error_handler)
    app.add_exception_handler(Exception, internal_error_handler(headers))
    # The middleware added last runs first: the headers wrap the Host and Origin refusals too.
    app.add_middleware(
        LocalOnlyMiddleware,
        hosts=(*settings.allowed_hosts, INTERNAL_HOST),
        origins=settings.allowed_origins,
        lan=lan_access(settings),
    )
    app.add_middleware(SecurityHeadersMiddleware, headers=headers)
    return app


def main() -> int:
    """Starts the backend and returns the process exit status.

    Returns 78 with a message on stderr naming each invalid setting, before logging or the server starts. Then opens
    the database, verifies WAL and FTS5, makes a backup when a migration is pending (ADR 0102), applies the
    migrations, marks the replies a restart cut `interrupted` or lets them begin again (recover_interrupted_replies),
    requeues or fails the other jobs it interrupted (JobQueue.recover_interrupted), marks failed the voice notes that no
    job transcribes any more (recover_notes) and the sounds that no job makes any more (recover_sounds), and resumes a
    queue that a drain paused before the last stop; if that fails it logs `DB_CAPABILITY_MISSING`, `migration_refused`
    (with a message on stderr that says what to do) or `database_unavailable`, and returns 69, so the backend never
    becomes ready on a database it cannot trust. Otherwise
    empties the media staging folder, removes the avatars that the card imports of ADR 0047 left staged (ADR 0073) and
    the sounds that no voice message names (ADR 0094), writes the launch file of the active text profile when none
    exists (a failure is logged and does not stop the start), and serves on port 8000 with a single worker, which the
    in-process WebSocket hub and job worker require, until the server stops, and returns 0. The job worker streams
    replies from KoboldCpp and draws images with ComfyUI under leases of the control API, asking it for the GPU mode
    its queue needs, publishing each GPU state it reports and storing the orchestrator's events, and DailyBackup
    writes one backup of /data a day while
    the backend is idle, and SchedulerService evaluates the proactive rules and looks for a quiet chat every minute.
    The access log is off, because request paths and queries can carry user text.
    """
    try:
        settings = load_settings()
    except SettingsError as error:
        print(f"lyrveil: {error}", file=sys.stderr)
        return EXIT_INVALID_SETTINGS
    configure_logging(settings.log_level)
    logger = get_logger(__name__)
    logger.info("backend_starting")
    backups = BackupService(DATA_ROOT)
    try:
        engine = create_database_engine(DATABASE_PATH)
        verify_capabilities(engine)
        back_up_before_migration(engine, backups)
        upgrade_to_head(engine)
        # Startup step 5 (docs/backend.md): no worker runs yet, so every `running` job was interrupted by a restart.
        # The replies go first, because they end their own jobs instead of queuing them again.
        queue = JobQueue()
        recover_interrupted_replies(engine, queue)
        recover_interrupted_jobs(engine, queue)
        recover_notes(engine, queue)
        recover_sounds(engine, queue)
        # A drain before the last stop paused the queue (docs/gpu-orchestration.md, Safe shutdown): a start resumes it.
        if read(engine, queue.paused):
            resume_queue(engine, queue)
            logger.info("job_queue_resumed")
    except DatabaseCapabilityError as error:
        logger.error("database_capability_missing", error_code=error.code)
        return EXIT_DATABASE_UNAVAILABLE
    except MigrationRefusedError as error:
        print(f"lyrveil: {error}", file=sys.stderr)
        logger.error("migration_refused", exc_info=True)
        return EXIT_DATABASE_UNAVAILABLE
    except (SQLAlchemyError, OSError):
        logger.error("database_unavailable", exc_info=True)
        return EXIT_DATABASE_UNAVAILABLE
    # Startup step 4 (docs/backend.md): no write is in flight yet, so whatever sits in the staging folder was cut.
    # A failure here is logged and does not stop the start; the files are only wasted space.
    media_store = MediaStore(MEDIA_ROOT)
    try:
        media_store.clear_staging()
    except OSError:
        logger.warning("media_staging_cleanup_failed", exc_info=True)
    # ADR 0073: the card imports are gone, and so go the avatars their unsaved imports staged. Best effort, logged.
    if media_store.remove_legacy_import_staging():
        logger.info("legacy_import_staging_removed")
    # ADR 0063: a delete is definitive now; the chats the old soft delete left are purged before the worker starts. A
    # failure is logged and tried again at the next start.
    try:
        erasure = Erasure(engine, media_store, backups.folder)
        purged = ConversationService(engine, erasure=erasure).purge_leftovers()
        if purged:
            logger.info("deleted_conversations_purged", conversation_count=purged)
    except (SQLAlchemyError, OSError):
        logger.warning("deleted_conversations_purge_failed", exc_info=True)
    # ADR 0094: a stop between a sound and its row, or a backup made in that moment, leaves a file that nobody can play
    # or delete. No upload is in flight yet. A failure is logged and tried again at the next start.
    try:
        orphans = VoiceClipService(engine, media_store).remove_orphans()
        if orphans:
            logger.info("orphan_voice_files_removed", file_count=orphans)
    except (MediaPathError, SQLAlchemyError, OSError):
        logger.warning("orphan_voice_files_not_removed", exc_info=True)
    orchestrator = OrchestratorClient(settings.control_token)
    launch_levels: LaunchLevels | None = None
    model_profiles: ModelProfiles | None = None
    model_downloads: ModelDownloads | None = None
    speaking_model: VoiceModel | None = None
    try:
        catalog = load_catalog(CATALOG_PATH)
    except CatalogError:
        # The image ships the catalog, so this is a broken build: replies still work, at a level that never drops,
        # and the model settings routes answer 500.
        logger.error("launch_levels_unavailable", error_code="CATALOG_INVALID")
    else:
        speaking_model = voice_model(catalog)
        launch_levels = LaunchLevels(catalog, LAUNCH_FILE)
        model_profiles = ModelProfiles(engine, catalog, machine_tier(), ModelFiles(DEFAULT_MODELS_ROOT), LAUNCH_FILE)
        model_downloads = ModelDownloads(
            engine,
            catalog,
            model_profiles.tier,
            DEFAULT_MODELS_ROOT,
            orchestrator,
            DOWNLOADS_FOLDER,
            launch_settings=model_profiles.launch_settings,
            needed=lambda connection: {
                model_profiles.active_text_id(connection),
                model_profiles.active_image_id(connection),
            },
        )
        # The text runtime cannot start without a launch file: a first start writes the active profile's.
        try:
            model_profiles.ensure_launch_file()
        except (OSError, SQLAlchemyError):
            logger.warning("launch_file_not_written", exc_info=True)
    # Nor can the image runtime, whose file holds no profile, so it is written even without a catalog (ADR 0056). A
    # failure is logged and does not stop the start: an image job then fails with IMAGE_LOAD_FAILED.
    try:
        if ensure_image_launch_file(IMAGE_LAUNCH_FILE):
            logger.info("image_launch_file_written")
    except OSError:
        logger.warning("image_launch_file_not_written", exc_info=True)
    # Docker refuses to start the text runtime without this folder, which setup also makes. A failure is logged, and
    # the text model then cannot load until the folder exists.
    try:
        if ensure_cache_folder(CUDA_CACHE_FOLDER):
            logger.info("cuda_cache_folder_created")
    except OSError:
        logger.warning("cuda_cache_folder_not_created", exc_info=True)
    worker = Worker(
        text_runtime=KoboldCppRuntime,
        leases=orchestrator,
        mode_switch=orchestrator,
        gpu_states=orchestrator,
        lifecycle_events=orchestrator,
        launch_levels=launch_levels,
        maintenance=None if model_profiles is None else ModelMaintenance(model_profiles, orchestrator),
        image_runtime=ComfyUiRuntime,
        speech_runtime=SpeechServiceRuntime,
        images=ImageSettings() if model_profiles is None else model_profiles.image_settings,
        prompting=None
        if model_profiles is None
        else ActivePrompting(
            ReplySettings(), model_profiles.launch_settings, model_profiles.template_of, model_profiles.loaded_template
        ),
    )
    daily_backup = DailyBackup(backups, settings.zone)
    uvicorn.run(
        create_app(
            settings,
            engine,
            worker=worker,
            media_store=media_store,
            daily_backup=daily_backup,
            backups=backups,
            model_profiles=model_profiles,
            ai_resources=AiResources(engine, orchestrator, model_profiles),
            proactive=SchedulerService(
                engine,
                settings.zone,
                extraction=worker.memory,
                text_ready=lambda: text_model_ready(orchestrator),
            ),
            model_downloads=model_downloads,
            voice_model=speaking_model,
        ),
        host=LISTEN_HOST,
        port=LISTEN_PORT,
        log_config=None,
        access_log=False,
        server_header=False,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
