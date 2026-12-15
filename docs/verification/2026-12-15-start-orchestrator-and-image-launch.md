# `start.cmd` starts the orchestrator, and the backend writes the image launch file, 2026-12-15

Status: recorded 2026-12-15, for P06.7 and [ADR 0056](../decisions/0056-start-the-orchestrator-and-write-the-image-launch-file.md).
The `lint`, `unit` and `integration` levels passed, the two `docker` level files that changed passed, and the
backend's file was checked against the real image runtime's entrypoint. `start.cmd` has not run on a real
installation, so no real reply and no real image were made through it.

## The two defects

- `start.cmd` started only `lyrveil-backend` and `lyrveil-frontend`. `scripts/lib/Lifecycle.psm1` listed
  `lyrveil-orchestrator` as deferred, with a reason that blamed P02. Without the orchestrator no runtime is started, so
  no reply and no image was generated.
- Only the `gpu` test level wrote `runtime/image-launch.env`, into its own volume `lyrveil-gpu-test-data`. The image
  runtime's entrypoint exits 78 without the file, so on a new installation every image job failed with
  `IMAGE_LOAD_FAILED`.

## What ran

Machine: Windows 11 Pro with Docker Desktop, Windows PowerShell 5.1, Pester 5.7.1 from `.tools`. Branch
`claude/laughing-montalcini-8f8a19`, from `main` at `2c002e8`.

```text
scripts\lyrveil.cmd test unit tests/unit/test_launch_file.py
scripts\lyrveil.cmd test unit tests/integration/test_health_and_startup.py
scripts\lyrveil.cmd test lint
scripts\lyrveil.cmd test unit
scripts\lyrveil.cmd test integration
```

### The new tests fail on the old code

`tests/scripts/Lifecycle.Tests.ps1` (nine tests, with every Docker call mocked) ran against the changed modules and
against a copy of `scripts/lib/` from `2c002e8`:

| Modules | Passed | Failed |
| --- | --- | --- |
| This change | 9 | 0 |
| `2c002e8` | 1 | 8 |

The one that passes on both is the stop test: `stop.cmd` already stopped every service of the project, the
orchestrator included.

### Targeted runs

During the change, before the `lint` fixes below:

| Command | Result |
| --- | --- |
| `test unit tests/unit/test_launch_file.py` | 7 passed (exit 0) |
| `test unit tests/integration/test_health_and_startup.py` | 14 passed, 1 warning (exit 0): the 10 tests that were there and the 4 new ones |

The warning is the `StarletteDeprecationWarning` of FastAPI's test client import, which every backend pytest run
shows.

### The levels

The first `lint` run failed on the new tests: ruff's E501 (a test signature of 123 characters), PT011
(`pytest.raises(OSError)` is too broad) and `ruff format --check` for the same signature. The signature was wrapped and
the test now expects `FileExistsError`, which `mkdir(exist_ok=True)` raises for a file where the folder should be. The
runs below are of the code as committed.

| Level | Part | Result |
| --- | --- | --- |
| `unit` | Pester, `tests/scripts/*.Tests.ps1` | 271 passed, 0 failed, 0 skipped, 0 not run, `Lifecycle.Tests.ps1`'s 9 included |
| `unit` | backend pytest, `tests/unit` | 1289 passed, 1 warning, `test_launch_file.py`'s 7 included |
| `unit` | orchestrator pytest, `tests/unit` | 592 passed |
| `unit` | frontend Vitest and Node tests | 47 files and 279 tests passed; 18 Node tests passed |
| `integration` | backend pytest, `tests/integration` | 568 passed, 1 warning, `test_health_and_startup.py`'s 14 included |
| `integration` | orchestrator pytest, `tests/integration` | 209 passed, 1 warning |
| `lint` | documentation, Dockerfile, PowerShell, ruff, format, `mypy --strict`, frontend | Passed: 140 Markdown files with 1655 links and anchors, 0 broken; 56 ADRs complete; 55 PowerShell files, 0 findings; ruff, format and `mypy --strict` clean for the backend and the orchestrator; frontend lint and build exit 0 |

The levels printed `test unit: passed`, `test integration: passed` and `test lint: passed` and exited 0. The warnings are the test client
warning above.

### The image launch file against the real image runtime

In a throwaway volume, `lyrveil-verify-image-launch`, with no network, removed afterwards. The backend's code is the
test stage of this branch (`lyrveil/backend-test:local`), which runs as root; production runs as `10001:10001`, the
owner of the data volume. The image runtime is `lyrveil/image:local`, built on 2026-12-09, whose
`/usr/local/bin/lyrveil-image-entrypoint` has the same SHA-256 as `docker/image/entrypoint.sh` here
(`7f0b8592...180f`).

| Step | Command | Result |
| --- | --- | --- |
| 1 | `docker run --rm --network none -v <volume>:/run/lyrveil:ro lyrveil/image:local --cpu --print-command` | `lyrveil-image: the launch file /run/lyrveil/image-launch.env is missing`, exit 78: the defect |
| 2 | `ensure_image_launch_file(Path("/data/runtime/image-launch.env"))` twice, with the volume at `/data` | `True`, then `False`; mode `0o644`; the comment line and `RESERVE_VRAM_GB=1.5` |
| 3 | The same image with the volume's `runtime` subpath at `/run/lyrveil`, read-only, as in `compose.yaml` | Exit 0; the printed command ends with `--reserve-vram 1.5 --cpu` |

`--cpu` and `--print-command` are the entrypoint's test options: it runs every check of the file and prints ComfyUI's
command instead of starting it.

### The `docker` level files that changed

Run with `Invoke-PesterUnitTest` of `scripts/lib/TestCommand.psm1`, the runner of the `docker` level, on the two files
alone. They build the `:lifecycle-test` and `:data-test` images of this branch, the orchestrator from the
`fake-runtime` stage, and remove their projects and volumes afterwards; none was left.

| File | Result |
| --- | --- |
| `tests/docker/Lifecycle.Tests.ps1` | First run 18 passed, 1 failed: the status test still expected the old `Model verification: not available yet` warning. After that line was updated: 19 passed, 0 failed |
| `tests/docker/Data.Tests.ps1` | 8 passed, 0 failed: a backup and a restore count 4 files, `runtime/image-launch.env` among them |

The lifecycle tests that passed assert that start exits 0 with `PASS     Health checks: lyrveil-backend,
lyrveil-orchestrator and lyrveil-frontend are healthy` and no orchestrator warning, that Docker reports the three
containers `running healthy`, that status reports the orchestrator `running, healthy` and Lyrveil ready, and that stop
leaves the orchestrator exited.

## What has not run

- `start.cmd`, `status.cmd` and `stop.cmd` on the owner's installation. Its `:local` images were built from `main` on
  2026-12-09, and starting it from this branch needs its images rebuilt and its `.env`, which this check did not read.
  So the orchestrator has not been started by `start.cmd` on the real GPU, and no real reply or image has been made
  through it.
- The order of a first start on the real stack: the backend writing both files before the orchestrator loads the text
  runtime rests on `depends_on` in `compose.yaml`, checked by `docker compose config`, and on the `docker` level's fake
  orchestrator.
- The other `docker` level files, `e2e`, `gpu` and `quality`: this change does not touch what they cover, and the `gpu`
  level starts its services with `--no-deps`.
