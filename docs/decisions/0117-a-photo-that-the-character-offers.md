# ADR 0117: A photo that the character offers

Status: accepted (2026-12-26). Completes the contextual mode of [image generation](../image-generation.md#contextual-mode)
(R-IMG-03), whose storage and answers came with P05.5a. The owner asked for it on 2026-12-26.

## Context
- The design was accepted in P05: now and then a character may offer a picture, off by default, drawn only after a yes.
  The rules, the table and the two answers were written then. Nothing asked the model, and no screen showed an offer.
- Only a stored offer counted for the pause between two of them. A model that answered "no" would have been asked again
  after every reply.
- An offer is made of the words of the chat. Deleting or editing those words did not touch it.
- The card is not a message, so the character did not know of it. The natural answer, "yes, send it" in words, would have
  met a character that asks what.

## Decision
- **The question is a background job of its own**, `image_proposal`. It runs after a reply once the user has been idle for
  20 seconds, gives way to a new message, and is tried once. It reads the newest 8 messages, the state of the chat and the
  place and clothes of the last photo, and no memories: the offer is about what the two are speaking of.
- **The pause counts the questions, not the offers**: one an hour for each chat, 20 messages after the last one, whatever
  the model answered, and 20 messages after the last photo.
- **Nothing old is offered.** A question that finds the talk an hour old is not asked, and the offer is stored only if the
  messages that the model read are still the newest ones, with the same words. A message that is edited, deleted or
  written again closes the offer that followed it.
- **The character knows what it offered.** While the offer waits, the prompt has one more line: what the photo shows, and
  that it has not been sent. So a written yes is understood, and the character never says that the photo is on its way. A
  refusal is not told: nobody has to talk about it.
- **Words can answer too, when they ask for the photo.** "Sì, mandamela" and "mandami la foto" draw what was offered. The
  whole message must say that and nothing else, read by lists of words like every request
  ([ADR 0054](0054-photos-asked-for-in-words.md)). Words that do not name the photo, such as "mandamela" or "fammi
  vedere", mean the offer only while at most two messages of the character came after the one it followed: later they speak of
  something newer.
  "Mandami una foto del gatto" draws the cat and closes the offer. A bare "sì" draws nothing.
- **The photo follows the talk.** The caption and the scene of an accepted offer are written from the whole chat, up to
  what the character said last, although the user has not written anything after it.
- **The name stays out of the drawing.** The offer names the character, "un selfie di Luna sul divano", so that the card and
  the caption are clear. The prompt that writes the scene to draw reads "il personaggio" instead
  ([ADR 0105](0105-the-words-of-a-photograph.md)): there a name means somebody else, and Luna is also the moon.
- The chat document carries the waiting offer, so a reload and a second device show the same card, and
  `image.proposal_closed` takes it away from the other devices.
- The switch is **Foto proposte dal personaggio** in **Impostazioni**, off by default, for all the chats with one character.
- Without an image runtime the question is not asked.

## Alternatives
- Ask in the same generation as the reply. A tag or a second field in the text would touch every reply, and the reply is
  the slowest thing the user waits for.
- Treat a bare "sì" as the answer to the card. The same word answers the question the character has just asked, and the
  mistake costs a drawing and two model loads.
- Make the offer a message of the character. It would enter the history, the memories and the summaries, also when it was
  refused, and it would need a second kind of message with buttons.
- Hide the offer as soon as the user writes something else. Then "aspetta, sì" would find nothing to press. It leaves after
  24 hours, or with **No**.
- A switch for each chat. One more setting on a screen that has many; it can come if the owner wants it.

## Consequences
- How often a 12B model offers something that fits the talk has not been measured:
  [Checks still to run](../pending-checks.md#images).
- One more short generation of the text model at most every 20 messages, only while nobody is writing, and only when the
  switch is on.
- An offer accepted with a full queue stays, and can be pressed again.
- With **Foto su richiesta** off, no words draw a photo, so only **Sì** does.
- The number of messages stays a constant of the code: `images.proposal_min_messages` is documented and has no screen.
- Tests: T-IMG-28 to T-IMG-30 ([Testing](../testing.md#images)); T-IMG-13 holds the rules of P05.5a.
