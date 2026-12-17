# ADR 0072: The hands seen by the character, the toes in the feet, `bad feet` in the NoobAI negative

Status: accepted (2026-12-17). Amends: the focus tags of
[ADR 0071](0071-a-photo-shows-what-was-asked.md) and the `noobai` base negative of
[ADR 0052](0052-hand-error-tags-in-the-noobai-negative.md). Owner request of 2026-12-17: better hands and bare feet.

## Context
- Since ADR 0071 a photo of the hands opens with `close-up, hand focus, head out of frame` and a photo of the feet
  with `close-up, foot focus, head out of frame`. Drawn with NoobAI-XL 1.1, the hands often came out as a close-up of
  skin where no hand can be made out; the feet showed feet, but their toes were often too small or hidden to count.
- The `noobai` negative names hands (`bad hands, mutated hands, extra digits, fewer digits`) and nothing for feet. On
  Danbooru `bad_feet` is a general tag on 3,942 posts, `pov_hands` on 52,318, `hand_focus` on 2,999, `toes` on
  250,768 and `feet` on 285,146 (tag API, read 2026-12-17), so the model has seen what they name.
- [R-MOD-06](../requirements.md) adds no detection model, so a hand detailer is not available
  ([ADR 0052](0052-hand-error-tags-in-the-noobai-negative.md)).

## Decision
- `FOCUS_TAGS["hands"]` is `pov hands, hand focus, fingernails`: the hands as the character sees them when it
  photographs them. `close-up` and `head out of frame` are dropped; no photo of the hands drawn with the new tags showed
  a head.
- `FOCUS_TAGS["feet"]` is `close-up, foot focus, feet, toes, head out of frame`.
- The `noobai` base negative holds `bad feet` right after `fewer digits`. The `illustrious` negative does not change.
- The rule of ADR 0052 stands: the next lever for the hands is a hand detailer, which needs a new ADR that changes
  R-MOD-06, with the owner's approval.

## Check
Fixed scenes drawn straight on ComfyUI with the installed `noobai-xl-1.1` settings and the built prompts, no text
model involved: Kaede and Yuki of the showcase, seeds 61001 to 61006
([verification](../verification/2026-12-17-p19-6-hands-and-feet.md)). Two agents judged 60 photos of hands and feet
under random names, without knowing the variant: for each visible hand or foot, the number of fingers or toes and a
verdict (correct, wrong count, malformed, unclear). The two numbers below are the two judges.

| Photos (12 each) | Readable | Clean photos | Correct | Wrong count | Malformed | Unclear |
| --- | --- | --- | --- | --- | --- | --- |
| Hands before (`close-up, hand focus, head out of frame`) | 6, 6 | 1, 3 | 1, 3 | 0, 0 | 0, 1 | 5, 3 |
| Hands after (`pov hands, hand focus, fingernails`) | 12, 11 | 3, 4 | 3, 4 | 1, 1 | 3, 4 | 9, 6 |
| Feet before | 12, 12 | 7, 8 | 8, 9 | 2, 2 | 1, 0 | 11, 12 |
| Feet after (`feet, toes`, `bad feet`) | 12, 12 | 8, 9 | 15, 15 | 2, 2 | 1, 0 | 4, 5 |

A clean photo shows its subject readably, with at least one correct hand or foot and none wrong or malformed.

- The hands: a hand is now in every photo instead of half of them, and the clean photos go from 1 or 3 to 3 or 4 of
  12. Of the hands that can be judged, about half are still drawn wrong (4 of 7 and 5 of 9): the prompt makes the hand
  visible, not right.
- The feet: the toes can be counted on almost twice as many feet (15 against 8 or 9), with the same two wrong counts.
- Two other compositions of the hands were drawn on three seeds: `upper body, head out of frame, hand focus, hand up`
  (5 of 6 readable, clean 2 and 0) and `own hands together` (6 of 6 readable, the fingers hidden in most of them).
- `bad feet` alone on a seated full-body photo at the beach changed little on six photos; the feet are small there and
  were not judged blind.

## Alternatives
- **A hand detailer.** It finds each hand and draws it again at a higher resolution, the usual fix for the half that
  stays wrong. It needs a detection model and custom nodes, which R-MOD-06 excludes.
- **A stronger second pass for photos of a detail.** A `denoise` above 0.45 draws more of the hand again, but more of
  everything else too; not measured.
- **`hands up` or `own hands together`.** Readable too, but they fix the pose of the hands, and the fingers hide each
  other.
- **No change.**

## Consequences
- A photo of the hands shows a hand. The anatomy of the hands improves only a little; a detailer is the lever left.
- A photo of the feet shows countable toes more often.
- Every new NoobAI photo has a negative one tag longer and so changes a little, as with any change to the prompt. An
  image that exists keeps its stored prompt.
- The final negative with `bad feet` was not drawn on the photos of the hands or on the other scenes; the measured hands
  had the negative before this change.
