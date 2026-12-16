# ADR 0061: Real time on by default, with a switch to turn it off

Status: accepted (2026-12-16). Amends: the time context of P07.4 ([Scheduler](../scheduler.md#time-context),
[Prompting](../prompting.md#block-4-state-and-time)). Owner request of 2026-12-16.

## Context
- The owner wants characters to stay consistent by living in real time: what a character is doing when the user writes
  must fit the hour of the day, so at two in the morning she is not at the market. The game is in real time by default,
  and a switch turns it off.
- Since P07.4 block 4 already ends with `Adesso è domenica di sera, 1 novembre.` and the time since the last message,
  in `LYRVEIL_TZ`. Nothing asks the character to act on it, so a model reads the line as a fact and keeps doing what
  the chat last described.
- The five parts of the day were wide: `di sera` covered 18 to 23, dinner and bedtime alike, and `di mattina` 6 to 11,
  waking up and the middle of the morning alike.
- The image scene did not read the time, so a selfie asked for at midnight could come back in daylight, and the image
  job loaded the reply context without the time zone, so its caption had no time lines either.

## Decision
- A new application setting, `chat.real_time`, a boolean, on by default. It is global, read on every prompt, and
  written with `PATCH /settings` and the **Tempo reale** switch of **Impostazioni**, under **Generali**.
- On: block 4 keeps the date, the part of the day and the time since the last message, and adds one line that is never
  reduced: `Il tempo scorre come nella realtà: quello che stai facendo, dove sei e come ti senti seguono quest'ora e le
  tue abitudini.` The habits are the character's own, so a night-shift nurse or a night owl stays possible.
- The parts of the day become seven: `di notte` 0 to 5, `di prima mattina` 6 to 8, `di mattina` 9 to 11, `a
  mezzogiorno` 12 to 13, `di pomeriggio` 14 to 17, `di sera` 18 to 20, `in tarda serata` 21 to 23. There is still no
  clock time in the prompt, so the dynamic context changes at most seven times a day.
- Off: no time lines at all, neither the date, the part of the day nor the time since the last message. The story keeps
  its own time, as the chat tells it. Proactive messages still follow their own windows and quiet hours, which are
  real time by nature, but their prompt has no time lines either.
- Photos: the image job loads the reply context in `LYRVEIL_TZ` like a reply, so its caption reads the same time lines.
  The scene prompt becomes `image_scene.v3`: with real time on it carries the `Adesso è …` line, and its rule 7 asks
  for the `time_of_day` of that moment when the request and the messages do not say when the scene is.

## Alternatives
- A switch per conversation: a fantasy adventure could run on story time while a daily-life companion runs on real
  time. It needs a migration, a field in the chat details and a rule for the default, and the owner asked for one
  game-wide option. It stays a candidate if a mixed use appears.
- The clock time in the prompt (`sono le 23:40`): the most precise, but the dynamic context would change at every
  message and KoboldCpp would reprocess everything after block 4 each time.
- A daily routine on the card (what the character does at each hour): more control, but a new card field for every
  character, in the Creator, the import and the export. The model already infers a plausible routine from the card.

## Consequences
- Every existing installation gets real time at once, since a missing row means on. Turning it off takes effect from
  the next reply.
- The time line of block 4 is about 30 tokens longer while real time is on.
- Tests: `test_time_context.py` covers the seven parts of the day and the new line, the reply context leaves out the
  time lines when the setting is off, `/settings` reads and writes the key, and the scene prompt carries the moment.
- Not measured against a model yet: whether Rocinante X and the owner's custom profile follow the line. The check is a
  chat at night and one in the morning with the same character, which must describe different activities.
