# APIs

Status: accepted (2026-11-01). Implementation: partial. Delivered: the backend's health routes, the committed OpenAPI document, the frontend's client of the event WebSocket ([evidence](verification/2026-11-06-api-types-and-socket.md)), the token check, health and preflight routes of the [control API](#control-api), the Host and Origin checks with the `FORBIDDEN_ORIGIN` answer and the generic `INTERNAL` answer, and the handshake of `/ws` with its `connected` frame, the conversation routes listed under [Conversations](#conversations), the message routes listed under [Messages](#messages), the asset routes and the asset media routes delivered under [Assets](#assets) and [Images](#images), with `PAYLOAD_TOO_LARGE` and `UNSUPPORTED_MEDIA`, and on `/ws` the `hello` with replay or `resync.required` and the reply events listed under [Event WebSocket](#event-websocket). Reconciled on 2026-11-09: the routes, events and error codes of phases P02 to P07 are delivered too, but the other routers are declared with `include_in_schema=False`, so neither the committed `backend/openapi.json` nor the document the application serves holds more than the two health routes on 2026-11-09. The frontend's generated types and the Schemathesis contract test therefore cover only those two. Putting the routes in the schema means turning that flag off, regenerating the file with `docker build -f backend/Dockerfile --target openapi --output type=local,dest=backend .` and the types with `npm run api:generate --prefix frontend`; it is not done. The sections below mark the routes they still describe as planned, such as the job list and retry routes and the recover route of the resources screen.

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
| Authentication | None. Protection comes from loopback binding and Host and Origin checks ([ADR 0017](decisions/0017-local-only-security-model.md)). |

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
| `IMPORT_INVALID` | 422 | Character file invalid or of an unsupported version. |
| `CARD_TOO_LONG` | 422 | Planned for 1.1 (P10). The card's text leaves too little room for the structured conversion in the active context. `detail` suggests the direct mapping. Since P10.3 it is a **job error** (the runtime that counts the tokens is only usable under the job's lease), not an HTTP answer. |
| `PROMPT_SYNTAX_REFUSED` | 422 | An edited image prompt holds `embedding:` or a weight outside 0.5 to 1.5 ([Image generation](image-generation.md#sanitizer)). |
| `FORBIDDEN_ORIGIN` | 403 | Host or Origin not allowed. |
| `ORCHESTRATOR_UNAVAILABLE` | 503 | The control API does not answer. |
| `MODEL_PROFILE_UNAVAILABLE` | 409 | The profile does not exist, needs a larger hardware tier, or its file is missing. `detail` names the download command. |
| `INTERNAL` | 500 | Unexpected failure. Details stay in the logs. |

Job errors, reported through `job.updated`:

| Code | Meaning |
| --- | --- |
| `GPU_INSUFFICIENT_VRAM` | Other programs hold too much VRAM. Since P06.2, the job that needs the held-back mode fails after `vram.wait_seconds`, not retried, and `error_detail` names the free and the required MiB. |
| `LLM_LOAD_FAILED`, `IMAGE_LOAD_FAILED` | A runtime did not reach readiness. Since P06.4 an image job fails with `IMAGE_LOAD_FAILED`, not retried, once the image runtime has failed its third load in a row for it. |
| `MODEL_FILE_MISSING` | The active profile's file is absent or has the wrong size. Checked before any mode change. Since P06.6a it ends a `model_reload` job, and a `custom_model_hash` job whose file is gone, changed while hashed, or was replaced by a link. |
| `GPU_RELEASE_UNVERIFIED` | Since P06.6a: a `model_reload` job found the GPU in `ERROR`, or not `IDLE` within 180 s, after asking for mode `none`. |
| `ORCHESTRATOR_UNAVAILABLE` | Since P06.6a: a `model_reload` job got no answer from the control API, or found it draining. |
| `LLM_OOM`, `IMAGE_OOM` | CUDA out of memory. Since P06.4 an image ends with `IMAGE_OOM` only after its tiled retry and, for **Alta**, one **Rapida** try. |
| `GENERATION_TIMEOUT`, `GENERATION_STALLED` | Over the total time, or no progress. |
| `STRUCTURED_OUTPUT_INVALID` | JSON failed validation after all attempts. |
| `REPLY_EMPTY` | A reply was empty again after its retry (check V1). Not retried; the interface offers regeneration. |
| `CONTENT_POLICY_BLOCKED` | A safeguard refused generated text: a draft after its repair, or a reply sentence (check V4). Not retried. |
| `CARD_TOO_LONG` | Since P10.3: a `card_conversion` job counted its first prompt with the runtime and found less room than the draft's `max_length`. Nothing was generated. Not retried. `error_detail` suggests the direct mapping. |
| `RUNTIME_UNAVAILABLE` | Runtime stopped responding. |
| `LEASE_LOST` | The lease expired or the orchestrator restarted. |
| `JOB_CANCELLED` | The user cancelled. Since P06.3, set by `POST /jobs/{id}/cancel` on a queued job, or by the worker once it has stopped a running one. |
| `JOB_INTERRUPTED` | A restart found the job running. It is queued again, or fails when that was its last attempt. |
| `INTERNAL` | A job handler failed unexpectedly. The job is not retried. Details stay in the logs. |

Operational codes, reported in logs, in `last_error` of the state document and in **Risorse AI**:

| Code | Meaning |
| --- | --- |
| `DB_CAPABILITY_MISSING` | Startup check of FTS5 or WAL failed. |
| `EXCLUSIVITY_VIOLATION` | Reconciliation found both runtimes running. |
| `RUNTIME_CONTAINER_MISSING` | A runtime container does not exist. Run `.\setup.cmd`. |
| `RUNTIME_CONFIG_INVALID` | A runtime exited with status 78 because of its launch file. |
| `DOCKER_UNAVAILABLE` | The Docker Engine does not answer. |
| `GPU_RELEASE_UNVERIFIED` | After a stop, the runtime container did not end, or the GPU memory did not settle or could not be read. |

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
| `GET /characters/{id}/export?include_assets=` | Format in [Character system](character-system.md#exchange-format). |
| `POST /characters/import` | Multipart upload of `file`. Always creates a new character. |
| `GET /characters/format-schema` | JSON Schema of the exchange format. |
| `POST /characters/demo` | Adds the demo characters not loaded yet (flag `is_demo`). Answers `201` with `{"created": [...], "skipped": [...]}`. Never overwrites a character. |
| `POST /characters/drafts` | Body `{"description": "..."}`. Starts `character_draft`. The job result is an unsaved draft. |

Delivered in P03.5: the three exchange routes. `GET .../export` answers the file as a download named after the first name
(`include_assets` is `false` by default); `POST /characters/import` takes the multipart field `file` (up to 64 MB, else
`413 PAYLOAD_TOO_LARGE`) and answers `201` with `{"character": {...summary}, "assets_imported": n, "assets_without_data":
n, "avatar_job": {...} | null}`. When the file leaves the character without an avatar, the drawing of one is queued
after the import and answered as `avatar_job`, the job of `POST /characters/{id}/assets/generate` with the `avatar`
purpose; it is null when the file brought an avatar or the queue is full, which never refuses the import ([ADR
0066](decisions/0066-an-avatar-drawn-for-every-import-without-one.md)). `GET .../format-schema` answers the JSON
Schema (draft 2020-12). A refused file answers `422 IMPORT_INVALID` with an Italian `detail` and writes nothing;
since P03.6a a card text that describes a minor answers `422 CONTENT_POLICY_BLOCKED` instead. The routes are not in
`backend/openapi.json` yet, like the other character routes.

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
  `PUT`, duplicate, restore and import answer the same.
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
- Automatic sources are not routes yet. The service applies a proposal with `CharacterService.apply_proposal`, which
  keeps locked traits and locked visual fields and records actor `proposal`. Export, import and the format schema
  are delivered since P03.5 (`api/characters.py`; see the [CHANGELOG](../CHANGELOG.md)). Like the other routes of
  P02 to P07, they are not in the committed `backend/openapi.json` yet.

Delivered in P03.3: `POST /characters/drafts` ([Assisted creation](character-system.md#assisted-creation)).

- The body is `{"description": "...", "character_id": null}`; unknown fields are refused. It answers `202` with
  `{"id", "kind": "character_draft", "status": "queued", "queue_position"}` and writes nothing but the job. `422
  VALIDATION_ERROR` for a blank description or one over 2000 characters, `422 CONTENT_POLICY_BLOCKED` (since P03.6a)
  for a description that describes a minor, with no job queued, `404 NOT_FOUND` for an unknown `character_id`, `409
  CONFLICT` when the queue is full.
- The job's result, read with `GET /jobs/{id}`, is `{"card", "proposed_fields", "character_id", "attempts"}`. No
  character exists until the user saves `card` with `POST /characters`, or with `PUT /characters/{id}` for a draft over
  a character; that draft already holds the stored locks. A draft refused twice ends `failed` with
  `STRUCTURED_OUTPUT_INVALID` and an Italian `error_detail` that names the field, such as "L'età deve essere almeno 18.",
  or with `CONTENT_POLICY_BLOCKED` when the content guard refused the last attempt.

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
  status, their messages and the card versions that a purge deletes. Memories, images and assets join the preview when
  their tables exist.
- `POST /characters/{id}/purge` answers `204` after it deletes, in one transaction, the jobs that name the character,
  its conversations or their messages, its memories, images and image proposals, the notifications of its chats, the
  message variants, messages, conversations, traits, asset rows, visual profile, versions, imported card, the import
  that created it and the character; the asset and image files are removed after the commit, and the database and the
  backups are cleaned as for a chat (see Conversations). The preview does not count assets yet. Since [ADR
  0063](decisions/0063-definitive-deletion-and-debug-mode.md) it takes no body: the `confirm_name` check is gone, and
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
| `DELETE /characters/{id}/assets/{asset_id}` | Removes the file. |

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
- `DELETE` answers `204` and removes the file and the thumbnail; `409 CONFLICT` for the primary avatar.
- Every route answers `404 NOT_FOUND` for an unknown character, and for an asset that is deleted or belongs to another
  character.

### Character cards (planned)

Planned for version 1.1, phase P10, and not built ([ADR 0047](decisions/0047-character-card-import-and-export.md),
[Character cards](character-system.md#character-cards)).

| Method and path | Purpose |
| --- | --- |
| `POST /characters/imports` | Reads a card file (multipart, field `file`) and answers `201` with the import. |
| `GET /characters/imports/{id}` | The import: preview, direct draft, report, conversion job. |
| `POST /characters/imports/{id}/conversion` | Starts `card_conversion` and answers `202` with the job. |
| `DELETE /characters/imports/{id}` | Discards an unsaved import and its staged avatar. `204`. |
| `GET /characters/{id}/card?format=&scenario_ids=` | Exports a card: `format` is `v3json` (the default), `v2json` or `png`. |
| `GET /characters/{id}/source` | The stored source card of an imported character, as JSON. `404` for a character that was not imported. |

- **Delivered in P10.2a** (not in `backend/openapi.json`): `POST /characters/imports`, `GET` and `DELETE
  /characters/imports/{id}`, `GET /characters/imports/{id}/source` and `GET /characters/{id}/source`.
  - The import answer has every field below. `conversion_job_id` is null until a conversion starts. `preview` has the keys `name`, `nickname`, `creator`, `version`, `tags`, `creator_notes`,
    `system_prompt`, `post_history_instructions`, `greeting_count`, `has_avatar` and `has_lorebook`.
  - **Delivered in P10.2b:** `direct_draft` and `report`. They are null only for an import stored before P10.2b.
    - `direct_draft` is `{"draft", "card_fields", "scenarios"}`. `draft` has the shape of a `CharacterDraft`
      ([Assisted creation](character-system.md#assisted-creation)), except that `identity.first_name` may be `""` and
      `identity.age` is null unless the card states an adult age. `card_fields` lists the dotted paths that the Creator
      marks **dalla card**. `scenarios` is a list of `{"title", "description", "opening_message", "source"}`, which the
      save creates only when asked.
    - `report` is `{"macros", "left_out", "age"}`.
      - `macros` is a list of `{"source", "macro", "replacement", "action", "count"}`. `source` is the card path, such
        as `data.description`. `action` is `placeholder`, `removed`, `first_option` or `reversed`. Equal replacements
        in one source count once, with `count`.
      - `left_out` is a list of `{"source", "target", "reason", "item", "detail"}`. `item` is the number of the
        `<START>` block, or null. `reason` is `name_empty`, `name_too_long`, `no_character_line`,
        `example_user_too_long`, `example_character_too_long`, `too_many_examples` or `scenario_too_long`. `detail` is
        the Italian text.
      - `age` is `{"status", "value", "source"}`. `status` is `stated`, `not_stated`, `conflicting` or `not_adult`.
  - `GET .../imports/{id}/source` returns the stored card as JSON, exactly as stored. It is the import's own route: the
    character's `GET /characters/{id}/source` answers `404 NOT_FOUND` for a character that was not imported, and the
    stored card for one saved from an import (P10.4).
  - `GET` answers `404 NOT_FOUND` for an unknown import and for one that expired unsaved. `DELETE` answers `204`, `404`
    for an unknown import and `409 CONFLICT` for a saved one, and removes the row.
  - The avatar of a PNG card is re-encoded by the upload path, so `413 PAYLOAD_TOO_LARGE` also covers a PNG card over
    15 MB or 8192 x 8192 pixels, and `415 UNSUPPORTED_MEDIA` a PNG whose pixels do not decode.
  - An import only reads the card: no remote `uri` is fetched.
- **The import answer.** It is `{"id", "status", "format", "container", "source_sha256", "preview", "direct_draft",
  "report", "embedded_lyrveil", "conversion_job_id", "conversion", "expires_at"}`.
  - `preview` holds the source fields that no draft uses: name, nickname, creator, version, tags, creator notes, the
    two prompt fields, the number of greetings, and whether there is an avatar or a lorebook.
  - `embedded_lyrveil` is null, or `{"text_matches": true|false, "changed_fields": [...], "card": {...}}`.
    - **Delivered in P10.5b.** It is null for a card without `extensions.lyrveil`, with another `format` or a
      `format_version` newer than the build, with a malformed block, and when the text was edited and the embedded
      card no longer passes the card rules or the content guard.
    - `card` is the embedded native card after `validate_card`, the same rules and content guard as a native import:
      the screen preselects it, and **Salva personaggio** sends it as the card with `import_id`.
    - `text_matches` is true when the file's `description`, `personality` and `mes_example` hash to
      `extensions.lyrveil.text_sha256`. `changed_fields` then is empty. Otherwise it lists, among `description`,
      `personality` and `mes_example`, those that differ from what the embedded card renders. It can be empty without a
      match when only the embedded card was changed. **Usa i testi modificati** switches to `direct_draft`, which
      always reads the file's own text.
    - A card whose hash matches and whose embedded card breaks a card rule answers `422 IMPORT_INVALID`, or `422
      CONTENT_POLICY_BLOCKED` for the content guard, and stores nothing. The hash never skips a rule.
- **Errors.**
  - `413 PAYLOAD_TOO_LARGE` over 64 MB.
  - `415 UNSUPPORTED_MEDIA` for a file that is neither JSON nor PNG, a CHARX archive included.
  - `422 IMPORT_INVALID` for a broken chunk, base64 or JSON, or a missing or unknown `spec`.
  - `422 CONTENT_POLICY_BLOCKED` with the source path, such as `data.description`. Nothing is stored.
- **Conversion.** `POST .../conversion` answers `409 CONFLICT` while a conversion of the same import is queued or
  running. The text that does not fit is the job's failure `CARD_TOO_LONG`, not an HTTP answer (see below). The finished
  job's `result_json` has the shape of a draft ([Assisted creation](character-system.md#assisted-creation)), with
  `age` removed.
  - **Delivered in P10.3** (not in `backend/openapi.json`). `POST /characters/imports/{id}/conversion` has no body and
    answers `202` with `{"id", "kind": "card_conversion", "status", "queue_position"}`, as `POST /characters/drafts`
    does. It reads no card text. It answers `404 NOT_FOUND` for an unknown or expired import and `409 CONFLICT` for a
    saved import, while a conversion of the same import is queued or running, and when the queue is full. A conversion
    that ended, failed or was cancelled can be started again.
  - **State and result.** The import answer has `conversion_job_id` and `conversion`, null until a conversion starts.
    `conversion` is `{"job_id", "status", "error_code", "error_detail", "result"}`, with the job's `status` (`queued`,
    `running`, `completed`, `failed`, `cancelled`). The job is also read with `GET /jobs/{id}`. The import's own
    `status` stays `ready`: the job is the state of the conversion.
  - **Result.** The completed job's `result` is `{"draft", "proposed_fields", "import_id", "attempts"}`. `draft` has
    the shape of `direct_draft.draft`, in the character's language (Italian), and `identity.age` is the age of the
    direct mapping, null unless the card states an adult age: the age that the model wrote is dropped.
    `proposed_fields` lists the dotted paths the Creator marks **proposto**, never `identity.age`. `attempts` is 1, or 2
    after the repair.
  - **Failures.** Not retried: `STRUCTURED_OUTPUT_INVALID` and `CONTENT_POLICY_BLOCKED` after the repair, and
    `CARD_TOO_LONG` when the runtime's count of the first prompt plus the draft's `max_length` (1500) exceeds the
    context, before any generation.
- **Saving.** `POST /characters` takes two optional fields, `import_id` and `create_scenarios` (default `true`),
  beside the reviewed card in either body form. It is the normal create, so every card rule applies (P10.4).
  - One transaction writes the character at version 1 with the actor `import`, its `character_sources` row (the
    stored card, unchanged), the primary avatar, the scenarios when `create_scenarios` is true, and sets the import
    `saved` and linked to the character. If anything fails, nothing is written.
  - The avatar is the staged image of a PNG card, re-encoded without any chunk, or for a JSON card the V3 `icon`
    asset named `main` when its `uri` is a base64 data URI of a PNG, JPEG or WebP that decodes. Otherwise there is no
    avatar. An icon that does not decode gives no avatar and does not refuse the save. A remote `uri` is never
    fetched.
  - When the save leaves the character without an avatar, the drawing of one is queued after it, as for the native
    import, and the answer adds it as `avatar_job` beside the summary; `avatar_job` is null otherwise, for a full
    queue and for a create without `import_id` ([ADR 0066](decisions/0066-an-avatar-drawn-for-every-import-without-one.md)).
  - The scenarios are the ones of the direct mapping: `first_mes` with `scenario`, and each `alternate_greetings`
    entry with the same description. `group_only_greetings` is never a scenario.
  - Answers `422 VALIDATION_ERROR` for a missing or under-18 age and for the other card rules, `422
    CONTENT_POLICY_BLOCKED` for a text that describes a minor, `404 NOT_FOUND` for an unknown import, and `409
    CONFLICT` for an import that was saved or has expired. `import_id` that is blank or not text, a non-boolean
    `create_scenarios`, and `create_scenarios` without `import_id`, are `422 VALIDATION_ERROR`.
  - The import must be `ready` and not expired, or the answer is `409 CONFLICT`. Saving sets it to `saved`.
- **Export.** It answers `application/json` or `image/png` with a `Content-Disposition` file name made from the
  character's name. `png` answers `409 CONFLICT` for a character without a primary avatar.
  - **Delivered in P10.5a** (not in `backend/openapi.json`). `GET /characters/{id}/card` takes `format` (`v3json` by
    default, `v2json` or `png`) and `scenario_ids`, repeated or separated by commas. The file name is `<first name>.json`,
    `<first name>.v2.json` or `<first name>.png`, in ASCII.
  - **Scenarios.** The first scenario of `scenario_ids` gives `scenario` (its description, then its setting) and
    `first_mes`, and each later one with an opening message gives an alternate greeting. A repeated id counts once.
    Without ids the three are empty. A scenario must exist and be usable with the character.
  - **Content.** The V3 file has every required field of the specification plus `source`, `group_only_greetings` (empty),
    `creation_date` and `modification_date`, the time of the export in Unix seconds. The V2 file has the V2 fields only.
    `character_book` is the character's own lore book as `lorebook_v3` writes it (P12.4), and absent when that book
    does not exist or has no entry. `system_prompt` and `post_history_instructions` are empty. The PNG holds `ccv3` (the V3
    JSON) and `chara` (the V2 JSON), each as base64 of UTF-8 JSON, and no other chunk.
  - **Errors.** `404 NOT_FOUND` for an unknown character, for a scenario that does not exist or belongs to another
    character, and for an avatar whose file is missing, `409 CONFLICT` for `png` without a primary avatar, and
    `422 VALIDATION_ERROR` for another `format`.

### Scenarios

`GET`, `POST /scenarios`. `GET`, `PUT /scenarios/{id}`. `POST /scenarios/{id}/archive`.

Delivered in P03.7a, not in `backend/openapi.json`, with two routes added to the list above: `POST
/scenarios/{id}/unarchive` and `DELETE /scenarios/{id}`.

- A scenario answers `{"id", "title", "description", "setting", "opening_message", "character_id", "language",
  "status", "created_at", "updated_at"}`. `character_id` null means any character; `language` null inherits;
  `status` is `active` or `archived`.
- `POST` answers `201` and `PUT` replaces every editable field (`title`, `description`, `setting`, `opening_message`,
  `character_id`, `language`; a field left out takes its default). The title is trimmed and must not be blank (`422
  VALIDATION_ERROR`); the limits are 200 characters for the title and 2000 for each other text. A text that describes a
  minor is `422 CONTENT_POLICY_BLOCKED` naming the field. An unknown `character_id` is `404`.
- `GET` takes `status` (default `active`), `character_id` (the scenarios for that character and those for any
  character) and `q` (every word must appear in the title, description, setting or opening message; case and accents
  ignored). Newest change first.
- `archive` and `unarchive` answer the scenario. `DELETE` answers `204` and removes it; the conversations that started
  from it keep their copy and lose only the link. Every route answers `404` for an unknown scenario.

### Conversations

| Method and path | Purpose |
| --- | --- |
| `GET /conversations?q=&status=&character_id=` | Chat list, pinned first, then by activity. Each row holds avatar, name, last message, time, unread count, typing and status. |
| `POST /conversations` | Body `{"character_id": "...", "scenario_id": null, "title": null, "language": null, "shares_memory": false}`. |
| `GET /conversations/{id}` | Details and current state summary. |
| `PATCH /conversations/{id}` | Title, pinned, archived, language, `shares_memory`, `persona_note`, `debug_mode`. |
| `DELETE /conversations/{id}?delete_images=` | Deletes the chat for good; with `delete_images=true` its images too ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)). |
| `POST /conversations/{id}/read` | Body `{"up_to_seq": 42}`. Marks the chat read up to that message number. Delivered in P07.6 (see below). |
| `GET /conversations/{id}/search?q=` | Search in one chat. |
| `GET /conversations/{id}/export?format=json\|md` | Export. |
| `GET`, `PATCH /conversations/{id}/proactive` | Proactive settings. |

Delivered in P02.5a: `GET` and `POST /conversations`, `GET`, `PATCH` and `DELETE /conversations/{id}`, and `undelete`,
which [ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md) removed (see below). `GET` takes `status`
(default `active`), `character_id` and `q`. A deleted chat answers `404` everywhere. `POST` answers
`201`, `404` for an unknown character and `409` for an archived character. Since P03.7a a `scenario_id` is accepted: `404`
for an unknown scenario, `409` for an archived scenario or one made for another character. The conversation stores a
copy of the scenario, takes its language when the body gives none, and a non-empty opening message becomes its first
message, written by the character. A row also holds `scenario_id` (null once the scenario is deleted) and
`scenario_title` (from the copy). A character can have any number of conversations; `GET /conversations?character_id=`
lists them all. A row holds `avatar_url`, the thumbnail route of the character's primary avatar (null while it has none),
and lacked the last message and the activity flag until P07.6. These routes are not
in `backend/openapi.json` until it is next regenerated with Docker.

Delivered in P16.1 ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)): definitive deletion and the
debug mode.

- `DELETE /conversations/{id}` takes `delete_images` (default `false`) and answers `204` after it deletes, in one
  transaction, the chat with everything written from it: messages and variants, jobs, relationship state and its
  history, its own memories and the shared memories that only it supports (a shared memory that another chat also
  supports stays, without this chat's sources), tombstones, episodes, extraction runs, summaries, prompt assemblies,
  image proposals, scheduled events and notifications. With `delete_images=true` its images and their files go too,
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
  count. A chat from a scenario with an opening message starts with 1 unread.
- `POST /conversations/{id}/read` takes `{"up_to_seq": n}` (`n` of 0 or more, no other field) and answers the
  conversation with its new `unread_count`. The mark only moves forward: a smaller `n` changes nothing, and a larger one is
  cut to the last message number taken, so a message that arrives later is unread. Reading does not change `updated_at`
  or `last_message_at`. `404 NOT_FOUND` for an unknown or deleted chat, `422 VALIDATION_ERROR` for a missing or negative
  `up_to_seq`. There is no event for a read mark.
- A row holds `last_message`, `{"author", "kind", "text"}` of the newest finished message that is not deleted (the text cut
  to 140 characters with `…`), or null while there is none, and `activity`: `queued` while a reply of the character waits,
  `typing` while a text reply is produced, `drawing` while an image is, else null.
- A user message's `read_state` is `read` once a later character message is streaming, complete or interrupted, and `sent`
  before. It is derived on every read, not stored, so an edit, a delete or a regeneration never leaves a stale mark.

Delivered in P02.5d: search. `q` (on the list) keeps the chats whose title or non-deleted messages contain every word
of it. `GET /conversations/{id}/search?q=&limit=` answers `{"items": [message, ...]}`, newest first, `limit` as for
history, `422` without `q` and `404` for a missing or deleted chat. Matching ignores case and accents ("perche" finds
"perché"; the FTS5 `unicode61 remove_diacritics 2` tokenizer). `q` is plain text: only its letters and digits are used,
each as a quoted FTS5 string, so `AND`, `OR`, `NOT`, `NEAR`, quotes, parentheses and `*` are ordinary words and never
raise or change the query. A `q` with no letter or digit finds nothing; a blank `q` on the list filters nothing. No
stemming yet: a word matches only itself.

### Messages

| Method and path | Purpose |
| --- | --- |
| `GET /conversations/{id}/messages?before_seq=&limit=` | History, newest page first. |
| `POST /conversations/{id}/messages` | Send. See the example below. |
| `PATCH /messages/{id}` | Edit. Adds a variant, invalidates derived data and triggers re-evaluation. |
| `DELETE /messages/{id}` | Soft delete. Invalidates derived data and triggers re-evaluation. |
| `POST /messages/{id}/regenerate` | Last character message only. Adds a variant. |
| `GET /messages/{id}/variants` | All versions. |
| `POST /messages/{id}/variants/{variant_id}/activate` | Last character message only. |
| `POST /messages/{id}/remember` | "Ricorda questo": runs extraction on this message. |
| `GET /messages/{id}/diagnostics` | Prompt assembly. `404` unless diagnostic mode is on. |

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
  "message": {"id": "...", "seq": 57, "author": "user", "status": "complete", "read_state": "sent"},
  "reply": {"id": "...", "seq": 58, "author": "character", "kind": "text", "status": "queued"},
  "job": {"id": "...", "kind": "chat_reply", "status": "queued", "queue_position": 1}
}
```

Delivered in P02.5b, all except `remember` and `diagnostics` (P04, P06):

- **Send** answers `202`. It saves the user message (`complete`, `read_state` `sent`) and the reply placeholder (`queued`,
  empty text, one `streaming` variant that the job fills) in one transaction, and queues the `chat_reply` job in a second
  one, so the text is never lost to a full queue. Sending the same `client_message_id` to the same chat again returns the
  first result and writes nothing; if the first attempt died before queuing its job, the retry queues it. A chat that is
  deleted answers `404`, an archived one `409`, blank text `422` and text over 8000 characters `413`. `queue_position`
  counts the queued and running jobs that run before the job, itself included. Since P05.5a the `image` intent, and an
  `auto` message of at most 1000 characters that the [request detector](image-generation.md#manual-mode) reads as a
  request (while `images.auto_detect_requests` is on), save the user's message and an image message (`kind` `image`) and
  queue an `image_request` job instead, in one transaction: a full queue answers `409` and saves nothing, and an `image`
  intent over 1000 characters answers `422`. `text` and every other message produce a text reply.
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
  otherwise). The new `generated` variant is active at once, so the message is `queued` with empty text and the older
  variants stay as alternatives. If the queue is full the new variant and the message are marked `failed` and the call
  answers `409`; an older variant can then be activated.
- **Variants** lists every version in creation order. **Activate** has the same last-character-message rule, copies the
  variant's text and status to the message and refuses a variant that is still `streaming` (`409`).

Delivered in P04.9b (`api/diagnostics.py`, `services/diagnostics.py`): the diagnostic mode of the Memory Studio.

- `GET /messages/{id}/diagnostics` answers the prompt assembly stored for the reply: `message_id`, `conversation_id`,
  `variant_id`, `created_at`, `token_total`, `context_limit`, `blocks` (tokens per prompt block: `global`, `identity`,
  `communication`, `persona` since P11.2, `scenario`, `summary`, `history`, `state`, `memories`, `anchor`, `current`;
  an assembly stored before P11.2 has no `persona`), `budgets`
  (`context_limit`, `reply_reserve`, `safety_margin`, `available`, `memory_target`, `summary_target`), `notes`,
  `reductions`, `gaps`, `history_count`, `current_truncated`, `memories` (`id`, `type`, `kind`, `status`, `label`, `score`,
  `token_cost`, `parts` and the memory's current `content`, null once it is deleted), `summaries` and `prompt_text`
  (null unless it was stored while the mode was on). It is the assembly of the message's active variant, or the newest
  one when that variant has none. `404` while diagnostic mode is off and for a reply with no stored assembly.
- `GET /conversations/{id}/diagnostics` answers `{"items": []}`: the replies of the chat that have a stored assembly,
  newest first, with `message_id`, `seq`, the start of the reply (`excerpt`), `token_total`, `context_limit` and
  `created_at`. `404` while the mode is off and for an unknown chat. This route is not in the table above: it gives the
  Studio its choice list.
- `GET /settings` answers `{"app.diagnostic_mode": false, "chat.real_time": true}` and `PATCH /settings` takes the
  same keys (`chat.real_time` since [ADR 0061](decisions/0061-real-time-on-by-default.md)). These two routes
  hold only the settings delivered so far; any other key is refused with `422`, and the rest of
  [Configuration](configuration.md#application-settings) arrives with the screens that need it.

These routes are not in `backend/openapi.json` until it is next regenerated with Docker.

### Images

| Method and path | Purpose |
| --- | --- |
| `POST /conversations/{id}/images` | Explicit request. Body `{"request": "...", "aspect": "auto", "outfit": null, "quality": null, "seed": null, "steps": null, "cfg": null}`. `aspect` is `auto`, `square`, `portrait`, `landscape`, `tall` or `wide`, and `auto` follows the scene's framing. `outfit` is null to let the scene choose, `usual`, or a key of the character's wardrobe. `quality` is `alta`, `rapida` or null for the setting `images.quality`. |
| `GET /images?character_id=&conversation_id=&purpose=&cursor=` | Gallery. |
| `GET /images/{id}` | Metadata. |
| `POST /images/{id}/regenerate` | Same prompt. New seed unless `keep_seed` is true. |
| `DELETE /images/{id}` | Removes files. |
| `POST /image-proposals/{id}/accept`, `/reject` | Answer a contextual proposal. |

Files are served outside the JSON API:

| Path | Content |
| --- | --- |
| `GET /media/images/{id}/original` | Full image. |
| `GET /media/images/{id}/thumbnail` | WebP, longest side 512 px. |
| `GET /media/assets/{id}` | Character asset. |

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
  no field beyond the documented ones (`422`). `steps` is 10 to 50 and `cfg` 1 to 12. It answers `404` for a missing
  chat, `409` for an archived chat or a full queue, and `422` for a blank request, an unknown aspect or quality, a value
  out of range or an outfit the character does not have.
- `POST /characters/{id}/assets/generate` answers `202` with `{"job": {...}}` and takes `purpose` (`avatar`, `profile`,
  `scene` or `variant`), `scene`, `aspect`, `outfit`, `quality` and `seed`. It answers `404` for an unknown character,
  `409` for a full queue and `422` for another purpose, a blank `scene` with the `scene` purpose, or the values above.
- `POST /image-proposals/{id}/accept` answers `202` like a send (`message` and `reply` are the image placeholder), and
  `/reject` answers `200` with the proposal. Both answer `404` for an unknown proposal and `409` for one already
  answered or older than 24 hours. The `image.proposed` event carries `proposal` (`id`, `conversation_id`,
  `message_id`, `scene`, `reason`, `status`, `job_id`, `created_at`, `decided_at`), and `image.completed` carries
  `message_id: null` for an image of character mode.

Delivered in P05.6:

- `GET /images` answers `{"items": [...], "next_cursor": null}`: live images newest first, each with the metadata of
  `GET /images/{id}` plus `url` and `thumbnail_url`. `limit` is 1 to 100 (default 40); `next_cursor` is the opaque
  `cursor` of the next page. `character_id`, `conversation_id` and `purpose` narrow the list. `422` for an unknown
  `purpose` or a cursor the server did not issue.
- `POST /images/{id}/regenerate` takes an optional `{"keep_seed": false}` and answers `202` with `message`,
  `variant_id` and `job`, like a text regeneration. `404` for an unknown image; `409` for an image with no chat, an
  archived chat, a message that is not the last or is still being produced, or a full queue. Editable prompts are not
  accepted yet.
- `DELETE /images/{id}` answers `204`, marks the image and the assets that share its files as deleted and removes the
  files. `404` for an unknown or deleted image, `409` while a live asset of the image is its character's primary
  image. A message that showed the image keeps its text and its `image_id` becomes null.

None of the image routes is in `backend/openapi.json` until it is next regenerated with Docker.

### Memory

Delivered in P04.9a: `GET` and `POST /memories`, `GET`, `PATCH` and `DELETE /memories/{id}`, `lock`, `unlock`,
`confirm` and `revisions`, `GET /episodes`, and `GET /conversations/{id}/summaries`, `/relationship` and
`/relationship/history`. Not routed yet: `resolve`, `share`, `unshare`, `apply-to-profile`, `PATCH` and `DELETE
/episodes/{id}`, `PATCH /conversations/{id}/relationship` and `memory/reprocess`. Like the conversation routes, the
delivered ones stay out of `backend/openapi.json` until it is next regenerated with Docker.

| Method and path | Purpose |
| --- | --- |
| `GET /memories?character_id=&conversation_id=&scope=&kind=&provenance=&status=&locked=&q=&cursor=` | Search and filter. `character_id` is required. |
| `POST /memories` | Manual memory. Provenance `user_confirmed`. |
| `GET /memories/{id}` | Details with sources and conflict group. |
| `PATCH /memories/{id}` | Correct. Records a revision. |
| `DELETE /memories/{id}` | Deletes and adds a tombstone. |
| `POST /memories/{id}/lock`, `/unlock` | Protect from automation. |
| `POST /memories/{id}/confirm` | Provenance becomes `user_confirmed`. |
| `POST /memories/{id}/resolve` | Body `{"winner_id": "...", "note": ""}`. Resolves a conflict group. |
| `POST /memories/{id}/share`, `/unshare` | Copies to or removes from the shared scope. |
| `POST /memories/{id}/apply-to-profile` | For `identity_candidate`. Opens a new character version. |
| `GET /memories/{id}/revisions` | History. |
| `GET /episodes?character_id=&conversation_id=&q=` | Events. |
| `PATCH`, `DELETE /episodes/{id}` | Correct or remove. |
| `GET /conversations/{id}/summaries` | All checkpoints with status. |
| `GET /conversations/{id}/relationship` | Current state. |
| `PATCH /conversations/{id}/relationship` | Correct the narrative, expectations or limits. Records `user_correction`. |
| `GET /conversations/{id}/relationship/history` | Change log with reasons. |
| `POST /conversations/{id}/memory/reprocess` | Re-runs extraction on the whole conversation. |

What P04.9a delivers (`api/memories.py`, `services/memory_studio.py`, `persistence/memory_studio.py`):

- **List.** `GET /memories` answers `{"items": [], "next_cursor": null}`, the most recently changed first, 50 per page
  (`limit` up to 200). `status` can be repeated and no `status` lists every status; `kind`, `provenance`, `scope`,
  `conversation_id` and `locked` filter exactly; `q` is plain text matched by stem in every language the character's
  memories use, and text with no searchable word matches nothing. Each item has the memory's columns, `confidence`,
  `locked`, `needs_review`, `conflict_group_id`, `version` and `source_count`. `404` for an unknown character and `422`
  for a `cursor` the server did not give.
- **One memory.** `GET /memories/{id}` adds `sources` (message id, conversation, `seq`, author, the start of the text the
  memory read, and `valid`, false once the message was deleted or shows another variant) and `conflict`, the other
  memories of its conflict group. `POST /memories` takes `{"conversation_id", "content", "kind", "importance"}` and writes
  a lasting, active memory in the conversation's language, `user_confirmed` with confidence 1.0 and no source (`404`,
  `409` for the same content as a memory in use, `422` for text outside 1 to 280 characters); shared memories are not
  written yet. `PATCH` takes `content`, `subject`, `value` and `importance`, answers the memory, and records a revision
  (`409` for a duplicate, `422` for a bad value). `DELETE` answers `204`.
- **Lock and confirm.** `lock` and `unlock` write no revision and keep the version. `confirm` records a revision (actor
  `user`, reason `confirm`) and sets provenance `user_confirmed` and confidence 1.0; confirming a confirmed memory
  changes nothing, and `409` answers a memory that is not active or uncertain.
- **History.** `GET /memories/{id}/revisions` answers `{"items": []}`, newest first: `version`, `actor`, `reason`,
  `created_at` and the text, subject, value, status, provenance, confidence and importance the memory had under that
  version.
- **Episodes.** `GET /episodes` takes `character_id` (required), `conversation_id`, `q` and `status` (`active`, the
  default, or `invalidated`) and answers the newest 200 with `participants`, `sources` and `links` (`direction`,
  `relation`, the other episode's id and title).
- **Chat data.** `summaries` lists every checkpoint in any status with `level`, `from_seq`, `to_seq`, `version`, `status`,
  `text` and `content` (its lists and `source_seqs`). `relationship` answers `written` (false before a run wrote the
  state), `description` (the narrative, or the four bands in words), the narrative, expectations, boundaries, mood, topic,
  threads, goals, story changes, `recent_events`, `bands` and `values`, the four numbers, which a screen shows only as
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
the list of worlds linked to one target (P12.5b).

| Method and path | Purpose |
| --- | --- |
| `GET`, `POST /lore/worlds` | List (`status`, `q`) and create worlds. |
| `GET`, `PUT`, `DELETE /lore/books/{id}` | A world or an own book, with its settings. `DELETE` is for worlds only. |
| `POST /lore/books/{id}/archive`, `/unarchive` | Moves a world out of or back into the active list (P12.5a). An own book is `409`. |
| `GET /characters/{id}/lore` | The character's own book, created empty on first use. |
| `GET`, `POST /lore/books/{id}/entries` | List (`q`, `enabled`) and create entries. |
| `GET`, `PUT`, `DELETE /lore/entries/{id}` | Read, replace, delete an entry. |
| `GET`, `POST /lore/books/{id}/links`, `DELETE /lore/links/{id}` | The characters, scenarios and conversations a world is linked to. |
| `GET /lore/links` | The worlds linked to one target: `character_id`, `scenario_id` or `conversation_id` (exactly one), each link with the world's `book_name` and `book_status` (P12.5b). |
| `POST /lore/books/{id}/match` | Runs the matcher on `{"text", "language"}`, with no model, and answers each entry with its matched key or the reason it stayed inactive. |
| `POST /lore/worlds/import` | Imports a `lorebook_v3` file as a new world, with a report. |
| `GET /lore/books/{id}/export` | Exports the book as `lorebook_v3`. |

- Entries and book names pass the content guard (`422 CONTENT_POLICY_BLOCKED`). A key with no stem after stop-word
  removal is `422 VALIDATION_ERROR` naming the key.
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
    an archived world keeps reaching its targets. A removed link leaves the list at once and the target's next reply
    does not read the world.
  - `q` keeps the worlds whose name or description, or the entries whose title, content, keys or note, contain every
    word of it, ignoring case and accents.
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
- Saving a card import (`POST /characters` with `import_id`) also writes the card's `character_book` as the
  character's own book, and the import answer's `report` has a `lore` object of the same form when the card has one.
- `POST /conversations` with a `scenario_id` copies the scenario's links into the new conversation (one link to each
  world); a later change to the scenario's links does not reach it.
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
| `PATCH /settings/models` | Changes the active profiles, the quality preset and runtime values. A text profile change is applied at the next load, or at once through `/settings/models/apply`. Refused with `MODEL_PROFILE_UNAVAILABLE`. |
| `POST /settings/models/apply` | Reloads the text model with the current launch file. Waits for the running reply. Returns `202` with the job identifier. |
| `POST /settings/models/custom` | Body `{"kind": "text", "file": "name.gguf", "template": "mistral_v3_tekken"}`; `template` is `gemma4`, `mistral_v3_tekken` or `chatml`. The file must already be in its models folder. Starts the hash job and returns `202`. |
| `DELETE /settings/models/custom/{id}` | Removes the registration, never the file. Refused with `CONFLICT` while the profile is active. |
| `POST /backups`, `GET /backups` | Create and list. Restore is `scripts\lyrveil.cmd restore`, because it stops services. |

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

- `GET /settings/models` answers `{"tier", "active": {"text", "image"}, "text", "image", "local_files", "launch"}`.
  Each profile has `id`, `display_name`, `file`, `bytes`, `license`, `license_url` (null for a custom one),
  `min_tier`, `custom`, `state` and `download_command` (null when the file is verified, and for a custom profile); a
  text profile adds `template`, `selectable` (runs on the tier and verified) and `quality_evidence`, and a custom one
  `sha256`. `active.image` is the default of the tier. `local_files` lists `{"kind", "file", "bytes"}` for the
  unregistered files that registration would accept. `launch` holds the launch file's known keys, or null.
- `PATCH /settings/models` takes only `{"llm_profile_id"}`; another key is `422`. It answers like `GET`, or `409
  MODEL_PROFILE_UNAVAILABLE` with an Italian `detail` that names the download command, the tier or the import command.
- `POST /settings/models/apply` and `POST /settings/models/custom` answer `202` with `{"id", "kind", "status",
  "queue_position"}` of the `maintenance` job, the one already queued when the same request waits. Apply answers `409
  MODEL_PROFILE_UNAVAILABLE` when the launch file's model is missing. Registration answers `422 VALIDATION_ERROR` for
  a name outside the pattern, another extension, a link, a folder or a missing or unexpected `template`, `404` for a
  file not in its folder, and `409 CONFLICT` for a catalog file, a file already registered at its size, or the active
  profile's file. The result of the hash job is `{"profile_id", "kind", "bytes", "sha256"}`, and that of the reload
  `{"profile_id", "model_file"}`.
- `DELETE /settings/models/custom/{id}` answers `204`, `404` or `409 CONFLICT`.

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
  regeneration, whose message shows the variant before it again;
- a running job whose stage needs the GPU stays `running` with `cancel_requested` true. The worker stops it: a reply
  ends `interrupted` with the text shown so far (`typing.stopped`, `message.completed`), an image loses its placeholder
  (`message.deleted`). `GET /jobs/{id}` then reads `cancelled`.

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
| `typing.started`, `typing.stopped` | `conversation_id`, `character_id` | Real generation start and end. |
| `message.created` | `message` | New message or placeholder. |
| `message.delta` | `message_id`, `variant_id`, `offset`, `text` | Streaming text, after the [reply normalizer](consistency-engine.md#reply-normalization). |
| `message.restarted` | `message_id`, `variant_id`, `check` | A [corrected check](consistency-engine.md#corrected) stopped the reply. The client clears the streamed text, and new deltas start again from offset 0. |
| `message.completed` | `message` | Reply finished. |
| `message.failed` | `message_id`, `error_code` | Reply failed. |
| `message.updated`, `message.deleted` | `message` or `message_id` | Edit, variant change, deletion. Since P06.3 the backend publishes `message.deleted` with `message_id` for the placeholder of a cancelled job, and `message.updated` for a cancelled regeneration. |
| `message.read` | `conversation_id`, `up_to_seq` | Simulated read state. |
| `conversation.updated` | Chat list row | Any list-visible change. |
| `image.progress` | `job_id`, `message_id`, `phase`, `value`, `max` | Prompt, waiting, loading, sampling, saving. |
| `image.completed` | `image`, `message_id` | File stored and linked. |
| `image.proposed` | `proposal` | Contextual proposal ready. |
| `memory.updated` | `memory_id`, `action` | Memory changed. |
| `memory.conflict` | `memory_id`, `conversation_id` | Needs review. Since P04.2b, published after an extraction run that stored an uncertain memory of importance at least 3, with the new memory's id. |
| `notification.created` | `notification` | In-app notification. Since P07.5, published for a delivered proactive message and for the `missed_events` notice of the startup step. |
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
and the next start is usually not published. No screen shows the label yet.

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
