"""T-MOD-09, orchestrator side: the container of the model downloads is started and stopped one call at a time, and a
refusal of the gate becomes a code that the backend can explain."""

import asyncio

import pytest

from fakes.fake_docker import FakeContainerGate
from lyrveil_orchestrator.container_gate import ContainerName, DockerResponseError
from lyrveil_orchestrator.downloader import DownloaderError, DownloaderStatus, ModelDownloader

DOWNLOADER = ContainerName.DOWNLOADER


@pytest.fixture
def anyio_backend() -> str:
    """Runs the async tests on asyncio, the event loop of the orchestrator."""
    return "asyncio"


@pytest.mark.anyio
async def test_the_container_is_started_stopped_and_reported() -> None:
    gate = FakeContainerGate()
    downloader = ModelDownloader(gate)
    assert await downloader.status() == DownloaderStatus(running=False, exit_code=None)
    await downloader.start()
    assert await downloader.status() == DownloaderStatus(running=True, exit_code=None)
    # It ends by itself, with the status of the tool.
    gate.crash(DOWNLOADER, exit_code=4)
    assert await downloader.status() == DownloaderStatus(running=False, exit_code=4)
    # A stop of a container that has ended is a success, because the caller wants it ended.
    await downloader.stop()
    assert {name for _, name in gate.calls} == {DOWNLOADER}


@pytest.mark.anyio
@pytest.mark.parametrize("operation", ["inspect", "start", "stop"])
async def test_a_missing_or_foreign_container_and_a_lost_docker_have_their_own_code(operation: str) -> None:
    gate = FakeContainerGate()
    downloader = ModelDownloader(gate)
    call = {"inspect": downloader.status, "start": downloader.start, "stop": downloader.stop}[operation]

    gate.fail(DOWNLOADER, operation)
    gate.fail(DOWNLOADER, operation, DockerResponseError(DOWNLOADER, operation, "unexpected status", 500))
    for _ in range(2):
        with pytest.raises(DownloaderError) as unavailable:
            await call()
        assert unavailable.value.code == "DOCKER_UNAVAILABLE"

    gate.containers[DOWNLOADER].foreign = True
    with pytest.raises(DownloaderError) as foreign:
        await call()
    gate.containers[DOWNLOADER].exists = False
    with pytest.raises(DownloaderError) as missing:
        await call()
    assert (foreign.value.code, missing.value.code) == ("DOWNLOADER_MISSING", "DOWNLOADER_MISSING")


class SlowStopGate(FakeContainerGate):
    """A gate whose stop waits for `release`, as Docker's does until the container has ended."""

    def __init__(self) -> None:
        super().__init__()
        self.stopping = asyncio.Event()
        self.release = asyncio.Event()

    async def stop(self, name: ContainerName, grace_s: int) -> bool:
        self.stopping.set()
        await self.release.wait()
        return await super().stop(name, grace_s)


@pytest.mark.anyio
async def test_a_start_waits_for_the_stop_under_way() -> None:
    # Docker would answer "already running" to a start that comes too early, and nothing would run afterwards.
    gate = SlowStopGate()
    downloader = ModelDownloader(gate)
    await downloader.start()
    stop = asyncio.create_task(downloader.stop())
    await gate.stopping.wait()
    start = asyncio.create_task(downloader.start())
    await asyncio.sleep(0)
    assert not start.done()
    gate.release.set()
    await asyncio.gather(stop, start)
    assert [operation for operation, _ in gate.calls] == ["start", "stop", "start"]
    assert (await downloader.status()).running is True
