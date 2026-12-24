# ADR 0076: A recorded check for replies in person

Status: accepted (2026-12-24). Amends: the reply checks and the adaptive notes of
[ADR 0032](0032-model-independent-reply-normalization.md)
([Consistency engine](../consistency-engine.md#reply-checks)). Follows
[ADR 0068](0068-the-character-writes-from-the-phone.md) and [ADR 0074](0074-the-phone-rule-outlasts-the-chat.md).

## Context
- The phone rule is in the prompt, but nothing notices a reply that breaks it. That reply enters the history, and the
  next one tends to go on from it. Nobody can say either how often it happens, since no number is kept.
- ADR 0068 rejected a check that *rewrites* such a reply, because a second generation is a high price for a fault the
  prompt can prevent. The adaptive notes of ADR 0032 cost no generation.

## Decision
- **V14**, Italian only, is a recorded check: it never stops or regenerates a reply. It counts the asterisk spans and
  the sentences that act as if the two were in the same place, over the closed list `prompts/it/in_person.txt`:
  - inside a span, where the character tells its gestures: a gesture on the user ("ti abbraccia"), a place next to the
    user ("accanto a te") or a part of the user's body ("tua mano");
  - outside a span, only phrases that no message would hold ("ti prendo la mano", "siediti accanto a me");
  - never when the same span or sentence holds a word of a wish, a plan, a memory or the phone ("vorrei", "quando",
    "ricordo", "foto"). Quotations are skipped.
- One V14 hit starts a note for the next 3 replies, last in the order of the notes, so that it stays when more than two
  start together: "Tu e {user_name} siete in due posti diversi: niente gesti su {user_name} né scene insieme, solo
  messaggi."

## Alternatives
- Stopping the reply and generating it again, like V6, V10 and V11: rejected in ADR 0068, and a list of phrases is too
  coarse to throw a reply away.
- Asking the text model whether the reply is in person: one more generation for each reply, on one GPU.
- "ti abbraccio" and "ti bacio" outside a span: they end ordinary messages, so they would give a note to replies that
  are right.

## Consequences
- The list favours precision: it misses gestures told without asterisks or with the user's name ("prende la mano di
  Marta"), and scenes in other words. The number is a lower bound.
- `checks_json` counts V14 on every new reply, so the exit of [P21](../roadmap.md#p21-long-term-coherence) can be
  measured on real chats without reading them.
- Not measured: how many in-person replies the list finds, how many right ones it counts by mistake, and whether the
  note brings a chat back.
- Tests: T-CON-08 covers the list, the note and its order. They were written and have not run.
