"""Checks the health routes and the startup of `main()` against real database files."""

import errno
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine
from sqlalchemy.exc import OperationalError

import lyrveil.main as backend
from integration.test_migrations import DEFINITIVE_DELETION, alembic
from lyrveil.jobs.policy import JobKind, JobStatus
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.logs import configure_logging
from lyrveil.main import EXIT_DATABASE_UNAVAILABLE, create_app
from lyrveil.persistence.database import create_database_engine
from lyrveil.persistence.migrations import head_revision, migration_state, upgrade_to_head
from lyrveil.services import backups as backups_module
from lyrveil.services.backup_archive import BackupError, backup_names, check_backup
from lyrveil.settings import Settings

TOKEN = "ab" * 32
HEAD = head_revision()
# The address of the local app with the default port; any other Host is refused.
APP_URL = "http://localhost:4200"


def client_for(app: FastAPI) -> TestClient:
    return TestClient(app, base_url=APP_URL)


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    # main() points the root log handler at the captured stdout of the test; later tests must not inherit it.
    yield
    configure_logging("INFO")


def test_live_answers_200_without_a_database(settings: Settings) -> None:
    client = client_for(create_app(settings, engine=None, control_probe=lambda: False))
    response = client.get("/api/v1/health/live")
    assert (response.status_code, response.json()) == (200, {"status": "alive"})


def test_ready_reports_every_check_on_a_migrated_database(settings: Settings, engine: Engine) -> None:
    upgrade_to_head(engine)
    client = client_for(create_app(settings, engine, control_probe=lambda: True))
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "checks": {
            "database": {"ok": True, "journal_mode": "wal"},
            "migrations": {"ok": True, "current": HEAD, "head": HEAD},
            "fts5": {"ok": True},
        },
        "control_api": {"reachable": True},
    }


def test_the_control_api_is_reported_apart_from_readiness(settings: Settings, engine: Engine) -> None:
    upgrade_to_head(engine)
    client = client_for(create_app(settings, engine, control_probe=lambda: False))
    body = client.get("/api/v1/health/ready").json()
    assert body["status"] == "ready"
    assert body["control_api"] == {"reachable": False}


def test_ready_answers_503_while_migrations_are_pending(settings: Settings, engine: Engine) -> None:
    client = client_for(create_app(settings, engine, control_probe=lambda: True))
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert body["checks"]["migrations"] == {"ok": False, "current": None, "head": HEAD}
    assert body["checks"]["database"]["ok"] is True
    assert body["checks"]["fts5"]["ok"] is True


def test_ready_answers_503_on_a_database_without_wal(settings: Settings) -> None:
    client = client_for(create_app(settings, create_engine("sqlite://"), control_probe=lambda: True))
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == {"ok": False, "journal_mode": "memory"}


def test_ready_answers_503_when_no_database_was_opened(settings: Settings) -> None:
    response = client_for(create_app(settings, engine=None, control_probe=lambda: True)).get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["checks"]["database"] == {"ok": False, "journal_mode": None}


def start(monkeypatch: pytest.MonkeyPatch, database_path: Path) -> list[FastAPI]:
    """Runs main() with a stand-in for Uvicorn and returns the applications it was asked to serve."""
    served: list[FastAPI] = []

    def fake_run(app: FastAPI, **_options: Any) -> None:
        served.append(app)

    monkeypatch.setenv("LYRVEIL_CONTROL_TOKEN", TOKEN)
    monkeypatch.setattr(backend, "DATABASE_PATH", database_path)
    monkeypatch.setattr(uvicorn, "run", fake_run)
    return served


def test_main_migrates_a_new_database_and_serves_a_ready_application(
    monkeypatch: pytest.MonkeyPatch, database_path: Path
) -> None:
    served = start(monkeypatch, database_path)
    assert backend.main() == 0
    (app,) = served
    app.state.control_probe = lambda: False
    response = client_for(app).get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json()["checks"]["migrations"]["current"] == HEAD
    app.state.engine.dispose()


def test_main_recovers_the_jobs_a_restart_interrupted(monkeypatch: pytest.MonkeyPatch, database_path: Path) -> None:
    engine = create_database_engine(database_path)
    upgrade_to_head(engine)
    queue = JobQueue()
    job_id = write(engine, lambda connection: queue.enqueue(connection, JobKind.CHAT_REPLY).id)
    write(engine, lambda connection: queue.start(connection, job_id, "lease-1", "genkey-1"))
    engine.dispose()
    served = start(monkeypatch, database_path)
    assert backend.main() == 0
    (app,) = served
    recovered = read(app.state.engine, lambda connection: queue.get(connection, job_id))
    assert recovered is not None
    assert (recovered.status, recovered.attempt, recovered.lease_id) == (JobStatus.QUEUED, 1, None)
    assert recovered.error_code == "JOB_INTERRUPTED"
    app.state.engine.dispose()


def older_start(monkeypatch: pytest.MonkeyPatch, database_path: Path) -> tuple[list[FastAPI], Path]:
    """Creates the database as an earlier version left it, prepares main() on its data folder, and returns the
    applications main() serves and the folder of the backups."""
    database_path.parent.mkdir(parents=True)
    result = alembic(database_path, "upgrade", DEFINITIVE_DELETION, cwd=database_path.parent)
    assert result.returncode == 0, result.stderr
    data = database_path.parents[1]
    monkeypatch.setattr(backend, "DATA_ROOT", data)
    return start(monkeypatch, database_path), data / "backups"


def test_main_backs_up_the_data_before_it_migrates_the_database(
    monkeypatch: pytest.MonkeyPatch, database_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """T-DCK-15 (ADR 0102): the backup holds the database as the earlier version left it."""
    served, folder = older_start(monkeypatch, database_path)
    assert backend.main() == 0
    (app,) = served
    [name] = backup_names(folder)
    assert check_backup(folder / name).schema_revision == DEFINITIVE_DELETION
    assert migration_state(app.state.engine).up_to_date
    out = capsys.readouterr().out
    assert out.index('"event": "migration_backup_started"') < out.index('"event": "backup_written"')
    app.state.engine.dispose()
    # The next start finds nothing to migrate, so it makes no backup.
    assert backend.main() == 0
    assert backup_names(folder) == [name]
    served[1].state.engine.dispose()


def test_main_makes_no_backup_of_a_new_database(monkeypatch: pytest.MonkeyPatch, database_path: Path) -> None:
    served = start(monkeypatch, database_path)
    monkeypatch.setattr(backend, "DATA_ROOT", database_path.parents[1])
    assert backend.main() == 0
    assert backup_names(database_path.parents[1] / "backups") == []
    served[0].state.engine.dispose()


def test_main_does_not_migrate_when_the_backup_fails(
    monkeypatch: pytest.MonkeyPatch, database_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """T-DCK-15: without a backup the start stops, says what to do and leaves the database as it was."""
    served, folder = older_start(monkeypatch, database_path)

    def full(*_args: object, **_options: object) -> None:
        raise BackupError("The backup could not be written.") from OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(backups_module, "create_backup", full)
    assert backend.main() == EXIT_DATABASE_UNAVAILABLE
    assert served == []
    printed = capsys.readouterr()
    assert '"event": "migration_refused"' in printed.out
    assert "There is no space left" in printed.err
    assert "then run start.cmd again" in printed.err
    engine = create_database_engine(database_path)
    assert migration_state(engine).current == DEFINITIVE_DELETION
    engine.dispose()
    assert backup_names(folder) == []


def test_a_migration_that_keeps_failing_leaves_one_backup(monkeypatch: pytest.MonkeyPatch, database_path: Path) -> None:
    # Docker starts the backend again after each failure. One backup for each start would push out the older ones.
    served, folder = older_start(monkeypatch, database_path)

    def fail(_engine: Engine) -> None:
        raise OperationalError("ALTER TABLE", {}, Exception("simulated failure"))

    monkeypatch.setattr(backend, "upgrade_to_head", fail)
    assert [backend.main() for _start in range(3)] == [EXIT_DATABASE_UNAVAILABLE] * 3
    assert served == []
    assert len(backup_names(folder)) == 1


def test_main_refuses_to_serve_without_wal(
    monkeypatch: pytest.MonkeyPatch, database_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    served = start(monkeypatch, database_path)
    monkeypatch.setattr(backend, "create_database_engine", lambda _path: create_engine("sqlite://"))
    assert backend.main() == EXIT_DATABASE_UNAVAILABLE
    assert served == []
    assert '"error_code": "DB_CAPABILITY_MISSING"' in capsys.readouterr().out


def test_main_refuses_to_serve_when_the_database_cannot_be_opened(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    blocker = tmp_path / "blocker"
    blocker.write_text("a file where the database folder should be", encoding="utf-8")
    served = start(monkeypatch, blocker / "db" / "lyrveil.sqlite3")
    assert backend.main() == EXIT_DATABASE_UNAVAILABLE
    assert served == []
    assert "database_unavailable" in capsys.readouterr().out


def find_catalog() -> Path:
    """Returns the shipped catalog in the repository or, in the test image, in /app/config."""
    here = Path(__file__).resolve()
    for root in (here.parents[3], here.parents[2]):
        candidate = root / "config" / "model-catalog.json"
        if candidate.is_file():
            return candidate
    raise AssertionError("model-catalog.json is in neither candidate config folder")


def launch_files(monkeypatch: pytest.MonkeyPatch, data: Path, catalog: Path | None = None) -> tuple[Path, Path]:
    """Points main() at the two launch files under `data`/runtime, a folder that does not exist yet as on a first
    start, and at `catalog`, the shipped one by default. Returns the text and the image runtime's file."""
    runtime = data / "runtime"
    monkeypatch.setattr(backend, "LAUNCH_FILE", runtime / "llm-launch.env")
    monkeypatch.setattr(backend, "IMAGE_LAUNCH_FILE", runtime / "image-launch.env")
    monkeypatch.setattr(backend, "CATALOG_PATH", catalog or find_catalog())
    return runtime / "llm-launch.env", runtime / "image-launch.env"


def settings_of(path: Path) -> dict[str, str]:
    """Returns the KEY=VALUE lines of the launch file at `path`, without its comments."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if line and not line.startswith("#"))


def test_main_writes_both_launch_files_on_a_first_start(
    monkeypatch: pytest.MonkeyPatch, database_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # The image runtime exits with RUNTIME_CONFIG_INVALID without its file, so a fresh install needs both (ADR 0056).
    served = start(monkeypatch, database_path)
    text_file, image_file = launch_files(monkeypatch, database_path.parents[1])
    assert backend.main() == 0
    (app,) = served
    assert settings_of(image_file) == {"RESERVE_VRAM_GB": "1.5", "FAST_DISK": "0"}
    assert "MODEL_PROFILE" in settings_of(text_file)
    assert "image_launch_file_written" in capsys.readouterr().out
    app.state.engine.dispose()


def test_main_keeps_an_image_launch_file_that_exists(
    monkeypatch: pytest.MonkeyPatch, database_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    served = start(monkeypatch, database_path)
    _, image_file = launch_files(monkeypatch, database_path.parents[1])
    image_file.parent.mkdir(parents=True)
    image_file.write_text("RESERVE_VRAM_GB=2\n", encoding="utf-8")
    assert backend.main() == 0
    (app,) = served
    assert image_file.read_text(encoding="utf-8") == "RESERVE_VRAM_GB=2\n"
    assert "image_launch_file_written" not in capsys.readouterr().out
    app.state.engine.dispose()


def test_main_writes_the_image_launch_file_without_a_catalog(
    monkeypatch: pytest.MonkeyPatch, database_path: Path
) -> None:
    # The image file holds no profile, so a broken catalog, which stops the text file, does not stop it.
    served = start(monkeypatch, database_path)
    text_file, image_file = launch_files(monkeypatch, database_path.parents[1], database_path.parent / "absent.json")
    assert backend.main() == 0
    (app,) = served
    assert not text_file.exists()
    assert settings_of(image_file) == {"RESERVE_VRAM_GB": "1.5", "FAST_DISK": "0"}
    app.state.engine.dispose()


def test_main_serves_when_the_launch_files_cannot_be_written(
    monkeypatch: pytest.MonkeyPatch, database_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    served = start(monkeypatch, database_path)
    launch_files(monkeypatch, database_path.parents[1])
    data = database_path.parents[1]
    data.mkdir(parents=True, exist_ok=True)
    (data / "runtime").write_text("a file where the runtime folder should be", encoding="utf-8")
    assert backend.main() == 0
    (app,) = served
    out = capsys.readouterr().out
    assert '"event": "launch_file_not_written"' in out
    assert '"event": "image_launch_file_not_written"' in out
    app.state.engine.dispose()
