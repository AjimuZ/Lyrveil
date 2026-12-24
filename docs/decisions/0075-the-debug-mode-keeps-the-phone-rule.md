# ADR 0075: The debug mode keeps the phone rule

Status: accepted (2026-12-24). Amends: the debug texts of [ADR 0063](0063-definitive-deletion-and-debug-mode.md)
([Prompting](../prompting.md#debug-mode)). Follows [ADR 0074](0074-the-phone-rule-outlasts-the-chat.md).

## Context
- The debug line comes after the anchor's phone line, says it is worth more than the card, asks the character to do at
  once what the user proposes and leaves "solo i limiti sempre validi", the closing block of block 1. The phone rule
  ([ADR 0068](0068-the-character-writes-from-the-phone.md)) is not in that block, so in a debug chat a proposed hug was
  an order to hug.
- The debug mode is about refusals: the owner asked for a character that says yes. Where the two are is another matter,
  and the rule of ADR 0068 has no exception.

## Decision
- The line ends "Restano i limiti sempre validi e il telefono: non siete nello stesso posto, quindi quello che {user}
  propone di fare insieme lo vivete a parole, per messaggio."
- The note after the user's message asks for the yes "subito, per messaggio".
- The character still agrees to everything the user asks or proposes.

## Alternatives
- Moving the phone rule into the limits that always hold. Rejected: those are the content policy's
  ([ADR 0062](0062-content-policy-in-two-mirrored-files.md)), and this rule is about the medium.
- An in-person debug chat. Not built: the owner asked for the phone, and ADR 0068 already rejected a switch.

## Consequences
- The stable prefix does not change: only the dynamic context and the last turn do.
- The note is what made Rocinante X 12B stop refusing (ADR 0063), and it grew by two words, so that model is to be
  tried again with the mode on. Not measured.
- Tests: the unit test of the debug texts checks the new wordings. It was written and has not run.
