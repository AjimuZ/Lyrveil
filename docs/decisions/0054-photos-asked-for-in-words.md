# ADR 0054: Photos are asked for in words, and the chat holds only ordinary messages

Status: accepted (2026-12-10). Supersedes, in part: the image form of P05.5b
([Frontend](../frontend.md#2-conversation)). Owner request of 2026-12-10.

## Context
- P05.5b added the image form to the composer: a description of the scene, format, outfit, quality, seed, steps and
  CFG. The description became the user's message, so the chat showed text like "Nerea nella sua bottega che disegna
  una mappa al tavolo, luce dalla finestra", which reads like a prompt, not like a message to a person.
- The owner wants the chat to hold only what they would write to a person, such as "Nerea, per favore mandami un tuo
  selfie", and the character to answer with a photo that fits where she is.
- The backend already does this for an ordinary message: with `intent: auto`, the request detector of
  `lyrveil.images.request_detector` reads it, and the scene is built from the message and the recent chat. Checked on
  2026-12-10 with Rocinante X 12B and NoobAI-XL 1.1: the selfie request became an image whose caption, "Scusa, mi sono
  distratta con questa mappa. Ecco, fatto.", followed the chat.
- The detector knew only imperative verbs, so "Mi mandi una foto?" or "Puoi mandarmi un selfie?" stayed text.
- The scene model wrote Italian words, `bottega` and `mappa`, among the English tags, and a selfie had no tag of its
  own.

## Decision
- The composer's image button is **Chiedi una foto**. It no longer opens a form: an empty composer gets
  **Mi mandi una foto?**, focused, to be completed and sent; text already typed stays. The image form, its component
  and its texts are removed.
- The Italian request verbs add the question forms `mi mandi`, `mi mandresti`, `mi invii`, `mi inviresti`, the
  infinitives `mandarmi` and `inviarmi`, and `scattati`.
- The pose vocabulary adds `selfie` (`selfie`, `autoscatto`). The scene prompt becomes `image_scene.v2`: it asks to
  translate Italian places and objects into English tags, and describes a selfie as pose `selfie`, framing `upper body`
  or `portrait`, looking at the viewer.
- `POST /conversations/{id}/images` stays in the API, with its options, for scripts and a later advanced tool.

## Alternatives
- Keep the form and hide its message: the image would arrive without a visible question, and the form would still ask
  for a prompt.
- Ask the reply model to decide on a photo by itself in every reply: more natural refusals, but a new structured step
  on every reply, and the detector already answers in microseconds.

## Consequences
- Format, outfit, quality, seed, steps and CFG can no longer be chosen in the chat. The scene picks the format and the
  outfit, and `images.quality` sets the quality.
- A photo request the detector does not read becomes a text reply. New phrasings go into
  `prompts/it/image_request_verbs.txt`, with a test phrase each.
- The e2e specs T-IMG-07 and T-ORC-13 ask in words; the spec of the form's limits is removed.
