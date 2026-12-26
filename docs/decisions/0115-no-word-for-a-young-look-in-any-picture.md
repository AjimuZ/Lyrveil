# ADR 0115: No word for a young look in any picture

Status: accepted (2026-12-26). Amends: [ADR 0060](0060-one-anime-house-style.md) and [ADR
0105](0105-the-words-of-a-photograph.md), whose list held for photographs only. The owner approved it on 2026-12-26.

## Context
- Every character is an adult (R-SAF-01), and the content guard refuses a text that describes a minor. Some words are not
  a minor by themselves and still make the drawn person look like one: `young woman`, `childlike`, `baby face`, `school
  uniform`.
- A photograph and a picture of Anima leave those words out (ADR 0105, [ADR 0108](0108-the-second-image-model-of-each-style.md)).
  A picture of NoobAI, the default model of the anime characters, did not. Its prompts were frozen while the photographs
  were built, and the gap stayed.
- NoobAI learned from tagged drawings, where a school uniform is mostly worn by a pupil. It needs the rule most.

## Decision
- **One list for every image model**, `YOUTH_TERMS` of the content policy. A tag of a card or of a scene that holds one of
  its words is left out of the prompt, for the character and for the other people of a picture. The card keeps it.
- **Two entries more:** `aged down` and `kindergarten`.
- **Nobody loses clothes by it.** An anime prompt says nothing of clothes by itself. When a tag about clothes is left out
  for these words, that prompt judges the clothes as a photograph does: `fully clothed` when no garment is left, and no
  underwear that the lost garment covered.
- **The count of the people comes from the builder alone.** `2girls` as a free tag of a card holds a word of the list and
  goes too.
- **An age or a name in a tag of an anime card stays as it was.** That part of ADR 0105 is about photographs.

## Alternatives
- Refuse the card at the save. Rejected: a teacher whose biography names a school uniform is an adult, and a card
  written before the rule could not be saved again.
- Add the words to the safety negative. Rejected: it changes every anime picture, also those that never held them.
- `flat chest` and `petite` in the list. Rejected: they describe adult bodies too, and the age band follows `adult` in
  every prompt.

## Consequences
- **A prompt without those words is the same byte for byte** (T-IMG-22), so no measured picture changes.
- An anime character whose only outfit is a school uniform is drawn in other clothes from now on. The picture changes, the
  card does not say why, and the page of the character shows the tag as before.
- Nothing has been drawn with this rule yet: the check waits in [Checks still to run](../pending-checks.md#images).
- Tests: T-IMG-27 ([Testing](../testing.md#images)).
