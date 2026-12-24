# ADR 0074: The phone rule outlasts the chat

Status: accepted (2026-12-24). Amends: the section `Dove siete:` of [ADR 0068](0068-the-character-writes-from-the-phone.md)
([Prompting](../prompting.md#block-1-global-instructions)). Owner report of 2026-12-24: at times the characters still
forget that they are texting, and the chat becomes a roleplay as if the two were together.

## Context
- ADR 0068 put the rule in block 1 and one line of it in the anchor, and its measurement gave 0 in-person replies out
  of 20, on fresh chats of six messages with one model, Melody 26B-A4B. Long chats were not measured.
- Reading the prompt of a long chat shows two gaps in the rule, both in what its last lines name:
  - It outranked "la tua scheda, lo scenario, il primo messaggio o gli esempi". The memories, the summary and the
    earlier messages were not named. Once one reply plays a scene, that reply is history, then a memory, then a
    summary, and each of them tells the model that the two are together. The longer the chat, the more text says so.
  - It covered what the user *proposes* ("abbracciami"), not what the user *writes as happening* ("\*ti abbraccio\*"),
    which is the usual way a roleplay starts.
- These causes come from reading the code and the prompt. No long chat was replayed.

## Decision
- Block 1 becomes version 4 (`WHERE_YOU_ARE` in `lyrveil/context/blocks.py`):
  - a gesture the user writes as if it were happening is answered as one the user proposes, by message;
  - the last line names every part of the prompt that may hold an in-person scene: the card, the scenario, the
    examples, the memories, the summary and the messages already written. The first message is one of the latter. The
    line ends "da adesso vi scrivete dal telefono", so a chat that already drifted has a point to return from.
- The anchor keeps its line. Nothing already stored is rewritten: past messages, memories and summaries stay as they
  are.

## Alternatives
- Removing in-person scenes from the history, the memories or the summaries. Rejected: it hides from the character
  things the user wrote and can read in the chat.
- A longer line in the anchor. Not taken: the anchor is sent again with every reply, and its line already states the
  rule next to the current message. What was missing is the rank of the rule over the rest, which block 1 states once.

## Consequences
- Every chat gets the text at its next reply, which processes the whole prompt once, since block 1 changed.
- Block 1 grows by two half-lines; its tokens were not counted.
- Not measured: whether the new wording holds in a long chat, or brings back one that drifted, on Melody or on
  Rocinante X 12B. The measurement is the exit of [P21](../roadmap.md#p21-long-term-coherence).
- Tests: the unit test of T-PSN-03 checks the two new wordings. It was written and has not run.
