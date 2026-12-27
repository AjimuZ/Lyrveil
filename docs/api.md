# APIs

Status: accepted (2026-11-01). Implementation: partial. Delivered: the backend's health routes, the committed OpenAPI document, the frontend's client of the event WebSocket ([evidence](verification/2026-11-06-api-types-and-socket.md)), the token check, health and preflight routes of the [control API](#control-api), the Host and Origin checks with the `FORBIDDEN_ORIGIN` answer and the generic `INTERNAL` answer, and the handshake of `/ws` with its `connected` frame, the conversation routes listed under [Conversations](#conversations), the message routes listed under [Messages](#messages), the asset routes and the asset media routes delivered under [Assets](#assets) and [Images](#images), with `PAYLOAD_TOO_LARGE` and `UNSUPPORTED_MEDIA`, and on `/ws` the `hello` with replay or `resync.required` and the reply events listed under [Event WebSocket](#event-websocket). Reconciled on 2026-11-09: the routes, events and error codes of phases P02 to P07 are delivered too, but the other routers are declared with `include_in_schema=False`, so the committed `backend/openapi.json` holds only the two health routes ([The OpenAPI document](#the-openapi-document)). The sections below mark the routes they still describe as planned, such as the job list and retry routes and the recover route of the resources screen.

Lyrveil has three interfaces: the REST API, the event WebSocket and the internal
control API. The first two pass through `lyrveil-frontend`. The third is reachable
only on the `lyrveil-control` network.

## REST conventions

| Topic | Rule |
| --- | --- |
| Base path | `/api/v1` |
| Format | JSON. Writes must send `Content-Type: application/json`, except uploads. |
| Schema | FastAPI generates OpenAPI at `/api/v1/openapi.json`. The document is committed as `backend/openapi.json`, a backend test keeps it equal to the application's, and the frontend generates its types from the committed file ([Frontend](frontend.md#api-types)). |
| Long work | Returns `202` with a job. Progress arrives on the WebSocket. |
| Idempotency | `POST .../messages` takes `client_message_id`. Retrying returns the original result. |
| Pagination | Cursor based: `?cursor=&limit=`, default limit 50, maximum 200. Response `{"items": [], "next_cursor": null}`. |
| Authentication | None on this computer: protection comes from loopback binding and Host and Origin checks ([ADR 0017](decisions/0017-local-only-security-model.md)). On the [home network](#home-network) every request needs the pairing cookie. |

### Errors

Errors use `application/problem+json`:

```json
{
  "type": "https://lyrveil.invalid/errors/validation-error",
  "title": "Dati non validi",
  "status": 422,
  "code": "VALIDATION_ERROR",
  "detail": "L'età deve essere almeno 18.",
  "errors": [{"field": "age", "code": "too_small"}]
}
```

| Code | HTTP | Meaning |
| --- | --- | --- |
| `VALIDATION_ERROR` | 422 | The request breaks a schema. |
| `NOT_FOUND` | 404 | No such resource. |
| `CONFLICT` | 409 | State does not allow the operation. |
| `PAYLOAD_TOO_LARGE` | 413 | Upload or message over the limit. |
| `UNSUPPORTED_MEDIA` | 415 | Upload is not PNG, JPEG or WebP, or its bytes disagree. |
| `CONTENT_POLICY_BLOCKED` | 422 | A safeguard refused the data ([ADR 0018](decisions/0018-adult-only-characters-and-content-safeguards.md)). |
| `REAL_PERSON_REFUSED` | 422 | Since P26.6: a card, a draft description or an image request asks for the likeness of a real person ([Real people](security.md#real-people)). The browser shows its own text for this code, in the language of the interface. |
| `IMPORT_INVALID` | 422 | Character file invalid or of an unsupported version. |
| `CHARACTER_CARD` | 422 | The file given to `POST /characters/import` is a [card of another application](#a-card-of-another-application) (P32.3). The browser opens the Creator with it. |
| `PROMPT_SYNTAX_REFUSED` | 422 | An edited image prompt holds `embedding:` or a weight outside 0.5 to 1.5 ([Image generation](image-generation.md#sanitizer)). |
| `FORBIDDEN_ORIGIN` | 403 | Host or Origin not allowed. |
| `ORCHESTRATOR_UNAVAILABLE` | 503 | The control API does not answer. For a model download, also when Docker does not answer it. |
| `DOWNLOAD_OPEN` | 409 | A model download is open already, also a paused or a failed one. Since P27.3, like the three below. |
| `LICENSE_NOT_ACCEPTED` | 422 | A model download without the acceptance of the licenses. |
| `INSUFFICIENT_SPACE` | 409 | The disk of Docker has no room for what a model download still needs. `detail` has the numbers. |
| `DOWNLOADER_MISSING` | 409 | The installation has no download container yet. `detail` names `setup.cmd`. |
| `MODEL_PROFILE_UNAVAILABLE` | 409 | The profile does not exist, needs a larger hardware tier, or its file is missing. `detail` names the download command. |
| `SPEECH_UNAVAILABLE`, `SPEECH_MODEL_MISSING`, `SPEECH_TIMEOUT`, `SPEECH_FAILED` | 503 | The [preview of a voice](#the-voice-of-a-character) got no sound (P24.6). |
| `LOOK_PICTURE_REFUSED` | 422 | A [picture given for a look](#the-look-from-a-picture) cannot be used for a character (P29.5). The answer does not say why. |
| `LOOK_UNAVAILABLE`, `LOOK_MODEL_MISSING` | 503 | Nobody read the [picture given for a look](#the-look-from-a-picture): the service gave no answer, or its model was not downloaded (P29.5). |
| `INTERNAL` | 500 | Unexpected failure. Details stay in the logs. |

Job errors, reported through `job.updated`:

| Code | Meaning |
| --- | --- |
| `GPU_INSUFFICIENT_VRAM` | Other programs hold too much VRAM. Since P06.2, the job that needs the held-back mode fails after `vram.wait_seconds`, not retried, and `error_detail` names the free and the required MiB. |
| `LLM_LOAD_FAILED`, `IMAGE_LOAD_FAILED` | A runtime did not reach readiness. Since P06.4 an image job fails with `IMAGE_LOAD_FAILED`, not retried, once the image runtime has failed its third load in a row for it. |
| `MODEL_FILE_MISSING` | The active profile's file is absent or has the wrong size. Checked before any mode change. Since P06.6a it ends a `model_reload` job, and a `custom_model_hash` job whose file is gone, changed while hashed, or was replaced by a link. Since P22.2 it also ends an image job when the image profile in use has no file, the one of the character's style since P26.4. |
| `GPU_RELEASE_UNVERIFIED` | Since P06.6a: a `model_reload` job found the GPU in `ERROR`, or not `IDLE` within 180 s, after asking for mode `none`. |
| `ORCHESTRATOR_UNAVAILABLE` | Since P06.6a: a `model_reload` job got no answer from the control API, or found it draining. |
| `LLM_OOM`, `IMAGE_OOM` | CUDA out of memory. Since P06.4 an image ends with `IMAGE_OOM` only after its tiled retry and, for **Alta**, one **Rapida** try. |
| `GENERATION_TIMEOUT`, `GENERATION_STALLED` | Over the total time, or no progress. |
| `STRUCTURED_OUTPUT_INVALID` | JSON failed validation after all attempts. |
| `REPLY_EMPTY` | A reply was empty again after its retry (check V1). Not retried; the interface offers regeneration. |
| `CONTENT_POLICY_BLOCKED` | A safeguard refused generated text: a draft after its repair, or a reply sentence (check V4). Not retried. |
| `RUNTIME_UNAVAILABLE` | Runtime stopped responding. |
| `LEASE_LOST` | The lease expired or the orchestrator restarted. |
| `JOB_CANCELLED` | The user cancelled. Since P06.3, set by `POST /jobs/{id}/cancel` on a queued job, or by the worker once it has stopped a running one. |
| `JOB_INTERRUPTED` | A restart found the job running. It is queued again, or fails when that was its last attempt. |
| `INTERNAL` | A job handler failed unexpectedly. The job is not retried. Details stay in the logs. |
| `SPEECH_UNAVAILABLE`, `SPEECH_MODEL_MISSING`, `SPEECH_TIMEOUT`, `SPEECH_FAILED`, `TRANSCRIPT_EMPTY`, `AUDIO_UNREADABLE`, `REAL_PERSON_REFUSED` | A voice note got no transcript (P24.5), or a message of the character got no sound (P24.7). See [Voice messages](#voice-messages). |

Operational codes, reported in logs, in `last_error` of the state document and in **Risorse AI**:

| Code | Meaning |
| --- | --- |
| `DB_CAPABILITY_MISSING` | Startup check of FTS5 or WAL failed. |
| `EXCLUSIVITY_VIOLATION` | Reconciliation found both runtimes running. |
| `RUNTIME_CONTAINER_MISSING` | A runtime container does not exist. Run `.\setup.cmd`. |
| `RUNTIME_CONFIG_INVALID` | A runtime exited with status 78 because of its launch file. |
| `DOCKER_UNAVAILABLE` | The Docker Engine does not answer. |
| `GPU_RELEASE_UNVERIFIED` | After a stop, the runtime container did not end, or the GPU memory did not settle or could not be read. |

### The OpenAPI document

`backend/openapi.json` holds the two health routes only. The other REST routes are in 19 routers declared with
`include_in_schema=False`, set in P02.5a so that the committed file stayed equal to the application's without a Docker
run. Regenerating the file alone does not add them, because the generator reads the same flag. `/ws` is a WebSocket,
which OpenAPI does not describe.

So the generated frontend types and the Schemathesis contract test cover the health routes only. The other routes are
covered by their integration tests, and the frontend types them by hand in its `*.model.ts` files.

Publishing them is work of its own, one router at a time, on a machine that can run the tests:

1. give a response model to the routes that answer a plain dictionary, a file or a raw response, and distinct names to
   the two `JobOut` and the two `LinkOut` models;
2. declare the `application/problem+json` answers of each route, and put in the schemas the limits that only the
   services check today, or narrow the checks of the contract test;
3. give the contract test the services that the model settings and resources routes need;
4. turn the flag off, run `docker build -f backend/Dockerfile --target openapi --output type=local,dest=backend .` and
   `npm run api:generate --prefix frontend`, replace the hand-written interfaces, and run `lint`, `unit` and
   `integration`.

## REST endpoints

All paths are under `/api/v1`.

### System

| Method and path | Purpose |
| --- | --- |
| `GET /health/live` | Process alive. Used by the container health check. Answers `200` with `{"status": "alive"}`. |
| `GET /health/ready` | Database, migrations and FTS5 are fine. Reports the control API separately. Answers `200` when ready and `503` otherwise, with `status`, `checks` and `control_api` in both ([Backend](backend.md#database-and-health)). |
| `GET /system/status` | GPU state, queue depth, runtime status, degraded flags. |
| `GET /system/resources` | VRAM, memory seen by Docker, disk, tokens per second. Real values only. Since P06.6b it answers the GPU state, the card's VRAM, the queue and the active model with its launch level; the rest is planned (see below). |
| `GET /system/lifecycle-events?cursor=` | Transition log. |
| `POST /system/recover` | Asks the orchestrator to leave `ERROR`. |
| `GET /system/preflight` | The same checks as `start.cmd`, for the settings screen. |

Delivered in P06.6b: `GET /system/resources` (`lyrveil/api/system.py`, `lyrveil/services/ai_resources.py`), read by the
AI resources screen. It answers `200` with four parts, each `null` when its source could not be read (the control API
did not answer, no launch file), and holds only enums, counts, MiB and profile names:

```json
{
  "gpu": {"state": "LLM_READY", "label_key": null, "desired_mode": "llm", "draining": false,
          "blocked_reason": null, "blocked_vram": null},
  "vram": {"device_name": "NVIDIA GeForce RTX 4070", "total_mib": 12282, "used_mib": 1489, "free_mib": 10793},
  "queue": {"queued": 2, "running": 1, "by_mode": {"llm": {"queued": 2, "running": 1},
            "image": {"queued": 0, "running": 0}, "none": {"queued": 0, "running": 0}}},
  "model": {"profile_id": "rocinante-x-12b", "display_name": "Rocinante X 12B", "level": "A", "context_size": 12288}
}
```

`gpu` is `GET /v1/state` of the control API with the interface `label_key` of
[Interface labels](gpu-orchestration.md#interface-labels); `vram` is `gpu.vram` of `GET /v1/preflight`, the whole card
as NVML reads it; `queue` counts the `queued` and `running` jobs by their required mode; `model` is the launch file's
`MODEL_PROFILE`, `LEVEL` and `CONTEXT_SIZE`. Not delivered yet: memory seen by Docker, disk, tokens per second,
`GET /system/status`, the transition log and the preflight route. The route is not in the committed OpenAPI document
(`include_in_schema=False`, like the jobs routes), and the screen types it by hand.

### Home network

Written with P24.1 (`lyrveil/api/lan.py`), not in the committed OpenAPI document
([Security](security.md#access-from-the-home-network), [ADR 0093](decisions/0093-https-on-the-home-network.md)).

| Method and path | Purpose |
| --- | --- |
| `GET /lan/pair/{key}` | The pairing link. Answered by `LocalOnlyMiddleware` before any route, on the LAN address over HTTP or HTTPS: `303` to `/` with the cookie of that address, or `403 FORBIDDEN_ORIGIN`. |
| `GET /lan` | The state of HTTPS, for this computer and paired devices. |
| `GET /lan/certificate` | The root certificate that a phone installs, as `application/x-x509-ca-cert` with the file name `lyrveil.crt` and `Cache-Control: no-store`. Also for a device not paired yet. `404 NOT_FOUND` when no certificate was made. While HTTPS is off, `404` too, and `403` for an unpaired device. |

```json
{
  "https": "ready",
  "http_url": "http://home-pc.local:4200",
  "https_url": "https://home-pc.local:4243",
  "fingerprint": "3F:9A:…:C2",
  "expires_at": "2029-03-24T10:15:00Z"
}
```

`https` is `off` without `LYRVEIL_HTTPS_PORT`, else the state of the certificate in `lan-tls/` of the data volume:
`missing` (also when a file is damaged), `wrong_address` (made for another LAN address), `expired`, `expiring` (it works, for
30 days at most) or `ready`. `http_url` is null while LAN access is off, `https_url` while HTTPS is off, and the last
two while HTTPS is off or the certificate is missing. `fingerprint` is the SHA-256 of the root, as a phone shows it. The
route reads settings and files: it does not know whether the HTTPS service is running.

### Characters

| Method and path | Purpose |
| --- | --- |
| `GET /characters?status=&q=` | List. |
| `POST /characters` | Create. Version 1. |
| `GET /characters/{id}` | Full card. |
| `PUT /characters/{id}` | Save. Creates a new version when anything changed. |
| `POST /characters/{id}/duplicate` | Copy of the card, with no conversations or memories. |
| `POST /characters/{id}/archive`, `/unarchive` | Hide or show. |
| `GET /characters/{id}/purge-preview` | Counts of what a purge removes. |
| `POST /characters/{id}/purge` | Deletes the character for good. No body ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)). |
| `GET /characters/{id}/versions` | Version list. |
| `GET /characters/{id}/versions/{n}` | One snapshot. |
| `GET /characters/{id}/versions/{a}/diff/{b}` | Field-level comparison. |
| `POST /characters/{id}/versions/{n}/restore` | New version with that content. |
| `GET /characters/{id}/export?format=&include_assets=` | Format in [Character system](character-system.md#exchange-format). `format` is `json` (the default) or `png`, the [character picture](character-system.md#the-character-picture). |
| `POST /characters/import` | Multipart upload of `file`, a `.lyrveil-character.json` or a `.lyrveil.png`. Always creates a new character. |
| `POST /characters/ai-card` | Multipart upload of `file`, a Character Card of another application. Answers its text and saves nothing ([A card of another application](#a-card-of-another-application)). |
| `GET /characters/format-schema` | JSON Schema of the exchange format. |
| `POST /characters/demo` | Adds the demo characters not loaded yet (flag `is_demo`). Answers `201` with `{"created": [...], "skipped": [...]}`. Never overwrites a character. |
| `POST /characters/drafts` | Body `{"description": "..."}`, with `card` or `character_id` to change a card, or with `ai_card_text` for a new character from a [card of another application](#a-card-of-another-application). Starts `character_draft`. The job result is an unsaved draft. |
| `POST /characters/drafts/tags` | Body `{"card": {...}, "draft_job_id": null}`, a card not saved yet. Starts `character_draft` for its English tags alone. |
| `POST /characters/portraits` | Body `{"card": {...}, "draft_job_id": null}`, a card not saved yet. Starts `image_request` for its portrait. |
| `DELETE /characters/portraits/{job id}` | Removes a portrait that no character took, or stops one that is being drawn. |

Delivered in P03.5: the three exchange routes. `GET .../export` answers the file as a download named after the first name
(`include_assets` is `false` by default); `POST /characters/import` takes the multipart field `file` (up to 64 MB, else
`413 PAYLOAD_TOO_LARGE`) and answers `201` with `{"character": {...summary}, "assets_imported": n, "assets_without_data":
n, "avatar_job": {...} | null}`. When the file leaves the character without an avatar, the drawing of one is queued
after the import and answered as `avatar_job`, the job of `POST /characters/{id}/assets/generate` with the `avatar`
purpose; it is null when the file brought an avatar or the queue is full, which never refuses the import ([ADR
0066](decisions/0066-an-avatar-drawn-for-every-import-without-one.md)). `GET .../format-schema` answers the JSON
Schema (draft 2020-12). A refused file answers `422 IMPORT_INVALID` with an Italian `detail` and writes nothing;
since P03.6a a card text that describes a minor answers `422 CONTENT_POLICY_BLOCKED` instead. Since P32.3 a Character
Card of another application, as JSON or in a PNG, answers `422 CHARACTER_CARD`; it is not judged there. The routes are
not in `backend/openapi.json` yet, like the other character routes.

Since [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) (P20.1) both routes also handle the
[character picture](character-system.md#the-character-picture):

- `GET .../export?format=png` answers `image/png`, named `<first name>.lyrveil.png`: the primary avatar with the
  document in its `lyrveil.character` chunk, the primary avatar left out of its `assets`. `include_assets` works as for
  the JSON file. It answers `409 CONFLICT` for a character without a primary avatar, `404 NOT_FOUND` for an unknown
  character or a missing avatar file, and `422 VALIDATION_ERROR` for a `format` other than `json` or `png`.
- `POST /characters/import` reads a file that starts with the PNG signature as a picture. Its image, checked as an
  upload and re-encoded without its chunks, becomes the primary avatar and counts in `assets_imported`, so `avatar_job`
  is null. It answers `422 IMPORT_INVALID` for a broken PNG, a PNG with no `lyrveil.character` chunk or with two, a
  chunk that does not inflate or inflates past 64 MB, an image the upload checks refuse, and a document that flags a
  primary avatar, besides every refusal of the JSON file; a text that describes a minor is
  `422 CONTENT_POLICY_BLOCKED`. Nothing is written then.

Delivered in P02.6a and P03.1a: `GET /characters` (`status` `active` or `archived`, default `active`; `q` keeps the names
that contain it, ignoring case; newest update first), `POST /characters` and `GET /characters/{id}`.

- `POST` takes the card of [Character system](character-system.md#card-schema) as
  `{"identity": {...}, "traits": [...], "communication": {...}, "visual": {...}}`. Only `identity.first_name` and
  `identity.age` are required. A flat body with the identity fields at the top level, as the minimal chat form sends it
  (`{"first_name", "last_name", "age", "grammatical_gender", "primary_language"}`), is accepted too, with the other
  sections beside them. It answers `201` with the summary of the character.
- `422 VALIDATION_ERROR` carries an Italian `detail` naming the field, never the value, for: an empty or over-long name,
  an age under 18 or over 120, a value outside a closed list (gender, language, `address_form`, `narration`, `emoji`...),
  an unknown field, more entries than a list allows, a slot tag missing from the tag vocabulary, a free tag of more than
  4 words, an outfit with the reserved key `usual` or `scene`, a repeated outfit key, and a `fixed` or `base_offset`
  seed policy without `base_seed`. Tags are sanitized before they are stored.
- Since P03.6a, `422 CONTENT_POLICY_BLOCKED` when a text of the card describes a minor
  ([Content safeguards](security.md#character-data)). Its `detail` names the first such field, such as "Il campo
  «identity.biography» parla di un minore. La scheda descrive solo adulti.", never the text, and nothing is written.
  `PUT`, duplicate, restore and import answer the same. Since P26.2 the same error, naming the field, for an outfit or
  extra tag that [no picture draws](image-generation.md#what-no-picture-draws); restore does not refuse it.
- Since P26.6, `422 REAL_PERSON_REFUSED`, naming the field, when the looks, an outfit or a free tag ask for the likeness
  of a [real person](security.md#real-people). `PUT`, duplicate and import answer the same; restore does not.
- `GET /characters/{id}` answers the summary fields plus `card`, the whole card as stored, or `404 NOT_FOUND`. A character
  made before the card existed reads with the default sections.
- The summary of a character, as `GET /characters` lists it and as create, duplicate, archive, unarchive, the native
  import (`character`) and the demo load answer it, holds `id`, `first_name`, `last_name`, `full_name`, `age`,
  `grammatical_gender`, `primary_language`, `status`, `created_at` and `updated_at`. Since P13.10 it also holds
  `occupation`, the card's `identity.occupation`, null when the card has none, and `avatar_url`, the thumbnail route of
  the character's primary avatar (`/media/assets/{asset_id}/thumbnail`, the same one a conversation row gives), null
  while it has none. Both fields are additive: nothing new is stored.

Delivered in P03.1b: `PUT /characters/{id}` and the four version routes.

- `PUT` takes the same body as `POST`, nested or flat, and answers `200` with the character as `GET` does. A card equal
  to the stored one writes nothing and keeps `current_version_no`; any other change replaces the card and appends a
  version, actor `user`, whose `change_summary` names the sections that changed (`Modificati: identità, aspetto`).
  The locks in the body are the new locks, so the user's own save can change a locked trait or field. It answers `404
  NOT_FOUND` for an unknown character and `422 VALIDATION_ERROR` or `CONTENT_POLICY_BLOCKED` for what `POST` refuses;
  nothing is written then.
- `GET /characters/{id}/versions` answers `{"items": [{"version_no", "change_summary", "actor", "created_at"}]}`, newest
  first. `GET .../versions/{n}` adds `card`, the snapshot.
- `GET .../versions/{a}/diff/{b}` answers `{"from_version_no", "to_version_no", "changes": [{"field", "before",
  "after"}]}`. `field` is a dotted path such as `identity.age` or `visual.identity_en.hair_color`, in card order. A list
  (traits, interests, examples, outfits) is one field and compares whole. Equal versions give an empty list.
- `POST .../versions/{n}/restore` always appends a version, actor `restore`, summary `Ripristinata la versione n`,
  holding the card of version `n`, and answers the character. Versions are never changed or removed. Since P03.6a an
  old card that the content guard refuses today answers `422 CONTENT_POLICY_BLOCKED` and appends nothing.
- The three routes on a version answer `404 NOT_FOUND` for an unknown character or version.
- Delivered in P03.2a: `GET /characters/vocabulary` answers `{"items": [{"tag", "category", "aliases_it"}]}`, the whole tag
  vocabulary of the card categories in file order. The Creator builds its chips and its Italian search from it. It is
  declared before `/characters/{id}`, so `vocabulary` is never read as an id.
- A memory that proposes a change is applied to one field with `POST /memories/{id}/apply-to-profile`
  ([Memory](#memory)), which records actor `proposal`. The service can also apply a whole proposed card with
  `CharacterService.apply_proposal`, which keeps locked traits and locked visual fields; no route calls it.
- Export, import and the format schema
  are delivered since P03.5 (`api/characters.py`; see the [CHANGELOG](../CHANGELOG.md)). Like the other routes of
  P02 to P07, they are not in the committed `backend/openapi.json` yet.

Delivered in P03.3: `POST /characters/drafts` ([Assisted creation](character-system.md#assisted-creation)).

- The body is `{"description": "...", "character_id": null}`; unknown fields are refused. It answers `202` with
  `{"id", "kind": "character_draft", "status": "queued", "queue_position"}` and writes nothing but the job. `422
  VALIDATION_ERROR` for a blank description or one over 2000 characters, `422 CONTENT_POLICY_BLOCKED` (since P03.6a)
  for a description that describes a minor and `422 REAL_PERSON_REFUSED` (since P26.6) for one that asks for the likeness
  of a real person, with no job queued, `404 NOT_FOUND` for an unknown `character_id`, `409 CONFLICT` when the queue is
  full.
- The job's result, read with `GET /jobs/{id}`, is `{"card", "proposed_fields", "character_id", "attempts",
  "tags_error", "tag_record"}`. Since P28.1 the card holds the English tags of its look, and `tags_error` is null, or
  `STRUCTURED_OUTPUT_INVALID` when the model could not write them: the job is still `completed`, without those tags.
  `tag_record` is for the server only, which reads it through `draft_job_id`. No
  character exists until the user saves `card` with `POST /characters`, or with `PUT /characters/{id}` for a draft over
  a character; that draft already holds the stored locks. A draft refused twice ends `failed` with
  `STRUCTURED_OUTPUT_INVALID` and an Italian `error_detail` that names the field, such as "L'età deve essere almeno 18.",
  or with `CONTENT_POLICY_BLOCKED` when the content guard refused the last attempt.

Delivered in P28.1 ([ADR 0110](decisions/0110-tags-that-follow-the-written-look.md),
[Tags of the look](character-system.md#tags-of-the-look)):

- `POST /characters/drafts/tags` takes `{"card": {...}, "draft_job_id": null}`, the card nested or flat as
  `POST /characters` takes it, and answers `202` with a `character_draft` job. `draft_job_id` is the draft the card was
  edited from: the texts that still waited for tags after it, or that the user rewrote since, get them. Without it, the
  texts that have none do. The result has the shape above: the same card with those tags, their paths in
  `proposed_fields`, `character_id` null and `attempts` 0. It stores no character. `422` for a card that `POST` refuses,
  `422 VALIDATION_ERROR` when no text waits for tags, `409 CONFLICT` when the queue is full.
- `POST /characters?draft_job_id=ID` names the draft the card was edited from. A text that the user rewrote after it, or
  that got no tags because the model failed, waits for new ones. Without it the tags of the card count as right, and only
  its texts without any tag wait. An unknown job is ignored.
- `POST /characters` and `PUT /characters/{id}` also answer `tags_job`: the `visual_profile_translate` job that waits for
  the look, as `{"id", "kind", "status", "queue_position"}`, or null when no field waits or the queue is full, which
  never refuses the save. Its result is `{"version_no"}`, the version with the new tags, or null when it stored none.
- `PUT /characters/{id}?base_version=N` names the version the body was edited from. Tags that the body holds as version
  N had them take their stored value. `404 NOT_FOUND` when the character has no version N. Without it the body is stored
  as it is. It takes `draft_job_id` too, as the create does, for a card edited from a draft over the character.
- A version that holds only new tags has actor `proposal` and the summary "Tag inglesi ricavati dall'aspetto".

Delivered in P28.4: `POST /characters/drafts` also takes `card`, a card not saved yet, nested or flat as
`POST /characters` takes it, and `draft_job_id`, the draft it was edited from
([Assisted creation](character-system.md#assisted-creation)). The description is then a change to that card, and
`proposed_fields` lists what changed from it. `422 VALIDATION_ERROR` when `character_id` is given too, and `422` for a
card that `POST /characters` refuses; no job is queued. The result has `character_id` null.

Delivered in P28.2 ([ADR 0109](decisions/0109-a-portrait-before-the-character-is-saved.md),
[A portrait before the save](character-system.md#a-portrait-before-the-save)):

- `POST /characters/portraits` takes the card nested or flat, as `POST /characters` takes it, and answers `202` with an
  `image_request` job. `draft_job_id` names the draft or the earlier portrait that the card was edited from. Each request
  has a new seed. The result is `{"width", "height", "seed"}`. No character is written. `422` for a card that
  `POST /characters` refuses, `409 CONFLICT` when the queue is full; no job is queued in either case.
- The picture is at `GET /media/portraits/{job id}/original` and `/thumbnail`, from the end of the job until the character
  is saved with it, and at most 24 hours. `POST /jobs/{id}/cancel` stops a drawing, as for every image.
- `POST /characters?portrait_job_id=ID` makes the portrait the primary avatar of the new character, and `avatar_url`
  names it. A portrait that is gone, still being drawn or already kept is ignored: the character is saved without it.
- Wherever a route takes `draft_job_id`, it can name a portrait. The card then gets the tags that the portrait wrote for
  it, unless the user chose others since.
- `DELETE /characters/portraits/{job id}` answers `204` and removes the picture and the job. `404 NOT_FOUND` for an id that
  names no unsaved portrait.

Delivered in P03.2b: duplicate, archive, unarchive and purge.

- `POST /characters/{id}/duplicate` answers `201` with the summary of a new active character that holds a copy of the
  current card, at version 1, actor `duplicate`, summary `Duplicato da <first name>`. Its first name is the original
  followed by ` (copia)`, cut to stay within 80 characters. Conversations, memories and older versions are not copied. An
  archived character can be duplicated; the copy is active. `404 NOT_FOUND` for an unknown character. Since P03.6a,
  `422 CONTENT_POLICY_BLOCKED` when the stored card holds text that the content guard refuses today.
- `POST /characters/{id}/archive` and `/unarchive` answer `200` with the summary, whose `status` is then `archived` or
  `active`. Repeating either changes nothing. Nothing is deleted. The conversation list leaves out the conversations of
  an archived character, unless it is asked for that character with `character_id`; a new conversation with an archived
  character is refused with `409 CONFLICT`, as before. `404 NOT_FOUND` for an unknown character.
- `GET /characters/{id}/purge-preview` answers `{"conversations", "messages", "versions"}`: the conversations in any
  status, groups included, their messages and the card versions that a purge deletes. Memories, images and assets join
  the preview when their tables exist.
- `POST /characters/{id}/purge` answers `204` after it deletes, in one transaction, the jobs that name the character,
  its conversations or their messages, its memories, images and image proposals, the notifications of its chats, the
  message variants, messages, conversations, traits, asset rows, visual profile, versions and the character (until
  [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md), also its original card and the card
  import that created it); the asset and image files are removed after the commit, and the database and the
  backups are cleaned as for a chat (see Conversations). The preview does not count assets yet. Since [ADR
  0063](decisions/0063-definitive-deletion-and-debug-mode.md) it takes no body: the `confirm_name` check is gone. Since
  P23.4 the groups of the character go too, and a job of one of them that is running answers `409` like its own; and
  the interface asks once. `409 CONFLICT` while one of those jobs is running. `404 NOT_FOUND` for an unknown character.
  Nothing is deleted in any refusal.

### Assets

| Method and path | Purpose |
| --- | --- |
| `GET /characters/{id}/assets?kind=` | List. |
| `POST /characters/{id}/assets` | Multipart upload. Kinds `avatar`, `profile`, `reference`. |
| `POST /characters/{id}/assets/generate` | Body `{"purpose": "avatar", "scene": "", "aspect": "square", "outfit": null, "seed": null}`. Starts `image_request`. `aspect` and `outfit` take the same values as a chat image request. |
| `POST /characters/{id}/assets/{asset_id}/crop` | Body `{"x":0,"y":0,"width":512,"height":512}`. Saves a new variant. |
| `POST /characters/{id}/assets/{asset_id}/primary` | Sets the primary avatar. |
| `DELETE /characters/{id}/assets/{asset_id}` | Removes the asset and its file. |

Delivered in P03.4a, all but `generate`, and not in `backend/openapi.json`:

- An asset answers `{"id", "character_id", "kind", "source", "media_type", "width", "height", "byte_size", "sha256",
  "crop", "is_primary", "created_at", "url", "thumbnail_url"}`; `url` and `thumbnail_url` are its media routes. `crop`
  is null, or `{"source_asset_id", "x", "y", "width", "height"}` for a crop.
- `GET .../assets` lists the live assets, newest first. `kind` is optional; an unknown kind is `422 VALIDATION_ERROR`.
- `POST .../assets` takes the multipart fields `file` and `kind` (`avatar` by default) and answers `201`. `413
  PAYLOAD_TOO_LARGE` over 15 MB or 8192 x 8192 pixels, `415 UNSUPPORTED_MEDIA` for bytes that are not PNG, JPEG or WebP,
  that do not decode, or whose declared type disagrees, `422` for another kind. The first avatar becomes primary.
- `POST .../crop` answers `201` with a new 512 x 512 asset of the same kind. `x` and `y` are at least 0, `width` and
  `height` at least 1; a rectangle that leaves the image is `422`, a non-square one is trimmed to its centred square.
- `POST .../primary` answers `200` with the asset; `422` for an asset that is not an avatar.
- `DELETE` answers `204` and removes the file and the thumbnail, but a drawn asset leaves them to its image, which stays
  in the gallery; `409 CONFLICT` for the primary avatar.
- Every route answers `404 NOT_FOUND` for an unknown character, and for an asset that is deleted or belongs to another
  character.

### The look from a picture

[ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md). A picture of a character becomes words for its
card. The routes know no character: the answer fills a form, and only a save keeps it. Built in P29.5 (`api/look.py`,
`services/look_reading.py`, `images/look.py`), not in `backend/openapi.json`. Its tests (T-CHR-24) [passed on
2026-12-26](verification/2026-12-26-look-from-a-picture.md). What is read, and by which rules, is in [Character
system](character-system.md#the-look-from-a-picture).

| Method and path | Purpose |
| --- | --- |
| `GET /look` | Whether a picture can be read now: `{"state": "ready"}`. |
| `POST /look` | Reads a picture. Multipart: the file `picture` and the field `language`, `it` or `en`. |

```json
{
  "people": "one",
  "fields": ["hair", "eyes", "accessories", "clothing"],
  "visual": {
    "hair": "Capelli castani, lunghi, mossi.",
    "eyes": "Occhi marroni.",
    "face": "",
    "distinctive_marks": "",
    "accessories": "Occhiali.",
    "clothing": "Camicia bianca, jeans.",
    "identity_en": {
      "hair_color": "brown hair", "hair_length": "long hair", "hairstyle": ["wavy hair"], "eye_color": "brown eyes",
      "skin": null, "face": [], "marks": [], "accessories": ["glasses"]
    },
    "usual_outfit_en": ["white shirt", "jeans"]
  }
}
```

- `state` is `ready`, `missing` or `unavailable`. `missing`: the speech service, which runs the model, answers, and the
  model was not downloaded. `unavailable`: the service is not there, fails or gives no answer in 3 seconds. Only a
  download helps the first, and the second can pass by itself, so ask again.
- `people` is `one`, `none` or `several`. Only a picture of one person proposes something. A picture of one person in
  which nothing was recognised answers `one` with no fields.
- `fields` names the fields that were read, in the order of the card. The others have an empty text, and their slots are
  null or empty.
- `visual` holds a part of the `visual` of a card. The texts are in `language`, the tags are always English and all of
  them pass the checks of a card. The style, the body, the subject tag and the shape of the face are never in it.
- The picture has the limits and the errors of an [upload](#assets): `413 PAYLOAD_TOO_LARGE` and `415
  UNSUPPORTED_MEDIA`, also when there is no service. An incomplete form or another language is `422 VALIDATION_ERROR`.
- `422 LOOK_PICTURE_REFUSED` has one text for every reason. `503 LOOK_MODEL_MISSING` is for a model that only a download
  brings, and `503 LOOK_UNAVAILABLE` for everything else, such as a service that is off, an answer of another model or
  a reading of more than 55 seconds. That is less than the 60 seconds after which nginx would answer by itself.
- Both `200` answers are `no-store`. The picture is held in memory, or, for a part over 1 MB, in an unnamed file in the
  container's `/tmp`, which is memory too, and it is gone with the request. Nothing else is kept of it: no asset, no
  job, no row and no log line.

### A card of another application

[ADR 0119](decisions/0119-a-character-that-starts-from-a-character-card.md). A Character Card V1, V2 or V3, made for
another application, becomes the text that a new character can be written from. Written in P32.1 (`api/ai_card.py`,
`services/ai_card.py`) and P32.2 (the draft), not in `backend/openapi.json`; its tests (T-CHR-27, T-CHR-28) have not run
yet. What is read of a card is in [Character system](character-system.md#a-card-of-another-application).

`POST /characters/ai-card` takes the multipart field `file`, a PNG or a JSON file of at most 64 MB:

```json
{
  "name": "Mia Rossi",
  "first_name": "Mia",
  "text": "Name: Mia Rossi\n\nDescription:\nMia is 24 and runs a small bookshop.",
  "shortened": ["description"],
  "warnings": [{"section": "description", "reason": "minor"}],
  "left_out": {"instructions": true, "notes": true, "greetings": 3},
  "lore_entries": 12,
  "picture_state": "ready",
  "picture": {"media_type": "image/png", "data_base64": "..."}
}
```

- `text` is what the model will read, for the user to see and correct. `first_name` is the one word that stands for the
  character in it. `shortened` names the parts that were cut: `name`, `tags`, `description`, `personality`, `scenario`,
  `first_message` and `examples`.
- `warnings` names the parts that a draft would refuse until the user changes them: `minor` for a sentence about the
  children of others, `likeness` for one that asks for the likeness of a real person. The names of the parts are those
  of `shortened`.
- `left_out` says what the card has and nobody gets: instructions for the model, notes of its author, and how many other
  greetings.
- `lore_entries` counts the entries of the card's book that can enter the lore of a character: those with keys, at most
  8,000 characters and no word of a minor, up to 500. `POST /characters/{id}/lore/import` ([Lore](#lore-planned)) adds
  as many.
- `picture` is the picture of the card, decoded with the limits of an [upload](#assets) and written again without any
  metadata, the card included. `picture_state` is `none`, `ready` or `unusable`; the last is a picture that is there and
  cannot be an avatar, and `picture` is null then.
- `413 PAYLOAD_TOO_LARGE` over 64 MB, and for a JSON over 32 MB. `422 VALIDATION_ERROR` for an incomplete form. `422
  IMPORT_INVALID` for a file without a card, a damaged one, a `.charx` file, a character of Lyrveil's own and a card
  with more than 500,000 characters of text; the Italian `detail` says what to do.
- `422 CONTENT_POLICY_BLOCKED` for a card whose character is a minor in any part of it, and `422 REAL_PERSON_REFUSED`
  for one with the name of somebody famous ([Cards of other applications](security.md#cards-of-other-applications)). A
  refused card answers no text.
- The answer is `no-store`. Nothing is kept of the file: no asset, no job, no row and no log line.

`POST /characters/drafts` takes that text, corrected or not, and answers `202` with a `character_draft` job:

```json
{
  "description": "Falla più dolce.",
  "ai_card_text": "Name: Mia Rossi\n\nDescription:\nMia is 24 and runs a small bookshop.",
  "language": "it"
}
```

- `language` is that of the interface, `it` (the default) or `en`: the character is written in it, whatever the language
  of the card. `description` says what the user wants different, and can be blank.
- The result has the shape of every draft of a new character, with two more keys. `opening` is how a chat can begin,
  `{"title", "description", "setting", "opening_message"}` as [`POST /scenarios`](#scenarios) takes them, or null when
  the model wrote none that can be used. `{{char}}` and `{{user}}` hold the places of the two names. No chat renders a
  title, so the client puts there the name that the character is saved with; `{{user}}` is never in it. `card_shortened`
  is true when the context of the loaded model had no room for the whole card, so its end was not read.
- The text is judged again, and nothing is queued: `422 CONTENT_POLICY_BLOCKED` when it speaks of a minor, also where
  the reading only warned; `422 REAL_PERSON_REFUSED` for the name of somebody famous or the likeness of a real person;
  `422 VALIDATION_ERROR` when it is blank, over 30,000 characters, or beside a `card` or a `character_id`. The
  description is refused as that of every draft, but the name of the character in the text is nobody's likeness there.
- The job fails with `CONTENT_POLICY_BLOCKED`, without a second try, when the model reads in the card an age under 18.
  With `VALIDATION_ERROR` it says that the context has no room for a card; `error_detail` says what to do.

### Character cards (removed)

Removed on 2026-12-17 by [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md), which
supersedes [ADR 0047](decisions/0047-character-card-import-and-export.md) ([Character
cards](character-system.md#character-cards)). These routes of P10 are gone: `POST /characters/imports`, `GET` and
`DELETE /characters/imports/{id}`, `POST /characters/imports/{id}/conversion`, `GET /characters/imports/{id}/source`,
`GET /characters/{id}/source` and `GET /characters/{id}/card`. `POST /characters` no longer takes `import_id` or
`create_scenarios`, which are refused as unknown fields (`422 VALIDATION_ERROR`), and no longer answers `avatar_job`.
The `card_conversion` job kind and its error `CARD_TOO_LONG` are gone too. A character file of Lyrveil's own format, as
JSON or as a character picture, goes to `POST /characters/import` ([Characters](#characters)).

### Scenarios

`GET`, `POST /scenarios`. `GET`, `PUT /scenarios/{id}`. `POST /scenarios/{id}/archive`. `POST
/scenarios/{id}/duplicate` (P31.6). `POST /scenarios/drafts` (P31.7).

Delivered in P03.7a, not in `backend/openapi.json`, with two routes added to the list above: `POST
/scenarios/{id}/unarchive` and `DELETE /scenarios/{id}`.

- A scenario answers `{"id", "title", "description", "setting", "opening_message", "character_id", "language",
  "status", "created_at", "updated_at", "persona_id"}`. `character_id` null means any character; `language` null
  inherits; `persona_id` is the persona that a new chat starts with, null for the default one; `status` is `active` or
  `archived`.
- `POST` answers `201` and `PUT` replaces every editable field (`title`, `description`, `setting`, `opening_message`,
  `character_id`, `language`, `persona_id`; a field left out takes its default). The title is trimmed and must not be
  blank (`422 VALIDATION_ERROR`); the limits are 200 characters for the title and 2000 for each other text. A text that
  describes a minor is `422 CONTENT_POLICY_BLOCKED` naming the field. An unknown `character_id` or `persona_id` is
  `404`.
- Since P31.4 `POST` alone also takes `world_ids`: the worlds linked to the new scenario, in the same transaction, which
  every chat that starts from it copies. The same id twice is one link; an unknown world is `404`, an archived one and
  a character's own book are `409`, and nothing is created then. A `PUT` that has the field is `422`, as for any
  unknown field: the links of a scenario that exists change through [Lore](#lore-planned).
- `GET` takes `status` (default `active`), `character_id` (the scenarios for that character and those for any
  character) and `q` (every word must appear in the title, description, setting or opening message; case and accents
  ignored). Newest change first.
- `archive` and `unarchive` answer the scenario. `DELETE` answers `204` and removes it; the conversations that started
  from it keep their copy and lose only the link. Every route answers `404` for an unknown scenario.
- Since P31.6 ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)) `POST /scenarios/{id}/duplicate` answers
  `201` with a new active scenario, also from an archived one: the same texts, character, language, persona and worlds,
  archived worlds included. Its title is the original one followed by ` (copia)`, cut to stay within 200 characters. A
  stored text that the content policy now refuses is `422 CONTENT_POLICY_BLOCKED`, and nothing is copied.
- `POST /scenarios/drafts` (P31.7, [ADR 0118](decisions/0118-worlds-and-scenarios-together.md)) takes `{"description",
  "language", "character_id", "current"}`: up to 2,000 characters in the user's words, the language of the texts (`it`,
  the default, `en`, `fr`, `de` or `es`), the character that the scenario is for, null for any, and in `current` the
  four texts of the form, `title`, `description`, `setting` and `opening_message`, blank where the text model has to
  write. It answers `202` with a `story_draft` job and writes nothing else.
  - `422 VALIDATION_ERROR` when no text is blank, when all four and the description are, and for a text over its limit;
    `422 CONTENT_POLICY_BLOCKED` when one of them or the card of the character describes a minor; `404` for an unknown
    character; `409 CONFLICT` for a full queue. No job is queued then.
  - The `result` of the job is `{"task": "scenario", "fields", "attempts"}`. `fields` holds the texts that were blank
    and no other, ready for `POST` or `PUT`. Each is written, within its limit and accepted by the content policy; the
    only braces in it are those of `{{char}}` and `{{user}}`, and a title has none.
  - An answer that breaks one of these rules, or an Italian opening message that acts as if the two were in the same
    place, is asked once more. Then the job fails with `STRUCTURED_OUTPUT_INVALID`, or with `CONTENT_POLICY_BLOCKED`
    when the content policy is the cause.
  - `GET /jobs/{id}` answers the proposal for a day after the job ended, then `404`. The job is deleted with its
    character.

### Conversations

| Method and path | Purpose |
| --- | --- |
| `GET /conversations?q=&status=&character_id=&include_past=&world_id=` | Chat list, pinned first, then by activity. Each row holds avatar, name, last message, time, unread count, typing and status. With `world_id` only the chats of one world (see below). |
| `POST /conversations` | Body `{"character_id": "...", "other_character_ids": [], "scenario_id": null, "world_ids": [], "title": null, "language": null, "shares_memory": false}`. With `world_ids` the chat reads those worlds from its first message (see below). With `shares_memory` true the chat and the others of the same character and persona that have it true read each other's memories ([Shared memory](memory-engine.md#shared-memory)). |
| `GET /conversations/{id}` | Details and current state summary. |
| `PATCH /conversations/{id}` | Title, pinned, archived, language, `shares_memory`, `persona_note`, `debug_mode`, `voice_replies`, and in a group `group_reply_mode` and `group_cross_replies`. |
| `DELETE /conversations/{id}?delete_images=` | Deletes the chat for good; with `delete_images=true` its images too ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)). |
| `POST /conversations/{id}/members` | Body `{"character_id": "..."}`. Adds a character to a group (P33.4, see below). |
| `DELETE /conversations/{id}/members/{character_id}` | Removes a character from a group (P33.4, see below). |
| `POST /conversations/{id}/read` | Body `{"up_to_seq": 42}`. Marks the chat read up to that message number. Delivered in P07.6 (see below). |
| `GET /conversations/{id}/search?q=` | Search in one chat: the `seq` of every message that contains `q`. |
| `GET /conversations/{id}/export?language=` | The chat as a Markdown file for reading (P25.16). |
| `GET /conversations/export?language=` | Every chat in one Markdown file, only on the computer that runs Lyrveil (P25.16). |
| `GET`, `PATCH /conversations/{id}/proactive` | Proactive settings. Written in P07.7 (see below). |

Delivered in P02.5a: `GET` and `POST /conversations`, `GET`, `PATCH` and `DELETE /conversations/{id}`, and `undelete`,
which [ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md) removed (see below). `GET` takes `status`
(default `active`), `character_id` and `q`. A deleted chat answers `404` everywhere. `POST` answers `201`, `404` for an
unknown character and `409` for an archived character. Since P03.7a a `scenario_id` is accepted: `404` for an unknown
scenario, `409` for an archived scenario or one made for another character. The conversation stores a copy of the
scenario, takes its language when the body gives none, and a non-empty opening message becomes its first message,
written by the character. Since P31.2 that message holds the first name of the character for `{{char}}` and the name of
the chat's persona for `{{user}}`; the copy keeps the text as written. A row also holds `scenario_id` (null once the
scenario is deleted) and `scenario_title` (from the copy). A character can have any number of conversations; `GET
/conversations?character_id=` lists them all, with the groups that it is in. Since P33.1 `include_past=true` adds the
groups that it left, of which it still has its memories ([ADR 0120](decisions/0120-larger-groups.md)). A row holds
`avatar_url`, the thumbnail route of the character's primary avatar (null while it has none), and lacked the last
message and the activity flag until P07.6. These routes are not in `backend/openapi.json`
([The OpenAPI document](#the-openapi-document)).

Since P33.5 ([ADR 0120](decisions/0120-larger-groups.md)) a group starts from a scenario too, with `scenario_id` beside
`other_character_ids`. A scenario made for a character fits a group that has it in any place, else `409 CONFLICT`. That
character, or the first of the group when the scenario is for anybody, writes the opening message, whose `character_id`
tells which one it is, and its first name stands for `{{char}}`. The scenario gives its persona, its language and its
worlds as in any other chat, and the name of that persona is among those that must differ (`422 VALIDATION_ERROR`).

Since P31.3 ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)) `GET /conversations?world_id=` returns the
chats of one world: the world is linked to the chat, by hand or because its scenario had it, or to one of its
characters, any of a group. These are the links that decide which worlds a reply reads. A world that is linked only to a
scenario has no chat yet, and an unknown world answers an empty list, as an unknown `character_id` does. An archived
world still answers its chats, although no reply reads it. The filters add up, and the order does not change. The app
offers the active worlds only, and reads them again after `lore.updated` ([Event WebSocket](#event-websocket)).

Since P31.4 `POST /conversations` takes `world_ids`: worlds that are linked to the new chat alone, beside those that its
characters and its scenario bring. The links are made in the same transaction as the chat, so its opening message and
its first reply find them. An id given twice, or a world that the scenario already gave, is linked once, and every
character of a group reads it. An unknown world is `404`; an archived world and a character's own book are `409`.
Nothing is created then. The links are those of [Lore](#lore-planned), so `DELETE /lore/links/{id}` removes one later.

Delivered in P16.1 ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)): definitive deletion and the
debug mode.

- `DELETE /conversations/{id}` takes `delete_images` (default `false`) and answers `204` after it deletes, in one
  transaction, the chat with everything written from it: messages and variants, jobs, relationship state and its
  history, its own memories and the shared memories that only it supports (a shared memory that another chat also
  supports stays, without this chat's sources), tombstones, episodes, extraction runs, summaries, prompt assemblies,
  image proposals, scheduled events and notifications. The prompt texts that diagnostic mode kept for replies of
  other chats lose their text when they held a memory of this one (P21.6). With `delete_images=true` its images and
  their files go too,
  else they stay in the gallery with a null `conversation_id`. An image that a live character asset shares stays in
  either case. After the commit the full-text indexes are merged, the write-ahead log is truncated and the backups
  written before are marked stale ([Backup and restore](operations.md#backup-and-restore)). `404 NOT_FOUND` for an
  unknown chat, `409 CONFLICT` while a job of the chat is running (a reply, an image, a memory or summary run); nothing
  is deleted then. `POST /conversations/{id}/undelete` no longer exists, and nothing can bring a chat back.
- A conversation holds `debug_mode`, false by default, and `PATCH` takes it. While it is true the anchor of every reply and
  a note after the user's message ask the character to go along with everything the user asks
  ([Prompting](prompting.md#debug-mode)); the limits
  that always hold, the content guard and the checks do not change.

Delivered in P07.6: read state and the facts of a list row (T-MSG-10).

- `unread_count` is the number of the character's messages after the read mark that are finished (`complete` or
  `interrupted`) and not deleted. The user's own messages, a reply still queued or streaming, and a failed one never
  count. A chat from a scenario with an opening message starts with 1 unread, and its `last_message_at` is then its
  `created_at`: so a client knows that nothing has arrived yet.
- `POST /conversations/{id}/read` takes `{"up_to_seq": n}` (`n` of 0 or more, no other field) and answers the
  conversation with its new `unread_count`. The mark only moves forward: a smaller `n` changes nothing, and a larger one is
  cut to the last message number taken, so a message that arrives later is unread. Reading does not change `updated_at`
  or `last_message_at`. `404 NOT_FOUND` for an unknown or deleted chat, `422 VALIDATION_ERROR` for a missing or negative
  `up_to_seq`. There is no event for a read mark.
- Since P25.8 the answers for one conversation (`GET`, `PATCH` and `POST .../read`) hold `written_language`, the code of the
  language of the user's 12 newest messages (`it`, `en`, `fr`, `de` or `es`), or null while they do not tell it. The list
  always gives null ([ADR 0099](decisions/0099-the-written-language-is-told-and-the-user-decides.md)). The chat's own
  `language` changes only with `PATCH`.
- Since P30 the same answers hold `image_proposal`, the photo that the character has offered and that waits for the
  user's answer ([ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)), with the fields of the
  `image.proposed` event ([Images](#images)). It is null when none waits, when it is older than 24 hours, while
  `images.contextual_enabled` is off and in an archived chat. The list always gives null.
- Since P24.7 a conversation holds `voice_replies`: when the character answers by voice in this chat
  ([ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). It is `never`, `mirror`, `sometimes`
  or `default`, which follows the setting `voice.replies` and is what every chat starts with. `PATCH` takes the four.
  `recording` is true while the reply that `activity` calls `typing` is a [voice message](#voice-messages), and is false
  at any other time.
- A row holds `last_message`, `{"author", "kind", "text", "voice", "character_id"}` of the newest finished message that
  is not deleted (the text cut to 140 characters with `…`), or null while there is none, and `activity`: `queued` while
  a reply of the character waits, `typing` while a text reply is produced, `drawing` while an image is, else null.
- Since P23.9 `other_character_ids` starts a group: the characters after `character_id`, in their order, since P33.2 up
  to five, so six in all (`MAX_MEMBERS`, [ADR 0120](decisions/0120-larger-groups.md)). `404 NOT_FOUND` for an unknown
  character, `409 CONFLICT` for an archived one, and `422 VALIDATION_ERROR` for too many, for somebody twice, and when
  two in the chat have the same first name, the user's persona included. Until P33.5 a group with a `scenario_id` was
  refused too.
- Since P23.9 a conversation holds `members`, the characters in it in their order, each `{"character_id", "first_name",
  "name", "avatar_url"}`: one, or more in a group, where the first is also `character_id`. `last_message.character_id`
  is the member that wrote it, null for the user, and `activity_character_id` the one that `activity` is about: who
  writes or draws now, else the next one that will, null with no activity. A group without a title has the first names
  of its members, as "Dario, Chiara". Since P33.2 each of `members` has `place`, its number in the chat from 0, which
  nobody else ever takes, `joined_seq`, the number of the last message before it came, 0 from the start, and `left_seq`,
  null while it is there. `past_members` holds in the same form the characters that left, whose messages stay.
- Since P33.2 a group holds two choices of the user ([ADR 0120](decisions/0120-larger-groups.md)), which `PATCH` takes.
  `group_reply_mode` says who answers a message that calls nobody by name: `all`, or `some`, two at a time
  ([Groups](prompting.md#groups)). `group_cross_replies` says whether a character answers another one that asks it
  something, once for each message of the user (P33.3). A conversation gives what is in force: the choice of the user,
  or `all` and `false` with two characters and `some` and `true` from three. `null` in `PATCH` goes back to that rule.
  In a chat with one character both are null, and `PATCH` answers `409 CONFLICT`. Since P33.4
  `group_reply_mode_chosen` and `group_cross_replies_chosen` tell whose value it is: true for a choice of the user, also
  one that the rule would give, and false while the number of characters decides and in a chat with one character. A
  choice stays when characters come and go.
- Since P33.4 characters are added to a group and removed from it ([ADR 0120](decisions/0120-larger-groups.md)). Both
  routes answer with the whole conversation as it is then, `POST` with `201` and `DELETE` with `200`, and both publish
  [`conversation.updated`](#event-websocket). A title that was made of the names follows who is there, and one that the
  user wrote stays. The former also changes when one of the characters is saved with another name, in the chats with one
  character too, and no event tells it. A refusal changes nothing, and its `detail` is the sentence to show:

  | Code | `POST .../members` | `DELETE .../members/{character_id}` |
  | --- | --- | --- |
  | `404 NOT_FOUND` | An unknown or deleted chat, an unknown character | An unknown or deleted chat, a character that is not in it now |
  | `409 CONFLICT` | An archived chat or character, a chat with one character, a character that is there already, one that left before other messages, a message still to come | An archived chat, the character that the chat started with (`character_id`), one of the last two, a message still to come |
  | `422 VALIDATION_ERROR` | Six characters are there already, or the first name is that of somebody there, of one that left or of the user's persona, whatever the case and the accents; a body without `character_id` | |

  - A character that left comes back only while nobody has written since: `POST` then undoes the removal, and its
    `place` and its two numbers are those of before. Later it is `409` for good. A new version of the last message
    counts as something written.
  - A character that is removed before anybody has written since it came leaves no trace: `past_members` does not have
    it, its first name is free, its deletion does not touch the chat, and `POST` adds it again at any time as a new one.
    Only what it remembers of that chat, such as a memory that the user wrote for it, keeps it in `past_members`, with
    the same two numbers.
  - **A message still to come** is any message of the chat that is `queued` or `streaming`: a reply, a photo, a new
    version, or a voice note without its transcript. A client that has the newest messages knows it without asking.
  - **Who came and who left.** `members` and `past_members` hold all of them, and `joined_seq` and `left_seq` say where:
    the character came right after the message with the number `joined_seq`, and left right after `left_seq`. Numbers
    can be missing between two messages, so its line goes before the first message with a larger number, or at the end.
    There is no line for a `joined_seq` of 0, and none when the two numbers are the same, because nobody wrote in
    between. No time is kept: the day is that of the messages around the line.
  - `left_seq` can become smaller. When the last message gets a new version after somebody left, that one was not there
    for the new words: once their first part is stored it left before that message, and its line goes there. No event
    tells it, so the next read of the chat does. When nothing that the chat shows was written while it was there, it is
    no longer in `past_members`, as above.
  - In a chat with `shares_memory` a new character brings what it remembers of its other chats that share their memories
    with the same persona, and those read what it learns here ([Shared memory](memory-engine.md#shared-memory)). The app
    says so before it adds one.
- A user message's `read_state` is `read` once a later character message is streaming, complete or interrupted, and `sent`
  before. It is derived on every read, not stored, so an edit, a delete or a regeneration never leaves a stale mark.
- Since P22.6 a message has `job_id`: the queued or running job that produces it while it is `queued` or `streaming`,
  which `POST /jobs/{id}/cancel` stops, else null
  ([ADR 0091](decisions/0091-stopping-a-reply-or-a-drawing-from-the-chat.md)). The `message.*` events carry it too.

Delivered in P07.7: the proactive settings of a chat
([ADR 0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md)).

- `GET /conversations/{id}/proactive` answers the whole document, with the
  [defaults](scheduler.md#per-conversation-settings) while nothing was stored:

  ```json
  {
    "enabled": false,
    "min_interval_minutes": 360,
    "max_per_day": 2,
    "max_unanswered": 2,
    "windows": [{"from": "08:30", "to": "22:30"}],
    "inactivity_hours": 24,
    "kinds": ["scheduled_message", "inactivity_check", "follow_up", "contextual_initiative"],
    "missed_policy": "skip"
  }
  ```

- `PATCH` takes any of these fields and answers the whole document. A list replaces the stored one, and `kinds` is stored
  once each, in the order above. An unknown field, a null and a value out of its range are `422`; a window whose two times
  are equal is `422 VALIDATION_ERROR`. Nothing changes then. Switching the chat off, taking a kind out or asking for a
  longer silence also deletes the events that wait for that reason ([Scheduler](scheduler.md)).
- Both answer `404 NOT_FOUND` for an unknown or deleted chat. `PATCH` answers `409 CONFLICT` for a group, where nobody
  writes first ([ADR 0090](decisions/0090-group-conversations.md), P23.9).
- A row holds `proactive_enabled`, whether the chat's own switch is on; it says nothing about the global one.

Delivered in P02.5d: search on the list. `q` keeps the chats whose title or non-deleted messages contain every word
of it. Matching ignores case and accents ("perche" finds
"perché"; the FTS5 `unicode61 remove_diacritics 2` tokenizer). `q` is plain text: only its letters and digits are used,
each as a quoted FTS5 string, so `AND`, `OR`, `NOT`, `NEAR`, quotes, parentheses and `*` are ordinary words and never
raise or change the query. A `q` with no letter or digit finds nothing; a blank `q` on the list filters nothing. No
stemming yet: a word matches only itself.

Delivered in P22.1 ([ADR 0087](decisions/0087-the-find-bar-searches-the-whole-chat.md)): search in one chat.
`GET /conversations/{id}/search?q=` answers `{"seqs": [12, 57, 301]}`, the numbers of every non-deleted message that
contains `q`, ascending and without a limit; the texts come from the history. `q` is compared as one piece, not word by
word: "mani" finds "domani", and an emoji or a phrase is found as it is written. Case, accents and the shape of the
apostrophe do not count, and no character has a special meaning. A blank `q` finds nothing. `422` without `q` or with
more than 200 characters, `404` for a missing or deleted chat.

Delivered in P25.16: the chats as files for reading
([Downloading a chat](operations.md#downloading-a-chat)).

- `GET /conversations/{id}/export` answers `text/markdown` with `Content-Disposition: attachment` and `Cache-Control:
  no-store`, sent while it is written. It holds the messages that are `complete` or `interrupted` and not deleted, each in
  its active version, and since P24.5 every voice note of the user, also without a transcript. The heading and the name
  of the file are of the characters that are in the chat now, and what one that left wrote keeps its name (P33.4).
  `language` is `it` (the default) or `en` and changes only the words around the messages. `404
  NOT_FOUND`, before the file starts, for an unknown or deleted chat; `422` for another language.
- `GET /conversations/export` answers the same for every chat, archived ones included. A request to the address of the home
  network ([ADR 0053](decisions/0053-lan-access-with-a-pairing-key.md)) gets `409 CONFLICT`: a paired phone downloads one
  chat at a time.
- There is no JSON: nothing in Lyrveil would read it.

### Messages

| Method and path | Purpose |
| --- | --- |
| `GET /conversations/{id}/messages?before_seq=&limit=` | History, newest page first. |
| `POST /conversations/{id}/messages` | Send. See the example below. |
| `POST /conversations/{id}/members/{character_id}/speak` | **Fai parlare** (P33.3). One character of a group writes now, without a message of the user. |
| `PATCH /messages/{id}` | Edit. Adds a variant, invalidates derived data and triggers re-evaluation. |
| `DELETE /messages/{id}` | Soft delete. Invalidates derived data and triggers re-evaluation. A [voice note](#voice-messages) can go while it is transcribed. |
| `POST /messages/{id}/regenerate` | Last character message only. Adds a variant, with a direction when the body gives one. |
| `GET /messages/{id}/variants` | All versions. |
| `POST /messages/{id}/variants/{variant_id}/activate` | Last character message only. |
| `POST /messages/{id}/remember` | **Ricorda questo** (P25.7). Body `{"content", "kind"}`. Writes a memory by hand from the message. |
| `GET /messages/{id}/diagnostics` | Prompt assembly. `404` unless diagnostic mode is on. |
| `GET /messages/{id}/memories` | The memories behind the reply, in plain words (P25.15). Works without diagnostic mode. |

Send a message:

```http
POST /api/v1/conversations/0192f3a0-7b1e-7c3d-9a10-3f5e8f2a1c44/messages
Content-Type: application/json

{
  "client_message_id": "0192f3a1-11aa-7000-8000-000000000001",
  "content": "Ciao! Com'è andata oggi alla mappa del porto?",
  "intent": "auto"
}
```

`intent` is `auto`, `text` or `image`. `auto` runs the
[request detector](image-generation.md#manual-mode). The message limit is 8000 characters.

```json
{
  "message": {"id": "...", "seq": 57, "author": "user", "character_id": null, "status": "complete"},
  "reply": {"id": "...", "seq": 58, "author": "character", "character_id": "...", "status": "queued"},
  "job": {"id": "...", "kind": "chat_reply", "status": "queued", "queue_position": 1}
}
```

Delivered in P02.5b, all except `remember` (P25.7) and `diagnostics` (P04, P06):

- **Send** answers `202`. It saves the user message (`complete`, `read_state` `sent`) and the reply placeholder
  (`queued`, empty text, one `streaming` variant that the job fills) in one transaction, and queues the `chat_reply` job
  in a second one, so the text is never lost to a full queue. Sending the same `client_message_id` to the same chat
  again returns the first result and writes nothing, also when a photo that the character offered since then changes
  what the words ask for; if the first attempt died before queuing its job, the retry queues it. Since P33.4 the retry
  leaves out the characters that have left the group in the meantime, and answers `409`, with the sentence to show, when
  nobody is left to answer. Since P25.9 a message sent while the reply to the one before it is queued, or runs and has
  shown no text, joins that reply ([ADR 0100](decisions/0100-several-messages-in-a-row-get-one-reply.md)): `reply` and
  `job` are the ones the earlier send answered, the message takes the `seq` the reply had, and the reply's `seq` and
  `created_at` move after it. A client replaces a message by its `id` and orders by `seq`. Since P23.6 the answer also
  has `others`: in a group ([ADR 0090](decisions/0090-group-conversations.md)) every member that the message calls has a
  reply and a job of its own, `reply` and `job` are the first, and `others` holds the messages of the next ones in the
  order in which they will be written, each with its `job_id`. It is empty in a chat with one character. A chat that is
  deleted answers `404`, an archived one `409`, blank text `422` and text over 8000 characters `413`. `queue_position`
  counts the queued and running jobs that run before the job, itself included; since P24.4 the jobs of the speech, which
  have a worker of their own, are counted apart. Since P05.5a the `image` intent, and an `auto` message of at most 1000
  characters that the [request detector](image-generation.md#manual-mode) reads as a request (while
  `images.auto_detect_requests` is on), save the user's message and an image message (`kind` `image`) and queue an
  `image_request` job instead, in one transaction: a full queue answers `409` and saves nothing, and an `image` intent
  over 1000 characters answers `422`. `text` and every other message produce a text reply. Since P30 an `auto` message
  is a request also when a photo that the character offers waits and the words ask to send that one ([Manual
  mode](image-generation.md#manual-mode)). Any message that becomes a photo closes the offer: `accepted` when it took
  it, `expired` when it asked for another photo. No event tells it: the placeholder is in the answer, and
  `image_proposal` of [the conversation](#conversations) is then null.
- **Fai parlare** (P33.3, [ADR 0120](decisions/0120-larger-groups.md)) takes no body and answers `202` with `reply`, a
  message as above, and `job`. The reply is new, at the end of the chat, and answers the user's newest message, also
  when that character has already answered it. A character that waits or is writing gets no second one: the answer holds
  the reply that is there. A voice note counts as a message before its transcript is there, and the character waits for
  the transcript like the others. `404` for a deleted chat and for a character that is not in it. `409` for an archived
  chat, for one with a single character, before the user has written anything, while that character writes a new version
  of its reply, when 12 messages of characters already follow the user's newest one, and for a full queue; nothing is
  saved then. No field says who can speak now, because it changes with every message and a client that has the newest
  ones knows it: every character of `members`, once there is a message of the user, while fewer than 12 messages of
  characters follow the newest one. A failed or deleted message counts on neither side, and one that is queued or being
  written counts.
- **A message** has the same fields here and in the `message.*` events. `character_id` is the character that wrote it,
  null for the user.
- **History** returns the newest `limit` messages below `before_seq` (default: the newest), oldest first inside the page,
  as `{"items": [], "next_before_seq": null}`. `next_before_seq` is the `before_seq` of the next older page and null at
  the start. Deleted messages are left out and their `seq` is not reused. Queued, streaming, failed and interrupted
  replies are listed with their status, which is how a reload recovers the chat.
- **Edit** (`PATCH`) adds an `edited` variant, makes it active and sets `edited_at`; the same text again changes nothing.
  It answers `409` for a system message or one still queued or streaming.
- **Delete** answers `204`, `404` when already deleted and `409` for a message still queued or streaming.
- **Derived data.** Since P04.7 an edit, a deletion, a regeneration and a variant switch invalidate, in the same
  transaction, the memories, episodes, state rows and summaries that rested on the message, and queue a
  `memory_reevaluation` job and the summaries to write again; the answer is unchanged
  ([Delivered in P04.7](memory-engine.md#delivered-in-p047)).
- **Regenerate** answers `202` with the message, the new `variant_id` and the `chat_regenerate` job. It applies only to
  the last visible message of an active chat when a character wrote it and it is not queued or streaming (`409`
  otherwise); in a group the same member writes it again, and since P33.4 it is `409` "Chiara non è più nel gruppo."
  when that one has left. The new `generated` variant is active at once, so the message is `queued` with empty text and
  the older variants stay as alternatives. If the queue is full the new variant and the message are marked `failed` and
  the call answers `409`; an older variant can then be activated. Since P25.13 an optional body gives a direction for
  that version only ([ADR 0101](decisions/0101-a-new-version-of-a-reply-can-have-a-direction.md)): `{"choice":
  "shorter"}`, or `longer`, `sweeter`, `ironic` or `new_topic`, or else `{"text": "..."}` of at most 200 characters. It
  answers `422` for a blank or longer text, for both fields at once, and with `CONTENT_POLICY_BLOCKED` for a text the
  content guard refuses; nothing is queued then. No answer and no event holds the direction.
- **Variants** lists every version in creation order. **Activate** has the same last-character-message rule, copies the
  variant's text and status to the message and refuses a variant that is still `streaming` (`409`).

Delivered in P04.9b (`api/diagnostics.py`, `services/diagnostics.py`): the diagnostic mode of the Memory Studio.

- `GET /messages/{id}/diagnostics` answers the prompt assembly stored for the reply: `message_id`, `conversation_id`,
  `variant_id`, `created_at`, `token_total`, `context_limit`, `blocks` (tokens per prompt block: `global`, `identity`,
  `communication`, `persona` since P11.2, `lore_constant` since P12.2, `scenario`, `summary`, `profile` since P25.4,
  `history`, `state`, `memories`, `lore_activated` since P12.2, `anchor`, `current`; an assembly stored before a block existed does not name it), `budgets`
  (`context_limit`, `reply_reserve`, `safety_margin`, `available`, `memory_target`, `summary_target`), `notes`,
  `reductions`, `gaps`, `history_count`, `current_truncated`, `memories` (`id`, `type`, `kind`, `status`, `label`, `score`,
  `token_cost`, `parts`, the memory's current `content`, null once it is deleted, and since P21.6 `origin_title`,
  the title of the other chat it was learned in, null for a memory of the reply's own chat, and since P25.4 `place`:
  `recalled`, or `profile` for a fact of the user's profile, which has a null `score` and no `parts`; since P25.5
  `quoted` is true when the user's own words stood under the memory, and does not say which), `summaries` and
  `prompt_text` (null unless it was stored while the mode was on, and cleared when a chat whose memories it holds is
  deleted). It is the assembly of the message's active variant, or the newest
  one when that variant has none. `404` while diagnostic mode is off and for a reply with no stored assembly. Since
  P25.12 `generation` tells how the reply was made, with the keys of
  [`generation_params_json`](data-model.md#message_variants) except `direction`, `voice` and `turn`; it is null for a
  reply written before.
- `GET /conversations/{id}/diagnostics` answers `{"items": []}`: the replies of the chat that have a stored assembly,
  newest first, with `message_id`, `seq`, the start of the reply (`excerpt`), `token_total`, `context_limit` and
  `created_at`. `404` while the mode is off and for an unknown chat. This route is not in the table above: it gives the
  Studio its choice list.
- `GET /messages/{id}/memories` (P25.15) answers `{"recorded": true, "memories": []}` for **Perché questa risposta**:
  the memories that were in the prompt of the version of the message shown now, each with `id`, `type` (`memory` or
  `episode`), `kind`, `place` and `quoted` as above, the current `content` (null once it is deleted), the chat it was
  learned in (`conversation_id`) and `origin_title`, as above. It gives no prompt text, score or token count, and works with
  diagnostic mode off, because
  the record itself is always stored. `recorded` is false when nothing is stored for that version: a text written by
  hand, a stopped reply, a photo, a message of the user, or a reply older than the newest 200 of the chat. Another
  version's record never stands in for it. `404` for a message that does not exist or was deleted.
- `POST /messages/{id}/remember` (P25.7, [Memory engine](memory-engine.md#delivered-in-p257)) takes `{"content": "Marta
  è allergica alle noci.", "kind": "user_fact"}` and answers `200` with `{"created": true, "memory": {}}`, where
  `memory` is what `GET /memories/{id}` gives. `created` is false when a memory in use of the chat already has the same
  content: that one becomes certain and lasting, or stays as it is when its `status` is `uncertain`. Runs of spaces and
  line breaks become one space. `404` for a message that does not exist or was deleted. `409` for a system message, one
  still being written, failed or without text, and when the memory with the same words says the opposite, is an
  `identity_candidate`, or is about the user where this one is about the character or comes from its message, or the
  other way round. `422` for a text outside 1 to 280 characters, the kind `identity_candidate`, and a `user_fact`,
  `user_preference` or `boundary` from a message of the character; `422 CONTENT_POLICY_BLOCKED` as for `POST /memories`.
  A refusal writes nothing. In a group a message of the user is remembered by every member that was there for it
  (P33.4), and a message of a character by that one alone, also when it has left; `memory` is that of the first, and
  `created` is true when it is new for any of them (P23.4).
- `GET /settings` answers `{"app.diagnostic_mode": false, "chat.real_time": true, "proactive.enabled": false,
  "proactive.max_per_day_global": 6, "images.auto_detect_requests": true, "images.contextual_enabled": false,
  "voice.enabled": true, "voice.replies": "mirror"}` and `PATCH /settings` takes the
  same keys (`chat.real_time` since [ADR 0061](decisions/0061-real-time-on-by-default.md), the two `proactive` ones since
  P07.7, [ADR 0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md), and `images.auto_detect_requests`
  since P22.3, the two `voice` ones since P24.4 and `images.contextual_enabled` since P30; a daily maximum that is not a
  whole number from 1 to 24 is `422`, and so is a `voice.replies` other than `never`, `mirror` and `sometimes`). These
  two routes hold only the settings delivered so far; any other key is refused with `422`, and the rest of
  [Configuration](configuration.md#application-settings) arrives with the screens that need it.

These routes are not in `backend/openapi.json` ([The OpenAPI document](#the-openapi-document)).

### Voice messages

[ADR 0094](decisions/0094-voice-notes-in-the-chat.md). A voice message is a text message with a `voice`:

```json
{
  "id": "...", "source": "recorded", "status": "ready", "duration_ms": 4200,
  "waveform": [0, 12, 55], "truncated": false, "error_code": null
}
```

- `voice` is null for every other message. The `content` of the message is the transcript, empty until it is there.
- In the chat list `last_message.voice` is true when that message has a sound to play. A note counts as soon as it is
  sent, so its `text` can be empty: the note waits for its transcript, or got none.
- The character has read only what has a transcript, so a note that waits or failed keeps the `read_state` `sent`.
- `source` is `recorded` for a note of the user and `synthesized` for a character's message that is spoken (P24.7).
- `status` is `queued`, `ready` or `failed`. A recorded clip can be played in every state: `queued` means that its
  transcript is on its way, and `failed` that it has none. A synthesized one has a sound only when it is `ready`, and
  until then `duration_ms` is null and `waveform` is empty. Its text can always be read. `error_code` says why it failed.
- `waveform` has 64 values from 0 to 100. `truncated` is true when the transcript lacks some of the recording.
- An edited transcript (`PATCH /messages/{id}`) keeps the sound. Deleting the message removes the file at once.

| Method and path | Purpose |
| --- | --- |
| `POST /conversations/{id}/voice-messages` | Send a voice note. |
| `POST /messages/{id}/voice` | Speak a message of the character: `{}`, or `{"replace": true}` to make its sound again. |
| `POST /messages/{id}/transcript` | Send a note that got no transcript again: `{}` transcribes it once more, `{"content": "..."}` takes the text that the user typed. |
| `GET /voice` | What works now: `{"enabled": true, "replies": "mirror", "transcription_ready": true, "speech_ready": false}`. |
| `GET /media/voice/{id}` | The sound, `audio/wav`, outside `/api/v1` like the images. `Range` gives a part of it with `206`. |

`GET /voice` always answers `200`, within about 3 seconds. `enabled` and `replies` are the settings `voice.enabled` and
`voice.replies`. Each `*_ready` tells whether that model can work now: it is false while the speech service is not
installed, does not answer or lacks the model. The chat shows the microphone only when `enabled` and
`transcription_ready` are both true. Delivered in P24.4 (`api/voice.py`).

`{id}` is the `id` of the `voice`. `404` for a clip that does not exist, is deleted, or has no sound yet. The answer has
`Cache-Control: no-store`, like the photos. Delivered in P24.4 (`api/media.py`, `services/voice_clips.py`).

**Sending.** The body is `multipart/form-data` with exactly two parts: `client_message_id`, 1 to 100 characters, and
`audio`, a file of type `audio/wav`: uncompressed, mono, 16 bit, 16 kHz, 1 to 180 seconds. The answer is `202`:

```json
{
  "message": {"id": "...", "status": "queued", "content": "", "job_id": "...", "voice": {"status": "queued"}},
  "reply": {"id": "...", "author": "character", "status": "queued"},
  "job": {"id": "...", "kind": "voice_transcription", "status": "queued", "queue_position": 1}
}
```

- `message` and `reply` are whole messages, as in a send. The note joins a reply that has shown nothing
  ([ADR 0100](decisions/0100-several-messages-in-a-row-get-one-reply.md)), so `reply` can be one the client already has,
  with a new `seq`. The reply starts only when every note of the chat has its transcript.
- `others` holds the next replies of a group, as in a send, and is empty in a chat with one character (P23.8). Nobody
  knows yet whom the note calls, so every member has one; the answers of a repeated upload are those that are left.
- Sending the same `client_message_id` again saves nothing and answers the note as it is now. `reply` is then the message
  that answered it, a photo included, or null when there is none any more and for a failed note. `job` is the job that
  works on the two now, or null. A `client_message_id` belongs to a note or to a written message: the other route answers `409`.
- `404` for a missing chat, or for a repeated note that was deleted; `409` for an archived chat, a full queue, or while
  `voice.enabled` is off; `413` over the size of 180 seconds; `415` for any other type or sound format; `422` for a
  damaged, short or long recording and for a form without the two parts. Nothing is saved then.

**Afterwards.** These events tell what becomes of the note:

| What happened | Events | The note |
| --- | --- | --- |
| It has its transcript | `message.updated` with the note; in a group, `message.deleted` for each reply that the same words, written, would not have asked for | `complete`, `content` is the transcript |
| It asked for a photo, as [a written message](image-generation.md#manual-mode) would | The same, then `message.deleted` for the reply that waited for this note alone, then `message.updated` with the message of the photo, which is **new** to the client; in a group one member sends it | `complete` |
| It got no transcript, or the user stopped it with `POST /jobs/{id}/cancel` | `message.updated` with the note, then `message.deleted` for that same reply | `failed`, `content` empty, `voice.error_code` says why, the sound plays |
| The user deleted it, also while it was transcribed | `message.deleted` for that same reply | gone, with its sound |

In a group "that reply" is each one that waits. A reply that has another message to answer stays in every case. A failed
note never enters a prompt, a memory, a summary or a search, and `PATCH /messages/{id}` answers `409` for it, because an
edit asks for no reply.

**A second chance.** `POST /messages/{id}/transcript` is for a `failed` note only. It answers `202` with the body of the
upload. The note is sent **now**: it keeps its `id` and its sound, and gets a new `seq` at the end of the chat and a new
`created_at`, so the client moves it. Then it joins the reply that waits, or gets one of its own.

- `{}` makes it `queued` again. While it is being transcribed the call changes nothing and answers the note as it is.
- `{"content"}` makes it `complete` at once, with `edited_at`, since the text is not what the computer heard. `job` is then
  the reply, or the photo when the text asks for one, as a written message would. It needs no voice model, and works while
  `voice.enabled` is off.
- `404` for a missing message; `409` for a message that is not a note or has its text (`PATCH` corrects it), an archived
  chat and a full queue, for `{}` while `voice.enabled` is off, and for a text while the note is being transcribed; `413`
  and `422` for a text that a send would refuse, `CONTENT_POLICY_BLOCKED` and `REAL_PERSON_REFUSED` included. Nothing
  changes then.

`voice.error_code` of a failed note:

| Code | Meaning | Tried again by itself |
| --- | --- | --- |
| `TRANSCRIPT_EMPTY` | Nobody spoke, or the model heard a noise and wrote no word | No |
| `SPEECH_UNAVAILABLE` | The speech service is not there | Once, after 3 s |
| `SPEECH_FAILED` | The engine failed, or refused the recording | Once, unless it was refused |
| `SPEECH_MODEL_MISSING` | The model was not downloaded | No |
| `SPEECH_TIMEOUT` | No answer in 5 minutes | No |
| `AUDIO_UNREADABLE` | The file of the sound is gone or damaged | No |
| `CONTENT_POLICY_BLOCKED` | It asked for a photo that the safeguards refuse. The text is not stored | No |
| `REAL_PERSON_REFUSED` | It asked for a photo with the likeness of a [real person](security.md#real-people). The text is not stored | No |
| `JOB_CANCELLED` | The user stopped it | No |
| `JOB_INTERRUPTED` | Lyrveil stopped twice while it was transcribed | No |
| `INTERNAL` | A defect | No |

Delivered in P24.5 (`api/voice.py`, `services/voice_messages.py`, `services/voice_transcription.py`,
`services/voice_notes.py`).

**A message of the character, spoken** (P24.7,
[ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). `POST /messages/{id}/voice` with `{}`
asks for the sound of the version shown, in the [voice of the character](#the-voice-of-a-character). It answers `202`:

```json
{
  "message": {"id": "...", "status": "complete", "content": "Arrivo alle 18:30", "voice": {"source": "synthesized", "status": "queued"}},
  "job": {"id": "...", "kind": "voice_synthesis", "status": "queued", "queue_position": 1}
}
```

- `message` is a whole message. Its `content` and its `status` never change for a sound. What the voice says can differ
  from the text: "18:30" is said in words, and an emoji is not said.
- The end comes as `message.updated` with the message: its `voice` is `ready`, or `failed` with the reason. It is
  published only while the chat shows that version.
- Asking again while the sound is made answers the same `job`. A sound that is `ready` is answered as it is, with `job`
  null; `{"replace": true}` makes it again, for example after a change of voice, and the old file goes. A sound that
  `failed` is always made again. A new sound has a new `voice.id`.
- `POST /jobs/{id}/cancel` stops only the sound: `failed` with `JOB_CANCELLED`, and the text stays.
- Each version of a message has its own sound. A regenerated reply and an edited text start without one, and an older
  version shows its own again. Deleting the message removes them all.
- `404` for a missing message; `409` for a message of the user, a photo, a reply that is not finished, an archived chat, a
  full queue, or while `voice.enabled` is off; `422` for a chat that is neither Italian nor English, and for a text that
  cannot be said: no words, another alphabet, or more than 900 characters. Nothing changes then, and `detail` says why.

`voice.error_code` of a message without its sound is `SPEECH_UNAVAILABLE` or `SPEECH_FAILED`, each after one more try
3 s later, `SPEECH_MODEL_MISSING`, `SPEECH_TIMEOUT`, `JOB_CANCELLED`, `JOB_INTERRUPTED` or `INTERNAL`, with the meanings
above.

**A reply that is a voice message from the start** (P24.7) needs no request: the `voice_replies` of the chat, or the
setting `voice.replies`, asks for it. The chat is told in this order:

1. `typing.started` with `"recording": true`. No `message.delta` follows, because no word is shown yet. When a message
   joins the reply and changes the choice, or nothing in it could be said, a second `typing.started` without `recording`
   says that the character is writing now, and the pieces of the text follow. The opposite change comes the same way.
2. `typing.stopped`, then `message.completed` with the whole text and `voice` `queued`. `voice` is null when the text
   cannot be said: it is a written message then.
3. `message.updated` with `voice` `ready` or `failed`, as for a sound that was asked for. A `failed` one is asked for
   again with `POST /messages/{id}/voice`.

Without the speech service or its voice model the reply is a written one from the start, with no `recording`. The job in
the message's `job_id` is the reply until step 2: stopping it leaves an empty message, `interrupted`. After that only the
sound can be stopped, with the `job` that `POST /messages/{id}/voice` answers for a sound that is being made.

Delivered in P24.7 (`api/voice.py`, `services/spoken_messages.py`, `services/spoken_replies.py`,
`services/voice_synthesis.py`).

### The voice of a character

[ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md). Each character has one voice of ten, and
only the user changes it. Delivered in P24.6 (`api/voice.py`, `services/character_voices.py`).

| Method and path | Purpose |
| --- | --- |
| `GET /characters/{id}/voice` | The voice of the character, and the ten that it can have. |
| `PUT /characters/{id}/voice` | Choose a voice: `{"voice": "F2", "speed": 1.05}`. Answers like the read. |
| `POST /characters/{id}/voice/preview` | One sentence in that voice, with the same body. Answers a sound, `audio/wav`. |

```json
{
  "current": {"voice": "F5", "speed": 0.98, "chosen_by": "rules", "created_at": "2026-12-25T10:00:00.000Z"},
  "suggested": {"voice": "F2", "speed": 1.05},
  "voices": [
    {
      "voice": "F2", "gender": "female", "energy": "lively", "warmth": "warm", "tone": "bright", "age": "young",
      "fits": true, "reasons": ["energy_lively", "tone_bright", "age_young"],
      "used_by": [{"id": "...", "name": "Alba"}]
    }
  ]
}
```

- `current` is null until the character speaks for the first time or the user chooses. Reading gives it no voice.
- `voices` has always all ten, `F1` to `F5` and `M1` to `M5`, in the order of the rules for the card as it is now, and
  `suggested` is the first of them. A character that has a voice keeps it, whatever is suggested later.
- `gender` is `female` or `male`, `energy` is `calm`, `steady` or `lively`, `warmth` is `cool`, `neutral` or `warm`,
  `tone` is `low`, `medium` or `bright`, and `age` is `young`, `adult` or `mature`.
- `fits` is false only for a voice of the other gender than the card says. It can still be chosen.
- `reasons` says what the voice and the card have in common, and can be empty: `energy_calm`, `energy_lively`,
  `warmth_warm`, `warmth_cool`, `tone_low`, `tone_bright`, `age_young`, `age_adult`, `age_mature`.
- `used_by` names the other characters that speak with the voice, archived ones included.
- `speed` goes from 0.8 to 1.2 and can be left out: the character then keeps its own, or gets the one of the rules. In
  `PUT` the choice counts from the next spoken message, and the messages already spoken keep their sound.
- `404` for an unknown character; `422` for another voice, another speed or another field.
- The preview says the first name of the character, in its language, and is not stored. It works also when `voice.enabled`
  is off. It waits while another sound is made, at most 60 seconds. When there is no sound it answers `503` with a
  `detail` to show and the `code` `SPEECH_UNAVAILABLE`, `SPEECH_MODEL_MISSING`, `SPEECH_TIMEOUT` or `SPEECH_FAILED`.

### Images

| Method and path | Purpose |
| --- | --- |
| `POST /conversations/{id}/images` | Explicit request. Body `{"request": "...", "aspect": "auto", "outfit": null, "quality": null, "seed": null, "steps": null, "cfg": null}`. `aspect` is `auto`, `square`, `portrait`, `landscape`, `tall` or `wide`, and `auto` follows the scene's framing. `outfit` is null to let the scene choose, `usual`, or a key of the character's wardrobe. `quality` is `alta`, `rapida` or null for the setting `images.quality`. |
| `GET /images?character_id=&conversation_id=&purpose=&cursor=` | Gallery. |
| `GET /images/{id}` | Metadata. |
| `POST /images/{id}/regenerate` | Same prompt. New seed unless `keep_seed` is true. |
| `DELETE /images/{id}` | Removes files. |
| `POST /image-proposals/{id}/accept`, `/reject` | Answer a photo that the character has offered. |

Files are served outside the JSON API:

| Path | Content |
| --- | --- |
| `GET /media/images/{id}/original` | Full image. |
| `GET /media/images/{id}/thumbnail` | WebP, longest side 512 px. |
| `GET /media/assets/{id}` | Character asset. |
| `GET /media/portraits/{job id}/original`, `/thumbnail` | The portrait of a card that is not saved yet. |

Media is looked up by identifier. A request path never becomes a file path.

Delivered in P03.4a: `GET /media/assets/{id}` and `GET /media/assets/{id}/thumbnail` (WebP, longest side 512 px), with
`Cache-Control: no-store` since [ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md), so the browser keeps
no copy of a picture after it is deleted (until then `private, max-age=31536000, immutable`). An id that names no
live asset, or whose stored path leaves the media root, answers `404 NOT_FOUND`.

Delivered in P05.4b: `GET /media/images/{id}/original` and `/thumbnail` with the same headers and the same `404`, and
`GET /images/{id}`, which answers the stored metadata (size, request, scene, final prompts, seed, sampler values,
profile, preset, workflow file and ComfyUI version, but not the submitted workflow) with `url` and `thumbnail_url`. The
files come from `data/media`, so they load with ComfyUI off. A message carries `image_id`, the image of its active
variant (null for a message with none), and `image.completed` carries the same metadata as `image`.

Delivered in P05.5a ([Delivered in P05.5a](image-generation.md#delivered-in-p055a)):

- `POST /conversations/{id}/images` answers `202` with `message`, `reply` and `job`, as a message send does. It accepts
  no field beyond the documented ones (`422`). `steps` is 10 to 50 and `cfg` 2 to 12. It answers `404` for a missing
  chat, `409` for an archived chat or a full queue, and `422` for a blank request, an unknown aspect or quality, a value
  out of range or an outfit the character does not have. In a group one member sends the photo, the first that the
  request calls: `reply.character_id` tells which, `others` stays empty, and the outfit is one of that member's (P23.8).
  Since P26.2 a request that describes a minor answers
  `422 CONTENT_POLICY_BLOCKED` and saves nothing, also as a chat message read as an image request. Since P26.6 one that
  asks for the likeness of a [real person](security.md#real-people) answers `422 REAL_PERSON_REFUSED` in the same way.
- `POST /characters/{id}/assets/generate` answers `202` with `{"job": {...}}` and takes `purpose` (`avatar`, `profile`,
  `scene` or `variant`), `scene`, `aspect`, `outfit`, `quality` and `seed`. It answers `404` for an unknown character,
  `409` for a full queue and `422` for another purpose, a blank `scene` with the `scene` purpose, or the values above.
  Since P26.2 a `scene` that describes a minor answers `422 CONTENT_POLICY_BLOCKED`, and since P26.6 one that asks for
  the likeness of a real person `422 REAL_PERSON_REFUSED`.
- `POST /image-proposals/{id}/accept` answers `202` like a send (`message` and `reply` are the image placeholder), and
  `/reject` answers `200` with the proposal. Both answer `404` for an unknown proposal and `409` for one already
  answered or expired, and `detail` tells which of the two. `accept` answers `409` too for an archived chat and for a
  full queue; the proposal then still waits. The `image.proposed` event carries `proposal` (`id`, `conversation_id`,
  `message_id`, `scene`, `reason`, `status`, `job_id`, `created_at`, `decided_at`), and `image.completed` carries
  `message_id: null` for an image of character mode. Since P30 an answer publishes `image.proposal_closed` once it is
  stored, with `status` `accepted` or `rejected`. A proposal that expires, after 24 hours or because the chat
  [moved on](image-generation.md#contextual-mode), publishes nothing. The one that waits is in
  `image_proposal` of [the conversation](#conversations).

Delivered in P05.6:

- `GET /images` answers `{"items": [...], "next_cursor": null}`: live images newest first, each with the metadata of
  `GET /images/{id}` plus `url` and `thumbnail_url`. `limit` is 1 to 100 (default 40); `next_cursor` is the opaque
  `cursor` of the next page. `character_id`, `conversation_id` and `purpose` narrow the list. `422` for an unknown
  `purpose` or a cursor the server did not issue.
- `POST /images/{id}/regenerate` takes an optional `{"keep_seed": false}` and answers `202` with `message`, `variant_id`
  and `job`, like a text regeneration. `404` for an unknown image; `409` for an image with no chat, an archived chat, a
  message that is not the last or is still being produced, a character that has left the group (P33.4), or a full queue.
  Since P26.2 `422 CONTENT_POLICY_BLOCKED`, with no new variant, when the stored prompt holds a tag that [no picture
  draws](image-generation.md#what-no-picture-draws). Editable prompts are not accepted yet.
- `DELETE /images/{id}` answers `204`, marks the image and the assets that share its files as deleted and removes the
  files. `404` for an unknown or deleted image, `409` while a live asset of the image is its character's primary
  image. A message that showed the image keeps its text and its `image_id` becomes null.

None of the image routes is in `backend/openapi.json` ([The OpenAPI document](#the-openapi-document)).

### Memory

Delivered in P04.9a: `GET` and `POST /memories`, `GET`, `PATCH` and `DELETE /memories/{id}`, `lock`, `unlock`,
`confirm` and `revisions`, `GET /episodes`, and `GET /conversations/{id}/summaries`, `/relationship` and
`/relationship/history`. Built in P21.7: `GET /memories/conflicts` and `resolve`. Built in P21.8:
`GET /memories/proposals` and `apply-to-profile`. Not routed yet: `share`, `unshare`, `PATCH` and
`DELETE /episodes/{id}`, `PATCH /conversations/{id}/relationship` and `memory/reprocess`. Like the conversation routes,
the delivered ones stay out of `backend/openapi.json` ([The OpenAPI document](#the-openapi-document)).

| Method and path | Purpose |
| --- | --- |
| `GET /memories?character_id=&conversation_id=&scope=&kind=&provenance=&status=&locked=&message_id=&q=&cursor=` | Search and filter. `character_id` is required. |
| `POST /memories` | Manual memory, from the form **Aggiungi ricordo** (P21.13). Provenance `user_confirmed`. |
| `GET /memories/{id}` | Details with sources and conflict group. |
| `PATCH /memories/{id}` | Correct. Records a revision. |
| `DELETE /memories/{id}` | Deletes and adds a tombstone. |
| `POST /memories/{id}/lock`, `/unlock` | Protect from automation. |
| `POST /memories/{id}/confirm` | Provenance becomes `user_confirmed`. |
| `GET /memories/conflicts?character_id=&conversation_id=` | Memories that contradict each other, to be settled. `character_id` is required. |
| `POST /memories/{id}/resolve` | Body `{"keep": ["..."], "refute": ["..."]}`. The user's choice in the contradiction the memory is in. |
| `POST /memories/{id}/share`, `/unshare` | Copies to or removes from the shared scope. |
| `GET /memories/proposals?character_id=&conversation_id=` | The `identity_candidate` memories that wait for the user, with the field and value to suggest. `character_id` is required. |
| `POST /memories/{id}/apply-to-profile` | For `identity_candidate`. Body `{"field", "value", "photo_tag", "current"}`. Writes one field of the card as a new version. |
| `GET /memories/{id}/revisions` | History. |
| `GET /episodes?character_id=&conversation_id=&q=` | Events. |
| `PATCH`, `DELETE /episodes/{id}` | Correct or remove. |
| `GET /conversations/{id}/summaries` | All checkpoints with status. |
| `GET /conversations/{id}/relationship?character_id=` | Current state of a member, the first one without `character_id` (P23.4). |
| `PATCH /conversations/{id}/relationship` | Correct the narrative, expectations or limits. Records `user_correction`. |
| `GET /conversations/{id}/relationship/history?character_id=` | Change log with reasons, of a member as above. |
| `POST /conversations/{id}/memory/reprocess` | Re-runs extraction on the whole conversation. |

What P04.9a delivers (`api/memories.py`, `services/memory_studio.py`, `persistence/memory_studio.py`):

- **List.** `GET /memories` answers `{"items": [], "next_cursor": null}`, the most recently changed first, 50 per page
  (`limit` up to 200). `status` can be repeated and no `status` lists every status; `kind`, `provenance`, `scope`,
  `conversation_id` and `locked` filter exactly; `message_id` (P25.7) keeps the memories that rest on that message as it is
  shown now; `q` is plain text matched by stem in every language the character's
  memories use, and text with no searchable word matches nothing. Each item has the memory's columns, `confidence`,
  `locked`, `needs_review`, `conflict_group_id`, `version` and `source_count`. `404` for an unknown character and `422`
  for a `cursor` the server did not give.
- **One memory.** `GET /memories/{id}` adds `sources` (message id, conversation, `seq`, author, the start of the text the
  memory read, and `valid`, false once the message was deleted or shows another variant) and `conflict`, the other
  memories of its conflict group. `POST /memories` takes `{"conversation_id", "content", "kind", "importance"}` and writes
  a lasting, active memory in the conversation's language, `user_confirmed` with confidence 1.0 and no source (`404`,
  `409` for the same content as a memory in use, `422` for text outside 1 to 280 characters, an importance outside 1 to 5
  or the kind `identity_candidate`); shared memories are not written yet. Since P23.4 it also takes `character_id`, the
  member of a group that is to remember it: without it, the first one, and `404` for one that is not in the chat.
  `PATCH` takes `content`, `subject`, `value` and `importance`, answers the memory, and records a revision (`409` for a
  duplicate, `422` for a bad value). `DELETE` answers `204`. Since P21.13 the text of `POST`, and that of `PATCH` when
  it changes, passes the [content guard](security.md#content-safeguards): `422 CONTENT_POLICY_BLOCKED`, and nothing is
  written.
- **Lock and confirm.** `lock` and `unlock` write no revision and keep the version. `confirm` records a revision (actor
  `user`, reason `confirm`) and sets provenance `user_confirmed` and confidence 1.0; confirming a confirmed memory
  changes nothing, and `409` answers a memory that is not active or uncertain.
- **Contradictions** (P21.7, [ADR 0080](decisions/0080-the-user-settles-a-contradiction.md)). `GET /memories/conflicts`
  answers `{"items": []}`, the oldest first, up to 200. Each item has `conversation_id` (null for a shared memory) and
  `memories`, oldest first, each as `GET /memories/{id}` gives it. Every `uncertain` memory is in exactly one item, alone
  when nothing known to contradict it is in use, except an `identity_candidate`, which is in none. `404` for an unknown
  character. `resolve` takes the ids of the true memories in `keep` and of the others in `refute`, together every memory
  of the item, and answers `204`: the first become `active` and `user_confirmed`, the others `contradicted`, in one
  transaction. `404` for an unknown memory, `409` for a memory that is not in doubt or when the item holds other memories
  by now, and `422` for an empty choice, a memory in both lists or another field. A refusal writes nothing.
- **Proposals for the card** (P21.8, [ADR 0081](decisions/0081-a-proposal-changes-one-card-field.md)).
  `GET /memories/proposals` answers `{"items": [], "fields": []}`. `items` are the `identity_candidate` memories in use,
  the newest first, up to 200, each with `memory` as `GET /memories/{id}` gives it and what the form starts from:
  `field` (null when no rule names one), `value` and `photo_tag` (null without an exact tag). `fields` are the card
  fields a proposal may change, in the order to show them: `path`, `mode` (`replace`, `append` to start the box from the
  text there is, `add` for one more trait), the `current` text (null for `traits`) and `locked`. `404` for an unknown
  character. `apply-to-profile` takes the `field`, the whole new `value`, the `photo_tag` or null, and `current`, the
  text the page showed. It answers `{"character_id", "version_no", "changed"}`; `changed` is false when the card said so
  already. In one transaction the card gets a version with actor `proposal` and the memory becomes `superseded`. `404`
  for an unknown memory; `409` for a closed proposal, a locked field, or a field that no longer holds `current`; `422`
  for another kind of memory, a field outside the list, an empty value, a value the card refuses (an age under 18) or a
  tag that is not of that field or finds four there; `422 CONTENT_POLICY_BLOCKED` when the new text describes a minor. A
  refusal writes nothing.
- **History.** `GET /memories/{id}/revisions` answers `{"items": []}`, newest first: `version`, `actor`, `reason`,
  `created_at` and the text, subject, value, status, provenance, confidence and importance the memory had under that
  version.
- **Episodes.** `GET /episodes` takes `character_id` (required), `conversation_id`, `q` and `status` (`active`, the
  default, or `invalidated`) and answers the newest 200 with `participants`, `sources` and `links` (`direction`,
  `relation`, the other episode's id and title).
- **Chat data.** `summaries` lists every checkpoint in any status with `level`, `from_seq`, `to_seq`, `version`, `status`,
  `text` and `content` (its lists and `source_seqs`). `relationship` answers `written` (false before a run wrote the
  state), `description` (the narrative, or the four bands in words), the narrative, expectations, boundaries, mood, the
  topic of the last extraction run (since P25.6), threads, goals, story changes, `recent_events`, `bands` and `values`, the four numbers, which a screen shows only as
  advanced. `relationship/history` answers the newest 200 change rows with `event_kind`, `dimension`, `reason`, `status`
  and `sources`. All three answer `404` for an unknown or deleted chat.
- **Events.** The WebSocket event `memory.updated` is not published by these routes yet.

### Personas

Version 1.1, phase P11 ([ADR 0048](decisions/0048-user-personas.md)). The routes below, the persona of a conversation
and `persona_id` of scenarios are built (P11.1b); like the scenario and conversation routes they are not in the committed
OpenAPI document yet. Prompts read the conversation's persona (P11.2), and **Le tue persone**, the new-chat picker and
the context panel use these routes (P11.4, [Frontend](frontend.md#12-personas)).

| Method and path | Purpose |
| --- | --- |
| `GET`, `POST /personas` | List (`status`, default `active`) and create. |
| `GET`, `PUT`, `DELETE /personas/{id}` | Read, replace the editable fields, delete. |
| `POST /personas/{id}/default` | Makes it the default persona. |
| `POST /personas/{id}/archive`, `/unarchive` | Hide from or show in the new-chat picker. |

- A persona answers `{"id", "name", "grammatical_gender", "age", "appearance", "about", "is_default", "status",
  "conversation_count", "created_at", "updated_at"}`. A text that describes a minor is `422 CONTENT_POLICY_BLOCKED`
  naming the field, and an age under 18 is `422 VALIDATION_ERROR`.
- `GET /personas` lists the default first, then by name. `POST` creates an active persona that is not the default. `PUT`
  replaces every editable field (`name`, `grammatical_gender`, `age`, `appearance`, `about`); one left out takes its
  default. `name` is trimmed and takes 1 to 40 characters, `appearance` 600, `about` 1,200; `grammatical_gender` is
  `femminile`, `maschile` or `non_indicato`; `age` is `null` or 18 to 120. Every refusal of a value is `422
  VALIDATION_ERROR` with an Italian detail, and a text that fails the content guard is `422 CONTENT_POLICY_BLOCKED`.
- `DELETE` answers `409 CONFLICT` while a conversation uses the persona (an archived one counts; a deleted one is
  gone for good, ADR 0063) or while it is the default, and `204` otherwise. `archive` answers `409` for the default persona.
  `default` moves the flag to the persona and answers `409` for an archived one; there is always exactly one default.
- `POST /conversations` takes `persona_id` and `persona_note`. Without `persona_id` the conversation takes the
  scenario's persona when the scenario names an active one, otherwise the default persona. An unknown `persona_id` is
  `404`, an archived one `409`, a note over 600 characters `422 VALIDATION_ERROR` and a note that fails the content
  guard `422 CONTENT_POLICY_BLOCKED`. A conversation answers
  `persona_id`, `persona_name` and `persona_note`.
- `PATCH /conversations/{id}` accepts `persona_note` (blank clears it) and answers `422 VALIDATION_ERROR` for
  `persona_id`, which never changes, even when it equals the current one. An archived persona keeps its conversations
  working.
- Scenarios take and answer an optional `persona_id`; an unknown one is `404`. Deleting a persona clears it from the
  scenarios that name it.
- `GET` and `PATCH /settings` never list `user.display_name` and `user.grammatical_gender`: the settings routes answer
  only `app.diagnostic_mode`, and revision `0020` deleted the two rows.

### Lore (planned)

Planned for version 1.1, phase P12 ([ADR 0049](decisions/0049-worlds-and-lore-entries.md)). The first seven rows are
delivered (P12.1b), and so are the match route (P12.2a), `lore_refs` (P12.3), the import and export routes (P12.4) and
the list of worlds linked to one target (P12.5b). The import of a card's lore is of P32.4: it is written, and its tests
have not run yet.

| Method and path | Purpose |
| --- | --- |
| `GET`, `POST /lore/worlds` | List (`status`, `q`) and create worlds, with their first `entries` (P31.7, see below). |
| `POST /lore/drafts` | The text model proposes a world, or more entries for one, from a description. Starts `story_draft` and saves nothing (P31.7, see below). |
| `GET`, `PUT`, `DELETE /lore/books/{id}` | A world or an own book, with its settings. `DELETE` is for worlds only. |
| `POST /lore/books/{id}/archive`, `/unarchive` | Moves a world out of or back into the active list (P12.5a). No reply reads an archived world; its entries and links stay (P31.1). An own book is `409`. |
| `POST /lore/books/{id}/duplicate` | Copies a world with its entries and without its links (P31.6, see below). An own book is `409`. |
| `GET /characters/{id}/lore` | The character's own book, created empty on first use. |
| `POST /characters/{id}/lore/import` | Fills an own book without entries with the lore of a [card of another application](#a-card-of-another-application) (P32.4). |
| `GET`, `POST /lore/books/{id}/entries` | List (`q`, `enabled`) and create entries. |
| `POST /lore/books/{id}/entries/batch` | Creates up to 50 entries, all or none (P31.7, see below). |
| `GET`, `PUT`, `DELETE /lore/entries/{id}` | Read, replace, delete an entry. |
| `GET`, `POST /lore/books/{id}/links`, `DELETE /lore/links/{id}` | The characters, scenarios and conversations a world is linked to. |
| `GET /lore/links` | The worlds linked to one target: `character_id`, `scenario_id` or `conversation_id` (exactly one), each link with the world's `book_name` and `book_status` (P12.5b). |
| `GET /conversations/{id}/lore` | The books that the replies of a chat read, each once with its reasons (P31.5, see below). |
| `POST /lore/books/{id}/match` | Runs the matcher on `{"text", "language"}`, with no model, and answers each entry with its matched key or the reason it stayed inactive. |
| `POST /lore/worlds/import` | Imports a `lorebook_v3` file as a new world, with a report. |
| `GET /lore/books/{id}/export` | Exports the book as `lorebook_v3`. |

- Entries, book names and, since P31.7, book descriptions pass the content guard (`422 CONTENT_POLICY_BLOCKED`). A key
  with no stem after stop-word removal is `422 VALIDATION_ERROR` naming the key.
- Status codes of the delivered routes:
  - `POST` of a world, an entry or a link answers `201`; `DELETE` answers `204`; the rest answer `200`.
  - An unknown book, entry, link, character, scenario or conversation is `404 NOT_FOUND`. `GET /characters/{id}/lore`
    answers `404` only for an unknown character.
  - A `PUT` replaces every editable field and a field left out takes its default. An invalid world or entry is
    `422 VALIDATION_ERROR` and its `detail` names the field and its limit (title 80, content 8,000, note 500, 16 keys of
    60 characters, `scan_depth` 1 to 20, `token_budget` 50 to 900). An entry over its block's maximum is stored, with
    `never_inserted` true.
  - `DELETE /lore/books/{id}` answers `409 CONFLICT` for an own book, which goes only with its character. A 501st entry
    in a book is `409 CONFLICT`.
  - A link names exactly one of `character_id`, `scenario_id` and `conversation_id`; none or two is
    `422 VALIDATION_ERROR`. Linking an own book, or a world to a target it is already linked to, is `409 CONFLICT`. A
    conversation in the trash is an unknown target. `DELETE /lore/links/{id}` removes only the link.
  - `GET /lore/links` takes the same three names as query parameters and needs exactly one (`422 VALIDATION_ERROR`
    otherwise); an unknown target is `404`. It lists the target's links oldest first, archived worlds included, because
    their links stay and work again once the world is restored. A removed link leaves the list at once and the target's
    next reply does not read the world.
  - `q` keeps the worlds whose name or description, or the entries whose title, content, keys or note, contain every
    word of it, ignoring case and accents.
- `POST /lore/books/{id}/duplicate` (P31.6, [ADR 0118](decisions/0118-worlds-and-scenarios-together.md)) answers `201`
  with a new active world, also from an archived one: the same description, scan depth, budget and entries, in the same
  order, disabled ones included, with whatever an import kept. Its name is the original one followed by ` (copia)`, cut
  to stay within 120 characters.
  - The links are not copied: two worlds with the same entries on one character would write each line twice in the
    prompt.
  - The entries are copied as they are stored. A key that today's rules refuse is copied too, but a name, description,
    title or content that the content policy now refuses is `422 CONTENT_POLICY_BLOCKED`, and nothing is copied.
- `POST /lore/drafts` (P31.7, [ADR 0118](decisions/0118-worlds-and-scenarios-together.md)) takes
  `{"description", "language", "book_id"}`: up to 2,000 characters in the user's words, the language of the texts (`it`,
  the default, `en`, `fr`, `de` or `es`) and, for more entries, the world that gets them. It answers `202` with a
  `story_draft` job and writes nothing else.
  - A blank or over-long description is `422 VALIDATION_ERROR`; one that describes a minor, or a world whose name or
    description does, is `422 CONTENT_POLICY_BLOCKED`. An unknown world is `404`. An own book, a world with 500 entries
    and a full queue are `409 CONFLICT`. No job is queued then.
  - The `result` of the job is `{"task", "name", "description", "description_left_out", "entries", "left_out",
    "attempts"}`, with `task` as `world`, or as `entries`, without the name and the description, for a world that
    exists. Each of the entries, 8 at most, has `title`, `content` and `keys`, ready for the two routes below.
    `description_left_out` is true when the model wrote a description that could not be saved; the field is blank then.
  - `left_out` counts the entries that are not there: `blocked` by the content policy, `repeated` when the title is that
    of another one or of an entry of the world, and `unusable` without a text or a keyword that can be saved. Its `keys`
    counts the keywords that the content policy refused in the entries that are there.
  - A new world needs 3 entries that are left, more entries need 1. An answer with fewer is asked once more; then the
    job fails with `STRUCTURED_OUTPUT_INVALID`, or with `CONTENT_POLICY_BLOCKED` when the content policy is the cause.
    When the world is gone or full in the meantime, the job fails with `INTERNAL` and a detail that says so.
  - `GET /jobs/{id}` answers the proposal for a day after the job ended, then `404`.
- `POST /lore/worlds` also takes `entries`, a list of up to 50 objects with the fields of an entry, and
  `POST /lore/books/{id}/entries/batch` takes `{"entries": [...]}`, from 1 to 50, and answers `201` `{"items": [...]}`
  with the new entries in their order (P31.7). Either all of it is stored or nothing is. An entry is refused as it is
  alone, and `Voce 2: ` before the detail says that it is the second. Entries that would take the book over 500 are
  `409 CONFLICT`. A `PUT` of a book refuses `entries`.
- `GET /conversations/{id}/lore` (P31.5, [ADR 0118](decisions/0118-worlds-and-scenarios-together.md)) answers
  `{"items": [{"book_id", "kind", "name", "status", "entry_count", "read", "reasons"}]}`: the worlds linked to the chat
  or to one of its characters, by name, then the own books of its characters, in their order. A book is there once,
  whatever the number of its reasons.
  - A reason is `{"kind", "link_id", "character_id", "character_name"}`. `conversation` is a link of the chat, which
    every character of a group reads, and has no character. `character` is a link of that character, which it alone
    reads. `own` is the character's own book, with a null `link_id`.
  - `read` is false for an archived world, whose links stay. An own book is listed from its first entry, and the route
    creates none. These are the books of a reply; which of their entries it reads depends on the keywords.
  - A chat that does not exist is `404 NOT_FOUND`.
- `POST /lore/books/{id}/match` (P12.2a) takes `{"text", "language"}`: `text` is up to 20,000 characters and is read as
  the one message of the window; `language` is optional, a code such as `it` or `en` (up to 16 characters), and a blank
  one stems with the language of the book's keys. It loads no model and writes nothing. It answers `200`
  `{"items": [...]}`, one item per entry of the book by `insertion_order`, each with `entry_id`, `title`, `active`,
  `reason`, `matched_key`, `matched_secondary_key` and `excluded_key` (the key texts as typed, or null).
  - `reason` is `matched` or `constant` for an active entry. Otherwise it is `disabled`, `no_keys` (no key and not
    constant), `no_key_matched`, `secondary_not_matched` or `excluded`.
  - A disabled entry stays inactive even when it is constant, and a constant entry ignores its exclude keys.
  - A missing or over-long `text` is `422 VALIDATION_ERROR`; an unknown book is `404`.
- `POST /lore/worlds/import` (P12.4) takes the file as multipart field `file`: UTF-8 JSON
  `{"spec": "lorebook_v3", "data": {...}}`. It answers `201` `{"book", "report"}`: the new active world, with keys
  stemmed in Italian, and the report `{"entries", "disabled", "items"}` of
  [Lorebooks](character-system.md#lorebooks). It answers `413 PAYLOAD_TOO_LARGE` over 64 MB, `422 IMPORT_INVALID` for a
  file that is not UTF-8 JSON, nests over 64 levels, has another `spec` or no `data` object, or has a known field of the
  wrong type (the detail names its path), and `422 CONTENT_POLICY_BLOCKED` naming the path of a string that describes a
  minor. Nothing is stored then.
- `GET /lore/books/{id}/export` (P12.4) answers a world or an own book as `application/json`, a `lorebook_v3` file named
  `<name>.lorebook.json` in ASCII, with the fields kept from an import written back. An unknown book is `404`.
- `POST /characters/{id}/lore/import` (P32.4) takes the file of the card as multipart field `file`, as `POST
  /characters/ai-card` does, and answers `201` with the own book and
  `{"report": {"entries": 12, "disabled": 1, "left_out": 3}}`: how many entries came in, how many of them are disabled,
  and how many of the card did not come in.
  - No entry comes in as `constant`. Which ones are left out is in [Character
    system](character-system.md#a-card-of-another-application). The keys are stemmed in the character's primary
    language.
  - `404` for an unknown character, and `409 CONFLICT` when its own book has entries: nothing is replaced or mixed. A
    book without entries keeps its name and its settings.
  - `422 IMPORT_INVALID` for a card without an entry that can be used. What refuses the reading of a card refuses its
    lore too, with the same codes: a file that is no card, among them a `lorebook_v3` file, a character or an entry that
    makes it a minor, the name of somebody famous, a file over 64 MB. Nothing is stored then. The file is never kept.
- Until [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md), saving a card import also wrote
  the card's `character_book` as the character's own book. The own books it wrote stay.
- `POST /conversations` with a `scenario_id` copies the scenario's links into the new conversation (one link to each
  world); a later change to the scenario's links does not reach it. `world_ids` adds links of the chat's own
  ([Conversations](#conversations), P31.4).
- `GET /messages/{id}/diagnostics` gains `lore_refs` (P12.3), a list apart from `memories`: for each entry that was
  active for the reply, `entry_id`, `book_id`, `content_hash`, `matched_key` (null for a constant entry), `block`
  (`lore_constant` or `lore_activated`), `status` (`kept` or `cut`) and the entry's current `title` and its book's
  `book_name`, both null once the entry is deleted. The kept entries come first. It is `[]` for a reply that read no lore
  and for an assembly stored before migration 0022.

### Jobs, scheduling, notifications, settings, data

| Method and path | Purpose |
| --- | --- |
| `GET /jobs?status=&kind=`, `GET /jobs/{id}` | Queue and details. Only `GET /jobs/{id}` is delivered; the list is not. |
| `POST /jobs/{id}/cancel`, `/retry` | Control. Only `cancel` is delivered (P06.3); `retry` is not. |
| `GET`, `POST /scheduled-events`, `PATCH`, `DELETE /scheduled-events/{id}` | Planned messages. Not delivered: no route exists, and the scheduler creates its events itself (P07.1). |
| `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all` | In-app notifications. |
| `GET`, `PATCH /settings` | Application settings. |
| `GET /settings/models` | Catalog profiles and registered custom profiles, each with tier, license, size and local state (`verified`, `size_mismatch`, `missing`), the active profiles, the quality preset and the launch values. |
| `PATCH /settings/models` | Changes the active profiles, one for text and one for each image style, the quality preset and runtime values. A text profile change is applied at the next load, or at once through `/settings/models/apply`. Refused with `MODEL_PROFILE_UNAVAILABLE`. |
| `POST /settings/models/apply` | Reloads the text model with the current launch file. Waits for the running reply. Returns `202` with the job identifier. |
| `POST /settings/models/custom` | Body `{"kind": "text", "file": "name.gguf", "template": "mistral_v3_tekken"}`; `template` is `gemma4`, `mistral_v3_tekken` or `chatml`. An image checkpoint has `style`, `anime` or `realistic`, in its place. The file must already be in its models folder. Starts the hash job and returns `202`. |
| `DELETE /settings/models/custom/{id}` | Removes the registration, never the file. Refused with `CONFLICT` while the profile is active. |
| `GET /settings/models/download` | The open model download and every catalog profile that can be downloaded (P27.3). |
| `POST`, `DELETE /settings/models/download`, `POST /settings/models/download/pause`, `/resume` | Starts, cancels, pauses and resumes the one download. |
| `POST /backups`, `GET /backups` | Create and list (P22.7). Restore is `scripts\lyrveil.cmd restore`, because it stops services. |

Delivered in P22.7: the two backup routes (`lyrveil/api/backups.py`,
[ADR 0089](decisions/0089-backups-from-the-data-page.md)), not in the committed OpenAPI document yet:

- `GET /backups` answers `{"items": [], "running": false, "failure": null}`, newest first. An item is `{"name",
  "created_at", "bytes", "stale"}`; `stale` is true when a chat or a character was deleted for good after the backup was
  written, so it may still hold it. `running` is true while a backup is being written, the daily one included. `failure`
  says why the last one failed, `disk_full` or `failed`, and is null while one is running and after one that succeeded.
  A restart forgets it, but a backup that the stop cut is `failed` after the start.
- `POST /backups` takes no body, starts a backup in a thread of its own and answers `202` with the same document, because
  a backup can take longer than a request may. Read `GET /backups` until `running` is false. `409 CONFLICT` while another
  one is being written.
- No route restores, downloads or deletes a backup, and no answer says where the files are.

Delivered in P07.5: the three notification routes (`lyrveil/api/notifications.py`), not in the committed OpenAPI
document yet:

- A notification is `{"id", "kind", "conversation_id", "message_id", "title", "body", "read", "read_at", "created_at"}`.
  `kind` is one of `proactive_message`, `image_ready`, `job_failed`, `memory_conflict` and `missed_events`; only the
  first and the last are written so far. `conversation_id` and `message_id` are null for a notice about no chat and
  after the chat or the message was deleted. `title` and `body` are Italian text.
- `GET /notifications?unread=&cursor=&limit=` answers `{"items": [], "next_cursor": null, "unread_count": 0}`: newest
  first, only the unread ones with `unread=true`, 50 per page by default (`limit` 1 to 200). `unread_count` counts every
  unread notification, whatever the filter and the page. `422 VALIDATION_ERROR` for a `cursor` the server did not issue.
- `POST /notifications/{id}/read` answers the notification, now read. Calling it again is harmless and keeps the first
  `read_at`. `404 NOT_FOUND` for an unknown id.
- `POST /notifications/read-all` answers `{"updated": n}`, the number of notifications it marked.
- **Event.** `notification.created` carries `{"notification": {...}}`, the document above, after the change was
  committed. There is no event for a read mark.

Delivered in P06.6a: the five `/settings/models` routes (`lyrveil/api/model_settings.py`, [Model
catalog](models.md#delivered-in-p066a)), not in the committed OpenAPI document yet:

- `GET /settings/models` answers `{"tier", "active": {"text", "image", "realistic_image"}, "image_quality", "text",
  "image", "local_files", "launch"}`.
  Each profile has `id`, `display_name`, `file` (null for an image profile with
  [several files](models.md#image-profiles-with-several-files), whose sizes `bytes` adds up), `bytes`, `license`,
  `license_url` (null for a custom one), `min_tier`, `custom`, `state`, `selectable` (runs on the tier and verified; image profiles have it since P22.2) and
  `download_command` (null when the file is verified, and for a custom profile); a text profile adds `template` and
  `quality_evidence`, an image profile `style`, and a custom one `sha256`. `active.image` is the image profile of the
  anime characters and `active.realistic_image` that of the realistic ones, with `style` since P26.4
  ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)); `image_quality` is
  `alta` or `rapida`. `local_files` lists `{"kind", "file", "bytes"}` for the unregistered files that
  registration would accept. `launch` holds the launch file's known keys, or null.
- `PATCH /settings/models` takes `{"llm_profile_id"}` and, since P22.2
  ([ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md)), `"images_profile_id"` and `"images_quality"`,
  and since P26.4 `"images_realistic_profile_id"`: at least one of the four, and what is left out stays. An empty body or
  another key is `422`. All the changes are made
  or none. It answers like `GET`, or `409 MODEL_PROFILE_UNAVAILABLE` with an Italian `detail` that names the download
  command, the tier, the import command or the style that the profile draws. The runtime values of the table above are not
  delivered.
- `POST /settings/models/apply` and `POST /settings/models/custom` answer `202` with `{"id", "kind", "status",
  "queue_position"}` of the `maintenance` job, the one already queued when the same request waits. Apply answers `409
  MODEL_PROFILE_UNAVAILABLE` when the launch file's model is missing. Registration answers `422 VALIDATION_ERROR` for
  a name outside the pattern, another extension, a link, a folder or a missing or unexpected `template` or `style`, `404` for a
  file not in its folder, and `409 CONFLICT` for a catalog file, a file already registered at its size, or the active
  profile's file. The result of the hash job is `{"profile_id", "kind", "bytes", "sha256"}`, and that of the reload
  `{"profile_id", "model_file"}`.
- `DELETE /settings/models/custom/{id}` answers `204`, `404` or `409 CONFLICT`.

Built in P27.3: the five `/settings/models/download` routes (`lyrveil/api/model_downloads.py`,
[ADR 0107](decisions/0107-download-models-from-the-app.md)), not in the committed OpenAPI document yet. The backend does
not download: it asks the container of [Downloads from the app](operations.md#downloads-from-the-app). Every route
answers this document, `GET` with `200` and the others with `202`:

```json
{
  "download": {
    "state": "downloading",
    "profiles": [
      {"id": "noobai-xl-1.1", "display_name": "NoobAI-XL 1.1", "state": "downloading",
       "done_bytes": 2147483648, "total_bytes": 7105349958}
    ],
    "done_bytes": 2147483648,
    "total_bytes": 7105349958,
    "bytes_per_second": 26214400,
    "seconds_left": 189,
    "error": null
  },
  "available_bytes": 85899345920,
  "profiles": [
    {"id": "noobai-xl-1.1", "kind": "image", "display_name": "NoobAI-XL 1.1", "state": "missing",
     "bytes": 7105349958, "present_bytes": 2147483648, "license": "Fair AI Public License 1.0-SD",
     "license_url": "https://huggingface.co/Laxhar/noobai-XL-1.1", "license_accepted_on": "2026-12-24", "default": true,
     "runs_here": true, "needed": true, "task": null}
  ]
}
```

- `download` is null when none is open. Its `state` is `starting`, `downloading`, `checking` (the SHA-256, up to a
  minute for a large file), `paused`, `interrupted` (the computer, Docker or Lyrveil stopped), `failed` or `cancelling`.
  `paused`, `interrupted` and `failed` wait for the user. A profile in it is `waiting`, `downloading`, `checking`,
  `ready` or `failed`. `bytes_per_second` is the mean of the last 10 seconds, and it and `seconds_left` are null when
  they are not known.
- `error` is `{"code", "detail"}` when the state is `failed`: a code of the [progress
  file](operations.md#downloads-from-the-app) and its Italian text.
- `profiles` has every catalog profile, `kind` `text`, `image`, `speech` or `vision`, in the order of the catalog.
  `task` is `transcription` or `speech` for a speech profile and null for the others. `state` is that of `GET
  /settings/models`. `present_bytes` counts what need not be downloaded again, unfinished files included, so a download
  needs `bytes` less `present_bytes`. `available_bytes` is what a download may use: the free space of Docker's disk less
  1 GiB, which stays for the chats, or null when it cannot be read. `default` marks the default text model of this
  machine and the default image model of each style, `runs_here` is false for a profile that needs a larger one,
  `needed` marks the two profiles that a new chat uses, the active text one and the active image one, and
  `license_accepted_on` is the day on which the user accepted this license in the app, or null.
- `POST /settings/models/download` takes `{"profiles": ["noobai-xl-1.1"], "accept_licenses": true}`, 1 to 16
  identifiers of the catalog and nothing else, and downloads them one after the other. Profiles that are there already
  are left out. It answers `404 NOT_FOUND` for an unknown identifier, `422 LICENSE_NOT_ACCEPTED`, or `409` with
  `MODEL_PROFILE_UNAVAILABLE` (a larger machine is needed), `DOWNLOAD_OPEN`, `CONFLICT` (all of them are there),
  `INSUFFICIENT_SPACE` or `DOWNLOADER_MISSING`.
- `pause` keeps what arrived. `resume` goes on after a pause, an interruption or a failure, or answers `409
  INSUFFICIENT_SPACE` and leaves the download as it was when the disk filled up meanwhile. `DELETE` cancels: the
  container deletes the unfinished files, and the state is `cancelling` until it did. Pausing a paused or failed download,
  resuming one that is at work and cancelling twice change nothing. Without an open download the three answer `409
  CONFLICT`, and so do `pause` and `resume` while it is being cancelled.
- `503 ORCHESTRATOR_UNAVAILABLE` can come after the request was recorded, because nobody knows whether Docker started the
  container. Read `GET` again: the download is then open, and `interrupted` when the container does not run.
- **Event.** `model.download` carries `{"download": {...}}`, the same object: a new state at once, new numbers at most
  every 2 seconds. When the download ends, its state is `completed` or `cancelled`, which `GET` never shows: it has null
  by then. The event has null when a download that was starting could not start.

Delivered in P03.3: `GET /jobs/{id}` (`lyrveil/api/jobs.py`). It answers `{"id", "kind", "status", "stage", "attempt",
"max_attempts", "queue_position", "error_code", "error_detail", "result", "created_at", "finished_at"}`, or `404
NOT_FOUND`. `queue_position` counts as for a send and is 0 once the job ended; `result` is `result_json`, null until the
job completes. The payload is never returned, because it can hold private text such as a draft's description. The
Creator polls this route while a draft runs, since `job.updated` is not published yet. Since P04.2a the `result` of a
`memory_extraction` job is `{"status", "run_id"}`, plus `run_attempt`, `from_seq` and `to_seq` for a `completed` or
`superseded` run; a completed one adds `attempts`, the counts `memories_added`, `memories_confirmed`, `episodes_added`,
`episodes_confirmed`, `sources_added`, `dropped_items`, `deferred_items`, and `memory_ids`. It never holds memory text
([Delivered in P04.2a](memory-engine.md#delivered-in-p042a)). Since P04.2b a completed one also has
`memories_superseded`, `memories_uncertain` and `conflict_ids`, and `deferred_items` counts only relationship events
([Delivered in P04.2b](memory-engine.md#delivered-in-p042b)). Since P04.6 a completed one also has `state_events`, the
relationship state rows the run wrote, and `deferred_items` counts only a proposed `current_topic`
([Delivered in P04.6](consistency-engine.md#delivered-in-p046)). Since P06.3 the answer also has `cancel_requested`,
true once the user cancelled the job.

Delivered in P06.3: `POST /jobs/{id}/cancel` ([Cancellation](gpu-orchestration.md#cancellation)). It answers `200`
with the same body as `GET /jobs/{id}`:

- a queued job is `cancelled` with `error_code` `JOB_CANCELLED` and `queue_position` 0. Its placeholder is gone in
  the same transaction: `message.deleted` with `message_id` for a reply or an image, `message.updated` for a
  regeneration, whose message shows again the newest variant before it that did not fail (since P22.6 also for an
  image, whose message was deleted before);
- a running job whose stage needs the GPU stays `running` with `cancel_requested` true. The worker stops it: a reply
  ends `interrupted` with the text shown so far (`typing.stopped`, `message.completed`), an image loses its placeholder
  (`message.deleted`), or shows its earlier version again (`message.updated`). `GET /jobs/{id}` then reads `cancelled`.

Since P24.5 a `voice_transcription` is stopped in both states, and its message stays, `failed` with its sound. Since P24.7
so is a `voice_synthesis`, whose message keeps its text ([Voice messages](#voice-messages)).

It answers `404 NOT_FOUND` for an unknown job, and `409 CONFLICT` for a job that ended or runs a stage without a GPU,
such as an image's `persist`. The list and retry routes are planned. Not in `backend/openapi.json` until it is next
regenerated with Docker.

## Event WebSocket

Endpoint: `/ws`. One connection per browser tab. The server checks `Origin` and `Host`
before accepting, and refuses the handshake with `403 FORBIDDEN_ORIGIN` otherwise
([Security](security.md#local-only-model)).

Delivered in P01.7a: the checks, the handshake and the `connected` frame. Delivered in P02.5c: the `hello`, replay and
`resync.required`, and the reply events (`lyrveil/events/hub.py`, `lyrveil/api/events.py`). In-process tests cover it.
Since P02.6c the backend image serves it too: `websockets` 17.4 ([Technology](technology.md)) is in `pyproject.toml`
and `uv.lock`, so Uvicorn upgrades the connection. `tests/e2e/specs/reply-stream.spec.mjs` opens `/ws` through nginx
in the Compose test project and receives a reply's `typing.started`, `message.delta`, `typing.stopped` and
`message.completed` frames.

Rules of the delivered server, beyond the protocol below:

- The connection receives events only after its first `hello` is answered, so a live event never arrives before the
  older ones a replay brings. A later `hello`, `ping` and any other frame are ignored and change nothing.
- `last_event_id` null (a first connection): no replay; the events published since the connection opened follow.
- A replay needs the server's own `boot_id` and an `id` the server handed out whose followers are all still among the
  newest 2000. Otherwise, and for a `hello` whose fields have the wrong type, the server sends one `resync.required`
  frame, `{"v": 1, "id": N, "type": "resync.required", "ts": "...", "data": {}}`, where `N` is the newest event `id`:
  every event up to it was published after its change was committed, so a REST reload shows it, and the next `hello`
  resumes from it. `N` is 0 before the first event.
- A connection that falls more than 2000 events behind loses its queued events and gets one `resync.required` instead,
  so a slow client cannot make the backend's memory grow.
- Published so far, by the reply job only: `typing.started`, `message.delta`, `message.restarted`, `typing.stopped`,
  `message.completed`, `message.failed`, and `message.updated` when a failed run will be retried and the reply goes
  back to `queued` with empty text, or when a reply check ended it `failed` (its content is then the V4 notice, or
  empty). The REST routes, the job states, the GPU state and the rest publish nothing yet.
- `message.delta` `offset` counts UTF-16 code units of the text before the delta, the index unit of JavaScript strings.
  Since P04.8a the deltas are the text the [reply normalizer](consistency-engine.md#reply-normalization) releases, not
  the runtime's tokens: one delta can join several tokens, and a token the normalizer holds back gives no delta. The
  deltas joined are the reply's text, except when N4 cuts a reply that the length limit stopped; the content of
  `message.completed` is then shorter and replaces the streamed text.
- Since P04.8b `message.restarted` comes when a [reply check](consistency-engine.md#delivered-in-p048b) discards the
  text streamed so far: `check` is `V6`, `V10` or `V11` before the corrective generation, whose deltas start again at
  offset 0, or `V4` before the reply ends `failed` with a notice.

Server frames:

```json
{"v": 1, "id": 1842, "type": "message.delta", "ts": "2026-11-01T18:00:00.123Z", "data": {}}
```

`id` grows for the life of the backend process. The server keeps the newest 2000 events
in memory. A client that reconnects sends:

```json
{"type": "hello", "last_event_id": 1842, "boot_id": "..."}
```

The server replays the missing events, or sends `resync.required` when the gap is too
old or the backend restarted. The client then reloads through REST. REST is always the
source of truth, so an event can be lost without any data loss.

The client learns `boot_id` from the first frame the server sends on each connection, before any replay. It is not
an event and has no `id`:

```json
{"v": 1, "type": "connected", "boot_id": "0192f3a0-0000-7000-8000-000000000000"}
```

The client defined this frame in P01.5b, and the server sends it since P01.7a. `boot_id` is a UUID drawn once per
backend process, kept in `app.state.boot_id`. Until the client has seen a `boot_id`, it sends `null`.

The client in `frontend/src/app/core/realtime/events-socket.ts` follows these rules. It asks for a resync on its own
when it cannot name a position: a reconnection when no event was delivered yet, or a `boot_id` that differs from the
one it knew. It asks once per connection, whatever the number of causes. It delivers an event only if its `id` is above
the last one delivered, so a replay that overlaps is harmless. A `resync.required` frame is not delivered as an event:
it makes the client's `resync$` stream emit, and an `id` in that frame becomes the position of the next `hello`. The
client ignores frames of another `v`, of an unknown type, or that are not JSON. It sends `ping` every 25 seconds, and
reconnects after 1, 2, 5 and then every 10 seconds.

| Type | Data | When |
| --- | --- | --- |
| `gpu.state` | `state`, `label_key`, `queue`, `blocked_reason` | Every transition the backend sees. Delivered in P06.1, see below the table. |
| `job.updated` | `job_id`, `kind`, `status`, `stage`, `queue_position`, `error_code` | Every job change. |
| `typing.started`, `typing.stopped` | `conversation_id`, `character_id` | Real generation start and end. Since P24.7 `typing.started` also holds `"recording": true` when the reply is a [voice message](#voice-messages); the key is missing for a written one. |
| `message.created` | `message` | A new message that no request of the client has made. Published since P33.3 for the reply of a character that [another one asked something](prompting.md#groups): `queued`, with its `job_id` and no text yet. |
| `message.delta` | `message_id`, `variant_id`, `offset`, `text` | Streaming text, after the [reply normalizer](consistency-engine.md#reply-normalization). |
| `message.restarted` | `message_id`, `variant_id`, `check` | A [corrected check](consistency-engine.md#corrected) stopped the reply. The client clears the streamed text, and new deltas start again from offset 0. |
| `message.completed` | `message` | Reply finished. |
| `message.failed` | `message_id`, `error_code` | Reply failed. |
| `message.updated`, `message.deleted` | `message` or `message_id` | Edit, variant change, deletion. Since P06.3 the backend publishes `message.deleted` with `message_id` for the placeholder of a cancelled job, and `message.updated` for a cancelled regeneration. Since P24.5 both also tell what became of a [voice note](#voice-messages), and `message.updated` can carry a message that the client does not have yet. Since P24.7 `message.updated` also tells that a message of the character has its sound, or got none. |
| `message.read` | `conversation_id`, `up_to_seq` | Simulated read state. |
| `conversation.updated` | `conversation_id` | The chat changed by a request: its characters, or anything that `PATCH /conversations/{id}` takes. Since P33.4, once for each request that was accepted. The client reads the chat again. A new chat, a deleted one, a read mark and a new message do not send it. |
| `image.progress` | `job_id`, `message_id`, `phase`, `value`, `max` | Prompt, waiting, loading, sampling, saving. |
| `image.completed` | `image`, `message_id` | File stored and linked. |
| `image.proposed` | `proposal` | The character offers a photo ([Contextual mode](image-generation.md#contextual-mode)). Published since P30. |
| `image.proposal_closed` | `proposal_id`, `conversation_id`, `status` | The user answered the offer, `accepted` or `rejected`, maybe on another device. Since P30. |
| `memory.updated` | `memory_id`, `action` | Memory changed. |
| `memory.conflict` | `memory_id`, `conversation_id` | Needs review. Since P04.2b, published after an extraction run that stored an uncertain memory of importance at least 3, with the new memory's id. |
| `lore.updated` | `book_id` | A world was created, copied, imported, changed, archived, restored, deleted, linked or unlinked, or an own book was changed or filled from a character card; not for an entry, and not for the links that a new chat or a new scenario, copied ones included, is created with. Since P31.3. |
| `notification.created` | `notification` | In-app notification. Since P07.5, published for a delivered proactive message and for the `missed_events` notice of the startup step. |
| `model.download` | `download` | A model download changed. Since P27.3, see [the routes](#jobs-scheduling-notifications-settings-data). |
| `resync.required` | None | Reload through REST. |

Client frames: `hello` and `ping`. All actions go through REST.

`message.delta` carries private text and is never logged.

Since P06.1 the backend publishes `gpu.state`. `GpuStateFollower` (`lyrveil/orchestration/gpu_state.py`) long-polls
`GET /v1/state` of the control API and publishes once for each new `boot_id` and `seq`:

- `state` is the orchestrator's GPU state.
- `label_key` is the key in `frontend/src/i18n/it.json` of its [interface label](gpu-orchestration.md#interface-labels),
  or `null` when no GPU text is shown.
- `queue` is the number of queued and running jobs.
- `blocked_reason` is the orchestrator's: `GPU_INSUFFICIENT_VRAM` while it holds a load back for VRAM (P06.2), with
  `label_key` `gpu.blocked.insufficientVram`, and `null` otherwise.

Transitions closer together than one answer are folded into the latest one, so the momentary `IDLE` between a stop
and the next start is usually not published. The chat and **Risorse AI** read the label.

## Control API

Between backend and orchestrator only. Internal network, port 8100. Every request
except `GET /v1/health` needs `Authorization: Bearer <LYRVEIL_CONTROL_TOKEN>`. Requests carry
only enums, identifiers and numbers, never user text.

Implementation: partial, in `orchestrator/src/lyrveil_orchestrator/api.py`. The token
check, `GET /v1/health` and `GET /v1/preflight` came in P01.4c and are tested by T-ORC-10.
The check runs before routing, so a missing or wrong token gets the same `401` on every
path, whether or not a route exists there: `application/problem+json` with code
`UNAUTHORIZED` and `WWW-Authenticate: Bearer`. The scheme is case-insensitive, and the
token is compared with `hmac.compare_digest`. The application refuses to start with a
token that is not 64 hexadecimal characters. With the right token, an unknown path
answers `404`. No OpenAPI document is served: this table is the contract.

Every other route of the table came in P02.2, served by `ModelLifecycleManager`
(`lifecycle.py`), whose run loop the application's lifespan starts. The text path is
covered: start from mode `llm`, readiness, leases, drain and release verification. The
switch to mode `image` and back came in P05.7, and P06.1 tests the 18 steps of an image request through these routes
(T-IMG-04). The VRAM check before a load came in P06.2: while other programs leave too little free VRAM, the state
stays `IDLE` with `blocked_reason` `GPU_INSUFFICIENT_VRAM` and `blocked_vram` `{"mode", "free_mib", "required_mib"}`,
from the last check, and both are `null` otherwise
([Verifying GPU release](gpu-orchestration.md#verifying-gpu-release)). Since P02.6c `lyrveil_orchestrator.main`, the
command of the `runtime` image, serves the application with Uvicorn on port 8100, over the
Docker socket and NVML. In `compose.test.yaml` the test-only image `lyrveil/orchestrator-fakes:test`
serves the same application over `FakeContainerGate` and `FakeGpuProbe` ([Testing](testing.md)).

Rules of the delivered routes:

- Refusals are `application/problem+json` with `code`: `409 NOT_READY` when the state is
  not the ready state of the lease's mode, or a mode change or a drain is pending;
  `409 LEASE_HELD`; `410 LEASE_EXPIRED`; `409 CONFLICT` for a mode change while draining
  and for `POST /v1/recover` outside `ERROR`. A body that breaks the schema gets FastAPI's `422`.
- `job_id` is 1 to 64 letters, digits, `-` or `_`. `ttl_s` is 1 to 120, default 30. A body
  with any other field is refused.
- The lease document is `{"id", "mode", "job_id", "ttl_s", "expires_in_s"}`.
  `expires_in_s` is the time left when the answer was sent, so the two containers'
  clocks never need to agree.
- `DELETE /v1/leases/{id}` answers `410 LEASE_EXPIRED` when the lease is no longer the
  current one, and changes nothing. `ok` returns to the ready state, `oom` and
  `runtime_error` go to `RECOVERING`.
- `POST /v1/drain` answers at once. The runtime stops when the current lease ends;
  poll `GET /v1/state` until `IDLE`. The state document adds `draining`.
- `GET /v1/events` answers `{"boot_id", "events"}`. Each event has `seq`, `at`, `from`,
  `to`, `reason`, `job_id`, `code` and `details`. `details` holds only numbers: VRAM values in MiB,
  exit codes and, since P06.4, a failed load's counts. For another `boot_id`, every buffered event is returned. Since P06.2 the start of a hold for VRAM,
  and its end without a load, are events too, with `from` and `to` both `IDLE`, so `seq` moves with `blocked_reason`.
  The start has code `GPU_INSUFFICIENT_VRAM` and `details` `free_mib` and `required_mib`. A release adds
  `drop_shortfall_mib` to its `details`. Since P06.4 a failed load adds `failures`, the failed loads of that runtime in
  a row, `oom`, 1 for an allocation failure of the text runtime, and `exit_code`. Since P06.5 the backend reads this
  route after each new state, from the newest event it stored, and keeps the events in `model_lifecycle_events`
  ([Monitoring and logs](gpu-orchestration.md#monitoring-and-logs)).
- Since P06.5 `stop.cmd` reaches `POST /v1/drain` and `POST /v1/resume` through the backend's `python -m lyrveil.cli
  drain-gpu` and `resume` ([Safe shutdown](gpu-orchestration.md#safe-shutdown)).
- Since P06.1 the `job_id` of `PUT /v1/desired-mode` is kept: the events of the switch it causes, from the stop of
  the current runtime to the ready state of the new one, carry it. A lease's events carry the lease's job, and a drain
  or a recovery carries none.
- `ERROR` is left through `POST /v1/recover`, and since P06.4 by a timed retry every 300 s, at most three an hour,
  except with `RUNTIME_CONTAINER_MISSING` ([Recovery](gpu-orchestration.md#recovery)).
- Since P06.4 a lease released with `oom` restarts its runtime: recovery stops it, verifies the release and the desired
  mode loads it again.
- Since P06.4 the state document adds `load_failure`, the last failed load since that runtime was last ready, or
  `null`: `{"seq", "mode", "code", "oom", "failures", "final", "job_id"}`. `seq` is the failure's event, `oom` marks an
  allocation failure of the text runtime, after which the backend lowers the launch level, and `final` means no retry
  follows. A final image failure names the `job_id` the mode was asked for, which the backend ends with
  `IMAGE_LOAD_FAILED`, and the desired mode returns to `llm`
  ([Load failures](gpu-orchestration.md#load-failures-and-launch-levels)).

`GET /v1/preflight` answers `200` with `ok`, the rows of [Preflight checks](operations.md#preflight-checks)
that the orchestrator judges, and the facts read through NVML. A failing row is in the
body, not in the status code. An example, with illustrative versions:

```json
{
  "ok": true,
  "checks": [
    {"check": "gpu_in_container", "label": "GPU in container", "status": "pass", "detail": "NVML works: NVIDIA GeForce RTX 4070"},
    {"check": "cuda_driver_version", "label": "CUDA driver version", "status": "pass", "detail": "CUDA 13.0, driver 596.36"},
    {"check": "total_vram", "label": "Total VRAM", "status": "pass", "detail": "12282 MiB"},
    {"check": "free_vram", "label": "Free VRAM", "status": "pass", "detail": "10793 MiB"}
  ],
  "gpu": {
    "device_name": "NVIDIA GeForce RTX 4070",
    "driver_version": "596.36",
    "cuda_driver_version": "13.0",
    "vram": {"total_mib": 12282, "used_mib": 1489, "free_mib": 10793}
  }
}
```

`gpu` is `null` when NVML fails. The Docker facts of this report are planned.

| Method and path | Purpose | Result |
| --- | --- | --- |
| `GET /v1/health` | Process alive | `200` |
| `GET /v1/state?since=&wait=` | Current state. Long poll up to `wait` seconds (25 at most) until `seq` exceeds `since` | State document |
| `PUT /v1/desired-mode` | Body `{"mode": "llm"\|"image"\|"none", "job_id": "..."}`. Applied when no lease is active | `202` |
| `POST /v1/leases` | Body `{"mode": "llm", "job_id": "...", "ttl_s": 30}` | `201` lease, or `409 NOT_READY` / `409 LEASE_HELD` |
| `POST /v1/leases/{id}/heartbeat` | Extends the lease | `200`, or `410 LEASE_EXPIRED` |
| `DELETE /v1/leases/{id}` | Body `{"outcome": "ok"\|"oom"\|"runtime_error"}` | `200` |
| `POST /v1/recover` | `ERROR` to `RECOVERING` | `202`, or `409` |
| `POST /v1/drain` | Finishes, stops runtimes, refuses new modes. For shutdown | `202` |
| `POST /v1/resume` | Leaves drain | `202` |
| `GET /v1/events?boot_id=&after=` | Buffered transitions, newest 5000 | Events |
| `GET /v1/preflight` | GPU and Docker facts | Report |
| `GET /v1/downloader` | Whether the container of the [app's downloads](operations.md#downloads-from-the-app) runs. Since P27.3, like the two routes below | `200` downloader, or `409 DOWNLOADER_MISSING` / `503 DOCKER_UNAVAILABLE` |
| `POST /v1/downloader/start` | Starts it. No body: what to download is in the request file, which the backend writes first. Nothing happens when it runs | As above |
| `POST /v1/downloader/stop` | Stops it, with 5 seconds to close its file. Nothing happens when it does not run | As above |

The three downloader routes answer `{"running": true, "exit_code": null}`. `exit_code` is the status of the last run
and `null` while the container runs or when it has never run. They change neither the GPU state nor `seq`: a download uses no GPU. `DOWNLOADER_MISSING`
means that the container does not exist or is not this installation's, and that `.\setup.cmd` creates it.

State document:

```json
{
  "boot_id": "0192f3a0-0000-7000-8000-000000000000",
  "seq": 128,
  "state": "LLM_READY",
  "desired_mode": "llm",
  "draining": false,
  "lease": null,
  "blocked_reason": null,
  "blocked_vram": null,
  "vram": {"total_mib": 12282, "used_mib": 10400, "free_mib": 1882},
  "runtimes": {
    "llm": {"container": "running", "health": "healthy", "exit_code": null},
    "image": {"container": "exited", "health": null, "exit_code": 0}
  },
  "last_error": null,
  "load_failure": null
}
```
