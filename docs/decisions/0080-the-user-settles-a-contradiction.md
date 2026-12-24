# ADR 0080: The user settles a contradiction

Status: accepted (2026-12-24). Amends: the planned body of `POST /memories/{id}/resolve` ([API](../api.md#memory)), and
what deleting a memory leaves in its conflict group, delivered in P04.2c.

## Context
- Two memories that contradict each other stay `uncertain` until somebody says which one is true. The design had a tab,
  **Conflitti**, and a route, `resolve`, but neither was built, and no code ever wrote `contradicted`. **Conferma** left
  the memory uncertain.
- So a contradiction never ended. Nor did two doubts that no conflict group tells: a memory left alone when the other
  one was deleted, expired or was replaced, and a memory that contradicts a locked one.

## Decision
- A doubt is the memories in use of one chat that contradict each other, directly or through another one, with at least
  one of them uncertain. Every uncertain memory is in exactly one doubt, maybe alone; an `identity_candidate` is in none.
  `memory/doubts.py` works the doubts out when the tab is read and again when the choice is written. Nothing is stored.
- A memory that a locked one contradicts is shown beside it only for a subject with one value at a time, such as the
  user's city. For the others nothing records which locked memory it was, so the new one is alone: a card with every
  locked memory of the subject would make the user refute what contradicts nothing.
- The user ticks the memories that are true: one, some or all. The others are not true. A memory alone in its doubt is
  true or not, and "not" asks for a confirmation.
- A true memory becomes `active` and `user_confirmed`, out of its group. The others become `contradicted` and leave a
  tombstone, so the same messages cannot bring them back and a later one can. Each change records a revision by `user`.
  A locked memory changes like the others: a lock only stops automation. When a true memory has the subject and the value
  of a refuted one, the tombstone holds the words only, or it would also stop the true one.
- Memories kept with one subject lose the subject and the value, also when the value is the same ("Briciola vive con
  lei" and "Briciola vive dai suoi"). With the subject, a prompt would take only one of them, and guard 3 would put
  different values in doubt again. Memories that agree on a subject with one value at a time keep it, so that a later
  change is still recognized.
- The choice names every memory the user saw and is written whole or not at all. When the doubt holds other memories by
  then, the answer is `409` and the screen shows it again with nothing ticked.
- Deleting one side of a contradiction frees the other by the rule that a deleted message already followed.

## Alternatives
- The planned body, `{"winner_id", "note"}`. It cannot say that both are true or that a memory alone is not, and no
  column holds a note.
- A button on each memory, "È vero questo", and one for all. With three memories, two of which agree, the user would
  lose a true one.
- A table of doubts. It needs a migration and can disagree with the statuses and groups it would copy.
- A **Lascia incerto** button. Doing nothing is that choice.

## Consequences
- No screen brings a refuted memory back. A later message can. An edit or a deletion of the message it came from leaves
  it `contradicted`.
- In the chats that share their memories the choice counts for all of them, by the rule of
  [ADR 0079](0079-chats-that-share-their-memories.md). The same fact in other words, about a subject with many values,
  is not recognized there and can still come from another chat, as before a choice.
- A memory that lost its subject is matched only by its text and by what the model says, so a later value of that fact
  is less often recognized as an update.
- A memory that the refuted one had replaced stays `superseded`, as after a deletion.
- When none of two contradicting memories is true, the user deletes them in **Ricordi**.
- No migration, no change of a prompt and no call to a model.
- Tests: unit tests of the doubts, the store and the tab, and integration tests of the routes, of a re-evaluation and of
  the prompt. They were written and have not run.
