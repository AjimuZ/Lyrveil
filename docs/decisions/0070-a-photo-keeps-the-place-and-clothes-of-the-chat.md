# ADR 0070: A photo keeps the place and clothes of the chat

Status: accepted (2026-12-17). Amends: the image scene of [Image generation](../image-generation.md#input-to-the-model)
([ADR 0036](0036-structured-image-scenes-and-measured-levers.md)). Owner report of 2026-12-17: between photos the
clothes and the place change and do not match the text ("prima sono in camera, poi sono in giro con amici").

## Context
- The scene of a photo (`image_scene`) was written from the card, the setting, the last 6 messages and the request.
  It did not read the caption, although the caption is written first and is the text that goes with the photo, and it
  did not know the chat's previous photo: its scene was stored in `generated_images.scene_json` and never read again.
  Each photo was drawn as if it were the first.
- So a place said more than 6 messages earlier was lost, a caption that said "not yet, I'm still at work" went with a
  photo of what the request asked, and clothes the character named ("la tuta grigia", in the app "an oversized beige
  sweater") could stay the usual outfit, the named piece at most in `objects`.
- Measured on 2026-12-17 with Melody 26B-A4B on the demo data volume: the same scene inputs through the old and the
  new prompt, five generations each at the job's temperature and with its grammar and validation, judged by what the
  scene's tags say
  ([verification](../verification/2026-12-17-p19-4-scene-coherence.md)):

  | Set | Prompt | Scenes coherent with the chat |
  | --- | --- | --- |
  | Design (6 cases, Yuki) | `image_scene.v3` | 10 of 30 |
  | Design | first `v4` | 25 of 30 |
  | Design | `v4` with rule 11 stronger | 30 of 30 |
  | Held out (6 cases, Kaede), run once | `image_scene.v3` | 10 of 30 |
  | Held out, run once | `v4` with rule 11 stronger | 25 of 30 |
  | Held out and 2 look-alikes | `v4` as decided | 40 of 40 |

  Before, a place said ten messages earlier, the clothes of the previous photo and a caption that refused the request
  were lost in every run of both sets. Clothes named in the chat were kept in one case of each set and lost in the
  other (a red hoodie and a blue dress kept, a grey tracksuit and striped pajamas lost). The first `v4` still turned
  clothes kept from the previous photo back into the usual outfit, so rule 11 now says to copy them; the held-out run
  then showed a request that named a place ("dal parco") winning over a caption that refused it, so rule 1 now says
  that the caption wins. The two look-alikes, a place in the request that the caption accepts or does not mention,
  passed with both prompts. Once the held-out set led to a fix it no longer estimates text the rule has not seen.

## Decision
- The scene prompt (`image_scene.v4`) gets two more data lines, after the recent messages and before the request:
  - `Messaggio che accompagna l'immagine`: the caption, cut at 300 characters, when there is one.
  - `Ultima foto di questa chat, mandata …`: the previous photo's `outfit`, `scene_clothing`, `location` and
    `time_of_day` from its stored scene, with how long ago it was sent in words ("adesso", "20 minuti fa", "3 ore fa").
    The previous photo is the newest live image that a live message of the same chat, before this one, shows; it is
    left out past 6 hours (`PREVIOUS_PHOTO_MAX_MINUTES`), when the character has likely moved on.
- Three rules change or are added:
  - Rule 1: the place, the clothes, what the character is doing and who is with them are those the messages and the
    caption say. When the caption refuses or contradicts the request (another place, other clothes), the caption
    wins: it is the character's answer to the request.
  - Rule 4: clothes the chat names that are neither the usual outfit nor a named one go in `scene` and
    `scene_clothing`, never in `objects`.
  - Rule 11: with `Ultima foto`, the new photo is taken after it: it copies its `outfit` and `scene_clothing` as they
    are, `scene` included, and keeps its place, unless the request, the messages or the caption say that the
    character changed or moved.
- The fallback scene, used when the output and its repair are refused, keeps the recent previous photo's `location`
  and `time_of_day`, and its outfit (with `scene_clothing`) when the form picked none and the grammar allows it.
- No schema, migration or setting: the scene is still `ImageScene`, and the previous scene is read from the column
  that already holds it. The prompt grows by the caption and one short JSON line.

## Alternatives
- A per-chat "current look" state (place and clothes) written after each reply. It would follow changes said in text
  between photos without a photo, but it needs a structured call after each reply or a field in the extraction, and
  the extraction leaves the chat's state empty today.
  The previous photo plus the recent messages and the caption cover the reported case with no extra call. Left for
  the relationship work of point 7, which needs that state anyway.
- The same seed for photos of the same chat. It keeps the drawing closer, but it does not change what the prompt asks:
  a wrong place stays wrong. Not taken; the seed stays random, and a user who wants the same seed has the form.
- Copying the previous scene's place and clothes in code unless the request names new ones. Code cannot tell that "ora
  sono al bar" in the messages or the caption means a new place; the model reads it. Code only keeps them in the
  fallback.

## Consequences
- A photo now shows what its caption says and stays where the chat is; a change said in the chat or the caption moves
  it. The user's request still decides what is photographed, unless the caption refuses it.
- When the caption fails, the scene has only the messages and the previous photo, as before plus the latter.
- An outfit picked in the form still wins over the previous photo's.
- Framing and subject of the photo (a detail such as the hands, another person) are point 5 of P19 and not part of
  this decision.
