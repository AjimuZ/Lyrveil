# The photo that a character offers on GitHub, 2026-12-26

Status: recorded 2026-12-26. The `lint`, `unit`, `integration` and `e2e` levels passed on the hosted runners of GitHub
for the code of P30.1 to P30.5, at commit `5b6f34e` ([run
51961755718](https://github.com/AjimuZ/Lyrveil/actions/runs/51961755718)). No text model has read the question, there or
on the computer where the code was written.

## What ran

| Tests | What took the place of the models | Result |
| --- | --- | --- |
| T-IMG-28 | A fake text runtime that gives decisions written by hand | Passed |
| T-IMG-29 | The same, and fake runtimes for the picture and for the voice note | Passed |
| T-IMG-30 | In the browser tests the browser's side plays the offer, because the fake text model never makes one | Passed |

## Not run

- The question with a real text model: how often it says yes, whether the photo fits the talk, and whether the scene
  names the character as asked.
- A caption that closes the chat with no message to answer, written by a real text model, and the picture drawn from the
  scene of an offer.
- The answers in words were tried on sentences written for the tests, not on real chats.

[Checks still to run](../pending-checks.md) lists them.
