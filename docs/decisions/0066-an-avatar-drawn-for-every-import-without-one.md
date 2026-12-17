# ADR 0066: An avatar drawn for every import that brings none

Status: accepted (2026-12-17). Amends: the native import of P03.5 and the save of a card import of P10.4
([API](../api.md#characters), [ADR 0047](0047-character-card-import-and-export.md)). Owner request of 2026-12-17.
Amended by [ADR 0073](0073-the-character-picture-replaces-character-cards.md) (2026-12-17): a character picture
brings its avatar, so nothing is drawn after it, and the card import, with its save, was removed.

## Context
- The owner makes characters with the local Forgia personaggi app, which writes a `.lyrveil-character.json` with
  `"assets": []`. The reference photo it reads stays in its own folder and never enters the file.
- An import stores only the images the file holds. A character imported from such a file had no avatar, and the list
  showed its initial until the owner opened the Images tab and pressed **Genera un avatar**.
- The same holds for a Character Card in JSON without a `main` icon, and for an exported file without its images.
- The owner asked that the avatar be drawn by itself after such an import.

## Decision
- When `POST /characters/import` or the save of a card import (`POST /characters` with `import_id`) leaves the new
  character without a live avatar, the backend queues the drawing of one right after the import is written
  (`queue_missing_avatar`). It is the job of `POST /characters/{id}/assets/generate` with the `avatar` purpose, from
  the card's visual fields in the house style, so its image becomes the primary avatar when it ends.
- Both answers carry the job as `avatar_job`; it is null when the file brought an avatar, for a character made in the
  Creator, and when the queue is full. A full queue never refuses the import: the avatar can still be drawn by hand.
- The queueing is a separate transaction after the import, so the import's own all-or-nothing rule is unchanged.
- The frontend's store remembers the drawing of each character until the avatar tools see it end, so the Images tab
  of the Creator and the profile show its queue place or stage as soon as they open, and the new avatar when it ends.
  A drawing started with **Genera un avatar** is remembered the same way, so leaving the screen no longer loses it.
- The reference photo of the Forgia is not used as the avatar: it may be a real photograph, and Lyrveil's pictures
  are drawn in one house style ([ADR 0060](0060-one-anime-house-style.md)).

## Alternatives
- Let the frontend call the generate route after the import: no API change, but the rule would live in one client and
  a second request could fail after the import succeeded.
- Have the Forgia embed its reference photo in the file: the avatar would be a photo, not a drawing in the house
  style, and a real person's photo would become a character's face.
- Draw the avatar also for a character made in the Creator: not asked; the Creator's Images tab already offers it.

## Consequences
- An import without images now loads the image model soon after, as a press of **Genera un avatar** would. With
  only one GPU model loaded at a time, a chat reply queued meanwhile waits for the switch back.
- Tests: `test_character_exchange.py` queues an avatar for a file without images or with images listed without bytes,
  queues none for a file with avatars or a character made in the Creator, and keeps the import with a null
  `avatar_job` when the queue is full; `test_card_save.py` queues one for a JSON card and an icon that does not decode,
  and none for a PNG card; `avatar-tools.spec.ts` follows the drawing an import queued, shows the new avatar, and
  keeps the job when the screen is left.
