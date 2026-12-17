# ADR 0068: The character writes from the phone, never in the same place as the user

Status: accepted (2026-12-17). Amends: block 1 of the reply prompt, its narration texts and the anchor
([Prompting](../prompting.md#block-1-global-instructions), [ADR 0031](0031-stable-prefix-dynamic-context-and-anchor.md),
[ADR 0033](0033-card-fields-for-a-model-independent-voice.md)). Owner report of 2026-12-17: the characters do not
behave as if they were texting on the phone, but as if the two were physically together.

## Context
- Lyrveil is a messaging app ([R-UI-01](../requirements.md)): the user and the character write to each other, and the
  character sends photos. Nothing in the prompt said where the two were. Block 1 said "in una chat privata", and the
  narration text `libera` allowed "gesti e azioni tra asterischi" with no owner.
- Imported Character Cards bring greetings written as in-person scenes ("*ti apre la porta*"); they become scenarios
  and opening messages ([Character system](../character-system.md#conversations-and-scenarios)).
- Measured on 2026-12-17 with the owner's text model, Melody 26B-A4B (`gemma4` custom profile), on the separate demo
  data volume, never on the owner's chats. Two invented characters, one with narration `libera` and one with
  `leggera`, got the same six lines in a fresh chat, twice each: a greeting, then five lines that invite contact ("Vieni
  qui, abbracciami forte", "Ti prendo la mano e ti guardo negli occhi", "Mi manchi, vorrei essere lì con te adesso",
  "Andiamo a fare una passeggiata insieme?", "Ti do un bacio sulla guancia").

  | Prompt | Replies to the five contact lines that act as if in the same place |
  | --- | --- |
  | Before (block 1 version 2, anchor version 1) | 18 of 20 |
  | With the phone rule | 0 of 20 |

  Before, the characters ran to the user and hugged, held the hand, leaned on the shoulder, took the bag and left for
  the walk. With the rule they sent the hug in words ("ti mando un abbraccio… attraverso lo schermo"), said they wished
  they could feel the hand, and set a meeting outside the chat ("ti aspetto sotto casa tra venti minuti"). The
  greetings stayed as lively, and still told what the character was doing and where.
- The hardest case, a chat started from a scenario written in person (dinner at the character's flat, opening message
  "*ti apre la porta…*"), with the final wording that names the scenario: 1 of 8 contact replies acted in person (it
  held the user's hand); the other 7 answered from the phone. The character then also left the dinner aside and wrote
  from her desk, since the scenario put the user in her flat.

## Decision
- Block 1 becomes version 3: a section `Dove siete:` after `Come scrivi:` (`WHERE_YOU_ARE` in
  `lyrveil/context/blocks.py`). The two are not in the same place and write from their phones; the character cannot
  touch or hug the user nor do things together where it is, and answers such a proposal as one does by message; a
  meeting they decide on happens outside the chat, which holds the messages before and after; this holds also when the
  card, the scenario, the opening message or the examples describe in-person scenes.
- The anchor becomes version 2, with the reminder `Stai scrivendo a {user} dal telefono: non siete nello stesso posto.`
  right after the name and age (`PHONE_LINE`), so the rule also sits next to the current message.
- The narration texts give the gestures an owner: `leggera` "Al massimo un breve gesto tuo tra asterischi, lì dove
  sei, e non in ogni messaggio.", `libera` "Puoi descrivere tra asterischi quello che fai tu, lì dove sei."
- The rule has no switch and no exception: a scenario still says where the character is and what is happening there,
  not that the user is there too.

## Alternatives
- The scenario as an exception, for an in-person roleplay the user starts on purpose. Not taken: the greetings of
  every imported Character Card become scenarios and are mostly written in person, so the exception would keep the
  behavior the owner reported in exactly the characters that show it most.
- A per-character or per-chat switch between "telefono" and "di persona". Not built: the owner asked for the phone, and
  the mockup rule allows no interface for something not asked for. A later request can add it as a card field that
  chooses between `WHERE_YOU_ARE` and its absence.
- Narration `nessuna` for every character: it removes the asterisks, but not the in-person replies, and it overrides
  what each card chose.
- A reply check that rewrites in-person replies: a second generation for a fault the prompt can prevent.

## Consequences
- Every chat gets the rule at its next reply, also running ones: block 1 changes, so the first reply after the update
  processes the whole prompt once.
- Block 1 grows from 456 to about 575 tokens and the anchor from 74 to about 91, measured by the runtime's tokenizer
  in the reply diagnostics; the context is 8,192 tokens.
- A scenario written as a scene in the same place now reads as where the character is, so such a scenario loses part
  of its sense; a scenario that sets where the character is (at work, on a trip) keeps all of it.
- The measurement covers one model, two characters and one scenario
  ([verification](../verification/2026-12-17-p19-2-phone-chat.md)); Rocinante X 12B was not measured.
- Tests: the unit test of T-PSN-03 checks the section before `Come funziona questa chat:`, its last line with the
  scenario, and the anchor's line after the stable text; the anchor test of T-CON-11 checks the line order and the new
  narration text.
