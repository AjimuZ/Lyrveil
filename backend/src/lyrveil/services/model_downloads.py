"""ModelDownloads: the download of catalog models from the app, and the watcher that tells the screens how far it is.

ADR 0107 and docs/operations.md (Downloads from the app). The backend has no route to the Internet. It writes a request
that holds identifiers only (lyrveil.orchestration.download_files), asks the orchestrator to start the container that
downloads, and reads the progress which that container writes in the models volume.

One download is open at a time, and the request file is its record:

- Each start of the container gets a request with a new identifier, so the progress of an earlier start is never taken
  for the present one. The container is stopped first: Docker does nothing for a start of a container that still runs.
- A pause stops the container, then marks the request. When the backend stops between the two, the download shows as
  interrupted, which can be resumed as well.
- A download that nobody paused and whose container does not run is interrupted: the computer or Docker restarted. It
  goes on only when the user asks.
- A cancel asks the container to delete what the download left. It always ends the record, also when the container could
  not delete, since the bytes that stay are shown with their profile and a new download goes on from them.

Only `look`, which the watcher calls, and the commands change the state, one at a time under a lock. What a screen
reads is the last state, so a read never waits for Docker. Every method that is not a property blocks: call it from a
worker thread.
"""

import time
import uuid
from collections import deque
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from types import MappingProxyType
from typing import Any, Literal, Protocol

import anyio
from anyio import to_thread
from sqlalchemy import Connection, Engine

from lyrveil.catalog import (
    Catalog,
    CatalogProfile,
    ImageProfile,
    SpeechProfile,
    TextProfile,
    Tier,
    VisionProfile,
    stored_files,
)
from lyrveil.domain.errors import ConflictError, DomainError, NotFoundError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import get_logger
from lyrveil.model_files import ModelFiles
from lyrveil.orchestration.client import DownloaderMissingError, DownloaderState, OrchestratorUnavailableError
from lyrveil.orchestration.download_files import (
    DownloadProgress,
    DownloadRequest,
    FailureCode,
    read_progress,
    read_request,
    remove_request,
    write_request,
)
from lyrveil.persistence.settings import MODELS_ACCEPTED_LICENSES, get_value, set_value
from lyrveil.ports.events import MODEL_DOWNLOAD, EventPublisher
from lyrveil.services.model_profiles import ProfileUnavailableError, catalog_state

# What the tool adds to the name of a file that is not whole yet (lyrveil.tools.models).
PART_SUFFIX = ".part"
# A download leaves this much of Docker's disk free, because the chats and the database are on the same disk.
SPACE_RESERVE_BYTES = 1024**3
# A container that works writes about once a second. After this long without news, the orchestrator is asked whether it
# still runs: a slow server also makes it silent.
STALE_AFTER_S = 3.0
# The speed is the mean of these last seconds, and is told once it has SPEED_MINIMUM_S of them.
SPEED_WINDOW_S = 10.0
SPEED_MINIMUM_S = 3.0
_GIGABYTE = 1024**3
# How the watcher works: it looks this often while a download is at work, tells a change of the numbers alone no more
# often than PUBLISH_INTERVAL_S, so that hours of download do not fill the replay buffer of the event hub, and waits
# RETRY_S after an unexpected error.
LOOK_INTERVAL_S = 1.0
PUBLISH_INTERVAL_S = 2.0
RETRY_S = 5.0

DownloadState = Literal[
    "starting", "downloading", "checking", "paused", "interrupted", "failed", "cancelling", "completed", "cancelled"
]
# The two states that only the event carries: the download is not open any more.
ENDED: frozenset[str] = frozenset({"completed", "cancelled"})
# The states that nothing but the user changes.
_WAITING_FOR_THE_USER: frozenset[str] = frozenset({"paused", "interrupted", "failed"}) | ENDED

# The exit statuses of the tool (docs/operations.md, Scripts) that say why it ended, for a run that could not write it,
# such as on a full disk. Any other status is that of a container that was stopped.
_EXIT_CODES: Mapping[int, FailureCode] = MappingProxyType({1: "DOWNLOAD_FAILED", 2: "NO_SPACE", 4: "WRONG_FILE"})
_DETAILS: Mapping[FailureCode, str] = MappingProxyType(
    {
        "NO_INTERNET": "Non c'è connessione a Internet, oppure si è interrotta. Quello che è già arrivato resta: "
        "riprova quando la connessione è tornata.",
        "SERVER_ERROR": "Il sito dei modelli ha risposto con un errore. Quello che è già arrivato resta: riprova più "
        "tardi.",
        "REDIRECT_REFUSED": "Il sito dei modelli ha rimandato a un indirizzo che Lyrveil non accetta, quindi il "
        "download è stato fermato. Quello che è già arrivato resta: riprova più tardi.",
        "CERTIFICATE_REFUSED": "Il certificato del sito dei modelli non è valido. Può dipendere da un antivirus o da "
        "una rete che controlla le connessioni sicure. Quello che è già arrivato resta.",
        "WRONG_FILE": "Il file arrivato non è quello atteso ed è stato eliminato. Riprova.",
        "NO_SPACE": "Nel disco di Docker non c'è abbastanza spazio. Libera spazio e riprova.",
        "UNKNOWN_PROFILE": "Il programma che scarica i modelli è di un'altra versione e non conosce questo modello. "
        "Esegui setup.cmd e riprova.",
        "BUSY": "Un comando di PowerShell sta già lavorando sui modelli. Aspetta che finisca e riprova.",
        "DOWNLOAD_FAILED": "Il download non è riuscito. Riprova.",
    }
)
_UNAVAILABLE = "Lyrveil non riesce a comandare il programma che scarica i modelli. Riprova tra poco."
_MISSING = (
    "Questa installazione non ha ancora il programma che scarica i modelli. Esegui setup.cmd una volta e riprova."
)
_NOT_OPEN = "Non c'è nessun download aperto."

logger = get_logger(__name__)


class DownloadOpenError(DomainError):
    """Another download is open, also a paused or a failed one (409 `DOWNLOAD_OPEN`). Nothing was changed."""

    code = "DOWNLOAD_OPEN"
    status = 409


class LicenseNotAcceptedError(DomainError):
    """The request does not say that the user accepted the licenses (422 `LICENSE_NOT_ACCEPTED`)."""

    code = "LICENSE_NOT_ACCEPTED"
    status = 422


class InsufficientSpaceError(DomainError):
    """Docker's disk has no room for what is missing (409 `INSUFFICIENT_SPACE`). Nothing was changed."""

    code = "INSUFFICIENT_SPACE"
    status = 409


class NoDownloaderError(DomainError):
    """The installation has no download container yet: setup creates it (409 `DOWNLOADER_MISSING`)."""

    code = "DOWNLOADER_MISSING"
    status = 409


class DownloaderUnavailableError(DomainError):
    """The control API, or Docker behind it, did not answer (503 `ORCHESTRATOR_UNAVAILABLE`)."""

    code = "ORCHESTRATOR_UNAVAILABLE"
    status = 503


class DownloadContainer(Protocol):
    """The calls of OrchestratorClient that a download needs. They block."""

    def downloader(self) -> DownloaderState: ...
    def start_downloader(self) -> None: ...
    def stop_downloader(self) -> None: ...
    def recover(self) -> bool: ...


def _utc_now() -> datetime:
    return datetime.now(UTC)


def _gigabytes(size: int) -> str:
    return f"{size / _GIGABYTE:.1f}".replace(".", ",") + " GB"


def _size(profile: CatalogProfile) -> int:
    return sum(item.bytes for item in stored_files(profile))


def _kind(profile: CatalogProfile) -> str:
    if isinstance(profile, TextProfile):
        return "text"
    if isinstance(profile, ImageProfile):
        return "image"
    return "speech" if isinstance(profile, SpeechProfile) else "vision"


class ModelDownloads:
    """The downloads of `catalog` for a machine of `tier`, into the models volume, which the backend sees read-only at
    `models_root`, with the request in `folder` of the data volume.

    `container` starts and stops what downloads. `launch_settings` returns the values of the text runtime's launch
    file: a finished download of the profile it names lets the text runtime try again at once. `needed` returns the
    identifiers of the profiles that a new chat uses, which the app offers first. `clock` returns the
    aware current time and `timer` seconds that only grow; tests replace both.
    """

    def __init__(
        self,
        engine: Engine,
        catalog: Catalog,
        tier: Tier,
        models_root: Path,
        container: DownloadContainer,
        folder: Path,
        *,
        launch_settings: Callable[[], Mapping[str, str] | None],
        needed: Callable[[Connection], Collection[str]],
        clock: Callable[[], datetime] = _utc_now,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        self._engine = engine
        self._profiles = {profile.id: profile for profile in catalog.profiles}
        # The speech profiles and the vision profile are optional, so none is a default (ADR 0092, ADR 0116).
        self._defaults = {
            catalog.default_text(tier).id,
            catalog.default_image(tier, "anime").id,
            catalog.default_image(tier, "realistic").id,
        }
        self._tier = tier
        self._models_root = models_root
        self._files = ModelFiles(models_root)
        self._container = container
        self._folder = folder
        self._launch_settings = launch_settings
        self._needed = needed
        self._clock = clock
        self._timer = timer
        self._lock = Lock()
        self._request: DownloadRequest | None = None
        # What is known of the present start of the container: its last word, whether it runs (None: not known yet), and
        # its exit status once it ended.
        self._progress: DownloadProgress | None = None
        self._running: bool | None = None
        self._exit_code: int | None = None
        # When the last word and the last answer of the orchestrator came, and the readings behind the speed.
        self._told_at = self._asked_at = float("-inf")
        self._readings: deque[tuple[float, int]] = deque()
        self._view: dict[str, Any] | None = None
        stored = self._stored_request()
        if stored is not None:
            self._follow(stored, running=None)

    @property
    def view(self) -> dict[str, Any] | None:
        """The download as the event `model.download` tells it: the open one, the one that ended last, or None."""
        return self._view

    @property
    def settled(self) -> bool:
        """True while only the user can change the state, so there is nothing to look for."""
        view = self._view
        return view is None or view["state"] in _WAITING_FOR_THE_USER

    # Reading.

    def overview(self) -> dict[str, Any]:
        """Returns what GET /settings/models/download answers: the open download or None, the bytes a download may use,
        and every profile of the catalog with its state, its license and what of it is there already."""
        view = self._view
        accepted, needed = read(
            self._engine, lambda connection: (self._accepted_licenses(connection), self._needed(connection))
        )
        return {
            "download": None if view is None or view["state"] in ENDED else view,
            "available_bytes": self._available_bytes(),
            "profiles": [self._entry(profile, accepted, needed) for profile in self._profiles.values()],
        }

    def _entry(
        self, profile: CatalogProfile, accepted: Sequence[Mapping[str, Any]], needed: Collection[str]
    ) -> dict[str, Any]:
        return {
            "id": profile.id,
            "kind": _kind(profile),
            "task": profile.task if isinstance(profile, SpeechProfile) else None,
            "display_name": profile.display_name,
            "state": catalog_state(self._files, profile),
            "bytes": _size(profile),
            "present_bytes": self._present_bytes(profile),
            "license": profile.license,
            "license_url": profile.license_url,
            "license_accepted_on": next(
                (item.get("accepted_on") for item in accepted if self._same_license(item, profile)), None
            ),
            "default": profile.id in self._defaults,
            "runs_here": self._runs_here(profile),
            "needed": profile.id in needed,
        }

    def _runs_here(self, profile: CatalogProfile) -> bool:
        return isinstance(profile, SpeechProfile | VisionProfile) or self._tier in profile.runs_on

    def _present_bytes(self, profile: CatalogProfile) -> int:
        """Returns the bytes of `profile` that a download need not fetch: its finished files and its unfinished ones."""
        present = 0
        for item in stored_files(profile):
            if self._files.stored_size(item.path) == item.bytes:
                present += item.bytes
            else:
                present += min(self._files.stored_size(f"{item.path}{PART_SUFFIX}") or 0, item.bytes)
        return present

    def _available_bytes(self) -> int | None:
        free = self._files.free_bytes()
        return None if free is None else max(free - SPACE_RESERVE_BYTES, 0)

    # The user's commands. Each leaves the new state in `view`.

    def start(self, profile_ids: Sequence[str], accept_licenses: bool) -> None:
        """Records the accepted licenses, opens a download of the profiles that are not there yet, in the given order,
        and starts it.

        Raises, opening nothing: NotFoundError for an identifier that is not of the catalog, ProfileUnavailableError
        for a profile that needs a larger machine, LicenseNotAcceptedError, DownloadOpenError while a download is open,
        ConflictError when every profile is there, InsufficientSpaceError, and NoDownloaderError. Raises
        DownloaderUnavailableError when the orchestrator or Docker does not answer: the download is then open when the
        failure came at the start of the container, and can be resumed or cancelled.
        """
        chosen = [self._offered(profile_id) for profile_id in dict.fromkeys(profile_ids)]
        if not accept_licenses:
            raise LicenseNotAcceptedError("Per scaricare un modello bisogna accettare la sua licenza.")
        with self._lock:
            self._look()
            if self._request is not None:
                raise DownloadOpenError("C'è già un download aperto. Aspetta che finisca, oppure annullalo.")
            missing = [profile for profile in chosen if catalog_state(self._files, profile) != "verified"]
            if not missing:
                raise ConflictError("I modelli scelti sono già scaricati.")
            self._check_space(missing)
            write(self._engine, lambda connection: self._accept_licenses(connection, missing))
            self._launch(DownloadRequest(str(uuid.uuid4()), "download", tuple(profile.id for profile in missing)))
        logger.info("model_download_started", profile_count=len(missing))

    def pause(self) -> None:
        """Stops the container and keeps what arrived. Nothing happens to a download that is paused or that failed, nor
        to one that ended while it was being stopped. Raises ConflictError when none is open or it is being cancelled,
        and NoDownloaderError or DownloaderUnavailableError when the container could not be stopped."""
        with self._lock:
            request = self._open_request()
            if request.paused or self._view_state() == "failed":
                return
            self._command(self._container.stop_downloader)
            self._running = False
            self._read_progress()
            if not self._is_over():
                paused = replace(request, paused=True)
                write_request(self._folder, paused)
                self._request = paused
                logger.info("model_download_paused")
            self._look()

    def resume(self) -> None:
        """Starts the container again for what is missing, after a pause, an interruption or a failure. Nothing happens
        to a download that is at work. Raises ConflictError as `pause`, InsufficientSpaceError and NoDownloaderError
        with the state as it was, and DownloaderUnavailableError as `start`."""
        with self._lock:
            request = self._open_request()
            if self._view_state() not in _WAITING_FOR_THE_USER:
                return
            # The disk may have filled up meanwhile, and the tool does not know what the chats need.
            self._check_space([self._profiles[profile_id] for profile_id in request.profile_ids])
            self._launch(replace(request, id=str(uuid.uuid4()), paused=False))
        logger.info("model_download_resumed")

    def cancel(self) -> None:
        """Closes the open download and has the container delete what it left: the unfinished files, and the finished
        ones of a profile that is not whole. A profile that is whole stays. Nothing happens to a download that is being
        cancelled. Raises ConflictError when none is open, and DownloaderUnavailableError as `start`. Without a download
        container the record is closed at once."""
        with self._lock:
            self._look()
            request = self._request
            if request is None:
                raise ConflictError(_NOT_OPEN)
            if request.action == "discard":
                return
            try:
                self._launch(DownloadRequest(str(uuid.uuid4()), "discard", request.profile_ids))
            except NoDownloaderError:
                self._close("cancelled")
        logger.info("model_download_cancelled")

    def _offered(self, profile_id: str) -> CatalogProfile:
        profile = self._profiles.get(profile_id)
        if profile is None:
            raise NotFoundError(f"Il catalogo non ha un modello {profile_id}.")
        if not self._runs_here(profile):
            raise ProfileUnavailableError(
                f"Il profilo {profile_id} richiede una macchina con almeno 20 GiB di memoria per Docker."
            )
        return profile

    def _check_space(self, profiles: Sequence[CatalogProfile]) -> None:
        required = sum(_size(profile) - self._present_bytes(profile) for profile in profiles)
        available = self._available_bytes()
        if available is not None and required > available:
            raise InsufficientSpaceError(
                f"Servono {_gigabytes(required)}, ma nel disco di Docker Lyrveil può usarne {_gigabytes(available)}. "
                "Libera spazio e riprova."
            )

    def _open_request(self) -> DownloadRequest:
        """Returns the open request after a look, or raises ConflictError when there is none or it is being
        cancelled."""
        self._look()
        if self._request is None:
            raise ConflictError(_NOT_OPEN)
        if self._request.action == "discard":
            raise ConflictError("Il download è già in annullamento.")
        return self._request

    @staticmethod
    def _command(call: Callable[[], None]) -> None:
        try:
            call()
        except DownloaderMissingError:
            raise NoDownloaderError(_MISSING) from None
        except OrchestratorUnavailableError:
            raise DownloaderUnavailableError(_UNAVAILABLE) from None

    def _launch(self, request: DownloadRequest) -> None:
        """Makes `request` the open one and starts the container for it. The caller holds the lock.

        When the container does not exist, or could not be stopped first, the state is as before. When its start got no
        answer the request stays open, because Docker may still start it, and the next look finds out.
        """
        before = self._request
        self._command(self._container.stop_downloader)
        write_request(self._folder, request)
        self._follow(request, running=None)
        try:
            self._command(self._container.start_downloader)
        except NoDownloaderError:
            if before is None:
                remove_request(self._folder)
                self._request = self._view = None
            else:
                write_request(self._folder, before)
                self._follow(before, running=False)
            raise
        self._running = True
        self._asked_at = self._timer()

    # Following the container.

    def look(self) -> dict[str, Any] | None:
        """Reads how far the download is, closes it when it ended, and returns the new `view`. Returns the present one
        at once while a command is at work, which changes it by itself."""
        if not self._lock.acquire(blocking=False):
            return self._view
        try:
            self._look()
        finally:
            self._lock.release()
        return self._view

    def _stored_request(self) -> DownloadRequest | None:
        """Returns the request that the last run of the backend left, without the profiles that the catalog does not
        have any more, or None when nothing of it is left."""
        stored = read_request(self._folder)
        if stored is None:
            return None
        known = tuple(profile_id for profile_id in stored.profile_ids if profile_id in self._profiles)
        return replace(stored, profile_ids=known) if known else None

    def _follow(self, request: DownloadRequest, *, running: bool | None) -> None:
        """Forgets what was known of an earlier start of the container and describes `request`."""
        self._request = request
        self._running = running
        self._progress = self._exit_code = None
        self._told_at = self._asked_at = float("-inf")
        self._readings.clear()
        self._read_progress()
        self._view = self._describe()

    def _look(self) -> None:
        # As look; the caller holds the lock.
        if self._request is None:
            return
        if self._read_progress() and not self._is_over():
            self._running = True
        if not self._request.paused and not self._is_over() and self._is_stale():
            self._ask()
            if self._running is False:
                # The last word may have come between the reading above and the end of the container.
                self._read_progress()
        ending = self._ending()
        if ending is not None:
            self._close(ending)
            return
        self._note_speed()
        self._view = self._describe()

    def _read_progress(self) -> bool:
        """Reads the last word of the container, and returns whether it follows another one of the same start: the
        container then wrote it since the reading before."""
        assert self._request is not None
        progress, before = read_progress(self._models_root, self._request.id), self._progress
        if progress is None or progress == before:
            return False
        self._progress = progress
        self._told_at = self._timer()
        return before is not None

    def _is_over(self) -> bool:
        return self._progress is not None and self._progress.state != "running"

    def _is_stale(self) -> bool:
        last = self._asked_at if self._running is None else max(self._asked_at, self._told_at)
        return self._running is not False and self._timer() - last >= STALE_AFTER_S

    def _ask(self) -> None:
        """Asks the orchestrator whether the container runs. Without an answer, what was known stays."""
        # Without a sign that this start took place, the exit status is that of an earlier download.
        started = self._running is True or self._progress is not None
        try:
            state = self._container.downloader()
            self._running, self._exit_code = state.running, state.exit_code if started else None
        except DownloaderMissingError:
            self._running, self._exit_code = False, None
        except OrchestratorUnavailableError:
            pass
        self._asked_at = self._timer()

    def _ending(self) -> Literal["completed", "cancelled"] | None:
        assert self._request is not None
        if self._request.action == "discard":
            return "cancelled" if self._is_over() or self._running is False else None
        completed = self._progress is not None and self._progress.state == "completed"
        return "completed" if completed else None

    def _close(self, ending: Literal["completed", "cancelled"]) -> None:
        """Ends the record of the open download. The view keeps its last state, for the event."""
        request = self._request
        assert request is not None
        remove_request(self._folder)
        self._view = self._describe(ending)
        self._request = None
        logger.info("model_download_ended", state=ending)
        settings = self._launch_settings() if ending == "completed" else None
        if settings is not None and settings.get("MODEL_PROFILE") in request.profile_ids:
            # The text runtime may have given up for want of this file. In any other state nothing happens, and without
            # an answer the orchestrator tries again by itself.
            try:
                self._container.recover()
            except OrchestratorUnavailableError:
                logger.warning("model_download_recover_failed")

    # Describing.

    def _view_state(self) -> str | None:
        return None if self._view is None else str(self._view["state"])

    def _state(self) -> DownloadState:
        assert self._request is not None
        if self._request.action == "discard":
            return "cancelling"
        if self._request.paused:
            return "paused"
        if self._failure() is not None:
            return "failed"
        if self._running is False:
            return "interrupted"
        if self._running is None or self._progress is None:
            return "starting"
        states = {profile.state for profile in self._progress.profiles}
        return "checking" if "checking" in states and "downloading" not in states else "downloading"

    def _failure(self) -> FailureCode | None:
        if self._progress is not None and self._progress.state == "failed":
            return self._progress.error or "DOWNLOAD_FAILED"
        if self._running is False and self._exit_code is not None:
            return _EXIT_CODES.get(self._exit_code)
        return None

    def _detail(self, failure: FailureCode) -> str:
        progress = self._progress
        if (
            failure == "NO_SPACE"
            and progress is not None
            and progress.required_bytes
            and progress.free_bytes is not None
        ):
            return (
                f"Servono ancora {_gigabytes(progress.required_bytes)}, ma nel disco di Docker sono liberi "
                f"{_gigabytes(progress.free_bytes)}. Libera spazio e riprova."
            )
        return _DETAILS[failure]

    def _describe(self, ending: Literal["completed", "cancelled"] | None = None) -> dict[str, Any]:
        """Returns the open download as `view` tells it. A profile that the container said nothing about has what the
        volume holds."""
        assert self._request is not None
        state: DownloadState = ending or self._state()
        told = {} if self._progress is None else {profile.id: profile for profile in self._progress.profiles}
        profiles: list[dict[str, Any]] = []
        for profile_id in self._request.profile_ids:
            profile = self._profiles[profile_id]
            total, last = _size(profile), told.get(profile_id)
            if last is not None:
                profile_state, done = last.state, min(last.done_bytes, total)
            else:
                there = catalog_state(self._files, profile) == "verified"
                profile_state, done = "ready" if there else "waiting", self._present_bytes(profile)
            profiles.append(
                {
                    "id": profile_id,
                    "display_name": profile.display_name,
                    "state": profile_state,
                    "done_bytes": done,
                    "total_bytes": total,
                }
            )
        done_bytes, total_bytes = (sum(item[key] for item in profiles) for key in ("done_bytes", "total_bytes"))
        speed = self._speed() if state == "downloading" else None
        failure = self._failure() if state == "failed" else None
        return {
            "state": state,
            "profiles": profiles,
            "done_bytes": done_bytes,
            "total_bytes": total_bytes,
            "bytes_per_second": speed,
            "seconds_left": None if not speed else (total_bytes - done_bytes) // speed,
            "error": None if failure is None else {"code": failure, "detail": self._detail(failure)},
        }

    def _note_speed(self) -> None:
        """Adds a reading for the speed, also when nothing arrived, so a connection that hangs slows it down. A change
        of state starts again: a file found whole, or the start of an unfinished one, is not speed."""
        progress = self._progress
        if progress is None or self._view is None:
            return
        states = [profile.state for profile in progress.profiles]
        shown = {item["id"]: item["state"] for item in self._view["profiles"]}
        done = sum(profile.done_bytes for profile in progress.profiles)
        now = self._timer()
        if states != [shown.get(profile.id) for profile in progress.profiles] or (
            self._readings and done < self._readings[-1][1]
        ):
            self._readings.clear()
        self._readings.append((now, done))
        while now - self._readings[0][0] > SPEED_WINDOW_S:
            self._readings.popleft()

    def _speed(self) -> int | None:
        if not self._readings:
            return None
        (first_at, first), (last_at, last) = self._readings[0], self._readings[-1]
        elapsed = last_at - first_at
        return None if elapsed < SPEED_MINIMUM_S else int((last - first) / elapsed)

    # The accepted licenses.

    @staticmethod
    def _same_license(stored: Mapping[str, Any], profile: CatalogProfile) -> bool:
        return (stored.get("profile_id"), stored.get("license"), stored.get("license_url")) == (
            profile.id,
            profile.license,
            profile.license_url,
        )

    @staticmethod
    def _accepted_licenses(connection: Connection) -> list[dict[str, Any]]:
        stored = get_value(connection, MODELS_ACCEPTED_LICENSES)
        return [item for item in stored if isinstance(item, dict)] if isinstance(stored, list) else []

    def _accept_licenses(self, connection: Connection, profiles: Sequence[CatalogProfile]) -> None:
        """Records the day on which the user accepted the license of each profile, unless the same license of the same
        profile was accepted before."""
        accepted = self._accepted_licenses(connection)
        now = to_utc_text(self._clock())
        for profile in profiles:
            if not any(self._same_license(item, profile) for item in accepted):
                accepted.append(
                    {
                        "profile_id": profile.id,
                        "license": profile.license,
                        "license_url": profile.license_url,
                        "accepted_on": now[:10],
                    }
                )
        set_value(connection, MODELS_ACCEPTED_LICENSES, accepted, now)


class ModelDownloadWatcher:
    """Publishes the view of `downloads` as `model.download` on `events` whenever it changes, and looks for changes
    while a download is at work. The event's data is `{"download": view}`, with null when no download is open."""

    def __init__(
        self,
        downloads: ModelDownloads,
        events: EventPublisher,
        *,
        look_interval_s: float = LOOK_INTERVAL_S,
        publish_interval_s: float = PUBLISH_INTERVAL_S,
        timer: Callable[[], float] = time.monotonic,
    ) -> None:
        self._downloads = downloads
        self._events = events
        self._look_interval_s = look_interval_s
        self._publish_interval_s = publish_interval_s
        self._timer = timer
        self._published: dict[str, Any] | None = None
        self._published_at = float("-inf")

    async def run_forever(self) -> None:
        """Watches until cancelled. An unexpected error is logged, and the next look waits RETRY_S."""
        while True:
            try:
                await self.watch_once()
            except Exception:
                logger.error("model_download_watch_failed", exc_info=True)
                await anyio.sleep(RETRY_S)
            await anyio.sleep(self._look_interval_s)

    async def watch_once(self) -> None:
        """Looks once, and publishes a new state at once and new numbers at most every publish interval."""
        downloads = self._downloads
        view = downloads.view if downloads.settled else await to_thread.run_sync(downloads.look)
        if view == self._published:
            return
        now = self._timer()
        same_state = view is not None and self._published is not None and view["state"] == self._published["state"]
        if same_state and now - self._published_at < self._publish_interval_s:
            return
        self._events.publish(MODEL_DOWNLOAD, {"download": view})
        self._published, self._published_at = view, now
