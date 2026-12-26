"""Stand-in for the container that downloads models (ADR 0107), for compose.test.yaml: it answers the request file of
the backend with sparse files of the catalog's sizes, and asks nothing of any network.

The formats are those of docs/operations.md, Downloads from the app. The fake orchestrator starts no container, so this
process runs as long as the test project and looks for a request every `tick_s`. A request without `paused` is one start
of the real container. A request that changes, is paused or goes ends the work on it, as a stop of the container does,
and what was "fetched" stays in `<file>.part`.

Run it in a container with `python -m fakes.fake_downloader`.
"""

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

CATALOG = Path("/app/config/model-catalog.json")
REQUEST = Path("/data/downloads/request.json")
MODELS = Path("/models")
TICK_S = 0.5
# A profile arrives in this many ticks, so a test has the time to pause a small one.
TICKS_FOR_A_PROFILE = 30
_ROLE_FOLDERS = {
    "diffusion_model": "image/diffusion_models",
    "text_encoder": "image/text_encoders",
    "vae": "image/vae",
}

Files = list[tuple[str, int]]


def catalog_files(catalog: dict[str, Any]) -> dict[str, Files]:
    """Returns the path under the models volume and the size of every file of each profile, by identifier."""
    files: dict[str, Files] = {}
    for profile in catalog["text"]:
        files[profile["id"]] = [(f"llm/{profile['file']}", profile["bytes"])]
    for profile in catalog["image"]:
        if profile.get("files"):
            files[profile["id"]] = [
                (f"{_ROLE_FOLDERS[item['role']]}/{profile['id']}/{item['file']}", item["bytes"])
                for item in profile["files"]
            ]
        else:
            files[profile["id"]] = [(f"image/checkpoints/{profile['file']}", profile["bytes"])]
    for kind in ("speech", "vision"):
        for profile in catalog[kind]:
            folder = f"{kind}/{profile['id']}"
            files[profile["id"]] = [(f"{folder}/{item['file']}", item["bytes"]) for item in profile["files"]]
    return files


def _size(path: Path) -> int:
    return path.stat().st_size if path.is_file() else 0


class FakeDownloader:
    """Answers the requests in `request` for the profiles of `catalog`, under `models`. `sleep` waits one tick; tests
    replace it."""

    def __init__(
        self,
        catalog: dict[str, Any],
        request: Path,
        models: Path,
        *,
        ticks: int = TICKS_FOR_A_PROFILE,
        sleep: Callable[[], None] = lambda: time.sleep(TICK_S),
    ) -> None:
        self._files = catalog_files(catalog)
        self._request = request
        self._models = models
        self._ticks = ticks
        self._sleep = sleep
        self._answered: str | None = None

    def run_forever(self) -> None:
        while True:
            self.run_once()
            self._sleep()

    def run_once(self) -> None:
        """Answers the present request to its end, unless there is none, it is paused or it was answered before."""
        request = self._open_request()
        if request is None or request["request_id"] == self._answered:
            return
        self._answered = request["request_id"]
        if request["action"] == "discard":
            self._discard(request)
            self._tell(request, "discarded", "waiting")
            return
        self._tell(request, "running", "waiting")
        for profile_id in request["profiles"]:
            if not self._fetch(request, profile_id):
                return
        self._tell(request, "completed", "waiting")

    def _open_request(self) -> dict[str, Any] | None:
        try:
            request = json.loads(self._request.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return None if request.get("paused") else dict(request)

    def _discard(self, request: dict[str, Any]) -> None:
        # As the tool: the unfinished files, and the finished ones of a profile that is not whole.
        for files in (self._files[profile_id] for profile_id in request["profiles"]):
            whole = all(_size(self._models / path) == size for path, size in files)
            for path, _ in files:
                (self._models / f"{path}.part").unlink(missing_ok=True)
                if not whole:
                    (self._models / path).unlink(missing_ok=True)

    def _fetch(self, request: dict[str, Any], profile_id: str) -> bool:
        """Lets the files of the profile grow and gives each its name once it is whole. Returns False when the request
        ended first."""
        files = self._files[profile_id]
        step = max(sum(size for _, size in files) // self._ticks, 1)
        for path, size in files:
            target, part = self._models / path, self._models / f"{path}.part"
            if _size(target) == size:
                continue
            part.parent.mkdir(parents=True, exist_ok=True)
            while _size(part) < size:
                with open(part, "ab") as handle:
                    handle.truncate(min(_size(part) + step, size))
                self._tell(request, "running", "downloading", profile_id)
                self._sleep()
                now = self._open_request()
                if now is None or now["request_id"] != request["request_id"]:
                    return False
            os.replace(part, target)
        self._tell(request, "running", "checking", profile_id)
        self._sleep()
        return True

    def _tell(self, request: dict[str, Any], state: str, at_work: str, profile_id: str | None = None) -> None:
        """Replaces the progress file: `profile_id` is `at_work`, and the others are ready or waiting."""
        profiles = []
        for wanted in request["profiles"]:
            files = self._files[wanted]
            whole = all(_size(self._models / path) == size for path, size in files)
            done = sum(
                size if _size(self._models / path) == size else _size(self._models / f"{path}.part")
                for path, size in files
            )
            profiles.append(
                {
                    "id": wanted,
                    "state": at_work if wanted == profile_id else "ready" if whole else "waiting",
                    "done_bytes": done,
                    "total_bytes": sum(size for _, size in files),
                }
            )
        document = {
            "schema_version": 1,
            "request_id": request["request_id"],
            "state": state,
            "error": None,
            "profiles": profiles,
        }
        temporary = self._models / ".download.json.tmp"
        temporary.write_text(json.dumps(document), encoding="utf-8")
        os.replace(temporary, self._models / ".download.json")


def main() -> None:
    FakeDownloader(json.loads(CATALOG.read_text(encoding="utf-8")), REQUEST, MODELS).run_forever()


if __name__ == "__main__":
    main()
