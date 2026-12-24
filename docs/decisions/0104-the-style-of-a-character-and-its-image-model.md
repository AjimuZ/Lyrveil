# ADR 0104: The user chooses the style of a character, and each style has its image model

Status: accepted (2026-12-24). Amends: [ADR 0060](0060-one-anime-house-style.md), whose one anime style now belongs to
the anime characters, and the format version of the exchange file.

## Context
- Every picture is anime. The owner also wants characters that look like people in a photograph: invented adults, never
  a real person.
- The style cannot be guessed. The text model that drafts a character does not see the pictures, and a word such as
  "realistica" in the free text of **Stile artistico** once changed the medium of the drawings (ADR 0060).
- Characters, their versions, exported files and stored pictures come from before the choice.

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

## Alternatives
- A style for each chat or for each picture. The face of a character would change from one picture to the next.
- Reading the style from the image model in use. A change of model would then change every character.
- Keeping format version 1. An older Lyrveil refuses the file anyway, with a message that names a field and not the
  reason.

## Consequences
- The prompt of an anime character does not change.
- A character that changes style has pictures of both styles in **Immagini**.
- Tests: the card, the versions, the draft, the locks, the exchange file, the migration, the Creator and the short form.
  They were written and have not run.
