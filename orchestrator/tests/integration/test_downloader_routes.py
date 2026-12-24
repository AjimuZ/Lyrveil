"""T-MOD-09: the control API starts and stops the container of the model downloads without touching the GPU state."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from fakes.fake_docker import FakeContainerGate
from fakes.fake_nvml import FakeGpuProbe
from lyrveil_orchestrator.api import create_app
from lyrveil_orchestrator.container_gate import ContainerName
from lyrveil_orchestrator.downloader import ModelDownloader
from lyrveil_orchestrator.gpu_monitor import GPUResourceMonitor
from lyrveil_orchestrator.lifecycle import ModelLifecycleManager
from lyrveil_orchestrator.supervisor import ProcessSupervisor, SupervisorTimings

TOKEN = "ab" * 32
AUTH = {"Authorization": "Bearer " + TOKEN}
FAST = SupervisorTimings(readiness_poll_s=0.01, settle_interval_s=0.01)
DOWNLOADER = ContainerName.DOWNLOADER


@pytest.fixture
def gate() -> FakeContainerGate:
    return FakeContainerGate()


@pytest.fixture
def client(gate: FakeContainerGate) -> Iterator[TestClient]:
    monitor = GPUResourceMonitor(FakeGpuProbe())
    manager = ModelLifecycleManager(ProcessSupervisor(gate, monitor, FAST), tick_s=0.05)
    with TestClient(create_app(TOKEN, monitor, manager, ModelDownloader(gate)), headers=AUTH) as test_client:
        yield test_client


def test_the_container_is_started_reported_and_stopped(client: TestClient, gate: FakeContainerGate) -> None:
    assert client.get("/v1/downloader").json() == {"running": False, "exit_code": None}
    started = client.post("/v1/downloader/start")
    assert (started.status_code, started.json()) == (200, {"running": True, "exit_code": None})
    assert client.get("/v1/downloader").json() == {"running": True, "exit_code": None}
    stopped = client.post("/v1/downloader/stop")
    assert (stopped.status_code, stopped.json()) == (200, {"running": False, "exit_code": 0})
    assert client.post("/v1/downloader/stop").status_code == 200
    assert [call for call in gate.calls if call[1] is DOWNLOADER and call[0] == "start"] == [("start", DOWNLOADER)]


def test_a_download_neither_waits_for_a_lease_nor_ends_it(client: TestClient) -> None:
    seq = 0
    for _ in range(50):
        state = client.get(f"/v1/state?since={seq}&wait=1").json()
        if state["state"] == "LLM_READY":
            break
        seq = state["seq"]
    lease = client.post("/v1/leases", json={"mode": "llm", "job_id": "job-1"})
    assert lease.status_code == 201
    before = client.get("/v1/state").json()

    assert client.post("/v1/downloader/start").status_code == 200
    assert client.post("/v1/downloader/stop").status_code == 200

    after = client.get("/v1/state").json()
    assert (after["state"], after["seq"]) == (before["state"], before["seq"])
    assert client.post(f"/v1/leases/{lease.json()['id']}/heartbeat").status_code == 200


@pytest.mark.parametrize(
    ("method", "path"), [("GET", ""), ("POST", "/start"), ("POST", "/stop")], ids=["status", "start", "stop"]
)
def test_what_docker_refuses_has_a_code_that_says_what_to_do(
    client: TestClient, gate: FakeContainerGate, method: str, path: str
) -> None:
    operation = path.removeprefix("/") or "inspect"
    gate.fail(DOWNLOADER, operation)
    unavailable = client.request(method, f"/v1/downloader{path}")
    assert (unavailable.status_code, unavailable.json()["code"]) == (503, "DOCKER_UNAVAILABLE")
    gate.containers[DOWNLOADER].exists = False
    missing = client.request(method, f"/v1/downloader{path}")
    assert (missing.status_code, missing.json()["code"]) == (409, "DOWNLOADER_MISSING")
    assert missing.headers["content-type"] == "application/problem+json"
