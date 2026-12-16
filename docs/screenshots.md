# Demo screenshots

The README screenshots (R-PUB-05) are generated, not captured by hand. They show only the original demo characters
of the [character system](character-system.md#demo-characters) and synthetic data: the gallery uses the image fake of
`tests/e2e/support/images.mjs`, and the conversation text comes from the fake runtimes of the test project.

## Regenerate

With the Compose test project up (see [testing](testing.md)):

```
cd tests/e2e
npm run screenshots
```

The script `tests/e2e/screenshots/capture.mjs` loads the demo characters through `POST /api/v1/characters/demo`,
creates one made-up scenario for Nerea and two short chats (Nerea with two messages, Ilario with one) through the
API, waits for the fake runtime's replies, and writes PNG files to `docs/images/screenshots/`:

| Size | Files |
| --- | --- |
| 1440 x 900 | `chats` (list, conversation and docked details), `characters`, `character-profile`, `scenarios`, `settings`, `models`, `gallery` |
| 1024 x 768 | `chats-1024` (rail, list and conversation) |
| 768 x 1024 | `chats-768` (rail and conversation) |
| 390 x 844, touch | `phone-chats`, `phone-chat`, `phone-details` |

Before it saves a shot it checks the page text and fails on a home path, an e-mail address, a token-like string or a
private network address, so a leaking screen is never written.

## Status

Refreshed in P13.12 for Obsidian Bloom 2
([verification](verification/2026-12-15-p13-obsidian-bloom-2-port.md#p1312-aliases-phone-spec-docs-and-gates)): the
script ran against the live test project (fake runtimes) and wrote the twelve PNG files under
`docs/images/screenshots/`. Each was opened and reviewed: only demo data, no real name, path, address or token.
Limits: the chats show the fake runtime's reply **Ciao, sono qui.**, the details have no memory or relationship yet,
the characters have no avatar, and the gallery tiles are 1 x 1 pixel fakes stretched to the tile size. The README
shows six of them.

## Shots not in the README

![The chats screen at 1024 px: the rail, the list and the conversation](images/screenshots/chats-1024.png)

![The chats screen at 768 px: the rail and the conversation, with the list one step back](images/screenshots/chats-768.png)

![A conversation with Nerea Falchi on a phone](images/screenshots/phone-chat.png)

![The chat details as their own page on a phone](images/screenshots/phone-details.png)

![The profile of the demo character Nerea Falchi at 1440 px](images/screenshots/character-profile.png)

![The settings screen at 1440 px](images/screenshots/settings.png)

The first run, in P09, found that the character list has no `is_demo` flag; the script finds Nerea by first name.
