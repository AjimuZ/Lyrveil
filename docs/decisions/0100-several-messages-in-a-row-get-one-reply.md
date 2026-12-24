# ADR 0100: Several messages in a row get one reply

Status: accepted (2026-12-24). Supersedes: none.

## Context
- On a phone people write a thought in two or three short messages. Each one made its own reply, so the character
  answered the first without having read the second, then answered again.
- The replies wait for one GPU. Three short messages meant three generations, and the last answer came after all.
- A fixed wait before each reply would also hold back the reply to a single message.

## Decision
- **No wait.** A message joins the reply to the one before it while that reply is queued, or runs and has shown no
  text. The reply then answers both.
- **What it joins.** Only the newest message of the chat, when it is the first version of a text reply whose job has not
  ended and was not asked to stop. A photo, a proactive message, a new version of an earlier reply, or a reply that has
  shown a word, is never joined: the message gets a reply of its own, as before.
- **Numbers.** In one transaction the reply takes the next number of the chat and the message takes the number the reply
  had. The order stays right for every reader and no number is skipped. The reply keeps its id, its job and its place in
  the queue. The job's key is now `chat_reply:<reply id>`, so two sends never make two jobs for one reply.
- **A run that has begun.** The run stores the first text of a generation before it shows it, in the transaction that
  checks the reply's number. If the number moved, the generation is dropped, the prompt is read again and a new
  generation starts. The client sees nothing of it. A send comes wholly before that transaction or after it.
- **The prompt.** The messages after the character's last one are one current message, one under the other. Over 6000
  characters the older ones are history, because block 8 is cut at its end and the newest would be lost. A new version of
  the reply reads the same messages. The caption of a photo still reads the newest message only.

## Alternatives
- A timer that waits for the user to stop writing. Rejected: it slows every reply, and no length of it is right.
- A signal from the composer that the user is writing. Rejected: a second message is often not begun when the first is
  sent, and a signal lost by a closed tab would hold the reply.
- Removing the waiting reply and queuing another. Rejected: it loses its place, and the retry of the first send would
  find a deleted reply.
- Stopping a reply that shows text. Rejected: the user has read those words.

## Consequences
- A reply can restart as long as messages arrive before its first word. The cost is the reading of the prompt, most of
  which the runtime keeps in its cache.
- The database holds the first words of a reply at once, not after 2 seconds, so a crash loses less.
- After a restart, a queued reply answers all its messages. One cut before its first word is `interrupted`, and
  **Rigenera** answers them all.
- Not measured: whether the model answers every message of a burst. `test quality LongMemory` measures it later.
- Reading a burst as one turn is also an idea of
  [astrbot_plugin_private_companion](https://raw.githubusercontent.com/menglimi/astrbot_plugin_private_companion/HEAD/README.md).
  Nothing was copied from it.
- Tests: `test_messages.py`, `test_reply_streaming.py`, `test_context_builder.py`, `conversation-store.spec.ts`.
  Written, not yet run.
