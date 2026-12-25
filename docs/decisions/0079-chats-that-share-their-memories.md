# ADR 0079: Chats that share their memories

Status: accepted (2026-12-24). Amends: the shared scope of [ADR 0048](0048-user-personas.md) and
[Memory engine](../memory-engine.md#shared-memory), which only a "Condividi" action could fill. Follows
[ADR 0063](0063-definitive-deletion-and-debug-mode.md).

## Context
- Each chat has its own memories, so a second chat with the same character starts from nothing: it asks again what the
  user already told it.
- `conversations.shares_memory` exists since P02.5, off by default, and the retriever reads the shared scope when it is
  on. Nothing writes that scope: "Condividi" was never built, so the switch had no effect and no screen showed it.
- The same fact can then come from several chats, in the same words, or with another value because time has passed.

## Decision
- **The pool.** The chats of one character and one persona that have `shares_memory` on form a pool. A reply in one of
  them can use the memories and episodes of all of them. Sharing needs both sides: a chat with the switch off reads
  nothing from the others and gives them nothing. An archived chat stays in the pool. Another persona or character is
  never in it.
- **Nothing is copied.** The pool is a condition of the retrieval queries. Turning the switch off, or deleting a chat,
  takes effect at the next reply, with nothing to clean up.
- **A fact in several chats enters the prompt once** (`settle_across_chats`, pure). Of the memories with the same words
  one stays: the locked one, then one the user stated or confirmed, then the most certain, then the chat's own. Of the
  values of one single-valued subject (the closed list of guard 3, such as the user's job) one stays: the locked one,
  then a stated or confirmed one, then the one the user affirmed last by saying it, editing it or confirming it. A new
  importance affirms nothing. A story counts as stated only in the chat that tells it.
- **A choice about what is true holds in the whole pool.** When the user says in **Conflitti** that a memory is not true
  ([ADR 0080](0080-the-user-settles-a-contradiction.md)), the same fact of another chat stays out of the prompts, known
  by its words or by its value of a single-valued subject, and a lock does not hold it; its opposite stays. When the user keeps several
  values of such a subject, an older value of another chat stays out unless it is locked. What the user affirms after
  the choice counts again.
- **A sentence and its negation are two facts.** The fingerprint drops `non`, so "Mangia la carne" and "Non mangia la
  carne" would be the same words. Of the two one stays: a stated or confirmed one, then the one the user affirmed last.
  A locked one stays beside it, because a lock in one chat must not hide a limit the user sets later in another.
- **A doubt is settled by date too.** The memories in doubt of one chat ([ADR
  0080](0080-the-user-settles-a-contradiction.md)) count from the last thing the user said in them. So a doubt replaces
  the older sure memory of another chat with the same subject or the same words, and a sure one said later replaces the
  doubt, which leaves whole.
- **Each chat still writes only its own.** Extraction, deduplication, tombstones, contradictions, corrections, summaries,
  the relationship and the persona note stay per chat. A memory that loses to another chat's stays in use in its own.
- **The character writes first about its own chat only.** An open thread of another chat starts no message, or the same
  question would come twice.
- **The prompt does not say which chat a memory is from.** The Diagnostica tab does.

## Alternatives
- "Condividi", which copies one memory to the shared scope. Rejected as the way to share: the user would do by hand what
  the switch does, and a copy goes stale and outlives its chat. The shared scope stays readable and unwritten.
- Settling the facts in the database, across the chats. Rejected: a wrong extraction in one chat would change another,
  and turning the switch off could not undo it.
- One memory for all the chats of a character. Rejected: a chat is private from the others unless the user says so
  (R-MSG-11).

## Consequences
- Deleting a chat removes its memories from the pool and clears the stored prompt texts that held them. What another
  chat has said thanks to them, and what was learned from those replies, stays there: it is that chat's own history.
  A spontaneous message that the model decides not to send said nothing, so its reason is not stored.
- A memory deleted in one chat can still come from another that learned it by itself.
- Two chats that say one fact in different words are recognized only for the closed list of subjects. For the others,
  the rule of one memory per subject applies, by score.
- The memories of the pool compete for the same budget and caps. The chat's own come first among the 16 standing
  candidates, and the score decides the rest.
- An episode of a chat in another language gets the language of the reading chat, so its relative days may not show.
- A chat in debug mode, or one that plays a story, can be in a pool. Its stories keep the label `[storia]`.
- No migration and no new index: on empty hand-made tables SQLite finds the pool through the primary key and
  `ix_conversations_persona`. Not measured on a large database.
- Tests: T-MEM-24, T-MEM-25 and T-PSN-07, which passed on 2026-12-25.
