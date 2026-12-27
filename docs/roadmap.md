# Roadmap

Each phase leaves the project coherent and startable. Check an item only after its exit checks pass, and link dated evidence from `docs/verification/`.

The checks that still wait for the graphics card, a phone or a person are in [Checks still to run](pending-checks.md).

| Phase | Result | State |
| --- | --- | --- |
| P00 | Complete design documentation | Done |
| P01 | Foundations: empty app starts, stops and restarts cleanly | Done |
| P02 | A real streaming chat with the default text profile | In progress: automated exit, P02.7 and the GPU tests passed; the long Italian chat across a reload and a restart (P02.EXIT-HW) pending |
| P03 | Characters: Creator, profiles, avatars by upload, import and export | In progress: automated exit and T-GPU-05 passed; the manual run (P03.EXIT-HW) pending |
| P04 | Memory and consistency | In progress: automated exit passed; of the quality part (P04.10), the extraction evaluation passed on the default profile, the rest pending |
| P05 | Images in messages | In progress: automated exit and T-GPU-06 passed; the manual acceptance (P05.EXIT-HW) and the grid and identity protocol (P05.8) pending |
| P06 | Automatic GPU orchestration and recovery | In progress: automated exit, T-GPU-07 to T-GPU-09, T-GPU-11 and T-GPU-12 passed; T-GPU-10 and the manual acceptance (P06.EXIT-HW) pending |
| P07 | Proactive messages and messaging details | In progress: automated exit passed; the settings routes and screens (P07.7) wait on a first message from a real model |
| P08 | Obsidian Bloom polish, responsive layout, accessibility | In progress: automated exit passed; hardware and quality part (P08.EXIT-HW) pending |
| P09 | Audit and public release | In progress: P09.1 to P09.4 done; the clean-clone acceptance run (P09.5) and the release (P09.6) pending |
| P10 | Version 1.1: Character Card import and export | Removed on 2026-12-17 by [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md); replaced by P20 |
| P11 | Version 1.1: user personas | In progress: automated exit passed; manual part (P11.EXIT-HW) pending |
| P12 | Version 1.1: worlds and lore | In progress: automated exit passed; quality part (P12.6) and manual part (P12.EXIT-HW) pending |
| P13 | Obsidian Bloom 2 redesign of the interface | Done: P13.1 to P13.12 |
| P14 | English interface and showcase screenshots | Done: P14.1 to P14.4 |
| P15 | Characters that live in real time | In progress: built; a night chat and a morning chat with a real model pending |
| P16 | Definitive deletion and debug mode | In progress: built and tried in the real app; the removal of the older Windows backup copies pending |
| P17 | One anime house style | In progress: built; new images in the real app pending |
| P18 | An avatar for every import | In progress: built; an import in the real app pending |
| P19 | Speed, coherence and photo requests | In progress: P19.1 to P19.6 built and measured; the owner's own chats and photos pending |
| P20 | Lyrveil's own character format: the character picture instead of the Character Cards | Done: P20.1 and P20.2 |
| P21 | Long-term coherence: the phone rule and the memory of long chats | In progress: P21.1 to P21.13 written and their automated tests passed; the real chats and the measurements pending |
| P22 | Backend functions that no screen offers | In progress: P22.3 to P22.8 done; P22.1 waits on a `docker` test, P22.2 on a real run with two checkpoints |
| P23 | Group conversations | In progress: built before its measurement, as the owner asked on 2026-12-25; P23.3 to P23.6 and P23.8 to P23.11 done; T-QLT-11 and T-QLT-06 with `group` pending |
| P24 | Voice messages | In progress: P24.4, P24.5 and P24.8 to P24.10 done; the others written, with the `docker` level, the two real models, the ten voices and the phones pending |
| P25 | Long memory and daily use: the defects and the small ideas found by the study of similar projects | In progress: P25.1 to P25.3, P25.7 to P25.9, P25.11, P25.12 and P25.14 to P25.17 done; `test quality LongMemory` (P25.4 to P25.6 and P25.10), a check of P25.13 with the real model and T-DCK-15 in the `docker` level (P25.18) pending |
| P26 | Realistic characters beside the anime ones | In progress: P26.2 to P26.4 and P26.6 done; the first realistic pictures and the blind comparison pending; P26.9 is for later |
| P27 | Models chosen and downloaded inside the app | In progress: P27.1 to P27.4 and the launch key of P27.5 written and their tests outside the `docker` level passed; that level, a real download and the first pictures pending; smaller files (rest of P27.5) wait for a measurement |
| P28 | A character from a few words, with its portrait | In progress: P28.5 done; P28.1 to P28.4 written and their automated tests passed; a real model pending |
| P29 | The look of a character from a picture | In progress: P29.1 and P29.2 done; P29.3 to P29.6 written and their automated tests passed; the real model on the owner's PC pending |
| P30 | A photo that the character offers | In progress: P30.1 to P30.5 done; the real model on the owner's PC pending |
| P31 | Worlds and scenarios together, and the chats of one world | In progress: P31.1 to P31.7 written, their tests pending; the check on the owner's PC (P31.8) to do |
| P32 | A character that starts from a Character Card | In progress: P32.1 to P32.4 written, their tests pending; the owner's PC to do |
| P33 | Groups of up to six characters | In progress: P33.1 to P33.6 written, their automated tests pending; the owner's PC (P33.7) to do |
| P34 | Sound effects | In progress: P34.1 to P34.3 written, their tests wait for GitHub; the owner has not heard them |

Through P03, the project delivers the complete working path from character creation to persistent conversation. Later phases add advanced memory, images and orchestration on top of it.

P10 to P12 make version 1.1. They were planned on 2026-11-27 at the owner's request, in this order ([ADRs 0047 to 0049](decisions/README.md)). Work on them can start before P09 ends, but `v1.1.0` is tagged only after `v1.0.0`. On 2026-12-17 [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) removed the Character Cards of P10, and P20 replaced them with the character picture.

## P00: Documentation

**Depends on:** nothing. **Areas:** docs, repository hygiene.

- [x] P00.1 Examine the environment and record measurements.
- [x] P00.2 Verify runtimes, models and licenses at official sources.
- [x] P00.3 Write requirements, design, operations and test documents.
- [x] P00.4 Record decisions as ADRs. Leave no open question.
- [x] P00.5 Configure `.gitignore`, `.dockerignore` and `.gitattributes` before the first commit.
- [x] P00.6 Check links, placeholders, requirement coverage and secrets.
- [x] P00.7 Revise for the 32 GB RAM upgrade: selectable model profiles, prompt templates per model family, two-pass
  image rendering, new hardware tiers and the KoboldCpp `v1.124.2` pin (ADRs 0024 to 0028).
- [x] P00.8 Revise for operation from Windows on `C:` with Docker volumes, after measuring storage speed, and record the
  KoboldCpp efficiency levers that P02 measures (ADRs 0029 and 0030).
- [x] P00.9 Revise for characters that stay consistent on every text profile, and for anime image quality. The revision
  covers six areas (ADRs 0031 to 0036):
  - a stable prompt prefix with an anchor before each reply;
  - the reply normalizer and the identity checks;
  - the voice fields;
  - the consistency and extraction protocols;
  - a structured visual identity with a tag vocabulary;
  - structured scenes and captions in the character's voice.

Exit: every requirement maps to a design document, a phase and a test. Link and placeholder checks pass. No private data or weights in the repository.

Evidence:

- [environment](verification/2026-11-01-environment.md);
- [documentation checks](verification/2026-11-01-documentation.md);
- [2026-11-05 revision](verification/2026-11-05-environment.md);
- [2026-11-06 revision](verification/2026-11-06-consistency-and-images.md).

## P01: Foundations

**Depends on:** P00. **Areas:** repository, Docker, backend, orchestrator, frontend.

- [x] P01.1 Apply the `.wslconfig` for the machine's tier. On the reference machine the 32 GB values were applied on 2026-11-05, and Docker sees 23.47 GiB ([evidence](verification/2026-11-05-environment.md#after-the-changes)). The P01 exit check confirms it.
- [x] P01.2 Create the repository structure, `.env.example`, the `.gitattributes` rules for `.cmd` and `.ps1`, and `compose.yaml` with the three core services and the external volumes.
- [x] P01.3 Backend skeleton: FastAPI, settings, structured logging, SQLite with verified WAL and FTS5, Alembic baseline, health routes.
- [x] P01.4 Orchestrator skeleton: state machine table, `ContainerGate`, `GPUResourceMonitor`, control API with token, preflight.
- [x] P01.5 Frontend skeleton: Angular 22 zoneless shell, routes, tokens, fonts, API types, WebSocket client.
- [x] P01.6 Scripts: `setup.cmd`, `start.cmd`, `stop.cmd`, `restart.cmd`, `status.cmd`, `logs.cmd`, and `scripts\lyrveil.ps1` with `models` driven by the model catalog, `import-model`, `backup`, `restore` and `test`.
- [x] P01.7 Security baseline: Host and Origin checks, headers, internal networks, non-root containers.
- [x] P01.8 Fakes, CI, lint and type gates. CI also checks documentation links, anchors, requirement coverage and Mermaid diagrams.

Exit: T-ORC-01, T-ORC-07, T-ORC-10, T-SEC-01, T-SEC-02, T-SEC-09, T-DCK-01 to T-DCK-11, T-DCK-13 pass. `.\start.cmd` opens an empty app at `http://localhost:4200`, and `status.cmd` reports it. FTS5 and WAL are verified in the real image.

Evidence:

- [WSL2 memory](verification/2026-11-06-wsl-memory.md);
- [backend skeleton and gates](verification/2026-11-06-backend-skeleton.md);
- [backend persistence and health routes](verification/2026-11-06-backend-persistence.md);
- [orchestrator package and state machine](verification/2026-11-06-orchestrator-state-machine.md);
- [container gate](verification/2026-11-06-container-gate.md);
- [control API, GPU monitor and preflight](verification/2026-11-06-control-api.md);
- [P01 exit: the `unit`, `integration`, `e2e`, `docker` and `lint` levels, WAL and FTS5 in the real image](verification/2026-11-07-p01-exit.md). `.\start.cmd` and `status.cmd` on the real project at `http://localhost:4200` were not run there; the `docker` level ran the same code on a test project.

## P02: Working chat

**Depends on:** P01. **Areas:** LLM runtime, messaging.

- [x] P02.1 `docker/llm` image from the pinned binary. Confirm the unpacked launcher and read-only root.
- [x] P02.1a `config/model-catalog.json`, its validator and the tier defaults, including `swa_padding`, `smart_cache`, `quality_evidence` and the `generic` preset.
- [x] P02.2 Orchestrator loads and stops the LLM. Leases.
- [x] P02.3 `KoboldCppRuntime`: stream, generate, token count, abort. `PromptFormatter` for `gemma4`, `mistral_v3_tekken` and `chatml`, with the stable prefix, the frame of the dynamic context and the anchor ([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)).
- [x] P02.4 Job queue with persistence and retries.
- [x] P02.5 Conversations, messages, variants, streaming over WebSocket, search.
- [x] P02.6 Chat list and conversation screens with a built-in minimal character form.
- [x] P02.7 Run the [VRAM tuning procedure](gpu-orchestration.md#measuring-and-tuning) with the speed rule and the [efficiency levers](decisions/0030-koboldcpp-efficiency-levers.md). Record the numbers and update the catalog's VRAM values. Apply the [default rule](models.md#defaults-and-how-they-can-change).

Exit: T-MSG-01 to T-MSG-09, T-MSG-11 to T-MSG-13, T-ORC-03, T-SEC-03, T-SEC-06, T-MOD-01, T-MOD-02 and T-MOD-05 pass. T-GPU-01 to T-GPU-04 and T-GPU-14 pass on the reference machine. A long Italian chat with the default text profile survives a page reload and an application restart.

Evidence:

- [P02 automated exit: the `unit`, `integration`, `e2e` and `lint` levels, with the tests named by the exit](verification/2026-11-07-p02-exit.md). The `docker` level was not run there, and the hardware part (T-GPU-01 to T-GPU-04, T-GPU-14, the long Italian chat across a reload and a restart) is pending with P02.7 and P02.EXIT-HW, so the phase is not done.
- [GPU level](verification/2026-11-25-gpu-level.md), [Rocinante profiles](verification/2026-11-25-rocinante-default-gpu.md) and [VRAM tuning](verification/2026-11-25-p02-7-vram-tuning.md), 2026-11-25: T-GPU-01 to T-GPU-04 and T-GPU-14 passed. Only the long Italian chat of P02.EXIT-HW is left.

## P03: Characters

**Depends on:** P02. **Areas:** Character Creator, profile, assets, data.

- [x] P03.1 Full card, traits, communication and visual fields, versions, diff, restore and locks. The card includes the
  voice fields of [ADR 0033](decisions/0033-card-fields-for-a-model-independent-voice.md), and the identity slots and wardrobe
  of [ADR 0035](decisions/0035-structured-visual-identity-and-wardrobe.md).
- [x] P03.2 Creator screens with Signal Forms, profile screen, duplicate, archive and purge.
- [x] P03.3 Assisted creation with grammar, validation and repair.
- [x] P03.4 Upload, crop, variants and primary avatar.
- [x] P03.5 Exchange format, import, export and JSON Schema.
- [x] P03.6 Content guard for character data. Demo characters.
- [x] P03.7 Multiple conversations per character, scenarios, backup and restore.

Exit: T-CHR-01 to T-CHR-11, T-CHR-13, T-CHR-14, T-SEC-04, T-SEC-05, T-SEC-07, T-SEC-08, T-DCK-12 pass. T-GPU-05 passes. AC-01 to AC-06, AC-08 to AC-10 and AC-16 hold in a manual run, with an uploaded avatar.

Evidence:

- [P03 automated exit: the `unit`, `integration`, `e2e`, `docker` and `lint` levels, with the tests named by the exit, T-DCK-12 included](verification/2026-11-07-p03-exit.md). The hardware and manual part (T-GPU-05, and AC-01 to AC-06, AC-08 to AC-10 and AC-16 in a manual run with an uploaded avatar) is pending with P03.EXIT-HW, so the phase is not done.
- [Structured output on the GPU](verification/2026-11-25-gpu-structured-output.md), 2026-11-25: T-GPU-05 passed.

## P04: Memory

**Depends on:** P03. **Areas:** memory engine, consistency engine, Memory Studio.

- [x] P04.1 Memory tables, FTS5, stemming and stop-word lists.
- [x] P04.2 Extraction pipeline with idempotency, consistency rules and tombstones.
- [x] P04.3 `FtsMemoryRetriever` and scoring.
- [x] P04.4 Progressive summaries and rollups.
- [x] P04.5 Full `ContextBuilder` with runtime token counts, length bands and the anchor.
- [x] P04.6 `CharacterStateManager`, bounded updates, replay.
- [x] P04.7 Invalidation and re-evaluation.
- [x] P04.8 Reply normalizer, reply checks V1 to V13 with the corrective generation, and adaptive notes ([ADR 0032](decisions/0032-model-independent-reply-normalization.md)).
- [x] P04.9 Memory Studio, including diagnostic mode.
- [ ] P04.10 Run the Italian quality protocol, the consistency protocol and the extraction evaluation on the catalog
  profiles, with the SWA padding and SmartCache measurements. Apply the verified-profile rule and record
  `quality_evidence` ([ADR 0034](decisions/0034-character-consistency-protocol-and-verified-profiles.md)).

Exit: T-MEM-01 to T-MEM-23, T-CON-01 to T-CON-06, T-CON-08 to T-CON-11 pass. T-QLT-01 meets its targets or records the tuning and repeat. T-QLT-05 and T-QLT-06 meet their hard targets on every profile that stays in the catalog. AC-11 and AC-12 hold.

Evidence:

- [P04 automated exit: the `unit`, `integration`, `e2e` and `lint` levels, with T-MEM-01 to T-MEM-23, T-CON-01 to T-CON-06 and T-CON-08 to T-CON-11, and AC-11 and AC-12 through their tests](verification/2026-11-07-p04-exit.md). The `docker` level was not run there. The quality part (T-QLT-01, T-QLT-05, T-QLT-06 on the catalog profiles) is pending with P04.10, so the phase is not done.
- [Extraction on Rocinante X](verification/2026-12-09-extraction-rocinante.md), 2026-12-09: T-QLT-06 met its targets on `rocinante-x-12b`; `rocinante-12b-v1.1`, T-QLT-01 and the full T-QLT-05 have not run.

## P05: Images

**Depends on:** P04. **Areas:** ComfyUI, visual pipeline, gallery.

- [x] P05.1 `docker/image` from the pinned commit, with a lock file.
- [x] P05.2 `ComfyUiRuntime`, workflow templates for **Alta** and **Rapida** and their tiled variants, and progress for both passes.
- [x] P05.3 `VisualConsistencyService`, the tag vocabulary with token counts, the sanitizer, structured profile translation and the scene filter ([ADR 0035](decisions/0035-structured-visual-identity-and-wardrobe.md)).
- [x] P05.4 `image_request` job with `ImageScene`, the caption in the character's voice and aspect `auto`, persistence, thumbnails and message integration ([ADR 0036](decisions/0036-structured-image-scenes-and-measured-levers.md)).
- [x] P05.5 Manual mode, detector, contextual mode switched off, character mode and avatar generation.
- [x] P05.6 Gallery.
- [x] P05.7 Mode switching through the orchestrator's normal path, with exclusivity enforced. Full automation and recovery follow in P06.
- [ ] P05.8 Measure image VRAM and time per preset. Update defaults. Run the parameter grid for each image profile, the image identity protocol and the measured levers: PAG, identity weight, and the tall and wide sizes. Apply the preset rule. P26.7 decides the default model.

Exit: T-CHR-12, T-CON-07, T-IMG-01 to T-IMG-03, T-IMG-05 to T-IMG-09, T-IMG-13 to T-IMG-18 pass. T-GPU-01, T-GPU-06, T-QLT-02 and T-QLT-07 pass. AC-07, AC-13 and AC-14 hold.

Evidence:

- [P05 automated exit: the `unit`, `integration`, `e2e`, `docker` and `lint` levels, with T-CHR-12, T-CON-07, T-IMG-01 to T-IMG-03, T-IMG-05 to T-IMG-09 and T-IMG-13 to T-IMG-18 (the unit part of T-IMG-14)](verification/2026-11-07-p05-exit.md). The hardware part (T-GPU-01, T-GPU-06, AC-07, AC-13, AC-14) is pending with P05.EXIT-HW, and the measurement and quality part (the real-GPU part of T-IMG-14, T-QLT-02, T-QLT-07) is pending with P05.8, so the phase is not done.
- [Image settings, NoobAI and `solo`, 2026-12-09](verification/2026-12-09-image-quality-tags.md): side-by-side checks by the agent, not the grid. The owner then made `noobai-xl-1.1` the default image profile without the grid ([ADR 0051](decisions/0051-noobai-default-image-profile.md)), so P05.8 no longer decides the default. Its grid, T-QLT-02 and T-QLT-07 have not run.
- [Image profiles on the GPU](verification/2026-11-25-gpu-image-profiles.md), 2026-11-25: T-GPU-06 passed, with the time and peak VRAM of each preset.

## P06: Orchestration

**Depends on:** P05. **Areas:** Model Lifecycle Manager, job scheduling, resources screen.

- [x] P06.1 Complete the 18-step flow with all states.
- [x] P06.2 Release verification, VRAM guards and blocked states.
- [x] P06.3 Scheduling rules, batching, fairness, preemption and cancellation.
- [x] P06.4 Launch levels, out-of-memory handling and recovery table.
- [x] P06.5 Safe shutdown, drain and event persistence.
- [x] P06.6 AI resources screen and model settings, with profile selection, **Applica ora** and custom registration.
- [x] P06.7 `start.cmd` starts the orchestrator and waits for its health, `status.cmd` counts it as a core service, and the backend writes the image runtime's launch file at startup ([ADR 0056](decisions/0056-start-the-orchestrator-and-write-the-image-launch-file.md), [evidence](verification/2026-12-15-start-orchestrator-and-image-launch.md)). Its tests passed against the fake orchestrator; `start.cmd` has not run on a real installation yet.

Exit: T-IMG-04, T-IMG-10 to T-IMG-12, T-MOD-03, T-MOD-04, T-DCK-14, T-ORC-02, T-ORC-04 to T-ORC-06, T-ORC-08, T-ORC-09, T-ORC-11 to T-ORC-13 pass. T-GPU-07 to T-GPU-12 pass. AC-15, AC-18 and AC-19 hold, with measured switch times recorded.

Evidence:

- [P06 automated exit: the `unit`, `integration`, `e2e`, `docker` and `lint` levels, with T-IMG-04, T-IMG-10 to T-IMG-12, T-MOD-03, T-MOD-04, T-DCK-14, T-ORC-02, T-ORC-04 to T-ORC-06, T-ORC-08, T-ORC-09 and T-ORC-11 to T-ORC-13](verification/2026-11-08-p06-exit.md). The hardware part (T-GPU-07 to T-GPU-12, AC-15, AC-18, AC-19 and the measured switch times) is pending with P06.EXIT-HW, so the phase is not done.
- [Mode switches](verification/2026-11-25-gpu-mode-switches.md) and [stop and offline stack](verification/2026-11-26-gpu-resilience.md) on the GPU: T-GPU-07 to T-GPU-09, T-GPU-11 and T-GPU-12 passed, with the switch times. T-GPU-10 is pending GPU.7b.

## P07: Advanced messaging

**Depends on:** P06. **Areas:** scheduler, notifications, messaging details.

- [x] P07.1 Scheduled events, evaluation and limits.
- [x] P07.2 Decide and generate stages, with the repetition check.
- [x] P07.3 Missed-event policies.
- [x] P07.4 Time context in prompts.
- [x] P07.5 Notifications.
- [x] P07.6 Read state, unread counts and final messaging details.
- [ ] P07.7 The routes and the screens that turn proactive messages on and set their limits ([ADR
  0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md)). The scheduler reads both switches since
  P07.1, but nothing wrote them, so AC-17 ("Configure proactive messages") never held for a user. **Impostazioni** has
  the global switch and the daily maximum, the **Chat** tab of the details has the switch and the rules of the chat, and
  its menu has **Non scrivermi per primo**. A switch-off forgets the events that wait and stops the message being
  written, and none arrives outside the chosen hours. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a first message from a real model.
- [x] P07.8 A message about a long silence is dropped when the user wrote in the meantime
  ([Scheduler](scheduler.md#evaluation)). Quiet hours could hold it back until the next morning, after the silence it
  was about had ended. A new silence is considered like any other. No record of its own: it applies the rule of one
  event for each silence. What else outlives its reason goes too: the slots that fall while one waits, and what waits in
  an archived chat. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).

Exit: T-MSG-10 and T-SCH-01 to T-SCH-09 pass. AC-17 holds.

Evidence:

- [P07 exit: the `unit`, `integration`, `e2e` and `lint` levels, with T-MSG-10, T-SCH-01 to T-SCH-07 and AC-17 through T-SCH-01 to T-SCH-03](verification/2026-11-09-p07-exit.md). The `docker` level did not finish and is not part of this exit; two `e2e` failures in earlier runs were not explained and did not recur.

## P08: Polish

**Depends on:** P07. **Areas:** design system, accessibility, performance, documentation.

- [x] P08.1 Complete Obsidian Bloom: primitives, icons, motion, empty and loading states.
- [x] P08.2 Responsive layouts for desktop, tablet and mobile.
- [x] P08.3 Keyboard, focus and live regions.
- [x] P08.4 Performance: long histories, large galleries and prompt prefix stability.
- [x] P08.5 Demo screenshots from the demo characters and synthetic data.
- [x] P08.6 Update all documents to match delivered behavior.

Exit: T-QLT-01, T-QLT-03, T-QLT-04, T-QLT-05 and T-GPU-13 pass. No default profile lacks `quality_evidence`. No literal colors outside the tokens. No control without behavior.

Evidence:

- [Documentation reconciliation](verification/2026-11-09-documentation-reconciliation.md) (P08.6).
- [P08 automated exit: the `unit`, `e2e` and `lint` levels, with T-QLT-03 (`axe` on the ten screens and the keyboard walkthroughs), T-QLT-04 (320, 640, 1024 and 1440 px and 200 % zoom), the color check (0 literals outside the tokens) and a recorded review that no control lacks behavior](verification/2026-11-10-p08-exit.md). The hardware and quality part (T-QLT-01, T-QLT-05, T-GPU-13 and `quality_evidence` on the default profiles, which is still null) is pending with P08.EXIT-HW, so the phase is not done.

## P09: Publication

**Depends on:** P08. **Areas:** audit, licenses, release.

- [x] P09.1 Run the full [pre-publication audit](publishing.md#pre-publication-audit).
- [x] P09.2 Generate `THIRD_PARTY_NOTICES.md`.
- [x] P09.3 Pin base images by digest.
- [x] P09.4 Update the README with screenshots and delivered status.
- [ ] P09.5 Clean-clone build and acceptance run of AC-01 to AC-20.
- [ ] P09.6 Tag `v1.0.0` and publish the release.

Exit: every acceptance criterion has dated evidence. The audit is clean.

## P10: Character cards

Removed on 2026-12-17 by [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md):
the Character Card import, preview, conversion, original-card view and export are gone, and P20 replaces them with
Lyrveil's own character picture. AC-21 and AC-22 are retired, so the manual part (P10.EXIT-HW) no longer applies. The
items, exit and evidence below stay as the record of what P10 built.

**Depends on:** P03 (exchange format, Creator, assisted creation). **Areas:** import, export, Creator, data.
Design: [ADR 0047](decisions/0047-character-card-import-and-export.md), [Character cards](character-system.md#character-cards).

- [x] P10.1 Parser for V1, V2 and V3 JSON and for the `ccv3` and `chara` chunks of PNG and APNG, with the limits and
  the content guard on every string.
- [x] P10.2 `card_imports` and `character_sources`, the direct mapping, the placeholders and macros, and the import
  report.
- [x] P10.3 The `card_conversion` job with the assisted creation's grammar and repair, and `CARD_TOO_LONG`.
- [x] P10.4 Saving an import through `POST /characters` with `import_id`: avatar, scenarios from greetings, and the
  age rule.
- [x] P10.5 Export as V3 JSON, V2 JSON and PNG, with `extensions.lyrveil`, the kept source fields, and import of an
  embedded Lyrveil card.
- [x] P10.6 The Creator's import preview, and its import and export actions, including those of the native format.

Exit: T-CRD-01 to T-CRD-09 pass. A V2 PNG and a V3 JSON card from the test fixtures import, and both directions of
the round trip hold. AC-21 and AC-22 hold in a manual run.

Evidence:

- [P10 automated exit: the `unit`, `integration`, `e2e` and `lint` levels, with T-CRD-01 to T-CRD-09, a V2 PNG and a V3 JSON card from the test fixtures, and both directions of the round trip](verification/2026-11-27-p10-exit.md). The manual part (AC-21 and AC-22 in a manual run on the real application) is pending with P10.EXIT-HW, so the phase is not done.

## P11: User personas

**Depends on:** P10. **Areas:** settings, conversations, prompts, memory. Design:
[ADR 0048](decisions/0048-user-personas.md).

- [x] P11.1 `user_personas`, the migration from the two settings, `conversations.persona_id` and `persona_note`,
  `scenarios.persona_id` and `memories.persona_id`.
- [x] P11.2 The persona in block 1, block 3, the anchor, the stop sequences, the reply checks and the extraction and
  proactive prompts, and the new block 10.
- [x] P11.3 Shared memories read by persona.
- [x] P11.4 **Le tue persone**, the persona and note in the new-chat picker, and the note in the context panel.

Exit: T-PSN-01 to T-PSN-06 pass. The stable-prefix test still passes with block 10 (T-MOD-05). AC-23 holds in a
manual run.

Evidence:

- [P11 automated exit: the `unit`, `integration`, `e2e` and `lint` levels, with T-PSN-01 to T-PSN-06 and the stable-prefix test T-MOD-05 with block 10](verification/2026-11-27-p11-exit.md). The manual part (AC-23 in a manual run on the real application) is pending with P11.EXIT-HW, so the phase is not done.

## P12: Worlds and lore

**Depends on:** P11. **Areas:** lore, prompts, Memory Studio, import and export. Design:
[ADR 0049](decisions/0049-worlds-and-lore-entries.md).

- [x] P12.1 `lore_books`, `lore_entries` and `lore_links`, with the content guard and the stemmed keys.
- [x] P12.2 The matcher, the selection by budget and priority, and blocks 11 and 12 with the new reduction order and
  version 2 of the global instructions.
- [x] P12.3 `lore_refs` in the assemblies and **Voci di lore** in diagnostic mode.
- [x] P12.4 `character_book` and `lorebook_v3` import and export, and the migration of the books stored by P10.
- [x] P12.5 **Mondi**, the own book of a character, the links from characters, scenarios and conversations, and
  **Prova le parole chiave**.
- [ ] P12.6 Run the consistency protocol (T-QLT-05) again on the default profile, with a world of 40 entries linked to
  the protocol's character, and record the result next to the 1.0 run.

Exit: T-LOR-01 to T-LOR-08 pass. T-QLT-05 meets its hard targets on the default profile with lore active. AC-24 holds
in a manual run.

Evidence:

- [P12 automated exit: the `unit`, `integration`, `e2e` and `lint` levels, with T-LOR-01 to T-LOR-08](verification/2026-11-27-p12-exit.md). T-QLT-05 with lore active (P12.6) and AC-24 in a manual run on the real application (P12.EXIT-HW) are pending, so the phase is not done.

## P13: Obsidian Bloom 2 redesign

**Depends on:** P08, P11, P12 (the screens it restyles). **Areas:** design system, shell, chat list, conversation,
settings, documentation. Design: [ADR 0057](decisions/0057-obsidian-bloom-2.md).

The owner approved the look of the redesign prototype on 2026-12-15. The Angular app reproduces it, similar and not
identical, in twelve steps of one commit each. Every control drawn has real behavior; the controls without a backend
are left out and listed in ADR 0057. The old token names were aliases of the new values from P13.2 to P13.11; P13.12
removed them, and the style check refuses them.

- [x] P13.1 ADR 0057, this phase, the changelog entry, and two new rules of `frontend/tools/check-styles.mjs`: every
  `var(--ob-*)` is declared in `tokens.scss`, and no template holds a color literal in a `fill`, `stroke` or
  `stop-color` attribute ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p131-style-check-rules)).
- [x] P13.2 The new tokens with the old names as aliases, `--ob-on-primary` on primary fills, Inter typography,
  Pixelify Sans removed, the standard easing instead of `steps()`, and the third-party notices regenerated
  ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p132-tokens-type-and-motion)).
- [x] P13.3 Lucide icons from `lucide-static` 1.92.0 through `tools/build-icons.mjs` into the sprite, and `ob-icon`
  sized in pixels ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p133-lucide-icons)).
- [x] P13.4 Global primitives (`.ob-btn`, `.ob-chip`, `.ob-card` and the rest), the reworked `ob-*` components, the
  unused ones deleted, and the popover and long-press helpers
  ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p134-primitives-popover-and-long-press)).
- [x] P13.5 The settings hub with its store, the reference-counted resources store, and the runtime status in words
  ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p135-settings-hub-and-shared-resources)).
- [x] P13.6 The shell: main navigation, rail, sidebar, bottom navigation, brand mark, status block and the unread
  total ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p136-shell)).
- [x] P13.7 The chats layout: the list beside the conversation from 900 px, the placeholder pane, the row menu and the
  phone app bar ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p137-chats-layout-and-chat-list)).
- [x] P13.8 The conversation: header, wallpaper, bubbles, day separators, the phone selection bar and the composer,
  with the conversation's stylesheet under 8 kB
  ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p138-conversation)).
- [x] P13.9 The details: docked from 1440 px, a drawer from 640 to 1439 px and a page on phones, with the chat kept
  mounted when the details open and close, and the Memory Studio's `tab` and the gallery's `character` query
  parameters for their links ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p139-details)).
- [x] P13.10 `avatar_url` and `occupation` in the character list response, the regenerated API types (0
  differences: the character routes are not in `backend/openapi.json` yet), and the **Personaggi** screen
  ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p1310-personaggi)).
- [x] P13.11 The other screens: gallery, scenarios, worlds, lore, Modelli AI, Risorse AI, personas, Creator and
  Memory Studio ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p1311-other-screens)).
- [x] P13.12 The aliases and `--ob-px` removed, the design system, frontend, requirements and licensing documents
  rewritten, the phone e2e spec, and new screenshots
  ([evidence](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p1312-aliases-phone-spec-docs-and-gates)).

Exit: T-QLT-03 and T-QLT-04 pass on the new look, with the phone and details specs. The `unit`, `e2e` and `lint` levels
pass, and the screenshots are taken again. No color literal outside the tokens, no undeclared token, and no control
without behavior.

Evidence:

- [Obsidian Bloom 2 port](verification/2026-12-15-p13-obsidian-bloom-2-port.md), one section per step. P13.1: the
  `lint` level and the style check tests passed on 2026-12-15. P13.2: the `lint` level, the strict build, the frontend
  unit suite, the tool tests and `accessibility.spec.mjs` (`axe` on the ten screens) passed on 2026-12-15. P13.3: the
  same checks plus `smoke.spec.mjs` and `empty-loading.spec.mjs` passed on 2026-12-15. P13.4: the `lint` level, the
  strict build within the budgets, the frontend unit suite, the tool tests, and `accessibility`, `smoke`, `responsive`
  and `chat-list` on the test stack passed on 2026-12-15. P13.5: the `lint` level, the strict build within the
  budgets, the frontend unit suite, the tool tests, and `accessibility`, `models`, `resources`, `personas` and
  `responsive` on the test stack passed on 2026-12-15. P13.6: the `lint` level, the strict build, the frontend unit
  suite, the tool tests, and `responsive`, `accessibility`, `smoke`, `notifications`, `personas`, `resources` and
  `scenarios` on the test stack passed on 2026-12-15. P13.7: the `lint` level, the strict build within the budgets,
  the frontend unit suite, the tool tests, and twelve e2e specs (`chat-list`, `read-state`, `smoke`, `empty-loading`,
  `avatar`, `accessibility`, `conversation`, `conversation-stream`, `reply-stream`, `image-request`, `responsive`,
  `notifications`) on the test stack passed on 2026-12-16. P13.8: the `lint` level, the strict build within the budgets
  (the conversation's stylesheet 7.56 kB, the header's 2.04 kB), the frontend unit suite, the tool tests, and ten e2e
  specs (`conversation`, `conversation-stream`, `reply-stream`, `image-request`, `performance`, `zz-diagnose`,
  `read-state`, `chat-list`, `accessibility`, `responsive`) on the test stack passed on 2026-12-16. P13.9: the `lint`
  level, the strict build within the budgets, the frontend unit suite, the tool tests, and eleven e2e specs
  (`conversation`, `conversation-stream`, `read-state`, `chat-list`, `accessibility`, `responsive`, `avatar`,
  `personas`, `memory-studio`, `gallery`, `details`) on the test stack passed on 2026-12-16. P13.10: the `lint` and
  `unit` levels, the strict build within the budgets, the frontend unit suite, the tool tests, and eighteen e2e specs
  (`characters`, `card-import`, `character-creator`, `character-profile`, `avatar`, `smoke`, `accessibility`,
  `responsive`, `chat-list`, `empty-loading`, `details`, `personas`, `scenarios`, `lore`, `memory-studio`,
  `image-request`, `gallery`, `reply-stream`) on the test stack passed on 2026-12-16. P13.11: the `lint` level, the
  strict build within the budgets, the frontend unit suite, the tool tests, and eighteen e2e specs (`gallery`,
  `image-request`, `scenarios`, `lore`, `models`, `resources`, `personas`, `character-creator`, `character-profile`,
  `memory-studio`, `characters`, `smoke`, `accessibility`, `responsive`, `avatar`, `card-import`, `details`,
  `empty-loading`) on the test stack passed on 2026-12-16; the backend did not change, so the `unit` level did not run.
  P13.12: the `lint`, `unit`, `integration` and `e2e` levels (the whole e2e suite, 171 tests with `phone.spec.mjs`),
  the strict build within the budgets, the notices check and the grep for the old token names passed on 2026-12-16,
  and the screenshots were taken again and looked at.

## P14: English interface and showcase screenshots

**Depends on:** P13. **Areas:** frontend, documentation. Design: [ADR 0059](decisions/0059-italian-and-english-interface.md)
and [ADR 0058](decisions/0058-showcase-screenshots-from-real-models.md).

The owner asked on 2026-12-16 for the interface in Italian and English, and for README screenshots in English made from
the real models with five new characters.

- [x] P14.1 The English catalog `en.json`, the language menu in **Impostazioni**, the browser preference loaded before
  the first screen, `Intl` formatting in the chosen locale, and `tools/check-i18n.mjs` in `npm run lint` (R-LNG-09,
  T-QLT-08) ([evidence](verification/2026-12-16-p14-english-interface-and-showcase.md#p141-english-interface)).
- [x] P14.2 `tests/e2e/screenshots/showcase.mjs` with the five showcase characters on the separate volume
  `lyrveil-data-demo`, and the README and docs screenshots taken again in English from the real models
  ([evidence](verification/2026-12-16-p14-english-interface-and-showcase.md#p142-showcase-screenshots)).

- [x] P14.3 Pairing from inside the app on the home network, for a Home Screen app that keeps its own cookies (ADR 0053,
  amended 2026-12-16; `core/lan/`, `lan-pairing.spec.mjs`). Unit tests and lint passed on 2026-12-16, and the owner
  paired a Home Screen app on their iPhone with it the same day. The `e2e` level [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P14.4 Phone polish: the shell fixed over the visible viewport so the keyboard no longer pushes the app up, the
  keyboard closed after a send on touch screens, a chat kept at its newest message through keyboard, rotation and late
  photos, no page bounce or tap flash, 16 px fields on touch screens, the web app manifest and PNG icons for a
  standalone Home Screen app, and the favicon's XML fixed (`core/shell/viewport.ts`, `app.scss`, `global.scss`,
  `conversation-screen.ts`, `manifest.webmanifest`, `tools/build-app-icons.mjs`). Lint, the unit tests (423) and the
  strict Docker build passed on 2026-12-16, with a 375 x 812 and 375 x 450 check in a desktop browser, and the owner
  confirmed it the same day on their iPhone 16, as a Home Screen app added again from Chrome. The `e2e` level [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).

Exit: T-QLT-08 passes, and T-QLT-03 and T-QLT-04 still pass with the language spec. The eleven showcase shots are
reviewed: original adult characters, no private file name, path or address.

## P15: Real time

The owner asked on 2026-12-16 for characters that live in real time by default, so what they do fits the hour of the
day, with an option to turn it off ([ADR 0061](decisions/0061-real-time-on-by-default.md)).

- [ ] P15.1 The application setting `chat.real_time`, on by default, in `GET` and `PATCH /settings` and as the **Tempo
  reale** switch of **Impostazioni**; seven parts of the day and the real-time line in block 4 while it is on, no time
  lines while it is off; the image job's reply context in `LYRVEIL_TZ` and the scene prompt `image_scene.v3` with the
  current moment (`time_context.py`, `chat_inference.py`, `image_generation.py`, `image_scene.py`,
  `services/app_settings.py`, `api/diagnostics.py`, the settings screen and store). Lint, unit and the targeted
  integration tests passed on 2026-12-16; waiting on a chat with a real model at night and in the morning.

Exit: with the same character, a chat at night and one in the morning describe different activities that fit the hour,
and with **Tempo reale** off the prompt in the Memory Studio's Diagnostica tab has no time line.

## P16: Definitive deletion and debug mode

The owner asked on 2026-12-16 that deleting a chat or a character be quick, with one plain confirmation, and leave no
trace of its messages or photos on the PC; that a chat's photos can go with it; and that each chat have a debug mode,
off by default, in which the character does whatever the user says
([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)).

- [ ] P16.1 Migration `0024` (`conversations.debug_mode`); `DELETE /conversations/{id}?delete_images=` purges the chat
  at once and `undelete` is gone; `POST /characters/{id}/purge` takes no body; a running job answers 409; leftover
  `deleted` chats are purged at start; `secure_delete`, the search-index optimize, the WAL truncation and media served
  `no-store`; the erasure mark `backups/erased-at`, which makes the daily backup due and removes the stale backups in
  the volume and, through `export-backups`, in the Windows folder; the debug line in block 9; the delete dialogs with
  the photos checkbox, the X on each character card, the **Modalità debug** switch and the **Debug** pill
  (`persistence/conversations.py`, `services/conversations.py`, `services/erasure.py`, `persistence/erasure.py`,
  `cli.py`, `daily_backup.py`, `context/debug_mode.py`, `builder.py`, the chat, conversation and character features).
  Lint, type checks, unit, the targeted integration tests, the frontend tests and the e2e specs `chat-list.spec.mjs`
  and `character-profile.spec.mjs` against the fakes passed on 2026-12-16, and so did the real app with Melody 26B-A4B
  and Rocinante X 12B ([evidence](verification/2026-12-16-p16-1-real-app.md)), after the debug note was added for
  Rocinante; waiting on a `stop.cmd` that removes the Windows copies written before a deletion.

Exit: in the real app, deleting a chat with its photos leaves none of its messages, memories or pictures in the
database, the media folder or a backup written after it, and the character's X with one confirmation deletes it the
same way; with **Modalità debug** on, the character agrees at once to a request it would refuse with the mode off,
and the limits that always apply still hold.

## P17: One anime house style

The owner asked on 2026-12-16 for one fixed anime style for every image, like the pictures of Natsumi Harada, and chose
it from renders on the same seeds ([ADR 0060](decisions/0060-one-anime-house-style.md)).

- [ ] P17.1 The house style and its negative in every prompt, after the age band and the base negative; the hair and
  eye colour weighted 1.1; card style mediums and scene tags against the style left out (scene filter step 6); the five
  tags in the vocabulary's `house_style` category for their token counts; `character_draft.v2`
  (`visual_consistency.py`, `images/tags.py`, `tags.v1.json`, `character_draft.py`, the image quality probe). Lint and
  unit tests passed on 2026-12-16, and the renders on a playground ComfyUI are in
  [the verification note](verification/2026-12-16-house-style.md); waiting on new images in the real app.

Exit: in the real app, new images of a man and of a woman, in different scenes, are drawn in the same glossy anime
style, each with the hair and eye colour of the card.

## P18: An avatar for every import

The owner asked on 2026-12-17 that a character imported without a picture, such as a file of the Forgia personaggi
app, get its avatar drawn by itself ([ADR 0066](decisions/0066-an-avatar-drawn-for-every-import-without-one.md)).

- [ ] P18.1 `queue_missing_avatar` after the native import and, until
  [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) removed it, the save of a card import,
  with `avatar_job` in the answer; a character picture brings its avatar, so nothing is drawn after it; the store
  remembers each character's drawing and the avatar tools follow it as soon as they open
  (`services/import_avatar.py`, `api/characters.py`, `characters-store.ts`, `avatar-tools.ts`). The targeted
  integration tests and the frontend tests passed on 2026-12-17; waiting on an import in the real app.

Exit: in the real app, importing a Forgia file without images shows the drawing in the Images tab, and the character
has a primary avatar in the house style when it ends.

## P19: Speed, coherence and photo requests

The owner asked on 2026-12-17 for faster text replies and photos, characters that stay coherent between photos and
text and write as on a phone, photo requests understood in everyday words, photos of what was asked (a detail,
another person), and better hands and bare feet. The request is split into six points, worked one at a time.

- [ ] P19.1 Speed ([ADR 0067](decisions/0067-keep-the-cuda-kernel-cache-of-the-text-runtime.md)): the text runtime's
  CUDA kernel cache in `cache/cuda-llm` of the data volume, made by setup, by the backend at start and by the gpu
  level; `SMART_CACHE` 2 for a custom profile without a catalog family on the target tier (`compose.yaml`,
  `Setup.psm1`, `GpuLevel.psm1`, `main.py`, `launch_file.py`, `model_profiles.py`). Measured by hand on 2026-12-17: a
  load from 74 to 17 s, the first reply from 14 to 0.7 s, 58 % less prompt processing after a structured task. Lint,
  type checks and the targeted tests passed; waiting on a photo in the real app followed by a reply.
- [ ] P19.2 Phone chat ([ADR 0068](decisions/0068-the-character-writes-from-the-phone.md)): block 1 version 3 with
  `Dove siete:`, anchor version 2 with the phone line, narration texts with the gestures' owner (`blocks.py`). Measured
  on 2026-12-17 with Melody 26B-A4B on the demo data volume
  ([verification](verification/2026-12-17-p19-2-phone-chat.md)): in-person replies from 18 of 20 to 0 of 20. Lint,
  type checks and the backend suite passed; waiting on the owner's own chats.
- [ ] P19.3 Asking to see ([ADR 0069](decisions/0069-asking-to-see-is-asking-for-a-photo.md)): the view rule of the
  image request detector, with seven Italian lists in `prompts/it/image_request_view_*.txt` (`request_detector.py`).
  Measured on 2026-12-17 ([verification](verification/2026-12-17-p19-3-asking-to-see.md)): 45 of 45 everyday requests
  and 24 of 25 held-out ones recognized, no false positive; three requests with Kaede on Melody each made a picture.
  Lint, type checks and the backend suite passed; waiting on the owner's own chats.
- [ ] P19.4 Scene coherence ([ADR 0070](decisions/0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md)): the
  scene prompt `image_scene.v4` with the caption and the chat's previous photo (rules 1, 4 and 11), the fallback that
  keeps the previous photo's place and clothes, and `images.previous_chat_image` (`image_scene.py`,
  `image_prompt.py`, `image_generation.py`, `persistence/images.py`). Measured on 2026-12-17 with Melody 26B-A4B on
  the demo data volume ([verification](verification/2026-12-17-p19-4-scene-coherence.md)): coherent scenes from 10 to
  30 of 30 on the design set and from 10 to 25 of 30 on a held-out set run once, 40 of 40 after its fix; two chats
  with Kaede and Yuki kept place and clothes from one photo to the next. Lint, type checks and the backend suite
  passed; waiting on the owner's own chats.
- [ ] P19.5 What a photo shows ([ADR 0071](decisions/0071-a-photo-shows-what-was-asked.md)): `ImageScene` with
  `subject`, `others`, `others_look` and `focus`, the scene prompt `image_scene.v5` (rules 2, 12, 13 and 14), the
  builder's head for each subject and detail, and the policy tags in `policy/allowed.py` (`visual_consistency.py`,
  `image_scene.py`, `allowed.py`). Measured on 2026-12-17 with Melody 26B-A4B on the demo data volume
  ([verification](verification/2026-12-17-p19-5-photo-subject.md)): prompts that match the request from 4 to 36 of 36 on
  the design set, and 32 of 36 on a held-out set with the rules as decided; with a dog the scene still adds a person; a
  niece aged 6 failed the scene each time; nine photos through the real job showed the hands, a foot, a cake, a view, a
  friend, a brother, the eyes and the character with a friend. Lint, type checks and the backend suite passed; waiting
  on the owner's own chats.
- [ ] P19.6 Hands and bare feet ([ADR 0072](decisions/0072-hands-seen-by-the-character-and-toes-in-the-feet.md)): the
  hands as `pov hands, hand focus, fingernails`, the feet with `feet, toes`, and `bad feet` in the `noobai` negative
  (`allowed.py`, `forbidden.py`). Measured on 2026-12-17 on the demo data volume with NoobAI-XL 1.1, judged blind by two
  agents ([verification](verification/2026-12-17-p19-6-hands-and-feet.md)): a readable hand in 12 and 11 of 12 photos
  instead of 6, clean photos of the hands from 1 and 3 to 3 and 4 of 12, countable correct feet from 8 and 9 to 15;
  about half of the hands that can be judged are still drawn wrong, and a hand detailer needs the owner's approval
  (ADR 0052). Lint, type checks and the backend suite passed; waiting on the owner's own photos.

Exit: T-IMG-19 passes. In the real app, a reply sent right after a photo arrives within about 25 s of the photo, and the
startup reaches a ready text model in under 30 s. The owner's characters answer a hug or a walk as by message, and
"fammi vedere" brings a picture. Two photos in a row keep the place and clothes the chat gives, and a photo of the
hands, of a friend or of a cake shows them; a photo of the hands shows a hand, and one of the feet shows the toes.

## P20: Lyrveil's own character format

The owner asked on 2026-12-17, in point 8 of their list, that the Forgia personaggi app write a picture with the
character inside, drawn by the app, that becomes the character's profile picture, while Lyrveil keeps **Genera** for
more avatars; and that the compatibility with Character Cards, which "non sta funzionando", give way to a format of
Lyrveil's own ([ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md)).

- [x] P20.1 The character picture and the end of Character Cards
  ([ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md)): the `lyrveil.character` document
  in a `.lyrveil.png` (`media/character_picture.py`), its import and its export with `format=png`
  (`services/character_exchange.py`, `api/characters.py`); the portrait without a text model and `ImageSettings` out
  of the image job (`images/portrait.py`, `images/settings.py`); migration `0025` and the removal of the card import,
  preview, `card_conversion` job, original-card view and card export with their routes and tests; **Importa un
  personaggio**, **Esporta come immagine** and **Esporta come file JSON** in the Creator, the characters list and the
  phone menu (`card-actions.ts`, `character-import.ts`). Checked on 2026-12-17
  ([verification](verification/2026-12-17-p20-character-picture.md)): lint, type checks, the backend suite and the
  end-to-end level passed; on the demo data volume the upgrade to `0025` ran, a picture written as the Forgia app writes
  it imported through **Importa un personaggio** with its image as the only, primary avatar and no drawing queued, and
  exported again with the same pixels. The same evening a real portrait of the Forgia app did the same, and its export
  imported again; the portrait and the `image_request` job now build their graph through
  `ImageSettings.workflow_spec`, and `tests/integration/test_image_job.py` checks that an avatar job submits the
  portrait's graph.
- [x] P20.2 The Forgia personaggi app draws the portrait and writes the picture (outside this repository): once the
  character file is valid, it stops its own text model, draws the portrait from `lyrveil.images.portrait` in a
  throwaway ComfyUI container of `lyrveil/image:local` (no network, the `lyrveil-models` volume read-only), removes the
  container and saves `<Nome Cognome>.lyrveil.png` instead of the JSON; it can draw the portrait again with another
  seed. Checked on 2026-12-17 without the GPU, which another model held: the container on ComfyUI's CPU with a tiny
  graph, the refusal of a busy GPU, and whole runs with a fake text model and a fake or failing drawing. Then, with
  the GPU free, a real portrait: drawn in 43 s (ComfyUI ready in 10 s), container removed, imported in the real app
  on the demo data as above; its graph matched, node by node, the five avatars Lyrveil drew for the demo
  characters. The app can also move a character to the Windows Recycle Bin («Elimina»).

Exit: T-CHR-15 passes. In the real app, a `.lyrveil.png` made by the Forgia personaggi app imports with its picture as
the primary avatar and nothing is drawn, and **Esporta come immagine** gives a picture that imports again.

## P21: Long-term coherence

The owner reported on 2026-12-24 that at times the characters forget they are texting and the chat becomes a roleplay
in person, and asked for coherence over long chats and for the memory of each character. The code and its tests were
written on a PC without the GPU, where the app and the tests were not to be started. The automated tests [passed on
2026-12-25](verification/2026-12-25-automated-levels.md) on GitHub. No item is checked: each waits on its measurement or
on a real chat.

- [ ] P21.1 The phone rule over the whole prompt ([ADR 0074](decisions/0074-the-phone-rule-outlasts-the-chat.md)): block
  1 version 4, whose section `Dove siete:` also names the memories, the summary and the earlier messages, and the
  gestures the user writes as happening (`blocks.py`). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a long chat.
- [ ] P21.2 The phone rule in the debug mode ([ADR 0075](decisions/0075-the-debug-mode-keeps-the-phone-rule.md)): the
  debug line and its note keep the two apart, where the first version overrode the rule (`debug_mode.py`). Its tests
  [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a debug chat with Rocinante X 12B.
- [ ] P21.3 Replies in person ([ADR 0076](decisions/0076-a-recorded-check-for-replies-in-person.md)): the recorded check
  V14 over `prompts/it/in_person.txt`, never a second generation, and its note for the next 3 replies (`checks.py`,
  `notes.txt`). Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the count of
  right replies it hits.
- [ ] P21.4 The old story ([ADR 0077](decisions/0077-the-old-story-in-the-prompt-of-long-chats.md)): a prompt takes one
  summary of each level before more recent ones, where the rollups never entered (`memory/summaries.py`). Its tests
  [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a chat with real rollups.
- [ ] P21.5 Dated memories ([ADR 0078](decisions/0078-a-memory-shows-the-day-it-was-said.md)): a memory whose text
  counts from the day it was said shows that day in block 5 (`memory/retrieval.py`, `prompts/it/relative_dates.txt`).
  Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a chat that goes on after
  the date passed.
- [ ] P21.6 Shared memory ([ADR 0079](decisions/0079-chats-that-share-their-memories.md)): the chats of one character
  with one persona that have **Memoria condivisa** on, in the chat details or in the new chat dialog, read each other's
  memories, and a fact that several of them hold enters the prompt once (`persistence/memory_retrieval.py`,
  `memory/retrieval.py`). Off by default. **Diagnostica** names the chat of each memory, and deleting a chat clears the
  prompt texts of other chats that held its memories (`services/diagnostics.py`, `persistence/conversations.py`). Its
  tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on two real chats that share.
- [ ] P21.7 Contradictions ([ADR 0080](decisions/0080-the-user-settles-a-contradiction.md)): in the Memory Studio's tab
  **Conflitti** the user says which of the memories that contradict each other are true (`memory/doubts.py`, `POST
  /memories/{id}/resolve`), and deleting one side frees the other. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a contradiction settled in the real app.
- [ ] P21.8 Proposals ([ADR 0081](decisions/0081-a-proposal-changes-one-card-field.md)): in the Memory Studio's tab
  **Proposte** the user applies a memory that changes the character to one field of the card, or ignores it
  (`services/proposal_rules.py`, `services/profile_proposals.py`, `POST /memories/{id}/apply-to-profile`). Its tests
  [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a proposal of a real model applied in
  the real app.
- [ ] P21.9 The character knows its looks ([ADR 0082](decisions/0082-the-character-knows-its-looks.md)): block 2 has the
  lines `Aspetto` and `Di solito indossi`, from the Italian texts that only the photos read before (`blocks.py`). Its
  tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on questions about the looks to the
  two text models.
- [ ] P21.10 The last photo in the replies ([ADR 0083](decisions/0083-a-reply-knows-the-last-photo.md)): block 4 tells
  the place (one hour) and the clothes (six hours) that the last photo of the character shows, derived from the image
  row (`context/photo_context.py`). Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md);
  waiting on a real chat after a photo in which the character goes somewhere else.
- [ ] P21.11 Replies in person with "lei" ([ADR 0084](decisions/0084-the-check-for-replies-in-person-reads-lei.md)): V14
  reads the courtesy forms in their own sections of `prompts/it/in_person.txt`, only for a character set to `lei`, and
  misses a case rather than count another woman (`checks.py`). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the replies of a character that says "lei".
- [ ] P21.12 Long memory and phone chats, measured ([ADR
  0085](decisions/0085-an-automatic-protocol-for-long-memory-and-phone-chats.md)): `test quality LongMemory` plays an
  invented chat of 336 or 1,008 messages and a scene in person, asks about old facts, waits for the memory work, and
  scores the answers and V14 (`LongMemory.Tests.ps1`, `QualityStack.psm1`, `LongMemory.psm1`). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a full run of both catalog profiles.
- [ ] P21.13 Memories by hand: **Aggiungi ricordo** in the Memory Studio's tab **Ricordi** writes a certain memory of
  the chosen chat (`memory-studio-screen.ts`, `memory-store.ts`, `POST /memories`), and the content guard reads the text
  of a memory that the user writes or corrects (`services/memory_studio.py`, `services/memories.py`). Its tests [passed
  on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a memory written by hand that a real reply
  uses.

Exit: T-MEM-24 to T-MEM-27, T-CON-12 to T-CON-14, T-PSN-07, T-QLT-09 and T-QLT-10 pass, with the backend suite.
In the real app, a chat of at least 100 messages in which the user writes gestures as
if they were happening keeps the character on the phone, on the two text models, and a chat that already became a
scene in person returns to messages. With the debug mode on, the character says yes to a hug by message. In a
chat of at least 300 messages, the prompt holds a rollup, and the character answers a question about something that only
the oldest messages told. A plan for "domani", told days before, is spoken of as past.

## P22: Functions without a screen

**Depends on:** P05, P12, P13. **Areas:** models, images, messaging, lore, data.

Functions that the backend already has, or nearly, and that no screen offers. They were listed on 2026-12-24 by comparing
the routes with the paths the frontend asks.

- [ ] P22.1 Search in the whole chat ([ADR 0087](decisions/0087-the-find-bar-searches-the-whole-chat.md)): **Cerca nella
  chat** finds every message, not only the loaded ones, counts them all and loads the history back to the one the reader
  steps to (`persistence/search.py`, `chat-find-store.ts`, `ConversationStore.loadBackTo`). The frontend log no longer
  holds the text of a search (`nginx.conf`). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the changed T-SEC-06 in the `docker` level.
- [ ] P22.2 The user chooses the image profile and the quality ([ADR
  0088](decisions/0088-the-user-chooses-the-image-profile.md)): **Usa** on the image rows of **Modelli AI**, custom
  checkpoints included, and **Qualità immagini** with **Alta** and **Rapida**. The next image uses them, a job keeps the
  ones it started with, and **Rigenera** keeps those of its image. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a real run that draws with two checkpoints one
  after the other.
- [x] P22.3 A switch for recognizing photo requests in the messages: **Foto su richiesta** in **Impostazioni**, on by
  default, over `GET` and `PATCH /settings`. With it off a message never draws a photo, and the screen says so and what
  still does ([ADR 0054](decisions/0054-photos-asked-for-in-words.md)). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P22.4 An avatar can be deleted: **Elimina** on every variant but the main one, with a confirmation that says
  whether the image is lost or stays in **Immagini**. The main avatar goes only after another one becomes main, and the
  screen says so. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P22.5 Import and export of a world: **Importa mondo** in **Mondi**, with the import report, and **Esporta** in the
  editor of a world or an own book, over the routes of P12.4. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P22.6 A reply or a drawing can be stopped with **Ferma**, queued or running ([ADR
  0091](decisions/0091-stopping-a-reply-or-a-drawing-from-the-chat.md)): a message names its job, and a stopped new
  version of an image gives the earlier picture back. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P22.7 The **Dati** page ([ADR 0089](decisions/0089-backups-from-the-data-page.md)) lists the backups with their
  size and whether a deletion made them stale, makes one now, and shows the restore command as text. Its tests [passed
  on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P22.8 The empty **Personaggi** list offers the three demo characters with **Aggiungi i personaggi dimostrativi**.
  Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).

Exit: T-MSG-14, T-MSG-15, T-MOD-06 and T-LOR-09 pass, with the `lint`, `unit`, `integration` and `e2e` levels.

## P23: Group conversations

**Depends on:** P21. **Areas:** consistency, prompts, quality level.

One chat with two or three characters. The decision and its measurement were written first: whether one text model keeps
the voices apart, and what a change of speaker costs. On 2026-12-25 the owner asked to build the product before the
measurement, which still decides whether groups stay as they are.

- [ ] P23.1 The proposed decision ([ADR 0090](decisions/0090-group-conversations.md)): members fixed at the start, code
  that decides who answers, one prompt for each member over a shared transcript, memories kept apart, and the targets
  that accept or reject it. Only the static checks ran; waiting on T-QLT-11 and on the owner.
- [ ] P23.2 The measurement, T-QLT-11 ([group chat evaluation](consistency-engine.md#group-chat-evaluation)): a probe
  that writes the prompts of two layouts from the product's own blocks, plays scripted chats, judges the replies and
  gives the decision of ADR 0090, and `tests/quality/GroupChat.Tests.ps1`, which runs it on the real text model. The
  product does not change. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a
  full `test quality GroupChat` on the GPU.
- [x] P23.3 The members of a chat, the author of each message and one extraction cursor for each member
  ([`conversation_members`](data-model.md#conversation_members), revision 0032). Every stored chat gets its character as
  its only member, and nothing changes for it. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P23.4 Memories, episodes, extraction runs and relationship state read and written for one member, never by chat
  alone; a changed message weighed for each of them; **Ricorda questo** for every member that read the message; a group
  hidden and deleted with any of its characters ([Delivered in P23.4](memory-engine.md#delivered-in-p234)). Its tests
  [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P23.5 The prompt of a member of a group ([Groups](prompting.md#groups)): who the others are, one transcript that
  is the same for every member, and the turn at the end; its own card, state, notes, books and last photo. A private
  chat keeps the same bytes, compared before and after with the demo characters. The probe of T-QLT-11 sends the
  product's own texts, which are those it had. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P23.6 Who answers a message of a group ([Groups](prompting.md#groups)): the members it names, in that order, or
  everybody, and the one that opened the round before comes last. One reply and one job for each, written in the order
  of the chat; a message goes before the replies that still wait. A reply ends where it writes for another member, and
  is compared only with its own member's replies. The probe of T-QLT-11 uses the same turns and the same cut. Its tests
  [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P23.7 Extraction and summaries of a group ([Delivered in P23.7](memory-engine.md#delivered-in-p237)): the prompts
  show who wrote each line and say whose memories are asked for, with rules and an example of their own; code keeps the
  words of another member out of the facts about the user and about the member that remembers; the one summary names
  everybody. A chat with one character sends the same bytes, compared before and after. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on T-QLT-06 with `group`, 18 windows with a target
  for the words of the other character ([In a group](consistency-engine.md#in-a-group)), which no model has read.
- [x] P23.8 The voice messages and the photos of a group ([Groups](prompting.md#groups)): a note is for everybody until
  its transcript is there, and then only the members that its words call answer; each member speaks with its own voice.
  One member sends a photo, from its own card and its own last photo, and nobody else answers ([scene
  prompt](image-generation.md#input-to-the-model)). A chat with one character keeps its rules and its scene prompt, byte
  by byte. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P23.9 A group from the API ([API](api.md#conversations)): `POST /conversations` starts one with
  `other_character_ids`, two characters at most until a run with three; nobody writes first in it
  ([scheduler](scheduler.md#per-conversation-settings)) and nobody proposes a photo; the list tells who is in a chat,
  who wrote last and who writes now, and the downloaded file who wrote each message. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P23.10 A group in the app ([frontend](frontend.md#2-conversation)). The open chat takes every reply of a
  round and knows who writes, who draws and who waits; names and pictures in the chat, in its header and in the list;
  **Insieme a**, in **Nuova conversazione**, starts a group. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P23.11 The details, the memories and the state of each member in the app. The Memory Studio reads the
  relationship of its own character in a group, and a memory added there is of that one alone; the details of the chat
  show one character at a time, chosen by name; **Perché questa risposta** and **Ricorda questo** are about the
  character that wrote the message, and a message of the user is remembered by everybody. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).

Exit: T-GRP-01 to T-GRP-12 pass, with the `lint`, `unit`, `integration` and `e2e` levels; T-QLT-11 and T-QLT-06 with
`group` have run on both catalog text profiles, and ADR 0090 holds its numbers and what the owner decided with them.

## P24: Voice messages

**Depends on:** P21, P22. **Areas:** speech runtime, messaging, prompts, characters, network, frontend.

The user records, also from the phone, and the character can answer with its own voice, with two local models on the CPU
([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)).

- [ ] P24.1 HTTPS on the home network, with one command and a guide in the app, so that the phone's browser gives the
  microphone ([ADR 0093](decisions/0093-https-on-the-home-network.md)). The headers `Permissions-Policy` and
  `Content-Security-Policy` let the app's own pages use the microphone and play a recording; the backend accepts the LAN
  address over HTTPS too, with a cookie of its own, and gives the certificate to a phone; a tool makes the certificate
  and the service `lyrveil-https` serves the app with it; `scripts\lyrveil.cmd phone` turns it on, off and tells its
  state, and start, stop and status know the service; the page **Microfono dal telefono** in **Impostazioni** and the
  guide in [Operations](operations.md#4-turn-on-the-microphone) lead through the steps on an iPhone and on Android. Its
  tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on T-DCK-08 to T-DCK-10 and the
  rest of T-VOC-01 in the `docker` level, and on one real iPhone and one real Android phone.
- [ ] P24.2 The speech container with its two engines, optional at the start ([ADR
  0092](decisions/0092-voice-messages-with-two-local-speech-models.md)). Built: the service in `speech/`, with its
  routes for a recording and for a text, its limits, a model that loads when needed and leaves the memory after 5
  minutes, and its image; Compose, `setup.cmd`, `start.cmd` and `status.cmd` know it as optional, so a missing image or
  a container that does not start is only a warning. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on T-VOC-03 in the `docker` level and on the two
  real models, which the rest of T-VOC-02 needs.
- [ ] P24.3 The two models in the catalog and in the download command, and the port of the backend ([ADR
  0092](decisions/0092-voice-messages-with-two-local-speech-models.md)). Built: a third list in the catalog, with one
  profile for each task and its files, sizes, hashes and license; `scripts\lyrveil.cmd models -Speech` downloads them,
  and nothing else does unless they are named or `-All` is given. The backend has the port `SpeechRuntime`, its client
  and a fake service for the tests. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md);
  waiting on T-VOC-03 in the `docker` level and on a download of the real files.
- [x] P24.4 A recording is stored, shown and played, and deleted with its message ([ADR
  0094](decisions/0094-voice-notes-in-the-chat.md)). Built: migration `0031`; the reader of the one WAV format, with the
  length and the waveform; the `voice` of a message and `GET /media/voice/{id}` with parts of the sound; the sounds in
  the purges, in the deletion of a message and in the backups; a start that removes the files no message names. Its
  tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P24.5 The recording is transcribed in a lane of its own, then the character answers; a failed transcription can be
  repeated or typed ([ADR 0094](decisions/0094-voice-notes-in-the-chat.md)). Built: the second worker, the settings and
  `GET /voice`; the upload, the transcription and the reply that waits for it; the photo asked by voice; what a failure,
  a stop, a deletion and a restart leave; the failed note sent again, transcribed or typed; the marks that tell the
  character which words were dictated; the notes in the chat list and in the downloaded chat. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P24.6 Each character has a voice chosen by rules, that only the user changes ([ADR
  0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). Built: the ten voices with how they
  sound; the rules that put them in order for a card, with their reasons; the table `character_voices`, written once by
  the rules and then only by the user; the routes that show the voices, choose one and play a sentence. The page is in
  P24.9. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a person who listens
  to the ten voices.
- [ ] P24.7 A message of the character is heard in its voice, on request or because the reply is a voice message ([ADR
  0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). Built: the words that are said for a
  message; the sound on request, made after the text in the worker of the transcriptions; what a failure, a stop,
  another version, a deletion and a restart leave; the prompt of a spoken reply; when a chat wants one; the reply that
  is a voice message from the start, and the written one that takes its place when it cannot be spoken. The controls are
  in P24.9. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on [the checks of the
  voices](pending-checks.md#voice).
- [x] P24.8 The recorder, the voice bubble and the player, on the computer and on the phone ([ADR
  0094](decisions/0094-voice-notes-in-the-chat.md), [ADR
  0113](decisions/0113-recording-a-voice-message-in-the-browser.md)). The bubble plays a note, always shows its text and
  says why it has none. The microphone in the composer records with one tap; the recording is heard, sent or thrown
  away, and waits in its chat when a call, a locked phone or a visit elsewhere ends it. The sending shows its progress
  and can be repeated. Where the microphone does not open a dialog says why and what to do, and takes a sound file. The
  chat list names a voice message. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P24.9 The choice of the voice and the voice settings. Built: **Modelli per i vocali** in **Modelli AI**, with what
  each speech model is for and its download; **Messaggi vocali** in **Impostazioni**, with the switch and when the
  characters answer with their voice; **Sta registrando un vocale…** in the chat and in the list; **Risposte vocali** in
  the details of a chat; **Ascolta** on a message of the character; **Voce** in the profile of a character, where the
  voices are heard and one is chosen; how the two speech models are, in the settings. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P24.10 "Mandami un vocale", written in the chat, gets a voice message ([ADR
  0114](decisions/0114-a-voice-message-asked-for-in-words.md)). Built: the word lists in Italian and in English, their
  reader, shared with the photo requests, and the choice of the reply. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).

Exit: T-VOC-01 to T-VOC-13 pass, with the `lint`, `unit`, `integration`, `docker` and `e2e` levels. In the real app,
from an iPhone and an Android phone over HTTPS: a recording is transcribed and answered; a character answers by voice in
its own voice, which is the same after a restart. The owner listens to the ten voices and confirms which is which. The
time from the end of a recording to its text, and the memory of the container beside the owner's text model, are written
down.

## P25: Long memory and daily use

**Depends on:** P21, P22. **Areas:** memory, consistency, prompts, messaging, frontend, data.

On 2026-12-24 a study of 89 similar projects gave 84 ideas. Two readers judged them against this code, and found some
defects of Lyrveil on the way. This phase holds those defects, and the ideas that need no new model, no measurement
first and no change of a project rule.

Memory:

- [x] P25.1 The last messages of a chat become memories when the chat goes quiet ([idle
  flush](memory-engine.md#delivered-in-p251), [ADR 0096](decisions/0096-no-message-is-forgotten-in-silence.md)): after
  15 quiet minutes with at least 4 unread messages, also with proactive messages off. The pass of each minute queues one
  job for one chat, and only while the text model is loaded and no image waits. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P25.2 No message falls between the newest summary and the history when long messages fill the prompt ([Delivered
  in P25.2](memory-engine.md#delivered-in-p252), [ADR 0096](decisions/0096-no-message-is-forgotten-in-silence.md)): each
  stored prompt says from which message its history started, and a message before it with no summary gets one at once.
  Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P25.3 A fact the user says again counts as said now ([Delivered in P25.3](memory-engine.md#delivered-in-p253)):
  the memory becomes recent and one step more important, in the same row, and its history says **Ripetuto da te**. A
  repetition by the character, an older message and the same words denied change nothing. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P25.4 A short profile of the user (work, home, family, animals, health, tastes), chosen by code from the sure
  memories, closes the stable text of every prompt, and its facts are not recalled a second time ([ADR
  0097](decisions/0097-a-short-profile-of-the-user.md)). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on `test quality LongMemory` before and after.
- [ ] P25.5 The best two recalled memories at most bring the user's own words of the old message, with their day, when a
  summary already covers that message and nothing it said was replaced, refuted or deleted ([ADR
  0098](decisions/0098-the-users-own-words-beside-a-memory.md)). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on `test quality LongMemory` before and after.
- [ ] P25.6 The topic that the last extraction run named scores the memories of a reply, while the messages it was read
  from are unchanged and recent, and the newest three goals and two changes of the story follow the open threads in
  [block 4](prompting.md#block-4-state-and-time). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on `test quality LongMemory` before and after.
- [x] P25.7 **Ricorda questo**, on a finished message of the chat, makes a certain and lasting memory of it ([Delivered
  in P25.7](memory-engine.md#delivered-in-p257)): the user sees and corrects the text first, asking twice keeps one
  memory, and it stays when the message is edited or deleted. A message of the character never becomes a fact about the
  user. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).

Chat:

- [x] P25.8 A chat set to one language and written in another says so and offers the change, because extraction,
  summaries and checks follow the language that is set ([ADR
  0099](decisions/0099-the-written-language-is-told-and-the-user-decides.md)): `written_language` on the open
  conversation, told from the user's last messages, and one line in the chat that sets the language or goes away. The
  photo detector also has English lists. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P25.9 Several messages in a row get one reply, with no fixed wait ([ADR
  0100](decisions/0100-several-messages-in-a-row-get-one-reply.md)): a message sent while the reply before it is queued,
  or runs and has shown no text, joins it, and the prompt holds every message since the character's last one. A reply
  that shows text is never thrown away. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P25.10 The recent history says when the day changes ([Day markers](prompting.md#day-markers)): the first message
  of each day has a line with its whole date, always the same text for the same message, so the prompt cache is kept;
  block 4 tells the day of a history that starts within one; a marker the model copies is removed from the reply (rule
  N6). Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on `test quality
  LongMemory` before and after.
- [x] P25.11 A text model chosen but not applied yet never changes the prompt format of the one that runs ([Sampler
  presets](prompting.md#sampler-presets)): before each text stage the scheduler asks the runtime which model it has
  loaded, and the prompt format and the stop sequences are those of that model. The launch file, which names the next
  one, decides only when the runtime cannot tell. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P25.12 Each reply records the model, the sampler and the times that made it
  ([`message_variants`](data-model.md#message_variants)): `generation_params_json` holds the model the runtime had
  loaded, the values sent, the window, the tokens and the times, with no word of the chat, and **Diagnostica** shows
  them under **Come è stata scritta**. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P25.13 A reply can be written again with a direction ([ADR
  0101](decisions/0101-a-new-version-of-a-reply-can-have-a-direction.md)): beside **Rigenera** a menu offers **Più
  breve**, **Più lunga**, **Più dolce**, **Più ironica**, **Cambia argomento** and one line of the user's own, which
  passes the content guard. It is the last line of the anchor of that version, is stored with it, and no later prompt,
  memory or summary reads it. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on
  a check with the real model.

Screens and data:

- [x] P25.14 A photo opens full screen inside the app, in the chat, in its details and in the gallery: it closes with
  `Esc`, a tap and the back button of the phone, steps among the loaded photos, and has **Salva**, **Apri in Immagini**
  and, where the server accepts it, **Rigenera**. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P25.15 **Perché questa risposta**, on a finished text of the character, names in plain words the memories that
  version had in its prompt, each with its place in the Memory Studio, without diagnostic mode; it says when there were
  none and when nothing is stored. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P25.16 **Scarica la chat** in the chat's menu saves it as a Markdown file with its days, authors and captions, and
  **Impostazioni > Dati** saves every chat in one, only on the computer ([Downloading a
  chat](operations.md#downloading-a-chat)). Both say first that the file is not encrypted. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P25.17 **Dimensione dei messaggi** in **Impostazioni**, four sizes for this browser with a sample, for the
  bubbles, the editor of a message and the composer, which stays at 16 px or more on a phone. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P25.18 A start that must migrate the database makes a backup first, and stops without a change when it cannot; the
  Windows folder keeps the newest 14 copies, or `LYRVEIL_BACKUP_KEEP` ([ADR
  0102](decisions/0102-a-backup-before-a-migration-and-a-limit-on-the-copies.md)). Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on T-DCK-15 in the `docker` level.

Exit: T-MEM-28 to T-MEM-34, T-CON-15, T-MSG-16 to T-MSG-22, T-IMG-20 and T-DCK-15 pass, with the `lint`, `unit`, `integration`, `docker`
and `e2e` levels. On the GPU, `test quality LongMemory` runs before and after P25.4, P25.5, P25.6 and P25.10 on the same
model, and none of its scores falls.

## P26: Realistic characters

**Depends on:** P22. **Areas:** images, characters, model catalog, policy, frontend, quality level.

The owner asked for realistic people beside the anime characters, and whether the anime model is the best choice for an
RTX 4070 with 12 GB and 32 GB of RAM. The study found no proof that another model beats NoobAI-XL 1.1, which stays the
default, and one serious rival, Anima, to be measured. For realistic people a photographic SDXL checkpoint uses the graph,
the container and the memory that are measured already; newer models may draw better and need a measurement first.

- [ ] P26.1 The study of the image models is written, with its sources, what is measured and what nobody could prove
  ([2026-12-24](verification/2026-12-24-image-models.md)). No model was run for it. Only the static checks ran; waiting on
  the comparison of P26.7.
- [x] P26.2 The gaps in the image safeguards are closed for every style ([ADR
  0103](decisions/0103-nothing-switches-off-an-image-safeguard.md)): no CFG under 2, nothing in a card or a scene that
  negates the adult look or the clothes, no nudity from a card's tags, a check of the text of a request and of a stored
  prompt that is drawn again. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P26.3 A character is **Anime** or **Realistico** ([ADR
  0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)), chosen in **Aspetto** and in the short form of
  a new character, never by a model. Versions, export and import keep it, everything from before is anime, and each
  picture remembers its style. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [x] P26.4 One image model for each style ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)),
  chosen in **Modelli AI**: NoobAI-XL 1.1 for the anime characters, and Juggernaut XL Ragnarok, downloaded only on
  request, for the realistic ones. Illustrious XL left the catalog. A missing realistic model stops the picture with its
  reason, and a picture is drawn again only in its style. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P26.5 A realistic character is drawn with the words of a photograph ([ADR
  0105](decisions/0105-the-words-of-a-photograph.md)): the age as a number for everybody, clothes always said, its own
  house style, negative and sampler values. The anime prompts do not change. The Creator says how odd hair and eye
  colours look in a photo. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the
  owner's first pictures, since nothing has been drawn.
- [x] P26.6 A request for the likeness of a real person is refused ([ADR
  0105](decisions/0105-the-words-of-a-photograph.md)), in the looks and tags of a card, in a draft and in an image
  request, with its reason in Italian and in English. A photograph leaves out a tag that names a person. It is best
  effort ([Real people](security.md#real-people)). Open: no picture carries a visible mark that says it is generated.
  Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md).
- [ ] P26.7 A blind comparison of the two image models of each style on the owner's PC, that no rebuild can spoil ([ADR
  0106](decisions/0106-a-blind-comparison-decides-the-default-image-models.md)): `scripts\lyrveil.cmd test quality
  ImageModels` ([T-QLT-12](testing.md#t-qlt-12-blind-comparison-of-the-image-models)) draws the same invented adults,
  scenes and seeds with NoobAI-XL 1.1 and Anima Aesthetic v1.1, and with Juggernaut XL Ragnarok and Juggernaut Moss V1.
  It writes a page that names no model, a key that is written once, and the times and the memory of each model. `test
  quality-rating` reads the owner's answers and applies a rule written before anybody looked. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the files of the four models and on the
  comparison.
- [ ] P26.8 Moved to P27.1 and P27.2: the owner asked on 2026-12-24 for a second image model in each style.
- [ ] P26.9 For later, not started: the character's own approved portrait, drawn by Lyrveil, as the reference that keeps
  its face. The owner decided on 2026-12-24 to look at it again after P26.7, and only for faces: one of the four image
  models draws the picture with its safety negative, then a second pass draws the face alone again, and clothes, body and
  background stay as they are. The candidate is [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B)
  (Apache 2.0), as a tool behind the scenes and not as a fifth model to choose. Before it: the owner's yes, a blind test
  with and without the pass in both styles, a check that no face looks younger, and an exception to
  [ADR 0103](decisions/0103-nothing-switches-off-an-image-safeguard.md) for the face alone, because the model is made for
  CFG 1. Its [Base version](https://huggingface.co/black-forest-labs/FLUX.2-klein-base-4B) takes a CFG of 4, in 50 steps
  and not 4. Not known yet: how well it keeps a face, the time it adds, how to find the face in a picture, and how it fits
  in 12 GB, since its card asks for about 13. Its full files take about 16 GB of disk.

Exit: T-IMG-21 to T-IMG-26 and T-CHR-16 pass, with the `lint`, `unit`, `integration` and `e2e` levels, and T-QLT-12 has run on
the GPU. The owner looks at the same characters in both styles, no one looks younger than 18 or loses clothes unasked, and
the time and the memory of a realistic picture are written down.

## P27: Models inside the app

**Depends on:** P24, P26. **Areas:** model catalog, download tool, orchestrator, images, backend, frontend, setup.

The owner decided on 2026-12-24 that exactly four image models can be chosen, two for each style, and that the app itself
downloads a model that is missing, so that nobody needs a command. NoobAI-XL 1.1 and Juggernaut XL Ragnarok stay the
defaults. Anima Aesthetic v1.1 and Juggernaut Moss V1 are the second choices.

- [ ] P27.1 A profile of the image list can have several files instead of one checkpoint: a diffusion model, a text
  encoder and a VAE, each with its folder, size and hash ([Model catalog](models.md#image-profiles-with-several-files)).
  The download command, the states and the mounts of the image runtime know them; the two models of P27.2 use it. Its
  tests outside the `docker` level [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the
  test of the model folders in that level (`ImageRuntime.Tests.ps1`) and on a start of the image runtime with the new
  mounts.
- [ ] P27.2 Anima Aesthetic v1.1 and Juggernaut Moss V1, each with its own graph and its own way of writing the prompt
  ([ADR 0108](decisions/0108-the-second-image-model-of-each-style.md)): each profile with its three files, a graph of
  one pass, the sizes of **Alta** and **Rapida**, the retry in tiles and **Rigenera**. Anima gets the tags with the ages
  in words, Juggernaut Moss a photograph in sentences. A stored prompt is drawn only by a model of its architecture. Its
  tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the first pictures.
- [ ] P27.3 The app can download a missing model of the catalog, say how far it is, pause, go on and cancel ([ADR
  0107](decisions/0107-download-models-from-the-app.md)). The app itself keeps no route to the Internet: the download
  tool runs in a container of its own, which setup creates and the orchestrator starts, and which gets nothing but
  identifiers of the catalog. The routes and the event are there; the buttons are in P27.4. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on T-MOD-09 in the `docker` level and on a real
  download, a pause and a restart on the owner's PC.
- [ ] P27.4 The first start and every screen that needs a missing model lead to its download ([ADR
  0107](decisions/0107-download-models-from-the-app.md)). **Modelli AI** has **Scarica** on every model that is not
  there, a dialog with the license and the space before the first byte, and a card with the progress, **Pausa**,
  **Riprendi** and **Annulla** ([Frontend](frontend.md#9-model-settings)). Every screen shows a line with the percent
  while a download is open. The chat list offers the two models that every chat needs while one is missing, and a reply
  or an avatar that waits for a missing model leads to **Modelli AI**. Setup points at the app beside the command. Its
  tests outside the `docker` level [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on the
  setup test in that level (`Setup.Tests.ps1`) and on an eye on the screens.
- [ ] P27.5 `--fast-disk` for the image runtime is a key of its launch file, `FAST_DISK` ([Launch
  files](configuration.md#launch-files)), off until it is measured. `test gpu ImageProfiles` draws the same pictures
  with and without it, and records the times, the memory and whether the pixels are the same. Planned: a smaller file
  takes the place of a present one only after it passes the measurement of the
  [study](verification/2026-12-24-quantized-models.md), which is written and names the candidates. No model was run for
  the study. Its tests outside the `docker` level [passed on 2026-12-25](verification/2026-12-25-automated-levels.md);
  waiting on the tests of the launch file in that level (`ImageRuntime.Tests.ps1`) and on the runs on the owner's PC.

Exit: T-MOD-07 to T-MOD-10 pass, with the `lint`, `unit`, `integration`, `docker` and `e2e` levels. On the owner's PC each
of the four image models is downloaded from the app and draws the same anime or realistic character, with its time and its
memory written down, and a download survives a restart of the computer.

## P28: A character from a few words

**Depends on:** P26.3. **Areas:** characters, images, prompts, backend, frontend.

The owner asked on 2026-12-24 for an editor that makes a character inside the app: from a few words, which the text model
turns into the right fields, with a profile picture that can be drawn again until it is right. The Creator already wrote
a draft from a description (P03.3). Two things were missing. The draft left the English look empty, because the tag
translation of P05.3 was never connected, so a picture did not follow the description. And no picture could be drawn
before the character was saved.

- [ ] P28.1 The look that a draft describes, or that the user writes, becomes the English tags the pictures need ([ADR
  0110](decisions/0110-tags-that-follow-the-written-look.md)). A draft brings them, or says that they are missing and
  offers to try again. A save has them written when nobody is chatting, and a first picture writes them before it is
  drawn. Only the texts that changed get new tags: locked fields and tags chosen by hand stay. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a real model.
- [ ] P28.2 The portrait of a character that is not saved yet, drawn again with another seed or with other looks ([ADR
  0109](decisions/0109-a-portrait-before-the-character-is-saved.md)). The backend draws the card in the form with a
  fixed scene, so another portrait needs no text model. The one that is chosen becomes the avatar when the character is
  saved, and the others go after a day. Its screen is P28.3. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a real model.
- [ ] P28.3 **Nuovo personaggio** starts from a description: the card, then its portrait, then every field to check.
  **Un altro ritratto** draws another, the last six stay to choose from, and an image of the user's own can take their
  place. **Compila a mano** opens the empty form, whose portrait can be drawn too. The browser keeps it all until the
  save. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a real model.
- [ ] P28.4 A second request changes the draft instead of writing it again from nothing. **Cambia questa scheda** sends
  the card on show with the request, the Creator lists the fields that changed, and **Torna alla scheda di prima** puts
  the previous card back. Its tests [passed on 2026-12-25](verification/2026-12-25-automated-levels.md); waiting on a
  real model, which must show how much of the card a 12B model leaves alone.
- [x] P28.5 The seed that a card chooses for its pictures has an effect ([Seed](image-generation.md#seed)). A photo
  takes a new seed, always the same one, or the next of a series. An avatar, a portrait and **Rigenera** always take a
  new one. The Creator says in plain words what each choice does. Its tests [passed on
  2026-12-25](verification/2026-12-25-automated-levels.md).

Exit: T-CHR-17 to T-CHR-21 pass, with the `lint`, `unit`, `integration` and `e2e` levels. On the owner's PC a character made
from one sentence, in each style, has a portrait that shows the hair, the eyes and the clothes of its card.

## P29: The look of a character from a picture

**Depends on:** P28.3. **Areas:** characters, images, speech service, backend, frontend.

The owner asked on 2026-12-26 for a picture to use as a reference in the editor. Lyrveil reads the picture with a small
local model and proposes the hair, the eyes, the skin, the marks, the accessories and the clothes as words. The user
corrects them, and the portrait is drawn from the words as today: the same look on another, invented face. The picture
is never given to an image model and is not kept (R-IMG-15). The study for it found two gaps in what exists, which come
first.

- [x] P29.1 The words that make a person look younger are left out of the pictures of every image model, NoobAI included
  ([ADR 0115](decisions/0115-no-word-for-a-young-look-in-any-picture.md)). Its test [passed on
  2026-12-26](verification/2026-12-26-look-from-a-picture.md).
- [x] P29.2 The page says which pictures may be uploaded, where they are uploaded: only those that the user may use, and
  no photo of a real person without consent ([ADR
  0018](decisions/0018-adult-only-characters-and-content-safeguards.md)). Its tests [passed on
  2026-12-26](verification/2026-12-26-look-from-a-picture.md).
- [ ] P29.3 The model that reads a picture is in the catalog and is downloaded from **Modelli AI** or with a command.
  Its tests outside the `docker` level [passed on 2026-12-26](verification/2026-12-26-look-from-a-picture.md); waiting
  on a real download.
- [ ] P29.4 The service `lyrveil-speech` reads a picture with it, on the processor, so that the video card stays free.
  Its tests [passed on 2026-12-26](verification/2026-12-26-look-from-a-picture.md); waiting on the real model.
- [ ] P29.5 The backend turns the reading into the fields and the tags of a card, and refuses what no card may hold. Its
  tests [passed on 2026-12-26](verification/2026-12-26-look-from-a-picture.md); waiting on the real model.
- [ ] P29.6 The editor reads the look from a picture, when a character is created and later. The model that writes a new
  card is told the same words. Its tests [passed on 2026-12-26](verification/2026-12-26-look-from-a-picture.md); waiting
  on the real model.
- [ ] P29.7 The owner's PC: pictures drawn by Lyrveil in both styles are read, and the time and the memory written down.

Exit: T-IMG-27, T-CHR-22 to T-CHR-25 and T-MOD-11 pass, with the `lint`, `unit`, `integration` and `e2e` levels. On the
owner's PC the look read from a picture that Lyrveil drew is the look of its card, in both styles.

## P30: A photo that the character offers

**Depends on:** P05.5. **Areas:** images, chat, backend, frontend.

The owner asked on 2026-12-26 for the card of the contextual mode, whose storage and answers had waited since P05.5a.
Nothing asked the model for the decision either, so the phase holds both ([ADR
0117](decisions/0117-a-photo-that-the-character-offers.md)).

- [x] P30.1 After a reply, while nobody is writing, the text model decides whether the character has something to show:
  at most once an hour in a chat, and 20 messages after the last question or the last photo, whatever it answered.
  Its tests [passed on 2026-12-26](verification/2026-12-26-photo-that-the-character-offers.md).
- [x] P30.2 A photo that waits for an answer is in the chat's document, leaves the other devices once it is answered,
  and closes when a message it came from is edited, deleted or written again. Its tests [passed on
  2026-12-26](verification/2026-12-26-photo-that-the-character-offers.md).
- [x] P30.3 The character knows which photo it offered and is told not to say that it has sent it. A message that asks
  to send it, written or dictated, draws it. Its tests [passed on
  2026-12-26](verification/2026-12-26-photo-that-the-character-offers.md).
- [x] P30.4 The chat shows the offer with **Sì** and **No**. Its tests [passed on
  2026-12-26](verification/2026-12-26-photo-that-the-character-offers.md).
- [x] P30.5 **Foto proposte dal personaggio** in **Impostazioni**, off by default. Its tests [passed on
  2026-12-26](verification/2026-12-26-photo-that-the-character-offers.md).
- [ ] P30.6 The owner's PC: how often a character offers a photo, and how many of the offers fit the talk.

Exit: T-IMG-28 to T-IMG-30 pass, with the `lint`, `unit`, `integration` and `e2e` levels. On the owner's PC, in one long
chat, most of the offers fit what the two are speaking of, and no offered photo is drawn without a yes.

## P31: Worlds and scenarios together

**Depends on:** P12, P28. **Areas:** lore, scenarios, chat list, prompts, backend, frontend.

The owner asked on 2026-12-26 for a better handling of worlds and scenarios, and for a filter of the chats by world ([ADR
0118](decisions/0118-worlds-and-scenarios-together.md)).

- [ ] P31.1 No reply reads an archived world. One condition in `reply_books` decides for a reply, a caption, an
  offered photo and a message sent first. Written; waiting on its tests.
- [ ] P31.2 The opening message of a scenario shows names, and a scenario keeps its persona. The form offers the
  personas, and an archived one is kept. Written; waiting on its tests.
- [ ] P31.3 The chat list can show only the chats of one world, in the API and in the app. Written; waiting on its
  tests.
- [ ] P31.4 The worlds of a chat are chosen when it starts, also in the form of a scenario, and a world can start a chat.
  Written; waiting on its tests.
- [ ] P31.5 The details of a chat say which worlds it reads and why. Written; waiting on its tests.
- [ ] P31.6 A scenario and a world can be copied. Written; waiting on its tests.
- [ ] P31.7 The text model proposes a world, more entries or a scenario from a description, to correct before the save.
  Written, in the backend and in the app; waiting on its tests.
- [ ] P31.8 The owner's PC: how good the proposed entries and scenarios are, and how long they take.

Exit: T-LOR-10 to T-LOR-17, T-MSG-23 and T-MSG-24 pass, with the `lint`, `unit`, `integration` and `e2e` levels. On the owner's
PC a world written from a description needs few corrections, and its entries reach the replies of a chat that touches them.

## P32: A character that starts from a Character Card

**Depends on:** P28, P29. **Areas:** characters, prompts, safeguards, lore, backend, frontend.

The owner asked on 2026-12-26 for a character that starts from a card made for another application ([ADR
0119](decisions/0119-a-character-that-starts-from-a-character-card.md)). The import that ADR 0073 removed does not come
back: the card is the text that a new character is written from.

- [ ] P32.1 The files of a card are read, limited, cleaned and judged. The reader (`domain/ai_card.py`,
  `media/ai_card_file.py`), the safeguards (`consistency/ai_card_guard.py`) and the route `POST /characters/ai-card`
  are written. T-CHR-26 and T-CHR-27 wait for GitHub.
- [ ] P32.2 The text model writes a new character, and a scenario, from the text of a card. The prompt
  (`prompts/ai_card_draft.py`), the rules of its answer (`services/ai_card_draft.py`), the job and the fields of `POST
  /characters/drafts` are written. T-CHR-28 waits for GitHub.
- [ ] P32.3 **Nuovo personaggio** starts from a card, and **Importa un personaggio** leads there. The panel at the
  opening question of the Creator (`ai-card-start.ts`, `ai-card-panel.ts`) and the way from the import
  (`character-import.ts`, `CHARACTER_CARD`) are written; T-CHR-30 waits for GitHub.
- [ ] P32.4 The picture, the scenario and the lore of a card are added when the user wants them. The picture as
  portrait, the route that fills an own book with the lore of a card (`LoreService.import_card_lore`) and what the
  Creator saves after the character (`ai-card-extras.ts`) are written; T-CHR-29 and T-CHR-30 wait for GitHub.
- [ ] P32.5 The owner's PC: real cards, short and long, in both styles.

Exit: T-CHR-26 to T-CHR-30 pass, with the `lint`, `unit`, `integration` and `e2e` levels. On the owner's PC most of ten real
cards become characters that the user keeps with few corrections.

## P33: Larger groups

**Depends on:** P23. **Areas:** chat, memory, prompts, backend, frontend.

The owner asked on 2026-12-26 for groups with more characters ([ADR 0120](decisions/0120-larger-groups.md)).

- [ ] P33.1 The database knows who came and who left, and how a group answers
  ([`conversation_members`](data-model.md#conversation_members), revision 0033). No stored row changes, and the prompts
  of one character and of two are pinned by their SHA-256. The revision went up and down on a database in memory and the
  tests without a database passed; waiting on T-GRP-20 in the `integration` level.
- [ ] P33.2 Up to six characters: two answer at a time from three, and words such as "ragazzi" call everybody.
  Written: who answers a message or a voice note, and the short identities of block 1 ([Groups](prompting.md#groups));
  the limit of six, and the choice of who answers ([Conversations](api.md#conversations)).
  The tests without a database passed; waiting on T-GRP-13 and T-GRP-14 in the `integration` level.
- [ ] P33.3 The user makes one character speak, and a character can answer another one, once.
  Written: **Fai parlare** ([Messages](api.md#messages)), with its limit of 12 messages, and the answers between
  characters ([Groups](prompting.md#groups)). The tests without a database passed; waiting on T-GRP-15 and
  T-GRP-16 in the `integration` level.
- [ ] P33.4 Characters are added and removed, and nobody remembers what it was not there for.
  Written: what each one reads and remembers ([Memory engine](memory-engine.md#written-in-p334)), the names of who left
  in the prompts, the summaries and the download, and the routes that add and remove
  ([Conversations](api.md#conversations)). The tests without a database passed; waiting on
  T-GRP-17 and T-GRP-18 in the `integration` level.
- [ ] P33.5 A scenario can start a group.
  Written: who writes the opening message, one name for `{{char}}` in every prompt, and who answers first
  ([Groups](prompting.md#groups)); **Scenario** in **Nuova conversazione** offers those that fit the chosen characters.
  The tests without a database passed; waiting on T-GRP-19 in the `integration` level and T-GRP-21 in the `unit` level.
- [ ] P33.6 The app shows and handles up to six characters.
  Written: their pictures, names and colours in the list, in the header and in the chat, also of who has left
  ([Conversation](frontend.md#2-conversation)); up to six characters for a new chat, with who will answer
  ([Personas](frontend.md#12-personas)); who is added and removed, and who answers, in the **Chat** tab of the details;
  a chat that follows what another device changes; the lines of who came and who left among the messages;
  **Fai parlare** beside the composer ([Conversation](frontend.md#2-conversation)); the groups that a character has left
  in its memory ([Memory Studio](frontend.md#5-character-memory-studio)). Waiting on T-GRP-21 in the `unit` and `e2e`
  levels.
- [ ] P33.7 The owner's PC: three voices kept apart (T-QLT-11), the time of a round and the memory jobs of a group of
  six. Written: `test quality GroupChat three`, which measures a group of three with the targets of the pairs ([group
  of three](consistency-engine.md#a-group-of-three)). The unit tests of its probe wait for GitHub, and nothing has run
  on a real model ([Checks still to run](pending-checks.md#memory-and-group-chats)).

Exit: T-GRP-13 to T-GRP-21 pass, with the `lint`, `unit`, `integration` and `e2e` levels. On the owner's PC a group of three
meets the targets of T-QLT-11.

## P34: Sound effects

**Depends on:** P24.8. **Areas:** frontend.

The owner asked on 2026-12-26 for sounds that can be switched off ([ADR 0121](decisions/0121-sound-effects.md)).

- [ ] P34.1 Five sounds made in the browser, silent over a voice message or an open microphone. Written; its
  tests wait for GitHub.
- [ ] P34.2 **Effetti sonori** in **Impostazioni**, with the volume and a sample. Written; its tests wait for GitHub.
- [ ] P34.3 The sounds of the open chat and of a message in another chat. Written; its tests wait for GitHub.
- [ ] P34.4 The owner's ears: timbre and levels on the PC, the iPhone and the Android phone.

Exit: T-SND-01 to T-SND-04 pass, with the `lint`, `unit` and `e2e` levels. The owner finds the sounds pleasant and never too
loud beside a voice message.

## After 1.0

Candidates, not commitments, in this order for images:

1. img2img variations of the primary avatar with core nodes.
2. IP-Adapter or a LoRA per character. Both need extra models, so R-MOD-06 and the non-goals must change first.
3. A face detailer.

Other candidates: semantic memory search behind `MemoryRetriever`, SillyTavern world-info files,
an interface in languages other than Italian and English, the REST routes in the OpenAPI document
([APIs](api.md#the-openapi-document)). Personas and lore were built in P11 and P12 above. The Character Card import and
export of P10 were removed by [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md), so CHARX cards are no
longer a candidate.

Group conversations have their own phase, [P23](#p23-group-conversations), built before their measurement. What a change
of speaker costs depends on the template family. `chatml` and `gemma4` put the character before the history, so
KoboldCpp reads the whole prompt again unless SmartCache keeps a slot for each member ([ADR
0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)). `mistral_v3_tekken`, the family of the default
profile, puts the history first, so there a change of speaker should cost no more than a normal reply; T-QLT-11 measures
it. Larger groups, and members that come and leave, are [P33](#p33-larger-groups).
