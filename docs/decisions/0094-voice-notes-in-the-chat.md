# ADR 0094: Voice notes in the chat

Status: accepted (2026-12-24). Supersedes: none. Amends: [ADR 0010](0010-job-queue-and-scheduling-policy.md),
[ADR 0091](0091-stopping-a-reply-or-a-drawing-from-the-chat.md) and
[ADR 0100](0100-several-messages-in-a-row-get-one-reply.md).

## Context
- [ADR 0092](0092-voice-messages-with-two-local-speech-models.md) gives Lyrveil a speech service on the CPU. The chat needs
  a place for the sound, and a way from a sound to a reply.
- A transcription takes seconds, or minutes for a long note on a busy computer. Meanwhile the user can write, record
  again, draw, delete or restart.
- The job queue has one worker (ADR 0010). A drawing in progress would hold a transcription that needs no GPU.
- Since ADR 0100 one reply answers every message that arrived before it showed a word.

## Decision
- **A note is a text message.** Its text is the transcript, so the memory, the search, the summaries and the prompts read
  it as they read any message. The sound is a row of `voice_clips` and a file in `media/voice/`. It is WAV, 16-bit mono at
  16 kHz, from 1 to 180 seconds; the server reads the header itself and refuses everything else.
- **The reply is there from the start.** An upload saves the sound, then in one transaction the note (`queued`, without
  text), its reply and the two jobs. The note enters the chat exactly as a written message does: it joins the reply that
  has shown nothing, or gets one of its own. So its place in the chat is the moment of the sending, not the moment of
  the transcript.
- **A reply waits for the notes of its chat.** A `chat_reply` job is not eligible while a transcription of the same chat
  is queued or runs. A run that finds one when it reads its prompt gives the job back at no cost. The rule reads the
  jobs, never the messages, so nothing can wait for a transcription that nobody will do.
- **A second worker.** The scheduler class runs twice. The second one has only the speech jobs, asks for no lease and no
  mode, and never stops background work. The place in the queue counts the jobs of the same worker. A reply that waits for
  a note counts as activity of the user, so no memory work starts in that time.
- **Marks in the prompt.** The current message has a line that says it was dictated and may hold a wrong word. An older
  note starts with `(vocale) `, and so does a dictated message among written ones. A transcript that the user corrected or
  typed has none. The marks are made with the prompt and never stored, and none that a reply copies is ever shown.
- **A photo asked by voice** is recognized on the transcript with the same detector, setting and safeguards. The photo
  comes after what is already in the chat, and takes the place of a reply that waits for that note alone. No photo is made
  when the user stopped the reply meanwhile. A request the safeguards refuse makes the note fail, and its text is not
  stored.

What happens when things cross:

| Case | Result |
| --- | --- |
| A note arrives while a reply waits, or runs without text | It joins that reply, which waits for the transcript and answers everything |
| A message is written while a note is transcribed | It joins the reply of the note, after it. One reply answers both, in the order of the chat |
| Two notes follow each other | One reply, when both transcripts are there |
| A transcription fails | The note stays, `failed`, with its sound. The reply answers the other messages of the burst. When there are none it is removed |
| The user deletes a note that is transcribed | The message, the job and the sound go. The reply as in the line above |
| The user stops the transcription | As a failure, with the code `JOB_CANCELLED` |
| The user stops the reply | The reply goes. The note still gets its transcript |

- **A failed note** can be transcribed again or typed (`POST /messages/{id}/transcript`). It is then sent now: it takes a new
  number at the end of the chat and the time of now, because replies, memories and summaries have already passed its old
  place. A typed text counts as an edit, since the computer did not hear it. `PATCH` refuses the note, since an edit never
  asks for a reply. A note with a transcript is corrected with `PATCH`, and keeps its sound.
- **A failure is stored, never guessed.** `TRANSCRIPT_EMPTY`, `AUDIO_UNREADABLE`, the codes of the speech runtime, those of
  the queue, `CONTENT_POLICY_BLOCKED` and `REAL_PERSON_REFUSED` ([ADR 0105](0105-the-words-of-a-photograph.md)) are on
  the clip. A service that is not there or an engine that fails gets one more try after 3 seconds. A missing model, a
  timeout and a silent recording do not. A transcript without a letter or a digit, such as the `...` that a model writes
  for a noise, counts as silence.
- **Files.** A sound is saved before its row and removed after its row is gone. A deleted message loses its sound at once,
  since the sound of a voice is more private than a text. A purge takes all the sounds of the chat. A start removes the
  files that no clip names, which a stop during an upload, or a backup made in that moment, leaves.

## Alternatives
- The reply made only when the transcript is there, as first planned. Rejected: a message written meanwhile would get its
  own reply, which does not know the note, and the two would answer out of order.
- The transcription inside the upload. Rejected: a restart loses it, and nothing can repeat it.
- The one worker for the speech too. Rejected: a drawing in progress would hold a transcription for minutes.
- A message kind `voice`. Rejected: every reader of `kind` and the full-text triggers would change, for no gain.
- A retry that keeps the old place. Rejected: the memory has passed it, so the character would answer and never remember.

## Consequences
- A sound costs 1.9 MB a minute, also in each daily backup.
- Speech and the text model share the CPU. How much one slows the other is not measured.
- While a note is transcribed, a drawing that was already in the queue can take the GPU. The reply then waits for it.
- A wrong transcript can become a memory, until the user corrects it.
- Migration `0031` also holds the tables for the voices of the characters (P24.6).
- Tests: T-VOC-04 to T-VOC-07, which passed on 2026-12-25.
