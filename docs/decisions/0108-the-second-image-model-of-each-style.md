# ADR 0108: The second image model of each style draws in one pass, with a graph and a prompt of its own

Status: accepted (2026-12-25). Applies [ADR 0104](0104-the-style-of-a-character-and-its-image-model.md) and
[ADR 0106](0106-a-blind-comparison-decides-the-default-image-models.md) in the app. Adds a meaning of **Alta** to
[ADR 0026](0026-two-pass-image-rendering.md), and a rule for a picture that is drawn again to
[ADR 0088](0088-the-user-chooses-the-image-profile.md).

## Context
- The owner decided that each style has a second image model: Anima Aesthetic v1.1 for anime, Juggernaut Moss V1 for
  realistic characters. Each comes in three files, a diffusion model, a text encoder and a VAE.
- They are not SDXL. Their graphs have other nodes, no CLIP skip and one sampler. Their text encoders are language
  models: Anima reads tags and plain English, Juggernaut Moss reads sentences.
- **Alta** is a second pass over a picture enlarged by 1.5, because SDXL draws well only near one megapixel. These two
  models draw 1.5 megapixels and more at once.
- The prompt of a picture is stored and used again by **Rigenera**. Until now any model could draw it when its own was
  gone, because all of them were SDXL.

## Decision
- **One pass at both qualities.** For these models **Alta** and **Rapida** differ in the size only:

  | Aspect | **Alta** | **Rapida** |
  | --- | --- | --- |
  | Square | 1248 x 1248 | 1024 x 1024 |
  | Portrait, landscape | 1040 x 1520, 1520 x 1040 | 832 x 1216, 1216 x 832 |
  | Tall, wide | 960 x 1680, 1680 x 960 | 768 x 1344, 1344 x 768 |

  The steps and the CFG are the same. A picture out of memory gets the same tries as before: the same size decoded in
  tiles, then **Rapida** once.
- **The preset names the architecture.** The catalog refuses a profile whose files or prediction no graph draws, so
  every profile of the catalog can be chosen.
- **Code writes the prompt, from the same slots, without another call of the text model.** The rules of a photograph
  ([ADR 0105](0105-the-words-of-a-photograph.md)) hold for both models: every person is an adult with an age as a
  number, dressed, without a name or a word for a young look, and no negative fights that. No tag has a weight, because
  these encoders read weights on another scale. The safety negative and the lowest CFG are those of
  [ADR 0103](0103-nothing-switches-off-an-image-safeguard.md).
  - Anima gets the tags of the anime style, with the phrase of the ages after the age band.
  - Juggernaut Moss gets the phrases of a photograph in short sentences, in the order of its card. A sentence about hair
    or clothes names its person when there are more. A photo of nobody opens with the place and ends with a sentence
    that keeps `adult`.
- **A stored prompt is drawn only by a model of its architecture.** When the model of a picture is gone, the active one
  of its style draws it if the architecture is the same, or else the default one if that is the same. Otherwise the job
  ends with the refusal of a missing model, which names the one to download.
- **They are choices.** The defaults, the recommended mark and what setup downloads do not change. The screen says what
  is known about each: that it was not tried on this computer yet, and of Juggernaut Moss that it is slower.
- **The blind comparison draws with the app's code.** Its four models are the image profiles of the catalog, each with
  the prompt, the graph and the values of the app. The folders of their files are mounted for the app too, and no
  longer for those tests only, as ADR 0106 says.
- A custom image model stays one SDXL checkpoint.

## Alternatives
- Two passes for **Alta** here too. The study estimates 45 to 54 s for Anima, at or over the limit of ADR 0026, and the
  authors' graphs have one pass.
- More steps for **Alta** at one size. The cards give 30 steps as the normal value, and a small picture would stay
  small.
- 2 megapixels, which the card of Juggernaut Moss prefers. It costs time and memory that nobody measured on 12 GB, and
  the comparison of ADR 0106 is fixed at the sizes above. A measurement can change it.
- Let any model of the style draw an old prompt. A tag list for SDXL makes a poor sentence for the other encoder, and
  the picture would change its look without a word.
- Let the text model write the sentences. It takes more time, and a writer can forget the age or the clothes.

## Consequences
- The two prompts of the present models do not change by a byte.
- **Alta** of these models is smaller than **Alta** of an SDXL model, 1040 x 1520 against 1248 x 1824.
- An old picture of a deleted Anima cannot be drawn again until Anima is back. The refusal says so.
- Nothing has been drawn: the graphs were read in the sources of the pinned ComfyUI, and the words come from the cards.
