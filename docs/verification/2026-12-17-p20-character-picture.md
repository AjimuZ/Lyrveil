# P20: the character picture and the end of Character Cards, 2026-12-17

Status: recorded 2026-12-17, for [ADR 0073](../decisions/0073-the-character-picture-replaces-character-cards.md).
Checks of the code, plus imports in the real app on the separate demo data volume, so no chat or character of the
owner was read or touched. During the day an Inkling started outside Lyrveil and the Forgia app held 11 GB of the RTX
4070, so the first import used a picture written as the app writes it; in the evening the owner had it closed, and a
real portrait of the app was drawn and imported ([The real portrait](#the-real-portrait)).

## Checks of the code

| Check | Command | Result |
| --- | --- | --- |
| Backend lint, types, suite | `docker build --file backend/Dockerfile --target test`, then `ruff check`, `ruff format --check`, `mypy --strict src tests`, `pytest tests` in the image | all clean; 1988 passed (2089 before: the card tests were deleted) |
| Lint level | `scripts\lyrveil.cmd test lint` | passed: ruff, mypy, documentation, frontend lint, catalog and strict build |
| End-to-end level | `scripts\lyrveil.cmd test e2e` | 175 passed with the machine idle. Earlier runs: the first failed only T-MEM-21, whose test still expected the settings answer of before `chat.real_time` (fixed in its own commit); the second, during the image builds, failed only the timed history test T-MSG-08, which passed in the next run |

T-CHR-15 is in all three: `tests/unit/test_character_picture.py`, `tests/integration/test_character_picture.py` with
the `0025` migration test in `tests/integration/test_migrations.py`, and `tests/e2e/specs/character-file.spec.mjs`.

## In the real app, on the demo volume

Before: revision `0024`, the five showcase characters, five chats, six images, no open job, diagnostic mode off, no row
in `card_imports` or `character_sources`.

1. New `lyrveil/backend:local` and `lyrveil/frontend:local`, the demo started with only the backend and the frontend,
   so no runtime could take the GPU. The backend logged `Running upgrade 0024 -> 0025` and started healthy.
2. `GET /characters/{id}/export?format=png` for Yuki gave a 2.2 MB PNG that `read_picture` reads.
3. A file as the Forgia personaggi app writes it: that document with the generator `forgia-personaggi`, no assets and
   the name changed to "Hana Provaforgia", around Yuki's avatar, written with `write_picture`. The portrait was not
   drawn by the app, for the reason above.
4. In the browser at a phone width, the characters list has **Importa un personaggio** as its button, its icon button
   and its menu item. Choosing the file opened `/characters/<new id>/edit` with "Personaggio creato." and the buttons
   **Esporta come immagine** and **Esporta come file JSON**.
5. The new character had one asset, the primary avatar, `image/png`; its picture exported again with the same pixels
   (1536x1536) and the generator `lyrveil`; no job was queued for it, and none was open at all. The list showed it with
   the portrait as its avatar.
6. Purged through `POST /characters/{id}/purge` (one version, no chat). After: five characters, five chats, six images,
   five assets; the two card tables are gone. The containers were recreated on `lyrveil-data`, stopped.

## The Forgia personaggi app

Outside this repository; its README records the same checks:

- Its container with ComfyUI's `--cpu` and a tiny graph was ready in 10 s, gave the image back through `docker exec`
  and was removed.
- A portrait job with the GPU busy was refused with "La scheda video è occupata (10.9 GB in uso)…" and wrote nothing.
- With the drawing replaced by a fake, a whole run with a fake Inkling saved `tentativi/scheda.json`, wrote
  `<Nome Cognome>.lyrveil.png` that reads back with the same character and recorded seed and prompts; with a failing
  drawing the character stayed saved and the job offered «Disegna il ritratto».
- The portrait's prompt and graph built on the host Python for a character of 2026-12-16.

## The real portrait

In the evening, with the outside Inkling closed at the owner's request (the GPU then had 0.9 GB in use):

1. A test instance of the Forgia app (port 7871, a copy of «Viola Bellini», made 2026-12-16, in a scratch folder)
   drew the portrait with «Disegna il ritratto»: ComfyUI ready in 10 s, drawn in 33 s, 43 s in all, seed 2608547144,
   1536x1536 with one `lyrveil.character` chunk. The container was removed and the GPU went back to 0.8 GB.
2. The demo started as above. **Importa un personaggio** with that `Viola Bellini.lyrveil.png` opened the Creator with
   "Personaggio creato."; the character had one asset, the primary avatar, no job was queued, and
   `export?format=png` gave the same pixels. That export, imported again through `POST /characters/import`, made a
   second character with one primary avatar and again no job.
3. Both characters were purged. After: five characters, five chats, six images, five assets, no open job. The
   containers were recreated on `lyrveil-data`, stopped.

The owner then asked that the app draw with the rules and quality of Lyrveil. For each of the five avatars Lyrveil drew
for the demo characters on 2026-12-16, `lyrveil.images.portrait` was built with the same card and seed in the backend
image and compared with the stored row:

| What | Result |
| --- | --- |
| ComfyUI graph, prompt texts aside | identical, node by node, for all five (`sdxl_hires.v1.json`, 28 steps, CFG 5.5, `euler_ancestral`, clip skip 2, refine x1.5 with 14 steps at 0.45, NoobAI XL 1.1) |
| Negative prompt | the portrait's has every stored term, plus `bad feet` and the anime house style's terms, which Lyrveil's builder added after those avatars were drawn: today's builder on the stored scenes gives them too |
| Positive prompt | differs by the scene only: the text model chose `selfie`, `head tilt`, `outdoors` or `day` for the avatars, the portrait has its fixed close-up with `looking at viewer`, plus the house style added since |

To keep it so, the portrait and the `image_request` job now build their graph through one method,
`ImageSettings.workflow_spec`, and `backend/tests/integration/test_image_job.py` checks that an avatar job submits the
portrait's graph and negative prompt for the same card and seed. The backend checks were run again on that change:
ruff and formatting clean, `mypy --strict` clean on 311 files, 1989 passed (the new test included); the documentation
check found nothing. The end-to-end level was not run again: no frontend file changed.

The app's own changes of the evening, recorded in its README: «Elimina» moves a character's folder to the Windows
Recycle Bin (tried on a throwaway copy, refused outside the characters folder and during a redraw); a cancelled redraw
now ends «annullato» instead of «fallito» and keeps the saved picture.

## Not done

- A picture of the Forgia app imported in the owner's own Lyrveil.
- The owner's data volume is not migrated yet: revision `0025` runs at the next start of Lyrveil and deletes the stored
  copies of the Character Cards imported earlier (the characters stay); the seven newest daily backups in the data
  volume still hold them until newer backups replace them.
