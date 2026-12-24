# ADR 0092: Voice messages with two local speech models on the CPU

Status: accepted (2026-12-24). Amends: [requirements](../requirements.md) R-STK-04, R-STK-05 and R-MOD-06 and the
non-goal on speech models. Owner requests of 2026-12-24: voice messages from the user and from the character, always with
local models, with voices that stay the same and suit each character, and recording from the phone.

## Context
- Speech was a non-goal of 1.0, and R-MOD-06 allows one text and one image model and no other.
- The graphics card is full: the default text model peaks at 10,058 of 12,282 MiB
  ([evidence](../verification/2026-11-25-p02-7-vram-tuning.md)), and an image needs the card alone. A switch from text to
  image and back took about 42 s ([GPU orchestration](../gpu-orchestration.md)). Speech cannot wait for that.
- Two small models made for the CPU cover Italian. Cohere Transcribe 2 Nano (528 MB, Apache 2.0) has a published word error
  rate of 2.25 % on Italian read speech, and needs about 2 s for 35 s of audio on an 8-core laptop processor
  ([numbers of the engine](https://github.com/handy-computer/transcribe.cpp/blob/main/docs/models/cohere-transcribe-2.0-nano.md)).
  Supertonic 3 (145 MB, weights under Open RAIL-M) has ten fixed voices, five female and five male
  ([model](https://huggingface.co/Supertone/supertonic-3)).
- The owner authorized these two models on 2026-12-24, and no other. Voices designed from a description, with Qwen3-TTS, wait for a
  measurement on the owner's card and a new authorization.

## Decision
- A new service, `lyrveil-speech`, runs both models on the CPU: no graphics card, no published port, the internal network of
  the runtimes only, the models read-only, no access to the data. Docker Compose starts it, not the orchestrator, so the
  Docker allowlist and the exclusive use of the card do not change.
- It is optional. When it is missing or fails, text and images work as before.
- The models are downloaded only when asked, with their license shown first.
- Sound travels and is stored in one format, WAV with 16-bit mono samples. The browser converts what it recorded, so the server never
  decodes a compressed file from outside.
- A voice message is a text message with its sound beside it: search, memory, summaries and prompts read the text.
- Nothing accepts a sample of a voice, so nobody can be imitated. All voices are adult. A character's voice message says that the voice is generated.

## Alternatives
- Speech inside KoboldCpp, which has both functions: it would take video memory from the text model, one lock serves
  every generation, and a failed speech model ends the process with the status that the orchestrator reads as a full card.
- Speech on the card, in its own turn: better voices are possible, at the price of two switches for each message.
- Whisper for the transcription: slower on the CPU, and it often writes words that nobody said when the audio holds no
  speech ([Hush-Bench](https://huggingface.co/datasets/udgamlabs/hush-bench)).
- A cloud service: excluded by R-HW-03 and by the owner.
- A smaller audio format: it needs an encoder, a new dependency. Later, if the space matters.
- A small model that finds speech in the audio: a third model. A gate on the energy of the signal comes first.

## Consequences
- Images, volumes and the start gain one service. Its memory limit is 3 GB, on a machine where the owner's text model
  already peaks at 11.0 to 12.4 GiB of the 23.5 GiB that Docker sees ([ADR 0067](0067-keep-the-cuda-kernel-cache-of-the-text-runtime.md)).
- A minute of voice takes about 1.9 MB from the user and about 5.3 MB from a character, in the data and in its backups.
- Ten voices are few: from the sixth woman or the sixth man on, two characters share one.
- Browsers give the microphone only to a secure page, so the phone needs HTTPS: that is a decision of its own.
- Not measured: speed and memory on the owner's computer, the Italian of the ten voices, transcription of names and dialect.
