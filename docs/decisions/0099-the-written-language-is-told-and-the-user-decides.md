# ADR 0099: The written language is told, and the user decides

Status: accepted (2026-12-24). Amends: the languages of the request detector in
[ADR 0065](0065-photo-requests-in-the-users-language-and-new-characters-in-the-interface-language.md) and the view rule
of [ADR 0069](0069-asking-to-see-is-asking-for-a-photo.md), which had Italian lists only.

## Context
- The owner's four characters were imported with `primary_language: en`, and the owner writes in Italian (ADR 0065).
- The language of the chat decides more than the reply: the extraction and the summaries read and write it, and the
  reply checks use its lists. In such a chat V8 calls every Italian reply wrong and V14 never runs.
- Nothing on the screen says so. The user can only see that the character forgets.
- A photo asked for in English got a text reply, because the detector had no English lists.

## Decision
- A pure function tells the language of the user's 12 newest messages with the stop-word lists that V8 uses
  (`consistency/written_language.py`). Only words that one list alone holds count. Each message counts once, for the
  language it shows. The answer needs 3 such messages with 6 such words in all, and 3 times as many messages as any other
  language. Otherwise it is null: a short text, a mix or a language without a list says nothing.
- The open conversation carries it as `written_language`. The list always gives null, so it stays as fast as before.
- When it differs from the language of the chat, the chat shows one line with two buttons: one sets the language with the
  `PATCH` that already exists, the other hides the line for that chat and that language on this browser.
- Nothing changes alone, and the character's own language is never touched.
- The photo detector has English lists, for requests and for asking to see. A request phrase may now hold the image noun
  itself, so "take a photo" is a request and "take a look at the photo" is not.

## Alternatives
- Changing the language alone. Rejected: a user may practise a language on purpose, and the replies would change
  language without a word.
- Reading each message with the lists of its own language, whatever the chat says. Rejected: memories of one character
  would be written and searched in two languages.
- A language model or a library for the detection. Rejected: a new dependency for a question that the lists answer.
- One reading for all the messages together. Rejected: one long quotation, such as a song, would decide.

## Consequences
- What was already written stays as it is: memories and summaries in the old language are neither translated nor
  written again.
- A language close to a listed one can be read as it, in a long chat of short messages. The user then dismisses the line.
- On a second set of English phrases, written after the lists, the first version found 13 of 30 requests and matched 3
  of 58 other sentences. After the fixes it showed it finds 22 and matches 2, so this second figure is no estimate. It was
  a throwaway copy of the rule, not the application.
- Not measured: how much the memory of a chat improves once its language is right.
- Tests: `test_written_language.py`, `test_conversations.py`, `test_image_request_detector_en.py`,
  `language-notice.spec.ts`. Passed on 2026-12-25.
