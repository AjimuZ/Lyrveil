"""ModelWorker: keeps one model on a thread of its own, loads it on the first use and frees it when nobody needs it.

One thread for each model is what makes a run safe: the engines work on one request at a time, a second request waits
for its turn, the model is never freed while it is in use, and the event loop never blocks, so /health answers while a
model loads.
"""

import asyncio
import ctypes
import gc
import logging
import os
import sys
import threading
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from typing import Protocol

from lyrveil_speech.errors import EngineFailedError, SpeechError

# How long a model stays in memory without a request.
IDLE_S = 300.0
# The processors of the container (compose.yaml), or fewer when the computer has fewer.
THREADS = min(4, os.cpu_count() or 1)
# How often a run looks whether it must end.
_POLL_S = 0.25

logger = logging.getLogger(__name__)


class Closeable(Protocol):
    """A loaded engine. `close` frees its memory."""

    def close(self) -> None: ...


def until(stop: threading.Event, limit_s: float) -> Callable[[], bool]:
    """Returns a function, callable from any thread, that says whether work that starts now must end: `stop` was set,
    because the caller left or the service ends, or limit_s seconds went by."""
    end = time.monotonic() + limit_s
    return lambda: stop.is_set() or time.monotonic() >= end


@contextmanager
def end_when(over: Callable[[], bool], end: Callable[[], None]) -> Iterator[None]:
    """Calls `end` from another thread while the block runs and `over` returns true, for an engine that cannot look at
    `over` by itself.

    It calls it again and again, because an engine can forget what came before its run began. The thread is gone when
    the block is left, so `end` may hold something that is freed right after.
    """
    done = threading.Event()

    def watch() -> None:
        while not done.wait(_POLL_S):
            if over():
                end()

    guard = threading.Thread(target=watch, daemon=True)
    guard.start()
    try:
        yield
    finally:
        done.set()
        guard.join()


def _return_memory() -> None:
    # A freed model stays with the C library, which keeps it for later allocations; malloc_trim gives it back to the
    # system. Only glibc has the function, and the image is the only place where this matters.
    gc.collect()
    if sys.platform == "linux":
        trim = getattr(ctypes.CDLL(None), "malloc_trim", None)
        if trim is not None:
            trim(0)


class ModelWorker[Engine: Closeable]:
    """Runs work on the engine that `load` returns, one piece at a time. Use it from one event loop.

    `load` runs on the worker's thread before the first piece of work, and again after the engine was freed. The engine
    is freed after idle_s seconds without work, and at once when a piece of work fails in a way the engine's own code
    did not expect, so the next one starts with a fresh engine.
    """

    def __init__(self, name: str, load: Callable[[], Engine], idle_s: float = IDLE_S) -> None:
        self._name = name
        self._load = load
        self._idle_s = idle_s
        self._thread = ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)
        # Touched only on the worker's thread.
        self._engine: Engine | None = None
        # Touched only on the event loop.
        self._waiting = 0
        self._timer: asyncio.TimerHandle | None = None

    async def run[Result](self, work: Callable[[Engine], Result], stop: threading.Event) -> Result:
        """Returns what `work` returns for the engine, after the requests that came first.

        Raises the SpeechError of `load` or `work`, and EngineFailedError for any other failure and when `stop` was set
        before the turn of this request. Work that takes long must look at `stop` itself. A cancelled call does not end
        the work that already started.
        """
        loop = asyncio.get_running_loop()
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._waiting += 1
        try:
            return await loop.run_in_executor(self._thread, self._call, work, stop)
        finally:
            self._waiting -= 1
            if self._waiting == 0:
                # On the worker's thread too, so it comes after any work that is still running.
                self._timer = loop.call_later(self._idle_s, self._thread.submit, self._free)

    def close(self) -> None:
        """Takes no more work and drops what waits. Work that runs goes on until it looks at its `stop`."""
        if self._timer is not None:
            self._timer.cancel()
            self._timer = None
        self._thread.shutdown(wait=False, cancel_futures=True)

    def _call[Result](self, work: Callable[[Engine], Result], stop: threading.Event) -> Result:
        if stop.is_set():
            raise EngineFailedError("nobody waits for the answer")
        try:
            if self._engine is None:
                started = time.monotonic()
                self._engine = self._load()
                logger.info("%s model loaded in %d ms", self._name, (time.monotonic() - started) * 1000)
            return work(self._engine)
        except SpeechError:
            raise
        except Exception as error:
            # Only the type: an engine's message can quote the text it failed on.
            self._free()
            raise EngineFailedError(f"{self._name} engine: {type(error).__name__}") from None

    def _free(self) -> None:
        engine, self._engine = self._engine, None
        if engine is None:
            return
        engine.close()
        del engine
        _return_memory()
        logger.info("%s model freed", self._name)
