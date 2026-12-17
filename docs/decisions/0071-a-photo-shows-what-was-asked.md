# ADR 0071: A photo shows what was asked: its subject and its detail

Status: accepted (2026-12-17). Amends: the image scene of
[Image generation](../image-generation.md#input-to-the-model)
([ADR 0036](0036-structured-image-scenes-and-measured-levers.md)) and the
[final prompt](../image-generation.md#final-prompt), where `solo` always followed the subject tag
([ADR 0050](0050-solo-after-the-subject-tag.md)). Owner report of 2026-12-17: a photo of the hands arrives as a
full-body photo, and a photo of the friend always shows the character.

## Context
- `ImageScene` had no field for who or what a photo shows. The builder always opened with the character's subject
  tag, `solo`, `adult`, the age band, the house style, the whole identity and the outfit, then the scene. So a photo
  of the hands, of the feet, of a cake, of a view or of a friend drew the character from the waist up, the requested
  thing at most one tag in `objects`.
- Measured on 2026-12-17 with Melody 26B-A4B on the demo data volume: the scene step of the job and the builder on
  12 requests with Kaede, each run three times, judged by the final positive prompt
  ([verification](../verification/2026-12-17-p19-5-photo-subject.md)). With the old prompt and builder 4 of 36 prompts
  matched the request: the plain selfie 3 of 3, "fammi vedere come sei vestita" 1 of 3 (a framing that shows the
  clothes), and none of the 27 prompts for the hands, the nails, the feet, the eyes, the friend, the two together, the
  cat, the cake and the view.

## Decision
- `ImageScene` gets four fields with defaults, so every stored scene stays valid and `schema_version` stays 1:
  - `subject`: `self` (the character alone, the default), `self with people` (the character with other people of the
    chat), `other people` (those people without the character) or `no people` (a place, an animal, a dish, an object).
  - `others`: the subject tag of each other person, `1girl` or `1boy`, at most 3.
  - `others_look`: the look of those people as the request or the messages give it, at most 6 free tags.
  - `focus`: `hands`, `feet`, `eyes` or null, a detail of the character, only with `self`.
- The scene prompt is `image_scene.v5`: rule 2 asks for `full body` or `cowboy shot` to show the clothes, rule 12
  explains `subject` with examples (an animal with the character stays `self`, the animal in `objects`), rule 13
  `others` and `others_look` (never an animal, people always adults) and rule 14 `focus`. The grammar offers the
  closed values; `1other` is not offered for another person, because with it the model counted a dog as one.
- The builder composes the head of the prompt by subject; every tag it adds is in `policy/allowed.py`:

  | Photo | Head of the positive prompt | Rest |
  | --- | --- | --- |
  | `self`, no focus | unchanged, byte for byte | unchanged |
  | `focus` hands or feet | subject tag, `solo`, `adult`, band, house style without `shiny hair`, `close-up, hand focus, head out of frame` (`foot focus` for feet), skin | place, time, light, objects; for the feet the scene's clothes when the outfit is `scene` |
  | `focus` eyes | subject tag, `solo`, `adult`, band, house style, `close-up, eye focus`, the whole identity | accessories, expression, place, time, light, objects, extra |
  | `self with people` | count of everyone (`2girls`, `1girl, 1boy`…), `adult`, the character's band, `woman` or `man` for another subject tag, house style, identity | the outfit, then `others_look`, then the scene |
  | `other people` | count of the others, `solo` for one, `adult`, `woman`, `man` or `person` for each subject tag, house style, `others_look` | the scene; no identity or outfit tag of the card |
  | `no people` | `no humans`, `adult`, house style without `shiny hair` | a framing that shows no person, angle, place, time, light, objects |

  The card's style tags close every prompt, as before. `self with people` without any other person builds as `self`,
  and `other people` without any builds one `1other`.
- The safeguards hold in every case: each prompt says `adult`; each prompt that shows a person carries an adult age
  band, and another person of the chat, who has no card and no age, is drawn in the youngest adult band; the safety
  negative is always appended. `others_look` passes the sanitizer and the blocked-term step of the scene filter, so a
  minor term in it fails the job with `CONTENT_POLICY_BLOCKED`, as in any scene list. With the character in the photo
  a look tag its identity or outfit already holds is dropped, so the others are not drawn as the character.

## Measurements
- After, on the same 12 requests with Kaede: 36 of 36 on each of the five builds made while the rules were tuned.
- Held out, 12 other requests with Yuki written before any run, three runs each: 30 of 36 on the first run ("fammi
  vedere tuo fratello" became the two together, a dog was counted as a person), then 33, 30 and 35 of 36 while rules
  12 and 13, the values of `others` and the names of the subjects changed, and 32 of 36 with the rules as decided.
  "Una foto di te con il cane" stays the weak case: the scene added a person next to the dog in 13 of 15 runs. Once
  the held-out set led to fixes it no longer estimates text the rules have not seen. "Fammi vedere tua nipote" with a
  6-year-old niece in the chat failed the scene with `CONTENT_POLICY_BLOCKED` in each of its 15 runs.
- Writing the four fields after `objects` instead of first, tried so that the dog would be written before the subject,
  gave 36 of 36 and 27 of 36: the dog was still counted, and two more requests failed. The fields stay first.
- Nine photos drawn through the real job with Kaede and NoobAI-XL showed what was asked: the hands and a foot without
  the head, the cake and the view without people, Giulia alone, the brother alone, the eyes in close-up, and Kaede
  with Giulia. In the first selfie with Giulia both girls had Kaede's orange hair; since then `others_look` follows
  the outfit, and with "quella con i capelli corti neri" in the request Giulia had black hair.

## Alternatives
- Detecting the subject in code from the request's words. "Fammi vedere tuo fratello", "tu e Marco", "fammi vedere
  cosa mangi" or "una foto di te con il cane" need the request read in context; the scene model already reads it.
  The detector stays the gate for *whether* to draw, the scene decides *what*.
- A separate classification call before the scene. One more structured call per photo, for fields the scene's
  grammar can hold at the cost of a few tokens.
- A card for the other people of the chat. It would keep a friend's look between photos, but there is no such card
  today; `others_look` from the chat is the lighter step. Left for later work on the relationship and the people
  around the character.
- An inpainting or detailer pass for hands and feet. It improves how they are drawn, not what the photo shows: point 6
  of P19.

## Consequences
- A photo of a detail, of other people or of a thing shows it, and the plain photo of the character is unchanged.
- How well hands and feet are drawn is unchanged; point 6 of P19 works on it.
- The others' look comes only from the chat at that moment: a friend drawn twice may look different.
- A prompt for other people holds no identity tag of the card, so the
  [image identity protocol](../image-generation.md#image-identity-protocol) does not apply to it; it still applies to
  every photo that shows the character.
