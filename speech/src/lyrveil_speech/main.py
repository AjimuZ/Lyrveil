"""Composition root: reads the settings and the catalog, builds the three workers and serves the routes on port 8200.

`python -m lyrveil_speech.main` is the command of the `runtime` image. No model is loaded here: the first request that
needs one loads it.
"""

import logging
import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

import uvicorn

from lyrveil_speech.api import create_app
from lyrveil_speech.look import PictureReader
from lyrveil_speech.profiles import DEFAULT_CATALOG, DEFAULT_ROOT, CatalogError, ModelStore, load_profiles
from lyrveil_speech.speech import Speaker
from lyrveil_speech.transcription import Transcriber

LISTEN_HOST = "0.0.0.0"  # Inside the container only: Compose publishes no port of this service.
LISTEN_PORT = 8200
# EX_CONFIG from sysexits.h, the status the other services use for a configuration error.
EXIT_INVALID_SETTINGS = 78
LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR")
DEFAULT_LOG_LEVEL = "INFO"
# How long a stop waits for the requests that run. It then cancels them, which stops their models at the next step.
SHUTDOWN_S = 3


class SettingsError(Exception):
    """A setting is invalid. The message names the variable, never its value."""


def read_log_level(environ: Mapping[str, str]) -> str:
    """Returns LYRVEIL_LOG_LEVEL, the only setting of the service, or INFO. Raises SettingsError for another value."""
    level = environ.get("LYRVEIL_LOG_LEVEL", DEFAULT_LOG_LEVEL).strip().upper()
    if level not in LOG_LEVELS:
        raise SettingsError(f"LYRVEIL_LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}")
    return level


def silence_native_errors() -> TextIO:
    """Points file descriptor 2 at the null device and returns a stream on the old one, which is also the new
    sys.stderr.

    The voice engine writes to that descriptor by itself, and some of its messages quote the text it failed on. ONNX
    Runtime writes there too. Python's own errors still reach the container's log through the returned stream.
    """
    sys.stderr.flush()
    kept = os.fdopen(os.dup(2), "w", encoding="utf-8", errors="backslashreplace", buffering=1)
    null = os.open(os.devnull, os.O_WRONLY)
    try:
        os.dup2(null, 2)
    finally:
        os.close(null)
    sys.stderr = kept
    return kept


def configure_logging(level: str) -> None:
    """Sends every log record at `level` or above to stdout, one line each, where Docker's log driver collects it."""
    logging.basicConfig(
        level=level, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s %(message)s", force=True
    )


def main(catalog: Path = DEFAULT_CATALOG, root: Path = DEFAULT_ROOT) -> int:
    """Serves until the server stops and returns 0, or returns EXIT_INVALID_SETTINGS with a message on standard error
    when a setting or the catalog in the image is invalid."""
    try:
        level = read_log_level(os.environ)
        profiles = load_profiles(catalog)
    except (SettingsError, CatalogError) as error:
        print(f"lyrveil-speech: {error}", file=sys.stderr)
        return EXIT_INVALID_SETTINGS
    silence_native_errors()
    configure_logging(level)
    store = ModelStore(root, profiles)
    app = create_app(store, Transcriber(store), Speaker(store), PictureReader(store))
    # One worker process, so each model is in memory once. The access log is off, as in the other services.
    uvicorn.run(
        app,
        host=LISTEN_HOST,
        port=LISTEN_PORT,
        log_config=None,
        access_log=False,
        server_header=False,
        lifespan="on",
        timeout_graceful_shutdown=SHUTDOWN_S,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
