# Demo screenshots

The README screenshots (R-PUB-05) are generated, not captured by hand. Since 2026-12-16 they come from the real models
([ADR 0058](decisions/0058-showcase-screenshots-from-real-models.md)): five original characters, adult women drawn on
five familiar anime archetypes, with avatars from the image model and short English chats whose replies are the text
model's. They run on a separate data volume, never on an installation's own data. The interface is in English, which
the script chooses for its browser ([ADR 0059](decisions/0059-italian-and-english-interface.md)); Italian stays the
default.

| Character | Archetype | Age | Occupation |
| --- | --- | --- | --- |
| Kaede Morimoto | tsundere | 23 | Pastry chef |
| Yuki Shiraishi | kuudere | 26 | Book restorer |
| Natsumi Harada | genki | 21 | Swimming instructor |
| Sayo Fujimura | dandere | 24 | Illustrator |
| Reika Hanazono | ojou-sama | 28 | Art gallery director |

Their cards and chat lines are in `tests/e2e/screenshots/showcase-characters.mjs`. Every name, place and sentence is
invented for Lyrveil.

## Showcase: regenerate from the real models

It needs the models of the default profiles (Rocinante X 12B and NoobAI-XL 1.1) in the models volume and a GPU, takes
about a quarter of an hour, and stops your Lyrveil while it runs. From the repository root, in PowerShell:

```
.\stop.cmd
docker volume create --label io.lyrveil.volume=data-demo lyrveil-data-demo
docker run --rm --network none --user 0:0 --cap-drop ALL --cap-add CHOWN -v lyrveil-data-demo:/data --entrypoint chown lyrveil/backend:local 10001:10001 /data
docker compose -p lyrveil -f compose.yaml -f tests/e2e/screenshots/compose.showcase.yaml --profile ai create --force-recreate --no-build
docker compose -p lyrveil -f compose.yaml -f tests/e2e/screenshots/compose.showcase.yaml up --detach --no-build --wait lyrveil-backend lyrveil-orchestrator lyrveil-frontend
cd tests\e2e; npm run screenshots:showcase; cd ..\..
docker compose -p lyrveil -f compose.yaml --profile ai stop
docker compose -p lyrveil -f compose.yaml --profile ai create --force-recreate --no-build
.\start.cmd
```

The volume only needs creating once. The second `create` gives every service its own data volume back before
`start.cmd`. The script `tests/e2e/screenshots/showcase.mjs` creates the characters, one avatar each, one scenario for
Kaede and the five chats, asks Kaede for one picture, and writes the PNG files to `docs/images/screenshots/`. It skips
whatever already exists, so a second run on the same volume only takes the shots again. Before it saves a shot it
checks the page text and fails on a home path, an e-mail address, a token-like string or a private network address.
The models volume is your own, so on the models screen the script sets **Add local file** to a file type with no file
to offer, and refuses the shot if every type offers one: a file outside the catalog never reaches a screenshot.

| Size | Files |
| --- | --- |
| 1440 x 900 | `chats` (list, conversation and docked details), `characters`, `character-profile`, `scenarios`, `models`, `gallery` |
| 1024 x 768 | `chats-1024` (rail, list and conversation) |
| 768 x 1024 | `chats-768` (rail and conversation) |
| 390 x 844, touch | `phone-chats`, `phone-chat`, `phone-details` |

A new run draws new avatars and new replies, so every image is opened and reviewed before it is committed: adult
characters only, no nudity, no real person, no private detail.

## Test project: regenerate without a GPU

`npm run screenshots` in `tests/e2e`, with the Compose test project up (see [testing](testing.md)), runs
`tests/e2e/screenshots/capture.mjs`. It loads the original demo characters through `POST /api/v1/characters/demo`,
creates one made-up scenario for Nerea and two short chats through the API, waits for the fake runtime's replies, and
writes the same files plus `settings`. Its chats show the fake reply **Ciao, sono qui.**, the characters have no
avatar and the gallery stretches 1 x 1 pixel fakes, so it checks the layouts rather than the output.

## Status

Taken on 2026-12-16 on the reference machine (RTX 4070, 12 GB) with Rocinante X 12B and NoobAI-XL 1.1, in English
(P14.2). The five avatars, Kaede's cake picture and every reply were reviewed before the commit. The replies are the
model's first answers, unedited; the first run also showed that the content guard refuses a card whose biography
mentions children, even as pupils, so the cards avoid those words.

`settings.png` is not a showcase shot: it still comes from the test project, in Italian.

## Shots not in the README

![The chats screen at 1024 px: the rail, the list and the conversation](images/screenshots/chats-1024.png)

![The chats screen at 768 px: the rail and the conversation, with the list one step back](images/screenshots/chats-768.png)

![A conversation with Kaede Morimoto on a phone, ending with the cake picture she sent](images/screenshots/phone-chat.png)

![Kaede Morimoto's chat details as their own page on a phone](images/screenshots/phone-details.png)

![The profile of Kaede Morimoto at 1440 px, with her generated avatar](images/screenshots/character-profile.png)

![The settings screen at 1440 px, from the test project, in Italian](images/screenshots/settings.png)

The first run, in P09, found that the character list has no `is_demo` flag; the script finds Nerea by first name.
