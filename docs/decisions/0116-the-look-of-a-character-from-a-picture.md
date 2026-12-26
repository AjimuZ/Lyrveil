# ADR 0116: The look of a character from a picture

Status: accepted (2026-12-26). Amends: [requirements](../requirements.md) R-MOD-06 and the non-goal on vision models,
and [ADR 0092](0092-voice-messages-with-two-local-speech-models.md), whose service gets a third model. Owner request of
2026-12-26: a picture as a reference in the character editor. The owner authorized the model and ONNX Runtime the same
day.

## Context
- A character is drawn from words: the text of its look and the English tags that follow it. Who already has a drawing of
  the character must describe it by hand.
- No code in Lyrveil can tell what a picture shows: neither a real person, nor somebody who looks like a minor. The checks
  read texts and tags only ([Security](../security.md#content-safeguards)).
- R-IMG-15: no function takes a photo of a person as a model for a face. An image model that starts from the pixels, with
  img2img, IP-Adapter or a face model, carries the face over, and nobody can check whose face it is.
- The video card is full with one model. A vision model in the text runtime would cost two model loads for each picture.

## Decision
- **Only words pass.** A small model reads the picture and Lyrveil proposes hair, eyes, skin and beard, distinctive marks,
  accessories and clothes, as text and as tags of the vocabulary. The user corrects them, and the portrait is drawn from
  the words as before: the same look on another face. The shape of the face, the body, the age and the name are never
  proposed. For a new character the same words go to the text model with the user's description, so that the life it
  invents agrees with the look, and then over the card it wrote, because it does not always copy them.
- **The model is WD SwinV2 Tagger v3** (467 MB, Apache-2.0). It gives a probability to each word of a fixed list, so it
  cannot write a sentence, name a person or follow an instruction hidden in a picture. It is optional and comes only when
  asked for, like the speech models.
- **It runs on the processor, in `lyrveil-speech`**, which has what it needs: the internal network only, the models
  read-only, no access to the data, a model that loads at the first use and leaves after 5 minutes. The service keeps its
  name. It gets the pixels of a picture of 448 by 448 and answers numbers; the meaning of the numbers is in the backend.
- **A closed list decides what may be proposed** (`images/vocabulary/look.v1.json`). What is not in it is not written:
  underwear, swimwear, school uniforms and the names of drawn characters that the model also knows are left out on purpose.
- **Refused**: a picture that the model finds explicit, and one in which it finds a child, with a lower threshold than the
  one of the proposals. A picture with nobody or with several people proposes nothing.
- **Nothing is kept.** The picture is decoded, read and thrown away. It is no asset, no job and no log line, and no volume
  holds it: a file over 1 MB waits in the `/tmp` of the backend's container, which is memory, until its request ends. The
  browser keeps the words, not the picture.
- **The page says it**: the face is not copied, use drawings or invented characters, not the photo of a real person.
- **ONNX Runtime 1.32.0** (MIT) runs the model. Its telemetry, on by default in this version, is switched off in the image
  and in the code, and the service has no route to the Internet.

## Alternatives
- img2img, IP-Adapter, PhotoMaker or FLUX.2 klein on the uploaded picture. Rejected for the reasons above. They stay
  possible for pictures that Lyrveil drew itself, whose origin is known (P26.9).
- Qwen3-VL in the text runtime. It writes whole sentences and also describes a face, but it needs a switch of the card
  for each picture, 3 to 6 GB of files, and a rule for each thing it may write. It can come later if the words of the
  tagger are too poor.
- PixAI Tagger v1.0. Better in its own benchmark, but it takes 5 to 11 s and up to 9.4 GB of memory on a desktop
  processor, and the license of the part it is built on is not clear.
- A service of its own. One more image and one more container for a model that works for a second now and then.
- Keeping the picture as a reference asset. It would store what may be the photo of a real person, for no use.

## Consequences
- **The model learned from drawings.** How well it reads a photograph has not been measured, here or by its author. It
  has no word for auburn or silver hair, hazel or amber eyes, and few for a build. The user corrects.
- **Nothing recognises the photo of a real person.** Only coarse words can pass, none of which is a face, and the page asks
  not to use one. This limit is written in [Security](../security.md#real-people).
- A drawing of an adult in a childlike style can be refused.
- Three models can be in the memory of the service at once, under its limit of 3 GB. Time and memory on the owner's
  computer have not been measured: [Checks still to run](../pending-checks.md#images).
- Tests: T-MOD-11, T-CHR-23, T-CHR-24 and T-CHR-25 ([Testing](../testing.md)).
