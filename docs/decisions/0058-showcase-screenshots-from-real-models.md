# ADR 0058: README screenshots from the real models, on a separate data volume

Status: accepted (2026-12-16), decided by the owner, who asked for five anime-archetype characters with profile
pictures, a few real messages each, English chats and new screenshots on the GitHub page.

## Context
- The README screenshots came from `tests/e2e/screenshots/capture.mjs` on the Compose test project, whose runtimes are
  fakes. They showed the layouts but no real output: every reply read **Ciao, sono qui.**, the characters had no
  avatar and the gallery stretched 1 x 1 pixel placeholders ([Demo screenshots](../screenshots.md)).
- Real output needs the real runtimes, and those run only in the Compose project `lyrveil`, whose data volume
  `lyrveil-data` holds the owner's own characters and chats. A screenshot of that data would publish private content
  (R-PUB-06, R-PUB-09).
- Only the backend mounts the whole data volume; the two runtimes mount its `runtime/` folder for their launch files.
  `compose.yaml` declares the volume as external, so a second Compose file can give it another name.
- A character's primary language and a chat's language can be English (R-LNG-05), and the public README is in
  English. The owner asked for the shots in English, and for the interface in English before they were taken
  ([ADR 0059](0059-italian-and-english-interface.md)).
- The models volume is the owner's too, and may hold files outside the catalog, which the models screen offers under
  **Add local file**.

## Decision
- A second script, `tests/e2e/screenshots/showcase.mjs` (`npm run screenshots:showcase`), makes the README and docs
  screenshots from the real models. It creates five original characters, adult women on five familiar anime archetypes
  (`showcase-characters.mjs`: tsundere, kuudere, genki, dandere, ojou-sama), generates one avatar each, writes the user's
  lines of five short chats and waits for the text model's replies, asks Kaede for one picture, adds one scenario and
  shoots the same files and sizes as `capture.mjs`. It skips whatever already exists, so a second run only shoots.
- The characters' cards and chats are in English, and so is the interface: the script stores `lyrveil.language` as
  `en` in each browser context before the first page loads. Their cards pass the same content guard
  as any card: the first draft was refused for naming children in three biographies, and the text was changed.
- It runs only against a `lyrveil` project started with `tests/e2e/screenshots/compose.showcase.yaml`, which points the
  volume key `lyrveil-data` at the separate volume `lyrveil-data-demo`. Every service, the runtimes included, is
  recreated with that file and recreated again without it afterwards, so the owner's volume is never mounted while the
  script runs. The models volume is shared read-only, and the active profiles are the catalog's defaults for the tier
  (Rocinante X 12B and NoobAI-XL 1.1), because a fresh data volume holds no custom profile.
- Each shot keeps the text check of `capture.mjs` (home paths, e-mail addresses, token-like strings, private network
  addresses), with the address pattern tightened to whole addresses. On the models screen the script sets **Add local
  file** to a file type with no file to offer and refuses the shot otherwise, so no file outside the catalog is named.
  Every image is opened and reviewed by a person
  before it is committed: adult characters only, no nudity, no real person, no private detail.
- `capture.mjs` stays, unchanged in purpose: it needs no GPU and no model, and shows the demo characters on the test
  project.

## Alternatives
- Shoot the owner's own installation: it would publish private characters and chats, and adult content.
- Archive the owner's chats for the shots and restore them afterwards: it changes their data and their order, and a
  failed run leaves them hidden.
- A separate Compose project with its own volumes: `compose.yaml` fixes the container names, and the models would have
  to be copied into a second models volume, about 15 GB.
- Keep the interface in Italian under English chats: the owner asked for English screenshots, and a mixed screen reads
  badly on an English page. The English interface became a feature of its own, ADR 0059.

## Consequences
- The README shows real replies, real avatars and a real picture, made by the default models on an RTX-class GPU. The
  output is not reproducible byte for byte: a new run draws new avatars and new replies, and needs a new review.
- A run needs the models in the models volume, a GPU and about a quarter of an hour, and stops the owner's Lyrveil while
  it runs.
- The volume `lyrveil-data-demo` stays after a run, so the shots can be taken again without generating anything;
  removing it is safe (`docker volume rm lyrveil-data-demo`).
- R-PUB-06 holds: the characters are original and written for Lyrveil, and the rest is generated for the screenshots.
