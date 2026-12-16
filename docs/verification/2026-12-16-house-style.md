# One anime house style, 2026-12-16

Status: recorded 2026-12-16, for phase P17 and [ADR 0060](../decisions/0060-one-anime-house-style.md).

Machine: Windows 11 Pro with Docker Desktop and an RTX 4070 with 12 GB. Branch `main`, from `925c1d2`, with the change
in the working tree.

## Method
- Every render ran on a playground ComfyUI built from the image runtime's image, with `noobai-xl-1.1`, while Lyrveil
  was drained with `python -m lyrveil.cli drain-gpu`, so only one model was on the GPU. Lyrveil was resumed after
  each session of renders.
- Stored images: the graph each image was rendered with, at the **Alta** preset (first pass 832x1216, 28 steps,
  CFG 5.5, `euler_ancestral`; ×1.5; second pass `dpmpp_2m` `karras`, 14 steps, denoise 0.45; CLIP skip 2), with only
  the style tags added after the age band and the style negative before the safety negative. One stored graph rendered
  again without a change gave the same image (mean absolute difference 0.0), so each difference comes from the tags.
- Showcase characters ([ADR 0058](../decisions/0058-showcase-screenshots-from-real-models.md)): prompts from the
  backend's builder for their cards, one scene each, on fixed seeds.
- The images and sheets stay out of the repository, in the ignored `test-results/style-options/`, because some of them
  show one of the owner's own characters.

## The drift
Four stored images of one of the owner's characters, a man, from one chat: a semi-realistic painting, an almost 3D
render, a digital painting and a western comic. Their prompts had no style tag before the card's `vibrant colors` at
the end, past the first 75-token chunk. A stored image of Natsumi Harada, with a prompt of the same shape, came out in a
glossy anime look: that look came from the seed.

## Candidates

All with the negative `realistic, photorealistic, 3d, semi-realistic, western comics, oil painting, sketch`.

| Candidate | Positive tags | Result |
| --- | --- | --- |
| A | `anime coloring` | The five stored images in one anime look |
| B | `anime screencap` | One look, flat like a TV frame |
| C | `official art, anime coloring` | One look |
| D | `anime coloring, cel shading, flat color` | One look, flat colours |
| E | `official art, anime coloring, shiny hair, depth of field, blurry background` | One look, glossy like Natsumi's, soft background |
| F | E without `anime coloring` | The man and Reika, 28, back towards semi-realistic |

- The five showcase women (Natsumi, Kaede, Yuki, Sayo and Reika) in seven columns, no style and the six candidates,
  showed the same as the stored images.
- Natsumi in four outfits (a track suit, a sundress, winter clothes and a yukata) with E and F kept her face, hair and
  eyes. The track suit's jacket was not drawn with either: a limit of the model, not of the style.
- The owner chose E.

## Silver hair

Yuki has silver hair and blue eyes. Seeds 2871009377, 1940552871, 3054409126, 712093351, 2490187733 and 3901774102:

| Prompt | Silver hair |
| --- | --- |
| No style | 6 of 6 |
| E | 5 of 6: black on 2871009377 |
| E, hair and eye colour weighted 1.1 | 6 of 6 |

On seed 2871009377, every candidate A to F gave black hair. E's positive tags alone gave black hair, E's negative alone
kept it silver, and E placed after the identity slots still gave black hair. The weight changed no style that could be
seen on the six seeds. With E and the weight, the nine images of the first runs (four of the man, Natsumi, Kaede, Yuki,
Sayo and Reika) kept the same style as with E alone, with every hair and eye colour as on the card.

## Token counts

`docker build -f docker/image/Dockerfile --target clip-tokens` counted the five house style tags in the vocabulary:
`official art` 2, `anime coloring` 2, `shiny hair` 2, `depth of field` 3, `blurry background` 2. The file it wrote was
identical to the one in the tree. ComfyUI's SDXL tokenizer, run in the image runtime's image, counted 58 tokens for the
documented example's identity segment with the `noobai` preset, weights included; the builder estimates 66, and 65 with
the `illustrious` preset. A made-up card with all 16 identity slots filled and a two-tag age band counted 85, 69 without
the house style.

## Checks

| Check | Command | Result |
| --- | --- | --- |
| Unit tests | `scripts/lyrveil.cmd test unit` | pass: backend 1314, orchestrator 592, Pester 282, frontend 441 |
| Lint | `scripts/lyrveil.cmd test lint` | pass: docs checks (1831 links, 63 ADRs), ruff, ruff format, mypy --strict, frontend lint and build |

Not run: the integration suite, which takes no filter. Its two assertions on image prompts only check how the positive
prompt starts, and the quality tags still open it. Not tried yet: new images in the real app.
