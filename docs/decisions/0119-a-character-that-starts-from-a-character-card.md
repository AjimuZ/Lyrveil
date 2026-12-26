# ADR 0119: A character that starts from a Character Card

Status: accepted (2026-12-26). Amends: [ADR 0073](0073-the-character-picture-replaces-character-cards.md) in one point:
a card made for another application can start a character. The rest of it stays. The owner asked for it on 2026-12-26.

## Context
- [ADR 0047](0047-character-card-import-and-export.md) had an import of Character Cards, and ADR 0073 removed it because
  the owner said that it did not work. Its code shows why it could not:
  - its first button copied the card into the fields: English or list-like text in the biography, no look, no age;
  - its instructions told the model not to invent anything, so most fields came back empty;
  - its example was in Italian while cards are in English, and long cards were refused or cut in the middle of the JSON;
  - one note to the reader such as "minors DNI", anywhere in the file, refused the whole card;
  - greetings and scenarios were copied, although they are scenes in person.
- Since then **Nuovo personaggio** writes a whole card from a few words and draws its portrait (P28). A Character Card is
  a longer description.

## Decision
- **The card is a starting point, not an import.** Its text takes the place of the description: the text model writes a
  new Lyrveil card from it, in the language of the interface, with every field filled. The user corrects it, sees the
  portrait and saves. The file is not stored, there is no export, no table and no job kind.
- **Reading writes nothing.** `POST /characters/ai-card` answers the text of the card, what was shortened or left out,
  and the picture. The user sees and can edit exactly what the model will read.
- **Which files:** Character Card V1, V2 and V3 as JSON or inside a PNG. A wrong or unknown field is read as empty. Sizes
  and depth have limits, no address is ever opened, and a `.charx` file is refused with the advice to save it as PNG.
- **A card is data.** Its system prompt, its instructions after the history and the notes of its author are neither
  sent nor shown. The marks of the prompt formats are removed from its text.
- **No card is refused for being long.** Each part has a limit, and the handler shortens the end until the prompt and
  its answer fit the context. The one exception is a file with more than 500,000 characters of text, far above any real
  card: judging them takes many seconds, and a text that was not judged is never shown.
- **A card of a minor is refused**, whatever its language:
  - the content guard reads the text **before** it is cleaned and after, the parts that are not used included. Only
    fixed notices to the reader, such as "minors DNI", are set aside, and the plurals of children that are others
    ("since they were kids") are a warning in the texts that are used;
  - a check for cards alone reads what the guard cannot: the age of a character called by its name, how old it looks,
    and ages and words for a minor in eight other languages;
  - the model also answers the age that the card states, and code refuses the draft when it is under 18.
  - The lists of the guard do not change. The words for cards are lists of their own in the content policy ([ADR
    0062](0062-content-policy-in-two-mirrored-files.md)), so that a sentence typed by the user is judged as before.
- **Real people and known characters.** A card with the name of a famous person is refused, when it is read, when its
  text comes back and when the draft is ready. For the character of an existing work the model writes another one, with
  another name, as for every description ([ADR 0018](0018-adult-only-characters-and-content-safeguards.md)).
- **Scenario and first message** become a scenario of the app, written again for two people who write from their phones,
  in the same answer as the card. The user chooses whether to save it. One that cannot be used never costs the character.
- **The picture of the card and its lore** are added only when the user ticks them. Neither is offered when the model
  had to give the character another name, because they would describe somebody else. The lore goes into the character's
  own book after the save, entry by entry. An entry is read when one of its keywords is said, never in every reply: a
  card is written for contexts of another size.
- **Importa un personaggio**, given such a card, opens the Creator with it.

## Alternatives
- Bring back the import of ADR 0047. See its faults above.
- Copy the fields without the model, to be quick. That was the button that did not work.
- Follow the instructions of the card. They come from a stranger, and are written to change what the model does.
- Read `.charx` too. It is a zip with its own limits to guard, and the applications that write it also save PNG.

## Consequences
- One draft takes a little longer than one from a description, because the model reads more.
- How well a 12B model reads long cards has not been measured
  ([Checks still to run](../pending-checks.md#characters-and-worlds)).
- A card that never says that its character is a minor of an existing work cannot be recognized. The new character is an
  adult with another name.
- Tests: T-CHR-26 to T-CHR-30 ([Testing](../testing.md#character-creator)).
