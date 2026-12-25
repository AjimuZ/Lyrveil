# Lyrveil

**A private messaging app where the contacts are AI characters you create. It runs entirely on your own computer.**

> **Project status (2026-11-20): software delivered, hardware acceptance pending, not released as 1.0.** The screenshots below were added after the release-audit steps P09.1 to P09.3.
>
> **Earlier status note (2026-11-09): in development, not released.** The application code exists: the backend, the GPU orchestrator, the Angular interface, the Docker images and the Windows scripts. Phases P01 to P07 of the [roadmap](docs/roadmap.md) are built and passed their automated tests with fake text and image runtimes. **No real model has run yet**: the hardware checks of phases P02 to P06 (a real reply, a real image, the GPU hand-over) and the quality measurements are pending, so the speed, memory and quality claims below are targets, not results. `start.cmd` does not yet start the orchestrator, so a conversation on a real installation does not yet get a model reply (see [Starting](#starting)). The release audit (P09) has not run.

**In italiano.** Lyrveil è un'applicazione di messaggistica simulata e completamente locale. Crei personaggi con una propria identità, memoria e stile, chatti con loro in italiano e ricevi anche immagini generate. Nessun dato lascia il tuo computer. Il progetto è in sviluppo e non è ancora stato rilasciato: nessun modello reale è stato ancora provato.

## Screenshots

Taken by a script from the real models, Rocinante X 12B for text and NoobAI-XL 1.1 for images, on a separate data volume ([Demo screenshots](docs/screenshots.md)). The five characters are original, adult women drawn on familiar anime archetypes: Kaede the tsundere pastry chef, Yuki the kuudere book restorer, Natsumi the genki swimming instructor, Sayo the dandere illustrator and Reika the ojou-sama gallery director. Their avatars, Kaede's cake picture and every reply are model output, unedited. The interface is shown in English; it also ships in Italian, the default.

![The chats screen at 1440 px: the list of five chats, a conversation with Kaede Morimoto ending with the cake picture she sent, and her docked details](docs/images/screenshots/chats.png)

![The chat list on a phone, with the five characters' avatars, the bottom navigation and the new chat button](docs/images/screenshots/phone-chats.png)

![The characters screen with the five characters as cards, each with its generated avatar](docs/images/screenshots/characters.png)

![The scenarios screen with the scenario The festival cake for Kaede Morimoto](docs/images/screenshots/scenarios.png)

![The AI models screen with the text and image models in use](docs/images/screenshots/models.png)

![The images screen with the five avatars and Kaede's cake picture](docs/images/screenshots/gallery.png)

More shots, at 1024, 768 and 390 px and of the profile and settings, are in [Demo screenshots](docs/screenshots.md#shots-not-in-the-readme).

Regenerate them with `npm run screenshots:showcase` from `tests/e2e` (it needs the GPU and the default models; see [Demo screenshots](docs/screenshots.md#showcase-regenerate-from-the-real-models)), or the layouts alone with `npm run screenshots` against the Compose test project.

## Features

These describe version 1.0. Each is built and tested against fake runtimes, except where [Limitations](#limitations) says otherwise; none has been seen with a real model.

- **A familiar messenger.** Contacts, unread counts, typing indicators, streaming replies, day separators, images in chat, alternatives, editing and search.
- **Characters with depth.** Identity, personality, communication style and visual profile, described in words rather than sliders. Example lines show how each character writes, and a wardrobe holds their outfits. Create them by hand, or from a natural-language description. Versioned, and exported or imported as a file or as a picture that carries the whole character.
- **Persistent memory.** Characters remember facts, events and how your relationship has changed, across restarts and very long conversations, without any extra model.
- **Consistency with any verified model.** Characters keep their name, age, grammatical gender, `tu` or `lei`, reply length and style whichever catalog text model you choose. A short reminder before each reply and the same reply rules for every model keep them steady, and each catalog model must pass the same scripted conversations. Characters do not know what you said in another chat.
- **Memory you can see and correct.** The Memory Studio shows what a character remembers, where it came from and how sure it is.
- **Images as messages.** Ask in Italian and get an image in the chat. Images stay available when the image runtime is off.
- **Automatic GPU handling.** The text and image models take turns on a single 12 GB card. Messages sent meanwhile are saved and answered afterwards.
- **Optional proactive messages.** Off by default, and switched on in the settings and then in each chat, with quiet hours and limits. No such message from a real model has been read yet.
- **Italian first.** Interface, characters and memories default to Italian. Each character or chat can use another language.
- **Offline and private.** No account, no cloud, no telemetry.

## Architecture

```mermaid
flowchart LR
  B["Browser"] -->|"127.0.0.1:4200"| F["lyrveil-frontend<br/>Angular, nginx"]
  F --> K["lyrveil-backend<br/>FastAPI, SQLite, jobs, memory"]
  K --> O["lyrveil-orchestrator<br/>GPU state machine"]
  K --> L["lyrveil-llm<br/>KoboldCpp + text model"]
  K --> I["lyrveil-image<br/>ComfyUI + image model"]
  S["lyrveil-speech, optional<br/>two speech models on the CPU"]
  O -.->|"start, stop"| L
  O -.->|"start, stop"| I
```

Three services are always on. The two AI runtimes never run together. The speech service is optional, runs on the processor and is not used by the app yet. Details are in the [architecture document](docs/architecture.md).

## Hardware requirements

| Item | Target | Reduced tier |
| --- | --- | --- |
| Operating system | Windows 11 with WSL2 | Same |
| GPU | NVIDIA RTX 4070, 12 GB | Same |
| RAM | 32 GB, with [`.wslconfig`](docs/operations.md#wsl2-memory) | 16 GB, with `.wslconfig` and swap |
| Disk | 50 GB free for setup | 40 GB |
| Software | Docker Desktop with WSL2 backend, Git for Windows | Same |

See the [full requirements](docs/operations.md#requirements).

## Installation

Everything runs from Windows, in PowerShell or with a double click. Docker Desktop runs the containers
in its own virtual machine, which you never open. The steps below were run against test projects with fake runtimes,
not yet against the real models and GPU.

```powershell
git clone https://github.com/AjimuZ/Lyrveil.git $env:USERPROFILE\Desktop\projects\lyrveil
```

```powershell
cd $env:USERPROFILE\Desktop\projects\lyrveil
```

```powershell
.\setup.cmd
```

`setup.cmd` checks the system, creates the data and models volumes and `.env`, builds the images and creates the runtime
containers without starting them. It downloads no models. Once the application runs, its chat list
offers the text and image models that are missing, shows their licenses for your acceptance and downloads them with
verification. `scripts\lyrveil.cmd models` does the same from PowerShell, and
`scripts\lyrveil.cmd models -List` shows what is present.
Conversations and models are kept in Docker volumes for speed, and a daily backup is copied to
`Documents\Lyrveil\backups`.

## Configuration

Settings live in `.env`, in the launch files and in the application's settings screens. The defaults need no changes. See [Configuration](docs/configuration.md).

## Starting

```powershell
.\start.cmd
```

Then open `http://localhost:4200`. The other commands are `.\stop.cmd`, `.\restart.cmd`, `.\status.cmd` and `.\logs.cmd`.

For everyday use, double-click `launch.cmd` (or a desktop shortcut to it): it rebuilds the images from the cache,
starts Lyrveil, opens it in a window of its own, and stops everything when you close that window or its console. See
[`launch.cmd`](docs/operations.md#launchcmd).

To use it from a phone or tablet on the same home Wi-Fi, as an app on the Home Screen, turn on access from the home
network, by hand in `.env` or with `.\scripts\lyrveil.cmd phone`, which also turns on HTTPS, and pair the device once: see
[Use from a phone](docs/operations.md#use-from-a-phone). It stays local: nothing goes through the internet, and away from
home the app does not open.

As of 2026-11-09, `start.cmd` starts the backend and the frontend only. It does not start the orchestrator, which
controls the text and image runtimes, so the app opens for reading and editing, but a message gets no reply from a real
model. The tests start a fake orchestrator themselves. See [Operations](docs/operations.md#startcmd).

## Supported models

You choose the active text and image models in **Impostazioni > Modelli AI**, from a catalog of verified profiles: one
text model, and one image model for each style of character, anime or realistic. Files are downloaded on your machine from
their upstream repositories, pinned by revision and hash, and they are never included in this repository or in a Docker
image. The full catalog, with licenses and memory estimates, is in the [model catalog](docs/models.md).

| Use | Default | Size | Other profiles | Runtime |
| --- | --- | --- | --- | --- |
| Text, 32 GB and 16 GB | [Rocinante-X 12B](https://huggingface.co/bartowski/TheDrummer_Rocinante-X-12B-v1-GGUF), Q4_K_M | 7.48 GB | Rocinante 12B v1.1 | [KoboldCpp](https://github.com/LostRuins/koboldcpp) |
| Anime images | [NoobAI-XL 1.1](https://huggingface.co/Laxhar/noobai-XL-1.1) | 7.11 GB | None | [ComfyUI](https://github.com/Comfy-Org/ComfyUI) |
| Realistic images, only on request | [Juggernaut XL Ragnarok](https://huggingface.co/Kandoo/Juggernaut-XL-Ragnarok) | 7.11 GB | None | [ComfyUI](https://github.com/Comfy-Org/ComfyUI) |

Images render in two passes by default (**Alta**): a first pass near one megapixel, then a refinement pass at 1.5 times
the size, up to 1248 x 1824. **Rapida** renders one pass in about a third of the time.

## How memory works

Every message stays in the database. Every 8 to 12 messages, or at significant events, the loaded text model proposes structured memories. Code validates them, and keeps facts apart from inferences, fiction and temporary information. When a fact changes, the old version stays in the history and the new one is used.

Before each reply, SQLite FTS5 finds the relevant memories, and a builder composes the prompt within the token budget. A long conversation also gets progressive summaries. Read the [memory engine](docs/memory-engine.md).

## How images work

You ask for an image, in Italian if you like. The text model describes the scene in a fixed structure: framing, expression, pose, place, lighting and outfit. Code adds the character's fixed look and builds the English prompt from an original tag vocabulary, so the character looks the same whichever text model is active. The character also writes the message that comes with the image, in its own voice. Then the text model stops, the image runtime starts and renders, the file is stored and appears in the chat, and the text model returns. Anything you write meanwhile is saved and answered afterwards. Read [image generation](docs/image-generation.md) and [GPU orchestration](docs/gpu-orchestration.md).

## Limitations

These are expected in version 1.0:

- One user on one machine. Other devices on the home network can use it once paired; there is no remote access from
  outside the home.
- NVIDIA GPUs on Windows with WSL2 are the only tested target.
- Switching between text and image models is expected to take up to a couple of minutes.
- Other programs using the GPU can delay or block loading a model. Lyrveil tells you, and never closes them.
- Keeping a character's look consistent across images is best-effort. The same structured identity is used every time, but without reference images the model can still vary the face and small details.
- No model card names Italian among its supported languages. Quality is measured, and known limits will be recorded here.
- Custom text models can be used, but only catalog profiles are checked for consistency.
- Characters must be adults, and the safeguards are best-effort filters.
- Data is not encrypted by Lyrveil. Use disk encryption.
- Conversations and models are stored in Docker volumes, not in visible folders. Resetting or uninstalling Docker Desktop deletes them. The daily backup copied to Windows limits the loss to one day.
- All characters are simulated by AI models. They can be wrong, and are not a source of advice.

## Troubleshooting

The [troubleshooting table](docs/operations.md#troubleshooting) covers GPU access, memory, line endings, ports, model verification and stuck states.

## Licenses

Lyrveil's original code and documentation are under the [Apache License 2.0](LICENSE). The runtimes and models have their own terms, and **you must review them before use**:

| Component | License |
| --- | --- |
| KoboldCpp | GNU AGPL v3.0 |
| ComfyUI | GNU GPL v3.0 |
| Rocinante-X, the default text model, and Rocinante, optional | No terms stated on their cards. Base models under Apache 2.0 |
| NoobAI-XL 1.1, the default image model | Fair AI Public License 1.0-SD, including use restrictions |
| Cohere Transcribe 2 Nano, optional, for speech | Apache License 2.0 |
| Supertonic 3, optional, for speech | BigScience Open RAIL-M, including use restrictions |

Details and obligations are in [Licensing](docs/licensing.md).

## Contributing and security

See [CONTRIBUTING](CONTRIBUTING.md) and [SECURITY](SECURITY.md). All documentation is indexed in [docs/README.md](docs/README.md).

## Acknowledgements

Lyrveil builds on the work of these projects: [KoboldCpp](https://github.com/LostRuins/koboldcpp) and KoboldAI Lite, [llama.cpp](https://github.com/ggml-org/llama.cpp) and GGML, [ComfyUI](https://github.com/Comfy-Org/ComfyUI), Rocinante-X and [Rocinante](https://huggingface.co/TheDrummer/Rocinante-12B-v1.1) by TheDrummer, the GGUF quantizations by bartowski, [Mistral Nemo](https://huggingface.co/mistralai/Mistral-Nemo-Base-2407) by Mistral AI, [Illustrious XL](https://huggingface.co/OnomaAIResearch) by OnomaAI Research, the base of [NoobAI-XL](https://huggingface.co/Laxhar/noobai-XL-1.1) by Laxhar Dream Lab, Stable Diffusion XL by Stability AI, [Cohere Transcribe 2 Nano](https://huggingface.co/CohereLabs/cohere-transcribe-2.0-nano) by Cohere, [Supertonic 3](https://huggingface.co/Supertone/supertonic-3) by Supertone, the Inter and JetBrains Mono typefaces, and the [Lucide](https://lucide.dev) icons, which include icons from Feather.
