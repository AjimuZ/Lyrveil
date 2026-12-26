# Model catalog

Status: accepted (2026-11-05), revised 2026-11-06 for verified-profile evidence and cache levers, and 2026-11-25 to drop the Gemma 4 profiles and make `rocinante-x-12b` the default ([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)). Implementation: the catalog file and its validator are delivered (P02.1a), and so are the backend's text profile change and custom registration (P06.6a, [Delivered in P06.6a](#delivered-in-p066a)); the **Modelli** screen and the `models` command are delivered too (P06.6b, P01.6c). The prompt template follows the loaded text profile since [ADR 0055](decisions/0055-prompts-follow-the-loaded-text-profile.md). The image profile and the quality are chosen on the same screen since [ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md) (P22.2), with one image profile for each style of character since [ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md) (P26.4). Not delivered: a sampler preset of its own per profile (see the "Not delivered" note under [Delivered in P06.6a](#delivered-in-p066a)). The P02.7 tuning procedure ran on the reference machine on 2026-11-25 ([evidence](verification/2026-11-25-p02-7-vram-tuning.md)); of P04.10, only the extraction evaluation has run in full, on `rocinante-x-12b` on 2026-12-09 ([evidence](verification/2026-12-09-extraction-rocinante.md)); of P05.8, the render times and peaks were measured on 2026-11-25 ([evidence](verification/2026-11-25-gpu-image-profiles.md)), and the grid and the identity protocol have run only as a smoke run. Facts were read from the Hugging Face API, the model cards and the official chat templates on 2026-11-05. GPU.2 and GPU.3 loaded the text profiles on the reference machine on 2026-11-25; figures marked as measured come from them, the others are estimates.

The user chooses the active text and image models from verified profiles ([ADR 0024](decisions/0024-selectable-model-profiles.md)). One text model serves every text task, and it never shares the GPU with the image model ([ADR 0005](decisions/0005-exclusive-gpu-by-container-lifecycle.md)).

## Text profiles

| Profile | File | Source, pinned revision | Bytes | SHA-256 | License | Template | Tier |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `rocinante-x-12b` | `TheDrummer_Rocinante-X-12B-v1-Q4_K_M.gguf` | `bartowski/TheDrummer_Rocinante-X-12B-v1-GGUF` at `4302599a9fecd0e250c3790d77a38f3bd791fdd4` | 7,477,207,712 | `1ca25853a19d6b15f9a94f7e5bc86f4cc88bd0c9dea12a00ea55452b4208ade6` | Not stated | `mistral_v3_tekken` | Reduced |
| `rocinante-12b-v1.1` | `Rocinante-12B-v1.1-Q4_K_M.gguf` | `bartowski/Rocinante-12B-v1.1-GGUF` at `9d15ca24c675a428fc5821cccc537f2a6f64987d` | 7,477,203,712 | `5133341741709aafcbc162c8fe638143e466288b7942ba7a0e9d9ef4e08d056f` | `other`, no terms | `chatml` | Reduced |

"Tier" is the smallest [hardware tier](decisions/0027-hardware-tiers-after-ram-upgrade.md) that runs the profile. A profile for the reduced tier also runs on the target tier. No repository is gated, and none needs an account.

| Profile | Base | What it is for |
| --- | --- | --- |
| `rocinante-x-12b` | Mistral Nemo Instruct 2407, roleplay finetune by TheDrummer, dense | **Default on both tiers** ([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)). Successor of the brief's model. Fits entirely in VRAM. Mistral Nemo lists Italian among its languages |
| `rocinante-12b-v1.1` | Mistral Nemo Base 2407, roleplay finetune, dense | The model named in the brief, kept for continuity |

The Gemma 4 profiles `gemma-4-26b-a4b` and `gemma-4-12b`, and their finetune `orion-26b-a4b`, left the catalog on 2026-11-25 by an owner decision ([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)). Their files can still be registered as [custom profiles](#custom-profiles) with the `gemma4` template family.

The finetune cards do not list Italian by name. Italian quality is measured with the [protocol](prompting.md#italian-quality-protocol) for both profiles.

## Image profiles

These are SDXL checkpoints with epsilon prediction and an embedded VAE. The second choice of each style comes in
[several files](#image-profiles-with-several-files). Each profile draws one style, and a picture uses the
profile in use for the style of its character ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)).

| Profile | File | Source, pinned revision | Bytes | SHA-256 | License | Style |
| --- | --- | --- | --- | --- | --- | --- |
| `noobai-xl-1.1` | `NoobAI-XL-v1.1.safetensors` | `Laxhar/noobai-XL-1.1` at `814a274af2b8097c0828819d561ec74c7d0c6cea` | 7,105,349,958 | `6681e8e4b134c81f16533acedb0d406d7e5e366e1624b4105178c64d00b05d51` | Fair AI Public License 1.0-SD | Anime |
| `juggernaut-xl-ragnarok` | `juggernautXL_ragnarok.safetensors` | `Kandoo/Juggernaut-XL-Ragnarok` at `aa701fd414bf7810d7403342d645c404cd307459` | 7,105,350,162 | `dd08fa32f98d05a2443ca1419e46df1575a0811f6e3b246d9dd47ff20f5eb66a` | CreativeML OpenRAIL-M | Realistic |

| Profile | What it is for |
| --- | --- |
| `noobai-xl-1.1` | **Anime default** ([ADR 0051](decisions/0051-noobai-default-image-profile.md)). Illustrious derivative trained further on Danbooru and e621 data, with stronger recognition of characters and styles. Its card gives recommended settings |
| `juggernaut-xl-ragnarok` | **Realistic default** ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)). A photographic SDXL checkpoint of the Juggernaut XL line, released on 2025-05-07 |

Only the single-file checkpoint of each repository is downloaded. The diffusers folders of NoobAI-XL are not needed.

Three things to know about Juggernaut XL Ragnarok ([study](verification/2026-12-24-image-models.md)):

- **It is downloaded only when the user asks**, with `.\scripts\lyrveil.cmd models -Model juggernaut-xl-ragnarok`. It is no
  tier's default, so setup and a plain `models` leave it out. Until its file is there, a picture of a realistic character
  stops, says why and names this command.
- **Its [release notes](https://civitai.com/api/v1/models/133005) say that two explicit image sets were merged into it**, and
  its card says that it can create nudity. So the gaps in the image safeguards were closed first
  ([ADR 0103](decisions/0103-nothing-switches-off-an-image-safeguard.md)), and the comparison of P26.7 checks that clothed
  people stay clothed.
- **Lyrveil has not drawn anything with it yet.**

Illustrious XL v2.0 and v1.0 left the catalog on 2026-12-24 by an owner decision ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)). Their files can still be registered as [custom profiles](#custom-profiles), and [Operations](operations.md#a-model-that-left-the-catalog) says how to delete them.

Generation defaults per profile are in [Image generation](image-generation.md#default-parameters). The checkpoints share one render flow ([ADR 0026](decisions/0026-two-pass-image-rendering.md)); a profile with several files has [its own](image-generation.md#models-that-draw-in-one-pass).

### Image profiles with several files

Some image models are published as a diffusion model, a text encoder and a VAE instead of one checkpoint. Since P27.1 an
image profile can hold these three files, and since P27.2 the app draws with them
([ADR 0108](decisions/0108-the-second-image-model-of-each-style.md)). The tests [passed on
2026-12-25](verification/2026-12-25-automated-levels.md) with a stand-in for ComfyUI, and **Lyrveil has not drawn
anything with these models yet**.

| Profile | Role | File in the repository | Source, pinned revision | Bytes | SHA-256 |
| --- | --- | --- | --- | --- | --- |
| `anima-aesthetic-v1.1` | `diffusion_model` | `split_files/diffusion_models/anima-aesthetic-v1.1.safetensors` | `circlestone-labs/Anima` at `1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101` | 4,182,230,656 | `3c1868387a3a1ff504bbb87c33678321965ead381fcf87afbd0264daa600c082` |
| `anima-aesthetic-v1.1` | `text_encoder` | `split_files/text_encoders/qwen_3_06b_base.safetensors` | `circlestone-labs/Anima` at `1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101` | 1,192,135,096 | `cd2a512003e2f9f3cd3c32a9c3573f820bb28c940f73c57b1ddaa983d9223eba` |
| `anima-aesthetic-v1.1` | `vae` | `split_files/vae/qwen_image_vae.safetensors` | `circlestone-labs/Anima` at `1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101` | 253,806,246 | `a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f` |
| `juggernaut-moss-v1` | `diffusion_model` | `juggernaut_moss_v1_int8_convrot.safetensors` | `Kandoo/Juggernaut-Moss` at `b5c2a12da7d112dd674c33da0393fab965f63399` | 5,413,698,958 | `5d114e08684ce9e069c3812df8a51aa97c0fbe14ba7b9c8ecd4367aa8559f429` |
| `juggernaut-moss-v1` | `text_encoder` | `text_encoders/qwen3.5_9b_w4a8_gptq.safetensors` | `Comfy-Org/MOSS-Image` at `2929efe3cdd506c0a430bcfca70a9a8d805cc095` | 7,343,591,088 | `4cc6a1543ad2061806da46f35f90cadb4801dcba246c44782cf42ec0feb6407c` |
| `juggernaut-moss-v1` | `vae` | `vae/flux2-vae_small.safetensors` | `Comfy-Org/MOSS-Image` at `2929efe3cdd506c0a430bcfca70a9a8d805cc095` | 249,521,340 | `d8d52ba036475f5fb07c8b435e176d3d97ebfa82f0d1a1c317f9cc1e25bd013b` |

| Profile | What it is for |
| --- | --- |
| `anima-aesthetic-v1.1` | **The second choice for anime**, 5.63 GB. A newer and smaller network that reads tags and plain English, and by the study keeps two people apart better ([study](verification/2026-12-24-image-models.md)). **Private use only**: [CircleStone Labs Non-Commercial License 1.2](licensing.md#anima-aesthetic-v11) |
| `juggernaut-moss-v1` | **The second choice for realistic characters**, 13.01 GB. A newer network that reads sentences, trained by the author of Ragnarok on MOSS-Image. The model is the author's own INT8 file, and its text encoder has 9 billion parameters in 4 bits ([study](verification/2026-12-24-quantized-models.md)). Apache 2.0 |

They are downloaded only when the user asks, from **Modelli AI** or with
`.\scripts\lyrveil.cmd models -Model anima-aesthetic-v1.1` and `-Model juggernaut-moss-v1`. Neither is a default, so
neither has a recommended mark, and each row says that the model was not tried on this computer yet. That note goes away
with the comparison of [T-QLT-12](testing.md#t-qlt-12-blind-comparison-of-the-image-models).

Two things to know about Juggernaut Moss:

- **It is slow and full.** Every picture loads 13 GB, and other people's measurements of its base reach 11.2 GB of video
  memory out of 12 ([study](verification/2026-12-24-image-models.md)). Its RAM was never measured here, so it has no
  `min_tier`: the first pictures say whether the reduced tier can use it.
- Its card says that the model can still produce nudity. Every prompt of Lyrveil says the clothes and holds the safety
  negative, as for the others ([Content safeguards](security.md#content-safeguards)).

The entry has `files` in the place of `file`, `url`, `bytes` and `sha256`, and never both. Each file has a `role`, and
each role appears once:

| `role` | Folder in the models volume | ComfyUI's list |
| --- | --- | --- |
| `diffusion_model` | `image/diffusion_models/<profile>/` | `diffusion_models` |
| `text_encoder` | `image/text_encoders/<profile>/` | `text_encoders` |
| `vae` | `image/vae/<profile>/` | `vae` |

```text
"files": [
  {"role": "diffusion_model", "file": "model.safetensors", "url": "https://huggingface.co/<repo>/resolve/<revision>/split_files/model.safetensors", "bytes": 1, "sha256": "..."},
  {"role": "text_encoder", "file": "encoder.safetensors", "url": "...", "bytes": 1, "sha256": "..."},
  {"role": "vae", "file": "vae.safetensors", "url": "...", "bytes": 1, "sha256": "..."}
]
```

- ComfyUI looks for each role in a folder of its own ([contract](runtime-contracts.md#model-folders)), and
  `lyrveil-image` mounts the three. The folder of the profile below it keeps two models with the same file name apart. A
  graph names the file `<profile>/<file>`.
- The profile is `verified` only when every file is there with its size, `size_mismatch` when one has another size, and
  `missing` otherwise. The download tool checks the SHA-256 of each file before it gives the file its name.
- Two profiles that need the same text encoder download it twice. One shared copy would save the space, and would need
  to know who else uses a file before it can be deleted.
- The files of a profile are listed in a table below this line, with the columns profile, role, path in the repository,
  repository at its revision, bytes and SHA-256. A unit test compares it with the catalog.

## Speech profiles

Two optional models for voice messages ([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)). They run on
the processor, never on the graphics card, so they belong to no tier and are no tier's default.
They are downloaded only when asked: one by one from **Modelli per i vocali** in **Impostazioni > Modelli AI**, since P24.9,
or both with `scripts\lyrveil.cmd models -Speech`. The files of a profile are in `speech/<profile>/` of the models volume.

| Profile | File | Source, pinned revision | Bytes | SHA-256 |
| --- | --- | --- | --- | --- |
| `cohere-transcribe-2.0-nano` | `cohere-transcribe-2.0-nano-Q8_0.gguf` | `handy-computer/cohere-transcribe-2.0-nano-gguf` at `e964315c3683c5c767418452ccce0819f455ac11` | 527,797,280 | `2afb16bce03e75f2c25aefc3dbc0eaba8734a98a6ddb3bba50147d6b6fcbcd89` |
| `supertonic-3` | `duration_predictor.int8.onnx` | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at `cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4` | 3,700,147 | `c3eb91414d5ff8a7a239b7fe9e34e7e2bf8a8140d8375ffb14718b1c639325db` |
| `supertonic-3` | `text_encoder.int8.onnx` | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at `cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4` | 36,416,150 | `c7befd5ea8c3119769e8a6c1486c4edc6a3bc8365c67621c881bbb774b9902ff` |
| `supertonic-3` | `vector_estimator.int8.onnx` | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at `cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4` | 78,400,833 | `20cd86fa5c6effedfda0e7cffe5b0569ca401c440a0c3a1d72bf39286c0db3fd` |
| `supertonic-3` | `vocoder.int8.onnx` | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at `cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4` | 25,991,073 | `e923d60f53f95eb1ce235f1dc33ec56d9c057823c96fa6f8acf98f32b0da6152` |
| `supertonic-3` | `tts.json` | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at `cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4` | 8,253 | `42078d3aef1cd43ab43021f3c54f47d2d75ceb4e75f627f118890128b06a0d09` |
| `supertonic-3` | `unicode_indexer.bin` | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at `cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4` | 262,144 | `8402ca48e5189a8950138580b0fff64db6f072f24ac07cd54ba8b2fbb9883b30` |
| `supertonic-3` | `voice.bin` | `csukuangfj2/sherpa-onnx-supertonic-3-tts-int8-2026-05-11` at `cca5a0e6c96e1d2c720986bf7e75fcc81dee3ae4` | 517,168 | `67d5209b0ee8ce6c74105ffbe12fe6a7628aea3b4ba2fcb308a4a67938a93ce8` |

| Profile | What it is for |
| --- | --- |
| `cohere-transcribe-2.0-nano` | Turns a recording into text. Cohere Transcribe 2 Nano, 14 languages, Italian included, in the 8-bit GGUF of the engine's authors. License: Apache 2.0, <https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano> |
| `supertonic-3` | Reads a text aloud with one of ten fixed voices, five female and five male. Supertonic 3, in the 8-bit ONNX conversion for sherpa-onnx, 145 MB in seven files. License: BigScience Open RAIL-M of the original model, <https://huggingface.co/Supertone/supertonic-3/blob/3cadd1ee6394adea1bd021217a0e650ede09a323/LICENSE> ([restrictions](licensing.md#supertonic-3)) |

Sizes and hashes were read from the Hugging Face API on 2026-12-24, except the hash of `tts.json`, which the API does
not give: it was computed from the file. The models themselves have not been downloaded or run yet.

## Vision profile

One optional model, which reads the look of a character in a picture
([ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)). It runs on the processor, in the speech service,
so it belongs to no tier and is no tier's default.
It is downloaded only when asked: from **Lettura delle immagini** in **Impostazioni > Modelli AI**, or with
`scripts\lyrveil.cmd models -Vision`. Its file is in `vision/<profile>/` of the models volume.

| Profile | File | Source, pinned revision | Bytes | SHA-256 |
| --- | --- | --- | --- | --- |
| `wd-swinv2-tagger-v3` | `model.onnx` | `SmilingWolf/wd-swinv2-tagger-v3` at `627aef95638667ddcaa3ac8ae625e88ea5b02f51` | 467,460,978 | `e6774bff34d43bd49f75a47db4ef217dce701c9847b546523eb85ff6dbba1db1` |

| Profile | What it is for |
| --- | --- |
| `wd-swinv2-tagger-v3` | Gives a probability to each word of a fixed list, and Lyrveil proposes from it the words for the look of a character. It writes no sentence and names nobody. WD SwinV2 Tagger v3, 467 MB in one ONNX file. License: Apache 2.0, <https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3> |

The size and the hash were read from the Hugging Face API on 2026-12-26. The model has not been downloaded or run yet.

## Defaults and how they can change

| Tier | Text | Anime image | Download at setup |
| --- | --- | --- | --- |
| Target, Docker sees at least 20 GiB | `rocinante-x-12b` | `noobai-xl-1.1` | 14.58 GB |
| Reduced | `rocinante-x-12b` | `noobai-xl-1.1` | 14.58 GB |

The realistic image default is `juggernaut-xl-ragnarok` on both tiers, 7.11 GB, downloaded only on request.

Owner decision 2026-11-25: drop Gemma 4, `rocinante-x-12b` default ([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)). Its launch values are the GPU.3 decisions: level A, context 12288, batch 512, `MOE_CPU_LAYERS=0`, `USE_MMAP=0`, `KV_QUANT=f16`, with about 2.2 GiB of margin at 12288 on the RTX 4070 ([evidence](verification/2026-11-25-gpu-tuning.md)). `rocinante-12b-v1.1` has the same architecture and takes the same values; T-GPU-02 measured both at them on 2026-11-25, with about 2210 MiB of margin ([evidence](verification/2026-11-25-rocinante-default-gpu.md)).

Fixed rules:

1. P02 measures the default with the [speed rule](gpu-orchestration.md#measuring-and-tuning). Applied in P02.7 on the reference machine on 2026-11-25 for `rocinante-x-12b` at its catalog values, context 12288 (T-GPU-14): a median of 53.1 tokens per second over 20 replies and a first token in 2.22 s for a 6087-token prompt, so it stays the default on both tiers ([evidence](verification/2026-11-25-p02-7-vram-tuning.md); the DROP.1 run of the same day measured 53.0 and 2.22 s, [evidence](verification/2026-11-25-rocinante-default-gpu.md)). It is a dense model that fits in VRAM, so the rule's fallback for a mixture-of-experts default does not apply.
2. P04 runs the [Italian quality protocol](prompting.md#italian-quality-protocol) on both text profiles. If the default misses a target and the other profile meets all of them, that profile becomes the default through a new ADR.
3. P04 runs the [consistency protocol](consistency-engine.md#consistency-protocol) and the [extraction evaluation](consistency-engine.md#extraction-evaluation) on every catalog text profile. After one tuning round, a profile that misses a hard target leaves the catalog through a new ADR, and its file can still be registered as a custom profile. The default must pass the Italian protocol, the consistency protocol and the extraction evaluation ([ADR 0034](decisions/0034-character-consistency-protocol-and-verified-profiles.md)).
4. P05 runs the [image grid](image-generation.md#default-parameters) on every catalog image profile, for the settings of that profile. Between the two image models of a style the rule of the blind comparison T-QLT-12 decides the default. It took the place of the grid, which cannot compare models of different styles. Owner decision 2026-12-09: `noobai-xl-1.1` became the default without a comparison ([ADR 0051](decisions/0051-noobai-default-image-profile.md), [ADR 0106](decisions/0106-a-blind-comparison-decides-the-default-image-models.md)).

Lyrveil never changes the active profile by itself, not even after a failure. A failure shows its reason and the profiles that would fit.

## Catalog file

`config/model-catalog.json` is part of the repository and is reviewed like code. The backend validates it at startup with a Pydantic model and refuses to start on an error. `scripts\lyrveil.cmd models` reads it with the Python standard library. Delivered in P02.1a: the file and the validator `lyrveil.catalog` in the backend (`load_catalog`, `parse_catalog`).
Since [ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md) the file holds the two text
profiles, the image profiles and the two speech profiles, and since
[ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md) the vision profile. The backend's startup
loads the catalog through the validator (`main.py`) and refuses to start on an error. One entry of each list:

```json
{
  "schema_version": 1,
  "text": [
    {
      "id": "rocinante-x-12b",
      "display_name": "Rocinante X 12B",
      "file": "TheDrummer_Rocinante-X-12B-v1-Q4_K_M.gguf",
      "url": "https://huggingface.co/bartowski/TheDrummer_Rocinante-X-12B-v1-GGUF/resolve/4302599a9fecd0e250c3790d77a38f3bd791fdd4/TheDrummer_Rocinante-X-12B-v1-Q4_K_M.gguf",
      "bytes": 7477207712,
      "sha256": "1ca25853a19d6b15f9a94f7e5bc86f4cc88bd0c9dea12a00ea55452b4208ade6",
      "license": "Not stated",
      "license_url": "https://huggingface.co/bartowski/TheDrummer_Rocinante-X-12B-v1-GGUF",
      "template": "mistral_v3_tekken",
      "min_tier": "reduced",
      "default_tiers": ["reduced", "target"],
      "context_size": 12288,
      "moe": false,
      "vram_required_mib": 6000,
      "vram_preferred_mib": 9678,
      "sampler": "nemo",
      "use_mmap": false,
      "kv_quant": "f16",
      "batch_size": 512,
      "swa_padding": 0,
      "smart_cache": 0,
      "quality_evidence": null
    }
  ],
  "image": [
    {
      "id": "noobai-xl-1.1",
      "display_name": "NoobAI-XL 1.1",
      "file": "NoobAI-XL-v1.1.safetensors",
      "url": "https://huggingface.co/Laxhar/noobai-XL-1.1/resolve/814a274af2b8097c0828819d561ec74c7d0c6cea/NoobAI-XL-v1.1.safetensors",
      "bytes": 7105349958,
      "sha256": "6681e8e4b134c81f16533acedb0d406d7e5e366e1624b4105178c64d00b05d51",
      "license": "Fair AI Public License 1.0-SD",
      "license_url": "https://huggingface.co/Laxhar/noobai-XL-1.1",
      "architecture": "sdxl",
      "prediction": "epsilon",
      "defaults": "noobai",
      "default_tiers": ["reduced", "target"]
    }
  ],
  "speech": [
    {
      "id": "cohere-transcribe-2.0-nano",
      "display_name": "Cohere Transcribe 2 Nano",
      "task": "transcription",
      "license": "Apache-2.0",
      "license_url": "https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano",
      "files": [
        {
          "file": "cohere-transcribe-2.0-nano-Q8_0.gguf",
          "url": "https://huggingface.co/handy-computer/cohere-transcribe-2.0-nano-gguf/resolve/e964315c3683c5c767418452ccce0819f455ac11/cohere-transcribe-2.0-nano-Q8_0.gguf",
          "bytes": 527797280,
          "sha256": "2afb16bce03e75f2c25aefc3dbc0eaba8734a98a6ddb3bba50147d6b6fcbcd89"
        }
      ]
    }
  ],
  "vision": [
    {
      "id": "wd-swinv2-tagger-v3",
      "display_name": "WD SwinV2 Tagger v3",
      "license": "Apache-2.0",
      "license_url": "https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3",
      "files": [
        {
          "file": "model.onnx",
          "url": "https://huggingface.co/SmilingWolf/wd-swinv2-tagger-v3/resolve/627aef95638667ddcaa3ac8ae625e88ea5b02f51/model.onnx",
          "bytes": 467460978,
          "sha256": "e6774bff34d43bd49f75a47db4ef217dce701c9847b546523eb85ff6dbba1db1"
        }
      ]
    }
  ]
}
```

Rules checked by the validator:

- Identifiers are unique and match `^[a-z0-9][a-z0-9.-]{1,47}$`. File names match `^[A-Za-z0-9._-]{1,128}\.(gguf|safetensors)$`.
- Every URL is `https://huggingface.co/<repo>/resolve/<40-hex revision>/<file>`, and the file can be in folders of the
  repository. Moving branches are refused.
- `template` is one of `gemma4`, `mistral_v3_tekken`, `chatml`. No shipped profile uses `gemma4`; it stays for custom profiles.
- `sampler` and `defaults` name presets defined in code, so the catalog cannot carry arbitrary parameters.
- `architecture` is `sdxl`, with one checkpoint and `prediction` `epsilon`, or `anima` or `moss_image`, with `files` and `prediction` `flow`. Each is the one that `defaults` is written for, so a profile that no graph draws is refused.
- `sampler` is `nemo` or `generic`; `defaults` is `illustrious`, `noobai`, `photo`, `anima` or `moss`. It also gives the style of the profile: `photo` and `moss` are realistic, the others are anime. No shipped profile uses `illustrious` since [ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md); it stays for custom anime checkpoints. A custom profile always gets `generic` (`custom_sampler_preset`). The `gemma4` preset was removed with the Gemma 4 profiles.
- `swa_padding` is 0, 1024 or 2048, and above 0 only for a `gemma4` profile, so 0 for every shipped profile. `smart_cache` is 0 or 2, and 2 only for a target-tier profile.
- `quality_evidence` is null or a path under `docs/verification/`. The P08 release check fails while a default profile has none.
- Exactly one default text profile and one default anime image profile exist for each tier. `default_tiers` lists the
  tiers (`reduced`, `target`) on which a profile is the default, and is empty or absent for the others; the default
  anime profile lists both tiers. `min_tier` is absent for a profile that runs on every tier, as for every image profile.
- Exactly one image profile has `realistic_default` true, and it must be a realistic one. A realistic profile lists no
  default tier, because setup downloads the profiles that do.
- An image profile has one checkpoint, or [`files`](#image-profiles-with-several-files) with one file for each role,
  whose names match `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.safetensors$`.
- A speech profile has a `task`, `transcription` or `speech`, and one or more `files`, each with its own URL, size and
  hash. The names match `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.(gguf|onnx|bin|json)$` and are distinct. Exactly one
  profile exists for each task, and none has a tier.
- The vision list has exactly one profile, with exactly one entry in `files`, whose name matches
  `^[A-Za-z0-9][A-Za-z0-9._-]{0,127}\.onnx$`. It has no task and no tier.

`scripts\lyrveil.cmd models` (P01.6c) reads only `id`, `display_name`, `file`, `url`, `bytes`, `sha256`, `license`,
`license_url`, `min_tier` and `default_tiers`, and refuses a catalog that breaks the identifier, file name, HTTPS,
size, hash or default rules. It ignores the other fields, which the backend's validator checks. Of a speech profile it
reads `task` and `files` as well, of the vision profile `files`, and of an image profile `files` with the `role` of
each.

## Selecting a profile

**Impostazioni > Modelli AI** lists each profile with its state: present and verified, present with a size mismatch, or missing. A missing file shows its size, **Scarica** since P27.4, and the exact command, for example `.\scripts\lyrveil.cmd models -Model rocinante-12b-v1.1`. Profiles above the machine's tier are listed but cannot be selected. A text profile whose `quality_evidence` is set shows **Qualità verificata**, with a link to the summary of its results.

| Change | Effect |
| --- | --- |
| Text profile | The backend writes `MODEL_PROFILE`, `MODEL_FILE`, `CONTEXT_SIZE`, `MOE_CPU_LAYERS`, `USE_MMAP`, `KV_QUANT`, `SWA_PADDING` and `SMART_CACHE` to `runtime/llm-launch.env` in the data volume. **Applica ora** waits for the running reply, sets the desired mode to `none` and then to `llm`, so the runtime stops, the release is verified and the new file loads. Queued work continues with the new model |
| Image profile | One for each style: `images.profile_id` for the anime characters and `images.realistic_profile_id` for the realistic ones. A profile of the other style is refused. The next image that starts uses it; one already started keeps its own. ComfyUI loads checkpoints on demand, so no restart is needed |
| Quality preset | `images.quality` sets the quality of every image whose request names none, avatars included. `POST /conversations/{id}/images` can override it per request |

A text profile change also:

- invalidates cached token counts, because `messages.tokenizer_id` records the profile;
- makes the next reply process the full prompt once;
- leaves memories, summaries and characters untouched, because they are stored as text.

## Downloading a profile

A profile whose files are missing is downloaded in one of two ways, by the same tool and with the same checks:

- `.\scripts\lyrveil.cmd models`, from PowerShell ([Model downloads](operations.md#model-downloads));
- the app, through the routes of [ADR 0107](decisions/0107-download-models-from-the-app.md): the user accepts the
  license, and a container apart downloads while the chats go on. Built in P27.3, with
  the buttons of **Modelli AI** in P27.4. No real model has come this way yet.

Either way only the profiles of the catalog can be named, and an unfinished download goes on from what arrived. A
finished one is used without a restart: images take it from the next picture, voice messages from the next one, the
reading of a picture from the next request, and the text runtime loads it when a reply needs it.

## Custom profiles

A user can register a file imported into the models volume with `.\scripts\lyrveil.cmd import-model <file>`:

1. **Aggiungi file locale** lists unregistered `.gguf` and `.safetensors` files in `llm/` and `image/checkpoints/` of the volume. Paths outside them cannot be chosen.
2. For a GGUF file the user picks the template family. For a checkpoint, only SDXL with epsilon prediction is offered, and the user says which style it draws, since the file does not. One registered before the styles is anime. To change the style, remove the registration and register the file again.
3. The backend computes the SHA-256 in a background job and stores the profile in the setting `models.custom` as `custom-<first 12 hex characters of the hash>`.
4. The profile is marked **non verificato**. It uses the reduced-tier VRAM thresholds of its family and the [`generic` sampler preset](prompting.md#sampler-presets). A size change makes it invalid until it is registered again.

The anchor, the length bands and the reply normalizer also apply to custom profiles, but no protocol has measured them, so
the interface never shows **Qualità verificata** for them.

Lyrveil never downloads, converts or edits custom files. Loading a model file runs complex parsing code in the runtime, so custom files should come from sources the user trusts. See [Security](security.md#model-files).

### Delivered in P06.6a

The backend side of the two sections above, in `backend/src/lyrveil/services/model_profiles.py`,
`services/model_maintenance.py`, `model_files.py`, `orchestration/launch_file.py` and the routes of
`api/model_settings.py` ([API](api.md#jobs-scheduling-notifications-settings-data),
[ADR 0042](decisions/0042-profile-reload-as-a-queued-job-and-name-only-registration.md)). The screens are P06.6b.

- **Tier.** The backend reads `MemTotal` of `/proc/meminfo` in its container, the memory of the Docker VM: from 20 GiB
  the machine is on the target tier, otherwise, and when the file cannot be read, on the reduced tier, as
  `scripts\lyrveil.cmd models` decides.
- **Local state.** `verified` means the file is present with the catalog's size, or the size it was registered at;
  the SHA-256 of a catalog file is checked by `scripts\lyrveil.cmd models -Verify`, not by the backend.
- **Text profile change.** `PATCH /settings/models` checks the profile first: it must exist, run on the tier, and have
  its file with the expected size, or it answers `MODEL_PROFILE_UNAVAILABLE` and changes nothing. It then stores
  `llm.profile_id` and writes the whole launch file at level A in one transaction. Selecting the active profile again
  returns it to level A. When no launch file exists, a backend start writes the active profile's.
- **Applica ora.** `POST /settings/models/apply` checks the launch file's model file the same way, then queues a
  `maintenance` job (`model_reload`) at priority 5, ahead of replies, or returns the one already queued. The worker
  runs one job at a time, so the reload starts once the running reply has ended. It checks the file again
  (`MODEL_FILE_MISSING`, no mode change), sets the desired mode to `none`, waits up to 180 s for IDLE, which the
  orchestrator enters only after the release is verified, then sets `llm`. The job ends there; the load is followed in
  the GPU state. A wait that ends in ERROR or runs out fails with `GPU_RELEASE_UNVERIFIED`, after `llm` was asked for
  again.
- **Custom profiles.** `POST /settings/models/custom` takes a kind, a file name and, for a `.gguf`, the template
  family ([Security](security.md#model-files) lists the checks). A `maintenance` job (`custom_model_hash`) hashes the
  file and stores `{id, kind, file, bytes, sha256, template, registered_at}` in `models.custom`. The same content
  registered under another name keeps its first entry. A file registered again after a size change replaces its old
  entry unless that one is active. A custom text profile takes the context, batch and cache type of the reduced-tier
  catalog profile of its family (`rocinante-x-12b` for `mistral_v3_tekken`, `rocinante-12b-v1.1` for `chatml`), with
  `USE_MMAP`, `SWA_PADDING` and `SMART_CACHE` at 0. A `gemma4` custom profile has no catalog profile of its family
  since ADR 0045, so it takes the fixed fallback of `services/model_profiles.py`: context 8192, batch 512, `f16`,
  and on the target tier `SMART_CACHE` 2, measured with a gemma4 model of 26B
  ([ADR 0067](decisions/0067-keep-the-cuda-kernel-cache-of-the-text-runtime.md)). Launch levels never change a custom
  profile's file.
- **Not delivered.** Replies, drafts, memories and summaries use the `nemo` sampler preset of the default profile
  whatever the active profile (ADR 0045); their template follows the loaded profile since
  [ADR 0055](decisions/0055-prompts-follow-the-loaded-text-profile.md). A hash runs in the job worker, so other jobs wait for it. Cached token counts are keyed by the
  loaded model's name, so they follow a change by themselves.
- **Tests.** T-MOD-03 and T-MOD-04 in `backend/tests/integration/test_model_profiles.py`, with the orchestrator's side
  of T-MOD-03 in `orchestrator/tests/integration/test_profile_change.py`. A profile change and **Applica ora** ran on the
  real runtime on 2026-12-16 ([evidence](verification/2026-12-16-p16-1-real-app.md)).

### Delivered in P22.2

The choice of the image profile and of the quality
([ADR 0088](decisions/0088-the-user-chooses-the-image-profile.md)), in the same service, routes and screen:

- `PATCH /settings/models` takes `images_profile_id` and `images_quality` beside `llm_profile_id`, any of them alone.
  An image profile is checked like a text one: it exists, runs on the tier and has its file with the expected size.
  One refusal changes nothing.
- `ModelProfiles.image_settings` gives an image job its checkpoint, prompt preset and quality. A custom checkpoint gets
  the `illustrious` preset, or `photo` when it is registered as realistic (P26.4). A stored value that names no known
  profile or preset means the default.
- An active custom checkpoint cannot be unregistered, nor replaced by a file registered again under its name.
- **Tests.** T-MOD-06 in `backend/tests/integration/test_image_profile_choice.py` and
  `backend/tests/integration/test_model_profiles.py`.

### Delivered in P26.4

One image profile for each style ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)):

- `PATCH /settings/models` also takes `images_realistic_profile_id`. A profile of the other style is refused with
  `MODEL_PROFILE_UNAVAILABLE`, like one whose file is missing.
- An image job asks for the settings of its character's style, and a regeneration for those of its picture's style. The
  fallback to the profile in use stays inside the style.
- `POST /settings/models/custom` needs `style` for a checkpoint, `anime` or `realistic`, and the entry in `models.custom`
  keeps it.
- **Tests.** T-IMG-23 and T-IMG-25 in `backend/tests/integration/test_image_profile_choice.py`, with
  `backend/tests/unit/test_image_settings.py`.

## Memory estimates

Planning figures for the reference card with 10,600 MiB free at idle, with the measurements of GPU.3 beside them.

| Profile | Weights | KV cache at the default context | Compute and output buffers | On the GPU | In system RAM |
| --- | --- | --- | --- | --- | --- |
| `rocinante-x-12b`, `rocinante-12b-v1.1` | 7,131 MiB | 1,920 MiB at 12288 (1,280 MiB at 8192) | 300 to 600 MiB | About 9,200 MiB at 12288, measured for both | About 1,100 to 1,400 MiB measured |

The KV figure is computed with 16-bit cache entries: 40 layers with 8 key-value heads of size 128, so 160 KiB per
position. Measured on 2026-11-25 for `rocinante-x-12b` with about 850 MiB in use by other programs: a card peak of 9,412 MiB
at 8192, and of 10,056 MiB at 12288, a margin of 2,226 MiB ([evidence](verification/2026-11-25-gpu-tuning.md)). P02.7
measured a peak of 10,058 MiB at 12288 over a baseline of 841 MiB, a footprint of 9,217 MiB; plus 5 % it gives the
catalog's `vram_preferred_mib` of 9,678 for both Rocinante profiles. `vram_required_mib` keeps the planning value
6,000, because no load with fewer layers on the GPU was measured
([evidence](verification/2026-11-25-p02-7-vram-tuning.md)).

- **SWA padding** ([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)) serves only the
  sliding-window layers of the `gemma4` family, so it does not apply to the shipped profiles.
- **SmartCache.** Each slot holds a KV snapshot in RAM, about the size of the KV cache in the table above.
- **`MOE_CPU_LAYERS`** serves only a mixture-of-experts profile. Both shipped profiles are dense, so it stays 0.

Weights kept in RAM are copied into the runtime's memory by default, while the file also fills the page cache.
`USE_MMAP=1` maps them from the page cache instead. Both profiles fit in VRAM, and GPU.3 measured no RAM saving for
`rocinante-x-12b` (-54 MiB), so `USE_MMAP` stays 0 ([ADR 0030](decisions/0030-koboldcpp-efficiency-levers.md)).
