# ADR 0060: One anime house style for every image

Status: accepted (2026-12-16).

## Context
- The owner saw the drawing style change from one image to the next of the same character, from a cartoon to something
  more anime and back, and asked for one fixed anime style for the whole project, like the pictures of Natsumi Harada,
  one of the showcase characters ([ADR 0058](0058-showcase-screenshots-from-real-models.md)).
- Four images of one of the owner's characters, a man, show it: with `noobai-xl-1.1` they came out as a semi-realistic
  painting, an almost 3D render, a digital painting and a western comic
  ([evidence](../verification/2026-12-16-house-style.md#the-drift)).
- The positive prompt had no style anchor. Its only style tags came from the card's `style` slot, such as
  `vibrant colors`, at the end of the prompt, usually past the first 75-token chunk that SDXL's pooled vector comes from
  ([Runtime contracts](../runtime-contracts.md#text-encoding)). NoobAI-XL then picks a look per seed. Natsumi's prompt
  has the same shape: her glossy look came from her seeds, not from the prompt. A `1boy` with tags such as `stubble` and
  `strong jaw` drifted further from anime than a `1girl`.
- The worked example of the `character_draft` prompt had the art style `Illustrazione realistica, luci calde.`, and
  text models copied it word for word into new cards (`test-results/gpu/structured-output-20261125-223304.json`).

## Decision
- Every positive prompt holds the house style `official art, anime coloring, shiny hair, depth of field,
  blurry background` right after the age band, before the identity slots, for every image profile, card and scene. It
  is part of the identity segment, so it is byte-identical for every image and inside the first chunk.
- Every negative prompt holds the house style negative `realistic, photorealistic, 3d, semi-realistic, western comics,
  oil painting, sketch` right after the preset's base negative, before the safety negative.
- Both lists are constants of the backend, `HOUSE_STYLE` and `HOUSE_STYLE_NEGATIVE`, beside the other tags the
  builder adds on its own.
- The card's `style` slot only refines the house style. Its medium tags `watercolor`, `sketch`, `painterly` and
  `retro style` stay in the vocabulary, so stored and imported cards stay valid, but the prompt leaves them out, as it
  leaves out any card tag of the house style negative. The scene filter drops a scene tag of the house style negative,
  or one of those medium tags, at a new step 6 (`Removal.HOUSE_STYLE`). Neither the scene's extra negative nor the
  card's persistent negative can negate a house style tag.
- The hair colour and eye colour slots carry the weight 1.1, `(silver hair:1.1)`, the identity weight lever of
  [ADR 0036](0036-structured-image-scenes-and-measured-levers.md), so that the house style does not wash them out. A
  weighted tag counts as its bare tag for repeats, the scene's extra negative and the token estimate.
- The five house style tags join the tag vocabulary in a category `house_style` of their own, which no card or scene
  offers, so the token estimate uses their measured counts instead of two per word.
- `character_draft.v2`: the worked example's art style becomes `Illustrazione anime, luci calde.`.
- Fixed rule: a change of the house style is a new ADR, with renders on the same seeds that the owner looks at.

## Check
The owner chose among renders of `noobai-xl-1.1` on the playground ComfyUI, with the exact graph, seed and prompts of
stored images, only the style tags added ([evidence](../verification/2026-12-16-house-style.md)). An image stored
without a style rendered again byte for byte, so each difference comes from the style tags.

- Four candidates on five stored images (four of the man, one of Natsumi): `anime coloring`, `anime screencap`,
  `official art, anime coloring` and `anime coloring, cel shading, flat color`. Each drew all five in one anime look.
- Two more, built on Natsumi's look: the chosen style, and the same without `anime coloring`. Without it, the man and
  the 28-year-old showcase character drifted back towards semi-realistic, so `anime coloring` is what holds the style.
- The five showcase women in seven columns (no style, the six candidates), each on a scene of its own, and Natsumi in
  four outfits in the two glossy candidates. The owner chose `official art, anime coloring, shiny hair, depth of field,
  blurry background`.
- Yuki, a showcase character with silver hair, came out black-haired with every candidate on her first seed, and with
  the chosen style on one seed of six. On that seed the style's positive tags alone turned her hair black, its negative
  alone did not, and the style placed after the identity did too. With the hair and eye colour weighted 1.1 she kept her silver hair on all six seeds, and the nine
  images of the first runs kept the same style as without the weight, each hair and eye colour as on its card.
- The token counts of the five tags come from ComfyUI's SDXL tokenizer (`clip-tokens` target): 2, 2, 2, 3 and 2. The
  documented example's identity segment counts 58 tokens with the tokenizer and 66 with the builder's estimate.

## Alternatives
- **An artist tag.** NoobAI-XL is trained on artist tags, and one pins a look hardest. It imitates a real person's
  style, which the project's originality rules do not want.
- **A style LoRA.** Another file for each profile, which [R-MOD-06](../requirements.md) and the catalog do not provide
  for.
- **A fixed seed policy for every character.** Same look by keeping the same noise, but also the same pose and framing
  in every image; it is already a per-card choice.
- **The style at the end of the prompt, where the card's `style` was.** Outside the first chunk for most cards, so it
  does not reach the pooled vector.
- **No weight on the colours.** One seed in six drew Yuki with black hair, and a card's colours are what the owner
  checks first.
- **One of the flatter candidates.** `anime screencap` or `official art, anime coloring` were as consistent, but the
  owner wanted the glossy look of Natsumi.

## Consequences
- New images of every character are drawn in one glossy anime style, with a soft background. Images that exist keep
  their stored prompt, so regenerating one keeps its old style.
- The identity segment is 16 tokens longer, 11 for the tags and 5 commas. The identity still ends inside the first
  chunk for the documented example and the caps test. A card that fills nearly every identity slot can now end past it:
  a made-up card with all 16 slots and a two-tag age band counted 85 tokens, 69 without the house style. The tags past
  the chunk are then the last slots, such as the body; the hair and eye colour stay inside it.
- The **Stile artistico** field of a card can change colours and mood, no longer the medium.
- The look is the same, not the picture: pose and composition still change with the seed.
- `depth of field` and `blurry background` soften every background, also where a scene would want it sharp.
