# P19.6: hands and bare feet, 2026-12-17

Status: recorded 2026-12-17, for [ADR 0072](../decisions/0072-hands-seen-by-the-character-and-toes-in-the-feet.md). A
controlled comparison of prompt variants on fixed scenes and seeds, judged blind; not a protocol of the `quality`
level. Run on the separate demo data volume, so no chat of the owner was read or touched; no chat was created.

Machine: Windows 11 Pro with Docker Desktop, RTX 4070 12 GB, nothing else on the GPU during the renders. Image model:
NoobAI-XL 1.1 with the installed `noobai-xl-1.1` settings: 832x1216, 28 steps, CFG 5.5, `euler_ancestral`, and the
second pass at 1.5x with `denoise` 0.45, so each photo is 1248x1824. Characters: the showcase's Kaede (orange hair,
amber eyes, a dark suit) and Yuki (silver hair, blue eyes).

## Method

A script in the backend container built each prompt with the installed `VisualConsistencyService` and the `noobai`
preset from a fixed `ImageScene`, changed only the tags of the variant, and drew it through ComfyUI under an image
lease of the orchestrator. No text model was involved. Seeds 61001 to 61006 for the hands and the feet, 61001 to 61003
for the other variants. Scenes, all by day with `soft lighting`:

| Scene | Scene fields |
| --- | --- |
| Hands | `focus` hands, `close-up`, indoors |
| Feet | `focus` feet, `close-up`, outfit `scene` with `barefoot`, beach |
| Barefoot | `full body`, `sitting`, outfit `scene` with a white sundress and `barefoot`, beach |

Variants:

| Name | Change |
| --- | --- |
| A | none: the prompts of ADR 0071 |
| H1 | hands: `upper body, head out of frame, hand focus, hand up, fingernails` |
| H2 | hands: `head out of frame, hand focus, own hands together, fingernails` |
| H3 | hands: `pov hands, hand focus, fingernails` |
| F1 | feet: `feet, toes` after `foot focus`, and `bad feet` after `fewer digits` in the negative |
| N1 | barefoot: `bad feet` in the negative only |

The 60 photos of hands and feet (A, H1, H2, H3 and F1) were copied under random names, reduced to 800 px wide. Two
agents judged all of them, one from the first name and one from the last, without the key: whether the hand or foot
can be made out, and for each visible hand or foot the number of fingers or toes and a verdict, `correct`,
`wrong_count`, `malformed` or `unclear`.

## Results

Two numbers per cell: the two judges. "Clean" counts the photos with a readable subject, at least one correct hand or
foot of the subject, and none wrong or malformed.

| Variant | Photos | Readable | Clean | Correct | Wrong count | Malformed | Unclear |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Hands A | 12 | 6, 6 | 1, 3 | 1, 3 | 0, 0 | 0, 1 | 5, 3 |
| Hands H1 | 6 | 5, 5 | 2, 0 | 2, 0 | 0, 1 | 1, 2 | 3, 3 |
| Hands H2 | 6 | 6, 6 | 0, 1 | 0, 2 | 0, 0 | 1, 2 | 11, 8 |
| Hands H3 | 12 | 12, 11 | 3, 4 | 3, 4 | 1, 1 | 3, 4 | 9, 6 |
| Feet A | 12 | 12, 12 | 7, 8 | 8, 9 | 2, 2 | 1, 0 | 11, 12 |
| Feet F1 | 12 | 12, 12 | 8, 9 | 15, 15 | 2, 2 | 1, 0 | 4, 5 |

- Hands A: half the photos are a close-up of skin, an arm or a wrist with no hand to count.
- H3 shows a hand in every photo, often with nails and a recognisable back or palm; about half of the hands that can be
  judged still have a wrong count or a malformed finger. No photo of H3 showed a head.
- H2 joins the hands, so the fingers hide each other and most hands are `unclear`.
- F1 draws the toes larger and in view; the two wrong counts stay.
- N1, not judged blind: on the six photos the composition stayed the same as in A and the feet, small in a full-body
  photo, changed little.

The builder of this change writes the positive prompts of H3 and F1 byte for byte, and the negative of F1; the
negative of H3 lacked `bad feet`.

## Limits

- 12 photos per variant: enough to see that the hand became readable, too few for a precise rate of good hands.
- The judges agree on the direction, not on every hand: hands in motion or partly out of frame are judged differently.
- The final negative was not drawn on the photos of the hands, the photo of the character waving or holding a cup, or
  any other scene: the GPU went to another program before that run. The hands of the character in ordinary photos,
  waving or holding a cup, were drawn only with variant A, on three seeds each, and judged by eye, not blind: mostly
  right, with one odd waving hand.
- Not run through the real job with a text model: the scene of a real request may write another framing, which the
  focus tags replace.
