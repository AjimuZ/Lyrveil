# ADR 0083: A reply knows the last photo of the character

Status: accepted (2026-12-24). Amends: block 4 of the prompt ([Prompting](../prompting.md#block-4-state-and-time)).
Follows [ADR 0070](0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md), which took the place and the clothes from
the text to the photo and from one photo to the next, and [ADR 0082](0082-the-character-knows-its-looks.md).

## Context
- A reply knows a photo only by its caption, an ordinary message of the history. What the photo shows, the place and
  the clothes, is stored in the image row and only the next photo reads it.
- Asked "cosa indossi?" or "dove sei?" right after a photo, the character can only invent. A photo whose caption failed
  leaves no trace at all in the prompt.
- No report and no measurement says how often this happens.

## Decision
- Block 4 gets two lines, before the time lines, derived at every prompt from the last photo of the chat that shows the
  character. Nothing is stored: no table, setting or model call.
  `Nella foto che hai mandato a Marta poco fa ti si vede così. Luogo: harbor, pier. Abiti: Giacca di tela con molte
  tasche.` and `Vale finché i messaggi o l'ora non dicono che sei altrove o che hai cambiato abiti. Se ne parli, usa
  parole tue.`
- **How long.** The place is told while the photo is less than 60 minutes old, the clothes for the 6 hours in which the
  next photo starts from this one. The lines stand nearer to the reply than the history, so a character that wrote "esco"
  could be called back into the room of the photo. Hence the short life of the place, and a second line that leaves the
  last word to the messages. The age is the clock's, also with real time off; the lines then name neither the hour nor
  how long ago. It counts from the message, not from the image: a photo drawn again hours later (**Rigenera**) stays as
  old as it was.
- **Which photo.** The one that the newest live message shows, among those that show the character. A detail (hands,
  feet, eyes), other people or a view are passed over, since they do not say where the character is. A new variant, a
  deleted photo or a deleted message count from the next prompt.
- **Only what was drawn.** A place or clothes tag is told only if the prompt of the photo holds it. The usual or a named
  outfit is told with the card's Italian text, if at least one of its tags was drawn, else the picture shows something
  else.
- Replies and proactive messages have the lines. An image caption does not: they could make it refuse a photo asked in
  another place, and the scene follows the caption (ADR 0070). The proactive decision and the scene prompt do not
  change either.

## Alternatives
- A "here and now" state of the chat, written after each reply. It would follow what the messages say, but it needs one
  more generation or a change to the extraction prompt, which nobody can measure on this PC. ADR 0070 left it out too.
- 6 hours for the place too, as for the next photo. Rejected: the scene prompt weighs the photo against the messages by
  rule, while a reply reads one line close to its end.
- An Italian word list for the places. It covers only common places, and the rest stays English.

## Consequences
- The help is small: it exists only in the hours after a photo of the character, mostly for a question about the place
  or the clothes that the caption does not answer. A change said only in the messages is not stored anywhere.
- Within the hour the line can still pull the character back to a place it said it left. If a real chat shows it, the
  place goes first.
- The place, and the clothes of a scene outfit, are English tags in an Italian prompt; the line asks for own words.
- The lines are dynamic context, never reduced, so the stable text and the cache do not change. Their tokens were not
  counted.
- Not measured: whether the two text models use the lines, follow the messages over them, or name the clothes too often.
- Tests: T-CON-14. They were written and have not run.
