# ADR 0096: No message is out of both the prompt and the memory in silence

Status: accepted (2026-12-24). Amends: the triggers of the memory extraction and of the summaries in the
[memory engine](../memory-engine.md). The idle flush was designed there and never delivered.

## Context
- The extraction reads a chat after 10 unread messages, or after 2 when one matches a significant phrase. The last
  messages of an evening wait for the next ones, for days when the user comes back late. Until then the other chats of a
  pool do not know them ([ADR 0079](0079-chats-that-share-their-memories.md)), and the Memory Studio does not show them.
- A summary leaves out the newest 30 messages and starts from 40 messages or 2400 tokens. The history of a prompt takes
  what the other blocks leave: about 3,500 tokens at 8192, never less than 800. With long messages it holds fewer than
  the messages without a summary. The ones between the newest summary and the history were in neither, for many
  replies, and nothing was queued for them. In a chat with no summary yet, the diagnostics did not even report them.

## Decision
The rule: a message that no prompt shows any more has a job that takes care of it, or a stored result of one.

- **The idle flush (P25.1).** A chat with no new message for 15 minutes (`memory.idle_flush_minutes`, 5 to 240), at least 4
  unread messages and no reply still to come gets one ordinary extraction job.
  - The 60 s pass of `SchedulerService` looks for it, also with proactive messages off. One chat per pass, the one that
    went quiet last.
  - Nothing is queued while the text model is not loaded or is about to leave, nor while an image is asked for or
    drawn. A waiting text job cuts a batch of drawings, which would load the models twice more. The chat stays due.
  - The job is background work: it waits for 20 s without activity, and a reply stops it.
  - A silence gets one job at a time. After one that failed or was cancelled, the next message starts another.
  - Archived chats count, because their pool reads them. Deleted ones do not.
- **The hole between the summary and the history (P25.2).** Each stored prompt says which message its history started
  from. When that prompt left out a message with no summary, a summary is due at once, whatever its size.
  - The chunk goes on into the older half of what the prompt showed, counted in tokens, and leaves at least the newest 4
    messages. So the next prompts have room, and a full history asks for a summary every few replies, not at each one.
  - The trigger and the job read the same stored value, so they agree. Nothing changes for a chat whose history holds
    every message without a summary.
  - A range that an edit or a deletion left without a summary is queued again at the next reply, when the job that the
    change queued has failed.
  - The diagnostics report the messages left out also when no summary exists.

## Alternatives
- A thread of its own for the idle chats. Rejected: a pass each minute exists.
- An extraction that asks for the text model. Rejected: a load for a chat nobody is reading takes the card from
  the user, and the next reply loads the model anyway.
- A tail that ends at the tokens every history surely holds. It is a pure rule, but that number is 800. The history
  starts after the newest summary, so each summary would cut the words of the chat to 800 tokens, also where 7,000
  fit. Rejected: it closes the hole and loses more than the hole does.
- A tail computed from the blocks' budgets. Rejected: the room depends on the card, on the lore that woke up, on the
  model and on its launch level. The prompt that was built knows it exactly.
- A summary before the history is full. Rejected for now: it needs a guess about the next message, and saves one reply.

## Consequences
- The reply that first leaves a message out is written without it. The summary comes after that reply, when the user
  pauses for 20 s.
- Up to 3 last messages of a chat still wait for the next ones.
- A chat with long messages gets more and smaller summaries, and the rollups gather them. In a simulation of the rule
  alone (200 replies, messages of 150 tokens on average, a history of 3,500), 186 replies left out messages that nobody
  took care of; now 29 do, each with its summary queued. With the short messages of a phone nothing changes.
- After an update, each old chat with 4 to 9 unread messages gets its extraction, one a minute while the text model is
  loaded and the user pauses.
- No migration and no change of a prompt. The effect on the memories was not measured.
- Tests: T-MEM-28 and T-MEM-29. They were written and have not run.
