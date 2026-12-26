# ADR 0114: A voice message asked for in words

Status: accepted (2026-12-25). Amends: the habits of
[ADR 0095](0095-one-voice-for-each-character-and-replies-by-voice.md). Owner request of 2026-12-25.

## Context
- With the default habit, `mirror`, a character answers by voice only to a voice note. Who writes "mandami un vocale"
  got a written reply, in which the character could even say that it was sending one.
- A photo asked for in words is already read by word lists, without a model
  ([ADR 0054](0054-photos-asked-for-in-words.md)).

## Decision
- **Word lists decide**, as for a photo: `voice/request_detector.py` reads `prompts/<code>/voice_request_*.txt`, in
  Italian and in English, whichever of the two the chat speaks
  ([ADR 0065](0065-photo-requests-in-the-users-language-and-new-characters-in-the-interface-language.md)). A request
  phrase must stand before the name of a voice message ("mi mandi un vocale?"), or ask by itself ("fammi sentire la tua
  voce"). The negations and the statements are those of the photo.
- **What asks for none:** a voice message that is there already ("dopo il vocale"), one that is not wanted ("un
  messaggio, non un vocale", "smettila di mandarmi audio"), and the user's own ("ti mando un vocale").
- **Any message that the reply answers can ask.** In a burst
  ([ADR 0100](0100-several-messages-in-a-row-get-one-reply.md)) "Mandami un vocale" and then "dai" are one request. The
  next reply follows the habit again. In a group a message that calls somebody by name asks that one alone
  ([ADR 0120](0120-larger-groups.md)).
- **`mirror` and `sometimes` obey, `never` does not.** The setting says that every reply is written, and a phrase in the
  chat does not go against it.
- **Everything else is as in ADR 0095**: no voice for a photo, a spontaneous message or a chat in another language, a
  written reply when the voice is not available, and no change to the prompt of a written reply. A message that asks
  for a photo too gets the photo.

## Alternatives
- The text model decides for each reply. Rejected: one more generation before every reply, and the same message could
  get another answer.
- A request that goes against `never`. Rejected: that habit is a promise to the user, for example in an office.
- The voice after a delay that the user names ("stasera mandami un vocale"). Not taken: the reply to that message is
  spoken now, as a photo is drawn now.

## Consequences
- A phrase that the lists do not know gets a written reply. It goes into the lists with a test phrase.
- "Manda un vocale a Luca" also gets a spoken reply: the lists do not know to whom.
- The two detectors share the reading of the lists, in `memory/request_words.py`.
- Tests: T-VOC-13 ([Testing](../testing.md#voice-messages)). Passed on 2026-12-25.
