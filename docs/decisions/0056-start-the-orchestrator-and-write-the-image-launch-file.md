# ADR 0056: `start.cmd` starts the orchestrator, and the backend writes the image launch file

Status: accepted (2026-12-15).

## Context
- `start.cmd` started only the backend and the frontend. `scripts/lib/Lifecycle.psm1` still listed the orchestrator as
  deferred, "because its program comes with P02", although `lyrveil_orchestrator.main` has served the control API since
  P02.6c. Without the orchestrator the backend gets no lease, so no reply and no image is generated until someone starts
  it by hand. The `e2e` and `docker` levels use their own orchestrators, so no test showed the gap.
- Once it runs, the orchestrator loads the text runtime at once: its desired mode starts as `llm`. Compose starts
  services that do not depend on each other in parallel, so on a first start the text runtime could read its launch
  file before the backend had written it.
- The backend writes `runtime/llm-launch.env` at startup when it is missing and at a text profile change (P06.6a).
  Nothing in production wrote `runtime/image-launch.env`: only the `gpu` level writes one, into its own test data
  volume. The image runtime's entrypoint exits 78 without it, so on a fresh installation every image job failed with
  `IMAGE_LOAD_FAILED`.
- The image launch file has one key, `RESERVE_VRAM_GB`, with the default `1.5` and no setting that changes it. It names
  no checkpoint: each workflow names the active image profile's checkpoint, and ComfyUI loads it on demand.

## Decision
- The core services of `start.cmd` are the backend, the orchestrator and the frontend. Start waits for the three to be
  healthy and prints the last logs of the three when one is not. `status.cmd` reports Lyrveil ready only when the three
  are running and healthy; its `started_by_start` is false only for the runtimes, which the orchestrator starts.
  `stop.cmd` already stopped every service of the project and does not change.
- In `compose.yaml` the orchestrator depends on the backend being healthy, as the frontend does. A healthy backend has
  run its startup through both launch files.
- The backend writes `runtime/image-launch.env` at startup when it is missing or unreadable, with `RESERVE_VRAM_GB=1.5`,
  in one rename, as it writes the text runtime's file. It does so even when the model catalog does not load, because
  the file holds no profile. It never replaces a readable file, so a value the user wrote by hand stays.
- An image profile change does not rewrite the file.
- The `docker` level's lifecycle and data projects run the fake orchestrator of `compose.test.yaml`. The production
  image needs a GPU, and its container gate would act on an installation's `lyrveil-llm` and `lyrveil-image`.

## Alternatives
- Name the image profile in the image launch file and rewrite it at a profile change, like the text file: ComfyUI takes
  no checkpoint at start, so this adds a runtime restart and a key for nothing.
- Let setup write the file: setup does not run at every start, so a restored backup or a deleted file would still
  break images. The backend runs at every start.
- Keep the services independent and rely on the orchestrator's load retries after 5 s and 20 s: a first start would
  record a failed text load, and a slow first migration could reach `ERROR`.
- Wait for `LLM_READY` in `start.cmd` (step 9 of the start sequence): it needs a command that reads the orchestrator's
  state through the backend. It stays planned, with its warning.

## Consequences
- `start.cmd` alone gives an app that answers and draws, once the model files are in the models volume. The first reply
  waits until the text model has loaded.
- An orchestrator that does not become healthy makes `start.cmd` exit 3 with its logs.
- `docker compose up lyrveil-orchestrator` also starts the backend. The `gpu` level starts its services with
  `--no-deps`, so its order does not change.
- A backup holds `runtime/image-launch.env` too.
