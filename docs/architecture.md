# Architecture

Status: accepted (2026-11-01), reconciled with the delivered code on 2026-11-09. Implementation: the five services, the
flows and the failure handling below are delivered through phase P07 and checked by the automated tests of each phase
exit ([roadmap](roadmap.md)). The switches, the VRAM hold, the stop and the offline stack were measured on the real GPU
on 2026-11-25 and 2026-11-26 ([evidence](verification/2026-11-25-gpu-mode-switches.md)); the recovery from a real out of
memory (T-GPU-10) is not. The sixth service, `lyrveil-speech` (P24.2), passed its tests on 2026-12-25 without a model
([evidence](verification/2026-12-25-automated-levels.md)); its container has not run yet. Its third model, which reads a
picture (P29.4), is written and has not run.

Lyrveil has six Docker services. Three are always on and hold no model. Two are AI
runtimes that take turns on the GPU. The last one, optional, runs two small speech
models and one that reads pictures on the processor, and never touches the GPU. SQLite and the media files on the
WSL2 Linux filesystem are the only durable state.

## Components

```mermaid
flowchart LR
  browser["Browser<br/>http://localhost:4200"]

  subgraph edge["lyrveil-edge (bridge)"]
    fe["lyrveil-frontend<br/>nginx + Angular"]
  end

  subgraph app["lyrveil-app (internal)"]
    be["lyrveil-backend<br/>FastAPI, jobs, memory"]
  end

  subgraph control["lyrveil-control (internal)"]
    orch["lyrveil-orchestrator<br/>GPU state machine"]
  end

  subgraph runtime["lyrveil-runtime (internal)"]
    llm["lyrveil-llm<br/>KoboldCpp + text model"]
    img["lyrveil-image<br/>ComfyUI + image model"]
    speech["lyrveil-speech, optional<br/>speech and picture models on the CPU"]
  end

  db[("lyrveil-data volume<br/>SQLite + media")]
  models[("lyrveil-models volume<br/>read-only weights")]
  sock["Docker Engine socket"]
  gpu["RTX 4070<br/>one model at a time"]

  browser -->|"127.0.0.1:4200"| fe
  fe -->|"/api, /ws, /media"| be
  be --> db
  be -->|"control API + token"| orch
  be -->|"text generation"| llm
  be -->|"workflow + fetch image"| img
  orch -->|"allowlisted calls"| sock
  sock -.->|"start, stop"| llm
  sock -.->|"start, stop"| img
  orch -->|"NVML, memory only"| gpu
  llm --> gpu
  img --> gpu
  llm --> models
  img --> models
  speech --> models
```

| Service | Runs | Responsibility | Network | Published port | State |
| --- | --- | --- | --- | --- | --- |
| `lyrveil-frontend` | Always | Serves the built Angular app. Proxies `/api`, `/ws`, `/media`. Sets security headers. | edge, app | `127.0.0.1:4200` | None |
| `lyrveil-https` | When `LYRVEIL_HTTPS_PORT` is set | Ends TLS for the phones of the home network and passes everything to the frontend ([ADR 0093](decisions/0093-https-on-the-home-network.md)). | edge | `<bind address>:4243` | Reads `lan-tls/` of `data/` |
| `lyrveil-backend` | Always | Domain services, REST and WebSocket APIs, job queue and scheduler, memory and consistency engines, media store. Sole SQLite writer. | app, control, runtime | None | `data/` |
| `lyrveil-orchestrator` | Always | Model Lifecycle Manager: GPU state machine, leases, container control, NVML monitoring, recovery. | control | None | Memory only |
| `lyrveil-llm` | On demand | KoboldCpp with the active [text profile](models.md#text-profiles). Text generation and tokenizer. | runtime | None | None |
| `lyrveil-image` | On demand | ComfyUI with the active [image profile](models.md#image-profiles). Runs one workflow at a time. | runtime | None | Temporary files in tmpfs |
| `lyrveil-speech` | Always, optional | The two [speech profiles](models.md#speech-profiles) and the [vision profile](models.md#vision-profile) on the processor: a recording becomes text, a text becomes a WAV, and the pixels of a picture become scores ([contract](runtime-contracts.md#speech-service)). Loads a model when a request needs it, and frees it after 5 minutes without one. | runtime | None | None |
| `lyrveil-downloader` | On demand | Downloads the models that the user asks for in the app, and ends by itself ([Downloads from the app](operations.md#downloads-from-the-app)). Its tests passed with a stand-in; the container itself has not run yet. | download | None | Writes `models/`, reads `downloads/` of `data/` |

The speech service is started by `start.cmd` and not by the orchestrator, so the
Docker allowlist and the exclusive use of the GPU do not know it. It is optional:
without its image, its container or its models, text and images work the same
([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)). The backend asks it for the
text of a voice note (P24.5), for the sound of a character's message (P24.7) and for
what a picture shows, when the user gives one to the character editor
([ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)).

The orchestrator also starts and stops the downloader, apart from the GPU: it takes no
lease and no reply or picture waits for it.

Only `lyrveil-edge` and `lyrveil-download` can reach the outside. The backend, both runtimes and the speech
service sit on internal networks with no route to the Internet. This enforces offline operation
and keeps private text inside the machine
([ADR 0003](decisions/0003-service-topology-and-networks.md)).

## Invariants

These always hold. Tests check each one ([Testing](testing.md)).

1. **Exclusive GPU.** At most one of `lyrveil-llm` and `lyrveil-image` runs at any time.
2. **Single control point.** Only the orchestrator starts or stops the runtimes and the
   downloader, and only those three containers.
3. **Lease before work.** The backend calls a runtime only while holding a valid
   lease for that runtime's mode.
4. **Single writer.** Only the backend process opens SQLite. It runs one process with
   one job worker.
5. **Save first.** A user message is committed before any job is created for it.
6. **Runtime independence.** Showing history and images never needs a runtime. Files
   are copied to `data/media` before a message refers to them.
7. **Canonical protection.** Only an explicit user operation changes the canonical
   character definition.
8. **Conversation isolation.** Every memory query takes a mandatory scope. No
   repository method reads across conversations, except for the memories of the
   chats of the same character and persona that all opted in to shared memory
   ([ADR 0079](decisions/0079-chats-that-share-their-memories.md)).
9. **Local only.** No component calls a host outside the Docker networks at runtime,
   except the downloader, which fetches a model of the catalog when the user asks
   and sees no private data ([ADR 0107](decisions/0107-download-models-from-the-app.md)).
10. **No private text in logs.** Logs carry identifiers, sizes and codes, never message
    content, prompts or memory text.

## Layers

```mermaid
flowchart TB
  api["api: HTTP and WebSocket schemas and routers"]
  services["services: application use cases"]
  domain["domain: entities, enums, pure rules"]
  ports["ports: Protocols for runtimes, storage, clock, events"]
  adapters["adapters: SQLAlchemy, KoboldCpp, ComfyUI, orchestrator client, media"]

  api --> services
  services --> domain
  services --> ports
  adapters --> ports
  adapters --> domain
```

- `domain` imports nothing from the project except itself and performs no I/O.
- `services` depend on `domain` and on ports, never on an adapter.
- `api` only validates, calls a service and maps the result. It holds no business rule.
- `main.py` is the composition root. It alone wires adapters to ports.

Details are in [Backend](backend.md).

## Main flows

### Send a text message

```mermaid
sequenceDiagram
  actor U as User
  participant FE as Frontend
  participant BE as Backend
  participant Q as JobScheduler
  participant O as Orchestrator
  participant L as lyrveil-llm

  U->>FE: Send message
  FE->>BE: POST /api/v1/conversations/{id}/messages
  BE->>BE: Commit message, reply placeholder and job
  BE-->>FE: 202 message + job
  Q->>O: POST /v1/leases (mode llm)
  O-->>Q: Lease, state GENERATING_TEXT
  Q->>BE: Build context: memories, summary, recent messages
  BE->>L: POST /api/extra/tokencount
  BE->>L: POST /api/extra/generate/stream
  loop Each token
    L-->>BE: SSE token
    BE-->>FE: WebSocket message.delta
  end
  BE->>BE: Commit reply, consistency checks
  BE->>O: DELETE /v1/leases/{id}
  O-->>BE: State LLM_READY
  BE-->>FE: WebSocket message.completed
  Q->>Q: Enqueue extraction if the window is full
```

### Request an image

The backend prepares the prompt with the text model, hands over the GPU, generates,
stores the file and gives the GPU back. See
[GPU orchestration](gpu-orchestration.md#the-18-steps-of-an-image-request).

### Restart

1. The orchestrator starts in `RECOVERING`, inspects both containers and reconciles
   its state with what is really running.
2. The backend applies pending migrations and verifies FTS5 and WAL.
3. The backend requeues jobs left `running`, marks partial replies `interrupted` and
   fetches lifecycle events it missed.
4. The queue resumes. Scheduled events that were missed follow their policy. Nothing
   is generated retroactively ([Scheduler](scheduler.md#missed-events)).

## Failure domains

| Failure | Effect | Recovery |
| --- | --- | --- |
| `lyrveil-llm` crashes during a reply | Partial text is kept, marked `interrupted` | Orchestrator enters `RECOVERING` and reloads. Job retries once. |
| `lyrveil-image` runs out of memory | Image job pauses | One retry with tiled VAE decode, then a failed image message with a retry action. Text model returns either way. |
| Orchestrator restarts | Lease is lost, running job fails with `LEASE_LOST` | Reconcile, job retries without losing attempts. |
| Backend restarts | WebSocket clients reconnect, leases expire | Orchestrator returns to ready after lease expiry. Jobs requeue. |
| Another program takes the VRAM | Model cannot load | State stays `IDLE` with a clear reason, retries for a limited time. No external process is touched. |
| `lyrveil-speech` is missing, stopped or without a model | No speech, and no look from a picture. Text and images do not change | Docker restarts it after a crash. `setup.cmd` builds a missing image, and `scripts\lyrveil.cmd models -Speech` and `-Vision` download the models. |
| Docker Desktop stops | All services stop | `.\start.cmd` restores everything. SQLite commits are durable. |
| Power loss | Current generation is lost | SQLite in WAL with `synchronous=FULL` keeps every committed message. Staged media is cleaned at startup. |

## Repository layout

Every path below exists, except the ones marked "planned".

```text
lyrveil/
  frontend/              Angular application
  backend/               FastAPI application and migrations
  orchestrator/          Model Lifecycle Manager
  speech/                The two speech models and the one that reads pictures, on the CPU, over HTTP
  docker/
    llm/                 KoboldCpp image: Dockerfile, entrypoint
    image/               ComfyUI image: Dockerfile, entrypoint, requirements.lock, clip_tokens.py
  workflows/comfyui/     API-format ComfyUI workflows
  config/                model-catalog.json, and examples/ with launch files for reference only
  scripts/               lyrveil.ps1, lyrveil.cmd, the PowerShell modules in lib/, and ci/ checks
  tests/                 End-to-end (e2e/), Docker (docker/), GPU (gpu/), script (scripts/) and fakes (fakes/); the quality tests are planned
  docs/                  This documentation
  setup.cmd start.cmd stop.cmd restart.cmd status.cmd logs.cmd   Entry points
  compose.yaml           Service definitions: the three core services, the optional speech service, the two runtimes and the two services of the download tool
  compose.test.yaml      The same services with the fake runtimes, for the e2e level
  .env.example           Configuration template
  README.md LICENSE NOTICE CHANGELOG.md CONTRIBUTING.md SECURITY.md
  THIRD_PARTY_NOTICES.md (planned, P09.2)
  .gitignore .dockerignore .gitattributes
```

[ADR 0022](decisions/0022-root-scripts-and-repository-layout.md) explains the layout, and [ADR 0029](decisions/0029-windows-operation-with-docker-volumes.md) the Windows entry points and volumes that replace parts of it.

## Extension points

| Future need | Seam | Change required |
| --- | --- | --- |
| Another text or image model | `TextRuntime`, `ImageRuntime`, model settings | New adapter or new model file, plus a user decision |
| Semantic or hybrid memory search | `MemoryRetriever` | New implementation, no caller changes |
| LoRA and reference images | `loras_json`, `reference_asset_ids_json`, workflow templates | New workflow template |
| PostgreSQL or a separate queue | Repositories and `PersistenceService` | New adapters and an ADR |
| More interface languages | Translation catalogs | New catalog |
