# Character system

Status: accepted (2026-11-01), revised 2026-11-06 for the voice fields and the structured visual identity. Implementation:
phase P03. Delivered in P03.1a: the card model (`lyrveil.domain.card`), its validation against the tag vocabulary
(`lyrveil.services.card_rules`), storage, and `POST /characters` and `GET /characters/{id}`. Delivered in P03.1b: saving
with `PUT /characters/{id}`, versions, field-level diff, restore, and the locks against drafts and proposals
([Versions and locks](#versions-and-locks)). Delivered in P03.2a: the Creator screens for creating and editing a card
(`/characters/new`, `/characters/:id/edit`; see [Frontend screen 3](frontend.md#3-character-creator)) and
`GET /characters/vocabulary`. Delivered in P03.2b: the profile ([Frontend screen 4](frontend.md#4-character-profile)),
duplicate, archive and purge ([Duplicate, archive, purge](#duplicate-archive-purge)). Delivered in P03.3: assisted
creation ([Assisted creation](#assisted-creation)). Delivered in P03.4a and P03.5, backend only: assets
([Avatars and images](#avatars-and-images)) and the [exchange format](#exchange-format). Delivered in P03.6a: the
content guard on every card that is stored and on every draft ([Security](security.md#character-data)). Delivered in
P05.3b: the translation and its merge, which keeps locked slots. Planned: the translation job on save. Reconciled on
2026-11-09: the Creator, the profile and the exchange routes are delivered; the Creator's import and export actions, the
characters list and the counter of examples are not drawn in the interface, as the notes in
[Frontend](frontend.md#3-character-creator) say. Since then the Creator imports and exports Character Cards (P10,
[Character cards](#character-cards)), each character has its own lore book (P12,
[ADR 0049](decisions/0049-worlds-and-lore-entries.md)), and since P13.10 the characters list is drawn
([Frontend](frontend.md#characters-list)).

The Character Creator is a central feature. It creates, edits, duplicates, imports, exports and deletes characters, and
it uses the same text and image infrastructure as conversations.

## Card schema

The card is one Pydantic model used by the API, the versions and the exchange format. Text is primary. Numbers
appear only for age. The fields that keep the voice and the look independent of the active models are described in
[ADR 0033](decisions/0033-card-fields-for-a-model-independent-voice.md) and
[ADR 0035](decisions/0035-structured-visual-identity-and-wardrobe.md).

```python
class Identity(BaseModel):
    first_name: Annotated[str, StringConstraints(min_length=1, max_length=80)]
    last_name: str | None = None
    age: Annotated[int, Field(ge=18, le=120)]
    grammatical_gender: GrammaticalGender = "non_indicato"   # femminile, maschile, non_indicato
    narrative_identity: str = ""     # Who they are in the story
    biography: str = ""
    occupation: str = ""
    interests: list[str] = []
    background: str = ""
    setting: str = ""                # Place or world
    primary_language: LanguageCode = "it"


class Trait(BaseModel):
    category: TraitCategory          # main_trait, value, motivation, preference, flaw, fear,
                                     # habit, humor, temperament, relational_style
    description: Annotated[str, StringConstraints(min_length=1, max_length=500)]
    locked: bool = False


class ExampleExchange(BaseModel):
    user: Annotated[str, StringConstraints(max_length=300)] | None = None    # The message it answers
    character: Annotated[str, StringConstraints(min_length=1, max_length=500)]


class CommunicationProfile(BaseModel):
    formality: Formality = "informale"              # molto_informale, informale, neutra, formale
    message_length: MessageLength = "brevi"         # brevissimi, brevi, medi, lunghi. Sets the length band
    question_frequency: Frequency = "a_volte"       # raramente, a_volte, spesso
    punctuation: str = ""                           # "Poche virgole, molti puntini"
    colloquial_style: str = ""                      # "Modi di dire toscani, ironia asciutta"
    expressiveness: Expressiveness = "media"        # contenuta, media, vivace
    initiative_frequency: Frequency = "a_volte"     # Used by the proactive evaluation
    address_form: Literal["tu", "lei"] = "tu"
    narration: Literal["nessuna", "leggera", "libera"] = "nessuna"
    emoji: Literal["mai", "raramente", "a_volte", "spesso"] = "raramente"
    examples: Annotated[list[ExampleExchange], Field(max_length=8)] = []
    recurring_expressions: Annotated[list[str], Field(max_length=12)] = []
    avoid: Annotated[list[Annotated[str, StringConstraints(max_length=120)]], Field(max_length=8)] = []


class VisualIdentityEn(BaseModel):
    hair_color: HairColor | None = None      # Closed values from the tag vocabulary
    hair_length: HairLength | None = None    # very short hair, short hair, medium hair, long hair, very long hair
    eye_color: EyeColor | None = None
    skin: Literal["pale skin", "tan", "dark skin"] | None = None
    hairstyle: Annotated[list[VocabularyTag], Field(max_length=4)] = []
    face: Annotated[list[VocabularyTag], Field(max_length=4)] = []
    body: Annotated[list[VocabularyTag], Field(max_length=4)] = []
    marks: Annotated[list[VocabularyTag], Field(max_length=4)] = []
    accessories: Annotated[list[VocabularyTag], Field(max_length=4)] = []
    style: Annotated[list[VocabularyTag], Field(max_length=4)] = []
    extra: Annotated[list[FreeTag], Field(max_length=6)] = []      # Up to 4 words each


class Outfit(BaseModel):
    key: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,23}$")]   # Not "usual" or "scene"
    label: Annotated[str, StringConstraints(min_length=1, max_length=40)]       # Italian, shown in the image form
    description: Annotated[str, StringConstraints(max_length=300)] = ""          # Italian
    tags_en: Annotated[list[FreeTag], Field(max_length=12)] = []


class VisualProfile(BaseModel):
    face: str = ""
    hair: str = ""
    eyes: str = ""
    body: str = ""
    clothing: str = ""               # The usual outfit, key "usual"
    accessories: str = ""
    distinctive_marks: str = ""
    art_style: str = ""
    subject_tag: Literal["1girl", "1boy", "1other"] = "1other"
    identity_en: VisualIdentityEn = VisualIdentityEn()
    usual_outfit_en: Annotated[list[FreeTag], Field(max_length=12)] = []
    outfits: Annotated[list[Outfit], Field(max_length=5)] = []
    persistent_negative_en: str = ""
    locked_fields: list[str] = []
    seed_policy: Literal["random", "fixed", "base_offset"] = "random"
    base_seed: int | None = None


class CharacterCard(BaseModel):
    identity: Identity
    traits: list[Trait] = []
    communication: CommunicationProfile = CommunicationProfile()
    visual: VisualProfile = VisualProfile()
```

`VocabularyTag` must exist in the [tag vocabulary](image-generation.md#tag-vocabulary) under the slot's category.
`FreeTag` passes the [sanitizer](image-generation.md#sanitizer) and has at most 4 words.

The Italian enum values appear in the interface as they are. They reach prompts through the `words` filter, which
replaces `_` with a space.

## Manual creation

The form has four tabs matching the requirements: **Identità**, **Personalità**, **Comunicazione**, **Aspetto**. Only
first name and age are required. The form uses Angular Signal Forms and saves a local draft in the browser.

Rules:

- `age` is required and at least 18. The interface explains that all characters are adults.
- Text that describes a minor is refused on save with `422 CONTENT_POLICY_BLOCKED`, naming the field
  ([Content safeguards](security.md#character-data)). The character's own past in a fixed form, such as "Da bambina
  sognava il mare", passes.
- **Identità** asks how the character speaks of itself: **Al femminile**, **Al maschile** or **Non indicato**. While
  `subject_tag` is still the default, the choice also proposes the matching tag.
- Each personality category accepts several descriptive entries.
- **Comunicazione** offers *tu* or *Lei*, narration and emoji as choices. It proposes *Lei* when the register is
  `formale`. Examples are pairs: an optional message from the user and the character's answer. They reach the prompt in
  saved order while block 3 stays within 500 tokens, and the editor shows how many fit. **Da evitare** lists
  up to 8 phrases the character never says.
- **Aspetto** shows avatar actions, the identity slots, the usual outfit and up to 5 named outfits. Saving starts the
  English tag translation for the slots that are not locked, and shows the rendered identity as **Prompt persistente**.
  A warning appears when the identity would not fit in the first prompt chunk.
- Saving creates version 1 and an empty visual profile if none exists.

Delivered in P03.2a: all four tabs, the draft in the browser and the validation above. In **Aspetto** the slots are
chosen by hand from the vocabulary and nothing is translated on save; **Prompt persistente** is the plain list of the
chosen tags. The avatar actions, the count of examples that fit the prompt and the first-chunk warning are not delivered.

## Versions and locks

Delivered in P03.1b; see [Versioning](consistency-engine.md#versioning) for the rules and [API](api.md#characters) for
the routes.

- Creation writes version 1. A save writes a new version only if the validated card differs from the stored one, so a
  save with no change creates none. Restore always writes one, with the old content, unless the content guard refuses
  that content today: then it writes nothing.
- The diff compares two snapshots field by field (`lyrveil.domain.card_diff`). Lists compare whole.
- `keep_locked` (`lyrveil.domain.card_locks`) is the rule for anything automatic, a draft over an existing character or
  a proposal. A locked trait stays, first and unchanged; the proposed traits follow, always unlocked, and a repeat of a
  locked trait is dropped. A locked visual field keeps its Italian text and the slots it protects (ADR 0035: `hair`
  holds `hair_color`, `hair_length` and `hairstyle`; `eyes` holds `eye_color`; `face` holds `face` and `skin`;
  `clothing` holds `usual_outfit_en`), and the list of locks does not change. Traits have no identifier, so a lock
  matches by category and description.
- The user's own save carries the locks it wants, so it can change a locked item by unlocking it in the same save.
- Since P05.3b the translation's merge (`apply_identity_result` in `lyrveil.services.visual_profile_translation`)
  keeps every slot a lock protects, with the same mapping. The job that runs it on save does not exist yet, so a save
  still translates nothing ([Backend](backend.md#visual-consistency)).

## Assisted creation

The user writes a description, such as:

> Crea un personaggio di 26 anni, appassionato di fantasy, con una personalità ironica, un carattere indipendente e un
> modo di scrivere spontaneo.

Flow:

1. `POST /characters/drafts` checks the text with the content guard and starts `character_draft`.
2. The job holds an LLM lease and generates `CharacterDraft`, which has the same fields as `CharacterCard` without
   locks, seeds and English tags. It uses the grammar and the repair attempt.
3. The result is validated. An age under 18 fails the schema, and the response explains why.
4. The result stays in `generation_jobs.result_json`. No character exists yet.
5. The Creator opens with every field filled in and editable. A note marks the fields the model invented.
6. Saving goes through the normal `POST /characters`, which starts the tag translation.

If an image is being generated, the job waits, and the Creator shows the queue state.

Delivered in P03.3, with these limits and choices:

- `POST /characters/drafts` takes `{"description": "...", "character_id": null}` and answers `202` with the job. The
  description is trimmed, must not be blank and has at most 2000 characters. Since P03.6a the content guard then checks
  it, and a description of a minor, such as "Crea una sedicenne", answers `422 CONTENT_POLICY_BLOCKED` and queues
  nothing, so the model never reads it. The handler checks a queued description again before it generates, and fails
  the job with `CONTENT_POLICY_BLOCKED` when the guard refuses it. The grammar still keeps the age between 18 and 120.
- The draft's text passes the content guard as part of its validation. A refused draft is repaired once with the
  guard's reason, like any invalid output; when the repair is refused by the guard too, the job fails with
  `CONTENT_POLICY_BLOCKED` instead of `STRUCTURED_OUTPUT_INVALID`.
- `CharacterDraft` (`lyrveil.domain.card_draft`) leaves out `traits.locked`, `visual.identity_en`,
  `visual.usual_outfit_en`, `visual.outfits.tags_en`, `visual.persistent_negative_en`, `visual.locked_fields`,
  `visual.seed_policy` and `visual.base_seed` (`DRAFT_EXCLUDED_FIELDS`). Its grammar is generated from the model at
  start-up by `schema_to_gbnf` (`lyrveil.prompts.gbnf`), and every key is written, so the model fills every field.
  A unit test fails when the draft stops mirroring the card or the grammar stops matching the draft.
- The handler (`CharacterCreatorService`, `lyrveil.services.character_creator`) runs under the llm lease the scheduler
  holds. It validates the output as `CharacterDraft`, then as a card with `validate_card`, and repairs once with the
  Italian reason and the refused output in the prompt (`lyrveil.prompts.structured`). A second refusal fails the job
  with `STRUCTURED_OUTPUT_INVALID` and that reason in `error_detail`, without a retry; a runtime failure is retried as
  for chat jobs.
- The result in `result_json` is `{"card", "proposed_fields", "character_id", "attempts"}`: a whole card that
  `POST /characters` accepts as it is, and the dotted paths of the fields the model filled (for a new character the
  name, the age and every field that differs from its default; over a character the fields it changed).
- With `character_id`, the model sees the current card as data and the draft replaces it: `keep_locked` puts back the
  locked traits and visual fields, and the locks, the seed policy, the English slots, the negative prompt and the
  English tags of an outfit whose key stays are kept from the stored card. The English slots therefore do not follow
  a changed Italian description until the tag translation exists. The stored card does not change.
- The prompt is Python (`lyrveil.prompts.character_draft`), not a Jinja file, because the backend has no template
  engine yet. It has the shared shape of [Structured tasks](prompting.md#structured-tasks) and an original worked
  example, which a unit test validates as a draft.

## Avatars and images

| Action | Implementation |
| --- | --- |
| Upload | `POST /characters/{id}/assets`. PNG, JPEG or WebP up to 15 MB. Pillow decodes the bytes, re-encodes without metadata and enforces a 8192 x 8192 limit. |
| Generate | `POST /characters/{id}/assets/generate`. Creates `image_request` with `purpose = avatar`, using the same pipeline as chat. Square by default. |
| Regenerate | Same request with a new seed. Each result is a new variant. |
| Crop | The browser chooses a rectangle. The backend crops with Pillow and saves a new asset at 512 x 512. The original stays. |
| Variants | Every asset stays until deleted. The profile shows them all. |
| Primary | `POST .../primary`. A partial unique index enforces one. |

Uploads show this note: "Carica solo immagini che hai il diritto di usare. Non usare foto di persone reali senza il loro
consenso."

Delivered in P03.4a, backend only (`lyrveil.media`, `CharacterAssetService`, revision `0008`): upload, crop, variants,
thumbnails, primary and delete, with the checks of [Security](security.md#input-validation). An upload keeps its own
format, re-encoded without metadata; every asset also gets a WebP thumbnail, longest side 512 px. Files are named
`assets/<character id>/<asset id>.<ext>` and `<asset id>.thumb.webp` below `data/media`, written through
`data/media/.staging` with an atomic move. The first avatar of a character becomes its primary avatar; another one
becomes primary only through `POST .../primary`, which clears the previous one in the same transaction and keeps
`character_visual_profiles.primary_avatar_asset_id` in step. A crop takes a rectangle inside the image, trims a
non-square one to its centred square, and stores the result as a new asset of the same kind with `crop_json` holding the
rectangle and `source_asset_id`. Deleting the primary avatar is refused with `409` until another is chosen. Not
delivered: generation and regeneration (P05), the upload and crop screens and the note above (frontend), and the copy
of the primary avatar in a duplicate.

Reference images are stored and shown. Version 1.0 workflows do not use them
([Image generation](image-generation.md#prepared-extensions)).

## Duplicate, archive, purge

| Action | Result |
| --- | --- |
| Duplicate | New character with a copy of the card and primary avatar, version 1, actor `duplicate`. No conversations or memories. |
| Archive | Hidden with its conversations. Nothing is deleted. |
| Purge | Preview of counts, confirmation by typing the first name, then a hard delete. See [Deletion policy](data-model.md#deletion-policy). |

Delivered in P03.2b. The copy is named "<first name> (copia)" so the two tell apart in every list, and its history is its
own: version 1, actor `duplicate`. Only the card is copied: avatars exist since P03.4a, but copying the primary avatar
into the duplicate is not delivered yet. Archiving hides the character from the active list and its conversations from the main
conversation list; unarchiving shows both again. A purge deletes, in one transaction, the jobs that name the character,
its conversations or their messages, then variants, messages, conversations, traits, visual profile, versions and the
character, and is refused while one of those jobs runs. Since P03.4a it also deletes the asset rows, and removes their
files after the commit. Memories and images do not exist yet; their deletion is added with them.

## Conversations and scenarios

A character can have any number of conversations at once. Each has its own history, state and context: a reply reads
the character's card, that conversation's messages and the scenario copy that conversation started with, never another
conversation of the same character. Archiving a character hides all of them with it.

A **scenario** is a reusable starting situation (title, description, setting, opening message, an optional character
and language; [data model](data-model.md#scenarios), [screen 7](frontend.md#7-scenarios)). Starting a conversation from
one copies it into the conversation; the opening message becomes the first message of the character, and the description
and setting join the stable system text of that conversation's replies as a `Scenario:` block. Later edits, archiving or
deleting of the scenario change no running conversation. Scenario texts pass the same content guard as a card.

Delivered in P03.7a. The integration test starts three conversations of one character, one from a scenario, and checks
that no prompt holds another conversation's messages and that only the scenario's conversation holds its text; T-CON-02
as written follows in P04. Not delivered: scenario text in the conversation's context panel, and the backup and restore
that the roadmap line P03.7 also names.

## Exchange format

A plain JSON file with extension `.lyrveil-character.json`. It never holds conversations or memories, because those are
private. A complete copy of the data is a [backup](operations.md#backup-and-restore).

```json
{
  "format": "lyrveil.character",
  "format_version": 1,
  "exported_at": "2026-11-01T18:00:00.000Z",
  "generator": {"app": "lyrveil", "version": "1.0.0"},
  "character": {
    "identity": {
      "first_name": "Nerea",
      "last_name": "Falchi",
      "age": 27,
      "grammatical_gender": "femminile",
      "narrative_identity": "Cartografa di una città portuale dove le strade cambiano a ogni marea.",
      "biography": "È cresciuta sopra una bottega di bussole e ha imparato a disegnare prima che a leggere.",
      "occupation": "Cartografa indipendente",
      "interests": ["mappe antiche", "gatti di porto", "caffè troppo forte"],
      "background": "Ha lasciato la gilda dei cartografi dopo una discussione sui confini.",
      "setting": "Velmara, città di mare",
      "primary_language": "it"
    },
    "traits": [
      {"category": "main_trait", "description": "Ironica, curiosa, testarda quando ha ragione.", "locked": false},
      {"category": "fear", "description": "Perdersi in un posto che credeva di conoscere.", "locked": false},
      {"category": "humor", "description": "Battute asciutte, spesso contro se stessa.", "locked": false}
    ],
    "communication": {
      "formality": "informale",
      "message_length": "brevi",
      "question_frequency": "a_volte",
      "punctuation": "Pochi punti esclamativi, qualche puntino.",
      "colloquial_style": "Scrive di getto e si corregge da sola.",
      "expressiveness": "media",
      "initiative_frequency": "a_volte",
      "address_form": "tu",
      "narration": "nessuna",
      "emoji": "raramente",
      "examples": [
        {"user": "Allora, la mappa nuova è pronta?", "character": "ok, ammetto che era al contrario. ma solo un po'"},
        {"user": null, "character": "se passi dal porto portami un caffè, il mio è già finito"}
      ],
      "recurring_expressions": ["ma solo un po'"],
      "avoid": ["Che bella domanda!", "Sono qui per te"]
    },
    "visual": {
      "face": "Viso spigoloso, lentiggini sul naso.",
      "hair": "Capelli rossi corti e spettinati.",
      "eyes": "Occhi verde scuro.",
      "body": "Snella, spalle dritte.",
      "clothing": "Giacca di tela con molte tasche.",
      "accessories": "Bussola d'ottone al collo.",
      "distinctive_marks": "Macchie d'inchiostro sulle dita.",
      "art_style": "Illustrazione anime pulita, colori morbidi.",
      "subject_tag": "1girl",
      "identity_en": {
        "hair_color": "red hair",
        "hair_length": "short hair",
        "eye_color": "green eyes",
        "skin": null,
        "hairstyle": ["messy hair"],
        "face": ["freckles"],
        "body": ["slim"],
        "marks": ["ink stains"],
        "accessories": ["necklace"],
        "style": ["soft colors"],
        "extra": ["brass compass pendant"]
      },
      "usual_outfit_en": ["canvas jacket", "many pockets"],
      "outfits": [
        {
          "key": "festa",
          "label": "Festa del porto",
          "description": "Abito blu scuro con nastri bianchi.",
          "tags_en": ["dark blue dress", "white ribbons"]
        }
      ],
      "persistent_negative_en": "",
      "locked_fields": ["hair", "eyes"],
      "seed_policy": "random",
      "base_seed": null
    }
  },
  "assets": [
    {
      "kind": "avatar",
      "is_primary": true,
      "media_type": "image/png",
      "sha256": "<hash of the decoded bytes>",
      "data_base64": "<optional, present only with include_assets=true>"
    }
  ]
}
```

Nerea Falchi is an original demo character.

### Import rules

- The file limit is 64 MB.
- `format` must match. A `format_version` higher than the supported one is refused with `IMPORT_INVALID`.
- Validation uses the same `CharacterCard` model, so an age under 18 is refused.
- Text is checked by the content guard. English tags pass the sanitizer, and vocabulary slots must hold known tags.
- Unknown fields are refused, so that a typo is not silently lost.
- An import always creates a new character with new identifiers and version 1, actor `import`. It never overwrites.
- Asset bytes follow the same validation as uploads, and hashes must match.
- Imported text is data. It cannot change the global instructions, which precede it in the prompt, and it cannot reach tools,
  because the models have none.

The format has a JSON Schema generated from the model and published at `/api/v1/characters/format-schema`.

Lyrveil never requires this format to run. Any field can be entered by hand.

Delivered in P03.5 (backend only; the Creator has no import or export button yet). The model is
`lyrveil.domain.exchange.ExchangeFile`, and the import runs in `lyrveil.services.character_exchange`.

- The export lists every live asset, the primary avatar first. `sha256` is the hash of the bytes the export read. Without
  `include_assets` the assets carry no `data_base64`; such a file imports the card only, and the response counts them in
  `assets_without_data`.
- The import checks, in this order, the size, that the text is JSON, `format`, `format_version` (a higher number is
  refused with a message that asks to update Lyrveil), the card with the rules of the Creator (an age under 18, unknown
  fields, vocabulary slots, outfit keys), the rest of the file (unknown fields are refused here too) and each image:
  valid base64, a hash equal to `sha256`, and the upload validation. Only then does it write. If writing an image fails
  anyway, the new character is purged again.
- Imported images keep the bytes of the file when those carry no metadata, so the hash of an export survives the round
  trip for PNG, JPEG and WebP alike. Bytes with EXIF, an ICC profile, text chunks or more than one frame are re-encoded
  without them, and the stored hash then differs from the recorded one. Every imported image is stored as an upload;
  `crop` and `source_asset_id` links are not part of the format.
- At most one asset may be flagged `is_primary`, and it must be an avatar. Without a flagged one, the first avatar
  becomes primary.
- The JSON Schema comes from the same Pydantic model. It checks structure, closed lists, bounds and unknown fields. The
  rules that need the tag vocabulary or the sanitizer (slot tags, free tags of at most four words) are applied by the
  import only.
- Since P03.6a the content guard checks the imported card after the card rules; a text that describes a minor answers
  `422 CONTENT_POLICY_BLOCKED` rather than `IMPORT_INVALID`, and nothing is imported.
- Not delivered: the Creator's import and export buttons.

### Character cards

Planned for version 1.1, phase P10. The rules and their reasons are in
[ADR 0047](decisions/0047-character-card-import-and-export.md), which replaces the Character Card part of ADR 0021.
Built so far, backend only: step 1 and the check of step 2 (P10.1), and the part of step 3 that stores the parsed card
and stages the avatar, with the routes to read, discard and expire an import (P10.2a, `lyrveil.services.card_import`).
P10.2b added the direct mapping and its report (`lyrveil.domain.card_mapping`), the macros and the placeholders
rendered in the reply prompt (`lyrveil.domain.card_placeholders`). The conversion (P10.3) and the save (P10.4) are
delivered in the backend, and so is the export (P10.5a) and the import of an exported card, the round trip (P10.5b).

**Parser (delivered in P10.1).** `lyrveil.domain.tavern_card.parse_card` takes the bytes of a file and returns the
card. The card comes with its spec (V1, V2 or V3), its container (JSON, PNG or APNG), the chunk it was read from, the
JSON exactly as read, a typed view and the file's SHA-256.

- **Format.** The format comes from the content. A PNG signature means PNG. A zip signature means CHARX, which is
  refused. A UTF-8 text that starts with `{` or `[` means JSON. Anything else is refused as not a card file.
- **PNG chunks.** The PNG is read chunk by chunk up to `IEND`, and each chunk's length and CRC are checked. An `acTL`
  chunk makes it an APNG. The first `ccv3` `tEXt` chunk is used, otherwise the first `chara` one. A broken `ccv3`
  is refused, not skipped for `chara`. The image is not decoded here: the avatar step does that with the upload
  limits.
- **Spec.** `spec` `chara_card_v2` or `chara_card_v3` needs a `data` object. An object without `spec` is a V1 card
  when it has a text `name` and at least one other V1 text. Unknown fields are kept, and a null field reads as empty.
- **Content guard.** Every string of the JSON passes the content guard after the structure checks, envelope, unused
  fields, `extensions` and lorebook entries included. Only a string that is a whole base64 data URI is skipped. A
  string that merely starts with `data:` is still checked.
- **Errors.** Each refusal carries a `CardFailure` reason. A file over 64 MB is `413`, and a file that is neither JSON
  nor PNG, CHARX included, is `415`. A broken PNG, chunk length, CRC, base64 or JSON, nesting over 64 levels, a
  missing or unknown `spec`, and a field of the wrong type (named by its path) are `422 IMPORT_INVALID`.

**Import flow.**

1. **Read.** `POST /characters/imports` reads a V1, V2 or V3 card from JSON, or from the `ccv3` or `chara` chunk of a
   PNG or APNG ([API](api.md#character-cards-planned)).
2. **Check.** The parser applies the limits of [Security](security.md#version-11-inputs-planned), and the content guard
   checks every string. A refusal stores nothing.
3. **Store.** A `card_imports` row stores the parsed card, the direct mapping and the import report
   ([Data model](data-model.md#version-11-tables-planned)).
4. **Preview.** The preview shows the source fields that the mapping does not use, the report, and the avatar. Its
   two actions are **Apri nel Creator** with the direct mapping, and **Struttura con il modello**, which starts
   `card_conversion` and opens the Creator when the job ends.
5. **Save.** In the Creator the age is empty and required unless the card states an adult age explicitly.
   **Salva personaggio** sends `POST /characters` with `import_id`. That one transaction stores the character as
   version 1, actor `import`, the `character_sources` row, the avatar, and the scenarios from the greetings when
   **Crea gli scenari dai saluti** is on, which is the default. The backend route is delivered in P10.4 ([API](api.md#character-cards-planned));
   the screen is delivered in P10.6 ([Frontend](frontend.md#3-character-creator)). There the preview and the form are one
   screen, `/characters/import/:importId`: the form is already filled when the preview shows, so **Apri nel Creator** has no
   button of its own.
6. **Expiry.** An unsaved import expires after 7 days.

**Direct mapping.** It is deterministic, and the text stays in its source language:

| Card field | Lyrveil field | Rule |
| --- | --- | --- |
| `name` | `identity.first_name` | The whole name, trimmed. The Creator splits a last name if the user wants. |
| `description` | `identity.biography` | As it is |
| `personality` | `traits`, category `main_trait` | One trait per paragraph. A paragraph over 500 characters is split at sentence ends |
| `mes_example` | `communication.examples` | One pair per `<START>` block: the first `{{user}}:` line, then the `{{char}}:` lines joined. A block with no user line gives `user` null. Up to 8 pairs. A pair over the field limits is left out and reported |
| `scenario`, `first_mes` | A scenario titled with the name | Description and opening message. A text over the scenario limit of 2,000 characters is left out and reported |
| `alternate_greetings` | One more scenario each | Same description, titled `<name> (saluto 2)`, `(saluto 3)` and so on |
| `character_book` | The character's own lore book, and kept in the source | Written when the import is saved (P12.4, [ADR 0049](decisions/0049-worlds-and-lore-entries.md), [Lorebooks](#lorebooks)) |
| `system_prompt`, `post_history_instructions`, `creator_notes`, `creator_notes_multilingual`, `tags`, `creator`, `character_version`, `nickname`, `source`, `group_only_greetings`, the dates, `extensions`, other `assets` | Kept in the source | Shown in the preview and the profile, and never sent to a model |
| None | `identity.age` | Empty unless the text states an adult age as `N years old`, `N anni` or `age: N` |
| None | `identity.grammatical_gender` | `non_indicato`, chosen by the user ([R-LNG-08](requirements.md#5-language)) |
| None | `identity.primary_language` | The setting for new characters |

The communication profile keeps its defaults, and the visual profile stays empty. The structured conversion fills
every field of `CharacterDraft` in the character's language instead. It does not translate the scenarios.

**Placeholders.** `{{char}}` and `{{user}}`, in any case, stay in the stored text, and the prompt renderer replaces them
with the first name and the user's display name. The legacy `<BOT>`, `<USER>` and `<char>` become these two on import.
The other macros are removed or replaced as ADR 0047 lists, and each one is named in the report.

**Delivered in P10.2b.** `map_card` runs on every import, needs no model, and the import stores its result
([API](api.md#character-cards-planned)). These rules are not in the table above:

- **The draft.** The draft is a `CharacterDraft` whose `identity.first_name` may be empty and whose `identity.age` may
  be null. `card_fields` names the fields it took from the card, which the Creator marks **dalla card**. A blank name
  or one over 80 characters is left empty and reported.
- **Traits.** Paragraphs are separated by a blank line. A paragraph over 500 characters is cut into runs of whole
  sentences that fit. A sentence over 500 characters is cut at spaces, so no text is lost.
- **Examples.** A text without `<START>` is one block. A line without a speaker continues the turn above it, and
  later `{{user}}:` turns of a block are not used. The `{{char}}:` turns are joined with line breaks. A block with no
  `{{char}}:` line is left out and reported.
- **Age.** The age is read from `description`, `personality` and `scenario` after the macros. `27-year-old` counts as
  `27 years old`. `N anni` after `da`, `per`, `dopo`, `tra` or `fra`, or before `fa`, states a time span, not an age.
  The age is filled only when every explicit age agrees and is between 18 and 120. The report says `stated`,
  `not_stated`, `conflicting` or `not_adult`.
- **Scenarios.** The first scenario needs a description or an opening message. An alternate greeting over 2,000
  characters gives no scenario. The title is `<name> (saluto N)`, where N is the greeting's place (2 for the first
  alternate). The import offers the scenarios, and `scenarios_to_create` returns them only when the save asks.
- **Macros.** `random` and `pick` split their options at `::` when there is one, else at `,`. Inner macros run first.
  A macro nested over 16 levels deep is removed whole, and a brace without its pair stays as text.
- **Placeholders at prompt time.** The context builder renders `{{char}}` and `{{user}}` in the card and in the
  conversation's scenario copy, for replies, proactive messages and image captions. The stored texts keep the
  placeholders. The assisted creation's draft prompt shows the stored text, so a rewrite keeps them. Extraction,
  summary and the proactive decision read no card text. `system_prompt`, `post_history_instructions`,
  `creator_notes` and the other kept fields are not in the card, so no prompt can carry them.
- **Not yet.** The opening message of a scenario becomes a stored chat message when a conversation starts, so its
  placeholders are not rendered there yet, and the save step (P10.4) does not change them. The `characters.default_language`
  setting does not exist yet, so `primary_language` is `it`. The Creator and the new chat dialog start a character in
  the interface language instead ([ADR 0065](decisions/0065-photo-requests-in-the-users-language-and-new-characters-in-the-interface-language.md)).

**Delivered in P10.3.** `POST /characters/imports/{id}/conversion` queues the `card_conversion` job
([API](api.md#character-cards-planned)). These are its rules:

- **What the model reads.** The card's `name`, `description`, `personality`, `scenario`, `first_mes` and `mes_example`,
  after the macros of the import, with `{{char}}` and `{{user}}` kept. Nothing else of the card is read. The text sits
  between `<<<CARD` and `CARD>>>` lines after the rules, a delimiter inside it is broken (`< < <`, `> > >`), and the
  rules say that it is data.
- **Grammar and repair.** It is the assisted creation's: the same `CharacterDraft` grammar, validation (card rules and
  content guard) and single repair, with a lower temperature (0.2) and rules that tell the model to use only what the
  card says. Two refusals fail the job with `STRUCTURED_OUTPUT_INVALID`, or `CONTENT_POLICY_BLOCKED` when the guard
  refused the last one.
- **Language.** The draft is written in Italian, and `identity.primary_language` is `it`: the setting for new characters
  does not exist yet. Proper names are kept.
- **Age.** The model must write an age to satisfy the grammar and the card rules, so an age under 18 is refused and
  repaired like in the assisted creation. The result never carries it: `identity.age` is the age of the direct mapping,
  null unless the card states an adult age, and `proposed_fields` never lists it.
- **`CARD_TOO_LONG`.** The handler counts the whole first prompt, rules, example and card, with the runtime's tokenizer
  and compares it with the context size that the runtime reports, leaving room for `max_length` (1500). When it does
  not fit, the job fails at once, before any generation, and is not retried. The count needs the loaded model, which
  only the job holds, so this is a job error and not an HTTP answer. The repair prompt also carries the refused output,
  so a card that barely fits can still fail its repair with a runtime error: the check does not reserve room for it.
- **State.** The import's `status` stays `ready`. `conversion_job_id` and `conversion` show the job.

**Export.** `GET /characters/{id}/card` writes V3 JSON (the default), V2 JSON or a PNG of the primary avatar with a
`ccv3` and a `chara` chunk:

- **Rendered text.** The free text is rendered from the current card with the texts of blocks 2 and 3
  ([Prompting](prompting.md#system-blocks)). The examples become `<START>` blocks.
  - **Delivered in P10.5a** (backend only, `lyrveil.services.card_export`, [API](api.md#character-cards-planned)).
    `description` is block 2 without its traits, followed by an `Aspetto:` list of the Italian visual fields (face,
    hair, eyes, body, clothing, accessories, distinctive marks). `personality` is the trait lines of block 2, one per
    category. `mes_example` has one `<START>` block per example, with a `{{user}}:` line when the example has a user
    message and a `{{char}}:` line. The placeholders are written as they are.
  - **The hash.** `text_sha256` is the SHA-256 of the compact JSON, with sorted keys and ASCII escapes, of these three
    texts. It leaves out `scenario`, `first_mes` and `alternate_greetings`, because they come from the scenarios the user
    picks and cannot be rendered again from the embedded card. `text_sha256(render_texts(card))` is what the import
    must compare (P10.5b).
  - **Dates and defaults.** `creation_date` is the source's when it has one, else the character's `created_at`.
    `modification_date` is the export time, so it is the only field that differs between two exports of an unchanged
    card. `character_version` is the source's, or the version number of a character without a source.
  - **Not exported.** `nickname`, `creator_notes_multilingual` and `group_only_greetings` of the source are not
    written back: only the fields listed below are kept. The source's own `character_book` is not written back either:
    since P12.4 the export writes the character's own lore book instead ([Lorebooks](#lorebooks)).
- **Scenarios.** The scenarios the user picks become `scenario`, `first_mes` and `alternate_greetings`.
- **Embedded card.** `extensions.lyrveil` holds the complete card and the hash of the rendered text.
- **Imported characters.** An imported character keeps its source's unknown `extensions` keys, `tags`, `creator`,
  `creator_notes`, `source`, `character_version` and `creation_date`.
- **On the way back.** A card whose hash matches imports from the embedded card. A card whose text changed elsewhere
  shows the changed fields and offers **Usa i testi modificati**.
  - **Delivered in P10.5b** (backend only, `lyrveil.services.card_roundtrip`, [API](api.md#character-cards-planned)).
    The import hashes the file's own `description`, `personality` and `mes_example` with `text_sha256` and compares
    the result with `extensions.lyrveil.text_sha256`. The hash of the embedded card's rendering would always match,
    so it is not the comparison. A mismatch lists, as `changed_fields`, the texts that differ from what the embedded
    card renders. The scenario and greetings are outside the hash, so an edit there is not reported.
  - **Same rules.** The embedded card goes through `validate_card` (card rules and content guard) whatever the hash
    says. When the hash matches and a rule refuses it, the whole import is refused. When the text was edited, an
    embedded card that fails is dropped, and the import offers the direct mapping alone.
  - **Not covered.** The embedded `format_version` must be an integer from 1 to the one this build reads; any other
    block is ignored. The screen with the two choices is delivered in P10.6: the Creator starts from the embedded card and
    **Usa i testi modificati** switches the form to the direct mapping.

**Scarica la card originale** on the profile returns the stored source as it was imported.

### Lorebooks

Delivered in P12.4 (backend only, `lyrveil.services.lorebook`, [ADR 0049](decisions/0049-worlds-and-lore-entries.md)).
A card's `character_book` and a standalone `lorebook_v3` file are read and written by the same pure converter.

- **Where books go.** Saving a card import writes the card's `character_book` as the character's own book, in the
  save's transaction, with the keys stemmed in the card's primary language. The import answer already carries
  `report.lore`, made with the draft's language. `POST /lore/worlds/import` makes a world, with Italian stems. A world
  or an own book exports as `lorebook_v3` (`GET /lore/books/{id}/export`), and the card export writes the own book as
  `character_book` when it has at least one entry ([API](api.md#lore-planned)).
- **Field mapping.** `name` becomes `title`, `comment` becomes `note`, and `keys`, `content`, `enabled`,
  `insertion_order`, `priority`, `case_sensitive` and `constant` keep their names. `secondary_keys` apply only when
  `selective` is `true`; otherwise they are kept for the export only.
- **Decorators.** The `@@` lines at the start of the content are read up to the first other line. `@@activate` sets
  `constant`, `@@dont_activate` clears `enabled`, `@@additional_keys a,b` adds keys and `@@exclude_keys a,b` fills
  `exclude_keys`; these lines leave the content. Every other `@@` line is kept, in order. A `@@@` fallback line is
  kept after a kept decorator and dropped after an applied one.
- **Disabled entries.** An entry with `use_regex: true`, and an entry left with no usable key that is not constant,
  is imported disabled and listed in the report.
- **Limits.** A key over 60 characters, with no stem, or after the 16th usable one is left out of the stored list and
  listed (`keys_left_out`). A title over 80 characters or a note over 500 is cut. An entry with no content, or over
  8,000 characters of it, is not imported. At most 500 entries are imported. A book `scan_depth` outside 1 to 20 takes
  4, a `token_budget` outside 50 to 900 leaves the book without one, a name over 120 characters and a description over
  2,000 are cut, and a blank name takes the character's first name, or `Lorebook importato` for a world.
- **Kept fields.** `source_json` keeps every field Lyrveil does not map (`id`, `position`, `extensions`, `use_regex`,
  `recursive_scanning` and unknown ones), the kept decorators, and the file's values that Lyrveil changed: the
  left-out keys, the full title, note, name and description, an unusable number, and the reason an entry was disabled.
- **Export.** The kept fields come back, then the mapped ones. The content starts with the kept decorator lines,
  then `@@exclude_keys` for the exclude keys, which the format has no field for. Left-out keys return to their lists,
  an entry disabled by the import is exported enabled as the file had it, and a value cut or replaced on import comes
  back while Lyrveil's value is unedited. Applied decorators come back as fields: `@@activate` as `constant: true`.
  Entries are written by `insertion_order`, imported ones in file order. A V2 card carries the same object.
- **The report.** `{"entries", "disabled", "items"}`: each item has the entry's `index` in the file, `title`,
  `reason` (`use_regex`, `no_usable_key`, `keys_left_out`, `title_cut`, `note_cut`, `empty_content`,
  `content_too_long`, `refused`, `too_many_entries`), `keys` and an Italian `detail`.
- **Earlier imports.** Migration 0023 converts the `character_book` of every `character_sources` row with the same
  converter, in the character's primary language. A character whose own book has entries is left as it is.

## Demo characters

The P03 fixture `tests/fixtures/characters/` holds three original characters with different registers, used by tests, the quality
protocols and README screenshots:

| Name | Age | Concept | Register | Gender, address form | Narration, emoji |
| --- | --- | --- | --- | --- | --- |
| Nerea Falchi | 27 | Cartographer in a shifting port city | Informal, dry irony | `femminile`, `tu` | `nessuna`, `raramente` |
| Ilario Sant'Elmo | 41 | Night-train conductor and amateur astronomer | Polite, measured, long sentences | `maschile`, `lei` | `leggera`, `mai` |
| Tessa Moravi | 23 | Apprentice alchemist and part-time barista | Very informal, lively, short bursts | `femminile`, `tu` | `nessuna`, `spesso` |

The first start asks whether to add them. The default answer is no, so a new installation holds no invented data.

Delivered in P03.6b, backend only: the cards live in `lyrveil.services.demo_characters` (the built-in source, so a
packaged install can load them), and `POST /characters/demo` adds each one that is not loaded yet as a new active
character flagged `is_demo`, with actor `import`. A demo counts as loaded when a demo character of the same name
exists, archived or not, so a second call adds nothing; a user character with the same name is never touched. The
cards pass the same card rules and content guard as any other, and the integration test exports each loaded demo and
imports it back. Together they cover the three registers: `informale`/`tu` with brief messages, `formale`/`lei` with long
ones, and `molto_informale`/`tu` with very short bursts. Not delivered: the first-start question, the screen button, the
two synthetic test characters aged 52 and 70 and the `tests/fixtures/characters/` files.

`tests/fixtures/characters/quality/` also holds two synthetic test characters, aged 52 and 70, for the
[image identity protocol](image-generation.md#image-identity-protocol). They are never offered to users.
