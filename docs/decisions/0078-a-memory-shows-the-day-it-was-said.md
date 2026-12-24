# ADR 0078: A memory shows the day it was said

Status: accepted (2026-12-24). Amends: how block 5 renders a memory, delivered in P04.3
([Memory engine](../memory-engine.md#prompt-rendering)). Follows [ADR 0061](0061-real-time-on-by-default.md).

## Context
- With real time on, the prompt says which day it is. The memories do not say which day they are from.
- The extraction writes what the user said, in the user's words. "Domani ho un colloquio" can become "Ha un colloquio
  domani", a lasting memory. Three weeks later the prompt still says "domani", next to today's date, so the character
  may wish good luck for an interview that is over.
- The day is known: `valid_from` of a memory is the time of its newest source message, and an episode has
  `occurred_at`. Neither reached the prompt.

## Decision
- A memory or episode whose text holds a word that counts from the day it was said is shown with that day:
  `- [sicuro] Ha un colloquio domani. (detto sabato 7 novembre)`. The words are the list
  `prompts/it/relative_dates.txt`; a language without the list gets no day. The year is added when it is not the
  current one.
- The other memories stay as they are, so most lines cost nothing more.
- The day is a date, not "tre settimane fa", so a line does not change from one reply to the next.
- With real time off there is no day, as there is no date in block 4. The zone travels in `ContextRequest` and
  `RetrievalQuery`, None when real time is off.
- Nothing is written to the database, and the extraction prompt does not change.

## Alternatives
- Giving the dates of the messages to the extraction prompt, so that the model writes "il 9 novembre" and fills
  `valid_until`. It would also make temporary memories expire on the right day. Not taken yet: that prompt found 3 of 43
  expected items in one version and 39 in another ([evidence](../verification/2026-12-09-extraction-rocinante.md)), so
  no change to it goes in without a run of T-QLT-06 on the GPU.
- Replacing "domani" with the date by code. Rejected: "sabato" may be the last or the next one, and a wrong date reads
  as a fact.
- The day on every memory: about 10 more tokens a line by the project's estimate, on up to 24 lines, mostly for facts that do not depend on it.

## Consequences
- A weekday also matches a habit ("prova ogni martedì"), which gets a day it does not need.
- A memory whose text the user edits keeps the day of its source message.
- A temporary memory without `valid_until` still expires after 7 days.
- Not measured: whether the two text models read the day correctly.
- Tests: unit tests of the list, the line and the day, and an integration test of the retriever. They were written and
  have not run.
