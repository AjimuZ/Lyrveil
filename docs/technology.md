# Technology choices

Status: accepted (2026-11-01). Versions were read from the official registries on
that date. AI runtimes and models were read again on 2026-11-05. Lock files pin exact versions and hashes when each component is built.

## Version policy

- Runtimes and models are pinned to one exact release or revision with its hash.
- Application dependencies are pinned by `uv.lock` and `package-lock.json`.
- Base images use exact tags in `docker/` and `*/Dockerfile`, and `@sha256` digests since P09.3. The lint level fails on a `FROM` without both (`scripts/lib/DockerfileChecks.psm1`). To update a base image, change the tag and its digest together.
- Upgrading a runtime needs a re-verification of
  [Runtime contracts](runtime-contracts.md) and the GPU tests.

## AI runtimes and models

| Component | Pinned version | Source | Integrity |
| --- | --- | --- | --- |
| KoboldCpp | `v1.124.2`, commit `6d2fedf8624e5f05926af3191f9efdcb13c4133c`, asset `koboldcpp-linux-x64` (628,981,944 bytes) | `LostRuins/koboldcpp` | SHA-256 `c66ae0106673c7d9c41bafcc92c95bc5a6256709e9d853e5e2255bf536c1b069` |
| ComfyUI | `v0.43.0`, commit `426f5eea52a7ece1dd599fff4cb6cd1f352ddd24` | `Comfy-Org/ComfyUI` (the `comfyanonymous/ComfyUI` URL redirects there) | Git commit hash |
| PyTorch for ComfyUI | `torch` `2.14.1+cu130` and `torchvision` `0.29.1+cu130`, index `whl/cu130` | `download.pytorch.org` | SHA-256 per file in `docker/image/requirements.lock` (P05.1), with every other dependency of ComfyUI's `requirements.txt` from PyPI |
| Text and image models | Two text profiles and four image profiles, two anime and two realistic, each with a pinned revision, size and hash | Hugging Face, none gated | SHA-256 per file in [Model catalog](models.md) |

The default profiles total 14.58 GB on both tiers, and need no Hugging Face
account. The realistic image profile, 7.11 GB, is downloaded only on request. KoboldCpp `v1.124.1`, pinned on 2026-11-01, was withdrawn upstream
([ADR 0028](decisions/0028-koboldcpp-pin-v1-124-2.md)).

KoboldCpp publishes Linux binaries with CUDA included, so its image starts from the
pinned binary. ComfyUI's README documents no Docker image and its release has no Linux
asset, so its image starts from the pinned source. Lyrveil builds both images itself
([ADR 0007](decisions/0007-own-runtime-images-pinned.md), pin updated by
[ADR 0028](decisions/0028-koboldcpp-pin-v1-124-2.md)).

## Backend and orchestrator

| Component | Version | License | Why |
| --- | --- | --- | --- |
| Python | 3.12, image `python:3.12.16-slim-trixie` | PSF-2.0 | Required. Debian trixie ships SQLite with FTS5. |
| FastAPI | 0.162.0 | MIT | Required. Typed routes, OpenAPI, WebSocket. |
| Uvicorn | 0.54.0 | BSD-3-Clause | ASGI server, started with one worker by `python -m lyrveil.main` ([Backend](backend.md#concurrency-model)) and by `python -m lyrveil_orchestrator.main`. |
| Pydantic | 2.14.2 | MIT | Required. Validates API data and every structured model output. |
| pydantic-settings | 2.16.2 | MIT | Typed `.env` configuration. |
| SQLAlchemy | 2.1.6 | MIT | Required. Synchronous ORM ([ADR 0009](decisions/0009-synchronous-sqlalchemy.md)). |
| Alembic | 1.20.1 | MIT | Required. Migrations, including raw SQL for FTS5. |
| HTTPX | 0.28.1 | BSD-3-Clause | Async HTTP to runtimes and to the Docker socket. |
| websockets | 17.4 | BSD-3-Clause | WebSocket server support (backend, since P02.6c) and ComfyUI progress client. |
| python-multipart | 0.0.33 | Apache-2.0 | Avatar and reference uploads. |
| Pillow | 13.0.0 | MIT-CMU | Validates uploads, crops, writes thumbnails. |
| snowballstemmer | 3.1.1 | BSD-3-Clause | Italian and other stemming for FTS5, no model needed. |
| structlog | 26.1.0 | MIT or Apache-2.0 | Structured JSON logs. |
| nvidia-ml-py | 13.615.71 | BSD-3-Clause | NVML access. Orchestrator only. |
| tzdata | 2026.6 | Apache-2.0 | Time zone data with no network access. |

Not used: Jinja2, which this page listed at 3.1.6 before the code was written. Prompts are Python modules and plain
text files in `backend/src/lyrveil/prompts/` (reconciled on 2026-11-09). `docker` SDK, because a small HTTPX client limits the orchestrator to its
allowlist and removes a dependency from the most privileged service. `aiosqlite`,
because of [ADR 0009](decisions/0009-synchronous-sqlalchemy.md). AnyIO comes with
Starlette and provides `to_thread`.

## Speech service

Python, FastAPI, Uvicorn and Pydantic as above, in an image of its own
([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)). The model that reads a
picture came with P29.4 ([ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)).

| Component | Version | License | Why |
| --- | --- | --- | --- |
| transcribe-cpp and transcribe-cpp-native | 0.6.0 | MIT | Runs Cohere Transcribe 2 Nano on the CPU, with the native library in its own wheel. |
| sherpa-onnx and sherpa-onnx-core | 2.0.4 | Apache-2.0 | Runs Supertonic 3 on the CPU. It holds an ONNX Runtime of its own. |
| ONNX Runtime (`onnxruntime`) | 1.32.0 | MIT | Runs WD SwinV2 Tagger v3 on the CPU. It brings FlatBuffers 26.12.11 (Apache-2.0), Protocol Buffers 7.37.1 (BSD-3-Clause) and packaging. Its telemetry is on by default and is [switched off](runtime-contracts.md#speech-engines). The package has no types, so mypy does not check the calls. |
| NumPy | 2.5.5 | BSD-3-Clause, with parts under 0BSD, MIT, Zlib and CC0-1.0 | Carries the samples and the pixels to the engines. |

## Frontend

| Component | Version | License | Why |
| --- | --- | --- | --- |
| Node.js | 24, image `node:24.22.2-alpine` (build only) | MIT | Inside Angular's supported range `^24.15.0`. |
| Angular framework | 22.2.4 | MIT | Active until 2027-06. Zoneless by default since v21. Signal Forms stable since v22. |
| Angular CLI and `@angular/build` | 22.2.5 | MIT | Build and Vitest integration. |
| `@angular/aria` | 22.2.5 | MIT | Headless accessible listbox, menu, tabs, combobox. Not installed: `ob-tabs` implements the WAI-ARIA tabs pattern and the menus use the native popover API ([ADR 0057](decisions/0057-obsidian-bloom-2.md)). |
| `@angular/cdk` | 22.2.5 | MIT | Overlay, focus trap. Not installed: dialogs and drawers are the native `<dialog>` opened with `showModal()`, and the message list does its own windowing ([ADR 0043](decisions/0043-windowed-message-list-without-cdk-virtual-scroll.md)). |
| TypeScript | 6.0.3 | Apache-2.0 | Angular 22 requires `>=6.0 <6.1`. The npm `latest` tag is 7.0.2 and must not be used. |
| RxJS | 7.8.2 | Apache-2.0 | Required by Angular. Used only at HTTP and WebSocket boundaries. |
| tslib | 2.9.1 | 0BSD | TypeScript helpers, required by Angular with `importHelpers`. |
| `@hey-api/openapi-ts` | 0.99.0 | MIT | Generates API types from the backend OpenAPI document. `openapi-typescript` 7.13.0 is not used because its peer range stops at TypeScript 5. |
| `@fontsource-variable/inter` | 5.3.0 | OFL-1.1 | All text, titles and the brand included, bundled for offline use ([ADR 0057](decisions/0057-obsidian-bloom-2.md)). |
| `@fontsource/jetbrains-mono` | 5.3.0 | OFL-1.1 | Code, keyboard keys, identifiers and diagnostics. |
| `lucide-static` | 1.92.0 | ISC (Feather part MIT) | Lucide icons, copied at build time into the static sprite; no icon JavaScript ships ([ADR 0057](decisions/0057-obsidian-bloom-2.md)). |
| nginx | image `nginxinc/nginx-unprivileged:1.30.6-alpine` | BSD-2-Clause | Static files and reverse proxy, runs as non-root. The same image ends TLS in `lyrveil-https`. |

Rendering is client-side only. SSR adds a server without any benefit for a local
single-user app.

## Infrastructure and tools

| Tool | Version | License | Use |
| --- | --- | --- | --- |
| Docker Engine | 29.9.2 measured, API 1.45 or later required, for volume subpaths | Apache-2.0 | Containers. |
| Docker Compose | v5.6.1 measured, v2.30 or later required | Apache-2.0 | `gpus: all` and profiles. |
| uv | 0.13.6 | MIT or Apache-2.0 | Python lock files and installs. |
| Ruff | 0.17.3 | MIT | Lint and format. |
| mypy | 2.4.1 | MIT | `--strict`, with the Pydantic plugin. |
| pytest | 9.2.0 | MIT | Tests. `pytest-asyncio` and `pytest-cov` are not installed. |
| Hypothesis | 6.170.14 | MPL-2.0 | Property tests of the state machine. Development only, orchestrator only. |
| respx | 0.23.1 | BSD-3-Clause | HTTP stubs in unit tests. Orchestrator only. |
| Schemathesis | 4.33.0 | MIT | Contract tests from OpenAPI. |
| Vitest | 5.0.5 | MIT | Angular unit tests. |
| jsdom | 31.0.0 | MIT | DOM for Vitest through `ng test`. Development only. |
| ESLint and `@eslint/js` | 10.14.0 and 10.0.1 | MIT | Frontend lint, with the T-SEC-09 restrictions. Development only. |
| typescript-eslint | 8.72.1 | MIT | TypeScript rules. Its range `<6.1.0` accepts TypeScript 6.0.3. Development only. |
| angular-eslint | 22.6.0 | MIT | Angular and template rules, and the template parser. Development only. |
| Playwright | 1.64.1 | Apache-2.0 | End-to-end tests. |
| `@axe-core/playwright` | 4.14.0 | MPL-2.0 | Accessibility checks. Development only. |
| shellcheck | Debian package | GPL-3.0 | Linting of shell scripts inside images. Development only, not distributed. |
| PSScriptAnalyzer | Pinned at P01 | MIT | Linting of the Windows scripts. Development only. |
| Pester | Pinned at P01 | Apache-2.0 | Tests of the Windows scripts. Development only. |
| gitleaks | v8.30.1 | MIT | Secret scan. |
| Mermaid CLI (`@mermaid-js/mermaid-cli`) | 11.12.0 | MIT | Syntax check of every Mermaid diagram in CI. Development only. It runs in every CI run. |
| pip-audit | 2.10.1 | Apache-2.0 | Python advisories. |
| pip-licenses | 5.5.5 | MIT | Python license report. |
| license-checker-rseidelsohn | 5.0.1 | BSD-3-Clause | npm license report. |

The orchestrator's async tests run with the pytest plugin of AnyIO, which HTTPX already brings, so its test stage
does not install pytest-asyncio.

## Alternatives considered

| Topic | Alternative | Why not |
| --- | --- | --- |
| Queue | Redis, Celery, RQ | A new service for one process. SQLite gives durable jobs ([ADR 0010](decisions/0010-job-queue-and-scheduling-policy.md)). |
| Database | PostgreSQL | Excluded by the requirements. One writer on one machine does not need it. |
| Memory search | Embeddings, vector database | Excluded by the requirements. FTS5 with stemming comes first ([ADR 0011](decisions/0011-memory-retrieval-fts5-without-embeddings.md)). |
| Model switching | KoboldCpp `--admin`, ComfyUI `POST /free` | Weaker guarantee than stopping the process ([ADR 0005](decisions/0005-exclusive-gpu-by-container-lifecycle.md)). |
| Text endpoint | `/v1/chat/completions` | Each model family needs its own exact template, and one GGUF has none. `/api/v1/generate` gives full control over the prompt ([ADR 0025](decisions/0025-prompt-templates-per-model-family.md)). |
| Forms | Reactive Forms | Signal Forms are the current recommendation for new Angular 22 forms. |
| UI library | Angular Material, PrimeNG | Their visual language fights Obsidian Bloom 2. The few patterns needed are small `ob-` primitives on native elements ([Design system](design-system.md#primitives)). |
| i18n | `@angular/localize`, Transloco | Compile-time locales or a dependency for a single-language 1.0. A small signal-based service suffices ([Frontend](frontend.md#text-and-translation)). |
