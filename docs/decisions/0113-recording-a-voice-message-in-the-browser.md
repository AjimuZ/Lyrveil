# ADR 0113: Recording a voice message in the browser

Status: accepted (2026-12-25). Extends: [ADR 0092](0092-voice-messages-with-two-local-speech-models.md) and
[ADR 0094](0094-voice-notes-in-the-chat.md).

## Context
- The owner records mostly from the phone. A phone locks itself, receives calls, loses its network and is held with one
  hand. Its browser asks for the microphone at the first recording, with a question that covers the page.
- A browser gives the microphone only to a secure page. On the home network that needs the certificate of
  [ADR 0093](0093-https-on-the-home-network.md), which not every phone has.
- An open microphone that nobody sees is the worst mistake that this part can make. A lost recording is the second.

## Decision
- **One tap starts, and the hands are free.** The microphone takes the place of **Invia** while the message is empty. The
  recording goes on until **Ferma**, **Invia** or the bin. There is no gesture that must be held: a finger that slides
  changes nothing, the question of the browser does not break it, and the keyboard does the same things.
- **Hear it or send it.** **Invia** sends at once. **Ferma** shows the recording in the place of the composer, to be
  heard, sent or thrown away. The browser never throws one away by itself, and Esc never does either.
- **The microphone is on only in the chat that records.** It is given back as soon as the recording ends, before the sound
  is ready, and at once when the browser grants it after the user has cancelled. The page never records out of sight:
  another tab, another app and a locked screen end the recording.
- **What was said is kept.** A hidden page, a call, a device that goes away and the limit of 3 minutes end the recording
  as **Ferma** does, with a line that says why. The browser hands over the sound every second, so an end that it never
  tells loses one second at most. The screen stays on while a recording runs, where the browser allows it.
- **The sound belongs to the chat, not to the screen.** A recording that is not sent waits in its chat, and one that is
  sent goes on leaving, wherever the user goes in the app. Both are in the memory of the page only: the browser asks
  before it closes the page. The sound of a voice is not written in the storage of the browser.
- **The browser makes the WAV.** The server reads one format and has no decoder. What the browser recorded, the browser can
  decode.
- **No microphone is not the end.** The reason is said in words, for the page, the browser, the system and the device, with
  what to do. **Microfono dal telefono** is the way where the page is not secure. A sound file can be chosen in every
  case: the recorder app of the phone needs no certificate.

## Alternatives
- Hold to record, and slide to cancel or to lock. It is what the great messaging apps do, and what a tired thumb gets
  wrong. The first hold is broken by the question of the browser, and every gesture needs a button beside it for who
  cannot make it (WCAG 2.5.7). It can come later over the same recorder.
- Keep unsent recordings in IndexedDB. They would survive a closed page, and a voice would stay in the browser of a
  phone that others may use, after the chat was deleted elsewhere.
- One chunk at the end, without a time slice. The file is a little cleaner, and a page that the phone froze has nothing.
- Go on recording in a hidden tab. Useful on a computer to read something aloud from another page, and it leaves a
  microphone open where nobody sees it.

## Consequences
- To read aloud from another page on the computer, that page has to be in another window beside this one. A browser counts
  a window that is wholly covered as hidden.
- A phone may close a page in the background without asking. A recording that was waiting there is then lost.
- `HttpClient` runs on `XMLHttpRequest`, because `fetch` does not tell how much of an upload has left.
- Tests: T-VOC-12. They were written and have not run. What only a phone can show is in
  [the checks to do](../pending-checks.md#on-an-iphone-and-on-an-android-phone).
