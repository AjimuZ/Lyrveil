# Configuration

Status: accepted (2026-11-01), revised 2026-11-05 for model profiles and operation from Windows. Implementation: the backend's reading of the deployment settings is delivered (P01.3a), and so is the creation of `.env` by `setup.cmd` (P01.6a). Reconciled on 2026-11-09: the text launch file and the model settings are delivered too (P02, P06.6), as are the `application_settings` keys that the sections below mark as delivered. The keys they mark as not read or written (those of the missing General settings screen) are not delivered.

Configuration has three levels:

| Level | Where | Changed by | Applied |
| --- | --- | --- | --- |
| Deployment | `.env` | Editing the file, then `.\restart.cmd` | At container start |
| Runtime launch | `runtime/*.env` in the data volume | Model settings screen | At next runtime load |
| Application | `application_settings` table | Settings screens or API | At once, unless stated |

## Deployment settings

`setup.cmd` creates `.env` from `.env.example`, limits its access to the current Windows user, and fills the generated values. It never overwrites an existing `.env`. [`scripts\lyrveil.cmd phone`](operations.md#scriptslyrveilcmd-phone) is the only command that changes one: it writes the three LAN values and the bind address when they are missing, keeps every other line, and keeps the access rights. Today the only value that setup generates is `LYRVEIL_CONTROL_TOKEN`. The file is UTF-8 without BOM, and its ACL has no inherited entry and grants only the current user, set with `icacls` before any content is written ([`setup.cmd`](operations.md#setupcmd)).

| Variable | Default | Description |
| --- | --- | --- |
| `LYRVEIL_BIND_ADDRESS` | `127.0.0.1` | Address of the published port. `0.0.0.0` only together with the LAN access below. |
| `LYRVEIL_LAN_ADDRESS` | empty | This computer's IPv4 address or host name on the home network, such as `home-pc.local`, for paired devices ([ADR 0053](decisions/0053-lan-access-with-a-pairing-key.md)). A host name keeps one URL when the router hands out a new address. Set together with `LYRVEIL_LAN_KEY`. |
| `LYRVEIL_LAN_KEY` | empty | 64 hexadecimal characters; the pairing link is `http://<LAN address>:<port>/api/v1/lan/pair/<key>` ([Security](security.md#access-from-the-home-network)). |
| `LYRVEIL_HTTPS_PORT` | empty | Port of the same LAN address over HTTPS, `4243` by choice, which a phone's browser needs to give the microphone ([ADR 0093](decisions/0093-https-on-the-home-network.md)). Empty means off. Needs the two LAN values, differs from `LYRVEIL_HTTP_PORT`, and cannot be 443 while that one is 80. |
| `LYRVEIL_HTTP_PORT` | `4200` | Published port. The backend accepts only `localhost` and `127.0.0.1` on this port as `Host` and `Origin` ([Security](security.md#local-only-model)). |
| `LYRVEIL_BACKUP_DIR` | Empty, meaning `%USERPROFILE%\Documents\Lyrveil\backups` | Windows folder for exported backups. Read by the scripts only. An absolute folder on a drive, without a comma or a double quote; `%VARIABLES%` are expanded. |
| `LYRVEIL_BACKUP_KEEP` | `14`, also when empty or missing | How many backups that folder keeps, the newest ones; `0` keeps every one, and the highest number is 9999 ([ADR 0102](decisions/0102-a-backup-before-a-migration-and-a-limit-on-the-copies.md)). Read by the scripts only. |
| `LYRVEIL_CONTROL_TOKEN` | Random 32 bytes, hex, set by `setup.cmd` | Bearer token of the control API. |
| `LYRVEIL_TZ` | `Europe/Rome` | Time zone of time context and scheduling. |
| `LYRVEIL_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`. The only variable that Compose passes to the speech service. |
| `LYRVEIL_ALLOW_LOW_MEMORY` | `false` | Turns the memory failure in preflight into a warning. Unsupported. |
| `LYRVEIL_MODEL_LICENSES_ACCEPTED` | `false` | Set by `setup.cmd` after the user accepts the model licenses. |

The backend reads these variables once at startup, in `backend/src/lyrveil/settings.py`, and ignores `LYRVEIL_BACKUP_DIR` and `LYRVEIL_BACKUP_KEEP`. `LYRVEIL_CONTROL_TOKEN` is required and must be 64 hexadecimal characters, so the placeholder of `.env.example` is refused. A missing or invalid value stops the backend with exit status 78 and a message that names the variable without its value.

Changing `LYRVEIL_BACKUP_DIR` does not move existing backups. Live data and models are in the Docker volumes
`lyrveil-data` and `lyrveil-models`, which have no setting ([ADR 0029](decisions/0029-windows-operation-with-docker-volumes.md)).

Model files are not deployment settings. The active profiles are application settings, and the text model's file reaches
its container through the launch file ([Model catalog](models.md#selecting-a-profile)).

## Launch files

The backend writes these two files: the text runtime's from the model settings, the image runtime's with its defaults. They are mounted read-only at `/run/lyrveil/` and read by the entrypoints when a container starts. Containers therefore never need recreating when a setting changes.

Only known keys with validated values are read. The entrypoint does not `source` the file, because that would execute content. It reads `KEY=VALUE` lines, skips blank lines and lines starting with `#`, and checks each value against a pattern. A missing file, an unknown, missing or repeated key, an invalid value or, for the text runtime, a missing model file makes the container exit with status 78, which the orchestrator reports as a configuration error. The text runtime's entrypoint (P02.1) requires every key of its table; the message names the key, never the value. The image runtime's entrypoint lets only `FAST_DISK` be missing.

`runtime/llm-launch.env` in the data volume:

| Key | Default | Allowed |
| --- | --- | --- |
| `MODEL_PROFILE` | Default text profile of the tier | A catalog identifier or `custom-<12 hex>` |
| `MODEL_FILE` | File of that profile | `^[A-Za-z0-9._-]{1,128}\.gguf$`. The file must exist under `/models/llm/` |
| `CONTEXT_SIZE` | From the profile: `12288` for both catalog profiles | `4096`, `6144`, `8192`, `12288`, `16384`, `24576` |
| `GPU_LAYERS` | `-1` | `-1` to `99` |
| `BATCH_SIZE` | `512` | `128`, `256`, `512`, `1024`, `2048` |
| `MOE_CPU_LAYERS` | `0`, meaning AutoFit decides | `0` to `99`. Above 0 adds `--moecpu` |
| `USE_MMAP` | `0` | `0`, `1`. `1` adds `--usemmap`. P02 decides per profile ([ADR 0030](decisions/0030-koboldcpp-efficiency-levers.md)) |
| `KV_QUANT` | `f16` | `f16`, `q8_0`. Passed as `--quantkv` |
| `SWA_PADDING` | `0` | `0`, `1024`, `2048`. Above 0 adds `--swapadding`. `gemma4` profiles only, so `0` for every catalog profile since [ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md) ([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)) |
| `SMART_CACHE` | `0` | `0`, `2`. Above 0 adds `--smartcache`. Target tier only. P04 decides per profile |
| `LEVEL` | `A` | `A`, `B`, `C`, `CUSTOM`. See [launch levels](gpu-orchestration.md#load-failures-and-launch-levels) |

Since P06.4 the backend lowers the level after an out of memory of the text runtime: it rewrites `CONTEXT_SIZE`,
`BATCH_SIZE`, `GPU_LAYERS` and `LEVEL` in place, keeps every other line, and adds a comment line that names the
orchestrator event it answered. It changes nothing at level `C` or `CUSTOM`, for a profile outside the catalog, or when
the file is missing.

Since P06.6a the backend writes the whole file (`lyrveil/orchestration/launch_file.py`): at a text profile change, and at
a start that finds no file, for the active profile. It writes every key of the table, in its order, at level `A`, after
a comment line naming the profile, and replaces the old file in one rename with its permissions (`0644` for a new one).
A custom profile gets the values of the reduced-tier catalog profile of its family ([Model
catalog](models.md#delivered-in-p066a)).

`runtime/image-launch.env` in the data volume:

| Key | Default | Allowed |
| --- | --- | --- |
| `RESERVE_VRAM_GB` | `1.5` | `0` to `4`, step `0.5` |
| `FAST_DISK` | `0`, also when the key is missing | `0`, `1`. `1` adds `--fast-disk` ([Runtime contracts](runtime-contracts.md#flags-1)) |

`FAST_DISK` came with P27.5. A file written before it has no such line and stays valid. It is off until the
[measurement](verification/2026-12-24-quantized-models.md#how-to-measure) of T-GPU-06 says that it helps on this computer.
No screen changes the two values. To change one, write the whole file. The image runtime reads it the next time it
starts, for the next picture after a reply. In PowerShell, with Lyrveil on:

```powershell
docker exec lyrveil-backend sh -c "printf 'RESERVE_VRAM_GB=1.5\nFAST_DISK=1\n' > /data/runtime/image-launch.env"
```

The same line with `FAST_DISK=0` goes back.

Since 2026-12-15 the backend writes this file at startup when it is missing or unreadable (`ensure_image_launch_file`
in `lyrveil/orchestration/launch_file.py`, [ADR 0056](decisions/0056-start-the-orchestrator-and-write-the-image-launch-file.md)): the defaults above after a comment line, in one rename,
`0644` for a new file. It keeps a readable file as it is, so a value written by hand stays, and it writes the file even
when the model catalog does not load. The file names no checkpoint: each workflow names the active image profile's,
which ComfyUI loads on demand, so an image profile change does not rewrite it. Before, only the `gpu` level wrote the
file, into its own test volume, so on a new installation the image runtime exited with status 78 and every image job
failed with `IMAGE_LOAD_FAILED`.

## Application settings

Values are validated against a Pydantic model. `PATCH /settings` rejects unknown keys.

### General

| Key | Default | Range |
| --- | --- | --- |
| `ui.language` | `it` | `it` |
| `characters.default_language` | `it` | `it`, `en`, `fr`, `de`, `es` |
| `app.first_start_notice_seen` | `false` | Boolean |
| `app.diagnostic_mode` | `false` | Boolean. Turns on the Memory Studio's Diagnostica tab and keeps the prompt text of replies built while it is on |
| `chat.real_time` | `true` | Boolean. Characters live in real time: prompts carry the date, the part of the day and a line asking for actions that fit the hour; off leaves every time line out ([ADR 0061](decisions/0061-real-time-on-by-default.md)) |

Version 1.1 (P11, [ADR 0048](decisions/0048-user-personas.md)): the former keys `user.display_name` (default `Utente`, 1 to 40 characters) and `user.grammatical_gender` (default `non_indicato`; `femminile`, `maschile` or `non_indicato`, [ADR 0033](decisions/0033-card-fields-for-a-model-independent-voice.md)) became the name and gender of the default persona. Delivered in P11.1a: migration `0020` creates that persona from the two rows, or from those defaults when a row is missing or out of range, and deletes the two keys ([Data model](data-model.md#p11-user-personas)). Delivered in P11.2: every prompt reads the conversation's own persona, so nothing reads the two keys or their defaults any more ([Prompting](prompting.md#blocks-10-to-12)). **Le tue persone** takes their place: the main navigation linked to it from P11.4 to P13.5, the settings hub shows the default persona and links to it since P13.5, and since P13.6 it is reached only from **Impostazioni**.

Delivered so far: `app.diagnostic_mode`, since ADR 0061 `chat.real_time`, and since ADR 0086 the two
[proactive](#proactive) keys, through `GET` and `PATCH /settings`
([API](api.md#messages)), read from `application_settings` on every use and applied at once. A missing row means the
default. Nothing uses `ui.language`: each browser stores the language of its interface since P14.1
([ADR 0059](decisions/0059-italian-and-english-interface.md)). Since P13.5 the settings hub writes
`app.diagnostic_mode` with its **Modalità diagnostica** switch; since P15.1 its **Tempo reale** switch writes
`chat.real_time`, since P07.7 **Messaggi spontanei** and **Massimo al giorno** write the two proactive keys, and since
P22.3 **Foto su richiesta** writes `images.auto_detect_requests`, and since P30 **Foto proposte dal personaggio** writes
`images.contextual_enabled`. The other keys are planned with their screens.

### Voice

| Key | Default | Range |
| --- | --- | --- |
| `voice.enabled` | `true` | Boolean. Whether the user can send voice messages, and since P24.7 whether the characters can too. Without the speech models the chat shows no microphone and every reply is written, so the switch starts on |
| `voice.replies` | `mirror` | `never`, `mirror`, `sometimes`: when a character answers with its own voice. `mirror` answers so after a voice message of the user or when a message asks for one in words ([ADR 0114](decisions/0114-a-voice-message-asked-for-in-words.md)), `sometimes` also now and then |

Since P24.4 `GET` and `PATCH /settings` read and write both
([ADR 0094](decisions/0094-voice-notes-in-the-chat.md)). Since P24.7 every reply reads `voice.replies`
([ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). Since P24.9 **Messaggi vocali** in
**Impostazioni** changes both. A chat can choose for itself with `conversations.voice_replies` ([Data
model](data-model.md#conversations)).

### Models

| Key | Default | Range |
| --- | --- | --- |
| `llm.profile_id` | `rocinante-x-12b` on both tiers ([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)). Set by `setup.cmd` | A text profile allowed on the machine's tier |
| `images.profile_id` | `noobai-xl-1.1` | An anime image profile: the one of the anime characters |
| `images.realistic_profile_id` | `juggernaut-xl-ragnarok` | A realistic image profile: the one of the realistic characters |
| `images.quality` | `alta` | `alta`, `rapida` |
| `models.custom` | Empty list | Registered [custom profiles](models.md#custom-profiles): identifier, kind, file, size, SHA-256, template family or image style |
| `models.accepted_licenses` | Empty list | Written by the app, not a choice: for each profile whose license the user accepted before a download, the profile, the license, its link and the day ([ADR 0107](decisions/0107-download-models-from-the-app.md)) |

Delivered in P06.6a: `llm.profile_id`, written by `PATCH /settings/models` (a missing row, or one naming no known
profile, means the default of the tier; `setup.cmd` does not write it yet), and `models.custom`, written by the
registration job and `DELETE /settings/models/custom/{id}` ([Model catalog](models.md#delivered-in-p066a)).
Delivered in P22.2: `images.profile_id` and `images.quality`, written by the same `PATCH /settings/models` and read when
an image starts ([ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md)). Delivered in P26.4:
`images.realistic_profile_id`, in the same way ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)).
`PATCH /settings` accepts none of these keys.

### Text generation

Defaults come from the active profile's [sampler preset](prompting.md#sampler-presets). Values below are for the
`nemo` preset of both catalog profiles, which the `generic` preset of custom profiles shares. A changed value is
stored for the active profile only.

| Key | Default | Range |
| --- | --- | --- |
| `llm.temperature` | 0.8 | 0 to 2 |
| `llm.top_p` | 0.95 | 0 to 1 |
| `llm.top_k` | 0 | 0 to 200 |
| `llm.min_p` | 0.05 | 0 to 1 |
| `llm.rep_pen` | 1.05 | 1 to 1.5 |
| `llm.rep_pen_range` | 512 | 0 to 4096 |
| `llm.dry_multiplier` | 0.8 | 0 to 4 |
| `llm.dry_base` | 1.75 | 1 to 4 |
| `llm.dry_allowed_length` | 2 | 1 to 20 |
| `llm.dry_penalty_last_n` | 320 | 0 to 4096 |
| `llm.max_length` | 400 | 60 to 400. Ceiling of every [length band](prompting.md#length-bands). The reply reserve follows the character's band |

### Memory and context

Listed in [Memory engine](memory-engine.md#settings).

### Images

Defaults come from the image profile's preset. The table gives those of the anime presets; the realistic profiles have
30 steps, CFG 5, `dpmpp_2m_sde`, `karras`, and 15 steps at 0.33 in the second pass
([ADR 0105](decisions/0105-the-words-of-a-photograph.md)). A changed value is stored for the active profile only.

| Key | Default | Range |
| --- | --- | --- |
| `images.steps` | 28 | 10 to 50 |
| `images.cfg` | 5.5 | 2 to 12. Under 2 the negative prompt, and the safety negative in it, does not work ([ADR 0103](decisions/0103-nothing-switches-off-an-image-safeguard.md)) |
| `images.sampler` | `euler_ancestral` | Allowlist |
| `images.scheduler` | `normal` | `normal`, `karras` |
| `images.clip_skip` | 2 | 1, 2 |
| `images.hires_scale` | 1.5 | 1.25 to 1.5 |
| `images.hires_denoise` | 0.45 | 0.3 to 0.6 |
| `images.hires_steps` | 14 | 8 to 30 |
| `images.auto_detect_requests` | `true` | Boolean |
| `images.contextual_enabled` | `false` | Boolean |
| `images.proposal_min_messages` | 20 | 5 to 200 |
| `images.max_wait_seconds` | 60 | 0 to 600 |
| `images.max_in_a_row` | 4 | 1 to 20 |

Since P05.5a the backend reads `images.auto_detect_requests` and `images.contextual_enabled` from `application_settings`
(a key with no row holds its default). `PATCH /settings` changes the first since P22.3 and the second since P30
([ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)). `images.proposal_min_messages` is a constant of the
code, 20 (`DEFAULT_MIN_MESSAGES` in `backend/src/lyrveil/domain/image_proposals.py`), not yet read from a setting: the
messages between two questions of [contextual mode](image-generation.md#contextual-mode). `images.steps` and
`images.cfg` bound the `steps` and `cfg` of an explicit image request, whose values replace the settings' for that
image. Since P06.3 the job worker applies `images.max_wait_seconds` and `images.max_in_a_row` with their defaults, 60
and 4 (`SchedulingRules` in `backend/src/lyrveil/jobs/selection.py`); neither is read from `application_settings` yet.

### GPU and jobs

Listed in [GPU orchestration](gpu-orchestration.md#timeouts), plus the following. The text model's VRAM thresholds
belong to its profile in the [catalog](models.md#catalog-file).

| Key | Default | Range |
| --- | --- | --- |
| `vram.required_image_mib` | 6500 | 1000 to 24000 |
| `vram.wait_seconds` | 120 | 0 to 3600 |
| `jobs.background_idle_seconds` | 20 | 0 to 600 |
| `jobs.priority.<kind>` | See [priorities](gpu-orchestration.md#job-kinds-and-priorities) | 0 to 100 |

The backend sends the settings the orchestrator needs when it connects.

Delivered in P06.2, as defaults only: no key of this table is read from `application_settings` yet, and the backend
sends none to the orchestrator. `JobScheduler` waits 120 s, the default of `vram.wait_seconds`, for a load held back
for VRAM. The orchestrator requires 6500 MiB free for images, the default of `vram.required_image_mib`, and 6000 MiB
for text, the smallest `vram_required_mib` of the catalog, whichever profile is active
([Verifying GPU release](gpu-orchestration.md#verifying-gpu-release)). Since P06.3 the job worker waits for 20 s of user
idleness, the default of `jobs.background_idle_seconds`, before soft and background work runs
([Selection](gpu-orchestration.md#selection)); it is not read from `application_settings` either.

Since P06.5 `application_settings` also holds `jobs.paused`, which is not a setting: `python -m lyrveil.cli drain` sets
it to `true` before a shutdown, the job worker starts nothing while it is, and every backend start sets it back to
`false` ([Safe shutdown](gpu-orchestration.md#safe-shutdown)). `PATCH /settings` does not accept it.

### Proactive

Listed in [Scheduler](scheduler.md#per-conversation-settings). Since P07.1 the backend reads `proactive.enabled` (default
`false`) and `proactive.max_per_day_global` (default 6, valid 1 to 24; any other value gives 6) from
`application_settings`. Since P07.7 `PATCH /settings` changes both, and a value out of range is refused
([ADR 0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md)).

## Example `.env`

```dotenv
LYRVEIL_BIND_ADDRESS=127.0.0.1
LYRVEIL_HTTP_PORT=4200
LYRVEIL_BACKUP_DIR=
LYRVEIL_BACKUP_KEEP=14
LYRVEIL_CONTROL_TOKEN=generated-by-setup
LYRVEIL_TZ=Europe/Rome
LYRVEIL_LOG_LEVEL=INFO
LYRVEIL_ALLOW_LOW_MEMORY=false
LYRVEIL_MODEL_LICENSES_ACCEPTED=false
```

The repository holds only `.env.example`. A real `.env` is ignored by Git and Docker.
