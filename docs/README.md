# Documentation

**Status (2026-12-26): the design is complete, and the application is built through phase P20 and runs with the real
models on the reference machine. P07.7, P07.8 and most of phases P21 to P30 are written, and their automated tests
outside the `docker` level passed on 2026-12-25 and 2026-12-26 with stand-ins for the models ([P21 to
P28](verification/2026-12-25-automated-levels.md), [P29](verification/2026-12-26-look-from-a-picture.md),
[P30](verification/2026-12-26-photo-that-the-character-offers.md)). What needs Docker on Windows, the graphics card, a
phone or the owner has not run: [the checks still to run](pending-checks.md) are listed. Version 1.0 is not released.**
These documents describe the target system and record what each phase delivered. "Planned" and "not delivered" mean not
yet built. Measured facts are marked as such, and a result that needs the real GPU says whether it has run. The
[roadmap](roadmap.md) gives the state of each phase, and the [reconciliation of
2026-11-09](verification/2026-11-09-documentation-reconciliation.md) records an earlier correction of these documents.

## Start here

| Document | Purpose |
| --- | --- |
| [Requirements](requirements.md) | What the product must do, with stable identifiers and acceptance criteria |
| [Architecture](architecture.md) | Components, invariants, flows and failure domains |
| [Roadmap](roadmap.md) | Phases, tasks and exit checks |
| [Risks](risks.md) | Open questions (none), assumptions and risks |
| [Traceability](traceability.md) | Requirement to design, phase and test |
| [Glossary](glossary.md) | Terms |

## Design

| Document | Purpose |
| --- | --- |
| [Technology choices](technology.md) | Stack, exact versions, licenses and alternatives |
| [Runtime contracts](runtime-contracts.md) | Verified flags and endpoints of KoboldCpp, ComfyUI, the speech service, Docker and NVML |
| [Model catalog](models.md) | Selectable text and image profiles, defaults per tier, custom files and memory estimates |
| [Data model](data-model.md) | Tables, indexes, full-text search and deletion policy |
| [APIs](api.md) | REST, event WebSocket and control API |
| [Backend](backend.md) | Packages, services, ports and concurrency |
| [Frontend](frontend.md) | Angular structure, routes, state and the ten screens |
| [Design system](design-system.md) | Obsidian Bloom 2 tokens, type, icons, primitives, breakpoints, layouts and accessibility |

## Subsystems

| Document | Purpose |
| --- | --- |
| [Character system](character-system.md) | Creator, card schema, avatars and exchange format |
| [Memory engine](memory-engine.md) | Layers, extraction, retrieval, contradictions, summaries and context |
| [Consistency engine](consistency-engine.md) | Rules, state manager, versioning, reply normalization, reply checks and the consistency protocol |
| [Prompting and language](prompting.md) | Prompt layout, templates, length bands, samplers, structured output and Italian quality |
| [Image generation](image-generation.md) | Modes, structured scenes, identity and wardrobe, tag vocabulary, workflow and persistence |
| [GPU orchestration](gpu-orchestration.md) | State machine, leases, scheduling, recovery |
| [Proactive messages and time](scheduler.md) | Scheduler, limits and missed events |

## Running and releasing

| Document | Purpose |
| --- | --- |
| [Operations](operations.md) | Install, scripts, Compose, images, backup and troubleshooting |
| [Configuration](configuration.md) | Environment, launch files and settings |
| [Testing](testing.md) | Levels, commands and full test catalog |
| [Checks still to run](pending-checks.md) | What waits for the computer with the graphics card, a phone or a person |
| [Demo screenshots](screenshots.md) | How the README screenshots are regenerated from demo data |
| [Security and privacy](security.md) | Threat model, controls and residual risks |
| [Licensing](licensing.md) | Lyrveil, runtimes, models, dependencies and fonts |
| [Publishing](publishing.md) | Repository rules, first push and pre-release audit |

## Records

| Document | Purpose |
| --- | --- |
| [Decisions](decisions/README.md) | One ADR per material decision |
| [Environment, 2026-11-01](verification/2026-11-01-environment.md) | What was measured on the reference machine |
| [Documentation checks, 2026-11-01](verification/2026-11-01-documentation.md) | Checks run on this documentation |
| [Environment and upstream, 2026-11-05](verification/2026-11-05-environment.md) | RAM upgrade, model catalog sources and the Windows-only setup |
| [Consistency and images, 2026-11-06](verification/2026-11-06-consistency-and-images.md) | Upstream facts behind ADRs 0031 to 0036, and the documentation checks |
| [Test command and lint, 2026-11-06](verification/2026-11-06-lint.md) | First runs of `scripts\lyrveil.cmd test lint` and `test unit` |
| [WSL2 memory, 2026-11-06](verification/2026-11-06-wsl-memory.md) | The memory Docker sees with the 32 GB `.wslconfig`: 23.47 GiB |
| [Backend skeleton, 2026-11-06](verification/2026-11-06-backend-skeleton.md) | Backend lock, images, lint gates and unit tests |
| [Backend persistence, 2026-11-06](verification/2026-11-06-backend-persistence.md) | SQLite WAL and FTS5 check, Alembic baseline, health routes and the integration level |
| [Orchestrator state machine, 2026-11-06](verification/2026-11-06-orchestrator-state-machine.md) | Orchestrator lock, test stage, gates and the T-ORC-01 tests of the transition table |
| [Container gate, 2026-11-06](verification/2026-11-06-container-gate.md) | HTTPX in the orchestrator lock, the T-ORC-07 tests of `ContainerGate` and the Docker socket scans of the orchestrator and the backend |
| [Control API, 2026-11-06](verification/2026-11-06-control-api.md) | FastAPI and nvidia-ml-py in the orchestrator lock, the preflight thresholds and the T-ORC-10 tests of the control API token |
| [Frontend shell, 2026-11-06](verification/2026-11-06-frontend-shell.md) | Frontend lock, strict build, lint gates with T-SEC-09, and the first Vitest runs |
| [API types and WebSocket client, 2026-11-06](verification/2026-11-06-api-types-and-socket.md) | Committed OpenAPI document, generated types and their lint check, error mapping and the event socket tests |
| [Core Compose services, 2026-11-06](verification/2026-11-06-compose-core.md) | `docker compose config` and `build` of the three core services, and what has not run |
| [Fake runtimes, 2026-11-06](verification/2026-11-06-fake-runtimes.md) | The fakes of `tests/fakes/`, `compose.test.yaml` and the Docker test of the production images, and what has not run |
| [End-to-end level, 2026-11-06](verification/2026-11-06-e2e-level.md) | The Playwright smoke test against `compose.test.yaml`, the cleanup of the test project, and what has not run |
| [Setup and the docker level, 2026-11-06](verification/2026-11-06-setup.md) | `setup.cmd` run twice against a test project, the preflight advice, the `.env` ACL, T-DCK-06, T-DCK-07 and T-DCK-13 |
| [Lifecycle commands, 2026-11-06](verification/2026-11-06-lifecycle.md) | `start.cmd`, `stop.cmd`, `restart.cmd`, `status.cmd` and `logs.cmd` against a test project, T-DCK-01 to T-DCK-05, and what has not run |
| [Models command, 2026-11-07](verification/2026-11-07-models.md) | `scripts\lyrveil.cmd models` against a local HTTPS test server, T-DCK-11, and what has not run |
| [Import, backup and restore, 2026-11-07](verification/2026-11-07-data-files.md) | `import-model`, `backup` and `restore`, the `cli.py` backup commands, their unit tests, and what has not run |
| [P01 exit, 2026-11-07](verification/2026-11-07-p01-exit.md) | The `unit`, `integration`, `e2e`, `docker` and `lint` levels with result counts, WAL and FTS5 in the real image, the contract test fix, and what has not run |
| [P02 exit, 2026-11-07](verification/2026-11-07-p02-exit.md) | The `unit`, `integration`, `e2e` and `lint` levels with the tests named by the exit, and the hardware part that has not run |
| [P03 exit, 2026-11-07](verification/2026-11-07-p03-exit.md) | The `unit`, `integration`, `e2e`, `docker` and `lint` levels with the tests named by the exit, and the hardware and manual part that has not run |
| [P04 exit, 2026-11-07](verification/2026-11-07-p04-exit.md) | The `unit`, `integration`, `e2e` and `lint` levels with the memory and consistency tests, and the quality part that has not run |
| [P05 exit, 2026-11-07](verification/2026-11-07-p05-exit.md) | The `unit`, `integration`, `e2e`, `docker` and `lint` levels with result counts, the fixes to two specs and one Pester file, and the hardware and quality parts that have not run |
| [P06 exit, 2026-11-08](verification/2026-11-08-p06-exit.md) | The `unit`, `integration`, `e2e`, `docker` and `lint` levels with result counts, the fixes to one integration test, two specs and one Pester file, and the hardware part that has not run |
| [P07 exit, 2026-11-09](verification/2026-11-09-p07-exit.md) | The `unit`, `integration`, `e2e` and `lint` levels with result counts, T-MSG-10 and T-SCH-01 to T-SCH-07 by file, the fixes to three tests and one spec, the e2e failures that were not explained, and the `docker` level that did not finish |
| [Documentation reconciliation, 2026-11-09](verification/2026-11-09-documentation-reconciliation.md) | P08.6: the statements corrected to match the delivered code, the lint run, and what was not checked |
| [Pre-publication audit, 2026-11-11](verification/2026-11-11-release.md) | P09.1: the dependency audits (Python clean, 14 npm advisories in development tools pending the owner), gitleaks over the whole history (10 fake test values reviewed), blob sizes, history, licenses outside the policy list, ignore rules, and the items left for P09.5 |
| [P08 automated exit, 2026-11-10](verification/2026-11-10-p08-exit.md) | The `unit`, `e2e` and `lint` levels with result counts, T-QLT-03 and T-QLT-04 by spec, the color check, the review that no control lacks behavior, the defects found and fixed, and the hardware and quality part that has not run |
| [P10 automated exit, 2026-11-27](verification/2026-11-27-p10-exit.md) | The `unit`, `integration`, `e2e` and `lint` levels with result counts, T-CRD-01 to T-CRD-09 by file, the fixtures and the round trip, the three defects found and fixed, and the manual part (P10.EXIT-HW) that has not run |
| [P11 automated exit, 2026-11-27](verification/2026-11-27-p11-exit.md) | The `unit`, `integration`, `e2e` and `lint` levels with result counts, T-PSN-01 to T-PSN-06 by file, T-MOD-05 with block 10, and the manual part (P11.EXIT-HW) that has not run |
| [P12 automated exit, 2026-11-27](verification/2026-11-27-p12-exit.md) | The `unit`, `integration`, `e2e` and `lint` levels with result counts, T-LOR-01 to T-LOR-08 by file, the three defects found and fixed, and what has not run (P12.6 and P12.EXIT-HW) |
| [GPU level, 2026-11-25](verification/2026-11-25-gpu-level.md) | GPU.1: the first run of `scripts\lyrveil.cmd test gpu`, T-GPU-01 for both runtimes with the NVML samples, the cleanup, and what has not run |
| [Text profiles on the GPU, 2026-11-25](verification/2026-11-25-gpu-text-profiles.md) | GPU.2: T-GPU-02 to T-GPU-04 for four text profiles, with VRAM, peak, RAM, margin rule, tokenization fixtures, streaming and abort, the [results file](verification/2026-11-25-gpu-text-profiles.json), the failed first run, and what was not measured |
| [The Rocinante profiles on the GPU, 2026-11-25](verification/2026-11-25-rocinante-default-gpu.md) | DROP.1: T-GPU-02 to T-GPU-04 for both Rocinante profiles at context 12288, the version-2 tuning procedure and T-GPU-14 for `rocinante-x-12b`, and what did not run in one go |
| [VRAM tuning procedure, 2026-11-25](verification/2026-11-25-p02-7-vram-tuning.md) | P02.7: every trial of the version-2 procedure for `rocinante-x-12b` over three selector runs, the computed decisions, T-GPU-14, the catalog's measured `vram_preferred_mib`, the default rule, and what did not run |
| [Structured output on the GPU, 2026-11-25](verification/2026-11-25-gpu-structured-output.md) | GPU.4: T-GPU-05, three character drafts under the job's grammar on `rocinante-x-12b`, validated by the job's own check, with times, speeds, the grammar's 3.3 % cost against a generation without it, and what was not covered |
| [Image profiles on the GPU, 2026-11-25](verification/2026-11-25-gpu-image-profiles.md) | GPU.5: T-GPU-06 and the real-GPU part of T-IMG-14 for the three catalog image profiles, with ComfyUI start, checkpoint load, render time and peak VRAM per preset, the preset rule computed from them (**Alta** stays the default), and the limits |
| [Mode switches on the GPU, 2026-11-25](verification/2026-11-25-gpu-mode-switches.md) | GPU.6: T-GPU-07 to T-GPU-09 with the test-only orchestrator and the real backend, the measured switch times, the image runtime restart fault it found and its fix, and the limits |
| [Stop and offline stack on the GPU, 2026-11-26](verification/2026-11-26-gpu-resilience.md) | GPU.7: T-GPU-11 (the code of `stop.cmd`, no orphan process, the memory given back) and T-GPU-12 (internal networks only, probed, with replies and an image), what still needs a manual unplug, and why T-GPU-10 is pending GPU.7b |
| [Quality level smoke runs, 2026-11-26](verification/2026-11-26-quality-level.md) | QLT.1: the first `scripts\lyrveil.cmd test quality` runs, short mode on `rocinante-x-12b`. T-QLT-05 passed once with C6 and the SmartCache rule (0 kept), and a second run missed C1 at 11 of 12. T-QLT-06 missed: 0 of 5 expected items found, all outputs valid. They are no catalog evidence, and the full runs have not been made |
| [Image grid and identity protocol smoke run, 2026-11-26](verification/2026-11-26-image-quality.md) | QLT.3: `scripts\lyrveil.cmd test quality ImageGrid short illustrious-xl-v2.0` rendered 13 cells (the grid settings and sizes, the identity pair, PAG at two scales), wrote the blind sheet and imported it unfilled (exit 1). It is no catalog evidence: the full run, the owner's review and every verdict are pending |
| [Measuring and tuning on the GPU, 2026-11-25](verification/2026-11-25-gpu-tuning.md) | GPU.3: T-GPU-14 and steps 1 to 9 for three text profiles over twelve partial runs, with every trial's numbers, the computed decisions (level, context, batch, `MOE_CPU_LAYERS`, mmap, KV type), and the combinations and checks that were not run |
| [Image runtime image, 2026-11-07](verification/2026-11-07-image-runtime.md) | The ComfyUI image of P05.1: the lock, the build checks, a CPU start in a build stage, and what has not run |
| [Extraction on Rocinante X, 2026-12-09](verification/2026-12-09-extraction-rocinante.md) | T-QLT-06 on `rocinante-x-12b`: `extraction.v3` found 3 of 43 items, `extraction.v5` 39 of 43 with all four targets met |
| [Image settings, NoobAI and `solo`, 2026-12-09](verification/2026-12-09-image-quality-tags.md) | Six **Alta** changes, `noobai-xl-1.1` against `illustrious-xl-v2.0` on 18 prompts, `solo` after the subject tag, the owner's blind page and the hand-error tags, judged by the agent |
| [`start.cmd` and the image launch file, 2026-12-15](verification/2026-12-15-start-orchestrator-and-image-launch.md) | P06.7: the `lint`, `unit` and `integration` levels and the two `docker` files that changed, with result counts, the new tests run against the old code, the backend's image launch file read by the real image runtime's entrypoint, and what has not run (`start.cmd` on a real installation, a real reply and image) |
| [English interface and showcase, 2026-12-16](verification/2026-12-16-p14-english-interface-and-showcase.md) | P14: the English catalog, the language menu and its checks, and the showcase screenshots from the real models with what each run found |
| [Obsidian Bloom 2 port, 2026-12-15](verification/2026-12-15-p13-obsidian-bloom-2-port.md) | P13, one section per step with result counts: from P13.1, the style check rules, to P13.12, the old token names removed, the phone spec, the final documents, every test level, the notices check and the screenshots |
| [Image models, 2026-12-24](verification/2026-12-24-image-models.md) | P26.1: public sources on image models for anime and realistic characters on a 12 GB card, the two verdicts, what is measured and what is only opinion, and the claims that did not hold. No model was run |
| [Quantized model files, 2026-12-24](verification/2026-12-24-quantized-models.md) | P27.5: public sources on smaller files for the image and text models, which file to use for each, the candidates with their sizes and hashes, and the rules of the measurement that each must pass. No model was run |
| [Automated levels of P21 to P28 on GitHub, 2026-12-25](verification/2026-12-25-automated-levels.md) | The `lint`, `unit`, `integration` and `e2e` levels on the hosted runners, the seven defects of the product found and repaired, and what has not run (`docker`, `gpu`, `quality`, a real phone) |
| [The look from a picture on GitHub, 2026-12-26](verification/2026-12-26-look-from-a-picture.md) | The automated tests of P29.1 to P29.6 on the hosted runners, what took the place of the model that reads a picture, and what has not run |
| [The photo that a character offers on GitHub, 2026-12-26](verification/2026-12-26-photo-that-the-character-offers.md) | The automated tests of P30.1 to P30.5 on the hosted runners, what took the place of the models, and what has not run |
| [One anime house style, 2026-12-16](verification/2026-12-16-house-style.md) | P17: the style drift of stored images, the candidate styles on fixed seeds, and the style that was chosen |
| [The `elderly` age band, 2026-12-16](verification/2026-12-16-elderly-age-band.md) | Six renders on NoobAI-XL 1.1 before and after the change of the age tag, read by eye |
| [Deletion and debug mode in the real app, 2026-12-16](verification/2026-12-16-p16-1-real-app.md) | P16.1: the debug mode on two text models, a deleted chat and character with no trace left, and what was not verified |
| [The character writes from the phone, 2026-12-17](verification/2026-12-17-p19-2-phone-chat.md) | P19.2: in-person replies from 18 of 20 to 0 of 20 on Melody 26B-A4B |
| [Asking to see, 2026-12-17](verification/2026-12-17-p19-3-asking-to-see.md) | P19.3: the photo request detector on two phrase sets, and requests in the real app |
| [Scene coherence, 2026-12-17](verification/2026-12-17-p19-4-scene-coherence.md) | P19.4: place and clothes kept between photos, on a design set and a held-out set |
| [What a photo shows, 2026-12-17](verification/2026-12-17-p19-5-photo-subject.md) | P19.5: prompts that match the request, and nine photos through the real job |
| [Hands and bare feet, 2026-12-17](verification/2026-12-17-p19-6-hands-and-feet.md) | P19.6: prompt variants on fixed seeds, and how they were judged |
| [The character picture, 2026-12-17](verification/2026-12-17-p20-character-picture.md) | P20: the backend suite, the `lint` and `e2e` levels, and imports in the real app on the demo volume |
