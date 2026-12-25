# ADR 0097: A short profile of the user in every prompt

Status: accepted (2026-12-25). Amends: the blocks of the prompt
([Context composition](../memory-engine.md#context-composition)) with block 13, and what the retriever returns
([Retrieval contract](../memory-engine.md#retrieval-contract)). Follows
[ADR 0031](0031-stable-prefix-dynamic-context-and-anchor.md) and [ADR 0079](0079-chats-that-share-their-memories.md).

## Context
- A memory reaches a prompt when a word of the message recalls it, or when it is locked, has importance 5, or is a
  limit, a promise or an open thread. The user's job, city or cat are none of these.
- So a character asked "indovina dove sono" has no city in front of it, and one that offers peanuts does not know of the
  allergy, although both are stored.
- The persona's text (block 10) can hold these facts, but the user writes it by hand and every character reads it.
- Another project keeps a fixed profile of the user beside the recalled memories
  ([Memobase](https://raw.githubusercontent.com/memodb-io/memobase/main/readme.md)). There a model writes it.

## Decision
- **Block 13**, chosen by code from the memories, with no model and nothing stored:

  ```text
  Cosa ti ha raccontato Anna di sé, da tenere a mente senza ripeterlo:
  - Lavora da Verdi & Co. come grafica.
  - Vive a Torino.
  - È allergica alle arachidi.
  ```
- **Which facts** (`lyrveil/memory/profile.py`). Work or study, home, family and partner, animals, health, tastes, shown
  in this order, at most 2, 2, 3, 2, 2 and 3. The first word of the subject tells the category (`user.sister_job` is
  family); without one, the lists `prompts/<language>/profile_*.txt` do, in Italian and English. A preference is a
  taste, of importance 3 or more, unless it is about health. The name and the age are the persona's, and a birthday is
  not there.
- **Only sure facts.** Active, lasting, stated or confirmed by the user, in no conflict group, with no doubt on the same
  single-valued subject, waiting for no review. A guess, a story, a temporary fact, one that counts from a day
  ("da lunedì") and one of more than 120 characters stay among the recalled memories. So does a fact that adds no word
  to the persona's text, which the user wrote for everyone, and a city, job or partner when that text tells its own:
  two cities would stand in every prompt, and nothing says which is true.
- **Whose facts.** The scope of the retriever: the chat, and with `shares_memory` the chats of the same character and
  persona, settled by the rules of ADR 0079 and 0080. The persona of a chat never changes (ADR 0048). In a group (ADR
  0090) each member would get the profile of its own memories.
- **Size.** At most 150 tokens by the project's high estimate, heading included. One fact of each category enters first,
  health before the others, then a second one, while there is room. The tokens come from the room of the history, as
  those of the persona do; the target of block 5 stays 900.
- **Said once.** The builder gives the ids of the profile to the retriever (`known_ids`), which compares and scores them
  with the others and then leaves them out, so the memories left keep the score they had. Their place goes to other
  memories. A fact of the profile is not counted as recalled.
- **Place: the end of the stable text, after the summary.** The text depends only on the facts and the persona, not on
  the message, the time, a repetition or a use, so it stays byte-identical until a fact changes. When it changes, the
  model reads the history again once, as at each new summary. In the dynamic context it would be read again at every
  reply. Before the summary, each changed fact would also cost the summary, up to 900 tokens; after it, a new summary
  costs 150 tokens more, and it changes the history that follows in any case. `mistral_v3_tekken`, the family of the
  default model, reads the whole stable text at every reply wherever a block stands, so there the profile costs its
  tokens each time.
- **Under pressure** it goes one fact at a time, after the persona and before the constant lore, health last.
- The Diagnostica tab counts the block, and there and in **Perché questa risposta** its facts are marked.

## Alternatives
- A profile written by the model at each extraction. Rejected: it drifts, it can state what no message says, and a
  deleted memory could survive in it.
- Making these facts standing memories. They would stand in the dynamic context, be read again at every reply, and take
  the places of limits and promises among the 16.
- The facts in block 10. Rejected: that block is the user's own text, and it stands before the lore, the scenario and
  the summary, which each new fact would make the model read again.
- A switch in the Memory Studio. Not now: the user already decides by editing, deleting or adding the memories.

## Consequences
- A character may name the job or the cat too often. The heading asks not to repeat them; no run has measured it.
- The persona's text is read by the same lists and by the words it shares with the memory. A city written there in other
  words can still stand beside another one.
- A subject that the model made up and no list knows gives no category. That fact is still recalled by its words.
- In a language other than Italian and English only the subjects and the tastes work.
- A fact cut under pressure is in no other block of that prompt. It happens only after the history is at its floor.
- A record stored before this has no `place`, and its memories count as recalled.
- Not measured: `test quality LongMemory` runs before and after on the same model.
- Tests: T-MEM-31. They were written and have not run.
