"""Starts and stops the container that downloads a model for the app (ADR 0107).

It has no part in the GPU state: it is no mode and no runtime, it never waits for a lease and never takes one, so a
download neither stops a reply or a picture nor waits for them, and the lifecycle manager does not know it. The
container ends by itself. What it downloads is between the backend, which writes the request, and the container, which
reads it: nothing of that passes here.
"""

import asyncio
from dataclasses import dataclass

from lyrveil_orchestrator.container_gate import (
    ContainerGate,
    ContainerGateError,
    ContainerMissingError,
    ContainerName,
    ForeignContainerError,
)

# The tool holds nothing that a stop could break: an unfinished file is resumed. Docker kills it after these seconds.
STOP_GRACE_S = 5


@dataclass(frozen=True)
class DownloaderStatus:
    """Whether the container runs, and the exit code of its last run once it has ended."""

    running: bool
    exit_code: int | None


class DownloaderError(Exception):
    """A call that Docker refused or did not answer. `code` is DOWNLOADER_MISSING when Lyrveil has no such container, as
    in an installation that has not run setup since ADR 0107, and DOCKER_UNAVAILABLE otherwise."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _failure(error: ContainerGateError) -> DownloaderError:
    missing = isinstance(error, ContainerMissingError | ForeignContainerError)
    return DownloaderError("DOWNLOADER_MISSING" if missing else "DOCKER_UNAVAILABLE", str(error))


class ModelDownloader:
    """The download container behind `gate`, which the caller owns. Every method raises DownloaderError."""

    def __init__(self, gate: ContainerGate) -> None:
        self._gate = gate
        # A start that Docker receives while a stop is under way would find the container running and change nothing.
        self._changing = asyncio.Lock()

    async def status(self) -> DownloaderStatus:
        """Returns whether the container runs, and how its last run ended."""
        try:
            container = await self._gate.inspect(ContainerName.DOWNLOADER)
        except ContainerGateError as error:
            raise _failure(error) from error
        return DownloaderStatus(running=container.running, exit_code=container.exit_code)

    async def start(self) -> None:
        """Starts the container. One that runs already goes on with what it was doing."""
        async with self._changing:
            try:
                await self._gate.start(ContainerName.DOWNLOADER)
            except ContainerGateError as error:
                raise _failure(error) from error

    async def stop(self) -> None:
        """Returns once the container has ended, also when it was not running."""
        async with self._changing:
            try:
                await self._gate.stop(ContainerName.DOWNLOADER, STOP_GRACE_S)
            except ContainerGateError as error:
                raise _failure(error) from error
