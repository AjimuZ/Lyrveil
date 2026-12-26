# ADR 0121: Sound effects made in the browser

Status: accepted (2026-12-26). Supersedes: none. The owner asked on 2026-12-26 for sound effects that can be switched
off.

## Context
- The app made no sound of its own. It already plays voice messages and records the microphone, so a sound can disturb
  both.
- A browser plays nothing before the user has touched the page, and an event can come twice, late, or for something read
  on another device.
- Sound files need a license, a download and a place in the package.

## Decision
- **Five short sounds**, each under 400 ms: a message sent, a reply in the open chat, a photo, a message in another chat,
  and something that failed. Buttons, typing and moving through the app have none.
- **They are made with Web Audio from recipes in the code.** No file, no license, no download, no dependency.
- **A sound follows a change that the page shows, never a raw event.** What is there when a chat opens, a reload, an
  older page, an edit and a message read elsewhere are silent. A round of replies in a group is one sound, and two sounds
  never overlap.
- **Silence** over a voice message, while the microphone is asked for or open, before the first touch, and more than half
  a second late. For five seconds after the page is shown again what it finds is silent too; a message that the user
  sends then is heard, and so is its failure. A hidden page plays only for a message in another chat, and only on a
  computer.
- **Effetti sonori** in **Impostazioni** switches them off, with a volume of three steps and a button to try them. On at
  first. The choice belongs to the browser, because a phone and a computer want different ones.
- A sound never says something that the screen does not also show.

## Alternatives
- Sound files. See the context.
- A switch on the server. One choice for the phone on the night table and for the computer.
- A switch for each kind of sound, or for each chat. Too many settings for five sounds.
- A sound for every reply of a group. Three in a row are noise.

## Consequences
- Nobody has heard the sounds yet: timbre and levels wait for the owner's ears
  ([Checks still to run](../pending-checks.md#by-hand-in-the-app)).
- On plain HTTP two tabs of one browser can both play, because the lock that lets them agree needs a secure page.
- Tests: T-SND-01 to T-SND-04 ([Testing](../testing.md#sound-effects)).
