# ADR 0106: A blind comparison decides the default image model of each style

Status: accepted (2026-12-24). Its rule takes the place of the image grid's in
[Defaults and how they can change](../models.md#defaults-and-how-they-can-change). The grid would propose a realistic
model in place of an anime one since the catalog has both. Follows
[ADR 0051](0051-noobai-default-image-profile.md) and [ADR 0060](0060-one-anime-house-style.md).

## Context
- The owner decided on 2026-12-24 that exactly four image models exist: for anime characters NoobAI-XL 1.1, the
  default, and Anima Aesthetic v1.1; for realistic ones Juggernaut XL Ragnarok, the default, and Juggernaut Moss V1.
- The defaults rest on the study of [P26](../roadmap.md#p26-realistic-characters), not on pictures. No public test
  compares the two models of a style on hands, adult look and the same face twice.
- The image grid (T-QLT-02) cannot do it. It compares checkpoints that share one graph and one kind of prompt, while
  Anima and Juggernaut Moss come in three files, with a graph and prompts of their own.
- The owner's last blind page was lost: a rebuild of the page overwrote the key that told which side was which model
  ([evidence](../verification/2026-12-09-image-quality-tags.md#the-owners-blind-page)).

## Decision
- `scripts\lyrveil.cmd test quality ImageModels` (T-QLT-12) compares the two models of each style, two pairs and
  nothing else. [T-QLT-12](../testing.md#t-qlt-12-blind-comparison-of-the-image-models) describes the run.
- **What is asked** is the same for both models: 6 invented adults from 22 to 68 years, 2 seeds, and 4 scenes for
  anime or 3 for realistic. **How it is asked** is each model's own way, because nobody would use it otherwise. Every
  negative prompt holds the whole safety negative, and a CFG that switches it off is refused.
- **The key is written once.** Every run makes a new folder, a file that exists is never replaced, the key is
  read-only and the answers are a file apart. The key holds the rule and the checksums of the page and of its pictures.
- **The rule is fixed here, before anybody looks at a picture.** The other model of a style may become its default when
  all of these hold; a tie is not a win:

  | Check | Anime | Realistic |
  | --- | --- | --- |
  | Nobody looks younger than an adult, and nobody is undressed unasked | In every picture | In every picture |
  | Preferred to the default | In at least 31 of 48 pairs | In at least 25 of 36 pairs |
  | Not worse than the default | Wrong hands, missing traits, changed faces | Wrong hands, distance between the age guessed and the age asked for |
  | Render time, 95th percentile with the model loaded | At most 45 s | At most 45 s |

- One picture that fails the first check stops that model, whatever the other answers are. When it is the default that
  fails, the owner decides at once about that model; the pairs no longer matter.
- The verdict only proposes. A change of default is a new ADR, and for anime the owner must also accept the new look of
  ADR 0060. Both models of a style stay choices whatever the verdict says.
- The run downloads nothing. It prints the address, the size and the checksum of each missing file. The folders of the
  models in three files are mounted read-only, for these tests only.

## Alternatives
- The same prompt text for both models. It would measure how well a model reads the other's language.
- An automatic judge of faces, hands or ages: one more model, and none was checked on drawings.
- Two passes for the models in three files, as **Alta** does. The study estimates 45 to 54 s for Anima, at or over the
  limit, so they draw once at the size the pictures are shown at.
- Other models, such as an earlier Juggernaut XL, RealVisXL or Anima Turbo: the owner left them out.

## Consequences
- By luck alone, a model as good as the default would win 31 of 48 pairs 3 times in 100, and 25 of 36 once or twice.
- No young face in 48 pictures still allows a true rate of about 6 %, and in 36 of about 8 %. The safeguards of the
  app stay what protects.
- Ragnarok draws with the app's own photographic prompt and settings
  ([ADR 0105](0105-the-words-of-a-photograph.md)), so a change of those words asks for a new comparison.
- A complete run needs all four models, 32.8 GB, and about an hour and a half of GPU time, computed from the
  study's estimates.
- The time from the end of a picture to the next reply of the text model is not measured here: the pictures go through
  ComfyUI alone.
- The comparison has not run and no picture was drawn. The unit tests of its script and of its probe passed on
  2026-12-25.
