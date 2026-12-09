# ADR 0050: `solo` after the subject tag of every image prompt

Status: accepted (2026-12-09). Supersedes, in part: [ADR 0035](0035-structured-visual-identity-and-wardrobe.md) (the
fixed order of the positive prompt).

## Context
- Every image prompt describes one character. `VisualConsistencyService.build` takes one visual profile, and its
  subject tag is `1girl`, `1boy` or `1other`. In Danbooru tags, which both image presets follow, `solo` marks an image
  that shows one character. The prompts had no such tag.
- On 2026-12-09 the agent compared `noobai-xl-1.1` with the default profile, `illustrious-xl-v2.0`, on the 18
  default-variant prompts of the image grid: 3 characters, 2 scenes and 3 seeds
  ([evidence](../verification/2026-12-09-image-quality-tags.md#noobai-xl-11-against-the-default)). NoobAI drew Tessa
  twice in 2 of the 3 Tessa street images, which the prompt does not ask for.
- The same 36 prompts then ran with `solo` right after the subject tag
  ([evidence](../verification/2026-12-09-image-quality-tags.md#solo-after-the-subject-tag)):
  - `noobai-xl-1.1`: 5 of 18 images were better and none was worse. Both street images that had two Tessas showed
    one. Ilario's pocket watch replaced a wristwatch in two street images, and his hat came back in a cafe image. The
    other 13 were about the same.
  - `illustrious-xl-v2.0`: 14 of 18 images were about the same. One was better: Nerea's hair was short and messy, as
    the prompt asks. Two were worse: cat-ear headphones and pink hair for Tessa, and no pocket watch for Ilario. In
    one, Ilario lost his hat but looked older, as `mature male` asks. These look like the drift any change to a
    prompt brings to a seed: the same cat-ear headphones came on that seed with two other prompt changes the same
    day.

## Decision
- The positive prompt holds `solo` right after the subject tag, for every image preset. The fixed order is: quality
  tags, rating, subject tag, `solo`, `adult` and the age band, identity, outfit and accessories, scene, style, extra.
- `identity_segment` writes it, so it belongs to the identity segment and to its token count.

## Alternatives
- **`solo focus`.** In Danbooru tags it marks an image where other people stand around one character, so it does not
  ask for one character.
- **Negative tags such as `multiple girls` or `2girls`.** They need one tag for each subject type and count, and a
  negative says what not to draw, not that the image shows one figure.
- **`solo` in the `noobai` preset only.** The default profile's images would not change. But the fixed order would
  differ between presets, and the default profile would lose the guard: 18 images without a duplicate do not show that
  it never draws one.
- **No change.** NoobAI keeps drawing some characters twice.

## Consequences
- New images change, as with any change to the prompt. An image that exists keeps its stored prompt, since
  regeneration reuses it.
- Background people are rarer: in the NoobAI street images, `solo` removed the passers-by from 6 of the 7 images
  that had them. A scene that asks for a crowd competes with `solo`.
- The identity segment is 3 tokens longer in the builder's count. `solo` is not in the tag vocabulary, so it counts
  as a free tag: 2 tokens, plus 1 for its comma.
- The comparison is the agent's, on 36 pairs of images. The owner's blind review of the image profiles judges
  prompts that hold `solo`.
