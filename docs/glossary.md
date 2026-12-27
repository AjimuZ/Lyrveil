# Glossary

| Term | Meaning |
| --- | --- |
| Age band | The English tags after `adult` that show a character's apparent age in images, derived from age and subject tag. |
| Anchor | Block 9 of the prompt: a short reminder of name, age, gender, main traits, address form, length and style, placed right before the current message. |
| Assisted creation | A character sheet drafted by the text model from a natural-language description, then edited by the user. |
| Autofit | KoboldCpp's `--gpulayers -1`: it chooses how many layers fit in free VRAM. |
| Canonical data | The character definition. Only an explicit user action changes it. |
| Checkpoint (summary) | One versioned summary of a message range. |
| Checkpoint (image) | The SDXL model file of an image profile, loaded by ComfyUI. The profile in use depends on the style of the character. |
| Character Card | The free-text character format of other applications, versions V1, V2 and V3. Lyrveil read and wrote it from P10 ([ADR 0047](decisions/0047-character-card-import-and-export.md)) and no longer imports or exports it since [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md). Since P32 such a card, `ai_card` in the code, is the text that a new character can be written from ([ADR 0119](decisions/0119-a-character-that-starts-from-a-character-card.md)). |
| Character picture | A PNG ending in `.lyrveil.png` whose image is a character's primary avatar and whose `lyrveil.character` chunk holds the whole character file. Lyrveil imports and exports it ([ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md)). |
| ComfyUI | The image runtime. Lyrveil sends it fixed workflows over HTTP. |
| Consistency Engine | Rules that keep a character coherent: state updates, the reply normalizer, reply checks, canonical protection. |
| Consistency protocol | T-QLT-05: scripted conversations that check identity, gender, address form and length on every catalog text profile. |
| ContainerGate | The orchestrator module and only code that talks to the Docker socket. |
| Content guard | Deterministic checks that refuse content involving minors and enforce the adult-only rule. |
| ContextBuilder | Assembles the prompt for one reply within the token budget. |
| Corrected check | A reply check (V6, V10, V11) that stops the stream and regenerates once with a corrective note. |
| Desired mode | The runtime the backend wants on the GPU: `llm`, `image` or `none`. |
| DRY | A sampler that penalizes repeated token sequences. |
| Dynamic context | State, time, memories and the anchor, placed in a fixed frame inside the last user turn, so that older parts of the prompt stay cached. |
| Episode | A significant event in a conversation, with sources and links. |
| Foreground, background job | Foreground work has a waiting user. Background work runs only when idle and never changes the GPU mode. |
| GBNF | The grammar format KoboldCpp uses to constrain output. |
| Grammatical gender | How a character speaks of itself in Italian, and how characters address the user: `femminile`, `maschile` or `non_indicato`. |
| Group chat evaluation | T-QLT-11: scripted chats of two characters, or of three, that measure whether one text model keeps their voices apart and what a change of speaker costs. Groups were built before it runs ([ADR 0090](decisions/0090-group-conversations.md), [ADR 0120](decisions/0120-larger-groups.md)). |
| Identity candidate | Something that might change canonical data. It is stored and shown for review, and never applied automatically. |
| KoboldCpp | The text runtime. It loads the active text profile's GGUF file and offers an HTTP API. |
| Launch level | `A`, `B` or `C`: context and batch values derived from the profile, lowered after out-of-memory failures. |
| Lease | Short-lived permission to use the current runtime. It works as the global GPU lock. |
| Length band | The reply length class of a character, `brevissimi` to `lunghi`, which sets `max_length` and the anchor's length text. |
| Lore book | A set of lore entries: a character's own book or a world. Planned for version 1.1. |
| Lore entry | Reference text written by the user that enters a reply when one of its keywords appears in the recent messages, or always when it is constant. Planned for version 1.1 ([ADR 0049](decisions/0049-worlds-and-lore-entries.md)). |
| Memory Engine | Storage, extraction, retrieval and summaries of what a character remembers. |
| Memory Studio | The screen that shows and corrects what a character remembers. |
| Mixture of experts | A model that runs only some of its weights per token. Lyrveil's 26B profiles keep part of the experts in system RAM. |
| Mode | Which runtime is on the GPU. |
| Model profile | A catalog entry for one model file: source, pinned revision, size, hash, license, template and defaults. |
| Model Lifecycle Manager | The orchestrator's state machine that moves the GPU between modes. |
| NVML | NVIDIA's management library. Used here to read device memory. |
| Obsidian Bloom 2 | Lyrveil's design system since P13: a night-mood messaging look with Inter, Lucide icons and WhatsApp's structure on phones ([ADR 0057](decisions/0057-obsidian-bloom-2.md)). It replaced the first Obsidian Bloom, a dark look with pixel-art details. |
| PAG | Perturbed-attention guidance, a core ComfyUI node that P05 measures as an image quality lever. |
| Persona | One identity of the user: name, how characters address them, optional age, appearance and description. Each conversation uses one. Planned for version 1.1 ([ADR 0048](decisions/0048-user-personas.md)). |
| Preflight | Checks of Docker, GPU, memory, disk, directories and models before starting. |
| Proactive message | A message the character sends without a user message. Off by default. |
| Provenance | Where a memory comes from: `stated`, `inferred`, `fictional` or `user_confirmed`. |
| Quality preset | **Alta**, two image passes, or **Rapida**, one pass. A model in several files draws one pass at both, larger at **Alta**. |
| Reply normalizer | Deterministic rules N1 to N6 that remove copied day markers and voice marks, speaker labels, Markdown, unwanted narration and emoji, and fix cut endings, whatever the text model. |
| Sanitizer | The function that strips prompt syntax, such as weights and `embedding:`, from every image tag that comes from a model or a user. |
| Scenario | A reusable starting situation for a conversation. |
| Scope | Whether a memory belongs to one conversation or is shared by a character. |
| Speech service | `lyrveil-speech`, the optional container that turns a recording into text, a text into a voice and the pixels of a picture into scores, on the CPU. |
| Stable prefix | The system text and the history, which stay byte-identical between replies, so KoboldCpp reuses them from its cache. |
| Stage | A durable step of a job. A restart continues from the last finished one. |
| SWA | Sliding-window attention. A model that uses it, such as Gemma 4 (a `gemma4` custom profile since ADR 0045), keeps most layers' cache only for a recent window, which limits how far KoboldCpp can rewind a cached prompt. The catalog profiles do not use it. |
| Tag vocabulary | Lyrveil's original list of English image tags, with categories, Italian aliases and token counts. |
| Tombstone | Hashes left by a deleted memory that block recreating it from the same source. |
| Variant | One version of a message: an edit, a regeneration or an alternative. |
| Volume | A Docker named volume. Lyrveil keeps live data in `lyrveil-data` and model files in `lyrveil-models`. |
| Wardrobe | A character's usual outfit and up to 5 named outfits, each with English tags, chosen per image. |
| Window | The range of messages one extraction analyzes. |
| Working memory | The context built for one reply. It is rebuilt each time. |
| World | A lore book shared by the characters, scenarios and conversations linked to it. Planned for version 1.1. |
