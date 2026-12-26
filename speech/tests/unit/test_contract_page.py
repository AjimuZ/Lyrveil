"""Checks that the service has exactly the routes and the failure codes of docs/runtime-contracts.md."""

import re
from pathlib import Path

from fastapi.routing import APIRoute

from lyrveil_speech.api import create_app
from lyrveil_speech.errors import SpeechError
from lyrveil_speech.look import PictureReader
from lyrveil_speech.profiles import ModelStore
from lyrveil_speech.speech import Speaker
from lyrveil_speech.transcription import Transcriber

CONTRACT_NAME = "runtime-contracts.md"
SECTION = "## Speech service"
# Table rows such as "| `GET /health` | ..." and "| `FAILED` | 500 | ...".
ENDPOINT_ROW = re.compile(r"^\| `(GET|POST) ([^`\s?]+)[^`]*` \|")
CODE_ROW = re.compile(r"^\| `([A-Z_]+)` \| (\d{3}) \|")


def section_lines() -> list[str]:
    """Returns the lines of the page's part about this service: from the repository, or from /app/docs in the test
    image."""
    here = Path(__file__).resolve()
    for candidate in (here.parents[3] / "docs" / CONTRACT_NAME, here.parents[2] / "docs" / CONTRACT_NAME):
        if candidate.is_file():
            lines = candidate.read_text(encoding="utf-8").splitlines()
            break
    else:
        raise AssertionError(f"{CONTRACT_NAME} is in neither candidate folder")
    start = lines.index(SECTION) + 1
    end = next((index for index in range(start, len(lines)) if lines[index].startswith("## ")), len(lines))
    return lines[start:end]


def test_the_routes_are_exactly_the_documented_endpoints(empty_store: ModelStore) -> None:
    app = create_app(empty_store, Transcriber(empty_store), Speaker(empty_store), PictureReader(empty_store))
    routes = [route for route in app.routes if isinstance(route, APIRoute)]
    served = {f"{method} {route.path}" for route in routes for method in route.methods or ()}
    documented = {f"{row[1]} {row[2]}" for row in map(ENDPOINT_ROW.match, section_lines()) if row}
    assert len(app.routes) == len(served), "the application has a route that is not an endpoint"
    assert served == documented


def test_the_failures_are_exactly_the_documented_codes() -> None:
    raised = {(error.code, error.status) for error in SpeechError.__subclasses__()}
    documented = {(row[1], int(row[2])) for row in map(CODE_ROW.match, section_lines()) if row}
    assert raised == documented
