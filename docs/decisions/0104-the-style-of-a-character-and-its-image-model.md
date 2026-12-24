# ADR 0104: The user chooses the style of a character, and each style has its image model

Status: accepted (2026-12-24). Amends: [ADR 0060](0060-one-anime-house-style.md), whose one anime style now belongs to
the anime characters; the image profiles of [ADR 0024](0024-selectable-model-profiles.md); and the format version of the
exchange file.

## Context
- Every picture is anime. The owner also wants characters that look like people in a photograph: invented adults, never
  a real person.
- The style cannot be guessed. The text model that drafts a character does not see the pictures, and a word such as
  "realistica" in the free text of **Stile artistico** once changed the medium of the drawings (ADR 0060).
- Characters, their versions, exported files and stored pictures come from before the choice.
- The catalog held three anime checkpoints. Illustrious XL v2.0 and v1.0 were optional since
  [ADR 0051](0051-noobai-default-image-profile.md), and the owner no longer wants to choose among them.

## Decision
- **The field.** `visual.render_style` of the card is `anime`, the default, or `realistic`. Everything from before is
  anime: the stored characters and pictures through the default of revision `0030`, an old version or file through the
  default of the card.
- **Who sets it.** The user, in **Aspetto** and in the short form of a new character: **Anime** or **Realistico**, with
  a line that says what it changes. The assisted draft has no such field, and neither a draft nor a proposal changes it.
- **Pictures already made stay.** After a save that changes the style, the Creator suggests a new avatar and leads to
  it. It draws nothing by itself.
- **Each picture remembers its style**, in `generated_images.render_style`. A picture is drawn again in the style it
  has, also after the character changed style.
- **The exchange file** has format version 2. Lyrveil reads version 1 as anime. An older Lyrveil refuses version 2 with
  its message that asks for an update, instead of an unknown field.
- **Illustrious XL v2.0 and v1.0 leave the catalog.** A stored choice of one of them means the default, NoobAI-XL 1.1,
  as for every value that names no profile. **Modelli AI** shows which model is in use; no separate notice exists for
  this and none is added. The files on disk are not touched: [Operations](../operations.md#a-model-that-left-the-catalog)
  says how to delete them. The pictures drawn with them stay, and one that is drawn again uses the model in use.
- **The `illustrious` prompt preset stays, for custom checkpoints only.** It holds the generic tags of the family that
  most anime checkpoints come from. With `noobai` instead, the pictures of a registered file would change without the
  user asking, and its negative holds tags of NoobAI-XL's own training data. A user who wants to keep Illustrious registers
  its file, and gets the same prompts as before.

## Alternatives
- A style for each chat or for each picture. The face of a character would change from one picture to the next.
- Reading the style from the image model in use. A change of model would then change every character.
- Keeping format version 1. An older Lyrveil refuses the file anyway, with a message that names a field and not the
  reason.

## Consequences
- The prompt of an anime character does not change.
- A character that changes style has pictures of both styles in **Immagini**.
- Tests: the catalog, a stored choice and a picture of a model that left, the card, the versions, the draft, the locks,
  the exchange file, the migration, the Creator and the short form. They were written and have not run.
