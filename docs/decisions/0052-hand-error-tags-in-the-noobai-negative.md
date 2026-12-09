# ADR 0052: `extra digits, fewer digits` in the NoobAI negative

Status: accepted (2026-12-09).

## Context
- Since [ADR 0051](0051-noobai-default-image-profile.md), `noobai-xl-1.1` renders every new image. In the owner's
  words, the defect they saw most in the 2026-12-09 images was a hand with extra fingers
  ([evidence](../verification/2026-12-09-image-quality-tags.md#the-owners-blind-page)).
- The `noobai` negative comes from the NoobAI-XL card and names hands only as `bad hands, mutated hands`. The
  `illustrious` negative also holds `missing fingers, extra digits`.
- NoobAI-XL is trained on Danbooru and e621 tags. On Danbooru, `extra_digits` and `fewer_digits` are general tags for
  too many or too few fingers or toes, on 555 and 6,646 posts (tag API, read 2026-12-09), so the model has seen what
  they name. `bad_hands` is one too, on 3,428 posts; `mutated_hands` is not a Danbooru tag. Community negatives for
  Illustrious and NoobAI models often hold the pair. No controlled measurement of them was found.
- [R-MOD-06](../requirements.md) adds no detection model, so a hand detailer, which finds each hand and draws it
  again, is not available.

## Decision
- The `noobai` base negative holds `extra digits, fewer digits` right after `mutated hands`.
- The `illustrious` negative does not change.
- Fixed rule: if the owner still sees extra fingers as the most frequent defect, the next lever is a hand detailer.
  It needs a detection model, so it needs a new ADR that changes R-MOD-06, with the owner's approval.

## Check
The 18 NoobAI images of the 2026-12-09 comparison, with `solo`, ran again with only the two tags added: same prompts,
seeds and settings
([evidence](../verification/2026-12-09-image-quality-tags.md#hand-error-tags-in-the-noobai-negative)). Two agents
counted the fingers of every visible hand on blind pairs.

- Hands: the same counts with and without the tags. 23 hands correct, 1 with an extra finger and 1 unclear in each
  set. The extra finger is on the same seed in both, Nerea's cafe image on seed 4102.
- Better hands: 3 pairs with the tags, 3 without, 12 the same.
- Better overall: 3 pairs with the tags, 5 without, 10 the same. Two of the five came from things the negative does
  not touch: a second cup and legible text on a sign.

The check shows no gain on the hands and no clear harm on 18 images, where only one hand had extra fingers: too few
to tell. The tags stay because they cost a few tokens and name the defect the owner sees.

## Alternatives
- **Weights, such as `(extra digits:1.3)`.** A stronger push, but a weight that was not measured can also move the
  image away from the prompt.
- **A hand detailer.** It needs a hand detection model and nodes that ComfyUI does not ship. R-MOD-06 excludes the
  model.
- **A hand LoRA.** Another file for each profile, which R-MOD-06 and the catalog do not provide for.
- **A stronger refinement pass.** A second-pass `denoise` above 0.45 draws more of each hand again, but also more of
  the face and the outfit. The image grid measures 0.35 to 0.55 ([ADR 0026](0026-two-pass-image-rendering.md)) and
  has not run.
- **No change.**

## Consequences
- New NoobAI images change a little, as with any change to the prompt. An image that exists keeps its stored prompt,
  since regeneration reuses it.
- The negative is a few tokens longer. The positive prompt and its identity segment do not change.
- The negative can lower the share of hands with a wrong number of fingers, not remove it.
