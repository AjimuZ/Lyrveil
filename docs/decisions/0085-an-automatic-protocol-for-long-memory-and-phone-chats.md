# ADR 0085: An automatic protocol for long memory and phone chats

Status: accepted (2026-12-24). Adds to the quality level of
[ADR 0034](0034-character-consistency-protocol-and-verified-profiles.md). Measures
[ADR 0076](0076-a-recorded-check-for-replies-in-person.md) and
[ADR 0077](0077-the-old-story-in-the-prompt-of-long-chats.md). Owner request of 2026-12-24: long-term coherence and the
phone chat matter most.

## Context
- The exit of [P21](../roadmap.md#p21-long-term-coherence) asks for chats of 100 and 300 messages that somebody writes
  and reads by hand.
- T-QLT-05 cannot measure long memory. It sends each message right after the last reply, and the extraction and the
  summaries start only after 20 seconds without user activity. In its chats they never run.
- T-MEM-22 measures the search over memories written by hand. It says nothing about what the model stores, nor about
  what it does with a memory.
- V14 is counted for every reply, but no chat was written to provoke it.

## Decision
- Two tests in one file of the quality level, over one invented chat: T-QLT-09 (long memory) and T-QLT-10 (phone chat).
  One person texts Nerea for more than a year, in 18 chapters of 24 messages. The tables are in
  [Long-memory and phone-chat protocol](../consistency-engine.md#long-memory-and-phone-chat-protocol).
- The driver stops after each chapter until the memory work is done, so facts pass through the real extraction, the
  real summaries and the real search.
- The questions have four types: recall, update, time, and abstention, which asks about something never told. They come
  from the five abilities of LongMemEval ([arXiv 2410.10813](https://arxiv.org/abs/2410.10813)): information
  extraction, multi-session reasoning, temporal reasoning, knowledge updates and abstention. Multi-session reasoning is
  left out. The Italian chat, the questions and the scoring are ours.
- A question comes at least two chapters after its fact, and a fact is asked once, because the answer enters the
  history. The plan checks these rules on every load.
- For each wrong answer the result names the step that lost the fact: extraction, retrieval or model.
- The default length is 336 messages, `long` has 1,008, and `short` checks only the wiring. A plain `test quality`
  leaves the file out.
- The character is a copy of the demo Nerea with narration `libera`. With `nessuna`, her own value, N3 removes the
  gestures between asterisks before V14 reads them. The demo character is not changed.
- Only the run itself can fail the tests: a missing reply, memory work that failed or did not end, no merged summary in
  a prompt, checks that were not read. The other targets are written in the result with "met" or "not met". They become
  hard with a new record, after both catalog profiles have a full run.

## Alternatives
- The text model as the judge of the answers: a second opinion from the model under test, and one more generation for
  each question. Lists of fragments are coarser, but anybody can check them, and the result keeps every answer.
- Longer chats in T-QLT-05: its scores have a baseline, and every run would pay for the waits.
- Memories written straight into the database: faster, but it leaves out the extraction, the step most likely to lose
  a fact.
- Resuming a stopped run. Not in this version: the result file is written again after each chapter, so a stopped run
  keeps what it measured.

## Consequences
- Fragments make mistakes in both directions. A right answer in other words counts as wrong. An abstention counts as
  right when the reply says it does not know and then invents a value that no fragment names. Hedges ("se non ricordo
  male") do not count as admissions, and every such question rejects the likely inventions, but that list is never
  whole. A person has to read the wrong answers and the right abstentions before a target becomes hard.
- One question is worth 17 points of its category in a default run, and 6 in a `long` run. A single default run is an
  indication.
- V14 is a lower bound (ADR 0076), and P1 to P4 with it. They describe a character that may tell gestures, not the demo
  Nerea as shipped.
- All the messages are sent on one day, with the switch for the real date off, because the story goes through more than
  a year. The dated memories of [ADR 0078](0078-a-memory-shows-the-day-it-was-said.md) stay a check by hand.
- The durations are computed from earlier measurements, not measured: 32 minutes for a profile by default, 87 with
  `long`.
- The unit tests of the plan and the scores passed on 2026-12-25. The protocol itself has not run.
