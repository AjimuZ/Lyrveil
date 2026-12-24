# ADR 0103: Nothing switches off an image safeguard

Status: accepted (2026-12-24). Amends: the image safeguards of
[ADR 0018](0018-adult-only-characters-and-content-safeguards.md) and the image lists of
[ADR 0062](0062-content-policy-in-two-mirrored-files.md). Both stay, and nothing they refuse is let through.

## Context
- Every image prompt says `adult` and holds the safety negative. Reading the code for the realistic characters
  ([study](../verification/2026-12-24-image-models.md)) found five ways around them:
  - An image request could ask for CFG 1. The pinned ComfyUI
    [skips the negative prompt](https://github.com/Comfy-Org/ComfyUI/blob/426f5eea52a7ece1dd599fff4cb6cd1f352ddd24/comfy/samplers.py#L609-L613)
    at that value, so the safety negative did nothing.
  - The card's persistent negative was compared with the house style only. It could negate `adult`, or the clothes.
  - Only the scene was checked for explicit words, and only for `nsfw`, `explicit` and `nude`. A card could hold
    `topless` as an outfit.
  - The text of an image request was not checked, although the security page said so.
  - **Rigenera** drew a stored prompt as it was, however old.
- A photographic model makes each of them matter more.

## Decision
- **CFG.** `MIN_CFG` is 2, for the API, the settings and the workflow. ComfyUI multiplies the difference between the
  two prompts by the CFG, so the negative pushes with a weight of CFG minus 1: none at 1, whole at 2. A stored request
  or image with a lower value is drawn at 2.
- **What no picture draws.** Nudity, and underwear with no clothes named over it. Swimwear and sportswear stay. The
  rule is the same for everybody, so `shirtless` is refused too: a man at the sea wears `swim trunks`.
- **Who says it.** A scene with such a tag is refused, as one with `nude` already was. A card is refused at its next save, copy, import or
  draft, with the name of the field. A card that already holds the tag keeps working: its pictures leave the tag out,
  and its chats, versions, restore and export do not change.
- **Negatives.** Neither the card nor the scene can negate a tag of the positive, a word such as `adult`, `mature`,
  `clothes` or `dressed`, or the clothes that the picture wears. When the picture names no clothes, none can be negated.
- **Requests.** The content guard reads the text of an image request where it enters: a message of the chat, the
  explicit request, an avatar or another picture of the character. A refusal saves nothing. The rule on ages now reads
  the second person too ("hai 16 anni").
- **Stored prompts.** **Rigenera** refuses a prompt with a tag that no picture draws. It takes out the negatives of the
  rule above and puts back what the safety negative lacks.
- The lists are in `policy/forbidden.py` and `policy/allowed.py`. `images/safeguards.py` applies them to every preset
  and reads no setting.

## Alternatives
- Leaving a refused tag out of the scene instead of refusing the picture. The user would get another picture than the
  one asked for, without a reason.
- Correcting the stored cards with a migration. It would rewrite the user's words, and the old versions would still
  hold them.
- Refusing underwear always. Simpler, but the owner's rule is about underwear worn alone.
- Refusing explicit words in the text of the request. The scene filter already refuses what the text model makes of
  them, and a list over free Italian text refuses harmless sentences, such as "a piedi nudi".

## Consequences
- The prompt of a card without such words does not change by one byte.
- The lists read words, not meaning. `nude lipstick` is refused, and a word that nobody listed passes. The image model
  can still draw what no prompt asked for: the negative makes it rarer, not impossible.
- A picture with children in it, such as "una foto dei bambini al parco", is refused before the job starts.
- A request for a photo "da bambina" passes the guard, as a sentence about the past. The picture still shows the adult
  of the card, and a scene that names a child is refused.
- A model that is made for CFG 1 cannot be used as its author means.
- Tests: unit tests of the lists, the builder, the card and the stored prompt, and integration tests of the requests
  and of **Rigenera**. They were written and have not run.
