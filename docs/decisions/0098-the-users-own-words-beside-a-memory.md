# ADR 0098: The user's own words beside a recalled memory

Status: accepted (2026-12-25). Amends: how block 5 is written
([Prompt rendering](../memory-engine.md#prompt-rendering)) and what the retriever takes and returns
([Retrieval contract](../memory-engine.md#retrieval-contract)). Follows
[ADR 0078](0078-a-memory-shows-the-day-it-was-said.md), [ADR 0079](0079-chats-that-share-their-memories.md) and
[ADR 0097](0097-a-short-profile-of-the-user.md).

## Context
- A memory is one short sentence in the third person. The reason, the tone and the small facts of the message stay out:
  "Ha litigato con sua sorella per la casa della nonna" does not say that they no longer speak.
- After a summary covers the message, nothing in the prompt has those words, although the memory names its source.
- Other projects give back the original text beside the fact
  ([Marinara Engine](https://raw.githubusercontent.com/Pasta-Devs/Marinara-Engine/main/docs/agents/memory.md),
  [Hindsight](https://raw.githubusercontent.com/hindsightai/hindsight/main/hindsight-docs/docs/developer/retrieval.md)),
  and one study found that original text answers more questions than extracted facts, with large models and embeddings
  ([Fidelity Before Structure](https://arxiv.org/html/2601.00821)).

## Decision
- **One more line under a memory of block 5**, chosen by code, with nothing new stored:

  ```text
  - [sicuro] Ha litigato con sua sorella per la casa della nonna.
    Parole di Anna, sabato 7 novembre: «Ieri ho litigato con mia sorella per la casa della nonna. Non ci parliamo più!»
  ```
- **Which memories.** The best two at most, among those labeled `[sicuro]` that tell about the user (`user_fact`,
  `user_preference`, `decision`), that nothing contests and that the last messages match well: at least two stems in
  common, because one common word is no topic, and an `fts` part of at least 0.75. A limit, a promise or an open thread brings none, because an old request would read as one of now, and neither
  does the story, because an old scene could start again.
- **Which message.** A source the user wrote in this chat, still as it was read, and covered by a summary: the history
  can hold every later one. A chat of the pool gives its memories and never its messages. A voice note counts only once
  the user corrected or typed its text, because a word that a model heard wrong would stand between quotation marks as
  theirs ([ADR 0094](0094-voice-notes-in-the-chat.md)).
- **A message says more than one thing.** It is left out when another memory of it was replaced, refuted, rewritten or
  deleted by the user, is in doubt, has expired, waits for a review, belongs to the story or asks to change the
  character, and when the profile already holds one. While another chat shares its memories with this one, it is left out
  when it gave any other memory, because that chat may have replaced it.
- **Which words** (`lyrveil/memory/quotes.py`). The sentence that shares most stems with the memory, from the newest
  message on a tie, and the next ones while the whole has at most 160 characters. A sentence is never cut, because its
  end can deny its start. A question and a gesture between asterisks are never quoted, nor words that add fewer than two
  stems to the memory.
- **The day** is always there, in the words of ADR 0078. While real time is off there is no day, so there are no words.
- **Tokens.** By the project's high estimate one sentence costs about 40 tokens, and the longest quotation about 75, so
  two cost at most about 150. They come from what the lines leave of the budget of block 5 (900, at most 1,400): words
  never cost a memory. In a full window the history holds that much less, as for any other memory. They stand in the
  dynamic context, so the prompt cache does not change.
- **Under pressure** they are the first thing to go, before the examples of the card and the summary: the reduction
  `quotes`, the words of the lowest memory before the others.
- The record of a reply says `quoted` for that memory and never which words. The Diagnostica tab and **Perché questa
  risposta** show it.

## Alternatives
- The neighbors of the message too. Rejected: they are the character's old replies, which a 12B model writes again.
- A search among all old messages. Rejected for now: it would bring back words whose facts were never extracted, with
  nothing that tells if they still hold.
- The words cut at 160 characters. Rejected: "Amo il mare, ma solo da lontano" would become its opposite.
- A setting. Rejected: the comparison before and after the change needs none, and the user has no reason to choose.

## Consequences
- The model may repeat the quoted words instead of using them. No run has measured it.
- A message can also hold a fact that nobody extracted and that is no longer true. The day beside it is the only sign.
- A sentence after the chosen one can hold an old request. The day and the quotation marks are what keeps it in the past.
- The same words can come back at each reply while the topic lasts.
- A chat with many matching memories fills its budget with lines and shows few words, and a new chat shows none until
  its first summary.
- With shared memory few messages qualify.
- Not measured: `test quality LongMemory` runs before and after on the same model.
- Tests: T-MEM-32. They were written and have not run.
