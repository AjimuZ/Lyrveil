# Data model

Status: accepted (2026-11-01), revised 2026-11-05 for model profiles. Implementation: partial. Delivered: `application_settings` (P01), `generation_jobs` (P02.4), `conversations` with `characters` (P02.5a, revision `0003`), and `messages` with `message_variants` (P02.5b, revision `0004`); the later revisions, up to the generated images (P05.4b, revision `0013`), are described in their "Delivered in" notes below. Reconciled on 2026-11-09: the committed revisions run from `0001` to `0017` (`backend/migrations/versions/`), adding the image proposals (`0014`, P05.5a), the stored lifecycle events (`0015`, P06.5), the scheduled events (`0016`, P07.1) and the notifications (`0017`, P07.5). A table or column described below without a "Delivered" note and absent from those revisions is not delivered.

SQLite is the single database, at `data/db/lyrveil.sqlite3`. Only the backend opens it
([ADR 0004](decisions/0004-single-sqlite-writer.md)).

## Conventions

| Topic | Rule |
| --- | --- |
| Primary keys | `TEXT`, UUIDv7 from an internal helper (`domain/identifiers.py`). They sort in the order in which the backend made them, also within one millisecond, and the queue relies on it for the jobs of one moment. |
| Timestamps | UTC, ISO-8601 text with milliseconds, through a `UtcDateTime` type. Local time is computed only at display and prompt time. |
| Booleans | `BOOLEAN` with `CHECK (col IN (0, 1))`. |
| JSON columns | `TEXT` with `CHECK (json_valid(col))`, suffix `_json`, validated by a Pydantic model at the boundary. |
| Enumerations | `TEXT` with a `CHECK` list. |
| File paths | Relative to `data/`. Absolute paths never enter the database. |
| Tables | Not `STRICT`, because SQLAlchemy's `BOOLEAN` and `DATETIME` names are rejected in strict tables. `CHECK` constraints cover the need. |

### Connection settings

Set on every connection and verified at startup:

```sql
PRAGMA journal_mode = WAL;
PRAGMA synchronous = FULL;       -- a committed message survives power loss
PRAGMA foreign_keys = ON;
PRAGMA busy_timeout = 5000;
PRAGMA wal_autocheckpoint = 1000;
PRAGMA secure_delete = ON;       -- a deleted row leaves zeroes, not text (ADR 0063)
```

At startup the backend also verifies that `journal_mode` really returned `wal` and that
`PRAGMA compile_options` lists `ENABLE_FTS5`. A failure stops the service with
`DB_CAPABILITY_MISSING`. Delivered in P01.3b: the check also creates a temporary `fts5` table, and the Alembic baseline
holds only `application_settings`. The other tables of this document are planned, each in the revision of its phase.

## Relationships

```mermaid
erDiagram
  characters ||--o{ character_versions : "history"
  characters ||--o{ character_traits : "has"
  characters ||--|| character_visual_profiles : "has"
  characters ||--o{ character_assets : "has"
  characters ||--o{ conversations : "talks in"
  conversations ||--|{ conversation_members : "is between"
  characters ||--o{ conversation_members : "takes part in"
  scenarios |o--o{ conversations : "frames"
  conversations ||--o{ messages : "contains"
  messages ||--o{ message_variants : "has"
  messages ||--o{ voice_clips : "sounds"
  characters ||--o{ character_voices : "speaks with"
  characters ||--o{ memories : "remembers"
  conversations |o--o{ memories : "scopes"
  memories ||--o{ memory_revisions : "history"
  memories ||--o{ memory_sources : "from"
  messages ||--o{ memory_sources : "supports"
  conversations ||--o{ episodic_memories : "records"
  conversations ||--o{ conversation_summaries : "checkpoints"
  conversation_members ||--o| relationship_states : "current"
  conversations ||--o{ character_state_history : "log"
  conversations ||--o{ memory_extraction_runs : "runs"
  generation_jobs ||--o| generated_images : "produces"
  messages |o--o{ generated_images : "shows"
  conversations ||--o{ scheduled_events : "plans"
```

## Character tables

### `characters`

The current canonical definition. Only `CharacterService` writes it.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `first_name` | TEXT | NOT NULL, 1 to 80 chars |
| `last_name` | TEXT | NULL |
| `age` | INTEGER | NOT NULL, `CHECK (age >= 18)` |
| `grammatical_gender` | TEXT | NOT NULL, default `non_indicato`, `CHECK (grammatical_gender IN ('femminile', 'maschile', 'non_indicato'))` |
| `narrative_identity`, `biography`, `background`, `setting` | TEXT | NOT NULL, default empty |
| `occupation` | TEXT | NOT NULL, default empty |
| `interests_json` | TEXT | List of strings |
| `primary_language` | TEXT | NOT NULL, default `it` |
| `communication_json` | TEXT | `CommunicationProfile`, see [Character system](character-system.md#card-schema) |
| `current_version_no` | INTEGER | NOT NULL |
| `status` | TEXT | `active`, `archived` |
| `is_demo` | BOOLEAN | Original demo character |
| `archived_at`, `created_at`, `updated_at` | TEXT | Timestamps |

Index: `(status, updated_at DESC)`.

### `character_versions`

Append-only snapshots of the full card. Restoring creates a new version.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK `characters`, RESTRICT |
| `version_no` | INTEGER | NOT NULL, unique with `character_id` |
| `snapshot_json` | TEXT | Identity, traits, communication and visual profile |
| `change_summary` | TEXT | NOT NULL |
| `actor` | TEXT | `user`, `import`, `restore`, `duplicate`, `proposal` |
| `created_at` | TEXT | |

### `character_traits`

Descriptive personality entries. Text is primary. There is no score column.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK, RESTRICT |
| `category` | TEXT | `main_trait`, `value`, `motivation`, `preference`, `flaw`, `fear`, `habit`, `humor`, `temperament`, `relational_style` |
| `description` | TEXT | NOT NULL, up to 500 chars |
| `sort_order` | INTEGER | NOT NULL |
| `locked` | BOOLEAN | Excluded from AI drafts and proposals |
| `created_at`, `updated_at` | TEXT | |

Index: `(character_id, category, sort_order)`.

### `character_visual_profiles`

| Column | Type | Rules |
| --- | --- | --- |
| `character_id` | TEXT | PK, FK, RESTRICT |
| `render_style` | TEXT | `anime` or `realistic`. Default `anime`, `CHECK`, since revision `0030` ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)) |
| `face`, `hair`, `eyes`, `body`, `clothing`, `accessories`, `distinctive_marks`, `art_style` | TEXT | Italian descriptions |
| `subject_tag` | TEXT | `1girl`, `1boy`, `1other` |
| `identity_en_json` | TEXT | `VisualIdentityEn`: the structured English identity used in every image ([ADR 0035](decisions/0035-structured-visual-identity-and-wardrobe.md)) |
| `usual_outfit_en_json` | TEXT | English tags of the usual outfit, up to 12 |
| `outfits_json` | TEXT | Up to 5 named outfits: key, Italian label and description, English tags |
| `persistent_negative_en` | TEXT | Extra negative tags |
| `prompt_source_hash` | TEXT | The tag record ([ADR 0110](decisions/0110-tags-that-follow-the-written-look.md)): a JSON object from each look field to a digest of the text its tags were made for. A difference means that the field waits for a translation. NULL until the first save or translation of a character that was not made from a draft. |
| `locked_fields_json` | TEXT | Field names excluded from automatic rewriting |
| `seed_policy` | TEXT | `random`, `fixed`, `base_offset`: which [seed](image-generation.md#seed) a new picture gets |
| `base_seed` | INTEGER | NULL unless a policy needs it |
| `primary_avatar_asset_id` | TEXT | FK `character_assets`, SET NULL |
| `loras_json` | TEXT | Prepared. Always `[]` in 1.0 |
| `reference_asset_ids_json` | TEXT | Stored, not used by 1.0 workflows |
| `updated_at` | TEXT | |

### `character_assets`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK, RESTRICT |
| `kind` | TEXT | `avatar`, `profile`, `scene`, `variant`, `reference` |
| `source` | TEXT | `upload`, `generated` |
| `generated_image_id` | TEXT | FK `generated_images`, SET NULL |
| `file_path`, `media_type` | TEXT | NOT NULL |
| `width`, `height`, `byte_size` | INTEGER | NOT NULL |
| `sha256` | TEXT | NOT NULL |
| `crop_json` | TEXT | Crop rectangle applied, or NULL |
| `is_primary` | BOOLEAN | One per character among avatars |
| `created_at`, `deleted_at` | TEXT | |

Partial unique index: `(character_id) WHERE is_primary = 1 AND kind = 'avatar' AND deleted_at IS NULL`.

## Conversation tables

### `scenarios`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `title` | TEXT | NOT NULL |
| `description`, `setting`, `opening_message` | TEXT | NOT NULL, default empty |
| `character_id` | TEXT | FK, SET NULL. NULL means usable with any character |
| `language` | TEXT | NULL inherits |
| `status` | TEXT | `active`, `archived` |
| `created_at`, `updated_at` | TEXT | |

Delivered in P03.7a (revision `0009`): the table as above, with `CHECK`s on the title length (1 to 200) and the
status, and the index `(status, updated_at DESC)`. `conversations.scenario_id` stays a plain column, with no foreign
key: SQLite cannot add one without recreating `conversations`, which would drop its search triggers (revision `0005`).
The scenario service clears `scenario_id` itself when it deletes a scenario, which is the documented SET NULL; the
conversation keeps `scenario_snapshot_json`. A conversation started from a scenario stores the snapshot
(`id`, `title`, `description`, `setting`, `opening_message`, `language`), and only that copy reaches its reply prompt.
Since P33.5 the copy of a group also has `character_id`, the member that the story is about
([ADR 0120](decisions/0120-larger-groups.md)).

### `conversations`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK, RESTRICT. In a group, the member at position 0 |
| `scenario_id` | TEXT | FK, SET NULL |
| `scenario_snapshot_json` | TEXT | Copy at creation. Later scenario edits never change a running story. |
| `title` | TEXT | Default: the character's name, or the first names of a group. While it is the default it follows them |
| `language` | TEXT | NULL inherits `characters.primary_language` |
| `status` | TEXT | `active`, `archived`, `deleted` (only rows left by the soft delete before revision `0024`) |
| `pinned_at` | TEXT | NULL when not pinned |
| `shares_memory` | BOOLEAN | Default 0. When 1, this conversation and the others of the same character and persona that have 1 read each other's memories ([ADR 0079](decisions/0079-chats-that-share-their-memories.md)). Nothing is written to the shared scope automatically |
| `debug_mode` | INTEGER | Default 0, `CHECK` 0 or 1. Since revision `0024`: the character goes along with everything the user asks ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)) |
| `voice_replies` | TEXT | Since revision `0031`: `default`, `never`, `mirror` or `sometimes`. `default` follows the setting `voice.replies`. `PATCH /conversations/{id}` writes it since P24.7 |
| `group_reply_mode` | TEXT | Since revision `0033`: `all` or `some`, who answers a message of a group that calls nobody by name. NULL follows the size of the group: `all` with two characters, `some`, two at a time, from three ([ADR 0120](decisions/0120-larger-groups.md)) |
| `group_cross_replies` | INTEGER | Since revision `0033`: 1 when a character of a group answers another one that asks it something, 0 when not. NULL follows the size: no with two, yes from three |
| `next_seq` | INTEGER | NOT NULL, next message number |
| `last_message_at` | TEXT | |
| `last_read_seq` | INTEGER | Unread count basis |
| `last_summarized_seq` | INTEGER | Cursor of the summaries. The one of extraction is of each member since revision `0032` |
| `proactive_json` | TEXT | Settings, see [Scheduler](scheduler.md#per-conversation-settings). NULL until the first change; since P07.7 `ProactiveSettingsService` writes the whole document |
| `created_at`, `updated_at`, `deleted_at` | TEXT | |

Indexes: `(status, pinned_at, last_message_at DESC)`, `(character_id, status)`.

Delivered in revision `0003` (P02.5a) with `CHECK` lists, `json_valid` on the JSON columns and the two indexes.
`scenario_id` is a plain column (see `scenarios` above for why it stays one). `characters` has all its columns but none of its child
tables yet (P03.1a). The list orders pinned chats first (newest pin first), then by `last_message_at`, or
`created_at` while a chat has no message. Restoring a deleted conversation sets `active`, because the status before
the delete is not stored. The delete also cancels the conversation's `pending` scheduled events (P07.1). (Update,
P16.1: a delete removes the conversation and everything that belongs to it at once, its scheduled events included,
and nothing restores it; see [ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md).)

### `conversation_members`

The characters of a chat and those that left it, one row each, one-to-one chats included
([ADR 0090](decisions/0090-group-conversations.md), [ADR 0120](decisions/0120-larger-groups.md)). Revision `0032`
(P23.3), with `joined_seq` and `left_seq` since `0033` (P33.1).

| Column | Type | Rules |
| --- | --- | --- |
| `conversation_id` | TEXT | PK, FK, CASCADE |
| `character_id` | TEXT | PK, FK, RESTRICT |
| `position` | INTEGER | From 0, unique in the chat. 0 is `conversations.character_id`. Nobody else takes the place of one that left. How many characters a group can have is a rule of the application, `MAX_MEMBERS` |
| `last_extracted_seq` | INTEGER | Up to which message extraction has read the chat for this member. Default 0; the same as `joined_seq` when the member comes later |
| `joined_seq` | INTEGER | Number of the last message written before the member came. 0, the default, for one that is there from the start |
| `left_seq` | INTEGER | Number of the last message written before the member left, not below `joined_seq`. NULL while it is in the chat. It goes back when that message is written again (`leave_before`) |

Index: `(character_id)`. The trigger `conversations_first_member` writes the row at position 0 with the chat, so no chat
is ever without it. The row of a member that left stays while the chat exists, because its messages and its memories are
still its own. It is a member again only while nothing was written since it left, and `left_seq` is then NULL again. One
that left without having been there for any message has no row, unless something of it is in the chat, such as a memory
that the user wrote for it: a character added by mistake is tied to nothing, and it can come at any time.
Whoever asks who is in a chat reads the rows without `left_seq`; the deletion of a character counts and deletes the
groups that it left too, because its messages are in them.

### `messages`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `conversation_id` | TEXT | FK, RESTRICT |
| `seq` | INTEGER | NOT NULL, unique with `conversation_id` |
| `client_message_id` | TEXT | NULL, unique with `conversation_id`. Makes sending idempotent. |
| `author` | TEXT | `user`, `character`, `system` |
| `character_id` | TEXT | FK, RESTRICT. The member that wrote a message of a character, NULL for the user and the system. Since revision `0032` |
| `kind` | TEXT | `text`, `image`, `mixed`, `notice` |
| `status` | TEXT | `queued`, `streaming`, `complete`, `failed`, `interrupted` |
| `read_state` | TEXT | `sent`, `read`. Simulated, user messages only |
| `active_variant_id` | TEXT | FK `message_variants`, SET NULL |
| `content` | TEXT | Copy of the active variant's text, for the list and FTS |
| `token_count` | INTEGER | NULL until counted |
| `tokenizer_id` | TEXT | Text profile whose tokenizer produced `token_count`. A different active profile makes the count stale |
| `scheduled_event_id` | TEXT | NULL. Set on proactive messages; a plain column, not a key |
| `edited_at`, `deleted_at`, `created_at` | TEXT | |

Index: `(conversation_id, seq)`, partial `(conversation_id, seq) WHERE deleted_at IS NULL`.

Delivered in revision `0004` (P02.5b) with `CHECK` lists, the unique `(conversation_id, seq)` that also serves as the
first index, and a partial unique index on `(conversation_id, client_message_id)` for non-null values.
`scheduled_event_id` is a plain column that the proactive message stage (P07.2) fills in the same transaction that ends
the event `delivered`; it has no key, because SQLite adds one only by rebuilding `messages` (like `image_id`), and the
service keeps it valid. `active_variant_id` has no key, because the
variant table points back at the message; the service keeps it valid. `read_state` is NULL for messages that are not
the user's. `seq` is taken from `conversations.next_seq` in the same write transaction as the insert and is never
reused, so a deleted message leaves a gap. A send writes a user message and a reply placeholder with consecutive
numbers: the user's is `complete`; the character's is `queued`, with empty `content` and one `streaming` variant that
its `chat_reply` job fills (`payload` holds `variant_id`). The job's `idempotency_key` is `chat_reply:<reply id>`
(before P25.9 it ended with the user message's id) and its `message_id` the reply's. Since P25.9 a send that finds a
reply with no text shown moves it to the next number and gives its number to the new user message
([ADR 0100](decisions/0100-several-messages-in-a-row-get-one-reply.md)); nothing else changes a `seq`. Deleting only
sets `deleted_at`; the message and its variants stay.

### `message_variants`

Every text or image version of a message. A user edit and a regeneration each add one.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `message_id` | TEXT | FK, RESTRICT |
| `variant_no` | INTEGER | NOT NULL, unique with `message_id` |
| `content` | TEXT | NOT NULL, default empty |
| `content_hash` | TEXT | NOT NULL. Basis for idempotency and invalidation |
| `image_id` | TEXT | FK `generated_images`, SET NULL |
| `source` | TEXT | `user`, `generated`, `edited` |
| `status` | TEXT | `streaming`, `complete`, `failed`, `interrupted` |
| `generation_params_json` | TEXT | How a generated reply was made: loaded model, template family, sampler values, window, tokens, times, the direction it was asked with and why a member of a group wrote it. NULL for user text |
| `checks_json` | TEXT | Normalizer rules and reply checks that fired, with counts, and the number of corrective generations. NULL for user text |
| `prompt_assembly_id` | TEXT | FK, SET NULL |
| `created_at` | TEXT | |

Delivered in revision `0004` (P02.5b) with `CHECK` lists and `json_valid` on the two JSON columns. `image_id` and
`prompt_assembly_id` are plain columns until their tables exist (`prompt_assembly_id` stays one after revision `0012`,
which the code keeps in step). A regeneration inserts a `generated` variant with
status `streaming` and empty text, makes it the message's active variant and queues `chat_regenerate` with its id under
the key `chat_regenerate:<variant id>`; the older variants stay selectable. An edit inserts an `edited` variant that is
already `complete`. The keys from `generation_jobs` to `conversations`, `characters` and `messages` are still plain
columns: the batch rebuild of the job table is not part of this revision.

Since P02.5c the reply job writes the variant its payload names, never a new one
([Streaming persistence](backend.md#streaming-persistence)). A run sets the message `streaming` with empty text, then
writes the text to the variant and the message when it shows the first piece, every 2 seconds and at the end, with
`content_hash` recomputed each time. A finished run sets both `complete` (`interrupted` when the runtime reports the
generation aborted). A failure
that will be retried puts the message back to `queued` with empty text and leaves the variant `streaming`; a final
failure sets both `failed` and keeps the text streamed so far. At startup every message still `streaming` becomes
`interrupted` with its active variant, and keeps its text. Since P24.7 a voice message that has no text yet goes back to
`queued` instead, while its job has an attempt left.

Since P25.12 a finished run writes `generation_params_json` in the transaction that stores the reply
(`lyrveil.services.generation_record`):

| Key | Meaning |
| --- | --- |
| `model`, `template` | The model the runtime had loaded, by the name of its file, and the prompt format |
| `context_limit`, `max_length` | The window and the most tokens the reply could take |
| `sampler` | The sampler values that were sent, by their name in the request |
| `prompt_tokens`, `reply_tokens` | Tokens read, and tokens the model wrote before the normalizer. `reply_tokens` is null when the runtime did not count them |
| `generations` | This generation and the ones a reply check discarded |
| `wait_ms` | From the queuing of the job to its run: the queue, a change of mode, the load of the model and any failed run |
| `prompt_ms`, `writing_ms` | From the request to the first token, and from there to the end |
| `total_ms` | The whole run, discarded generations included |
| `direction` | Since P25.13, only for a version asked with a direction: `{"choice": "shorter"}` or `{"text": "..."}` ([ADR 0101](decisions/0101-a-new-version-of-a-reply-can-have-a-direction.md)) |
| `voice` | Since P24.7, only for a reply that is a voice message, always `true` ([ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). A run writes it as it starts, so the chat list and the next start read it there |
| `turn` | Since P33.2, only in a group: `user` when the user made that character speak, also when a text had already called it and it still waited, and `member` when another one asked it something. It is written with the placeholder, or on the reply that waits. `note` marks a reply that waits for a voice note without its transcript, and goes when the transcript is there ([ADR 0120](decisions/0120-larger-groups.md)) |
| `chosen_after` | Since P33.3, beside a `turn` of `user`, only while the reply waits for a voice note: the `seq` of the user's newest message when the user made that character speak. The words of a note sent before the choice call others as if nobody waited. It goes when the transcript is there |

It holds names and numbers, never a word of the chat: the stop sequences are left out, because one names the user. The
text of a direction is the one exception. It is written with the variant when the version is asked for, because the run
reads it there, so a version that did not finish has that key alone. Any other
reply that did not finish, an edited text, a message the character writes first and the caption of a photo have none.
**Diagnostica** shows it without the direction ([API](api.md#messages)).

Since P04.8a the stored text of a generated reply is the normalized one, and a finished run writes `checks_json` as
`{"normalizer": {...}}`, the count of each normalizer rule that fired
([Delivered in P04.8a](consistency-engine.md#delivered-in-p048a)). Since P04.8b it is
`{"normalizer": {...}, "checks": {...}, "restarts": [...], "regenerations": N}`: the reply checks that fired on the
delivered text with their counts, the check that discarded each earlier generation, and their number
([Delivered in P04.8b](consistency-engine.md#delivered-in-p048b)). A reply that a check ended `failed` (V1 twice, V4)
records the same; any other failed run leaves it NULL. The `checks` of the last replies are what the adaptive notes
are derived from.

### `voice_clips`

The sound of a voice message ([ADR 0094](decisions/0094-voice-notes-in-the-chat.md)). The message is a text message whose
`content` is the transcript, or the reply as written.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK. The sound is at `/media/voice/{id}` |
| `job_id` | TEXT | FK, SET NULL. The newest job made for the clip. An older one that ends late changes nothing |
| `message_id`, `variant_id` | TEXT | FKs, RESTRICT. A recorded clip shows with every version of its message, a spoken one only with the version it speaks |
| `conversation_id`, `character_id` | TEXT | FKs, RESTRICT |
| `source` | TEXT | `recorded` by the user, or `synthesized` for a message of the character (P24.7) |
| `status` | TEXT | `queued`, `ready`, `failed`: the state of the transcript of a recorded clip, or of the sound of a spoken one |
| `file_path` | TEXT | `voice/YYYY/MM/<id>.wav` below the media root. `CHECK`: a recorded clip and a ready one always have it |
| `byte_size`, `sha256`, `duration_ms` | INTEGER, TEXT, INTEGER | Of the file |
| `waveform_json` | TEXT | 64 peaks from 0 to 100, each against the loudest of the recording |
| `truncated` | INTEGER | 1 when the transcript lacks some of the recording |
| `error_code` | TEXT | Why it failed ([Voice messages](api.md#voice-messages)). NULL otherwise |
| `spoken_text`, `language`, `voice`, `engine`, `model_sha256`, `params_json` | TEXT | Only for a spoken clip (P24.7), written when its sound is asked for: the words to say, the voice, the model, and `{"speed", "steps", "seed"}` |
| `created_at`, `updated_at`, `deleted_at` | TEXT | |

Unique: one recorded clip for each message, and one live spoken clip for each version. Indexes on `message_id`,
`conversation_id` and `character_id`. Revision `0031` (P24.4).

### `character_voices`

The voice a character speaks with. Append-only, like `character_versions`: the current voice is the row with the highest
`version_no`, and a trigger refuses every update. A character without a row has not spoken yet. The first row comes with
its first spoken message or with the user's first choice, and later ones only with a choice of the user
([ADR 0095](decisions/0095-one-voice-for-each-character-and-replies-by-voice.md)). Revision `0031` creates the table, and
since P24.6 `persistence/character_voices.py` writes it.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK, RESTRICT |
| `version_no` | INTEGER | Unique with `character_id`, from 1 |
| `voice`, `engine`, `model_sha256` | TEXT | The voice, one of `F1` to `F5` and `M1` to `M5`, and the model it was chosen for: its id in the catalog and one hash over all its files |
| `speed`, `steps`, `seed` | REAL, INTEGER, INTEGER | What the model is asked with. The seed comes from the id of the character |
| `chosen_by` | TEXT | `rules` or `user` |
| `created_at` | TEXT | |

## Memory tables

See [Memory engine](memory-engine.md) for behavior.

### `memories`

Layers B (shared) and C (conversation).

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK, RESTRICT |
| `scope` | TEXT | `conversation`, `shared` |
| `conversation_id` | TEXT | FK, RESTRICT. `CHECK ((scope = 'conversation') = (conversation_id IS NOT NULL))` |
| `origin_conversation_id` | TEXT | FK, SET NULL. Provenance of shared memories |
| `kind` | TEXT | `user_fact`, `user_preference`, `character_fact`, `narrative_event`, `promise`, `decision`, `open_thread`, `boundary`, `identity_candidate` |
| `content` | TEXT | NOT NULL, up to 280 chars |
| `subject_key` | TEXT | Normalized, for example `user.employer`. NULL for free text |
| `value_text` | TEXT | Normalized value of the subject |
| `provenance` | TEXT | `stated`, `inferred`, `fictional`, `user_confirmed` |
| `durability` | TEXT | `lasting`, `temporary` |
| `status` | TEXT | `active`, `uncertain`, `superseded`, `contradicted`, `expired`, `invalidated` |
| `importance` | INTEGER | 1 to 5 |
| `confidence` | REAL | 0 to 1 |
| `locked` | BOOLEAN | Automation cannot change it |
| `needs_review` | BOOLEAN | A locked memory lost its source |
| `valid_from`, `valid_to`, `expires_at` | TEXT | Temporal validity |
| `superseded_by_id` | TEXT | FK `memories`, SET NULL |
| `conflict_group_id` | TEXT | Groups uncertain conflicting memories |
| `version` | INTEGER | NOT NULL, starts at 1 |
| `fingerprint` | TEXT | Hash of normalized content |
| `language` | TEXT | NOT NULL |
| `last_used_at` | TEXT | Last time it entered a prompt |
| `use_count` | INTEGER | NOT NULL, default 0 |
| `created_at`, `updated_at` | TEXT | |

Indexes:

- `(character_id, scope, conversation_id, status)`
- `(character_id, conversation_id, subject_key) WHERE subject_key IS NOT NULL`
- Unique: `(character_id, ifnull(conversation_id, 'shared'), fingerprint) WHERE status IN ('active', 'uncertain')`

### `memory_revisions`

Append-only. One row per earlier version.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `memory_id` | TEXT | FK, CASCADE (a purge of the parent only) |
| `version` | INTEGER | Unique with `memory_id` |
| `snapshot_json` | TEXT | Full row before the change |
| `actor` | TEXT | `extraction`, `user`, `consistency` |
| `reason` | TEXT | NOT NULL |
| `run_id` | TEXT | FK `memory_extraction_runs`, SET NULL |
| `created_at` | TEXT | |

### `memory_sources`

| Column | Type | Rules |
| --- | --- | --- |
| `memory_id` | TEXT | PK part, FK, CASCADE (purge only) |
| `message_id` | TEXT | PK part, FK, RESTRICT |
| `variant_id` | TEXT | PK part, FK, RESTRICT |
| `content_hash` | TEXT | Hash of the source text at extraction time |

Index: `(message_id)`, to find what a message edit affects.

### `memory_tombstones`

Blocks recreating a memory the user deleted, said was not true in a contradiction (P21.7), or applied to the card
(P21.8).

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK, RESTRICT |
| `conversation_id` | TEXT | FK, SET NULL |
| `fingerprint`, `subject_key`, `value_hash` | TEXT | Hashes and keys only. No original text is kept |
| `source_hashes_json` | TEXT | Hashes of the source messages |
| `source_max_seq` | INTEGER | Newest source message |
| `created_at` | TEXT | |

Index: `(character_id, conversation_id, fingerprint)`.

### `memory_extraction_runs`

Idempotency key and audit of each analysis.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `conversation_id` | TEXT | FK, RESTRICT |
| `character_id` | TEXT | FK, RESTRICT. The member for which the window was read, since revision `0032`. NULL is not written |
| `from_seq`, `to_seq` | INTEGER | Window |
| `window_hash` | TEXT | Hash of the active variants in the window. For a member after the first it covers the member too, so that each has its own run |
| `prompt_version`, `schema_version` | TEXT | |
| `status` | TEXT | `running`, `completed`, `failed`, `superseded` |
| `attempt` | INTEGER | |
| `raw_output` | TEXT | Local only, deleted after 30 days |
| `error_code` | TEXT | |
| `created_at`, `finished_at` | TEXT | |

Unique: `(conversation_id, window_hash, prompt_version, schema_version)`.

### `episodic_memories`

Layer D.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK, RESTRICT |
| `conversation_id` | TEXT | FK, RESTRICT |
| `title` | TEXT | NOT NULL, up to 120 chars |
| `description` | TEXT | NOT NULL, up to 600 chars |
| `occurred_at` | TEXT | NOT NULL |
| `participants_json` | TEXT | Names involved |
| `importance` | INTEGER | 1 to 5 |
| `status` | TEXT | `active`, `invalidated` |
| `locked` | BOOLEAN | |
| `fingerprint` | TEXT | Unique with `conversation_id` while active |
| `created_at`, `updated_at` | TEXT | |

Related tables:

- `episodic_sources`: `episode_id`, `message_id`, `variant_id`, `content_hash`.
- `episode_links`: `from_episode_id`, `to_episode_id`, `relation` (`causes`, `follows`, `related`).

### `conversation_summaries`

Versioned checkpoints.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `conversation_id` | TEXT | FK, RESTRICT |
| `level` | INTEGER | 0 for a message range, 1 and above for rollups |
| `from_seq`, `to_seq` | INTEGER | Range covered |
| `version` | INTEGER | Grows on re-summarization of the same range |
| `status` | TEXT | `active`, `superseded`, `invalidated` |
| `content_json` | TEXT | `events`, `decisions`, `relationship_changes`, `unresolved`, `key_facts`, `source_seqs` |
| `text` | TEXT | Compact prose used in the prompt |
| `source_hash` | TEXT | Hash of the covered variants |
| `prompt_version` | TEXT | |
| `token_count` | INTEGER | |
| `created_at` | TEXT | |

Unique: `(conversation_id, level, from_seq, to_seq, version)`. Partial index on `status = 'active'`.

### `relationship_states`

Layer E and the Character State Manager's current state. One row for each member of a conversation.

| Column | Type | Rules |
| --- | --- | --- |
| `conversation_id` | TEXT | PK, FK, RESTRICT |
| `character_id` | TEXT | PK, FK, RESTRICT. Since revision `0032` |
| `familiarity`, `trust`, `confidence`, `tension` | INTEGER | 0 to 100. Internal support |
| `narrative` | TEXT | Description of the relationship. Primary |
| `expectations`, `boundaries` | TEXT | Stated by the user or established in the story |
| `emotional_state` | TEXT | Contextual, descriptive |
| `current_topic` | TEXT | Always NULL: the topic is read from `memory_extraction_runs.raw_output` (P25.6) |
| `open_threads_json`, `goals_json`, `recent_event_ids_json`, `narrative_changes_json` | TEXT | Lists |
| `last_history_id` | TEXT | FK, SET NULL |
| `updated_at` | TEXT | |

### `character_state_history`

Append-only log. The current state is a replay of its applied rows.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `conversation_id` | TEXT | FK, RESTRICT |
| `character_id` | TEXT | FK, RESTRICT |
| `event_kind` | TEXT | `relationship_change`, `emotion_change`, `thread_opened`, `thread_closed`, `goal_change`, `narrative_change`, `user_correction` |
| `dimension` | TEXT | `familiarity`, `trust`, `confidence`, `tension`, or NULL |
| `delta` | INTEGER | NULL for text-only events |
| `value_before`, `value_after` | TEXT | |
| `reason` | TEXT | NOT NULL |
| `source_message_ids_json` | TEXT | NOT NULL. Empty only for `user_correction` |
| `run_id` | TEXT | FK, SET NULL |
| `status` | TEXT | `applied`, `invalidated` |
| `created_at` | TEXT | |

Index: `(conversation_id, created_at)`.

### `prompt_assemblies`

Diagnostic record of a reply. The chat reads only its memories, for **Perché questa risposta** (P25.15).

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `conversation_id`, `message_id`, `variant_id` | TEXT | FKs, SET NULL except conversation |
| `blocks_json` | TEXT | Tokens per block, including the anchor, and the active corrective notes |
| `memory_refs_json` | TEXT | Memory IDs, their chat (`conversation_id`, since P21.6), their `place` (since P25.4), if they brought the user's words (`quoted`, since P25.5), scores and score parts |
| `summary_ids_json` | TEXT | Summaries used |
| `token_total`, `context_limit` | INTEGER | |
| `prompt_text` | TEXT | Stored only while diagnostic mode is on. Cleared when a chat whose memories it holds is deleted |
| `created_at` | TEXT | |

Retention: the newest 200 per conversation.

## Generation tables

### `generated_images`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `job_id` | TEXT | FK, SET NULL, unique. Makes persistence idempotent |
| `message_id`, `conversation_id` | TEXT | FKs, SET NULL. The image stays in the gallery |
| `character_id` | TEXT | FK, RESTRICT |
| `purpose` | TEXT | `chat`, `avatar`, `profile`, `scene`, `variant` |
| `render_style` | TEXT | `anime` or `realistic`: the style it was drawn in. Default `anime`, `CHECK`, since revision `0030` ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)) |
| `file_path`, `thumb_path`, `media_type` | TEXT | |
| `width`, `height`, `byte_size` | INTEGER | |
| `sha256` | TEXT | Of the original file |
| `user_request` | TEXT | Original request text |
| `scene_json` | TEXT | The validated `ImageScene`, or the fallback scene; the chat's next photo starts from it (ADR 0070), and the replies read its place and clothes (ADR 0083) |
| `aspect` | TEXT | `square`, `portrait`, `landscape`, `tall`, `wide`. The size actually used, after `auto` |
| `outfit_key` | TEXT | The outfit that was drawn: `usual`, a named outfit key, `scene`, or `none` for a photo that does not show the character's clothes (ADR 0071) |
| `prompt_positive`, `prompt_negative` | TEXT | Final prompts |
| `seed`, `steps` | INTEGER | |
| `cfg` | REAL | |
| `sampler`, `scheduler` | TEXT | |
| `clip_skip` | INTEGER | |
| `checkpoint_file`, `checkpoint_sha256`, `model_version` | TEXT | For a model in several files, those of its diffusion model, with the folder of the profile: `anima-aesthetic-v1.1/anima-aesthetic-v1.1.safetensors` |
| `profile_id` | TEXT | Image profile used, for example `noobai-xl-1.1`, or `custom-<12 hex>` |
| `quality_preset` | TEXT | `alta` or `rapida`, the preset that produced the file after any fallback |
| `hires_denoise`, `hires_scale` | REAL | NULL for **Rapida**, and for a model that draws in one pass |
| `hires_steps` | INTEGER | The same |
| `workflow_id` | TEXT | Template name and version. It also tells which architecture drew the picture |
| `workflow_json` | TEXT | Exact submitted workflow |
| `comfyui_version` | TEXT | |
| `created_at`, `deleted_at` | TEXT | |

Indexes: `(character_id, created_at DESC)`, `(conversation_id, created_at DESC)`.

Delivered in revision `0013` (P05.4b) with `CHECK` lists for `purpose`, `aspect` and `quality_preset`, `json_valid` on
`scene_json` and `workflow_json`, the unique index on `job_id`, an index on `message_id`, and every column above as
`NOT NULL` except the checkpoint hash, `model_version`, `comfyui_version`, the three `hires_*` columns and `deleted_at`.
`model_version` stays NULL until the settings store knows it; `checkpoint_sha256` is filled since P22.2, from the catalog
or the custom registration. The id and both file names derive from the job id
(`images/YYYY/MM/<id>.png`, `thumbs/YYYY/MM/<id>.webp`), so a persist that restarts overwrites the same files and the
unique `job_id` makes the insert a no-op. `message_variants.image_id` and `character_assets.generated_image_id` stay plain
columns; the persistence layer sets the first. A character purge deletes its image rows, and the service removes their
files after the commit.

### `generation_jobs`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `kind` | TEXT | See [job kinds](gpu-orchestration.md#job-kinds-and-priorities) |
| `status` | TEXT | `queued`, `running`, `completed`, `failed`, `cancelled` |
| `stage` | TEXT | Kind-specific step |
| `required_mode` | TEXT | `llm`, `image`, `none` |
| `priority` | INTEGER | Lower runs first |
| `conversation_id`, `character_id`, `message_id` | TEXT | FKs, SET NULL |
| `payload_json`, `result_json` | TEXT | Versioned Pydantic models |
| `attempt`, `max_attempts` | INTEGER | |
| `not_before` | TEXT | Retry backoff |
| `lease_id`, `genkey` | TEXT | Current lease and abort key |
| `idempotency_key` | TEXT | Unique when not NULL |
| `error_code`, `error_detail` | TEXT | No private text in `error_detail` |
| `cancel_requested_at`, `created_at`, `started_at`, `finished_at` | TEXT | |

Index: `(status, required_mode, priority, created_at)`.

Delivered in revision `0002` (P02.4), with `CHECK` lists on `kind`, `status` and `required_mode`, `json_valid` on both
JSON columns, and a partial unique index on `idempotency_key`. The three foreign keys are plain columns until the
revision that creates `conversations`, `characters` and `messages` adds them. `stage` names the step that runs next,
and `attempt` counts the runs of that stage ([Job queue](backend.md#job-queue)). Revision `0019` added
`card_conversion` to the `kind` `CHECK`, and revision `0025` took it out again
([ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md)). Revision `0031` added
`voice_transcription` and `voice_synthesis`, and revision `0034` added `story_draft`, so `kind` holds the kinds of
[Job kinds and priorities](gpu-orchestration.md#job-kinds-and-priorities).

The portrait of a card that is not saved yet is an `image_request` row with no `character_id` and `purpose: portrait` in its
payload ([ADR 0109](decisions/0109-a-portrait-before-the-character-is-saved.md)). Saving the character sets the
`character_id` and empties the payload. A portrait that nobody keeps is deleted 24 hours after `finished_at`.

A `story_draft` row holds the user's description in its payload, for a scenario also the texts of the form, and the
proposed world or scenario in `result_json` ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)). It points at
no world and no scenario; `character_id` is the character that a scenario is for. It is deleted 24 hours after
`finished_at`, saved or not.

### `model_lifecycle_events`

Written by the backend from the orchestrator's event stream.

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `boot_id` | TEXT | Orchestrator process identity |
| `seq` | INTEGER | Unique with `boot_id` |
| `from_state`, `to_state` | TEXT | |
| `reason` | TEXT | Short code |
| `code` | TEXT | The failure that caused the event, NULL otherwise |
| `job_id` | TEXT | Plain text, no FK, so pruning stays independent |
| `vram_total_mib`, `vram_used_mib` | INTEGER | NULL when NVML is unavailable |
| `detail_json` | TEXT | |
| `occurred_at` | TEXT | |

Retention: the newest 50,000 rows.

Delivered in revision `0015` (P06.5), written by `LifecycleEventRecorder`
([Monitoring and logs](gpu-orchestration.md#monitoring-and-logs)). `code` was added to the documented columns, because
an event's `reason` is the orchestrator's short phrase and its error code is separate. `(boot_id, seq)` has a unique
constraint, `seq` a `CHECK` of at least 1 and `detail_json` `json_valid`; the index `(occurred_at, seq)` serves the read
cursor and the retention, which keeps the newest rows by `occurred_at`, then `seq`. `reason` holds the orchestrator's
phrase, such as `release verified`. `detail_json` is the event's `details`, numbers only. `vram_used_mib` is the
memory in use that a load or a release reports (`used_after_mib`), NULL for other events, and `vram_total_mib` is
always NULL for now, because no event carries the card's total.

### `image_proposals`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `conversation_id`, `message_id` | TEXT | FKs |
| `scene_json`, `reason` | TEXT | Validated output of the proposal step |
| `status` | TEXT | `pending`, `accepted`, `rejected`, `expired` |
| `job_id` | TEXT | FK, SET NULL |
| `created_at`, `decided_at` | TEXT | |

Delivered in revision `0014` (P05.5a). The keys to `conversations` and `messages` are RESTRICT, like the other tables
(`characters.purge` deletes the proposals first), and `status` has a `CHECK` list. A `CHECK` ties the status to
`decided_at`: a row is `pending` exactly while `decided_at` is NULL. `scene_json` holds the validated
`ImageProposalResult` and `reason` repeats its reason; the API shows the scene text. A proposal expires 24 hours after
`created_at`, which no column records: `accept`, `reject`, the trigger of the next question (`queue_proposal_if_due`)
and the read of the waiting one compare the time. Since P30 ([ADR
0117](decisions/0117-a-photo-that-the-character-offers.md)) a `pending` row also becomes `expired` when the message of
`message_id`, or an earlier one of the chat, changes
([Invalidation](memory-engine.md#invalidation-after-message-changes)) or the user asks for another photo, and a message
that asks to send the photo makes it `accepted` with its `image_request` job. The rows of the `image_proposal` jobs in
`generation_jobs` count with these for the pause between two questions, since a model that answers no leaves no
proposal. Indexes: `(conversation_id, created_at)` and `(status, created_at)`.

## Scheduling and settings

### `scheduled_events`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `conversation_id`, `character_id` | TEXT | FKs, RESTRICT |
| `kind` | TEXT | `scheduled_message`, `inactivity_check`, `follow_up`, `contextual_initiative` |
| `status` | TEXT | `pending`, `running`, `delivered`, `skipped`, `missed`, `cancelled`, `failed` |
| `due_at` | TEXT | NOT NULL |
| `recurrence_json` | TEXT | NULL, or a rule from [Scheduler](scheduler.md) |
| `note` | TEXT | The user's instruction, or the reason for a follow-up |
| `missed_policy` | TEXT | `skip`, `deliver_once`, `next_window` |
| `created_by` | TEXT | `user`, `scheduler` |
| `job_id`, `message_id` | TEXT | FKs, SET NULL |
| `outcome_reason` | TEXT | |
| `created_at`, `updated_at` | TEXT | |

Indexes: `(status, due_at)` and `(conversation_id, kind, status)`.

Delivered in revision `0016` (P07.1) with `CHECK` lists and `json_valid` on `recurrence_json`. `job_id` keeps its key
(SET NULL); `message_id` is a plain column until the generation stage (P07.2) writes messages. A message counts against
the limits from the moment its event is `running` (`updated_at` is that moment) and stays counted as `delivered`.
Deleting a conversation deletes its events, whatever their status (P16.1; until then the delete set its `pending`
events to `cancelled`, `outcome_reason` `conversation_deleted`); purging a character deletes its events. Since P07.7 a
switch-off, and archiving a chat or its character, deletes the `pending` events that `scheduler` created
([ADR 0086](decisions/0086-proactive-settings-in-the-api-and-the-screens.md)). Since P07.8 a `pending` `inactivity_check`
older than the chat's `last_message_at` ends `cancelled`, `outcome_reason` `silence_ended`.

### `notifications`

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `kind` | TEXT | `proactive_message`, `image_ready`, `job_failed`, `memory_conflict`, `missed_events` |
| `conversation_id`, `message_id` | TEXT | FKs, SET NULL |
| `title`, `body` | TEXT | Italian by default |
| `read_at`, `created_at` | TEXT | |

Delivered in revision `0017` (P07.3) with a `CHECK` list on `kind` and the indexes `(created_at)` and
`(read_at, created_at)`. The keys to `conversations` and `messages` are SET NULL, so deleting either keeps the notice.
Two kinds are written so far (`persistence/notifications.py`). `missed_events` comes from the scheduler's startup step:
`title` and `body` are Italian, the count is in the body, and `conversation_id` and `message_id` are NULL.
`proactive_message` comes from the delivery of a proactive message (P07.5), in the transaction that stores the message:
`title` is the character's first name, `body` the first 140 characters of the message, and both keys are set. The
service (`services/notifications.py`), the routes and the `notification.created` event are P07.5's; reading sets
`read_at` once and never clears it.

### `application_settings`

| Column | Type | Rules |
| --- | --- | --- |
| `key` | TEXT | PK. Keys in [Configuration](configuration.md#application-settings) |
| `value_json` | TEXT | Validated against the settings model |
| `updated_at` | TEXT | |

## Version 1.1 tables (planned)

Not built, except the P10 tables of revision `0018`, which revision `0025` dropped, the P11 persona table and columns
of revision `0020`, and the P12 lore tables of revision `0021`. Each phase adds its tables in a new Alembic revision
after `0017`. Columns added to `conversations`, `scenarios` and `memories` stay plain columns, with no foreign key:
SQLite cannot add one without rebuilding the table, which would drop its search triggers (see
[`scenarios`](#scenarios)). The services enforce them, as they do for `scenario_id`, and revision `0020` adds triggers
for the persona rules.

### P10: character cards

[ADR 0047](decisions/0047-character-card-import-and-export.md). Dropped by revision `0025`
([ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md)): it deletes the queued and finished
`card_conversion` jobs, drops `card_imports` and `character_sources`, and puts back the `kind` `CHECK` of
`generation_jobs` as it was before revision `0019`. The characters saved from a card stay; only the stored copy of
their original card goes. Its downgrade recreates the two tables empty. At start the backend removes the staged
avatars that unfinished imports left in `.staging/imports`. The tables below are kept as the record of what
`0018` and `0019` built and what `0025` removes.

`card_imports`, an import waiting for review:

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `status` | TEXT | `ready`, `converting`, `saved`, `discarded` |
| `format` | TEXT | `chara_card_v1`, `chara_card_v2`, `chara_card_v3` |
| `container` | TEXT | `json`, `png` |
| `source_json` | TEXT | The parsed card, unchanged. `json_valid` |
| `source_sha256` | TEXT | Hash of the file's bytes |
| `direct_draft_json` | TEXT | The direct mapping: draft, fields from the card, scenarios |
| `report_json` | TEXT | Macros replaced, texts left out, the age found |
| `conversion_job_id` | TEXT | FK `generation_jobs`, SET NULL |
| `avatar_staging_path` | TEXT | NULL without an avatar. Below `data/media/.staging` |
| `character_id` | TEXT | Set when saved. FK, SET NULL |
| `created_at`, `expires_at` | TEXT | `expires_at` is 7 days after creation |

An expired row that is not `saved` is deleted with its staged avatar when the backend starts and by the daily backup
job.

Delivered in revision `0018` (P10.2a), together with `character_sources`:

- `direct_draft_json` and `report_json` are nullable. Since P10.2b every import fills them with the direct mapping
  (`draft`, `card_fields` and `scenarios`) and its report (`macros`, `left_out` and `age`), as JSON text with
  non-ASCII characters escaped. A row stored before P10.2b keeps NULL.
- `container` is `png` for a PNG and for an APNG. `source_json` is the parsed card as JSON text with non-ASCII
  characters escaped, so every string stores whatever the file held.
- The staged avatar is the re-encoded image, at `.staging/imports/<id>/avatar.png`. `clear_staging` leaves that folder
  alone.
- The `DELETE` route removes the row, so `discarded` is not written yet. The index `(expires_at)` serves the expiry.
- `POST /characters` with `import_id` (P10.4) writes `character_sources` in the transaction that creates the
  character, and sets the import `saved` with its `character_id` and no `avatar_staging_path`. A purge of the
  character deletes its row.

Delivered in revision `0019` (P10.3): the `kind` `CHECK` of `generation_jobs` also lists `card_conversion`. SQLite
cannot alter a `CHECK`, and rebuilding the table would null the `SET NULL` references to it (`card_imports`,
`generated_images`, `image_proposals`, `scheduled_events`), so the revision edits the stored schema text in place with
`PRAGMA writable_schema`, as the SQLite documentation describes for relaxing a `CHECK`. Its downgrade deletes the
`card_conversion` jobs first, which sets an import's `conversion_job_id` to NULL. `start` sets `conversion_job_id` to the
newest job. The `converting` status is not written: the job's own status is the state of the conversion, and the
import stays `ready`.

`character_sources`, the original card of an imported character:

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `character_id` | TEXT | FK. A purge of the character deletes it |
| `format`, `container` | TEXT | As in `card_imports` |
| `source_json` | TEXT | The parsed card, unchanged |
| `source_sha256` | TEXT | |
| `imported_at` | TEXT | |

### P11: user personas

[ADR 0048](decisions/0048-user-personas.md).

`user_personas`:

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `name` | TEXT | NOT NULL, 1 to 40 characters |
| `grammatical_gender` | TEXT | `femminile`, `maschile`, `non_indicato` |
| `age` | INTEGER | NULL, or 18 to 120 by `CHECK` |
| `appearance` | TEXT | NOT NULL, default empty, up to 600 characters |
| `about` | TEXT | NOT NULL, default empty, up to 1,200 characters |
| `is_default` | BOOLEAN | A partial unique index allows one true row |
| `status` | TEXT | `active`, `archived` |
| `created_at`, `updated_at` | TEXT | |

New columns:

| Table | Column | Rules |
| --- | --- | --- |
| `conversations` | `persona_id` | The conversation's persona, set at creation and never changed |
| `conversations` | `persona_note` | TEXT NOT NULL, default empty, up to 600 characters |
| `scenarios` | `persona_id` | NULL, or the persona the new-chat picker preselects |
| `memories` | `persona_id` | Set for `scope = shared` from the origin conversation, NULL otherwise |

The revision creates the default persona from `user.display_name` and `user.grammatical_gender`, or from their
defaults when no row exists. It sets the persona on every conversation and every shared memory, and deletes the two
keys from `application_settings`. A persona that a conversation uses can be archived and not deleted.

Delivered in revision `0020` (P11.1a):

- A stored setting outside its range (a name that is empty or over 40 characters, an unknown gender, text that is not
  JSON) gives the default instead, so the upgrade never fails on it. The downgrade writes the two keys back from the
  default persona, leaving out a value equal to its default.
- `CHECK`s hold the lengths, the age, the gender and status lists, `is_default` in 0 or 1, and that the default persona
  is never `archived`. The partial unique index `ux_user_personas_default` allows one row with `is_default = 1`.
- The three `persona_id` columns are plain columns, as `conversations.scenario_id` is: SQLite cannot drop a column that
  a foreign key names, so a `REFERENCES` clause would leave the downgrade only a rebuild of tables that carry the
  full-text triggers. Triggers hold the rules instead: `user_personas_in_use` refuses to delete a persona that a
  conversation uses, `conversations_persona_fixed` refuses to change a `persona_id` once set, and
  `user_personas_clear_scenarios` sets `scenarios.persona_id` to NULL when its persona is deleted.
- `memories.persona_id` has the `CHECK` `persona_id IS NULL OR scope = 'shared'`. A shared memory written before P11.3
  still has NULL.
- `conversations.persona_id` is nullable in the schema. `ConversationService.create` always sets it: the requested
  persona, else the active persona that the scenario names, else the default one; the persistence insert falls back to
  the default persona when it gets none. The index `ix_conversations_persona` serves the delete check.
- `PersonaService` (P11.1b) enforces the same rules before the database does, so a refusal has an Italian detail: the
  default persona is not archived or deleted, and a persona with conversations, deleted ones included, is only archived.

### P12: worlds and lore

[ADR 0049](decisions/0049-worlds-and-lore-entries.md).

`lore_books`:

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `kind` | TEXT | `character`, `world` |
| `character_id` | TEXT | FK for `kind = character`, unique, NULL for a world. A purge of the character deletes the book |
| `name` | TEXT | NOT NULL, 1 to 120 characters |
| `description` | TEXT | Up to 2,000 characters. Never in a prompt |
| `scan_depth` | INTEGER | 1 to 20, default 4 |
| `token_budget` | INTEGER | NULL, or 50 to 900 |
| `status` | TEXT | `active`, `archived` |
| `source_json` | TEXT | Book fields kept from an import, such as `recursive_scanning` and `extensions` |
| `created_at`, `updated_at` | TEXT | |

`lore_entries`:

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `book_id` | TEXT | FK, CASCADE: entries belong to their book |
| `title` | TEXT | Up to 80 characters |
| `content` | TEXT | NOT NULL, up to 8,000 characters |
| `keys_json`, `secondary_keys_json`, `exclude_keys_json` | TEXT | Lists of up to 16 keys of up to 60 characters |
| `keys_stem_json` | TEXT | The stems of all three lists, written by the service |
| `case_sensitive`, `constant`, `enabled` | BOOLEAN | |
| `priority`, `insertion_order` | INTEGER | Default 0 and 100 |
| `note` | TEXT | Up to 500 characters. Never in a prompt |
| `source_json` | TEXT | Entry fields and decorators kept from an import |
| `created_at`, `updated_at` | TEXT | |

`lore_links`, a world linked to one target:

| Column | Type | Rules |
| --- | --- | --- |
| `id` | TEXT | PK |
| `book_id` | TEXT | FK, CASCADE. Must be a `world` |
| `character_id`, `scenario_id`, `conversation_id` | TEXT | Exactly one is set, by `CHECK`. Unique with `book_id` |
| `created_at` | TEXT | |

Delivered in revision `0021` (P12.1a):

- The three tables exist with real foreign keys, because they are new: a purge of a character deletes its own book and
  its links, a book's entries and links follow the book, and a deleted scenario or conversation takes its links.
- `CHECK`s hold the lengths, the ranges (`scan_depth` 1 to 20, `token_budget` NULL or 50 to 900), the two lists of
  `kind` and `status`, that a character book has a `character_id` and a world has none, at most 16 items in each key list,
  and that `source_json` and `keys_stem_json` are JSON. The partial unique index `ux_lore_books_character` allows one
  own book per character. `content` has an upper limit only; `LoreService` refuses an empty one.
- `lore_links` has one partial unique index per target kind, and the triggers `lore_links_world_only` and
  `lore_links_world_only_update` refuse a link to a book that is not a world. The trigger `lore_entries_limit` refuses a
  501st entry in a book; the service checks the same limit first and answers with an Italian detail.
- `keys_stem_json` is an object `{"language": "it", "keys": [[stem, ...], ...], "secondary_keys": [...],
  "exclude_keys": [...]}`: for every key of a list, in the list's order, its stem sequence. `LoreService` writes it on
  every save with the language of the book: the character's `primary_language` for an own book, Italian for a world,
  which has no character. The key text stays in `keys_json` as typed (trimmed, without blanks or repeats), so a matcher
  that reads another language can stem it again. A key with no stem left after stop-word removal, such as `lui`, is
  refused on save.
- "Over its block's maximum" is a save-time estimate on the rendered line `- {title}: {content}` with
  `estimate_tokens` (one token per three characters, rounded up, plus one), against 600 tokens for a constant entry
  (block 11) and 900 for the others (block 12). It is read with the entry as `never_inserted` and is not a column. Since
  P12.2b the prompt builder counts each rendered line with the runtime instead and does not read the flag
  ([Planned for version 1.1](memory-engine.md#planned-for-version-11)).
- `priority` and `insertion_order` are refused beyond ±1,000,000, a bound the ADR does not give.
- Titles, contents and world names pass the content guard, and descriptions since P31.7, because the text model reads
  that of a world for which it writes more entries. Notes never reach a prompt, so they do not.
  The matcher is built (P12.2a, `services/lore_matcher.py`), and so is the assembly column below (P12.3).

Delivered in P12.1b: the routes, `LoreService` links (`add_link`, `list_links`, `delete_link`) and the copy of a
scenario's links. `ConversationService.create` copies each `lore_links` row of the scenario into a row of the new
conversation, in the same transaction, with a new id; the copies are independent of the scenario's rows. Since P31.4 a
conversation and a scenario can be created with worlds (`world_ids`): `services/world_links.py` links them in the
transaction that creates the row, skips the ones that the row already has, and accepts only active worlds. Since P31.6
a copy of a scenario takes its links, those to archived worlds included, and a copy of a world takes none: only the
book's columns and its entries, copied column by column with new ids, `keys_stem_json` and `source_json` as stored. Any
other link needs an existing target (a conversation in the trash does not count) and an active or archived world. A
reply reads only the active ones: the links of an archived world stay, and work again once it is restored
([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)).

`prompt_assemblies` gains `lore_refs_json` (migration 0022, P12.3): a JSON array, `[]` by default, with one object for
each entry that was active for the reply: `entry_id`, `book_id`, `content_hash` (SHA-256 of the stored content),
`matched_key` (null for a constant entry), `block` (`lore_constant` or `lore_activated`) and `status` (`kept` or `cut`).
The kept entries come first, then the cut ones; the text is never stored. The column has a `CHECK` that it is valid
JSON. Deleting a world asks for confirmation and deletes its entries and links. A conversation that
starts from a scenario copies the scenario's links. Purging a conversation deletes its links.

Imports fill `source_json` (P12.4, [Lorebooks](character-system.md#lorebooks)), written with ASCII escapes:

- A book holds `fields`, the book fields Lyrveil does not map (such as `recursive_scanning` and `extensions`), and
  the file's `name`, `description`, `scan_depth` or `token_budget` when Lyrveil stored another value.
- An entry holds `file_index` (its place in the file), `fields` (every field Lyrveil does not map: `id`, `position`,
  `extensions`, `use_regex` and unknown ones), `decorators` (the kept `@@` lines), `selective` as the file had it,
  `secondary_keys` when they were not applied, `left_out_keys` and `file_keys` when keys were left out,
  `disabled_on_import` (`use_regex` or `no_usable_key`), and the file's `name`, `comment`, `priority` or
  `insertion_order` when Lyrveil stored another value.

Migration 0023 (P12.4) changes no schema. For every `character_sources` row whose card has a `character_book`, it writes
the character's own book with `lyrveil.services.lorebook`, the converter of the card save, so the revision imports the
application. A character whose own book already has entries is skipped, and an empty own book is filled, so a second
run converts nothing. The downgrade keeps the books, and so does revision `0025`, which drops `character_sources`.

## Full-text search

Each FTS table holds stemmed text ([Memory engine](memory-engine.md#stemming)), keeps its
own `content` and is updated by the same transaction as its source row. Application
code writes both, because stemming happens in Python and a SQL trigger cannot call it.

```sql
CREATE VIRTUAL TABLE memory_fts USING fts5(
  memory_id UNINDEXED,
  content_stem,
  subject_stem,
  tokenize = "unicode61 remove_diacritics 2"
);
CREATE VIRTUAL TABLE episode_fts USING fts5(
  episode_id UNINDEXED,
  title_stem,
  description_stem,
  tokenize = "unicode61 remove_diacritics 2"
);
CREATE VIRTUAL TABLE message_fts USING fts5(
  message_id UNINDEXED,
  conversation_id UNINDEXED,
  content_stem,
  tokenize = "unicode61 remove_diacritics 2"
);
```

A maintenance command rebuilds all three: `python -m lyrveil.cli rebuild-search`.

Delivered in P02.5d (revision `0005`): `message_fts` as above and `conversation_fts(conversation_id UNINDEXED,
title_stem)`. They are kept by SQL triggers on `messages.content` and `conversations.title`, not by application code,
because no stemmer exists yet and the columns hold the text as written. Soft-deleted rows stay indexed and queries
filter them out. `rebuild-search` is not delivered.

Delivered in P04.1 (revision `0010`): the tables of layers B to E of [Memory engine](memory-engine.md#memory-layers)
exactly as in [Memory tables](#memory-tables), except `conversation_summaries` (P04.4, below) and `prompt_assemblies`
(the context-builder task): `memories`, `memory_revisions`, `memory_sources`, `memory_tombstones`,
`memory_extraction_runs`, `episodic_memories`, `episodic_sources`, `episode_links`, `character_state_history` and
`relationship_states`. Details the document leaves open:

- CHECK constraints cover every enumeration and range, the scope rule (`(scope = 'conversation') = (conversation_id IS
  NOT NULL)`), `json_valid` on every JSON column, and three rules of [the memory record](memory-engine.md#the-memory-record):
  an inferred memory has confidence at most 0.6, a `user_confirmed` one has exactly 1.0, and a temporary one has
  `expires_at`. `character_state_history` accepts an empty `source_message_ids_json` only for `user_correction`.
- `memory_revisions` refuses UPDATE with a trigger, as `character_versions` does. Its CASCADE and the one on
  `memory_sources` are the only cascades; `episodic_sources` and `episode_links` are RESTRICT, so a purge deletes them
  first.
- The unique fingerprint index of `memories` is `uq_memories_fingerprint`, on `(character_id, ifnull(conversation_id,
  'shared'), fingerprint)` for `active` and `uncertain` rows; episodes have `uq_episodic_memories_fingerprint` on
  `(conversation_id, fingerprint)` for `active` rows.
- `relationship_states` dimensions are NOT NULL with default 0; the Character State Manager (P04.6) sets the real
  starting values. `memory_extraction_runs.attempt` starts at 1.
- `memory_fts` and `episode_fts` are as above, with no triggers. `lyrveil.persistence.memory_index` writes, replaces and
  removes their rows (`index_memory`, `index_episode`, `unindex_*`) and reads them (`match_memory_ids`); the caller does
  it in the transaction of the source row. The stems come from `lyrveil.memory.text`.
- `CharacterService.purge` deletes the new tables too (`lyrveil.persistence.characters.purge`), before messages and
  conversations.

Delivered in P04.4 (revision `0011`): `conversation_summaries` exactly as in [`conversation_summaries`](#conversation_summaries).
Details the document leaves open: CHECK constraints cover `level >= 0`, `from_seq >= 1` with `to_seq >= from_seq`,
`version >= 1`, the three statuses, `json_valid(content_json)`, `length(text)` from 1 to 1600 and `token_count >= 0`.
The trigger `conversation_summaries_immutable` refuses an UPDATE of any column but `status`, so a checkpoint is never
overwritten: re-summarizing a range inserts the next `version` and marks the old row `superseded`. The partial index
`ix_conversation_summaries_active` is on `(conversation_id, level, from_seq)` for `active` rows.
`lyrveil.persistence.summaries` writes the table and `conversations.last_summarized_seq` in one transaction per run
([Delivered in P04.4](memory-engine.md#delivered-in-p044)); `content_json` holds `events`, `decisions`,
`relationship_changes`, `unresolved`, `key_facts` and `source_seqs`, and `prompt_version` is `summary.v1`, or
`summary.v1.group.v1` in a group (P23.7). `purge` deletes the checkpoints too.

Delivered in P04.9b (revision `0012`): `prompt_assemblies` as in [`prompt_assemblies`](#prompt_assemblies), written by
`lyrveil.persistence.assemblies` and read by `DiagnosticsService` ([Delivered in P04.9b](memory-engine.md#delivered-in-p049b)).
Details the document leaves open: the conversation key is RESTRICT like every memory table, so `purge` deletes the rows
first, and the message and variant keys are SET NULL. `message_variants.prompt_assembly_id` stays a plain column
(SQLite cannot add a key to an existing column); the insert points the reply's variant at its row and the retention
sets the pointer to NULL for the rows it removes. CHECK constraints cover `json_valid` on the three JSON columns and
non-negative token counts. `blocks_json` is one object: `blocks` (the tokens of each block of
[Context composition](memory-engine.md#context-composition)), `budgets` (`context_limit`, `reply_reserve`,
`safety_margin`, `available`, `memory_target`, `summary_target`), `example_count`, `notes` (the corrective notes of the
anchor), `reductions`, `gaps`, `history_count`, since P25.2 `history_from` (the seq of the oldest message shown word for
word, which the summary trigger reads) and `current_truncated`. `memory_refs_json` lists each memory or
episode with its `id`, `type`, `kind`, `status`, prompt `label`, `score`, `token_cost` and the nine `parts` of the
score, but not its text, which is read from the memory when shown. Since P21.6 each one also has `conversation_id`,
the chat it was learned in (null for the shared scope; a row stored before has no such key). Since P25.4 each one has a
`place`, `recalled` or `profile`; a fact of the profile has an empty `label`, a null `score` and empty `parts`.
Since P25.5 each one has `quoted`, true when the user's own words stood under it; the words are not stored here.
A row is written for every delivered reply, right
after the reply is stored; `prompt_text` is NULL unless diagnostic mode was on at that moment. Retention is applied on
every insert: the newest 200 rows of the conversation by `created_at` are kept. A failure to write the row is logged
and never fails the reply. The row of a reply that failed, was blocked or was cut is not written.

Since P04.2a, memory extraction (`lyrveil.persistence.memory_extraction`) writes `memory_extraction_runs`, conversation
`memories` with `memory_sources` and `memory_fts`, `episodic_memories` with `episodic_sources`, `episode_links` and
`episode_fts`, and `last_extracted_seq` (of `conversation_members` since P23.3), in one transaction per run
([Delivered in P04.2a](memory-engine.md#delivered-in-p042a)). A source row names the message, its active variant at
extraction time and that variant's `content_hash`. The cursor only moves forward and leaves `updated_at` alone. A run
row is written `running` before generation and ends `completed`, `failed` or `superseded`; a later attempt on the same
window reuses the row with `attempt + 1`. `character_state_history` and `relationship_states` were not written until
P04.6 (below), and `raw_output` is not yet removed after 30 days.

Since P04.6, `CharacterStateManager` writes `character_state_history` and `relationship_states` in the commit transaction
of each extraction run ([Delivered in P04.6](consistency-engine.md#delivered-in-p046)). A `relationship_change` row
holds the requested delta in `delta`, and in `value_before` and `value_after` the dimension's value before and after the
limits, as decimal text, so `value_after - value_before` is the applied delta. A text row holds the new text in
`value_after`, except `thread_closed`, whose `value_before` is the open thread it closes; `emotion_change` also keeps the
previous emotional state in `value_before`. `source_message_ids_json` lists the message ids of the event, or every
message of the run's window for the rows of the state update; `run_id` is the run, and the rows of one run share
`created_at`, so the replay orders them by rowid after `created_at`. `status` becomes `invalidated` only through
`CharacterStateManager.invalidate`, and no row is deleted except by a purge. `relationship_states` is inserted by the
first run that writes a history row and is then replaced whole from the replay after each change; `last_history_id` is
the newest applied row, `recent_event_ids_json` the newest 5 active episodes, and `current_topic`, `narrative`,
`expectations` and `boundaries` stay empty because nothing writes them yet.

Since P04.2b the consistency rules ([Delivered in P04.2b](memory-engine.md#delivered-in-p042b)) also write
`memory_revisions` and the columns `status` (`uncertain`, `superseded`, `expired`), `valid_to`, `superseded_by_id`,
`conflict_group_id`, `needs_review` and `version` of `memories`. A revision's `snapshot_json` is the whole `memories`
row before the change, as SQLite returns it (booleans as 0 or 1), and its `version` the version it had; the memory then
moves to `version + 1`. `actor` is `extraction` for a change an item made, with its `run_id`, and `consistency` for an
expiry. A new memory that supersedes another is inserted after the old one leaves `active`, so the unique fingerprint
index holds even when both have the same text, and `superseded_by_id` is set once the new row exists. Since P25.3 a fact
the user says again gets a revision by `extraction` with `reason = repeated`, then a higher `importance` and, for a
temporary one, a later `expires_at` ([Delivered in P25.3](memory-engine.md#delivered-in-p253)).

Since P04.2c, `MemoryService` writes the user's changes ([Delivered in P04.2c](memory-engine.md#delivered-in-p042c)). An
edit appends a revision with `actor = user` and `reason = edit`, or `importance` when nothing else changes, and moves
the memory to the next version. A deletion
writes one `memory_tombstones` row and removes the `memories` row, its `memory_revisions` and `memory_sources` (their
keys cascade) and its `memory_fts` row. The tombstone's `value_hash` is the fingerprint of the memory's value, its
`source_hashes_json` the sorted distinct `content_hash` of its sources, and `source_max_seq` the newest source `seq`; for
a memory with no source it is the `seq` of the conversation's newest message, at least 1 (P25.7). A memory it superseded keeps its row
and loses `superseded_by_id`. The last memory in use of its conflict group gets a revision by `consistency` with reason
`conflict_cleared` and loses `conflict_group_id`, in the same transaction (P21.7).

Since P21.7, `MemoryStudioService.resolve` writes the user's choice in a contradiction
([Contradictions](memory-engine.md#contradictions)), in one transaction. A memory that is true gets a revision with
`actor = user` and `reason = resolve_kept`, then `status = active`, `provenance = user_confirmed`, `confidence = 1.0`,
`needs_review = 0` and no `conflict_group_id`; `subject_key` and `value_text` become NULL, and its `memory_fts` row is
replaced, only when another memory kept with it has that subject, except a single-valued one of which they all give the
same value. One that is not true gets a
revision with `reason = resolve_refuted`, then `status = contradicted`, `valid_to` set to now, `needs_review = 0` and no
`conflict_group_id`, and one `memory_tombstones` row like a deletion's, with no `subject_key` and `value_hash` when a
true memory of the doubt has the same ones; its row, sources and revisions stay.

Since P21.8, `ProfileProposalService.apply` closes an `identity_candidate` that the user applied to the card
([Proposals for the card](memory-engine.md#proposals-for-the-card)). In the transaction that saves the card, with a
`character_versions` row of `actor = proposal` when the card changes, the memory gets a revision with `actor = user` and
`reason = applied_to_profile`, then `status = superseded`, `valid_to` set to now and `needs_review = 0`, and one
`memory_tombstones` row like a deletion's. `superseded_by_id` stays NULL, because no memory replaces it; its row, sources
and revisions stay.

Since P04.7, invalidation after a message change writes in the transaction of the change
([Delivered in P04.7](memory-engine.md#delivered-in-p047)). A memory whose changed source leaves another one gets a
revision by `consistency` with reason `source_changed`, loses its `memory_sources` rows whose message is deleted or
shows another variant, and a lower `confidence`; one with no source left becomes `invalidated` (reason `invalidated`)
and keeps its rows. A locked memory only gets `needs_review = 1`, with no revision. A `contradicted` memory (P21.7) and
an `identity_candidate` that is `superseded` (P21.8) stay as they are. The repairs record reasons
`replacement_invalidated` and `conflict_cleared`. A re-evaluation that brings an invalidated memory back records actor
`extraction` with reason `reevaluation`; a memory it stores as older history is inserted `superseded` with `valid_to`
and `superseded_by_id`, and a temporary one already past its expiry `expired`. Episodes move between `active` and
`invalidated` and lose stale `episodic_sources` rows the same way, without revisions. Checkpoints covering the changed
seq become `invalidated` through the one column their trigger allows. The run row of a `memory_reevaluation` records
the window it read, which lies before the cursor; a window whose run was completed before the job was queued restarts
that row with `attempt + 1`.

Delivered in P03.1a (revision `0006`): `character_traits` and `character_visual_profiles` as in
[Character tables](#character-tables), with CHECK constraints on the enumerated columns and `json_valid` on every JSON
column, and an empty profile row for each character that already existed. `primary_avatar_asset_id` is a plain column until
`character_assets` exists. `character_assets` came with revision `0008`, below. The age bound is `CHECK (age >= 18)` on `characters`
(revision `0003`); the upper limit of 120 is the card's.

Delivered in P03.1b (revision `0007`): `character_versions` as in [Character tables](#character-tables), with a unique
`(character_id, version_no)`, CHECKs on the version number, the actor and `json_valid(snapshot_json)`, and a trigger that
refuses any UPDATE. The snapshot is the card as `CharacterCard.model_dump_json` writes it. The migration gives every
existing character a version 1, actor `user`, built in SQL from its current rows. Each character creation writes version
1, and each saved change or restore writes version `current_version_no + 1` in the same transaction as the card.

Delivered in P03.4a (revision `0008`): `character_assets` as in [Character tables](#character-tables), with one added
column, `thumb_path` (TEXT, NOT NULL): the WebP thumbnail every asset has, kept in the row because the media routes look
paths up and never build them. CHECKs cover the kind, the source, the media type (`image/png`, `image/jpeg`,
`image/webp`), positive sizes, `json_valid(crop_json)` and `is_primary = 0 OR (kind = 'avatar' AND deleted_at IS
NULL)`; the partial unique index is `uq_character_assets_primary`, and `ix_character_assets_list` covers `(character_id,
kind, created_at)`. `generated_image_id` and `character_visual_profiles.primary_avatar_asset_id` stay plain columns:
`generated_images` does not exist, and adding a key to the profile would need a table rebuild, so the service keeps
the profile column in step with `is_primary`, which is the source of truth. Since P05.5a the persist stage of a
character-mode image (purpose `avatar`, `profile`, `scene` or `variant`) inserts the asset row itself, with `source =
generated`, the kind of the purpose, `generated_image_id` set and the image's own `file_path` and `thumb_path`; the id
derives from the image id, so a restarted persist adds no second row. Deleting such an asset leaves the files to the
image. `crop_json` is
`{"source_asset_id", "x", "y", "width", "height"}`. `sha256` is the hash of the stored, re-encoded file.

## Deletion policy

Ordinary deletion never removes rows from durable history. A foreign key is `RESTRICT`
unless this document says otherwise, so a programming error cannot cascade through
user data. `CASCADE` exists only on `memory_revisions` and `memory_sources`, which
have no meaning without their memory.

| User action | Effect | Reversible |
| --- | --- | --- |
| Delete a message | Sets `deleted_at`. Removes it from context and search. Derived data is re-evaluated. The image stays in the gallery. The sound of a voice message is removed at once. | Yes, until purge, without the sound |
| Archive a conversation | `status = archived`. Hidden from the main list. | Yes |
| Delete a conversation | Hard delete of the chat and everything written from it, after one confirmation. Option, ticked in the interface: delete its images too, else they stay in the gallery. Images a character asset shares stay. | No |
| Archive a character | `status = archived`. Conversations hidden, nothing deleted. | Yes |
| Purge a character | Hard delete of all its conversations, memories, images and assets, after one confirmation. | No |
| Delete a memory | Removes the row, its revisions and sources. Adds a tombstone. | No, by design |
| Delete an image | Sets `deleted_at`, removes the files, keeps prompt metadata until purge. The message shows "immagine eliminata". | No |
| Delete an avatar or asset | Sets `deleted_at`, removes the file. Refused for the primary avatar until another is chosen. | No |

Purges run in `PersistenceService` as one transaction that deletes children in an
explicit order. Files are removed after the commit. A startup job removes orphan
files (delivered for the sounds of `media/voice/` only, since P24.4).

Delivered in P16.1 ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)): deleting a conversation and
purging a character are definitive and leave no copy on the machine. The two rows above replace the soft delete with its
30-day restore and the typed name. `lyrveil.persistence.conversations.purge` deletes, children first, the chat's jobs,
`relationship_states` and `character_state_history` of every member, its own memories and the shared memories that only
its messages support (with their index rows, sources and revisions), the revisions its extraction runs wrote on the
shared memories that stay, the sources its messages gave them, its tombstones, episodes with their sources, links and
index rows, `memory_extraction_runs`, `conversation_summaries`, `prompt_assemblies`, `image_proposals`,
`scheduled_events`, `notifications`, the image rows the delete takes (with the deleted asset rows that shared their
files), the message variants, messages and the conversation (the triggers clear `message_fts` and `conversation_fts`,
and `lore_links` cascade). Since P21.6 it also sets to NULL the `prompt_text` of every assembly of another chat whose
`memory_refs_json` names this one, and `DiagnosticsService.record` keeps no text for a reply whose prompt used a chat
deleted in the meantime. The images the delete keeps lose their chat through their `SET NULL` keys; an image row already
marked deleted, whose files are gone, never stays. Since P24.4 both purges also delete the `voice_clips` rows, before
the variants they point at, and all their files, also when the images stay; the character purge deletes
`character_voices` too. The character purge also deletes the notifications of its chats (and, before revision `0025`,
its `card_imports` row). After the commit `lyrveil.services.erasure.Erasure` removes the files, runs the FTS5 `optimize`
of `message_fts`, `conversation_fts`, `memory_fts` and `episode_fts`, truncates the write-ahead log and writes the
backups' erasure mark ([Backup and restore](operations.md#backup-and-restore)); every connection sets `PRAGMA
secure_delete = ON`, so the freed pages are zeroed. Revision `0024` adds `conversations.debug_mode` (`INTEGER NOT NULL
DEFAULT 0`, `CHECK` 0 or 1) and keeps `deleted` in the status `CHECK`; the backend purges the chats still in that status
at its next start, keeping their images, and a delete answers `404` for them until then.

Delivered in P03.2b: archiving and purging a character (`CharacterService.archive`, `unarchive`, `purge`; the SQL is in
`lyrveil.persistence.characters`). Archive sets `status = archived` and `archived_at`, and the main conversation list then
leaves out that character's conversations. A purge deletes, in this order, the `generation_jobs` rows whose
`character_id`, `conversation_id` or `message_id` belongs to the character (those columns are still plain, so the SET NULL
of the table is replaced by deleting the row), `message_variants`, `messages` (the triggers clear `message_fts`),
`conversations` (and `conversation_fts`), `character_traits`, `character_assets` (since P03.4a, deleted rows included),
`character_visual_profiles`, `character_versions` and `characters`. It is refused with a conflict while one of those
jobs is `running`. The asset paths are checked against the media root inside the transaction and the files are removed
after the commit. Memories exist since P04.1 and the purge deletes them (see the P04.1 note above); images do not exist yet.

Delivered in P03.4a: deleting an asset as in the table above (`CharacterAssetService.delete`), refused with a conflict
for the primary avatar; the row keeps its data with `deleted_at` set. The deletion of a conversation on its own, the 30-day purge and the tombstones are not
delivered.

## Migrations

- Alembic manages every schema change, including FTS tables as raw SQL.
- Migrations run at backend startup, after a pre-migration backup when any is pending.
- SQLite needs `render_as_batch=True` for table rebuilds.
- Downgrades are not supported. Restoring the pre-migration backup is the rollback.
- Revision `0025` ([ADR 0073](decisions/0073-the-character-picture-replaces-character-cards.md)) drops the Character
  Card tables of P10 ([P10: character cards](#p10-character-cards)) with the original cards stored in them, which
  cannot come back: its downgrade recreates the tables empty.
- Revision `0030` ([ADR 0104](decisions/0104-the-style-of-a-character-and-its-image-model.md)) adds `render_style`
  to `character_visual_profiles` and `generated_images`, with every stored row as `anime`. Its downgrade drops the columns,
  and with them the choice.
- Revision `0031` ([ADR 0094](decisions/0094-voice-notes-in-the-chat.md)) adds `voice_clips`, `character_voices`,
  `conversations.voice_replies` and the two job kinds of speech. Its downgrade drops them, and the next start after an
  upgrade removes the sounds left in `media/voice/`.
- Revision `0032` ([ADR 0090](decisions/0090-group-conversations.md)) adds `conversation_members` and
  `messages.character_id`, moves the extraction cursor to each member and gives the runs, the relationship state and the
  uniqueness of an episode their member. Every stored chat gets its character as its only member. The downgrade is
  refused while a chat has more than one: delete the groups first.
- Revision `0033` ([ADR 0120](decisions/0120-larger-groups.md)) adds `joined_seq` and `left_seq` to
  `conversation_members`, `group_reply_mode` and `group_cross_replies` to `conversations`, and gives `position` no upper
  limit. No stored row changes. The downgrade is refused while a group has more than three characters, or one that came
  later or left.
- Revision `0034` ([ADR 0118](decisions/0118-worlds-and-scenarios-together.md)) adds the job kind `story_draft`. Its
  downgrade deletes the jobs of the kind, which hold only proposals that nobody saved.
- A test applies all migrations on an empty database and compares the result with the
  models.
