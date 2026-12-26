"""The composition root: its one setting, its refusals, and the native messages that must not reach the log."""

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from lyrveil_speech import main

CATALOG = """{
    "speech": [
        {"id": "ears", "task": "transcription", "files": [{"file": "model.gguf", "bytes": 5}]},
        {"id": "voice", "task": "speech", "files": [{"file": "voice.bin", "bytes": 5}]}
    ],
    "vision": [{"id": "eyes", "files": [{"file": "model.onnx", "bytes": 5}]}]
}"""


def run_python(code: str) -> subprocess.CompletedProcess[str]:
    """Runs code in a new Python process that finds the same modules as this one."""
    environ = {**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)}
    return subprocess.run(
        [sys.executable, "-c", code], env=environ, capture_output=True, text=True, timeout=60, check=True
    )


@pytest.mark.parametrize(("value", "level"), [(None, "INFO"), (" debug ", "DEBUG"), ("ERROR", "ERROR")])
def test_the_log_level_is_read_and_defaults_to_info(value: str | None, level: str) -> None:
    assert main.read_log_level({} if value is None else {"LYRVEIL_LOG_LEVEL": value}) == level


def test_an_invalid_setting_exits_78_and_names_the_variable(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LYRVEIL_LOG_LEVEL", "TRACE")
    assert main.main() == main.EXIT_INVALID_SETTINGS == 78
    message = capsys.readouterr().err
    assert "LYRVEIL_LOG_LEVEL" in message
    assert "TRACE" not in message


def test_a_missing_catalog_exits_78(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    monkeypatch.delenv("LYRVEIL_LOG_LEVEL", raising=False)
    assert main.main(catalog=tmp_path / "model-catalog.json") == main.EXIT_INVALID_SETTINGS
    assert "model catalog" in capsys.readouterr().err


def test_a_valid_start_serves_one_process_on_port_8200_without_an_access_log(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    served: list[dict[str, Any]] = []
    monkeypatch.delenv("LYRVEIL_LOG_LEVEL", raising=False)
    # Both would change the output of the test run itself.
    monkeypatch.setattr(main, "silence_native_errors", lambda: None)
    monkeypatch.setattr(main, "configure_logging", lambda level: None)
    monkeypatch.setattr("uvicorn.run", lambda _app, **options: served.append(options))
    catalog = tmp_path / "model-catalog.json"
    catalog.write_text(CATALOG, encoding="utf-8")
    assert main.main(catalog=catalog, root=tmp_path) == 0
    (options,) = served
    assert (options["host"], options["port"], options["access_log"]) == ("0.0.0.0", 8200, False)
    assert "workers" not in options


def test_what_a_native_library_writes_to_standard_error_is_lost_and_python_still_reaches_it() -> None:
    done = run_python(
        "import os, sys\n"
        "from lyrveil_speech.main import silence_native_errors\n"
        "silence_native_errors()\n"
        "os.write(2, b'a private sentence\\n')\n"
        "print('a Python error', file=sys.stderr)\n"
    )
    assert done.stderr.splitlines() == ["a Python error"]


def test_the_service_starts_without_loading_an_engine() -> None:
    # The import of an engine loads its native library. When that fails, /health must still answer.
    done = run_python(
        "import sys\n"
        "import lyrveil_speech.main\n"
        "print([name for name in ('onnxruntime', 'sherpa_onnx', 'transcribe_cpp') if name in sys.modules])\n"
    )
    assert done.stdout.strip() == "[]"
