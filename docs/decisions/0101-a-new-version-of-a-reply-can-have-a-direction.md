# ADR 0101: A new version of a reply can have a direction

Status: accepted (2026-12-24). Supersedes: none.

## Context
- **Rigenera** draws the same reply again and hopes. When the user knows what is wrong with it, too long, too cold, the
  wrong subject, the only way to say so was a message in the chat. The character then answers that message, and the
  history, the memories and the summaries keep it.
- The anchor (block 9) is the text the model follows most closely, and it is new at every reply
  ([ADR 0031](0031-stable-prefix-dynamic-context-and-anchor.md)).

## Decision
- **Two ways in.** **Rigenera** stays one tap and sends no direction. Beside it a menu offers **Più breve**, **Più
  lunga**, **Più dolce**, **Più ironica** and **Cambia argomento**, and **Scrivi un'indicazione…** opens one line of at
  most 200 characters.
- **One line of the anchor.** The direction is the last line of the anchor, after the notes and the debug line, in every
  generation of that version, the corrected one included. The ready ones are fixed lines. The user's own is quoted, and
  the line asks to follow it without naming it, in character and by phone, because it comes after the phone reminder
  ([ADR 0068](0068-the-character-writes-from-the-phone.md)). Blocks 1 to 3 do not change, so the prompt cache is kept.
- **The length moves too.** The anchor already states the length of the character's band. A shorter or longer version
  takes the length text and the reserve of the band before or after it, so the two lines never contradict each other.
- **The guard.** The user's line is an instruction to the character, so it passes the content guard with the rules of a
  card. A refused line queues nothing and is never quoted. The limits at the end of block 1 and check V4 stay in force.
- **Where it is kept.** In the new variant, as the key `direction` of `generation_params_json`. The run reads it from
  there, so a retry after a failure and a restart keep it. The job, the events and the logs never hold it. Extraction,
  summaries, search and every other prompt read the text of the messages, so none of them can meet it.

## Alternatives
- A message or a note in the chat. Rejected: every later prompt would read it.
- The direction in the payload of the job. Rejected: the version itself would not say how it was asked for.
- A column of its own. Rejected: a migration for a value that only the run reads.
- Another temperature for each direction. Rejected: the sampler belongs to the model's profile.
- Writing the message in the user's name, as other applications also do. Not taken: Lyrveil never writes for the user.

## Consequences
- A direction does not outlive its version: the next **Rigenera** and the next reply are written as always. The text it
  produced is an ordinary reply, and later prompts and memories read it as such.
- With the diagnostic mode on, the prompt text kept for that reply shows the line, as it shows the whole prompt.
- A longer version reserves more of the window, so in a long chat that prompt can hold a little less history.
- Not measured: how closely a 12B model follows each line, and whether it names the direction in its reply.
  `test quality LongMemory` does not use directions, so it needs a check of its own on the GPU.
- Guided replies are also an idea of
  [Marinara Engine](https://raw.githubusercontent.com/Pasta-Devs/Marinara-Engine/main/docs/chats/guided-and-impersonate.md).
  Nothing was copied from it.
- Tests: `test_direction.py`, `test_context_builder.py`, `test_messages.py`, `test_reply_streaming.py`,
  `conversation-store.spec.ts`, `conversation-screen.spec.ts`. Passed on 2026-12-25.
