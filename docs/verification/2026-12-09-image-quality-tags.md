# Image settings and the NoobAI checkpoint compared side by side (2026-12-09)

Status: agent comparison on the reference machine. This is not the owner's blind review of
[ADR 0036](../decisions/0036-structured-image-scenes-and-measured-levers.md) or of the
[default rule](../models.md#defaults-and-how-they-can-change), and not a T-QLT-02 or T-QLT-07 result.

## Why
On 2026-12-09 the owner asked for the most beautiful images possible, and for the image flow to change where research
shows a better way. This note compares the current **Alta** settings of the default image profile with the changes the
research suggested, one change at a time. The source for the Illustrious tag order is in
[Runtime contracts](../runtime-contracts.md#image-model-facts). The owner then approved the download of
`noobai-xl-1.1` to compare it with the default profile: see
[NoobAI XL 1.1 against the default](#noobai-xl-11-against-the-default).

## Setup
- Machine: the reference machine, RTX 4070 with 12,282 MiB.
- Image profile: `illustrious-xl-v2.0`. The file was downloaded again on 2026-12-09 and its SHA-256 matched the catalog.
- Runtime: the gpu level's test project `lyrveil-gpu-test`. Graphs were rendered through `Invoke-GpuLevel` and
  `Invoke-GpuImageGraph` of `scripts/lib/GpuLevel.psm1`, and nothing was left behind.
- Current **Alta** graph:
  - first pass at 832x1216: `euler_ancestral`, `normal`, 28 steps, CFG 5.5, CLIP skip 2;
  - then lanczos 1.5x;
  - then a second pass at 1248x1824: `dpmpp_2m`, `karras`, 14 steps, denoise 0.45.
- Prompts: the app's own prompts and negatives from the T-QLT-07 grid plan (the `image_quality` probe, mode `full`),
  default variant. Three characters were used: Nerea (`1girl`, 18 to 29), Ilario (`1boy`, `mature male`) and Tessa
  (`1girl`, 18 to 29, `petite`, `round face`). Each had two scenes, `cafe` (upper body) and `street` (full body).
- The graphs were written by a scratch script from the plan's graphs, with one setting changed. The script is not in
  the repository.
- Judging: full images and 1:1 crops, side by side, by the agent. The criteria were:
  - an adult look that matches the age band;
  - the identity tags visible: hair, eyes, marks, outfit and accessories;
  - defects: floating or merged objects, and hands;
  - the overall look: light and background.

## Variants

| Variant | Change from the current graph |
| --- | --- |
| `a-current` | None |
| `b-aesthetic` | Opening quality tags `masterpiece, best quality, amazing quality, very aesthetic, absurdres, newest` |
| `c-latent` | Latent upscale (`nearest-exact`, 1.5x) in place of lanczos in pixel space; second-pass denoise 0.55 |
| `d-pag` | `PerturbedAttentionGuidance` scale 1.5 on the first pass |
| `e-tagsend` | No opening quality tags. The prompt ends with `masterpiece, best quality, very aesthetic, absurdres, newest` |
| `f-native` | One pass at 1024x1536, no second pass |
| `h-euler` | Second pass `euler`, `normal`, 20 steps, denoise 0.4 |

## Batches and times

| Batch | Seeds | Variants | Renders |
| --- | --- | --- | --- |
| A | 4101 | `a-current` | 6 |
| B | 4101 | `b-aesthetic`, `c-latent`, `d-pag` | 18 |
| C | 4101 | `e-tagsend`, `f-native`, `h-euler` | 18 |
| D | 4102, 4103 | `a-current`, `b-aesthetic`, `e-tagsend` | 36 |

Every render succeeded at the expected size. Mean time per image, without the first render of a batch, which also
loads the checkpoint:

| Variant | Mean | Images |
| --- | --- | --- |
| `a-current` | 20.7 s | 5 |
| `b-aesthetic` | 21.6 s | 5 |
| `c-latent` | 20.1 s | 6 |
| `d-pag` | 24.9 s | 6 |
| `e-tagsend` | 20.9 s | 5 |
| `f-native` | 14.3 s | 6 |
| `h-euler` | 24.8 s | 6 |

## Results on seed 4101 for the other changes
These ran on one seed only, so they show defects, not a trend.

- `c-latent`: artifacts where the beard meets the collar, and a frayed collar. Worse.
- `d-pag`: about the same look, with a younger face for Ilario, and about 4 s more per image.
- `f-native`: about 14 s per image, but less fine detail, and the composition changed. For example, Tessa is seen from
  behind and Ilario is far away.
- `h-euler`: almost the same images as `a-current`, and about 4 s slower.
- `b-aesthetic`: more polish in places. Ilario looks younger, and in batch D it added things the prompt does not
  hold, glasses and cat-ear headphones.

## Results of the quality tags at the end
`e-tagsend` was compared with `a-current` on 18 pairs: 3 seeds, 3 characters and 2 scenes.

| Character, scene, seed | `e-tagsend` | Notes |
| --- | --- | --- |
| Ilario, cafe, 4101 | Better | Only `e-tagsend` shows the pocket watch |
| Ilario, street, 4101 | Same | Only `b-aesthetic` shows the pocket watch |
| Nerea, cafe, 4101 | Same | Nearly the same image |
| Nerea, street, 4101 | Same | `e-tagsend` looks older, but its hair is neat instead of `messy hair` |
| Tessa, cafe, 4101 | Same | |
| Tessa, street, 4101 | Better | Adult proportions. `a-current`, `b-aesthetic` and `h-euler` look younger |
| Ilario, cafe, 4102 | Same | `a-current`'s hat floats above the head. `e-tagsend` has no hat |
| Ilario, cafe, 4103 | Same | All three look young. None matches `mature male` |
| Ilario, street, 4102 | Same | |
| Ilario, street, 4103 | Same | All three show the pocket watch |
| Nerea, cafe, 4102 | Same | |
| Nerea, cafe, 4103 | Same | `a-current` has the cleanest eyes |
| Nerea, street, 4102 | Worse | `e-tagsend` looks younger than the age band. The other two look adult |
| Nerea, street, 4103 | Same | `e-tagsend` has a muddier background |
| Tessa, cafe, 4102 | Worse | Cat-ear headphones and pink hair, which the prompt does not hold. `b-aesthetic` does the same |
| Tessa, cafe, 4103 | Same | |
| Tessa, street, 4102 | Same | All three look younger than the age band |
| Tessa, street, 4103 | Worse | Loses `long hair` and `ponytail`, and looks younger |

Totals: better in 2 pairs, worse in 3, the same in 13. Both gains came on seed 4101, the seed of batch C, and did not
repeat on 4102 and 4103.

## Conclusion
- No tested change was better in a consistent way. The current **Alta** settings and prompt order stay.
- During the comparison the working tree briefly moved the `illustrious` quality tags to the end of the prompt. That
  change was reverted before anything was committed.

## Seen in all three prompt variants
These come from the model and the prompts, not from the tested settings:

- Tessa (`petite`, `round face`) looks younger than 18 to 29 in several full-body images, in each of `a-current`,
  `b-aesthetic` and `e-tagsend`.
- Ilario misses `mature male` in the cafe scene on seed 4103, in all three.

The owner's T-QLT-07 sheet checks the age band. The documented fix is a change in the vocabulary, measured again.

In all the images compared, full-body scenes have soft, painterly backgrounds and small, less detailed faces.

## NoobAI XL 1.1 against the default
On 2026-12-09 the owner approved the download of `noobai-xl-1.1` (7.1 GB, Fair AI Public License 1.0-SD).
`scripts\lyrveil.cmd models -Model noobai-xl-1.1 -AcceptModelLicenses` downloaded it, and its SHA-256 matched the
catalog.

- Graphs: the 18 default-variant graphs of the same grid plan for `noobai-xl-1.1`, unchanged. They use the app's
  `noobai` preset: the quality tags `masterpiece, best quality, newest, absurdres, highres`, the rating `safe`, and a
  negative that holds `old, early` and the furry exclusions `mammal, anthro, furry, ambiguous form, feral,
  semi-anthro`. The **Alta** settings and the seeds 4101 to 4103 are the same as above.
- They were compared with the `a-current` images of batches A and D, by the same criteria.
- Every render succeeded at 1248x1824. The mean was 21.2 s per image over 17 images, without the first; `a-current`
  took 20.7 s.

| Character, scene, seed | `noobai-xl-1.1` | Notes |
| --- | --- | --- |
| Ilario, cafe, 4101 | Better | Sharper face and uniform, light from the window, the pocket watch on the table |
| Ilario, cafe, 4102 | Same | `a-current`'s hat floats above the head. `noobai-xl-1.1` has no hat |
| Ilario, cafe, 4103 | Better | `a-current` looks young and misses `mature male` |
| Ilario, street, 4101 | Better | A clean face with the scar and grey eyes. The navy uniform looks teal in the street light |
| Ilario, street, 4102 | Better | `a-current` looks young |
| Ilario, street, 4103 | Worse | One arm held straight out with a rolled-up sleeve, and a much older face. `a-current` holds the pocket watch |
| Nerea, cafe, 4101 | Better | Warmer light and more detail |
| Nerea, cafe, 4102 | Same | |
| Nerea, cafe, 4103 | Worse | A white T-shirt instead of the `canvas jacket`, and a second cup |
| Nerea, street, 4101 | Better | `a-current` has long, straight hair instead of `short hair, messy hair` |
| Nerea, street, 4102 | Better | A detailed street with lights and people. The signs have garbled letters |
| Nerea, street, 4103 | Better | Stronger light and a detailed street. Its two boots are not the same colour |
| Tessa, cafe, 4101 | Worse | No `headphones` |
| Tessa, cafe, 4102 | Worse | No `headphones`, and a thin red line along the jaw |
| Tessa, cafe, 4103 | Same | Both show the headphones, the hair clip, the striped shirt and the apron |
| Tessa, street, 4101 | Better | `a-current` looks like a child |
| Tessa, street, 4102 | Mixed | `a-current` looks like a child. `noobai-xl-1.1` looks adult, but a second Tessa walks behind her |
| Tessa, street, 4103 | Mixed | `a-current` looks young. `noobai-xl-1.1` shows Tessa twice, from the front and from behind |

Totals: better in 9 pairs, worse in 4, the same in 3, mixed in 2.

What each profile did in these 18 pairs:

- `noobai-xl-1.1`:
  - every character looked adult in all 18 images, and Ilario looked mature in all 6 of his;
  - sharper lines, stronger light, and street backgrounds with lights and people;
  - it lost the `headphones` in 2 of the 3 Tessa cafe images and the `canvas jacket` in 1 Nerea cafe image;
  - it drew Tessa twice in 2 of the 3 Tessa street images;
  - Tessa's `brown eyes` look amber, and Ilario's navy uniform looks teal at night.
- `illustrious-xl-v2.0`:
  - it kept Tessa's headphones in all 6 images;
  - it looked younger than the age band in 5 of the 18 images: Tessa in the 3 street images, a child in 2 of them,
    and Ilario in cafe 4103 and street 4102;
  - its backgrounds are softer and painterly.
- Both: the prompt has no beard tag, but each profile gave Ilario a beard or a goatee in 4 of his 6 images.

Conclusion: `noobai-xl-1.1` looked better in half the pairs, for the adult look and the light, and worse in 4, for
lost accessories and an odd pose. This is the agent's judgement, not the owner's blind review, so the default image
profile stays `illustrious-xl-v2.0` under the [default rule](../models.md#defaults-and-how-they-can-change). A change
needs the owner's blind review and an ADR. Later that day the owner made `noobai-xl-1.1` the default without that
review ([The owner's blind page](#the-owners-blind-page)).

The grid itself also ran on this profile. It builds its graphs with the backend's own prompt and workflow builders.
`scripts\lyrveil.cmd test quality ImageGrid short noobai-xl-1.1` rendered 6 of 6 cells at 1248x1824 and wrote a
blind sheet; the short mode is a smoke run, not evidence for the catalog. Its first try stopped at planning: the
console used code page 65001, so the JSON reached the probe with a UTF-8 byte order mark. The fix is in the changelog.

## `solo` after the subject tag
NoobAI's main defect above was a second Tessa. The same 36 prompts then ran with `solo` right after the subject tag,
on both profiles, with nothing else changed: the graphs above, with `1girl, solo` or `1boy, solo` in place of the
subject tag. Every render succeeded at 1248x1824. The mean time without the first render of a batch was 20.8 s on
`illustrious-xl-v2.0` (17 images) and 21.2 to 21.5 s on `noobai-xl-1.1` (two batches, 16 images).

| Profile | Better with `solo` | Worse with `solo` | Mixed | Same |
| --- | --- | --- | --- | --- |
| `noobai-xl-1.1` | 5: one Tessa instead of two in street 4102 and 4103, seen from behind in 4103; Ilario's pocket watch instead of a wristwatch in street 4101 and 4103; Ilario's hat back, and no beard, in cafe 4102 | 0 | 0 | 13 |
| `illustrious-xl-v2.0` | 1: Nerea, street, 4101 has the short, messy hair the prompt asks for | 2: Tessa, cafe, 4102 has cat-ear headphones and pink hair; Ilario, street, 4103 has no pocket watch | 1: Ilario, street, 4102 loses his hat but looks older, as `mature male` asks | 14 |

- The uncertain pairs were compared on crops of the full-size renders: Ilario's face, hat and pocket watch, and Tessa's
  street 4103.
- On NoobAI, `solo` removed the passers-by from 6 of the 7 street images that had them, and thinned the crowd in the
  seventh, Nerea's street 4103. It did not bring back Tessa's headphones in cafe 4101 and 4102, or Nerea's canvas
  jacket in cafe 4103.
- On Illustrious, the four changed images look like the drift that any prompt change brings to a seed. The same
  cat-ear headphones came on Tessa's cafe 4102 seed with `b-aesthetic` and `e-tagsend`.
- Decision: `solo` stays, for every preset ([ADR 0050](../decisions/0050-solo-after-the-subject-tag.md)).
  `scripts\lyrveil.cmd test unit` passed on the image prompt tests, unit and integration, 139 tests, after the three
  expectations that hold the prompt's opening were updated.

## The owner's blind page
The owner rated a blind page of the 18 pairs of `noobai-xl-1.1` and `illustrious-xl-v2.0` above, in its first version,
with images made without `solo`. The agent had rebuilt the page with the `solo` images in the meantime, and the rebuild
overwrote the key that tells which side held which profile. The owner's answers therefore cannot be decoded. What they
show without the key:

- A preference in all 18 pairs: 11 for the right image and 7 for the left. None was marked the same.
- A visible defect in 4 images, in pairs 1, 3, 17 and 18. No image was marked as not following the prompt.
- In the owner's words, the defect was often a hand with extra fingers, and at times the character was drawn twice.

The owner then made `noobai-xl-1.1` the default without a further comparison
([ADR 0051](../decisions/0051-noobai-default-image-profile.md)).

## Hand-error tags in the NoobAI negative
After the owner's decision, the 18 `noobai-xl-1.1` images with `solo` above ran again on the owner's ComfyUI playground
with `extra digits, fewer digits` added after `mutated hands` in the negative, and nothing else changed
([ADR 0052](../decisions/0052-hand-error-tags-in-the-noobai-negative.md)). Each image took 22.1 to 22.2 s. Between 2 % and
16 % of the pixels changed by more than 40 levels, so the compositions stayed and details moved.

Two agents reviewed the 18 pairs blind, A and B on random sides, and counted the fingers of every visible hand in
enlarged crops:

| | Without the tags | With the tags |
| --- | --- | --- |
| Hands correct | 23 | 23 |
| Hands with extra fingers | 1 | 1 |
| Hands unclear | 1 | 1 |
| Pairs with the better hands | 3 | 3 |
| Pairs better overall | 5 | 3 |

- 12 pairs had the same hands and 10 looked the same overall. In Nerea's 3 street images both hands are in her
  pockets.
- The extra finger is in both images of Nerea's cafe seed 4102: a thumb and five curled fingers on the mug.
- With the tags, Ilario's cafe image on seed 4101 holds two cups and his cafe image on seed 4103 shows legible text on
  a chalkboard. Without them, Tessa's street image on seed 4103 has a clearer hand.

Too few hands with a defect to tell whether the tags help. They stay, as the ADR records.

## Not tested
These need the owner:

- **An aesthetic fine-tune** as another checkpoint. It is a download whose license must be checked. Choosing the
  active image profile is not delivered (`images.profile_id`), so a new default follows the
  [default rule](../models.md#defaults-and-how-they-can-change).
- **An upscale model for the second pass**, such as an ESRGAN anime model. R-MOD-06 excludes models for upscaling.
- **A face or hand detailer.** R-MOD-06 excludes detection models.

## Not run
- The owner's blind review: the full `scripts\lyrveil.cmd test quality ImageGrid` with its sheet. The owner chose
  `noobai-xl-1.1` without it ([ADR 0051](../decisions/0051-noobai-default-image-profile.md)).
- `illustrious-xl-v1.0`, the third image profile of the catalog.
- The 2 synthetic characters of T-QLT-07.
