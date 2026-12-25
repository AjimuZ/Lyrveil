# ADR 0095: One voice for each character, and replies by voice

Status: accepted (2026-12-25), amended by [ADR 0114](0114-a-voice-message-asked-for-in-words.md). Supersedes: none.
Owner requests of 2026-12-24: the characters answer by voice too, always with local models, and each has one coherent
voice that suits it.

## Context
- The speech service has ten fixed voices, five female and five male
  ([ADR 0092](0092-voice-messages-with-two-local-speech-models.md)). A voice that changes from one message to the
  next is worse than none: the character stops being one person.
- A sound takes seconds on the processor, and the model reads what it is given: `cmq`, `€ 12,50` or a smiling face
  come out wrong or not at all.
- A reply is written for the screen, piece by piece. A voice message is not: nobody reads along while it is recorded.

## Decision

### The voice of a character
- **Rules propose, once.** `voice/matching.py` puts the ten voices in order for a card: the gender of the card, then
  the voices that fewest other characters use, then energy, warmth, tone and age, read from the traits and the way of
  writing. The same card gives the same order, and the id of the character decides between equals. No model takes
  part.
- **The first spoken message writes the choice** in `character_voices`, with pace, steps and seed. From then on only
  the user changes it. An edited card, a restored version, another gender, a new model file, a restart, a restore and
  other characters do not. A message already spoken keeps its sound after a change.
- **No sharing while a free voice fits.** Archived characters count. From the sixth of one gender on, the voice with
  the fewest users comes first, so ten women are two on each voice.
- **Gender `non_indicato`** accepts all ten voices. The rules start from those of the person that its pictures show,
  also when they are all in use. The user can choose any voice for any character. The style of the pictures plays no
  part, so a photographic character is as any other.
- A copy of a character starts without a voice, and an exported file does not name one.
- A preview says one fixed sentence, stores nothing and waits its turn, at most 60 s.

### When a reply is spoken
- **Three habits** (`voice.replies`), and each chat can have its own: `never`; `mirror`, by voice to a voice note; and
  `sometimes`, as `mirror` and about one other reply in four, chosen by a hash of the id of the message.
- **In a burst** ([ADR 0100](0100-several-messages-in-a-row-get-one-reply.md)) `mirror` looks at the newest message
  of the user that the reply answers. When a later one joins before anything is shown, the choice is made again.
  Nothing is shown while a voice message is recorded, so a message can join it until its end, and the character begins
  again.
- **The choice is made when the run of the reply starts**, and is marked in the version, so the chat list says that
  the character is recording also when it is loaded again. A retry makes it again: the habit gives the same answer,
  but the service may be gone. So does Rigenera. A direction
  ([ADR 0101](0101-a-new-version-of-a-reply-can-have-a-direction.md)) works on a spoken reply too, which is never
  longer than the band `medi`.
- **Never** for the caption of a photo, for a spontaneous message, and in a chat that is neither Italian nor English.
- **On request** any written message of the character can be spoken, a spontaneous one too, but not a photo.

### What the model is told and what is said
- Only the anchor changes ([ADR 0031](0031-stable-prefix-dynamic-context-and-anchor.md)): the phone line says that
  the character is recording a voice message from the phone, and that the two are not in the same place, so
  [ADR 0074](0074-the-phone-rule-outlasts-the-chat.md) holds. One line replaces those on gestures and emoji: only the
  words said aloud. Blocks 1 to 3 stay the same, and so does every byte of the prompt of a written reply.
- **The message keeps the text as written.** `voice/spoken_text.py` makes another one to be said: gestures, emoji,
  links and marks go; short forms, numbers, prices, times, dates and percentages become Italian words. It is stored
  with the sound. In an English message the digits stay for the model to read. Nothing left to say, another alphabet,
  or more than 900 characters, and the message stays written.

### The text always arrives
- While a spoken reply is written the chat says that the character is recording, and no word is shown. Then the whole
  text is stored and sent as a complete message, whose sound is `queued`, and the sound follows as a job of its own.
- **The sound can only be added.** If the service is away, lacks the model or does not answer in 3 s when the reply
  starts, the reply is written as always, in pieces. If it fails later, the sound is `failed`, says why and can be
  asked for again.
- **Nothing to say.** A voice message that comes out empty, because the model wrote only emoji or gestures, is written
  once more as a text. One that cannot be said for another reason, or finds the queue full, is a written message.
- **A restart** while a voice message is recorded begins it again, because nobody saw any of it. Between the text and
  the sound, the job of the sound goes on. Only a sound without a job left ends `failed`. A crash in the instant after
  the text is stored and before its sound is queued leaves a written message, whose sound can be asked for.
- **The order of the speech lane** ([ADR 0094](0094-voice-notes-in-the-chat.md)): a transcription goes before a
  synthesis, because a reply waits for it. A sound in the making is not cut: it takes seconds.
- **Ferma** ([ADR 0091](0091-stopping-a-reply-or-a-drawing-from-the-chat.md)) before the text is whole leaves no
  text, because nobody saw any. Afterwards it stops only the sound, and the text stays.
- **Each version has its own sound.** An edited text is a new version, silent until its sound is asked for. The
  version before keeps its own. Deleting the message removes every file.
- The downloaded chat shows a spoken message as a voice message with its length and its text.
- The bubble says that the voice is generated.

## Alternatives
- A voice chosen by the text model, or described in the card. Rejected: another answer at every edit, and a voice that
  the service does not have.
- The voice in the card. Rejected: restoring an old version would change the voice, and the export would carry it.
- Speech while the text is written, one sentence at a time. Not taken: the parts would not sound as one breath, and a
  reply that the checks refuse would have been heard.
- A reply shown in pieces that becomes a voice message at the end. Rejected: the user has read it before it can be
  heard.
- The package `num2words`. Rejected: a new dependency under the LGPL. The Italian rules needed are few.
- A reply that fails when it cannot be spoken. Rejected: the text is worth more than the sound.

## Consequences
- The first words of a spoken reply come as late as its last ones. The chat has only the line that says it is
  recorded.
- Two characters of one gender with the same card have different voices, and the second gets the one that suits it
  less.
- A minute of speech takes about 5.3 MB, also in the backups.
- Who loses the model files keeps the voices: they are names. A new model with other voices would need a decision.
- Not measured: whether the ten voices sound as `voice/catalog.py` says, how the numbers sound, how closely the text
  model keeps to the spoken line, and the seconds of a sound beside the text model. They are in [the checks that
  wait](../pending-checks.md#voice).
- Tests: T-VOC-08 to T-VOC-11 ([Testing](../testing.md#voice-messages)). Passed on 2026-12-25.
