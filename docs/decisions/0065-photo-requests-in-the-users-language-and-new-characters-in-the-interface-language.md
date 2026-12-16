# ADR 0065: Photo requests read in the user's language, and new characters in the interface language

Status: accepted (2026-12-16). Amends: the request detector of P05.7 ([Image generation](../image-generation.md#manual-mode),
[ADR 0054](0054-photos-asked-for-in-words.md)) and the language of a new character
([Character system](../character-system.md)). Owner report and request of 2026-12-16.

## Context
- The owner asked a character for a photo in debug mode. The character agreed in words, and no image job started.
- The request detector reads a message with the word lists of the chat's language, which is the character's
  `primary_language` unless the chat sets one. Only Italian has lists.
- The owner's four characters were imported with `primary_language: en`, while the owner writes in Italian. The
  detector looked for English lists, found none, and never matched: every photo request got a text reply.
- The language of a new character started as `it` in the Creator and in the new chat dialog, whatever the interface
  language ([ADR 0059](0059-italian-and-english-interface.md)). The owner asked for the interface language instead.

## Decision
- The user writes the message, so the detector reads it in every language that has lists, the chat's language first
  (`detect_image_request_any`). An Italian request is found in a chat set to English, French or any other language.
  `detect_image_request` itself is unchanged, so a language without lists still never matches on its own.
- The Creator and the new chat dialog start a new character in the interface language of the device (`it` or `en`).
  The user can still pick any language of the list before saving.
- What does not change: a card imported through the conversion is still written in Italian with `primary_language: it`
  (the conversion's prompts are Italian, [ADR 0047](0047-character-card-import-and-export.md)), and an imported
  Lyrveil file keeps the language it states. Existing characters keep their language: the owner changes it in the
  character's edit screen.

## Alternatives
- Send the interface language with every message and read the request in that language only: more precise, but a
  new field in the message API, and a user may write in another language than the interface's.
- Follow the interface language for the chat language itself: it would change what the character speaks in
  existing chats without the user asking.
- English lists: useful for an English interface, but a new set of lists and tests. They can be added later as
  `prompts/en/image_request_*.txt`; the detector reads them with no code change.

## Consequences
- With only Italian lists, the change makes every chat read Italian requests. When a second language gets lists, a
  message matches if it is a request in either language, so its lists must not match ordinary words of the other.
- Tests: `test_image_request_detector.py` reads one Italian request in several chat languages and an English sentence
  in none; `test_image_modes.py` sends an Italian request in a chat whose character is set to English and gets an
  `image_request` job; `character-creator-screen.spec.ts` starts a new character in English when the interface is
  English.
