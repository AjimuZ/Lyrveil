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
P05.3b: the translation of the look into tags. Delivered in P28.1: the translation runs, in a draft, after a save and
before a picture ([Tags of the look](#tags-of-the-look)). Reconciled on 2026-11-09: the Creator, the profile and the exchange routes are delivered; the Creator's import and export actions, the
characters list and the counter of examples are not drawn in the interface, as the notes in
[Frontend](frontend.md#3-character-creator) say. Since then the Creator imports and exports characters (P10.6), each
character has its own lore book (P12, [ADR 0049](decisions/0049-worlds-and-lore-entries.md)), and since P13.10 the
characters list is drawn ([Frontend](frontend.md#characters-list)). On 2026-12-17
[ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) replaced the Character Cards of P10 with
the [character picture](#the-character-picture), a second container of the exchange format
([Character cards](#character-cards)).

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
    render_style: Literal["anime", "realistic"] = "anime"   # Chosen by the user, never by a model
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
  sognava il mare", passes. An outfit or extra tag that
  [no picture draws](image-generation.md#what-no-picture-draws), such as `topless`, is refused in the same way. A
  character saved before this rule still works, and its pictures leave the tag out.
- Looks, outfits and free tags that ask for the likeness of a [real person](security.md#real-people), such as "sosia di
  Anna Rossi", are refused on save with `422 REAL_PERSON_REFUSED`. The biography and the rest may name anybody.
- **Identità** asks how the character speaks of itself: **Al femminile**, **Al maschile** or **Non indicato**. While
  `subject_tag` is still the default, the choice also proposes the matching tag.
- Each personality category accepts several descriptive entries.
- **Comunicazione** offers *tu* or *Lei*, narration and emoji as choices. It proposes *Lei* when the register is
  `formale`. Examples are pairs: an optional message from the user and the character's answer. They reach the prompt in
  saved order while block 3 stays within 500 tokens, and the editor shows how many fit. **Da evitare** lists
  up to 8 phrases the character never says.
- **Aspetto** starts with **Stile delle immagini**, **Anime** or **Realistico**
  ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)). The pictures made so
  far stay as they are; a save that changes the style suggests a new avatar. A realistic character can have pink hair or
  purple eyes: a note says that a photo shows them as dye or contact lenses
  ([ADR 0105](decisions/0105-the-words-of-a-photograph.md)).
- **Aspetto** shows avatar actions, the identity slots, the usual outfit and up to 5 named outfits. Saving starts the
  English tag translation for the texts that [wait for it](#tags-of-the-look), and shows the rendered identity as
  **Prompt persistente**.
  A warning appears when the identity would not fit in the first prompt chunk.
- Saving creates version 1 and an empty visual profile if none exists.

Delivered in P03.2a: all four tabs, the draft in the browser and the validation above. In **Aspetto** the slots can be
chosen by hand from the vocabulary, and since P28.1 a save has the others written; **Prompt persistente** is the plain
list of the chosen tags. The avatar actions, the count of examples that fit the prompt and the first-chunk warning are not delivered.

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
  matches by category and description. The style of the pictures (`visual.render_style`) needs no lock: no draft and no
  proposal changes it.
- A memory that proposes a change is applied to one field that the user reviewed, not through `keep_locked`: a locked
  visual field answers `409` and the user unlocks it first, and a new trait follows the others, unlocked
  ([ADR 0081](decisions/0081-a-proposal-changes-one-card-field.md), `lyrveil.services.proposal_rules`).
- The user's own save carries the locks it wants, so it can change a locked item by unlocking it in the same save.
- New English tags make a version too, with actor `proposal` and the summary "Tag inglesi ricavati dall'aspetto"
  ([Tags of the look](#tags-of-the-look)). A lock protects its slots from them, with the same mapping.

## Tags of the look

Delivered in P28.1 ([ADR 0110](decisions/0110-tags-that-follow-the-written-look.md)). Images read the English tags of the
card, never the Italian text. The text model writes them from the text, and the user can change them.

A **look field** is one of the eight lockable fields or a named outfit. Its text is the Italian description, or the name
of an outfit that has no description. `lyrveil.domain.card_tags` decides which fields wait for new tags:

| Case | Result |
| --- | --- |
| The text changed since its tags were made | Waits. The tags of an emptied text are removed |
| The text did not change since the last translation, or since the user chose | Keeps its tags, or stays without them |
| The field is locked | Never waits |
| The same save changed the text and its tags | The tags are the user's choice and stay |
| The look has text and no tag at all | Every unlocked field waits |
| `extra`, the free tags of the whole look | Written with the others while it is empty or still what a translation wrote |
| No translation yet: a character from before P28.1, a new or an imported one | Keeps its tags. Each text without any tag waits |

The translation runs in three places:

- **A draft**, in the same job, before the user sees the card ([Assisted creation](#assisted-creation)).
- **A save.** `POST /characters` and `PUT /characters/{id}` queue `visual_profile_translate` when a field waits and answer
  the job as `tags_job`. It runs when nobody is chatting. It reads the look again when it starts, so one job serves
  several saves, and it stores nothing when the look changed while the model was writing: that save has its own job.
- **A picture.** An avatar or a photo of a character that still waits translates first, in its `prompt` stage. This is
  how imported, demo and restored characters get their tags. A restored version waits for what it waited for when it was
  the current one, which `record_of_version` finds by following the history.

A refused output is repaired once. After a second refusal the look still waits, so the next save or picture tries again.
A character without any tag is not drawn then: the picture would show someone else.

The Creator fills its form once. `PUT` takes `base_version`, the version the form was filled from: the tags that the
body holds as that version had them take their stored value, so a save does not undo a translation that ended
meanwhile. Both the create and the save name the draft whose tags the form holds (`draft_job_id`), so a text that the
user rewrote after the draft waits for its own.

## Assisted creation

The user writes a description, such as:

> Crea un personaggio di 26 anni, appassionato di fantasy, con una personalità ironica, un carattere indipendente e un
> modo di scrivere spontaneo.

Flow:

1. `POST /characters/drafts` checks the text with the content guard and starts `character_draft`.
2. The job holds an LLM lease and generates `CharacterDraft`, which has the same fields as `CharacterCard` without
   locks, seeds and English tags. It uses the grammar and the repair attempt.
3. The result is validated. An age under 18 fails the schema, and the response explains why. Then the same job writes
   the [tags of the look](#tags-of-the-look).
4. The result stays in `generation_jobs.result_json`. No character exists yet.
5. The Creator opens with every field filled in and editable. A note marks the fields the model invented.
6. Saving goes through the normal `POST /characters`, which starts the tag translation when the tags are missing.

If an image is being generated, the job waits, and the Creator shows the queue state.

Delivered in P03.3, with these limits and choices:

- `POST /characters/drafts` takes `{"description": "...", "character_id": null}` and answers `202` with the job. The
  description is trimmed, must not be blank and has at most 2000 characters. Since P03.6a the content guard then checks
  it, and a description of a minor, such as "Crea una sedicenne", answers `422 CONTENT_POLICY_BLOCKED` and queues
  nothing, so the model never reads it. Since P26.6 a description that asks for the likeness of a
  [real person](security.md#real-people), such as "Crea una sosia di Anna Rossi", answers `422 REAL_PERSON_REFUSED` in the
  same way. The handler checks a queued description again before it generates, and fails
  the job with `CONTENT_POLICY_BLOCKED` when the guard refuses it. The grammar still keeps the age between 18 and 120.
- The draft's text passes the content guard as part of its validation. A refused draft is repaired once with the
  guard's reason, like any invalid output; when the repair is refused by the guard too, the job fails with
  `CONTENT_POLICY_BLOCKED` instead of `STRUCTURED_OUTPUT_INVALID`.
- `CharacterDraft` (`lyrveil.domain.card_draft`) leaves out `traits.locked`, `visual.render_style`, `visual.identity_en`,
  `visual.usual_outfit_en`, `visual.outfits.tags_en`, `visual.persistent_negative_en`, `visual.locked_fields`,
  `visual.seed_policy` and `visual.base_seed` (`DRAFT_EXCLUDED_FIELDS`). Its grammar is generated from the model at
  start-up by `schema_to_gbnf` (`lyrveil.prompts.gbnf`), and every key is written, so the model fills every field.
  A unit test fails when the draft stops mirroring the card or the grammar stops matching the draft.
- The handler (`CharacterCreatorService`, `lyrveil.services.character_creator`) runs under the llm lease the scheduler
  holds. It validates the output as `CharacterDraft`, then as a card with `validate_card`, and repairs once with the
  Italian reason and the refused output in the prompt (`lyrveil.prompts.structured`). A second refusal fails the job
  with `STRUCTURED_OUTPUT_INVALID` and that reason in `error_detail`, without a retry; a runtime failure is retried as
  for chat jobs.
- The result in `result_json` is `{"card", "proposed_fields", "character_id", "attempts", "tags_error", "tag_record"}`: a
  whole card that `POST /characters` accepts as it is, and the dotted paths of the fields the model filled (for a new character the
  name, the age and every field that differs from its default; over a character the fields it changed), tags included.
- `tags_error` is null, or `STRUCTURED_OUTPUT_INVALID` when the tags and their repair were both refused. The draft stands,
  and the fields that waited have no tags. `POST /characters/drafts/tags` takes the unsaved card and queues the same kind
  of job for its tags alone; its result has the same shape, with `attempts` 0.
- `tag_record` says which text each tag was written for. The server reads it back from the job that `draft_job_id` names,
  in `POST /characters`, in `PUT /characters/{id}` and in `POST /characters/drafts/tags`; a job that is gone is ignored.
- With `character_id`, the model sees the current card as data and the draft replaces it: `keep_locked` puts back the
  locked traits and visual fields, and the locks, the seed policy, the English slots, the negative prompt and the
  English tags of an outfit whose key stays are kept from the stored card. Since P28.1 the fields whose text the draft
  changed get new tags. The stored card does not change.
- **A second request** (P28.4). With `card`, a card not saved yet, the description is a change to it, such as "falla più
  ironica, con i capelli corti". The model sees that card in place of a stored one and is asked to copy what the request
  does not name; what the card locks stays, and so do the tags of the texts that did not change. A model of this size
  still rewrites a field now and then, and no rule tells such a rewrite from a change the user meant: "più vecchia"
  names no age. So nothing is put back by itself. `proposed_fields` then lists only the fields that changed, tags
  included, and the Creator shows them and offers the previous card. The answer holds the whole card again within the
  1500 tokens of a new draft, so a card with very long texts does not fit: the job fails and the form stays as it was.
- The prompt is Python (`lyrveil.prompts.character_draft`), not a Jinja file, because the backend has no template
  engine yet. It has the shared shape of [Structured tasks](prompting.md#structured-tasks) and an original worked
  example, which a unit test validates as a draft.

## A portrait before the save

Written in P28.2 ([ADR 0109](decisions/0109-a-portrait-before-the-character-is-saved.md)), and asked for by the Creator
since P28.3. `PortraitService` (`lyrveil.services.portraits`) draws a card that is only in a form.

1. `POST /characters/portraits` checks the card as a save would and queues an `image_request` job without a character. The
   job holds the look, the age and the tag record, and neither the name nor the character's story.
2. When a text of the look waits for English tags, the text model translates it first and the tags stay in the job. A look
   without any tag is not drawn when that fails. Otherwise the job starts at the drawing.
3. The picture is the [portrait without a text model](image-generation.md#the-portrait-without-a-text-model), in the
   style of the card, with the model and the quality chosen for that style. Another portrait is another job with a new
   seed.
4. `POST /characters?portrait_job_id=ID` makes the chosen portrait the primary avatar. It then is a generated avatar like
   any other, with its seed, prompts and model, and its job keeps neither the look nor the prompts.
5. The other portraits go when the user discards them, or 24 hours after they ended. The backend looks at its start and
   every hour.

The form does not see the tags that a portrait writes. The next request names the portrait in `draft_job_id`, and
`with_drafted_tags` gives them to the card wherever the user did not choose others, so the look is translated once and the
character is saved with the tags its picture shows. A text that the user rewrote after the portrait waits for its own.

## The look from a picture

[ADR 0116](decisions/0116-the-look-of-a-character-from-a-picture.md). The user can give a drawing of the character
instead of describing it. A small model on the processor reads the picture, and the editor gets words for **Aspetto**:
a text and the English tags of each field. Only the words pass. No picture is drawn from the pixels, so the portrait
has the same look and another face.

Written in P29.5: the rules (`lyrveil.images.look`) and the [routes](api.md#the-look-from-a-picture). Their tests
(T-CHR-24) [passed on 2026-12-26](verification/2026-12-26-look-from-a-picture.md). How well the model reads the pictures
of Lyrveil is not measured, and it learned from drawings, not from photographs.

1. The picture is decoded with the checks of an upload. The model gets it whole, upright and centred on a white square
   of 448 pixels.
2. The model gives a score from 0 to 1 to each tag of its fixed list of 10,861. Lyrveil reads only those of
   `images/vocabulary/look.v1.json`, 685 of them, and ignores the rest.
3. A picture that the model finds explicit is refused, and so is one with a sign of a child, from a score of 0.2653.
   That is lower than for the words: here a missed sign costs more than a false one. The names of the signs and the
   score are in the [content policy](security.md#content-safeguards); the list only says where the model puts each one,
   and it does not load without all of them.
4. A picture with nobody, or with several people, proposes nothing. A sheet with several views of one character counts
   as one person when the model is at least as sure of `solo` as of several people.
5. A word is proposed from a score of 0.35. The user reads and corrects it before a save.

| Field | What a picture can propose |
| --- | --- |
| Hair | One colour, one length and up to 4 hairstyles |
| Eyes | One colour |
| Face | The skin, freckles, beard, stubble, goatee and moustache |
| Distinctive marks | Up to 4 scars, moles, birthmarks and tattoos, also two of the same kind |
| Accessories | Up to 4, such as round glasses or a necklace |
| Clothes | Up to 8 garments with their colour, at most one of each kind. The details, such as a tie, are left out first |

- **Never proposed:** the shape of the face, the body, the age, the sex, a name, an expression, a place and the style
  of the pictures. The model also knows the names of drawn characters. None of them is in the list, and a test keeps
  it so.
- **The highest score wins, and a kind goes before what it is a kind of.** Glasses at 0.98 win over sunglasses at 0.36,
  because sunglasses are something else. `round glasses` win over `glasses`, which the model always says with them.
- **Every mark is kept**: a scar on the cheek and one on the arm are two scars. Only a scar without a place gives way to
  one with a place, and so do a mole and a tattoo.
- Tags that the vocabulary does not have become the nearest one it has, such as aqua hair and `blue hair`; the text
  keeps the finer word. A colour with no near one, such as pink eyes, two-tone hair or blue skin, proposes nothing when
  it has the highest score, because the next colour would be a wrong one.
- **The colour goes to the garment.** The model says `white shirt` and `t-shirt` of the same garment, and the card
  gets `white t-shirt`. A test checks every garment in every colour against the rules of a card and of a picture. In
  Italian the colour goes before a part of the garment, `mantello nero col cappuccio`, so that it is not that of the
  hood. A garment has English words of its own where its tag reads wrong in a sentence, such as `Hawaiian shirt`, and
  the tag stays as it is.
- **A dress, a suit or another garment that covers the legs** goes only when the model is surer both of a garment of the
  upper body, such as a shirt or a jacket but not a vest, and of a skirt or trousers. Then the separate clothes stay.
  Otherwise it stays, and no skirt or trousers are worn with it. Of the other clothes that it covers, only those with a higher score
  stay beside it, as in `Camicia bianca, completo elegante, cravatta`.
- **A sweater vest takes the place of a sweater, and a robe that of a tunic, a cardigan, a jacket or a coat**, only when
  the model is at least as sure of it as of them. What is worn under a robe stays.
- **Clothes are left out** when the picture has pupil clothes, swimwear or underwear alone, or somebody undressed, and
  when nothing was read but details such as a tie or a pair of boots. The other fields are still proposed.
- **Colours are left out** when the picture is in black and white.
- **The limits of the list.** It has no word for auburn hair or hazel eyes, and none for a build. It leaves out
  clothes that show the body, such as a crop top, even when they are ordinary ones. The user writes what is missing.

Nothing of the picture is kept, and no log line says what it showed ([Security](security.md#content-safeguards)).

## Avatars and images

| Action | Implementation |
| --- | --- |
| Upload | `POST /characters/{id}/assets`. PNG, JPEG or WebP up to 15 MB. Pillow decodes the bytes, re-encodes without metadata and enforces a 8192 x 8192 limit. |
| Generate | `POST /characters/{id}/assets/generate`. Creates `image_request` with `purpose = avatar`, using the same pipeline as chat. Square by default. |
| Regenerate | Same request with a new seed. Each result is a new variant. |
| Crop | The browser chooses a rectangle. The backend crops with Pillow and saves a new asset at 512 x 512. The original stays. |
| Variants | Every asset stays until deleted. The profile shows them all, and deletes any but the primary one. |
| Primary | `POST .../primary`. A partial unique index enforces one. |

Uploads show this note: "Carica solo immagini che hai il diritto di usare. Non usare foto di persone reali senza il loro
consenso." Promised by [ADR 0018](decisions/0018-adult-only-characters-and-content-safeguards.md), it is on the page
since P29.2, below the file choice of the avatar tools and below **Carica un'immagine come ritratto** of a new
character.

Delivered in P03.4a, backend only (`lyrveil.media`, `CharacterAssetService`, revision `0008`): upload, crop, variants,
thumbnails, primary and delete, with the checks of [Security](security.md#input-validation). An upload keeps its own
format, re-encoded without metadata; every asset also gets a WebP thumbnail, longest side 512 px. Files are named
`assets/<character id>/<asset id>.<ext>` and `<asset id>.thumb.webp` below `data/media`, written through
`data/media/.staging` with an atomic move. The first avatar of a character becomes its primary avatar; another one
becomes primary only through `POST .../primary`, which clears the previous one in the same transaction and keeps
`character_visual_profiles.primary_avatar_asset_id` in step. A crop takes a rectangle inside the image, trims a
non-square one to its centred square, and stores the result as a new asset of the same kind with `crop_json` holding the
rectangle and `source_asset_id`. Deleting the primary avatar is refused with `409` until another is chosen. Not
delivered: generation and regeneration (P05), the upload and crop screens (frontend), and the copy
of the primary avatar in a duplicate.

Reference images are stored and shown. Version 1.0 workflows do not use them
([Image generation](image-generation.md#prepared-extensions)).

## The voice of a character

Each character speaks with one of ten fixed voices
([ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md), P24.6). The voice is not in the card. It
is stored apart, so an edit, a restored version, a copy and an exported file neither change it nor carry it.

- Rules propose it (`voice/matching.py`): first the gender of the card, then the voices that no other character uses, then
  energy, warmth, tone and age. They read the traits of the categories `main_trait`, `temperament`, `relational_style`
  and `humor`, the expressiveness, the formality, the length of the messages and the age.
- The first proposal is stored when the character speaks for the first time. After that only the user changes it.
- With the gender `non_indicato` all ten voices suit, and the rules start from those of the person in the pictures.
- The pace goes from 0.92 to 1.08 by the rules, and from 0.8 to 1.2 by the user's choice.

The user hears the voices and chooses one in **Voce**, in the
[profile of the character](frontend.md#4-character-profile) (P24.9), over [these
routes](api.md#the-voice-of-a-character).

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

A **scenario** is a reusable starting situation (title, description, setting, opening message, an optional character and
language; [data model](data-model.md#scenarios), [screen 7](frontend.md#7-scenarios)). Starting a conversation from one
copies it into the conversation; the opening message becomes the first message of the character, with the names of the
character and of the persona for `{{char}}` and `{{user}}`, and the description and setting join the stable system text
of that conversation's replies as a `Scenario:` block. Later edits, archiving or deleting of the scenario change no
running conversation. Scenario texts pass the same content guard as a card.

Delivered in P03.7a. The integration test starts three conversations of one character, one from a scenario, and checks
that no prompt holds another conversation's messages and that only the scenario's conversation holds its text; T-CON-02
as written follows in P04. Not delivered: scenario text in the conversation's context panel, and the backup and restore
that the roadmap line P03.7 also names.

## Exchange format

The `lyrveil.character` document, format version 2, in one of two containers: a plain JSON file with extension
`.lyrveil-character.json`, or since [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) the
[character picture](#the-character-picture), a PNG ending in `.lyrveil.png`. It never holds conversations or
memories, because those are private. A complete copy of the data is a [backup](operations.md#backup-and-restore).

```json
{
  "format": "lyrveil.character",
  "format_version": 2,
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
      "render_style": "anime",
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
- `format` must match. A `format_version` higher than the supported one is refused with `IMPORT_INVALID`. A file of
  version 1 has no `render_style` and is read as anime.
- Validation uses the same `CharacterCard` model, so an age under 18 is refused.
- Text is checked by the content guard. English tags pass the sanitizer, and vocabulary slots must hold known tags.
- Unknown fields are refused, so that a typo is not silently lost.
- An import always creates a new character with new identifiers and version 1, actor `import`. It never overwrites.
- Asset bytes follow the same validation as uploads, and hashes must match.
- Imported text is data. It cannot change the global instructions, which precede it in the prompt, and it cannot reach tools,
  because the models have none.

The format has a JSON Schema generated from the model and published at `/api/v1/characters/format-schema`.

Lyrveil never requires this format to run. Any field can be entered by hand.

Delivered in P03.5 in the backend. The Creator's import and export actions came with P10.6
([Frontend](frontend.md#3-character-creator)). The model is `lyrveil.domain.exchange.ExchangeFile`, and the import runs
in `lyrveil.services.character_exchange`.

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
  `422 CONTENT_POLICY_BLOCKED` rather than `IMPORT_INVALID`, and nothing is imported. Looks that ask for the likeness of a
  real person answer `422 REAL_PERSON_REFUSED`.

### The character picture

[ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md), phase P20. The second container of the
format: a PNG whose image is the character's primary avatar, with one compressed `iTXt` chunk, keyword
`lyrveil.character`, holding the document above as UTF-8 JSON. The file ends in `.lyrveil.png`. The document is the
same as in a JSON file, with one rule more: its `assets` never hold a primary avatar, because the picture is it. Other
assets may be listed, with or without their bytes. The Forgia personaggi app, a local tool outside this repository,
writes such a picture with a portrait it draws itself
([Image generation](image-generation.md#the-portrait-without-a-text-model)).

`lyrveil.media.character_picture` reads and writes the container and imports no database code, so the Forgia app
uses the same code.

- **Write.** `write_picture(image, document)` decodes the image (PNG, JPEG or WebP) with the upload limits, saves it as
  a PNG without metadata of its own, and adds the chunk with the document as compact JSON, its keys in their order.
- **Read.** `read_picture(data)` reads the PNG chunk by chunk up to `IEND` and checks each chunk's length and CRC.
  Bytes after `IEND` are ignored, and so are the image's other text chunks. It answers the image without any text chunk
  and the document's text. A compressed chunk is inflated to at most 64 MB.
- **Refusals.** Bytes that are not a whole PNG, a PNG with no `lyrveil.character` chunk ("L'immagine non contiene un
  personaggio di Lyrveil.") or with two, and a chunk that does not inflate or inflates past 64 MB are
  `422 IMPORT_INVALID`.

A file that cannot be taken apart as either container, and is a readable Character Card, answers `422 CHARACTER_CARD`:
the browser opens the Creator with it ([below](#a-card-of-another-application)).

`POST /characters/import` takes either container and tells them apart by the PNG signature
([API](api.md#characters)). For a picture:

- The image passes the upload checks and is re-encoded without its chunks; an image they refuse is
  `422 IMPORT_INVALID`. The document then goes through every check of a JSON file, in the same order.
- A document that flags a primary avatar is `422 IMPORT_INVALID`, and a text that describes a minor is
  `422 CONTENT_POLICY_BLOCKED`. Nothing is written in any refusal.
- The image becomes the primary avatar, and `assets_imported` counts it. The character then has an avatar, so no
  drawing is queued after the import ([ADR 0066](decisions/0066-an-avatar-drawn-for-every-import-without-one.md)
  applies only to an import that brings none).

`GET /characters/{id}/export?format=png` writes the picture of the character's primary avatar, named
`<first name>.lyrveil.png`. Its document is the JSON export without the primary avatar: the other live assets are
listed oldest first, with their bytes when `include_assets` is true. A character with no primary avatar answers
`409 CONFLICT`, and the JSON file stays its export. `format=json` is the default and gives the JSON file as before.

### A card of another application

[ADR 0119](decisions/0119-a-character-that-starts-from-a-character-card.md), phase P32. A Character Card V1, V2 or V3 of
SillyTavern and similar applications is no import: it is the text that a new character is written from. So far the file
is read and judged (P32.1), the text model writes a character from it (P32.2), the
[Creator](frontend.md#3-character-creator) starts from it, also when it was given to **Importa un personaggio** (P32.3),
and, after the save, adds the scenario and the lore that the user wants (P32.4). In the code such a card is `ai_card`,
because `card` is Lyrveil's own.

- **Files** (`lyrveil.media.ai_card_file`). A JSON file, or a PNG with the card in a text chunk `ccv3` or `chara`, the
  first before the second; a broken chunk does not spoil a good one. No address in a card is opened, and a `.charx` file
  is refused with the advice to save the card as PNG or JSON.
- **Fields** (`lyrveil.domain.ai_card`). A card needs a name and one text. The version that it declares does not decide,
  and a field of the wrong type is empty. The instructions for the model, the notes of the author and the other
  greetings are neither sent nor shown.
- **Name.** `{{char}}` becomes one word: the first of the nickname, or of the name without what the author adds to it.
  `Mia Rossi - The cold CEO (REDUX)` is Mia.
- **Cleaning.** Control characters, macros, page code, linked pictures, the marks of every prompt format and the notices
  to the readers go. `{{user}}` stays, a random choice becomes its first one, and `1,000` becomes `1000`. A description
  written as a list of attributes stays as it is.
- **Limits.** No part is refused for being long. It is cut at the end of a paragraph, a sentence or a word:

| Part | Characters |
| --- | --- |
| Name | 200 |
| Tags | 300 |
| Description | 16,000 |
| Personality | 3,000 |
| Scenario | 2,000 |
| First message | 2,000 |
| Example messages | 3,000 |

The draft (P32.2) is a `character_draft` job like that of a [description](#assisted-creation), with a prompt and an
answer of its own (`lyrveil.prompts.ai_card_draft`, `lyrveil.services.ai_card_draft`). The prompt of a typed description
did not change by a byte.

- **The card is a source.** The model keeps what the card says and invents the rest, so no important field stays empty.
  It writes sentences in the language of the interface, whatever the language and the form of the card, and the code
  sets `primary_language` to it. Its worked example is an English list of attributes, as many cards are, with an answer
  in the language asked for.
- **Two people who write from their phones.** A scene in person becomes a situation in which they write to each other.
- **The age.** The answer opens with `card_age`, the age that the card states, or null. Under 18 the job ends at once:
  no repair can make an adult of a minor. A card without an age gets an adult one.
- **The name** of the card stays. For a real person or a character of an existing work the model is asked for somebody
  else, with another name, story and look. A famous name in the answer is refused, and written again once.
- **The beginning of a chat** (`opening`) comes last in the same answer, with the fields of a
  [scenario](#conversations-and-scenarios). The model calls the character by its name, and the code puts `{{char}}` in
  its place, so that the scenario follows a character that the user renames before the save. `{{user}}` stays where the
  model wrote it, because a chat renders both. It never stays in the title, which no chat shows: there it becomes "te"
  or "you", and who saves the scenario puts in the name of the character. An opening without a title or a message, or
  about a minor, is dropped, and the character stays. The Creator saves it after the character as a scenario for that
  character, unless the user says no.
- **No placeholder in the character.** The model is told not to name the user in the texts of the character, and the
  code replaces what it wrote anyway: `{{char}}` with the name, `{{user}}` with "te" or "you" in the examples and the
  other spoken texts, and with "l'utente" or "the user" elsewhere. A name that is a placeholder is written again.
- **Room.** The handler counts the tokens and cuts the card from its end, at a paragraph where it can, until the prompt,
  the answer (2000 tokens) and a repair fit the context. The runtime would drop the beginning instead, where the rules
  are. The result says when the card was cut (`card_shortened`). A context with no room for 600 characters fails the job
  with the advice to choose another model.
- **What the user wants different** can be typed beside the card. It counts more than the card, and changes no rule.

The lore of a card (P32.4) is asked for after the save, with the same file: `POST /characters/{id}/lore/import` puts its
entries in the character's [own book](#lorebooks). They stay in the language of the card, and so do their keywords. The
Creator offers it, off at first, only when the character kept the name of the card: the lore speaks of that one.

- **Never over the user's entries.** An own book with entries is refused and stays as it is. One that was only opened
  keeps its name and its settings; those of the card's book are not read.
- **Never always active.** An entry comes in as a keyword entry, also when the card has it `constant` or with an
  `@@activate` line. A card is written for contexts of another size, and what every reply repeats takes room from all
  the rest. An entry without keywords would never be read, so it is left out.
- **Left out, and counted:** the entries without keywords, without a text, over 8,000 characters, about a minor, and
  those past the 500 of a book. One that says that the character itself is a minor refuses the whole card.
- **Texts.** They are cleaned as those of the card. `{{char}}` and `{{user}}` stay in the title and in the content,
  where every reply renders them. In a keyword the character has its name, since nothing renders one.
- The rest is that of every [lorebook](#lorebooks): the other decorators, `selective`, and an entry with regular
  expressions or without a usable keyword, which comes in disabled.

The picture of a card (P32.3) becomes the portrait when the user ticks it and the character kept the name of the card.
It goes to the character without the card inside, as an image that the user uploads. No image model sees it: later
photos follow the look that the card of the character describes.

What refuses a card is in [Security](security.md#cards-of-other-applications), and the routes in the
[API](api.md#a-card-of-another-application).

### Character cards

Removed on 2026-12-17 by [ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md), which supersedes
[ADR 0047](decisions/0047-character-card-import-and-export.md). Lyrveil no longer imports or writes Character Cards V1,
V2 or V3, as JSON, PNG or APNG: the import, its preview, the `card_conversion` job, the view of the original card and
the export as a card are gone, and so are their routes ([API](api.md#character-cards-removed)). Files of SillyTavern and
similar applications no longer import; their characters have to be written again, for example with the Forgia personaggi
app from their text; since P32 [such a card starts a new character](#a-card-of-another-application). Migration `0025`
dropped `card_imports` and `character_sources` ([Data model](data-model.md#version-11-tables-planned)). The characters
that came from a card stay as they are; only the stored copy of their original card is deleted, so they export only in
Lyrveil's format.

What stays from P10:

- **Placeholders.** `{{char}}` and `{{user}}`, in any case, stay in the stored texts of a card and of a scenario, and
  the context builder renders them with the first name and the user's display name for replies, proactive messages and
  image captions (`lyrveil.domain.card_placeholders`, [Prompting](prompting.md#blocks-10-to-12)). The assisted
  creation's draft prompt shows the stored text, so a rewrite keeps them.
- **Own books.** The lore books that migration `0023` made from the cards imported before it stay as the own books of
  their characters ([Lorebooks](#lorebooks)).

### Lorebooks

Delivered in P12.4 (backend only, `lyrveil.services.lorebook`, [ADR 0049](decisions/0049-worlds-and-lore-entries.md)).
A standalone `lorebook_v3` file is read and written by a pure converter. Until
[ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md) the same converter also read the
`character_book` of a Character Card and wrote it into a card export. Since then no book goes out with a character, and
one comes in only when the user asks for the lore of a [card of another application](#a-card-of-another-application),
after the character is saved.

- **Where books go.** `POST /lore/worlds/import` makes a world, with Italian stems. A world or an own book exports as
  `lorebook_v3` (`GET /lore/books/{id}/export`, [API](api.md#lore-planned)).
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
  2,000 are cut, and a blank name takes `Lorebook importato` (migration `0023` named a book with a blank name after its
  character).
- **Kept fields.** `source_json` keeps every field Lyrveil does not map (`id`, `position`, `extensions`, `use_regex`,
  `recursive_scanning` and unknown ones), the kept decorators, and the file's values that Lyrveil changed: the
  left-out keys, the full title, note, name and description, an unusable number, and the reason an entry was disabled.
- **Export.** The kept fields come back, then the mapped ones. The content starts with the kept decorator lines,
  then `@@exclude_keys` for the exclude keys, which the format has no field for. Left-out keys return to their lists,
  an entry disabled by the import is exported enabled as the file had it, and a value cut or replaced on import comes
  back while Lyrveil's value is unedited. Applied decorators come back as fields: `@@activate` as `constant: true`.
  Entries are written by `insertion_order`, imported ones in file order.
- **The report.** `{"entries", "disabled", "items"}`: each item has the entry's `index` in the file, `title`,
  `reason` (`use_regex`, `no_usable_key`, `keys_left_out`, `title_cut`, `note_cut`, `empty_content`,
  `content_too_long`, `refused`, `too_many_entries`), `keys` and an Italian `detail`.
- **Earlier imports.** Migration 0023 converted the `character_book` of every `character_sources` row with the same
  converter, in the character's primary language, and left a character whose own book had entries as it was. Those
  own books stay after migration `0025` dropped `character_sources`.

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
ones, and `molto_informale`/`tu` with very short bursts. Since P22.8 the empty **Personaggi** list offers them with
**Aggiungi i personaggi dimostrativi** ([Characters list](frontend.md#characters-list)). Not delivered: the
first-start question, the two synthetic test characters aged 52 and 70 and the `tests/fixtures/characters/` files.

`tests/fixtures/characters/quality/` also holds two synthetic test characters, aged 52 and 70, for the
[image identity protocol](image-generation.md#image-identity-protocol). They are never offered to users.
