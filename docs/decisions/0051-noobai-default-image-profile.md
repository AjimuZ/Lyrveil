# ADR 0051: NoobAI-XL 1.1 as the default image profile

Status: accepted (2026-12-09). Owner decision. Supersedes, in part: [ADR 0024](0024-selectable-model-profiles.md) (the
default image profile). Changes the default that R-MOD-04 names.

## Context
- The catalog holds three image profiles. Since ADR 0024 the default on both tiers was `illustrious-xl-v2.0`.
  [Rule 4](../models.md#defaults-and-how-they-can-change) changes the default only after the owner's blind review of
  the full image grid: 538 renders, about 3.5 hours on the GPU, and 558 items to rate
  ([evidence](../verification/2026-11-26-image-quality.md)).
- On 2026-12-09 the agent compared `noobai-xl-1.1` with the default on the 18 default-variant prompts of the grid
  ([evidence](../verification/2026-12-09-image-quality-tags.md#noobai-xl-11-against-the-default)). NoobAI looked better
  in 9 pairs, worse in 4, the same in 3 and mixed in 2. It looked adult in all 18 images, while the default looked
  younger than the age band in 5. NoobAI drew a character twice in 2 images, which `solo` then removed
  ([ADR 0050](0050-solo-after-the-subject-tag.md)).
- The owner rated a blind page of the same pairs, but its side key had been overwritten, so the answers could not be
  decoded ([evidence](../verification/2026-12-09-image-quality-tags.md#the-owners-blind-page)). The owner then decided
  without a further comparison: NoobAI is the best of the three. The defects they saw were hands with extra fingers
  and, at times, a character drawn twice.

## Decision
- `noobai-xl-1.1` is the default image profile on both tiers, with its `noobai` prompt preset.
- `ImageSettings`, which the worker uses while no settings store exists, holds the same profile, checkpoint and preset.
  A unit test keeps them equal to the catalog's default.
- The full image grid does not run for this choice. Rule 4 stays for later changes of the default.
- `illustrious-xl-v2.0` and `illustrious-xl-v1.0` stay in the catalog as alternatives. Setup no longer downloads them.

## Alternatives
- **Keep `illustrious-xl-v2.0` until the full blind review.** The owner chose not to wait for it.
- **Remove the Illustrious profiles from the catalog.** The switch does not need it, and R-MOD-04 promises a choice of
  image model.

## Consequences
- New images use NoobAI and the `noobai` preset: quality tags `masterpiece, best quality, newest, absurdres, highres`,
  rating `safe` and the NoobAI negative. Images already made keep their file and their recorded prompt and profile.
- The **Alta** values stay. Euler a, 28 steps and CFG 5.5 at 832x1216 are within the settings the NoobAI card
  recommends. The time per image is about the same: 21.2 s against 20.7 s in the comparison.
- Setup downloads 7.11 GB for images instead of 6.94 GB, so the default profiles total 14.58 GB on both tiers. The
  license to accept is the Fair AI Public License 1.0-SD ([Licensing](../licensing.md#noobai-xl-11)).
- Hands with extra fingers remain the defect the owner sees most.
- On the reference machine both checkpoints are in the models volume. `Illustrious-XL-v2.0.safetensors` (6.94 GB) stays
  there until the owner deletes it.
