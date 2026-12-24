# ADR 0082: The character knows its looks

Status: accepted (2026-12-24). Amends: the text of block 2 and its place in the reduction order, delivered in P04.5
([Prompting](../prompting.md#block-2-canonical-identity), [Memory engine](../memory-engine.md#algorithm)). Follows
[ADR 0033](0033-card-fields-for-a-model-independent-voice.md) and
[ADR 0035](0035-structured-visual-identity-and-wardrobe.md).

## Context
- The **Aspetto** tab of a card describes the face, the hair, the eyes, the body, the distinctive marks, the
  accessories and the usual clothing. Only the images read it.
- The reply prompt held none of it. Asked "di che colore hai i capelli?" or "cosa indossi di solito?", the character
  could only invent, and the next photo showed something else.

## Decision
- Block 2 gets two optional lines, after the interests:
  - `Aspetto:` with the face, the hair, the eyes, the body, the distinctive marks and the accessories, in this order;
  - `Di solito indossi:` with the usual clothing.
- They are the Italian free texts of the card, with their placeholders rendered like every card text. The English tags,
  the art style and the named outfits stay out: they are written for the images.
- The Creator has one box per detail, so a user may write only "Neri" under **Capelli**. The text of the hair and of
  the eyes gets its word in front when it does not say it: `Capelli: Neri.`.
- An empty field adds nothing, and an empty tab adds no line.
- In the reduction order the usual clothing goes after the interests, then the looks, then the background details and
  the rest as before. The looks matter less than the past and the traits, which say who the character is, and more than
  the interests, because a wrong answer about them contradicts a photo. The clothing goes first of the two: it is a
  habit, and the chat may say otherwise.
- A lock on a visual field does not keep it in the prompt under pressure, as a locked trait does. It protects the field
  and its tags from automatic changes.

## Alternatives
- The dynamic context, near the reply. Rejected: the looks do not change between replies, so they belong to the text
  that the runtime keeps in its cache ([ADR 0031](0031-stable-prefix-dynamic-context-and-anchor.md)).
- The English tags for a card without Italian texts. Rejected: English words in an Italian prompt, chosen for a picture.

## Consequences
- Every chat of a character with a filled tab gets the text at its next reply, which processes the whole prompt once.
- Proactive messages and image captions build the same block 2, so they know the looks too. The scene prompt of the
  images does not use block 2: its input is the same as before.
- Block 2 grows by the length of the tab, which has no limit, like the biography. Its tokens were not counted.
- Not measured: whether the two text models answer from these lines, and whether they name the clothes too often.
- Tests: T-CON-13. They were written and have not run.
