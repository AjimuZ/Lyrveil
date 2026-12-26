# Runtime contracts

Status: verified at the pinned upstream tags on 2026-11-01 by reading the official
source and API documents. KoboldCpp was verified again at `v1.124.2` on 2026-11-05, with
the facts for the model catalog. KoboldCpp's cache flags, ComfyUI's text encoding and its
perturbed-attention node were read on 2026-11-06. The speech service was added on 2026-12-24.
Both runtimes ran with loaded
models in the `gpu` level on 2026-11-25 and 2026-11-26; what a line below calls an assumption is still one.

Lyrveil calls only what this page lists. To use anything else, verify it at the
pinned tag and add it here in the same commit.

## KoboldCpp v1.124.2

Sources: `koboldcpp.py` and `embd_res/kcpp_docs.embd` at tag `v1.124.1` on 2026-11-01.
`koboldcpp.py` and `kcpp_src/gpttype_adapter.cpp` at tag `v1.124.2` on 2026-11-05: every
flag and endpoint below is still present. The pin moved because the `v1.124.1` release was
withdrawn ([ADR 0028](decisions/0028-koboldcpp-pin-v1-124-2.md)).

### Flags

The image entrypoint launches `/opt/koboldcpp/koboldcpp-launcher`, extracted at build
time with `--unpack`, so each start skips self-extraction. On 2026-11-07 the launcher
unpacked from the pinned asset, run as user 10001 with no GPU, printed `1.124.2` for
`--version`, and its `--help` listed every flag of this table.

| Flag | Value | Purpose |
| --- | --- | --- |
| `--model` | `/models/llm/<MODEL_FILE>` | File of the active [profile](models.md#text-profiles). |
| `--usecuda` | No argument | CUDA acceleration. |
| `--contextsize` | From the profile, 12288 for both Mistral Nemo catalog profiles | Context window. Fallback values in [GPU orchestration](gpu-orchestration.md#load-failures-and-launch-levels). |
| `--gpulayers` | `-1` | Autofit, the upstream default. It adapts when other programs hold VRAM. Without `--moecpu`, the launcher also enables AutoFit with 1024 MB of padding, which places mixture-of-experts weights between GPU and RAM. |
| `--moecpu` | Only when `MOE_CPU_LAYERS` is above 0 | Keeps the expert weights of the first N layers in RAM. It disables AutoFit. Fallback for the mixture-of-experts profiles, see [Memory estimates](models.md#memory-estimates). |
| `--batchsize` | `BATCH_SIZE`, default `512` | Logical batch size, the upstream default. Accepts -1 and powers of two from 16 to 4096. P02 compares up to 2048. |
| `--quantkv` | `KV_QUANT`, default `f16` | KV cache type. Accepts `f16`, `bf16`, `q8_0`, `q5_1`, `q4_0`. Full effect needs Flash Attention, which is on by default at `v1.124.2`. |
| `--usemmap` | Only when `USE_MMAP` is 1 | Loads the model with mmap. Off by default upstream. |
| `--swapadding` | Only when `SWA_PADDING` is above 0 | Extra positions in the sliding-window cache. Upstream: it "affects the rewind limit before reprocessing is forced". Default 0. Serves only a `gemma4` profile, so not passed for the catalog profiles since [ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md) ([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)). |
| `--smartcache` | `SMART_CACHE` slots, only when above 0 | When the cached prompt matches a new prompt by less than 70 %, saves the cached state to RAM and restores a slot that matches by more than 70 %. A value of 2 or more sets the slot count, and no value or 1 gives 5 slots, so Lyrveil never passes 1. Requires fast forwarding, which is on by default. P04 compares 0 and 2 on the target tier. |
| `--host` | `0.0.0.0` | Listens on the internal network only, because no port is published. |
| `--port` | `5001` | Upstream default port. |
| `--skiplauncher` | No argument | Never opens the GUI launcher. |
| `--quiet` | No argument | Hides generation inputs and outputs from logs. **Required for privacy.** |

Flash attention is on by default and needs no flag. These flags are never used:
`--remotetunnel`, `--websearch`, `--admin`, `--admindir`, `--sdmodel`, `--mcpfile`,
`--hordekey`, `--savedatafile`, `--preloadstory`, `--password`. Port isolation makes a
password unnecessary, and a shared secret would add a value to manage.

`--mmproj` is never passed, so no vision encoder is loaded. `--moe-cache-mib` is not passed,
because the source marks it experimental. The batch, KV and mmap levers are measured in P02
([ADR 0030](decisions/0030-koboldcpp-efficiency-levers.md)), and SmartCache in P04
([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)). SWA padding is not applicable to the catalog
profiles since ADR 0045.

`--noswa`, `--nofastforward`, `--noshift` and `--smartcontext` are never passed. `--noswa` keeps a full-size
sliding-window cache for a model that has one, about 2.8 GiB more VRAM for Gemma 4 26B-A4B at 16384 tokens. `--nofastforward` would
reprocess every prompt. `--smartcontext` is described upstream as outdated.

Source facts used by the design:

- Text model load happens before the HTTP API starts, so a reachable API implies a
  loaded model.
- A failed text model load exits with status 3 and the message `Could not load text model`.
- The prompt text is tokenized with `common_tokenize(ctx, text, add_bos, true)`. The last
  argument parses special tokens, so control tokens written in the prompt, such as
  `<|turn>` or `[INST]`, become the real tokens. BOS is added by the runtime, so prompts
  never contain it.
- Fast forwarding reuses the longest common prefix of the new prompt and the cached one.
- SWA turns on by itself for models that support it, such as Gemma 4, and context shifting
  is then off. The startup log says so.
- When the reuse point lies before what the sliding-window cache still holds, the runtime
  replays twice the window of cached tokens before that point (2,048 for Gemma 4) instead of
  the whole prompt. The source calls this recovery approximate, and the startup message warns
  that it can degrade recall with fast forwarding. If the cache cannot be rewound at all, the
  full prompt is processed.

### Endpoints

| Method and path | Use | Contract |
| --- | --- | --- |
| `GET /api/v1/model` | Readiness and identity | `{"result": "koboldcpp/<model name>"}` |
| `GET /api/extra/version` | Version check | Holds the string fields `result` and `version`. `version` must match the pinned release. |
| `GET /api/extra/true_max_context_length` | Real context size | Used to size budgets after a fallback. |
| `GET /api/extra/perf` | Monitoring | Includes `last_process`, `last_eval`, `last_token_count`, `stop_reason`, `queue`, `idle`, `uptime`. Observed in T-GPU-04 (2026-11-25): `last_eval` behaves as milliseconds per generated token, not seconds (inferred from the stream timing, not read in the source); `stop_reason` was 1 for the end token, 2 for a stop sequence and 0 for `length` and for an aborted generation. |
| `POST /api/extra/tokencount` | Tokenizer | Request `{"prompt": "...", "special": false}`. Response `{"value": N, "ids": [...], "prompt": "..."}`. `special` defaults to true and adds BOS. |
| `POST /api/extra/generate/stream` | Streaming reply | Takes `GenerationInput`. SSE with `event: message` and JSON `data` holding `token` and `finish_reason`. `finish_reason` is null until the last event, which has an empty `token` and `stop`, `length` or `error`. The server then closes the connection. There is no `[DONE]`. |
| `POST /api/v1/generate` | Structured tasks | Takes `GenerationInput`. Response `{"results": [{"text": "..."}]}`. |
| `POST /api/extra/abort` | Cancel, preempt | Request `{"genkey": "..."}`. Response `{"success": "true", "done": "true"}`. Upstream states that it does not work with several queued requests. The lease guarantees one request at a time. Observed in T-GPU-04 (2026-11-25): the aborted stream closed within 0.4 s with `finish_reason` `length`. |

### GenerationInput fields used

| Field | Notes |
| --- | --- |
| `prompt` | Assembled by Lyrveil. |
| `max_context_length`, `max_length` | Set on every request. |
| `temperature`, `top_p`, `top_k`, `min_p` | Sampler values. |
| `rep_pen`, `rep_pen_range` | Repetition penalty. |
| `dry_multiplier`, `dry_base`, `dry_allowed_length`, `dry_penalty_last_n`, `dry_sequence_breakers` | DRY. Upstream defaults: 0.0, 1.75, 2, 320, empty. Multiplier 0 disables it. |
| `stop_sequence`, `trim_stop` | Text-level stops. `trim_stop` defaults to true. |
| `grammar` | GBNF string for structured output. `grammar_retain_state` stays false. |
| `genkey` | Unique per job. Needed for abort. |
| `sampler_seed` | Integer from 1 to 999999. Only in reproducible tests. |

`sampler_order` is left unset, so the upstream default applies. `json_schema` is not
part of `GenerationInput`. Lyrveil uses `grammar`.

## Text model facts

Read on 2026-11-05 unless stated. Memory and speed figures per profile are in
[Model catalog](models.md#memory-estimates).

### Gemma 4: the `gemma4` family

The profiles `gemma-4-26b-a4b`, `gemma-4-12b` and `orion-26b-a4b` left the catalog on 2026-11-25
([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)). These facts stay because the `gemma4` formatter
serves custom profiles of that family.

| Fact | Value | Source |
| --- | --- | --- |
| Architecture | 26B-A4B: 30 layers, 128 experts, 8 active per token. 12B: 48 dense layers. Sliding window of 1024 tokens with periodic global layers | `config.json` of `google/gemma-4-26B-A4B-it` and `google/gemma-4-12B-it` |
| Chat template | `<\|turn>system\n…<turn\|>\n<\|turn>user\n…<turn\|>\n<\|turn>model\n`. With thinking off, the generation prompt ends with `<\|channel>thought\n<channel\|>` | Official `chat_template.jinja`, rendered in a sandbox. The GGUF templates of the 12B file and of Orion render the same text |
| Control tokens | `<\|turn>` 105, `<turn\|>` 106, `<\|channel>` 100, `<channel\|>` 101, `<\|think\|>` 98, all special | `tokenizer.json` |
| BOS, end tokens | `<bos>`. `generation_config.json` lists 1, 106 and 50 as end tokens | `tokenizer_config.json`, `generation_config.json` |
| Sampling advice | `temperature` 1.0, `top_p` 0.95, `top_k` 64 for all uses | Model card |
| Languages | More than 35 supported, more than 140 in pre-training. Italian is not named | Model card |
| Orion's template | "Gemma 4 31B template, thinking or non-thinking" | Orion card |

### Mistral v3 Tekken: `rocinante-x-12b`, the default text profile

| Fact | Value | Source |
| --- | --- | --- |
| Base | Mistral Nemo Instruct 2407, 40 layers, 8 key-value heads of size 128 | Model card, GGUF metadata |
| Template | `[INST]U1[/INST]A1</s>[INST]SYS\n\nU2[/INST]`. The system text joins the last user turn. No `[SYSTEM_PROMPT]` | Card, and the template in the GGUF rendered in a sandbox |
| Control tokens | `<s>` 1, `</s>` 2, `[INST]` 3, `[/INST]` 4, all special | `tokenizer_config.json` |

### ChatML: `rocinante-12b-v1.1`

Read on 2026-11-01.

| Fact | Value | Source |
| --- | --- | --- |
| Base | Mistral Nemo Base 2407: `MistralForCausalLM`, 40 layers, hidden size 5120, head dim 128, 8 key-value heads | `config.json` of the original model |
| Chat template in the GGUF | None | Hugging Face GGUF metadata |
| Formats listed by the author | ChatML for roleplay, Alpaca for story, Mistral | Original model card |
| `<\|im_start\|>`, `<\|im_end\|>` as special tokens | No. Absent from the 1000 entries of `added_tokens_decoder` | `tokenizer_config.json` |
| BOS, EOS | `<s>`, `</s>`. `add_bos_token` is true | `tokenizer_config.json` |
| Author's sampler advice | Use DRY. Temperature 0.7 is calmer, 1.2 is more intense | Original model card |
| Italian | Listed for the base model. Not stated for this finetune | Model cards |

ChatML markers are ordinary text in this model. Lyrveil writes them into the prompt and
stops on them with text-level stop sequences
([ADR 0025](decisions/0025-prompt-templates-per-model-family.md)).

## ComfyUI v0.43.0

Sources: `comfy/cli_args.py`, `nodes.py`, `README.md`,
`script_examples/websockets_api_example.py` at tag `v0.43.0`, and
`docs.comfy.org/development/comfyui-server`.

### Flags

| Flag | Value | Purpose |
| --- | --- | --- |
| `--listen` | `0.0.0.0` | Internal network only. |
| `--port` | `8188` | Upstream default. |
| `--disable-auto-launch` | No argument | No browser. |
| `--offline` | No argument | Disables partner nodes and blocks frontend Internet access through a restrictive CSP. |
| `--disable-all-custom-nodes` | No argument | Prevents loading any custom node. |
| `--disable-metadata` | No argument | Keeps prompts out of the PNG. Lyrveil stores metadata in the database. |
| `--preview-method` | `none` | No latent previews. |
| `--output-directory`, `--input-directory`, `--temp-directory`, `--user-directory` | `/tmp/comfy/...` | All in tmpfs, so ComfyUI keeps no state. |
| `--reserve-vram` | `1.5` | Leaves VRAM to the desktop. The idle reference machine uses 1489 MiB. |
| `--fast-disk` | No argument, only when `FAST_DISK` is `1` | Reads the weights that fit on the GPU from the mapped file, without a pinned copy of them in RAM. |
| `--log-stdout` | No argument | Docker collects logs from stdout. |

`--fast-disk` was read on 2026-12-25 in `comfy/cli_args.py`, `comfy/storage.py` and `comfy/ops.py` at the pinned commit.
It is not measured here. Without it ComfyUI decides for each model, and says yes only for a disk that Linux names `nvme`
with a fast link. The disk of Docker Desktop is a virtual one, so the answer there is probably no (inferred). The log
says which: `Model storage policy: fast_disk=...`.

Never used: `--enable-manager`, `--enable-assets`, `--multi-user`,
`--enable-cors-header`, `--tls-*`.

On 2026-11-07 the image of P05.1 started with every flag above plus `--cpu`, with no GPU and no network, and
`GET /system_stats` answered with them in `system.argv`
([evidence](verification/2026-11-07-image-runtime.md)). That run loaded no model.

### Model folders

Read in `folder_paths.py` and `nodes.py` at the pinned commit on 2026-12-24.

| Loader input | Folders under `/opt/ComfyUI/models` | Folder of the models volume |
| --- | --- | --- |
| `ckpt_name` | `checkpoints` | `image/checkpoints` |
| `unet_name` | `unet`, `diffusion_models` | `image/diffusion_models` |
| `clip_name` | `text_encoders`, `clip` | `image/text_encoders` |
| `vae_name` | `vae` | `image/vae` |

- The lists include the folders below, and a file there is named with its folder: `<profile>/<file>`.
- A list is read again when the time of a folder that it covered has changed, so a downloaded file appears without a
  restart. It fails when such a folder is gone, so the download tool never deletes the folder of an image profile.

### Endpoints

| Method and path | Use | Contract |
| --- | --- | --- |
| `GET /system_stats` | Readiness, version, VRAM | System information. |
| `POST /prompt` | Submit | Body keys `prompt`, `client_id`, `prompt_id`. Success returns `prompt_id` and `number`. Validation failure returns `error` and `node_errors`. |
| `WS /ws?clientId=<id>` | Progress | See below. Binary frames are previews and are ignored. |
| `GET /history/{prompt_id}` | Outputs | Output nodes list `images` with `filename`, `subfolder`, `type`. |
| `GET /view` | Fetch file | Query `filename`, `subfolder`, `type`. |
| `POST /interrupt` | Cancel | Stops the current execution. |

WebSocket messages used:

| Type | Fields | Meaning for Lyrveil |
| --- | --- | --- |
| `execution_start` | `prompt_id` | Work began. |
| `executing` | `node`, `prompt_id` | Current node. `node` null means finished. Node `1` means the checkpoint loads. |
| `progress` | `node`, `prompt_id`, `value`, `max` | Sampler steps for the progress display. |
| `execution_success` | `prompt_id`, `timestamp` | Success. |
| `execution_error` | `prompt_id`, details | Failure. Text matching `OutOfMemoryError` maps to `IMAGE_OOM`. |
| `execution_interrupted` | `prompt_id`, `node_id`, `node_type`, `executed` | Cancelled. |

`backend/src/lyrveil/runtimes/comfyui.py` implements these calls, delivered in P05.2a
([Backend](backend.md#image-runtime)). It sends `POST /interrupt` with no body. It has run only against `fake_comfy`, so
three readings wait for the GPU suite: the order of `execution_success` and the history entry, which the adapter
tolerates by asking the history again for up to 5 s; the 400 body of a refused workflow; and the out-of-memory text of
`execution_error`, read in `exception_type` and `exception_message`.

### Nodes used

| Class | Inputs |
| --- | --- |
| `CheckpointLoaderSimple` | `ckpt_name` |
| `CLIPSetLastLayer` | `clip`, `stop_at_clip_layer` |
| `CLIPTextEncode` | `clip`, `text` |
| `EmptyLatentImage` | `width`, `height`, `batch_size` |
| `KSampler` | `model`, `positive`, `negative`, `latent_image`, `seed`, `steps`, `cfg`, `sampler_name`, `scheduler`, `denoise` |
| `VAEDecode` | `samples`, `vae` |
| `VAEDecodeTiled` | `samples`, `vae`, `tile_size`, `overlap`, `temporal_size`, `temporal_overlap` |
| `ImageScaleBy` | `image`, `upscale_method` (`lanczos`), `scale_by` |
| `VAEEncode` | `pixels`, `vae` |
| `VAEEncodeTiled` | `pixels`, `vae`, `tile_size`, `overlap`, `temporal_size`, `temporal_overlap` |
| `SaveImage` | `images`, `filename_prefix` |

The three added nodes were checked in `nodes.py` at `v0.43.0` on 2026-11-05. They are core
nodes, so `--disable-all-custom-nodes` does not affect them.

Verified for measurement, not used unless P05 adopts it
([ADR 0036](decisions/0036-structured-image-scenes-and-measured-levers.md)):

| Class | Inputs | Fact |
| --- | --- | --- |
| `PerturbedAttentionGuidance` | `model`, `scale` (default 3.0, 0 to 100) | In `comfy_extras/nodes_pag.py`, loaded by `init_builtin_extra_nodes`, so `--disable-all-custom-nodes` does not affect it. Scale 0 returns the normal result. Otherwise it adds one model evaluation per step |

For a model in three files. The app uses the first three for Anima and all four for Juggernaut Moss
([ADR 0108](decisions/0108-the-second-image-model-of-each-style.md)), and so does the comparison of image models
(T-QLT-12, [ADR 0106](decisions/0106-a-blind-comparison-decides-the-default-image-models.md)). Read on 2026-12-24 in the
sources at the pinned commit, not run. The name of a file holds its folder, as in `anima-aesthetic-v1.1/<file>`, because
ComfyUI lists the folders of `models/` with everything under them:

| Class | Inputs | Fact |
| --- | --- | --- |
| `UNETLoader` | `unet_name`, `weight_dtype` (`default`) | In `nodes.py`. Reads `models/diffusion_models`. Anima and Juggernaut Moss are recognized from the file, each with its own shift, 3 and 5 |
| `CLIPLoader` | `clip_name`, `type`, `device` (`default`) | In `nodes.py`. Reads `models/text_encoders`. `type` is `moss_image` for Juggernaut Moss and `stable_diffusion` for Anima, whose encoder is recognized from the file |
| `VAELoader` | `vae_name` | In `nodes.py`. Reads `models/vae` |
| `EmptyFlux2LatentImage` | `width`, `height` (multiples of 16), `batch_size` | In `comfy_extras/nodes_flux.py`, loaded like the node above. The latent of Juggernaut Moss: 128 channels at one sixteenth of the size |

### Text encoding

Read in `comfy/sd1_clip.py` and `comfy/sdxl_clip.py` at `v0.43.0` on 2026-11-06. These facts shape the
[prompt builder](image-generation.md#caps-and-prompt-chunks) and its [sanitizer](image-generation.md#sanitizer).

| Fact | Detail |
| --- | --- |
| Weights | `(text)` multiplies the weight by 1.1, and `(text:1.5)` sets it. Parentheses nest |
| Escapes | `\(` and `\)` are literal parentheses |
| Embeddings | A word starting with `embedding:` loads a file from the embeddings folder. A missing file logs `warning, embedding:<name> does not exist, ignoring` |
| Chunks | Tokens are grouped in chunks of 77: start token, 75 tokens, end token. A group of 8 or more tokens can be split at the boundary. A shorter one moves whole to the next chunk |
| Concatenation | Each chunk is encoded, and the results are concatenated along the token axis |
| Pooled vector | Comes from the first chunk only. SDXL uses it as global conditioning |

## Image model facts

The facts about Illustrious are those of the family that NoobAI-XL and most anime checkpoints come from. Its own
checkpoints left the catalog, and the `illustrious` preset of custom anime checkpoints follows them.

| Fact | Value | Source |
| --- | --- | --- |
| Illustrious XL v1.0 resolution | Native 1536x1536. Handles 512x512 to 1536x1536 and sizes like 1248x1824 | Model card |
| Illustrious prompt style | Natural language, Danbooru-style tags, or both | Model card |
| Illustrious sampler, steps, CFG | Not stated by any OnomaAI card or by the official user guide page | Model cards, `illustrious-xl.ai/updates/21` |
| Community guidance for Illustrious | Euler a, 20 to 28 steps, CFG 3 to 7, CLIP skip 2. Not official | Third-party guides, see [Image generation](image-generation.md#default-parameters) |
| Illustrious caption order | Count, character, rating, general tags, artist, quality, year: quality and year tags last. Quality tags by percentile, `worst quality` to `masterpiece`; year tags `oldest` to `newest`; rating `general` to `explicit`. The report measures nothing about where quality tags work best | Illustrious technical report, arXiv 2409.19946v1, section 3.1.2 and appendix B.2, read 2026-12-09 |
| NoobAI-XL 1.1 settings | CFG 5 to 6, 25 to 30 steps, Euler a. Total area about 1024x1024, best chosen from 768x1344, 832x1216, 896x1152, 1024x1024, 1152x896, 1216x832 and 1344x768. Positive starts with `masterpiece, best quality, newest, absurdres, highres, safe` | Model card, sizes read again 2026-11-06 |
| NoobAI-XL 1.1 caption order | Subject count (`1girl`, `1boy`, `1other`), character, series, artists, special tags, general tags, other tags. Quality tags by popularity percentile, date tags `old` to `newest` | Model card, read 2026-11-06 |
| LoRA and ControlNet | Modules trained on Illustrious v0.1 are stated to work with v1.0 | Model card |

## Speech service

Lyrveil's own container for the two speech models, on the CPU
([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)), and since P29.4 for the model that reads
a picture ([ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)). It serves HTTP on port 8200 of the
internal network and its code is in `speech/`. This part is the contract, and `speech/tests/unit/test_contract_page.py`
compares the service with its tables. The tests of the speech passed on 2026-12-25 without a model; with one it has not
run yet. What concerns pictures is written and has not run at all. The backend's client is described in
[Backend](backend.md#speech-runtime), and its tests compare the client and the fake service with the same tables.

### Speech endpoints

| Method and path | Use | Contract |
| --- | --- | --- |
| `GET /health` | Readiness, and which models are there | Always 200: `{"status": "ok", "transcription": "ready", "speech": "missing", "look": "missing"}`. `look` is the model of `POST /v1/look`. `ready` means that every file of the [speech profile](models.md#speech-profiles) or of the [vision profile](models.md#vision-profile) is there with the catalog's exact size. It loads nothing, and it answers while a model loads. |
| `POST /v1/transcribe?language=<code>` | A recording into its text | `language` is `it` or `en`. The body is a WAV: 16-bit mono samples at 16 kHz, uncompressed, from 1 to 180 seconds, at most 6,000,000 bytes. Response `{"text": "...", "speech_ms": N, "truncated": false}`. |
| `POST /v1/speak` | A text into a voice | The body is the JSON object below. Response `audio/wav`: 16-bit mono samples at 44.1 kHz. |
| `POST /v1/look` | A picture into scores | The body is `application/octet-stream`, exactly 602,112 bytes: the pixels of one picture of 448 x 448, rows from the top, each pixel as blue, green and red from 0 to 255. Response `application/octet-stream`: the outputs of the model in its own order, as little-endian 32-bit floats. The model of the catalog gives 10,861, so 43,444 bytes. |

`speech_ms` is how much of the recording stood out from its quiet. When that is less than 250 ms, the recording counts as
silence: the answer has an empty text and `speech_ms` 0, and the model never hears it. `truncated` is true when the text lacks
some of the recording: its end, after a stop, or the rest of a piece that reached the engine's limit. The text of the pieces
after that one is there.

Every field of `POST /v1/speak` is required, and no other is accepted:

| Field | Value |
| --- | --- |
| `text` | 1 to 900 characters, with a letter or a digit and without control characters. Line breaks become spaces |
| `language` | `it` or `en` |
| `voice` | `F1` to `F5` for the female voices, `M1` to `M5` for the male ones. A voice is only a name: no field takes a sample of one |
| `speed` | 0.5 to 2.0. 1 is the model's own pace, more is faster |
| `steps` | 2 to 16. How often the model refines the sound: more takes longer |
| `seed` | 0 to 2147483647. The same request with the same seed is meant to give the same sound |

The outputs of `POST /v1/look` are probabilities from 0 to 1. The service does not know what each one stands for: the
list of words is in the backend, which also turns an image file into pixels. No image file reaches the service.

A failure is `{"code": "..."}` and nothing else, so it never quotes a text:

| Code | Status | Meaning |
| --- | --- | --- |
| `AUDIO_INVALID` | 400 | The language or the recording is not as above |
| `TEXT_INVALID` | 400 | The request to speak is not as above |
| `PICTURE_INVALID` | 400 | The body of `POST /v1/look` has another length. The service stops reading after the length of a picture |
| `MODEL_MISSING` | 503 | A file of the model is missing or has another size: `scripts\lyrveil.cmd models -Speech` downloads the two of the speech, `scripts\lyrveil.cmd models -Vision` the one of the pictures |
| `FAILED` | 500 | The engine failed, was stopped, or took too long |

### Speech limits

- Each model works on one request at a time. Another one waits for its turn, and the three models can work at once.
- A model loads at the first request that needs it and leaves the memory after 5 minutes without one.
- A run is told to end 120 s after its start, the reading of a picture 60 s after it. The load and the wait for the
  turn do not count. A transcription ends at the next step of the model and answers the text it has, with `truncated`
  true, or `FAILED` when it has none. A voice ends after the part in progress, of at most 300 characters, and answers
  `FAILED`. The reading of a picture ends at the next step of the model and answers `FAILED`.
- A caller that closes the connection ends its run in the same way.

### Speech engines

Read in the published packages on 2026-12-24, and the rows about pictures on 2026-12-26. No model has run.

| Fact | Value | Source |
| --- | --- | --- |
| Transcription package | `transcribe-cpp` 0.6.0 with `transcribe-cpp-native` 0.6.0. `Model(path, backend="cpu")`, `session(n_threads=)`, `run(samples, language=, timestamps="none")` with 32-bit float samples. `backend="cpu"` keeps it off Vulkan, whose library is in the same package | Package source |
| How a transcription ends | The engine cuts the sound into pieces of at most 35 s and writes at most 512 tokens for each. When a piece reaches that limit it goes on with the next ones and raises `OutputTruncated` at the end, with the text of all of them. After `Session.cancel()` from another thread it raises `Aborted`, with the text so far | Package source |
| Voice package | `sherpa-onnx` 2.0.4 with `sherpa-onnx-core` 2.0.4. `OfflineTts(config).generate(text, config, callback)`. The callback gets the samples of each part, and 0 from it ends the run | Package source |
| Language and seed of a voice | Strings in `GenerationConfig.extra`, `lang` and `seed`. The attribute gives a copy, so the whole dictionary has to be assigned. Without `lang` the text is read as English | Package source |
| Order of the voices | The place in the voice file: `F1` to `F5`, then `M1` to `M5`. It follows from the script that writes the file, which sorts the names. It has to be confirmed by ear | Conversion script of the model |
| A damaged voice file | The engine ends the whole process, so the service checks the size of each file before a load, and the download checks its hash | Package source |
| Messages of the voice engine | It writes to standard error by itself, sometimes with the text. The service closes that way before it starts | Package source |
| Picture package | `onnxruntime` 1.32.0, with `CPUExecutionProvider` only. `InferenceSession(path, options, providers=)`, `run([output], {input: pixels}, run_options)` with an array of 32-bit floats of shape `[1, 448, 448, 3]`. The names come from the file | Package source |
| Shape of the picture model | Input `input`, `[batch, 448, 448, 3]`; output `output`, `[batch, 10861]`; both 32-bit floats. The service refuses a file with another input, and an answer that is not one row | The end of the model file, read without the rest |
| How a reading ends | `RunOptions.terminate`, set from another thread. The run then raises an error at the next step | Package source |
| Telemetry of ONNX Runtime | On by default in the packages for Linux, over HTTPS. `ORT_DISABLE_TELEMETRY=1` before the library loads prevents it. The image sets it, the code sets it again before the import, and the network of the service has no way out | `Privacy.md` in the package |
| Two copies of ONNX Runtime in one process | `sherpa-onnx-core` brings `libonnxruntime.so`, and the Python module of `onnxruntime` holds a static copy of its own. The module exports only its `PyInit` function, the shared library of that package has another SONAME, and no symbol is unique for the whole process, so the two should not meet. The image build imports the three engines together. A run of two models in one process has not been tried | The symbol tables in the packages, read on 2026-12-26 |

## Docker Engine API

The orchestrator pins API version `v1.44`. The measured engine reports API 1.56 and
minimum 1.40. All calls use the Unix socket.

| Call | Use |
| --- | --- |
| `GET /v1.44/containers/{name}/json` | State, exit code, health, labels. |
| `POST /v1.44/containers/{name}/start` | Start a pre-created container. |
| `POST /v1.44/containers/{name}/stop?t=<seconds>` | SIGTERM, then SIGKILL after the grace period. |
| `GET /v1.44/containers/{name}/top` | Processes in a running container. |
| `GET /v1.44/containers/{name}/logs?stdout=1&stderr=1&tail=200` | Classify a load failure. Never stored verbatim. |

`{name}` is always `lyrveil-llm`, `lyrveil-image` or, since P27.3, `lyrveil-downloader`, for which the
orchestrator uses the first three calls only. See [Security](security.md#docker-socket).

`orchestrator/src/lyrveil_orchestrator/container_gate.py` implements these calls, delivered in P01.4b. Each method
inspects the container first and checks its identity, then sends its own call. It reads the answers as follows:

| Answer | Result |
| --- | --- |
| Inspect `200` | `State.Status`, `State.Running`, `State.Health.Status` and, for an exited or dead container, `State.ExitCode`. A missing or unknown field is refused |
| Start or stop `204`, `304` | Started or stopped, or already in that state |
| Top `409` | No process: Docker's answer for a container that is not running |
| Logs | Frames of `application/vnd.docker.multiplexed-stream` joined in order, or the body of `application/vnd.docker.raw-stream`, decoded as UTF-8 with invalid bytes replaced. Another media type, a truncated frame or a stream other than stdout and stderr is refused |
| `404` on any call | `ContainerMissingError`, which [recovery](gpu-orchestration.md#recovery) maps to `RUNTIME_CONTAINER_MISSING` |
| Socket unreachable, broken connection, timeout | `DockerUnavailableError`, which recovery maps to `DOCKER_UNAVAILABLE` |
| Any other status or body | `DockerResponseError` with the status code. Redirects are not followed |

The client waits 10 s for an answer, 60 s for a start, and the grace period plus 30 s for a stop, which answers only
once the container has exited. A stop accepts a grace period of 1 to 120 s. None of these readings has been measured
against the reference engine yet, because the runtime containers do not exist before P02. The `409` of top is the
least certain: the API reference does not list it.

## NVML and WSL2

Source: NVIDIA CUDA on WSL User Guide, confirmed by a container run on 2026-11-01.

- NVML has a limited feature set on WSL2. Upstream states that active compute process
  queries are not supported. `nvidia-smi --query-compute-apps` returned nothing in the
  container test.
- Device memory queries work: the container reported 12282 MiB total, 1489 MiB used
  and 10522 MiB free, matching the host.
- `libnvidia-ml.so.1` and `/dev/dxg` are present with `--gpus all`. `/dev/nvidia*` is
  absent. Never install a Linux NVIDIA driver in WSL2.

Calls used: `nvmlInit`, `nvmlDeviceGetHandleByIndex`, `nvmlDeviceGetName`,
`nvmlDeviceGetMemoryInfo`, `nvmlSystemGetDriverVersion`,
`nvmlSystemGetCudaDriverVersion`.

Consequence: NVML is a device-level memory gauge only. "Which process is active" comes
from Docker ([GPU orchestration](gpu-orchestration.md#verifying-gpu-release)).
