# Licensing

Status: verified from upstream sources on 2026-11-01. Runtimes and models verified again on 2026-11-05. The speech
models were added on 2026-12-24, the model that reads pictures on 2026-12-26. This page is engineering documentation,
not legal advice.

## Lyrveil

Original code and documentation are licensed under the [Apache License 2.0](../LICENSE). See [ADR 0002](decisions/0002-license-apache-2.md). The repository contains no third-party code, runtime or weights.

## AI runtimes

| Runtime | License | How Lyrveil uses it |
| --- | --- | --- |
| KoboldCpp `v1.124.2` | GNU AGPL v3.0, unless a file states otherwise. Bundled GGML, llama.cpp and stable-diffusion.cpp are MIT, and audio.cpp is Apache 2.0 | Separate process, HTTP only, unmodified |
| ComfyUI `v0.43.0` | GNU GPL v3.0 | Separate process, HTTP only, unmodified |

Consequences:

- The Lyrveil repository holds Dockerfiles that download these programs on the user's machine at build time. It does not distribute them.
- Lyrveil's code talks to them over HTTP and links none of their code, so it stays under Apache 2.0.
- **Anyone who publishes prebuilt `lyrveil/llm` or `lyrveil/image` images distributes AGPL and GPL software.** They must meet those licenses, including offering the corresponding source. The project publishes no such images in 1.0.
- A modified KoboldCpp offered over a network would fall under AGPL section 13. Lyrveil does not modify it.

PyTorch and the NVIDIA CUDA libraries installed in those images keep their own licenses. Lyrveil does not redistribute them.

## Models

Weights are never in the repository or in an image. `setup.cmd` and `scripts\lyrveil.cmd models` show the notice of each profile
they download and ask for acceptance first. Each profile's license is also in the [catalog](models.md).

Delivered for `scripts\lyrveil.cmd models` (P01.6c): before any request it prints each profile to download with its
license name and URL from the catalog, and asks once for all of them. `-AcceptModelLicenses` records acceptance without
asking; with no answer, or no console to answer, nothing is downloaded and the command exits 5. Setup does not ask yet:
it does not use the catalog, which is in the image since P02.1a.

Built for the app (P27.3): a download is refused without the acceptance of the licenses, and the setting
`models.accepted_licenses` records the profile, the license, its link and the day. A profile whose license changed in the
catalog counts as not accepted. The dialog of the app shows the license with its link and one line
of what it forbids, from `frontend/src/app/features/models/model-license.ts`: a model that enters the catalog under a new
license gets its line there.

| Profile | Author | License | Base model and its license |
| --- | --- | --- | --- |
| `rocinante-x-12b`, the default text profile | TheDrummer, GGUF by bartowski | **Not stated** on either card | Mistral Nemo Instruct 2407, Apache 2.0 |
| `rocinante-12b-v1.1` | TheDrummer with BeaverAI, GGUF by bartowski | Field `other`, **no terms given** | Mistral Nemo Base 2407, Apache 2.0 |
| `noobai-xl-1.1`, the default image profile ([ADR 0051](decisions/0051-noobai-default-image-profile.md)) | Laxhar Dream Lab | Fair AI Public License 1.0-SD | Illustrious XL v0.1 |
| `juggernaut-xl-ragnarok`, optional, for the realistic characters ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)) | KandooAI | CreativeML OpenRAIL-M | SDXL 1.0, CreativeML Open RAIL++-M |
| `anima-aesthetic-v1.1`, optional, the second choice for the anime characters ([ADR 0108](decisions/0108-the-second-image-model-of-each-style.md)) | CircleStone Labs | **CircleStone Labs Non-Commercial License 1.2**: [private use only](#anima-aesthetic-v11) | NVIDIA Cosmos-Predict2, NVIDIA Open Model License |
| `juggernaut-moss-v1`, optional, the second choice for the realistic characters ([ADR 0108](decisions/0108-the-second-image-model-of-each-style.md)) | KandooAI, text encoder and VAE converted by Comfy-Org | Apache 2.0 | MOSS-Image by OpenMOSS, Apache 2.0 |
| `cohere-transcribe-2.0-nano`, optional ([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)) | Cohere and Cohere Labs, GGUF by handy-computer | Apache 2.0 | None |
| `supertonic-3`, optional ([ADR 0092](decisions/0092-voice-messages-with-two-local-speech-models.md)) | Supertone, ONNX conversion for sherpa-onnx by csukuangfj2 | BigScience Open RAIL-M, dated August 18, 2022 | None |
| `wd-swinv2-tagger-v3`, optional ([ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md)) | SmilingWolf | Apache 2.0, as the card says | None named on the card. Trained on pictures of Danbooru |

The Apache 2.0 Gemma 4 profiles (`gemma-4-26b-a4b`, `gemma-4-12b`) and `orion-26b-a4b` left the catalog on
2026-11-25 ([ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md)). Illustrious XL v2.0 and v1.0, under CreativeML
Open RAIL licenses, left it on 2026-12-24 ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)).
Their terms still hold for whoever keeps the files.

### Profiles with terms not stated

For `rocinante-x-12b` and `rocinante-12b-v1.1`, the finetune's own terms are not stated. Their base models are under
Apache 2.0. Therefore:

- Lyrveil never redistributes the files. Users download them from their public upstream repositories.
- The user is responsible for deciding whether their use is acceptable.
- Any commercial use or redistribution needs clarification from the author first.
- Since ADR 0045 the default text profile is one of them, so no text profile with stated terms is in the catalog. The
  license acceptance step of `scripts\lyrveil.cmd models` shows this before any download.

### Open RAIL licenses

SDXL and many models made from it, Juggernaut XL Ragnarok among them, are under a CreativeML Open RAIL license, and
Supertonic 3 is under a license of the same family. They carry the same kind of use restrictions. Summary in our words. Read the license itself.

- **Use restrictions apply to every user.** The model and derivatives must not be used to break the law, exploit or
  harm minors, spread false information intended to harm others, spread harmful personal information, defame or
  harass, make fully automated decisions that adversely affect legal rights, discriminate, exploit vulnerabilities of
  groups, give medical advice or interpret medical results, or produce information for justice, law-enforcement,
  immigration or asylum processes.
- **Output.** The licensor claims no rights in generated images. Users are responsible for their output and its use.
- **Distribution.** Distributing the model or derivatives, including hosting for third parties, requires passing on
  the restrictions, a copy of the license and modification notices. Lyrveil does not distribute it. LAN or hosted use is
  unsupported.

### NoobAI-XL 1.1

The Fair AI Public License 1.0-SD has its own list of prohibited uses, similar in kind to the one above. A modified
model that is distributed must carry the same license and make its source available, and notices must be kept.
Lyrveil uses the file unmodified and does not distribute it.

The [model card](https://huggingface.co/Laxhar/noobai-XL-1.1) adds terms of its own, read again on 2026-12-24. They forbid
every commercial use of the model, of models made from it and of the pictures it draws. They also ask who shares its work
to share the prompts and the workflow too. Private use is allowed.

### Anima Aesthetic v1.1

The model may be used for private purposes only. The catalog links the
[license](https://huggingface.co/circlestone-labs/Anima/blob/1bb9a04f43992ebb2ad28bcdb79bf14fc6ddf101/LICENSE.md) at a
fixed commit, read on 2026-12-24. Read it yourself. Summary in our words:

- **The model.** Personal use, research, private entertainment and hobbies are allowed. Every commercial or production use
  of the model needs another license from its author.
- **Output.** The licensor claims no rights in the pictures. They may be used for any purpose, also a commercial one, that
  the license does not forbid.
- **Use restrictions apply to every user.** Nothing unlawful, fraudulent, defamatory or abusive, no sexual content about
  minors, no intimate picture of a person without consent, and nothing that violates the rights of others, the rights of a
  person over their own likeness included.
- **Distribution.** Whoever passes the model on must add a copy of the license and its attribution notice. Lyrveil
  downloads the files unmodified and does not distribute them.
- It is a derivative of NVIDIA Cosmos-Predict2, so the NVIDIA Open Model License holds for that part. Built on NVIDIA
  Cosmos.

### Supertonic 3

The catalog links the license of the original model, at a fixed commit. The converted files are in another repository,
which carries the MIT license of Supertone's sample code: the weights stay under the terms of the original model. Supertone
has ended the development of the model and now offers its files under the name `supertone-oss-archive`. The linked page still
answered on 2026-12-24. Read the license itself. Summary in our words:

- **Use restrictions apply to every user.** They are those of the Open RAIL family above, and two more matter for a
  voice. The model must not be used to impersonate a person without consent. Content it generates must not be spread
  without a clear statement that a machine made it.
- **Output.** The licensor claims no rights in the generated sound. Users are responsible for their output and its use.
- **Distribution.** Distributing the model, or hosting it for third parties, requires passing on the restrictions, a copy
  of the license and modification notices. Lyrveil downloads the files unmodified and does not distribute them.

Lyrveil accepts no sample of a voice, so it cannot imitate a person (R-VOC-06).

Lyrveil's safeguards support the restrictions on minors ([ADR 0018](decisions/0018-adult-only-characters-and-content-safeguards.md)).
They do not replace the user's obligations.

## Application dependencies

Versions and individual licenses are in [Technology choices](technology.md). All runtime dependencies use permissive licenses.

| License | Packages include |
| --- | --- |
| MIT | FastAPI, Pydantic, SQLAlchemy, Alembic, Angular, Pillow (MIT-CMU), structlog (dual), transcribe-cpp, onnxruntime, PSScriptAnalyzer (development only) |
| BSD-3-Clause | Uvicorn, HTTPX, websockets, snowballstemmer, nvidia-ml-py, protobuf, NumPy (with parts under other licenses, below) |
| Apache-2.0 | RxJS, TypeScript, python-multipart, tzdata, sherpa-onnx, flatbuffers, Pester (development only) |
| PSF-2.0 | Python |
| MPL-2.0 | Hypothesis and `@axe-core/playwright`, development only |
| GPL-3.0 | shellcheck, development only, not distributed |

Four packages of the [speech service](technology.md#speech-service) bring compiled libraries with terms of their own.
Pip installs them on the user's computer when the image is built, and Lyrveil does not distribute that image.

| Package | Library inside | License |
| --- | --- | --- |
| `sherpa-onnx` | ALSA (`libasound`), loaded as a separate file | LGPL-2.1-or-later |
| `sherpa-onnx-core` | ONNX Runtime | MIT |
| `onnxruntime` | Eigen, and the libraries listed in `ThirdPartyNotices.txt` of the package, among them curl, Mbed TLS and SQLite for the telemetry that Lyrveil switches off | MPL-2.0 for Eigen. The list names no GPL or LGPL part; Mbed TLS is taken under Apache-2.0 |
| `numpy` | OpenBLAS with LAPACK, and the GCC runtime library `libgfortran` | BSD-3-Clause, and GPL-3.0 with the GCC runtime exception |

**Whoever publishes a prebuilt `lyrveil/speech` image distributes these files** and has to meet their terms, as for the two
[AI runtimes](#ai-runtimes).

### Policy

`node scripts/notices/generate.mjs` writes `THIRD_PARTY_NOTICES.md` from the `uv.lock` files, `pip-licenses` reports (`scripts/notices/reports/`) and the `package-lock.json` files (their `license` fields, because `license-checker-rseidelsohn` could not be run in the build session). It lists every locked dependency and exits 1 when a production license is outside the table below and has no ADR-backed entry in `scripts/notices/policy.json`. `--check` fails on a stale file. Three reviewed exceptions are recorded in [ADR 0044](decisions/0044-accept-certifi-pillow-and-tslib-licenses.md): `certifi` (MPL-2.0, used unmodified), `pillow` (MIT-CMU) and `tslib` (0BSD).

Two production packages of the speech service are accepted by
[ADR 0111](decisions/0111-accept-the-licenses-of-numpy-and-sherpa-onnx.md):

- `numpy` 2.5.5 declares `BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0`. 0BSD and CC0-1.0 are not in the table below. Both
  ask for nothing, not even a notice.
- `sherpa_onnx` 2.0.4 declares `Apache licensed, as found in the LICENSE file`, which is no license name. That file, in the
  package, is the text of the Apache License 2.0, and `sherpa-onnx-core` declares `Apache-2.0`.

| Scope | Allowed | Otherwise |
| --- | --- | --- |
| Production Python and npm packages | MIT, BSD, ISC, Apache-2.0, PSF, Zlib, Unlicense, OFL for fonts | Refused until reviewed in an ADR (reviewed: certifi MPL-2.0, pillow MIT-CMU, tslib 0BSD, numpy, sherpa_onnx) |
| Development only | Also MPL-2.0 and GPL tools that are not distributed | Listed |

`ng build` writes `3rdpartylicenses.txt` to the frontend bundle, and the frontend image serves it.

## Fonts

All are bundled from `@fontsource` packages, unmodified.

| Font | License | Use |
| --- | --- | --- |
| Inter | SIL OFL 1.1 | All text: interface, messages, titles and the brand |
| JetBrains Mono | SIL OFL 1.1 | Code, keyboard keys, identifiers and diagnostics |

Pixelify Sans, the title font of the first look, left the app with P13.2 ([ADR 0057](decisions/0057-obsidian-bloom-2.md)); its package is no longer a dependency, and the notices no longer list it.

The OFL license text ships with the fonts in the image. P08 records package versions, file hashes and license texts in the notices.

## Graphic assets

The icons are Lucide 1.92.0 from the `lucide-static` package, under the ISC License; the icons Lucide derived from Feather are under the MIT License (Copyright (c) 2013-present Cole Bemis). Since P13.3 they replace the original pixel icons ([ADR 0057](decisions/0057-obsidian-bloom-2.md)). Only the icons in use go into the shipped sprite `assets/icons/sprite.svg`, with their drawing unchanged: the build re-serializes each icon as a `<symbol>` with the same shapes and stroke attributes. The sprite opens with the package's full license text, ISC and MIT parts included; the notices list the package. The logo is original, drawn for Lyrveil and licensed under Apache 2.0. README screenshots use only the original demo characters and synthetic data. Generated demo images use the default image profile and follow its license above. P08 records their prompts and the profile. The chat wallpaper `frontend/src/assets/images/wallpaper-wide.webp` (since P13.7, 1216 x 832, 53 KB; behind the chat placeholder and, since P13.8, the conversation) is such an image: a room with no people, rendered locally with NoobAI-XL 1.1, the default image profile, for the redesign prototype that the owner approved ([ADR 0057](decisions/0057-obsidian-bloom-2.md)), then converted from PNG to WebP without its generation metadata. It follows that profile's license above.

The [sound effects](design-system.md#sound) are recipes in `frontend/src/app/core/audio/sound-recipes.ts`, written for
Lyrveil and licensed under Apache 2.0. No recording and no sample is used.

## Data files

The image [tag vocabulary](image-generation.md#tag-vocabulary), the Italian pattern lists under `prompts/` and the quality
scripts' conversations are original work under Apache 2.0. The vocabulary lists common descriptive English words, such as
`short hair`, with Lyrveil's own categories and Italian aliases. It copies no descriptions, wiki text or tag counts from
image boards or their datasets. The token counts are computed by Lyrveil with ComfyUI's tokenizer.

## Docker and NVIDIA

Docker Desktop and the NVIDIA driver are prerequisites that the user installs. They have their own terms. Docker Desktop is free for personal use, and larger organizations should check its subscription terms. Lyrveil distributes neither.

## Names

KoboldCpp, ComfyUI, Gemma (named by the `gemma4` template family), Rocinante, Illustrious, NoobAI, Anima, CircleStone Labs, Cosmos, Juggernaut, MOSS-Image, Mistral, Cohere, Supertonic, NVIDIA, CUDA, Docker and Angular are names of their owners, used only to describe compatibility. Lyrveil is not affiliated with them.

## Attribution

The README acknowledges these projects: KoboldCpp and KoboldAI Lite, llama.cpp and GGML, ComfyUI, Rocinante X and
Rocinante by TheDrummer, the GGUF files by bartowski, Mistral Nemo by Mistral AI, Illustrious XL by OnomaAI Research,
NoobAI-XL by Laxhar Dream Lab, Anima by CircleStone Labs, Juggernaut Moss by KandooAI, MOSS-Image by OpenMOSS, Stable
Diffusion XL by Stability AI, Cohere Transcribe 2 Nano by Cohere, Supertonic 3 by Supertone, WD SwinV2 Tagger v3 by
SmilingWolf, Inter, JetBrains Mono, and Lucide with its Feather part.
