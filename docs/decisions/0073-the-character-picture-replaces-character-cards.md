# ADR 0073: The character picture replaces the Character Cards

Status: accepted (2026-12-17). Supersedes: [ADR 0047](0047-character-card-import-and-export.md). Amends:
[ADR 0021](0021-character-format-and-card-v2.md) (the `lyrveil.character` format gets a second container) and
[ADR 0066](0066-an-avatar-drawn-for-every-import-without-one.md) (a character picture brings its avatar). Owner
requests of 2026-12-17: the Forgia personaggi app should make a picture with the character inside, drawn by the app,
that becomes the profile picture; Lyrveil keeps **Genera** for more avatars; and the compatibility with Character
Cards goes, "non sta funzionando", for a format of Lyrveil's own.

## Context
- ADR 0047 added the import of Character Card V1, V2 and V3 (JSON, PNG and APNG with a `chara` or `ccv3` chunk), a
  staged preview, a `card_conversion` job that has the text model rewrite the card in Italian, the view of the
  original card, and the export as V2 or V3 JSON or PNG. It costs two tables (`card_imports`, `character_sources`), a
  job kind, a prompt, a staging folder for avatars and about a fifth of the character screens. The owner's verdict is
  that it does not work for them, and they make their characters with the Forgia personaggi app.
- The Forgia app writes a `.lyrveil-character.json` without a picture. Lyrveil then draws the avatar by itself after
  the import (ADR 0066), with the text model writing the scene: the owner waits for a second model to load, and the
  avatar is not part of the file they keep.
- The native `lyrveil.character` document already holds the card and, as base64, its images.

## Decision
- **The character picture.** Lyrveil's own format gets a second container: a PNG whose image is the character's
  primary avatar, with one compressed `iTXt` chunk, keyword `lyrveil.character`, holding the `lyrveil.character`
  document (format version 1, unchanged) as UTF-8 JSON. The file ends in `.lyrveil.png`. In a picture the document's
  `assets` never hold a primary avatar: the picture is it. Other assets may be listed, with or without their bytes.
  `lyrveil.media.character_picture` reads and writes the container; it imports no database code.
- **Import.** `POST /characters/import` takes a `.lyrveil-character.json` or a `.lyrveil.png`. A picture's image,
  decoded with the upload checks and re-encoded without its chunks, becomes the primary avatar, so no avatar is drawn
  after it. A broken PNG, a PNG with no character or with two, a document that flags a primary avatar, and everything
  the JSON import refuses are 422 `IMPORT_INVALID` (or `CONTENT_POLICY_BLOCKED` for a minor), and nothing is written.
- **Export.** `GET /characters/{id}/export?format=png` gives the picture of the primary avatar, 409 without one;
  `format=json`, the default, gives the JSON file as before.
- **The Forgia app draws the portrait.** Once the character file is valid, the app stops its Inkling, starts a
  throwaway ComfyUI container of Lyrveil's image runtime (`lyrveil/image:local`, the `lyrveil-models` volume read-only,
  no network, driven with `docker exec`), draws the portrait and removes the container. The prompt and graph come from
  `lyrveil.images.portrait`: a fixed avatar scene (a smiling close-up looking at the viewer, usual clothes, soft light),
  the same builder, house style and safety negative as every image of Lyrveil, square, at the **Alta** settings of the
  default image profile, with the graph of `ImageSettings.workflow_spec`, through which the `image_request` job builds
  every image too: the portrait has the rules and the quality of an avatar drawn by **Genera**, and only its scene
  differs. No text model is needed for the scene. The app saves `<Nome Cognome>.lyrveil.png` instead of
  the JSON, and can draw the portrait again with another seed.
- **Removed:** the import of Character Cards in every container, their preview, the `card_conversion` job and its
  prompt, the view of the original card, the export as Character Card, and the routes `POST /characters/imports`,
  `GET`, `DELETE /characters/imports/{id}`, `POST /characters/imports/{id}/conversion`,
  `GET /characters/imports/{id}/source`, `GET /characters/{id}/source` and `GET /characters/{id}/card`. Migration
  `0025` deletes the queued or finished `card_conversion` jobs, drops `card_imports` and `character_sources`, and puts
  back the job kind check of before `0019`; at start the backend removes the staged avatars of unfinished card imports.
  The characters that came from a card stay as they are; only the copy of their original card is deleted.
- **Kept:** the `{{char}}` and `{{user}}` placeholders in a card's texts, which the prompt builder renders; the import
  and export of worlds as lorebooks; the own book of a character, which migration `0023` made from the cards imported
  before it.

## Alternatives
- **Keep the Character Cards next to the picture.** The owner asked to remove them, and every change to the card has
  had to be mirrored in their mapping, conversion and export.
- **The picture as a Character Card PNG with the Lyrveil card in `extensions`.** Other apps would read it, but it
  keeps the card mapping alive and two copies of the same text in one file.
- **Lyrveil draws the avatar when the JSON arrives (ADR 0066).** That is what the owner asked to replace: the file
  they keep would still have no picture.
- **The Forgia app asks Lyrveil's backend to draw.** Lyrveil would have to be running with its text model unloaded,
  and the drawing would be Lyrveil's, not the app's. A throwaway container reuses Lyrveil's image and model without
  the rest of its stack.
- **The text model of the app (Inkling) writes the avatar scene.** One more structured answer to check, for a scene
  that is the same for every avatar.

## Consequences
- A character made with the Forgia app arrives with its profile picture, and nothing is drawn at import.
- The Forgia app needs Docker Desktop and Lyrveil's image runtime and models, and the GPU free of other AIs while it
  draws; it stops its own Inkling first. A portrait takes about a minute and a half, most of it the start of ComfyUI.
- Files of other apps (SillyTavern and the like) no longer import; their characters have to be written again, for
  example with the Forgia app from their text.
- Migration `0025` cannot be undone with its data: a downgrade recreates the tables empty.
- Characters imported from a card before this change can be exported only in Lyrveil's format.
