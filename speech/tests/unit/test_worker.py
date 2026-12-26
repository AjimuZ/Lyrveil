"""ModelWorker: one request at a time, the load at the first use, and the memory back when nobody needs the model."""

import asyncio
import threading
import time
from collections.abc import Callable, Iterator

import pytest

from lyrveil_speech.errors import EngineFailedError
from lyrveil_speech.worker import ModelWorker, end_when, until

pytestmark = pytest.mark.anyio

FOREVER_S = 3600.0


class FakeEngine:
    def __init__(self) -> None:
        self.closed = False

    def close(self) -> None:
        self.closed = True


class Loader:
    """Makes the engines and remembers them. It raises the errors in `failures` first, one for each call."""

    def __init__(self) -> None:
        self.engines: list[FakeEngine] = []
        self.failures: list[Exception] = []

    def __call__(self) -> FakeEngine:
        if self.failures:
            raise self.failures.pop(0)
        self.engines.append(FakeEngine())
        return self.engines[-1]


type MakeWorker = Callable[[Loader, float], ModelWorker[FakeEngine]]


@pytest.fixture
def make_worker() -> Iterator[MakeWorker]:
    made: list[ModelWorker[FakeEngine]] = []

    def make(load: Loader, idle_s: float) -> ModelWorker[FakeEngine]:
        made.append(ModelWorker("test", load, idle_s))
        return made[-1]

    yield make
    for worker in made:
        worker.close()


async def eventually(condition: Callable[[], bool]) -> None:
    """Returns when condition holds. Fails after 5 seconds."""
    end = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < end, "the condition never held"
        await asyncio.sleep(0.01)


def name_of(engine: FakeEngine) -> str:
    return type(engine).__name__


async def test_the_model_loads_at_the_first_use_and_stays(make_worker: MakeWorker) -> None:
    load = Loader()
    worker = make_worker(load, FOREVER_S)
    assert load.engines == []
    assert await worker.run(name_of, threading.Event()) == "FakeEngine"
    assert await worker.run(name_of, threading.Event()) == "FakeEngine"
    assert [engine.closed for engine in load.engines] == [False]


async def test_two_requests_at_once_take_turns(make_worker: MakeWorker) -> None:
    worker = make_worker(Loader(), FOREVER_S)
    events: list[str] = []

    def work(_engine: FakeEngine) -> None:
        events.append("start")
        time.sleep(0.02)
        events.append("end")

    await asyncio.gather(*(worker.run(work, threading.Event()) for _ in range(3)))
    assert events == ["start", "end"] * 3


async def test_the_event_loop_goes_on_while_the_model_loads(make_worker: MakeWorker) -> None:
    release = threading.Event()

    class SlowLoader(Loader):
        def __call__(self) -> FakeEngine:
            assert release.wait(5)
            return super().__call__()

    worker = make_worker(SlowLoader(), FOREVER_S)
    running = asyncio.create_task(worker.run(name_of, threading.Event()))
    await asyncio.sleep(0.05)
    assert not running.done()
    release.set()
    assert await running == "FakeEngine"


async def test_an_idle_model_is_freed_and_loaded_again_by_the_next_request(make_worker: MakeWorker) -> None:
    load = Loader()
    worker = make_worker(load, 0.01)
    await worker.run(name_of, threading.Event())
    await eventually(lambda: load.engines[0].closed)
    await worker.run(name_of, threading.Event())
    assert len(load.engines) == 2


async def test_the_model_is_not_freed_under_work_whose_caller_left(make_worker: MakeWorker) -> None:
    load = Loader()
    worker = make_worker(load, 0.0)
    started, release = threading.Event(), threading.Event()
    closed_during_work: list[bool] = []

    def work(engine: FakeEngine) -> None:
        started.set()
        release.wait(5)
        closed_during_work.append(engine.closed)

    running = asyncio.create_task(worker.run(work, threading.Event()))
    await eventually(started.is_set)
    running.cancel()
    with pytest.raises(asyncio.CancelledError):
        await running
    # The idle time is over now, and the work goes on.
    await asyncio.sleep(0.05)
    release.set()
    await eventually(lambda: load.engines[0].closed)
    assert closed_during_work == [False]


async def test_an_unexpected_failure_frees_the_model_and_hides_its_message(make_worker: MakeWorker) -> None:
    load = Loader()
    worker = make_worker(load, FOREVER_S)

    def fail(_engine: FakeEngine) -> None:
        raise RuntimeError("cannot read: a private sentence")

    with pytest.raises(EngineFailedError) as raised:
        await worker.run(fail, threading.Event())
    assert str(raised.value) == "test engine: RuntimeError"
    assert load.engines[0].closed
    assert await worker.run(name_of, threading.Event()) == "FakeEngine"
    assert len(load.engines) == 2


async def test_an_expected_failure_keeps_the_model(make_worker: MakeWorker) -> None:
    load = Loader()
    worker = make_worker(load, FOREVER_S)

    def fail(_engine: FakeEngine) -> None:
        raise EngineFailedError("took too long")

    with pytest.raises(EngineFailedError, match="took too long"):
        await worker.run(fail, threading.Event())
    assert not load.engines[0].closed


async def test_a_failed_load_is_an_answer_and_the_next_request_tries_again(make_worker: MakeWorker) -> None:
    load = Loader()
    load.failures.append(ImportError("libstdc++.so.6 is missing"))
    worker = make_worker(load, FOREVER_S)
    with pytest.raises(EngineFailedError, match="ImportError"):
        await worker.run(name_of, threading.Event())
    assert await worker.run(name_of, threading.Event()) == "FakeEngine"


async def test_a_request_whose_caller_left_before_its_turn_does_not_load_the_model(make_worker: MakeWorker) -> None:
    load = Loader()
    worker = make_worker(load, FOREVER_S)
    stop = threading.Event()
    stop.set()
    with pytest.raises(EngineFailedError):
        await worker.run(name_of, stop)
    assert load.engines == []


async def test_work_is_over_at_the_stop_and_at_the_limit() -> None:
    stop = threading.Event()
    over = until(stop, FOREVER_S)
    assert not over()
    stop.set()
    assert over()
    assert until(threading.Event(), 0.0)()


async def test_a_block_that_must_end_is_told_again_and_again_and_never_after_it() -> None:
    told: list[int] = []
    with end_when(lambda: True, lambda: told.append(1)):
        await eventually(lambda: len(told) >= 2)
    times = len(told)
    await asyncio.sleep(0.3)
    assert len(told) == times


async def test_a_block_that_may_go_on_is_left_alone() -> None:
    told: list[int] = []
    with end_when(lambda: False, lambda: told.append(1)):
        await asyncio.sleep(0.3)
    assert told == []
