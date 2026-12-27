# Lyrveil Memory Engine

Status: accepted (2026-11-01), revised 2026-11-06 for the prompt layout. Implementation (2026-11-09): delivered in
phase P04 and passed by its automated exit, which used scripted runtimes. On a real model, the
extraction evaluation (T-QLT-06) met its targets on `rocinante-x-12b` on 2026-12-09
([evidence](verification/2026-12-09-extraction-rocinante.md)); the other profile is pending with P04.10. Not delivered: "Condividi" in the interface. Delivered in
P04.1: the memory tables of layers B to E, the `memory_fts` and `episode_fts` indexes, and the text preparation of
[Stemming](#stemming). Delivered in P04.2a: the extraction pipeline without the consistency rules
([Delivered in P04.2a](#delivered-in-p042a)). Delivered in P04.2b: the consistency rules without tombstones
([Delivered in P04.2b](#delivered-in-p042b)). Delivered in P04.2c: user edits with revisions and deletion with
tombstones ([Delivered in P04.2c](#delivered-in-p042c)). Delivered in P04.3: `FtsMemoryRetriever` with its scoring and
selection ([Delivered in P04.3](#delivered-in-p043)). Delivered in P04.4 and P04.5: summaries and the context builder.
Delivered in P04.7: invalidation after message changes and re-evaluation
([Delivered in P04.7](#delivered-in-p047)). Delivered in P04.6, P04.8 and P04.9: the character state, the reply
checks and the Memory Studio, described in the [consistency engine](consistency-engine.md) and the
[frontend](frontend.md#5-character-memory-studio).

The engine keeps what a character should remember. It lives in SQLite and never depends
on a model staying in the GPU, so memory survives restarts, model switches and very long
conversations.

## Memory layers

| Layer | Content | Storage | Changed by |
| --- | --- | --- | --- |
| A. Identity | Canonical definition | `characters`, `character_traits`, `character_visual_profiles`, `character_versions` | The user only |
| B. Shared | Facts valid across chats of one character | `memories` with `scope = shared` | The user only, with "Condividi" (not built) |
| C. Conversation | Facts learned in one chat, read by the chats of its pool | `memories` with `scope = conversation` | Extraction, the user |
| D. Episodic | Significant events | `episodic_memories`, `episodic_sources`, `episode_links` | Extraction, the user |
| E. Relationship | How the relationship developed | `relationship_states`, `character_state_history` | `CharacterStateManager` |
| F. Working | Context of the current message | Rebuilt per message. Trace in `prompt_assemblies` | `ContextBuilder` |

Full history stays in `messages` and `message_variants`. Structured memory holds only
what is useful.

### Shared memory

Sharing is opt-in on both sides, with `shares_memory`. The default is 0.

Since P21.6 the conversations of one character and one persona that have `shares_memory = 1` form a **pool**
([ADR 0079](decisions/0079-chats-that-share-their-memories.md)):

- Each one reads the memories and episodes of all of them. They stay where they were learned, so turning the switch
  off or deleting a chat takes effect at the next reply. An archived conversation stays in the pool.
- `settle_across_chats` (`memory/retrieval.py`) runs before the scoring and leaves one memory for each fact that
  several chats hold. It writes nothing.

| Memories in use of several chats with | The one that stays |
| --- | --- |
| One single-valued subject (guard 3 of [Consistency rules](#consistency-rules)), lasting, with a value | Locked, then `stated` or `user_confirmed`, then the one the user affirmed last |
| The same fingerprint, but one denies what the other says (`negated_stems`) | `stated` or `user_confirmed`, then the one the user affirmed last; a locked one stays beside it |
| The same fingerprint and the same negations | Locked, then `stated` or `user_confirmed`, then the highest confidence, then the chat's own; the one affirmed last instead of the highest confidence when one of them is `uncertain` |

- A `fictional` memory counts as stated only in the chat that tells the story. The memory that stays takes the best
  BM25 of those it replaces.
- "Affirmed" is the newest of the user's source messages, of the user's edits and confirmations, and of
  `valid_from`, which holds the last repetition of a memory by hand ([Delivered in P25.3](#delivered-in-p253)). For a
  memory by hand the day it was added counts too ([Delivered in P25.7](#delivered-in-p257)). A
  repetition by the character does not count, nor does a change of the importance alone.
- A choice in **Conflitti** ([Contradictions](#contradictions)) holds in every chat of the pool against what the user
  affirmed before it (`overruled_memories` in `persistence/memory_retrieval.py`). A memory of another chat with the words
  of a refuted one, or with its value of a single-valued subject, stays out even when it is locked, while one that
  says the opposite stays. When the user kept
  several values of a single-valued subject, an older unlocked value of another chat stays out too. Once the user says,
  edits or confirms the memory again, it comes back.
- A doubt, the `uncertain` memories of one conflict group, counts from the last thing affirmed in it. When one of them is
  replaced the others go with it, except one that itself replaced another chat's memory.
- Extraction, deduplication, tombstones, contradictions, summaries, the relationship and the persona note stay per
  conversation, and an open thread starts a message only in its own.

The shared scope (layer B) is read and never written:

- Nothing writes to it: not the extraction, and no action of the user. "Condividi", which would copy one memory there,
  was set aside for the switch **Memoria condivisa** ([ADR 0079](decisions/0079-chats-that-share-their-memories.md)).
- Per persona ([ADR 0048](decisions/0048-user-personas.md), P11.3): a conversation reads only the shared memories
  whose `persona_id` is its own persona (`memories.persona_id`, set by revision 0020 for existing rows). The read is
  delivered and tested (T-PSN-05).

## The memory record

| Requirement | Representation |
| --- | --- |
| Stated fact | `provenance = stated` |
| Model inference | `provenance = inferred`, confidence at most 0.6 |
| Fictional narrative element | `provenance = fictional` |
| Temporary information | `durability = temporary`, `expires_at` set |
| Contradicted information | `status = contradicted`, `superseded` or `uncertain` |
| Confirmed by the user | `provenance = user_confirmed`, confidence 1.0 |

The columns are in [Data model](data-model.md#memories). Status meanings:

| Status | Used in prompts | Meaning |
| --- | --- | --- |
| `active` | Yes | Currently valid according to its provenance. |
| `uncertain` | Yes, labeled uncertain | Part of an unresolved conflict. |
| `superseded` | Only when the user asks about the past | A newer fact replaced it. |
| `contradicted` | No | Disproved with no replacement. |
| `expired` | No | Past its `expires_at`. |
| `invalidated` | No | Its sources were edited or deleted. Awaits re-evaluation. |

Confidence comes from the model as `low`, `medium` or `high` and is stored as 0.4, 0.7 or
0.95, then capped by the provenance rules.

## Extraction pipeline

```mermaid
flowchart TD
  trigger["Trigger: window full, significant event, user action, idle flush"]
  hash["Compute window hash"]
  done{"Run already completed?"}
  cand["Find existing memories related to the window"]
  gen["Generate JSON with the loaded text model"]
  valid{"Schema and references valid?"}
  repair["One repair attempt with the errors"]
  rules["Apply consistency rules to each item"]
  commit["One transaction: memories, sources, revisions, FTS, episodes, state, run, cursor"]
  fail["Run failed, cursor unchanged, retry later"]

  trigger --> hash --> done
  done -- yes --> commit
  done -- no --> cand --> gen --> valid
  valid -- yes --> rules --> commit
  valid -- no --> repair --> valid2{"Valid?"}
  valid2 -- yes --> rules
  valid2 -- no --> fail
```

### Triggers

| Trigger | Condition |
| --- | --- |
| Window | `memory.extract_every_messages` unprocessed messages. Default 10, allowed 8 to 12. |
| Significant event | The user message matches `prompts/it/significant_patterns.txt` and at least 2 messages are unprocessed. Examples: `ricordati`, `non dimenticare`, `ho cambiato`, `mi sono trasferit`, `ti prometto`, `ho deciso`. |
| User action | **Ricorda questo** on a message. It runs no extraction: the user writes the memory ([Delivered in P25.7](#delivered-in-p257)). |
| Idle flush | The conversation is idle for `memory.idle_flush_minutes` (15) with at least 4 unprocessed messages, or 1 for a character that has left the group, and no reply still to come ([ADR 0096](decisions/0096-no-message-is-forgotten-in-silence.md)). |
| Re-evaluation | A source message changed. See [Invalidation](#invalidation-after-message-changes). |

In a group each member is checked apart and has its own job ([Delivered in P23.4](#delivered-in-p234)). It never reads
a message from before it came or from after it left ([Written in P33.4](#written-in-p334)).

Extraction uses the already loaded model. Its jobs are eligible only in `LLM_READY`, never
cause a mode change and yield to any foreground job
([scheduling](gpu-orchestration.md#scheduling-rules)).

### Window

- From `last_extracted_seq + 1` to the newest complete message, at most 12 messages.
- The 2 previous messages are added as read-only context.
- `window_hash` covers the identifier and content hash of each active variant, and the member after the first of a
  group.

### Idempotency and failure

- `memory_extraction_runs` is unique on window hash, prompt version and schema version. A
  completed run is never repeated, except by a re-evaluation queued after it
  ([Delivered in P04.7](#delivered-in-p047)).
- Memory writes and the advance of `last_extracted_seq` share one transaction.
- A failure changes no memory and no cursor. Messages are never touched. The job retries
  after 1, 5 and 30 minutes.
- `raw_output` stays local for debugging and is removed after 30 days.

### Output schema

The grammar and the validator derive from these models. See
[ADR 0013](decisions/0013-structured-output-grammar-and-validation.md).

```python
class ExtractedMemory(BaseModel):
    relation: Literal["new", "duplicate", "update", "contradiction", "temporary", "correction"]
    target_ref: str | None = None          # "E3": an existing memory shown in the prompt
    kind: MemoryKind
    content: Annotated[str, StringConstraints(min_length=3, max_length=280)]
    subject: str | None = None             # "user.employer"
    value: str | None = None               # "Studio Rossi"
    provenance: Literal["stated", "inferred", "fictional"]
    durability: Literal["lasting", "temporary"]
    valid_until: date | None = None
    importance: Annotated[int, Field(ge=1, le=5)]
    confidence: Literal["low", "medium", "high"]
    source_seqs: Annotated[list[int], Field(min_length=1, max_length=8)]


class ExtractedEpisode(BaseModel):
    title: Annotated[str, StringConstraints(min_length=3, max_length=120)]
    description: Annotated[str, StringConstraints(min_length=3, max_length=600)]
    participants: list[str]
    importance: Annotated[int, Field(ge=1, le=5)]
    source_seqs: Annotated[list[int], Field(min_length=1, max_length=12)]
    linked_episode_refs: list[str] = []    # "P1": a recent episode shown in the prompt


class RelationshipEvent(BaseModel):
    dimension: Literal["familiarity", "trust", "confidence", "tension"]
    direction: Literal["up", "down"]
    magnitude: Literal["small", "medium", "large"]
    reason: Annotated[str, StringConstraints(min_length=3, max_length=200)]
    source_seqs: Annotated[list[int], Field(min_length=1, max_length=6)]


class StateUpdate(BaseModel):
    emotional_state: str | None = None
    current_topic: str | None = None
    open_threads_add: list[str] = []
    open_threads_close: list[str] = []
    goals: list[str] = []
    narrative_change: str | None = None


class ExtractionResult(BaseModel):
    schema_version: Literal[1]
    memories: Annotated[list[ExtractedMemory], Field(max_length=12)]
    episodes: Annotated[list[ExtractedEpisode], Field(max_length=3)]
    relationship_events: Annotated[list[RelationshipEvent], Field(max_length=4)]
    state: StateUpdate
```

The prompt shows existing memories as `E1..En` and recent episodes as `P1..Pn`. The service
maps these labels to real identifiers. A reference to an unknown label, or a `source_seqs`
value outside the window, drops that item and increments a counter.

### Delivered in P04.2a

`MemoryExtractionService` (`services/memory_extraction.py`) is the `memory_extraction` handler. The output schema is
`lyrveil/domain/memory_extraction.py`, exactly as above, with `SCHEMA_VERSION = "1"`; the prompt is
`lyrveil/prompts/extraction.py`, version `extraction.v1` ([Extraction template](prompting.md#extraction-template)).
Windows and triggers are `lyrveil/memory/window.py`, the SQL is `lyrveil/persistence/memory_extraction.py`.

- **Triggers.** Two of the five were delivered here: the window and the significant event. They are checked after each reply is stored
  complete or interrupted, in a transaction of their own, and queue a `memory_extraction` job only when no extraction
  job of the conversation is queued or running. "Unprocessed" counts the messages a window would read (below). The
  threshold is `ExtractionSettings.every_messages`, default 10, refused outside 8 to 12; it is a constructor value
  until the settings store exists. The patterns are `backend/src/lyrveil/prompts/it/significant_patterns.txt`: a phrase
  matches at the start of a word of the text with case, accents and runs of spaces ignored, and may end inside a word.
  Only Italian has a list, so other languages have the window trigger only. "Ricorda questo" came with P25.7
  ([Delivered in P25.7](#delivered-in-p257)) and starts no extraction;
  re-evaluation came with P04.7 ([Delivered in P04.7](#delivered-in-p047)) and the idle flush with P25.1
  ([Delivered in P25.1](#delivered-in-p251)).
- **Window.** The messages after `last_extracted_seq`, in order, up to the first reply still `queued` or `streaming`.
  Deleted, failed, empty and system messages are passed over; the first 12 others form the window, from the cursor plus
  one to the last of them. The 2 readable messages before it are the context. `window_hash` is the SHA-256 of message
  id, active variant id and content hash of each window message. Each message is one line in the prompt, cut at 1200
  characters, so a line break cannot start a fake numbered message and long messages cannot push the rules out.
- **Shown memories.** Up to 12 active or uncertain memories of the conversation: those that share a stem with the
  window (the first 64 distinct stems, ranked by bm25), then the most recently changed. Up to 5 recent active episodes.
  Shared memories and those of the other chats of a pool are not shown.
- **Idempotency.** A run row is written `running` before generation, or an existing `failed`, `superseded` or
  interrupted `running` row is restarted with `attempt + 1`. A window whose run is `completed` is not generated again:
  the cursor moves past it and the job ends `already_extracted`. A job run again after its commit finds the next window
  or nothing. The commit transaction reads the window again; if the cursor moved or a message of the window changed
  while the model ran, the run becomes `superseded`, nothing is written and the trigger is checked again. Otherwise it
  writes the items, the run `completed` with `raw_output`, and the cursor, then checks the trigger for what is left.
- **Failure.** Output refused twice records the run `failed` with `STRUCTURED_OUTPUT_INVALID` and the last refused text
  in `raw_output`, and the job retries after 1 and 5 minutes ([Retry policy](backend.md#retry-policy)). A runtime
  failure records its code the same way. Neither touches memories, messages or the cursor. The 30-day removal of
  `raw_output` is not delivered.
- **Applied items.** `new` and `temporary` insert an active conversation memory with its sources and `memory_fts` row,
  unless an active or uncertain memory of the conversation has the same fingerprint, which is then treated as the
  `duplicate`. A `duplicate` adds its sources and raises the importance, with no new version unless the user says it
  again days later ([Delivered in P25.3](#delivered-in-p253)); a locked target gets the sources only. Confidence is
  stored as in [the memory record](#the-memory-record), an inference capped at 0.6.
  `valid_from` is the creation time of the newest source. A temporary memory expires at the end of `valid_until` (UTC),
  or 7 days after the run when the date is missing or past. `subject` becomes a key of lowercase letters, digits, `.`
  and `_`. Episodes are inserted with their sources and `episode_fts` row, or add their sources to an active episode
  with the same fingerprint; `linked_episode_refs` become `related` links.
- **Not applied yet.** `update`, `contradiction` and `correction` items, and the guards of
  [Consistency rules](#consistency-rules), were P04.2b ([Delivered in P04.2b](#delivered-in-p042b)); relationship
  events and the state update came with P04.6 ([Delivered in P04.6](consistency-engine.md#delivered-in-p046)). Valid
  ones were counted as `deferred_items` in the job's result and not stored, so a window extracted before those tasks
  does not get them later. An item with an unknown label, a missing
  target, a source outside the window or blank text is counted in `dropped_items`.
- **Fingerprint.** `lyrveil.memory.text.fingerprint`: the SHA-256 of the distinct stems, sorted. Repeated words count
  once. A text made only of stop words falls back to its distinct normalized words. Similarity deduplication came with
  P04.2b.

`tests/integration/test_memory_extraction.py` holds T-MEM-01 to T-MEM-03, the scheduler half of T-MEM-17 and the
trigger checks; `tests/unit/test_memory_extraction.py` holds the policy half of T-MEM-17 and the schema, grammar,
window, trigger and fingerprint checks ([Testing](testing.md#memory)).

### Delivered in P25.1

The idle flush ([ADR 0096](decisions/0096-no-message-is-forgotten-in-silence.md)). `SchedulerService.flush_idle_chat`
runs in the pass that evaluates the proactive messages every 60 s, also while they are off.

- **When.** The chat's `last_message_at` is `ExtractionSettings.idle_flush_minutes` old (15, refused outside 5 to 240; a
  constructor value until the settings store exists), at least 4 messages after the cursor are readable, and none is
  `queued` or `streaming`. Archived chats count, deleted ones do not.
- **What.** One ordinary `memory_extraction` job for one chat, the one that went quiet last. The next pass takes the next
  chat. The check and the job are in one transaction, and a chat with a job queued or running is not due.
- **What holds it back.** An `image_request` queued or running in any chat, and a text model that is not ready, is about
  to leave or is draining (`text_model_ready`, asked only when a chat is due). The chat stays due.
- **After a failure.** A job that failed or was cancelled after the last message is not followed by another until a new
  message comes.

`tests/integration/test_idle_flush.py`, with the pure rule in `tests/unit/test_memory_extraction.py` and
`text_model_ready` in `tests/unit/test_gpu_state.py`, holds T-MEM-28.

### Consistency rules

`MemoryConsistencyService` applies these to each item before writing. The model only
proposes. These rules decide.

| Relation | Check | Action |
| --- | --- | --- |
| `new` | No active memory with the same fingerprint, no blocking tombstone | Insert. |
| `duplicate` | Target exists | Add sources. Raise importance to the higher value. Same fingerprint, no new version unless the user [says it again](#delivered-in-p253). |
| `update` | Target exists, same subject, source newer than the target's sources | Target becomes `superseded` with `valid_to` and `superseded_by_id`. New memory with `valid_from`. |
| `contradiction` | Target exists, and the change is unclear | Both become `uncertain` in one `conflict_group_id`. A `memory.conflict` event fires when importance is at least 3. |
| `temporary` | `valid_until`, or 7 days by default | Insert with `expires_at`. It never supersedes a lasting fact. |
| `correction` | A source message is by the user | Target becomes `superseded`. New memory with `provenance = user_confirmed`, confidence 1.0. |

Guards applied after the table:

1. **Provenance check.** A `stated` memory about the user needs a source message by the
   user. Otherwise it becomes `inferred`. A fact the character states about itself in the
   chat becomes `fictional`.
2. **Inference limit.** An inference never supersedes a stated or confirmed memory. A
   conflict places the inference in `uncertain`.
3. **Deterministic conflict.** Two active memories with the same single-valued `subject_key`
   and different values never coexist as active, whatever the model said. An explicit change
   cue, such as `ho cambiato` or `ora lavoro`, makes it an `update`. Otherwise it is a
   `contradiction`. The single-valued list is `user.name`, `user.age`, `user.city`,
   `user.employer`, `user.job`, `user.partner` and `user.birthday`.
4. **Lock.** A locked target is never changed. New information becomes `uncertain` with
   `needs_review`.
5. **Identity.** Information that would change canonical data is stored only with
   `kind = identity_candidate`. It never enters prompts. The Memory Studio offers "Applica al profilo", which creates a
   new character version after the user's review ([Proposals for the card](#proposals-for-the-card)).
6. **Tombstone.** See below.
7. **Somebody else's words**, in a [group](#delivered-in-p237) only, and before the others. What another member says of
   itself is never a fact about the user nor about the member that remembers.

### Deduplication

The fingerprint is a SHA-256 of normalized content: lowercase, accents removed, punctuation
removed, stop words removed, stemmed, tokens sorted. Two memories of the same kind and
subject with a stem-set Jaccard similarity of at least 0.8 also count as duplicates. A negation such as `non` is a stop
word, so a sentence and its negation have one fingerprint. `negated_stems` tells them apart where memories of several
chats meet ([Shared memory](#shared-memory)).

### Deletion and tombstones

Deleting a memory removes its text. A tombstone keeps the fingerprint, subject key, value
hash, source hashes and newest source sequence. A memory the user says is not true keeps its
text and leaves a tombstone too ([Contradictions](#contradictions)), and so does a proposal written in the card
([Proposals for the card](#proposals-for-the-card)).

A candidate is blocked when both hold:

- its fingerprint matches a tombstone, or its subject key and value hash match one;
- every source is at or before `source_max_seq`, or its content hash is listed in the
  tombstone.

A later message that states the same fact is new information, so the memory can return. For a fact about the user only
the user's own message counts: the character still reads the old messages in its prompt and may repeat them. For the
same reason its words alone never bring back a fact about the user that was `superseded`.

### Worked example: a job change

| Moment | Message | Result |
| --- | --- | --- |
| March | "Lavoro allo Studio Rossi." | `user.employer = Studio Rossi`, `stated`, `active`, source 112. |
| June | "Ho cambiato lavoro, ora sono da Verdi & Co." | Rossi becomes `superseded`, `valid_to` June. New `user.employer = Verdi & Co`, `active`, source 480. |
| June | Prompt | Shows only `[sicuro] Lavora da Verdi & Co.` |
| June | "Dove lavoravo prima?" | Past intent. Also shows `[passato] Lavorava allo Studio Rossi fino a giugno.` |
| July | "Non so se resto da Verdi o torno da Rossi." | Reported doubt. Both stay as they are, plus a `temporary` memory that the user is undecided. |

### Delivered in P04.2b

`MemoryConsistencyService` (`services/memory_consistency.py`) applies the rules above to each memory item in the
commit transaction of its run. The decision is the pure `decide` of `lyrveil/memory/consistency.py`; the service reads
its inputs and writes the result. The order for one item is: the provenance check, the effective relation,
deduplication, what the relation and guard 3 ask of each existing memory, then the lock and the inference limit.

- **Provenance check (guard 1).** A `stated` item of kind `user_fact`, `user_preference` or, since P25.7, `boundary`, or
  with a `user.` subject, and no source message by the user becomes `inferred`, so its confidence is capped at 0.6. A
  `stated` `character_fact` with a source message by the character becomes `fictional`.
- **Effective relation.** `new` and `temporary` ignore `target_ref`. An `identity_candidate`, and a temporary item aimed
  at a lasting memory, are stored as new and never change the target. A `duplicate` whose single-valued subject has
  another value is new. A `correction` without a source message by the user is a contradiction. An `update` whose
  subject differs from the target's (both given) is new, and one whose newest source is not newer than the target's
  newest source is a contradiction.
- **Deduplication.** A memory in use (active or uncertain) of the conversation with the same fingerprint, of any kind,
  is the duplicate. Otherwise a memory of the same kind and subject (two empty subjects count as the same) whose
  distinct stems have a Jaccard similarity of at least 0.8, and whose value does not differ, is the duplicate. The
  candidates are the 16 best FTS matches of the item's first 32 stems. An update or correction never counts its own
  target, because negations such as `non` are stop words and leave the fingerprint unchanged; when that target stays in
  use after the guards, the item confirms it instead, since the unique fingerprint index allows only one of them. A
  duplicate adds its sources and raises the importance; a locked one gets the sources only, and one the user wrote by
  hand gets no source (P21.13). Since P25.3 a fact that the user says again also becomes recent
  ([Delivered in P25.3](#delivered-in-p253)).
- **Changes.** `update` and `correction`: the target becomes `superseded`, with `valid_to` set to the new memory's
  `valid_from` and `superseded_by_id`, and keeps its sources; the new memory is `active`. A correction that supersedes
  is stored `user_confirmed` with confidence 1.0. `contradiction`: the target becomes `uncertain`, and the new memory is
  stored `uncertain` in the same `conflict_group_id` (an existing group of a member, or a new one).
- **Deterministic conflict (guard 3).** A lasting item with a value and a single-valued subject is compared with the
  other active lasting memories of that subject that have a value. One with a different value (compared by
  fingerprint, so `Verdi & Co` and `verdi e co.` agree) is superseded when a user source message holds a change cue of
  `backend/src/lyrveil/prompts/it/change_cues.txt`, matched like the significant patterns; otherwise it becomes
  uncertain with the item. Temporary memories and identity candidates are outside this guard, so "questa settimana è a
  Roma" sits next to "vive a Milano".
- **Inference limit (guard 2).** An `inferred` item, unless it is a correction, never supersedes or demotes a `stated`
  or `user_confirmed` memory: that memory keeps its status and joins the conflict group, and the inference is stored
  `uncertain`.
- **Lock (guard 4).** A locked memory is never changed, not even put in a group: the item is stored `uncertain` with
  `needs_review`.
- **Identity (guard 5).** `identity_candidate` memories are stored with their sources but never shown in a prompt,
  never targeted, and never change another memory or the character's card. Code relies on the model's label: a card
  change the model stores under another kind is not detected yet. Since P21.8 the user applies or refuses them
  ([Proposals for the card](#proposals-for-the-card)).
- **Revisions.** Every change to an existing memory first appends its whole row to `memory_revisions` under its current
  version, then moves it to the next `version`. `actor` is `extraction` and `run_id` the run; `reason` is `update`,
  `correction`, `contradiction`, `subject_change`, `subject_conflict` or `inference_conflict`. A duplicate writes no
  revision, except `repeated` for a fact the user says again (P25.3).
- **Expiry.** When a run starts, the conversation's temporary memories in use whose `expires_at` has passed become
  `expired`, each with a revision by `consistency` with reason `expired`. Lasting memories are never touched.
- **Prompt.** The extraction prompt is `extraction.v2` ([Extraction template](prompting.md#extraction-template)): it
  never shows an identity candidate, and shows an uncertain memory as `E2: [incerto] ...`. Since P04.6 it is
  `extraction.v3`, which also lists the open threads of the conversation state, and since 2026-12-09 `extraction.v5`
  ([Extraction template](prompting.md#extraction-template)).
- **Event and result.** After a committed run, `memory.conflict` with `memory_id` and `conversation_id` is published for
  each new memory stored `uncertain` when the highest importance among it and the memories it conflicts with is at
  least 3. The job's result adds `memories_superseded`, `memories_uncertain` and `conflict_ids`, and `deferred_items`
  now counts only relationship events. Since P04.6 relationship events are applied, `state_events` counts the state
  rows a run wrote, and `deferred_items` counts only a proposed `current_topic`.
- **Later.** The Memory Studio shows a contradiction since P04.9a, and the user settles it there since P21.7
  ([Contradictions](#contradictions)). The labels of the reply prompt came with P04.3 and P04.5, and invalidation with
  P04.7. Only Italian has
  change cues, so in another language a changed single-valued value always becomes a contradiction. Tombstones came
  with P04.2c.

`tests/unit/test_memory_consistency.py` holds T-MEM-04, T-MEM-14 and the other rules of `decide`;
`tests/integration/test_memory_extraction.py` holds T-MEM-10 to T-MEM-13 and the extraction half of T-CON-05
([Testing](testing.md#memory)).

### Delivered in P25.3

A fact the user says again counts as said now. Before, a duplicate added a source and left the memory as old as it was,
so a taste repeated each month faded like one said once.

- **When** (`is_said_again` in `memory/consistency.py`). The item is a duplicate, and a source message by the user was
  written at least 12 hours after the memory last changed. Sooner, the memory is still recent. Five cases change nothing
  more than before: a repetition by the character, whose prompt holds the memory; a fact the model only infers from the
  user's words; an older message that a re-evaluation reads; a locked memory; and a text that denies the memory, such as
  the same words with another negation, which share the fingerprint and say the opposite. These can still raise the
  importance of a memory that is not locked, but no longer touch `updated_at`: the character would keep a memory recent
  by repeating it.
- **What** (`repeat_memory`). A revision by `extraction` with reason `repeated`, so the history in the Memory Studio says
  **Ripetuto da te** with the day. The importance goes one step up, to 4 at most: from 5 on a memory enters every
  prompt, and only the model's own reading or the user decides that. A temporary memory lasts from the new message, by
  the rule of a new one. The text, the status and the row stay.
- **Why `updated_at`.** The revision sets it, as each revision does, and recency reads it. The list of the Memory Studio
  puts the memory first and its history says why; the extraction prompt shows it among the most recently changed, which
  helps to recognize the next repetition. The date of the newest source message would not do: a memory by hand has no
  source, and the history would say nothing.
- **What keeps its own date.** `valid_from`, from which `(detto lunedì)` comes, stays the day the fact was first said,
  with two exceptions. A text that counts from its day, such as "Domani ha un esame", takes the day of the new message
  when it is said again in the same words. A memory by hand takes it too, because it has no source that could tell the
  chats of a pool when the user last said it. The other memories of a pool still count from their source messages.
- **Limits.** Editing or deleting the message that repeated a fact does not make the memory old again; when it was its
  only valid source, the memory is invalidated as always. The effect on the answers is not measured.

`tests/unit/test_memory_consistency.py` and `tests/integration/test_memory_extraction.py` hold T-MEM-30.

### Delivered in P04.2c

User edits and deletions (`MemoryService`, `services/memories.py`) and guard 6 in `MemoryConsistencyService.apply`.

- **Edit.** Changes the text, subject, value or importance (text 1 to 280 characters, importance 1 to 5). The whole row
  as it was goes to `memory_revisions` with `actor = user`, `reason = edit` (`importance` when nothing
  else changes) and no run; the memory moves to the next
  version, its fingerprint follows the new text and its index row is refreshed. Status, provenance, confidence, lock and
  sources are kept: a locked memory can be edited, since the lock only stops automation. An edit that alters nothing
  writes nothing. A new text equal to another memory in use of the same owner is refused with `ConflictError`.
- **Delete.** One transaction adds the tombstone and removes the memory row, its revisions, sources and index row. The
  tombstone keeps the fingerprint, subject key, the fingerprint of the value as `value_hash`, the sorted content hashes
  of the sources and the seq of the newest source; no text. A memory with no source takes the seq of the
  conversation's newest message (at least 1), so no message already written can bring it back, not even one that no
  extraction has read yet (the cursor until P25.7). A memory it had superseded stays superseded and loses the link.
  When the deleted memory was in use in a conflict group, the last memory left there leaves the group by the rule of
  [Repairs](#delivered-in-p047), reason `conflict_cleared`, since nothing contradicts it any more (P21.7).
- **Guard 6.** Runs after `decide`, so only an item that would store a new memory can be blocked; an item that repeats a
  memory in use is a duplicate and adds its sources. The tombstones read are those of the same character and
  conversation with the candidate's fingerprint, or with its subject key and value hash. The item is blocked when every
  source is at or before `source_max_seq`, or has a content hash the tombstone lists (`consistency.is_blocked`); a
  single source that is newer and has new content lets it through. A blocked item writes nothing and is counted in
  `blocked_items` of the job result; nothing else is returned to the model. Since P25.3, for an item about the user (by
  the rule of guard 1) only the user's messages count as sources here, so without one every matching tombstone blocks
  it, and so does a `superseded` memory with the same fingerprint, or the same subject key and value (`was_replaced`).
- **Not delivered.** Tombstones for shared memories (the scope is not written yet), and tombstones for
  episodes. A window never holds a message at or before the cursor, so in the running pipeline a block shows up
  when the model restates a deleted fact from a message with the same content, or when a re-evaluation (P04.7)
  analyzes old messages again; the same-source case is covered by calling `apply` directly.

`tests/integration/test_memory_extraction.py` holds T-MEM-08 and T-MEM-09 and `tests/unit/test_memory_consistency.py`
the pure `is_blocked` ([Testing](testing.md#memory)).

### Delivered in P25.7

**Ricorda questo** on a message of the chat writes a memory by hand (`MemoryStudioService.remember`,
`POST /messages/{id}/remember`). The user sees the text before it is saved, so no model decides what was meant.

- **What it writes.** The memory of **Aggiungi ricordo** (P21.13): `user_confirmed` with confidence 1.0, lasting, in the
  message's chat, with no subject, no value and no source. Its importance is 4, above an ordinary fact and under 5,
  which enters every prompt. Its text passes the same limits and the same content guard. There is no job and no wait: the
  next reply can already use it.
- **The text and the kind.** The dialog starts from the words of the message after the name of who wrote them,
  `Marta: «Sono allergica alle noci»`, because the first person alone would read as the character's own. The user can
  rewrite it. A message of the character gives a fact about the character, an event, a promise, a decision or an open
  thread, never a fact, a taste or a limit of the user: the server refuses it.
- **No source.** The memory rests on the user's word, so editing, deleting or regenerating the message does not touch it,
  and the dialog says so. The cost is that the Memory Studio cannot show which message it came from.
- **The day.** `valid_from` is the moment of the request. For a text that counts from its day, such as "Domani ha un
  esame", it is the day of the message, from which `(detto lunedì)` comes. Then `created_at` says when the user wrote it:
  a message between the two is still older than the memory, and a choice made in another chat of the pool before the
  request does not hold against it.
- **Once.** A memory in use with the same words is not written again. An active one becomes a memory by hand, with a
  revision `confirm`: certain, lasting, importance 4 or more, with no source. Asking again writes nothing. An `uncertain`
  one stays as it is, and the chat sends the user to **Conflitti**, because the choice concerns another memory too. The
  same words with the opposite meaning, a proposal for the card, and a fact about the character where this one is about
  the user are refused.
- **What the message gave before.** The dialog lists the memories in use that rest on the message
  (`GET /memories?message_id=`), and **Tieni questo** remembers one with its own words. This is what stops the same fact
  from being kept twice in other words. A memory by hand has no source, so it is not in that list: asking twice for one
  message with two different texts gives two memories.
- **Older messages.** The extraction reads the message later, in its own window. The same fact finds the memory by hand
  and changes nothing, and one that contradicts it is stored as history ([Delivered in P04.7](#delivered-in-p047)).

`tests/unit/test_memory_consistency.py`, `tests/integration/test_memory_studio_api.py`,
`tests/integration/test_memory_retrieval.py`, `conversation-screen.spec.ts`, `remember-message.spec.ts` and
`tests/e2e/specs/conversation.spec.mjs` hold T-MEM-34.

### Delivered in P23.4

What a character remembers in a group is its own ([ADR 0090](decisions/0090-group-conversations.md)). The messages are
common, everything that extraction writes from them is not. What a group adds to the extraction prompt is in [Delivered
in P23.7](#delivered-in-p237).

- **The key.** `MemberKey` (`lyrveil/domain/conversations.py`) is a chat and one of its characters. Every function that
  reads or writes memories, episodes, runs, the cursor or the state takes it, so no query can filter by chat alone.
- **Extraction.** `queue_extraction_if_due` checks each member against its own cursor and queues one job for each that
  is due. A run writes for its member only. The run of a window is unique in its chat, so the hash of a member after the
  first also covers its id (`member_hash`); the first one keeps the plain hash, which is that of every one-to-one chat.
- **Idle flush.** One member at a time, the chat that went quiet last first. Since P33.4 one unread message is enough
  for a member that has left ([below](#written-in-p334)).
- **Invalidation.** A changed message is weighed for every member: its memories and episodes, its state, and one
  re-evaluation for each member whose cursor has passed the message.
- **Ricorda questo.** Every member remembers what the user wrote, because all of them read it, and only the author
  remembers from its own message. All of them take the memory or none does: a refusal for one refuses it for all.
- **Shared memory.** A group with the switch on is in the pool of each member, with its other chats that have the same
  persona. A member never reads what another one keeps in the same group.
- **Deletion.** Deleting a character deletes its groups too, and with them what the other members remember of them.
  The photos of the other members stay in the gallery.

### Delivered in P23.7

How a member of a group reads the messages of the others. No real model has read these prompts yet.

- **Names.** Each line of the window has the first name of who wrote it (`prompt_messages` in
  `lyrveil/prompts/extraction.py`), for the extraction and for the summaries.
- **Extraction.** The prompt of a group is `extraction.v5` with its [own rules and an example](prompting.md#in-a-group),
  and its runs record the version `extraction.v5.group.v1`. A chat with one character sends the same bytes as before.
- **Guard 7** (`as_kept_by` in `lyrveil/memory/companions.py`). A model that reads three voices takes one for another,
  so code looks at who wrote the sources of each item, before every other rule:

  | The model proposes | From | It becomes |
  | --- | --- | --- |
  | A fact of the character | The words of another member, or the user's when they call only another by name | A fact of the story, `fictional`, about that member |
  | A fact or a taste of the user | The words of another member alone, and nobody names the user | The same: that member was most likely speaking of itself |
  | A change of the card | A message that calls only another member, or its answer | Nothing. The one who was asked has its own run |
  | A promise, a decision or a fact of the story that names nobody | The words of another member alone | The same item, with that member's name before the text |
  | A change of the relationship | The words of others alone | Nothing |

  An item moved to the story loses its subject, its value and its target, so it never touches a memory of the user. When
  the user's name is there, guard 1 judges as always. When two other members are among the sources and the text names
  nobody, the item is dropped. What is dropped counts in `dropped_items`.
- **Summaries.** One chain for the chat, which every member reads. The prompt names all the characters and asks who did
  what; its version is `summary.v1.group.v1`.
- **Tests.** T-GRP-06, which passed on 2026-12-25. [T-QLT-06 with `group`](consistency-engine.md#in-a-group), for the
  models, has not run yet.

### Written in P33.4

What a character remembers when it came later or has left ([ADR 0120](decisions/0120-larger-groups.md)). A character was
there from the message after its `joined_seq` to its `left_seq`
([`conversation_members`](data-model.md#conversation_members)), and nothing of the rest of the chat becomes a memory, an
episode or a change of the state of that one. It is a rule of the code and not of the prompt.

- **Extraction.** The cursor of a member starts where it came. For one that left the messages end where it left
  (`unread_messages`): it still reads what it was there for, when it is due or when the chat goes quiet, and then
  nothing asks for it again (`quiet_members`). When the chat goes quiet one message is enough for it, where the others
  need four (`least_after_quiet`): no other will ever come for it, and its last ones are often the goodbye. The two
  messages that a window shows for context begin where the member came too.
- **Re-evaluation.** An edited message is weighed again only for who was there when it was written, and the range is cut
  to the messages that the member was there for (`Member.present_between`). The run cuts it a second time, because a job
  can be older than the last change of who is in the group. So a message from before a member came stays out also when
  it is edited months later, although the member's cursor is past it.
- **A version written after a member left.** A message is known by its number, and a new version keeps it. So whoever
  has left is moved to before the message (`leave_before`), in the transaction that stores the first words of the new
  version, before anybody can read them. Then:
  - What rested on the old version alone is invalidated for the member too, as for the others, when the new one is asked
    for. The member does not weigh the message again, neither then nor when the user chooses the old version afterwards.
  - The summaries that cover the message are written again, and name who was there for the others.
  - Its cursor can stay past its last message: nothing is read twice, and nothing after it.
  - A version that is stopped or fails before its first words leaves the member where it was. When the chat shows the
    old words again, the member weighs them again.
  - A reply that is written only when the message is sent again, after a full queue, follows the same rule. One limit
    stays: when the member was there also for a later message that the chat shows, it keeps its place and can read that
    reply, because one number cannot leave out a message in between.
  - A message edited by the user is not a new version in this sense: it corrects what was said when the member was
    there, so that one weighs it again.
- **Names.** The prompt of a window, and that of a summary, name the characters that were there for its messages, not
  those of today.
- **Invalidation.** It reaches the memories, the episodes and the state of a member that left, as those of the others.
- **Ricorda questo.** What the user wrote is remembered by the members that were there for that message, and what a
  character wrote by that one alone, also when it has left.
- **What it reads.** A member that came later has the whole chat and its summaries in the prompt, and one line that says
  that it was not there at the start ([Groups](prompting.md#groups)). Its memories and its relationship start when it
  comes.
- **Shared memory.** Whoever joins a chat that shares its memories brings what it remembers of its other chats that
  share them and have the same persona, as in any chat with that switch on.
- **Tests.** T-GRP-17. Those without a database passed; the others wait for the `integration` level.

## Retrieval

### Stemming

FTS5 has no Italian stemmer, so Python prepares the text:

1. Normalize with NFKC and lowercase, and remove accents.
2. Split into word tokens with the `[^\W_]+` pattern (letters and digits).
3. Remove stop words, from a list stored per language in the repository.
4. Stem with `snowballstemmer`: `italian`, `english`, `french`, `german`, `spanish`.

The indexed column stores the stems. The tokenizer `unicode61 remove_diacritics 2` handles
accents in the index too. Queries use the same steps. Each stem is quoted and joined with `OR`, so raw user
text never reaches FTS query syntax. Unknown languages skip the stop-word and stemming steps.

Delivered in P04.1 (`lyrveil.memory.text`):

- Accents are folded in step 1, before stemming, so `perché` and `perche` give the same stem even where a stemmer
  would treat the two spellings differently. The stop-word files are folded the same way when read.
- The language is the primary subtag of the memory's tag (`it-IT` gives `it`). The lists are
  `backend/src/lyrveil/memory/stopwords/<code>.txt` for `it`, `en`, `fr`, `de` and `es`: one word per line, `#`
  comments, elided forms such as `dell` or `l` without the apostrophe. They are a starting point: P04.10 tunes them
  against the retrieval evaluation.
- `match_query(text, language)` returns the quoted, distinct stems joined with `OR`, or `None` when no word is left.
  Words such as `AND`, `NOT`, `NEAR`, a column filter (`content_stem:x`), a star or a quote become plain words.
- Tests: `tests/unit/test_memory_text.py` covers T-MEM-06 and T-MEM-07 against a real in-memory FTS5 table, and
  `tests/integration/test_memory_index.py` the index rows of a migrated database.

### Retrieval contract

The brief's `retrieveRelevantMemories` is `retrieve_relevant_memories` in Python, following
PEP 8. `FtsMemoryRetriever` is the 1.0 implementation.

```python
@dataclass(frozen=True)
class RetrievalQuery:
    character_id: str
    conversation_id: str
    text: str                       # Latest user message and the two turns before it
    topic: str | None               # What the last extraction run said the chat is about
    language: str
    token_budget: int
    now: datetime
    include_shared: bool            # conversations.shares_memory: opens the pool and the shared scope
    past_intent: bool               # The user is asking about the past
    previous_ids: frozenset[str]    # Selection used for the previous reply
    max_items: int = 24
    zone: tzinfo | None = None      # Dates the memories that need it; None while real time is off
    known_ids: frozenset[str] = frozenset()  # The memories of the user's profile, which are not returned
    quotes_before: int = 0          # Only messages before this seq may be quoted; 0 asks for no words
    user_name: str = ""             # Whose words they are


class MemoryRetriever(Protocol):
    def retrieve_relevant_memories(self, query: RetrievalQuery) -> RetrievalResult:
        """Return the best memories and episodes that fit `token_budget`.

        Results always belong to `character_id`, and to `conversation_id` or, when
        `include_shared` is true, to the chats that share their memories with it or to
        the shared scope, and never name one of `known_ids`. Each item holds its score
        parts for diagnostics. An empty result is valid. Raises only on a database failure.
        """
```

A semantic or hybrid retriever implements the same Protocol. No caller changes.

### Candidates

SQL filters always apply, before any ranking:

- `character_id` matches;
- `conversation_id` matches, or is in the pool of [Shared memory](#shared-memory), or `scope = shared`, the last two
  only when `include_shared` is true;
- `status IN ('active', 'uncertain')`, plus `superseded` when `past_intent` is true;
- not expired;
- `kind <> 'identity_candidate'`.

Candidates come from two routes: up to 64 FTS matches, and up to 16 standing memories that
apply regardless of the words used (locked memories, importance 5, `boundary`, and active
`promise` and `open_thread` kinds). In a pool the standing memories of the chat itself come
first, and the values of every single-valued subject that a candidate has are added, sure or in
doubt, each with the rest of its doubt, so that a newer value in other words is not missed.

### Scoring

```text
score = 0.40 fts + 0.20 importance + 0.15 recency + 0.10 topic + 0.10 kind + 0.05 confidence
score = score × status_factor
score = min(1, score + 0.10 if locked + 0.05 if in previous_ids)
```

| Part | Formula |
| --- | --- |
| `fts` | 0 without a match. With a match, `0.5 + 0.5 × (s - s_min) / (s_max - s_min)`, where `s = -bm25(memory_fts, 0.0, 2.0, 1.0)` over this candidate set (one weight per column, including the unindexed identifier), and 1.0 when all are equal. BM25 gives near-zero values on small tables, so absolute values cannot be used. |
| `importance` | `(importance - 1) / 4` |
| `recency` | `exp(-ln2 × age_days / 30)` on `updated_at`, which a fact [said again](#delivered-in-p253) renews. Floor 0.5 for locked memories and importance 5. |
| `topic` | Share of the current topic's stems found in the memory. The topic is the one the last extraction run named, or none ([Delivered in P04.6](consistency-engine.md#delivered-in-p046)). |
| `kind` | `boundary` 1.0, `promise` 0.9, `open_thread` 0.9, `user_preference` 0.8, `user_fact` 0.8, `decision` 0.7, `narrative_event` 0.6, `character_fact` 0.6 |
| `confidence` | The stored value. |
| `status_factor` | `active` 1.0, `uncertain` 0.8, `superseded` 0.7 |

All weights are settings (`memory.retrieval.*`). The bonus for `previous_ids` keeps the
selection stable between turns, which keeps the prompt prefix stable and the reply fast.

### Selection

1. Sort by score, highest first.
2. For one subject keep the best memory. Members of one conflict group stay together.
3. Allow at most 6 items per kind and 3 episodes.
4. Add items while their token cost fits the budget, up to `max_items`.
5. Update `last_used_at` and `use_count` after the reply is committed.

### Past intent

`past_intent` is true when the latest user message matches a cue list stored per language.
Italian examples: `prima`, `una volta`, `l'anno scorso`, `ai tempi`, `ti ricordi quando`,
and imperfect forms with `lavoravo` or `abitavo`.

### Prompt rendering

```text
Ricordi pertinenti:
- [sicuro] Lavora da Verdi & Co. da giugno.
- [incerto] Forse ha un fratello di nome Luca.
- [storia] Avete trovato una mappa nascosta al porto vecchio.
- [per ora] Questa settimana dorme da sua sorella.
- [passato] Lavorava allo Studio Rossi fino a giugno.
- [episodio] La notte al faro: siete rimasti svegli a parlare del suo trasloco.
- [sicuro] Ha un colloquio domani. (detto sabato 7 novembre)
```

The last line is of P21.5 ([ADR 0078](decisions/0078-a-memory-shows-the-day-it-was-said.md)). While real time is on, a
text that holds a word of `prompts/it/relative_dates.txt`, such as `domani`, `sabato` or `appena`, shows the day of its
newest source message, or of the episode, with the year when it is not the current one. Other lines show no day.

Written in P25.5 and not yet measured ([ADR 0098](decisions/0098-the-users-own-words-beside-a-memory.md)): the best two
memories at most also bring the user's own words, on a line of their own:

```text
- [sicuro] Ha litigato con sua sorella per la casa della nonna.
  Parole di Anna, sabato 7 novembre: «Ieri ho litigato con mia sorella per la casa della nonna. Non ci parliamo più!»
```

- **Which memories.** `[sicuro]`, of kind `user_fact`, `user_preference` or `decision`, learned in this chat, contested by
  nothing, with two stems or more in common with the query and an `fts` part of at least 0.75. `_quoted` in `services/memory_retrieval.py` chooses them after the
  selection, so the words use only the tokens that the lines leave of `token_budget`. `token_cost` of the item covers
  both lines.
- **Which messages.** `quotable_messages` (`persistence/memory_retrieval.py`): the user's own, in this chat, neither
  deleted nor edited since, before `quotes_before`, which the builder sets to the first message after the newest
  summary. A message is left out when another memory of it no longer holds, is not sure or is in the profile, when a
  memory of it was deleted, and, while another chat shares with this one, when it gave any other memory. So is the
  transcript of a voice note that the user did not correct.
- **Which words.** `best_words` (`memory/quotes.py`): whole sentences, at most 160 characters, never a question or a
  gesture, and only when they add something to the memory.
- **Reduction.** `quotes` is the first of `REDUCTION_ORDER`, before the examples: it removes the words of one memory at a
  time, the lowest first.
- **Record.** `memory_refs` says `quoted` for the memory, never the words.

| Label | Applied to |
| --- | --- |
| `[sicuro]` | `stated` or `user_confirmed`, `active` |
| `[incerto]` | `inferred`, or `uncertain` status |
| `[storia]` | `fictional` |
| `[per ora]` | `temporary` |
| `[passato]` | `superseded` under past intent |
| `[episodio]` | Episodes |

### Delivered in P04.3

The contract is `ports/memory_retriever.py` (`RetrievalQuery`, `RetrievalResult`, `RetrievedMemory`, `ScoreParts`,
`MemoryRetriever`). `FtsMemoryRetriever` is `services/memory_retrieval.py`, over the SQL of
`persistence/memory_retrieval.py` and the pure rules of `memory/retrieval.py`.

- **Scope.** Every candidate query filters in SQL by character, then by conversation, or by its pool (P21.6) and
  `scope = shared` when `include_shared` is true **and** the conversation belongs to the character with
  `shares_memory = 1`, so a wrong flag alone reads nothing shared; the persona of the other conversation, or the
  shared memory's `persona_id`, must also equal the conversation's. Statuses, expiry (`expires_at` after `now`) and
  `identity_candidate` are filtered in the same query. Episodes have no shared scope and are read for their own
  conversation and its pool.
- **Candidates.** Up to 64 FTS matches of the query's stems (at most 48 distinct stems), up to 16 standing memories, the
  other uncertain members of any conflict group a candidate belongs to, and up to 16 matching active episodes. A query
  with no searchable word gets the standing memories only.
- **Scoring** as in the table above, with the weights normalized to a sum of 1. BM25 is normalized separately for
  memories and episodes, since they come from two indexes. Not in the table and decided here: an episode scores kind
  0.6 (like `narrative_event`), confidence 1.0 and status factor 1.0, and its content is `title: description`; `topic`
  compares the stems of the topic with those of the text and subject key; a future `updated_at` counts as age 0.
- **Selection.** Ties go to memories, then to the identifier. A superseded memory under past intent does not compete
  with the memory in use of its subject, so `[passato]` can stand beside the current fact. A conflict group enters
  whole or not at all. A unit that does not fit the budget, `max_items` or a cap per kind is skipped, and smaller ones
  after it can still enter. The budget covers the item lines, not the block header, which is the context builder's.
- **Token cost.** Each line `- <label> <content>` is priced by an injected function. The default,
  `estimate_tokens`, is one token per three characters plus one, rounded up: it only packs the block, and the final
  prompt is still counted by the runtime and reduced from the lowest scores ([Token counting](#token-counting)).
- **Past intent.** `is_past_intent` in `memory/retrieval.py` reads `prompts/it/past_cues.txt`; other languages have no list
  yet, so they never have past intent.
- **Use counters.** `FtsMemoryRetriever.record_use` sets `last_used_at` and adds 1 to `use_count`, leaving `updated_at`
  alone, so use does not count as recency. Since P04.5 `ChatInferenceService` calls it after each reply is announced.
- **Not delivered.** The `memory.retrieval.*` settings as user settings (the weights are a `RetrievalWeights` argument
  for now), and past-intent cues outside Italian. Since P04.5 replies call the retriever and render block 5
  ([Delivered in P04.5](#delivered-in-p045)).

`tests/integration/test_memory_retrieval.py` holds T-MEM-05, T-MEM-15, T-CON-01, T-CON-02 and T-MEM-22;
`tests/unit/test_memory_retrieval.py` the pure rules ([Testing](testing.md#memory)).

## Contradictions

| Situation | Recognized as | Result |
| --- | --- | --- |
| Nothing similar exists | New information | Insert |
| Same fact, same value | Duplicate | More sources. Recent and a little stronger when the user says it again |
| A later message changes a single-valued fact | Update | History kept, new version in use |
| Values conflict, with no clear change | Contradiction | Both uncertain, shown as uncertain |
| "Questa settimana sono a Roma" | Temporary | Expires, and the lasting fact stays |
| "No, non ho detto questo: ho due gatti" | User correction | Previous memory superseded, new one confirmed |

The Memory Studio lists conflicts, and the user says which memories are true (`POST /memories/{id}/resolve`, P21.7,
[ADR 0080](decisions/0080-the-user-settles-a-contradiction.md)). History is never silently
removed, and source references stay in place.

- **Doubt.** The memories in use of one chat that contradict each other, directly or through another one, with at least
  one `uncertain` (`memory/doubts.py`). Two memories contradict each other when they are in the same conflict group, and
  when they are lasting and have different values of one single-valued subject, also when one is locked, which guard 4
  records in no group. Every uncertain memory is in exactly one doubt, alone when nothing tells what contradicts it, as
  when a locked memory of a subject with many values does; an `identity_candidate` is in none.
- **True.** A revision by `user` with reason `resolve_kept`, then `active`, `user_confirmed` with confidence 1.0, out of
  the group, the review flag cleared. Memories kept with one subject lose the subject and the value, and their index rows
  are refreshed, because a prompt takes one memory of each subject. A single-valued subject stays when they all give the
  same value: guard 3 still needs it to see a later change.
- **Not true.** A revision by `user` with reason `resolve_refuted`, then `contradicted` until now, out of the group, the
  review flag cleared, and a tombstone like the one of a deletion ([Delivered in P04.2c](#delivered-in-p042c)): the same
  messages cannot bring the memory back, a later one can. The tombstone holds no subject and value when a true memory of
  the doubt has the same ones, or it would block that one too when its message is edited and read again. A memory it had
  superseded stays superseded. While the chat shares its memories the same fact stays out of the prompt also when it
  comes from another chat ([Shared memory](#shared-memory)).
- **All or nothing.** One transaction works out the doubt again and refuses a choice that does not name exactly its
  memories, because an extraction may have added one meanwhile. A locked memory changes like the others: the lock only
  stops automation.

## Proposals for the card

An `identity_candidate` memory in use asks to change the character. No prompt shows it, in any chat, and nothing applies
it but the user, in the Memory Studio's **Proposte** tab (P21.8,
[ADR 0081](decisions/0081-a-proposal-changes-one-card-field.md)).

- **Suggestion.** `services/proposal_rules.py` works out, each time the list is read, the field of the card, the text
  and the photo tag, by the first rule that fits: the last part of the subject names the field (`character.age`,
  `lavoro`); the value is only an age ("40 anni", "trent'anni"); the value is exactly a tag of the vocabulary or an
  Italian alias of it ("barba" is **Viso** with `beard`; a name such as "Viola" is no hair color unless the subject is
  the hair); a text with no subject states one adult age after a verb. When the subject is the age and the memory gives
  no clear adult one, the text starts empty. A memory that says what the character no longer has gets no tag: one with a
  negation or, for the face, the accessories and the distinctive marks, with a verb such as "si è rasato la barba". When
  no rule fits there is no field. Nothing is stored.
- **Fields.** First and last name, age, occupation, setting, narrative identity, a new trait, and the seven texts of the
  look. The box of a description starts from the text of the card with the new one after it.
- **Applied.** One transaction (`services/profile_proposals.py`) writes the reviewed text in the field and the tag in
  its slot, as a card version with actor `proposal`, then a revision of the memory by `user` with reason
  `applied_to_profile`, `superseded` until now with the review flag cleared, and a tombstone like the one of a deletion.
  The memory keeps its text and sources, and replaces nothing. A card that said so already keeps its version.
- **Refused.** **Ignora** is the deletion of the memory ([Deletion and tombstones](#deletion-and-tombstones)).
- **What stays.** Older memories, summaries and messages that say the opposite are not changed.

## Progressive summaries

Each checkpoint covers a message range. Originals are never replaced.

| Rule | Value |
| --- | --- |
| Recent tail excluded from summaries | The newest 30 messages, or fewer when the last prompt could not show them all |
| Level 0 chunk | 40 messages, or at least 2400 tokens. At once, whatever its size, when the last prompt left out a message with no summary ([ADR 0096](decisions/0096-no-message-is-forgotten-in-silence.md)) |
| Rollup | When 6 consecutive checkpoints of one level exist, the oldest 4 become one checkpoint of the next level. Their rows stay. |
| Eligibility | `LLM_READY` only, never in image mode, never causes a mode change |
| Cursor | `last_summarized_seq` advances with the checkpoint in one transaction |

Output:

```python
class SummaryResult(BaseModel):
    schema_version: Literal[1]
    text: Annotated[str, StringConstraints(max_length=1600)]
    events: list[str]
    decisions: list[str]
    relationship_changes: list[str]
    unresolved: list[str]
    key_facts: list[str]
    source_seqs: list[int]
```

Re-summarizing a range creates a new version and marks the old one `superseded`.

### Choosing summaries for a prompt

The budget is `context.summary_target_tokens`. The builder takes:

1. The newest level-0 checkpoint before the recent messages.
2. The newest rollup of each level, from the highest down, each if it fits. Two chosen checkpoints never overlap.
3. With the room left, earlier checkpoints of the chosen levels, the lowest level first, walking backward while they
   fit and the coverage of the level stays contiguous.

This order is of P21.4 ([ADR 0077](decisions/0077-the-old-story-in-the-prompt-of-long-chats.md)). Before, the walk of
step 3 came second and a rollup entered only when it cost at most 200 tokens, which in practice kept the old story of a
long chat out of the prompt.

`invalidated` checkpoints are never used. A gap in coverage is allowed and is logged in the
prompt assembly.

### Delivered in P04.4

`SummaryService` (`services/summaries.py`) is the `summary_checkpoint` handler. The output schema is
`lyrveil/domain/summaries.py` (`SummaryResult` as above, with `text` of 3 to 1600 characters and at most 8 entries of 3
to 200 characters per list); the prompts are `lyrveil/prompts/summary.py`, version `summary.v1`, at temperature 0.3 and
`max_length` 700 ([Structured tasks](prompting.md#structured-tasks)). The pure rules are `lyrveil/memory/summaries.py`,
the SQL `lyrveil/persistence/summaries.py`, the table `conversation_summaries`
([Data model](data-model.md#conversation_summaries)).

- **Triggers.** After each reply is stored, in the transaction that also checks the extraction trigger, and after each
  finished run. A `summary_checkpoint` job is queued when a chunk or a rollup is due and no summary job of the chat is
  queued or running. The job needs `llm` and is background work, so it waits in image mode and with no runtime ready,
  and never causes a mode change.
- **Chunk.** The readable messages after `last_summarized_seq`, up to the first reply still pending, leaving out the
  newest `summary.recent_tail_messages` (30) readable messages of the chat. A chunk takes the first
  `summary.chunk_messages` (40) of them, or fewer when their cost reaches 2400 tokens first; with neither reached,
  nothing is due, unless the last prompt left a message out ([Delivered in P25.2](#delivered-in-p252)). Cost is `estimate_tokens` of each message, a high estimate. The range runs from the cursor plus one to
  the last message taken, so passed-over messages (deleted, failed, empty, system) fall inside it and consecutive
  chunks are contiguous. The cursor moves to the end of the range in the transaction that stores the checkpoint.
  Both settings are constructor values (`SummarySettings`, refused outside 20 to 100 and 10 to 100) until the settings
  store exists.
- **Rollup.** At each level, the active checkpoints that start after the end of the newest active checkpoint of the next
  level form runs of contiguous ranges. The first run of at least 6 gives its oldest 4 to the model, which writes one
  checkpoint of the next level over their whole range. The merged rows stay as they are and `active`. Six level-1
  rollups merge into one of level 2 the same way.
- **Versions.** A job whose payload is `{"from_seq", "to_seq"}` summarizes that level-0 range again: the new row takes the
  next `version`, the active row of the range becomes `superseded`, and the cursor stays. A checkpoint is never
  overwritten: a trigger of the table refuses an UPDATE of anything but `status`. Rollups over a range that is
  summarized again are not recomputed.
- **Idempotency.** The commit reads the covered messages (or the checkpoints to merge) again. If the cursor moved, a
  message of the range changed (`source_hash` is the hash of message id, active variant id and content hash) or the
  rollup due is no longer the same, nothing is written and the job ends `superseded`, after the trigger is checked again.
  Invalid output refused twice fails the job with `STRUCTURED_OUTPUT_INVALID`, retried after 1 and 5 minutes
  ([Retry policy](backend.md#retry-policy)); a runtime failure goes through for the scheduler to retry. Neither writes
  anything or touches the cursor.
- **Stored.** `text`, the lists of `SummaryResult` and `source_seqs` (the cited messages inside the range, ascending;
  others are dropped) in `content_json`, `source_hash`, `prompt_version` and `token_count`, counted by the runtime
  tokenizer.
- **Choosing summaries.** `choose_summaries` implements the three steps above, in the order of P21.4: the newest
  level-0 checkpoint before the recent messages, the newest active rollup of each level that fits, then earlier
  checkpoints of those levels while each ends right before the one after. It returns the gaps in coverage for the
  prompt assembly to log. Since P04.5 every reply prompt calls it, through `active_summaries`.
- **Not delivered.** The `summary.*` settings as user settings. Rollups are built from the checkpoints' text and lists,
  not the original messages. Since P04.7 an edited or deleted covered message invalidates its checkpoints and queues the
  range again ([Delivered in P04.7](#delivered-in-p047)).

`tests/integration/test_summaries.py` holds T-MEM-16 and the scheduler half of T-MEM-17; `tests/unit/test_summaries.py`
the policy half of T-MEM-17 and the pure rules ([Testing](testing.md#memory)).

### Delivered in P25.2

No message lies between the newest summary and the history with nobody taking care of it
([ADR 0096](decisions/0096-no-message-is-forgotten-in-silence.md)).

- **What the prompt showed.** The stored assembly of each reply has `history_from`: the seq of the oldest message in
  block 7, or the current message's when the history is empty (`Assembly.recent_from`). It is known after every
  reduction, so it counts the lore that woke up, the model, its window and its launch level.
- **When.** `next_chunk` takes the `history_from` of the chat's newest assembly. When a readable message after
  `last_summarized_seq` comes before it, a chunk is due at once, also in a chat with fewer than 30 messages. The
  trigger and the job read the same row, so they find the same chunk.
- **What.** The chunk starts at the cursor, as always, and goes on into the older half, in tokens, of what the prompt
  showed. At least the newest 4 messages stay word for word. The limits of 40 messages and 2400 tokens hold; when one
  of them stops the chunk before the hole is closed, the next chunk is due at once.
- **Why no message falls in between.** After a reply, a message is before `history_from` or not. If it is, the chunks
  run until the cursor passes it. If it is not, that prompt showed it. The history takes the newest messages that fit
  and stops at the first that does not, so the messages it shows have no hole.
- **After a change.** When the job that an edit or a deletion queued has failed, or found the queue full, the next
  trigger names the range again (`range_without_summary`), unless all its messages are deleted.
- **Diagnostics.** `coverage_gaps` reports the messages before the history also when the prompt has no summary.
- **Limits.** The reply that first leaves a message out is written without it. A proactive message stores no assembly, so
  the next reply finds what it left out. An assembly stored before P25.2 has no `history_from` and changes nothing.

The same three test files, with `tests/integration/test_context_builder.py`, hold T-MEM-29.

## Context composition

`ContextBuilder` builds the blocks below. `PromptFormatter` places them in four parts, from most to
least stable ([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)):

1. **Stable system text**: blocks 1, 2, 3 and 6.
2. **History**: block 7, as plain turns.
3. **Dynamic context**: blocks 4, 5 and 9, in a fixed frame inside the last user turn.
4. **Current message**: block 8.

| # | Block | Part | Priority when over budget | Min | Target | Max |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | Global instructions | Stable | Never reduced | 250 | 350 | 450 |
| 2 | Canonical identity | Stable | Required fields never reduced | 250 | 700 | 900 |
| 3 | Communication profile | Stable | Examples cut first | 80 | 350 | 500 |
| 4 | Conversation state and time | Dynamic | Details reduced late | 60 | 200 | 300 |
| 5 | Relevant memories | Dynamic | Lowest scores cut | 0 | 900 | 1400 |
| 6 | Contextual summary | Stable | Older parts cut | 0 | 600 | 900 |
| 7 | Recent messages | History | Oldest cut, floor 800 | 800 | Remainder | Remainder |
| 8 | Current message | Current | Never reduced in normal use | Actual | Actual | 2048 |
| 9 | Anchor | Dynamic | Never reduced | 60 | 110 | 160 |
| - | Reserved for the reply | | The band's `max_length`, see [Length bands](prompting.md#length-bands) | 60 | | 400 |
| - | Safety margin | | Fixed | | 64 | |

With a window of 8192, the targets of blocks 1 to 6 and 9 total 3210 tokens. The reply, at most
400, and the margin take up to 464, so about 4500 tokens remain for messages.

### Algorithm

```text
limit = true context size reported by the runtime
reply_reserve = max_length of the character's length band
available = limit - reply_reserve - safety_margin
render blocks 1, 2 (required), 3 (core), 8, 9; count tokens
allocate block 4 at target
query memories with budget = target of block 5
choose summaries with budget = target of block 6
fill block 7 from newest to oldest with everything left
if block 7 ended before the oldest message would be needed:
    give spare tokens to memories, then summary, up to their max
assemble and count the full prompt with the runtime
while total > available (at most 3 rounds):
    apply the next reduction
record the assembly, send the prompt
```

Reduction order: message examples, oldest summary parts, lowest-scoring memories, oldest
recent messages down to the floor, optional identity fields not locked (interests, usual clothes, looks,
background details), state details.

Never removed: global instructions, first name, age, grammatical gender, narrative identity,
main traits, values, the core style description, the anchor and the current message. A current message over 2048 tokens is
truncated in the prompt only, with a visible note in the interface. The API limit of 8000
characters keeps this rare.

Since P25.9 the current message of a reply holds every message the user wrote after the character's last one, one under
the other in the order they were sent ([ADR 0100](decisions/0100-several-messages-in-a-row-get-one-reply.md)). The
messages that would take it over 6000 characters, the oldest first, stay at the end of the history instead
(`BURST_MAX_CHARS`). Any character message that is not deleted closes the burst, also a photo still being made and a
reply that failed. The caption of a photo reads only the newest message, as before. A photo that the character offered
has no current message: its caption is built as a proactive message is, with the whole history
([Caption](image-generation.md#caption)).

In a [group](prompting.md#groups) block 8 is the turn of the member, the messages that the reply answers are in block 7,
and neither the filling nor a reduction ever takes them out (P23.5).

### Planned for version 1.1

Block 10 is delivered in P11.2, from [ADR 0048](decisions/0048-user-personas.md); blocks 11 and 12 and the reduction
order below are delivered in P12.2b, from [ADR 0049](decisions/0049-worlds-and-lore-entries.md). Their texts are in
[Prompting](prompting.md#blocks-10-to-12).

| # | Block | Part | Priority when over budget | Min | Target | Max |
| --- | --- | --- | --- | --- | --- | --- |
| 10 | User persona | Stable | `appearance` cut, then `about`. Name and gender stay in block 1 | 0 | 150 | 300 |
| 11 | Lore, always active | Stable | Lowest `priority` cut first | 0 | 300 | 600 |
| 12 | Lore, activated | Dynamic | Lowest `priority` cut first | 0 | 500 | 900 |

The stable text becomes blocks 1, 2, 3, 10 and 11, then the scenario, then block 6. The dynamic context becomes blocks
4, 5, 12 and 9. The algorithm allocates block 10 with the required blocks, then block 11 at target, and it selects
block 12 with its target as the budget, before the memories.

With the targets of blocks 1 to 12, about 4,160 tokens go to the system blocks. At the catalog profiles' 12,288-token
context, about 7,600 tokens remain for messages, and about 3,500 at 8,192.

The reduction order becomes:

1. message examples;
2. the oldest summary parts;
3. the lowest-priority activated lore entries;
4. the lowest-scoring memories;
5. the oldest recent messages, down to the floor;
6. the optional identity fields that are not locked;
7. the persona's `appearance`, then its `about`;
8. the lowest-priority constant lore entries;
9. the state details.

Each assembly also records `lore_refs`, which diagnostic mode lists apart from the memories
([Data model](data-model.md#version-11-tables-planned)).

Delivered in P11.2 for block 10 (`lyrveil/context/builder.py`): the stable text is blocks 1, 2, 3 and 10, the scenario
and block 6. Block 10 is rendered with the required blocks, whole up to its maximum of 300 tokens and otherwise
without `appearance`, then without `about`. Step 7 of the order above is the reduction `persona`, between `identity`
and `state` in `REDUCTION_ORDER`, and `history_below_floor` stays the last resort after them. `Assembly.blocks` and
the stored assembly count the block as `persona`. Unit tests in `backend/tests/unit/test_context_builder.py` cover
the cap, the reduction and T-MOD-05 with block 10; they were not run when they were written.

Delivered in P12.2b for blocks 11 and 12 (`lyrveil/context/lore.py` and `lyrveil/context/builder.py`):

- **Order.** Active entries are ordered by `priority`, highest first; on a tie the own book before the worlds; then
  the lower `insertion_order`; then the book's place in the reply's book order and the entry id, so the order never
  depends on how the rows were read. Each block keeps and shows its entries in that order.
- **Budgets.** Each rendered line is counted alone by the runtime, after the placeholders are replaced, and the
  heading is counted once. Block 11 is chosen with its target of 300 as the budget and block 12 with its target of
  500, before the memories; neither takes spare room from the history, so block 11 never depends on how long the
  chat is. Walking the order:
  - an entry whose line, with the heading, costs more than its block's maximum (600 or 900) never enters and is
    skipped;
  - an entry that would take its book over the book's `token_budget` is left out with every later entry of that
    book, and the other books go on; the book budget counts lines only and applies within each block;
  - the first entry that would take the block over its target ends the block, so a lower entry is never kept while a
    higher one is left out for room. An entry over the target still opens an empty block when it fits the maximum,
    so every entry within its block's maximum, which the editor does not flag, can enter a prompt.

  This walk is a choice the ADR left open: "added until the budget is reached" is read as stopping, not skipping.
- **Reductions.** `lore_activated` (step 3) and `lore_constant` (step 8) take the last kept entry of block 12 or
  block 11, the lowest in the order, one at a time; `REDUCTION_ORDER` is examples, summaries, `lore_activated`,
  memories, history, identity, persona, `lore_constant`, state, then `history_below_floor` as before.
- **Record.** `Assembly.blocks` counts `lore_constant` and `lore_activated`; `Assembly.lore` holds the kept entries,
  block 11's first, and `Assembly.lore_cut` the active entries left out by a budget, a maximum or a reduction. The two
  counts reach the stored assembly's `blocks`, and **Diagnostica** shows them, with that of `persona`. The entries are stored as `lore_refs` since P12.3, below.
- **Tests.** `backend/tests/unit/test_lore_prompt.py` (T-LOR-03) and `backend/tests/integration/test_lore_prompts.py`
  (T-LOR-02, reply part) passed in targeted runs in the P12.2b session, with the existing unit tests of the builder and
  the formatter, T-MOD-05 included, on version 2 of block 1.

Delivered in P12.3 (`lyrveil/services/diagnostics.py`, `lyrveil/persistence/assemblies.py`, migration 0022):

- **`lore_refs`.** `assembly_record` writes one item for each entry that was active for the reply: the kept entries
  first (block 11's, then block 12's), then the cut ones, as in `Assembly.lore` and `Assembly.lore_cut`. An item holds
  `entry_id`, `book_id`, `content_hash` (the SHA-256 of the stored content, not the rendered line), `matched_key` (null
  for a constant entry), `block` (`lore_constant` or `lore_activated`) and `status` (`kept` or `cut`). It never holds
  the text of the entry. Inactive entries are not recorded: the matcher drops them before the builder sees them.
- **Reading.** `GET /messages/{id}/diagnostics` answers `lore_refs` apart from `memories`, adding each entry's current
  `title` and its book's `book_name`, null once the entry is deleted. Like the rest of the assembly, it answers 404
  while diagnostic mode is off. The Memory Studio lists them under **Voci di lore**.
- **Extraction.** The extraction and summary jobs do not load lore, so lore never reaches their prompts.
  `tests/integration/test_lore_diagnostics.py` runs an extraction on a chat with a constant and a keyed entry and checks
  that neither reaches the request.

Written in P25.4 and not yet measured ([ADR 0097](decisions/0097-a-short-profile-of-the-user.md)): block 13, the short
profile of the user. Its text is in [Prompting](prompting.md#block-13-profile-of-the-user).

| # | Block | Part | Priority when over budget | Min | Target | Max |
| --- | --- | --- | --- | --- | --- | --- |
| 13 | User profile | Stable | One fact at a time, health last | 0 | 150 | 150 |

- **Choice.** `user_profile` (`services/memory_retrieval.py`) reads the lasting memories about the user in the scope of
  the retriever, settles them across the chats that share, and `choose_profile` (`memory/profile.py`) takes the few sure
  ones that tell a basic fact, of kind `user_fact` or `user_preference` (a `boundary` reaches every prompt as a standing
  memory instead), up to 150 tokens by `estimate_tokens`, heading included. `load_context_request` puts them
  in `ContextRequest.profile` for replies, proactive messages and image captions. The proactive decision has no
  profile, so there the same facts are recalled like the others.
- **Place.** It closes the stable text, after block 6. Its text depends on nothing that changes at a reply.
- **Reduction.** `profile` stands between `persona` and `lore_constant` in `REDUCTION_ORDER`, one fact at a time.
- **Recalled memories.** The builder passes the ids as `known_ids`: the retriever compares and scores them with the
  others, so that what they replace stays out and the other scores do not change, and does not return them.
  `record_use` does not count them.
- **The persona.** A city, job or partner stays out of the profile when the persona's text tells its own.
- **Record.** `Assembly.blocks` counts `profile` and `Assembly.profile` holds its facts. `memory_refs` names them after
  the recalled memories with `place` `profile`, no score and no parts, so the purge of a chat finds them too.

### Token counting

- `POST /api/extra/tokencount` is the authority.
- `messages.token_count` caches per message, with `tokenizer_id`. A model change recounts.
- Blocks are cached in memory by content hash.
- The final prompt is always counted as a whole, with `special: true`.
- A length estimate may only choose how many messages to count next. It never decides that
  a prompt fits.

### Prefix stability

KoboldCpp reuses the cached part of the prompt up to the first changed token. To keep that part long:

- Everything that changes on most turns (state, time, memories and the anchor) is placed after the
  history, in the last user turn. Old turns are rendered without it, so the stable text and the history
  stay byte-identical between replies ([ADR 0031](decisions/0031-stable-prefix-dynamic-context-and-anchor.md)).
- The summary changes only at a checkpoint, so it stays in the stable text. The profile of the user follows it, and
  changes only when a fact about the user does.
- Time context uses coarse values such as "stasera" and "tre giorni fa".
- A [day marker](prompting.md#day-markers) holds a date and never changes, so a message has the same text at every
  prompt.
- The bonus for `previous_ids` avoids needless memory churn.
- State changes only after extraction.

`test_the_stable_prefix_stays_byte_identical_across_a_scripted_conversation` (P08.4, in
`backend/tests/unit/test_context_builder.py`) checks the first point over twelve replies of one chat for each template
family. Memories, notes and the clock change at every turn, and the test asserts that the prefix of each reply starts
with the bytes of the one before and that the changing text sits after the prefix. It prints the prefix size of every
reply and records it as the `prefix_stability` property. The text it checks is the prompt text, not the cache itself:
KoboldCpp's reuse is measured through `last_process` (R-10). The test does not cover a history that outgrows the
context window, where the budget decides what the prompt keeps.

A reply therefore reprocesses the previous exchange and the new dynamic context, about 1,000 to 2,500
tokens. A `gemma4` custom profile keeps a sliding-window cache, so KoboldCpp also replays up to 2,048 cached tokens
when the reuse point lies beyond that cache; the catalog profiles have no sliding window since
[ADR 0045](decisions/0045-drop-gemma-4-rocinante-x-default.md). SmartCache is a measured lever for this
([Runtime contracts](runtime-contracts.md#flags)).

P04 measures the prompt processing time with `last_process` from `/api/extra/perf`, for this layout and
for a single system text.

### Delivered in P04.5

`ContextBuilder` is `lyrveil/context/builder.py`, the block texts `lyrveil/context/blocks.py`, the token counts
`lyrveil/context/tokens.py`. `ChatInferenceService` loads its input with `load_context_request` and sends what it returns
([Backend](backend.md#streaming-persistence)).

- **Window and reserve.** The limit is `max_context_length` from the runtime's `info`. The reply reserve, and the
  request's `max_length`, is the band's value capped by `llm.max_length` ([Length bands](prompting.md#length-bands));
  `available` also leaves `context.safety_margin_tokens`. `context.reply_reserve_tokens` is not read: the algorithm
  and [Configuration](configuration.md) both tie the reserve to the band, so whether that key stays is open.
- **Counts.** Every count that decides comes from `count_tokens`. `TokenCounter` caches counts in memory by the SHA-256
  of the text and the model name, so a model change counts again; at most 8192 counts are kept. A history turn is
  priced as its text plus the markers of the family, measured once per model on a fixed probe of two turns, plus one
  token, and its day marker, if it has one, is priced with it; that price only chooses how many messages to try. The whole prompt is counted with `special: true` after the
  fill and after each round of reductions, and `token_total` is that count. `messages.token_count` is not written:
  the in-memory cache replaces it until a restart.
- **Order.** Block 1, block 2 in full, block 3 with its examples in saved order up to the first that would take it
  over 500 tokens, block 4, the anchor, and block 8 cut to 2048 tokens when longer (the start is kept, the stored
  message is not changed, and the interface note is not delivered). Then memories with `context.memory_target_tokens`
  and summaries with `context.summary_target_tokens`. The history candidates are the messages after the newest active
  checkpoint; they fill what is left from the newest back and stop at the first that does not fit, so the history
  stays contiguous, and never get less than the 800-token floor. When every candidate fits, the room left widens the
  memory query, then the summary budget, up to 1400 and 900.
- **Summaries.** `choose_summaries` runs with the first history seq; since every checkpoint ends before the
  candidates, the choice does not depend on how far back the history reaches. The gaps between the chosen checkpoints
  and the history are returned as `Assembly.gaps`.
- **Over budget.** When the history was cut by the room left and the count still exceeds `available`, the oldest
  turns go first, down to the floor, so a small miss of the turn prices never changes the stable text. Then, for at
  most 3 rounds in all, the reductions apply in order, each until spent before the next starts, until the runtime
  counts of what they removed cover the excess: the examples from the last, the oldest checkpoints, the lowest memories
  (a conflict group whole), the oldest turns down to the floor, the optional identity parts, the state details. One
  step is added after the documented list: turns below the floor, oldest first, because a prompt longer than the window
  would lose its start, the global instructions, inside the runtime. In a group the same step then takes, oldest first,
  what characters wrote after the message that the reply answers ([Groups](prompting.md#groups)); the user's messages
  from there on never go. A prompt still over is sent and logged as `context_over_budget`.
- **Identity parts.** Block 2 never loses the name, age, gender, narrative identity, main traits and values. The
  optional parts go in this order: interests, background, the unlocked traits of relational style, temperament,
  humor, habits, fears, flaws, preferences and motivations, then biography, setting and occupation. A locked trait of any
  category stays. Since P21.9 the usual clothing and then the looks go between the interests and the background; a lock
  on a visual field does not keep them ([ADR 0082](decisions/0082-the-character-knows-its-looks.md)).
- **Retrieval.** The query is the current message and the two turns before it, with past intent from the Italian cue
  list, the conversation's `shares_memory`, which opens its pool, and the previous reply's selection as
  `previous_ids`, kept in memory per
  chat by `ChatInferenceService` (a restart loses only that bonus). The retriever runs in a worker thread. Use counters
  are recorded after the reply is announced.
- **Record.** `Assembly` holds the prompt, `max_length`, the limit, `available`, `token_total`, the runtime count of
  each block, the example count, the memories with their score parts, the summary ids, the gaps, the history seqs, the
  reductions applied and whether the current message was cut. The reply logs it as `context_assembled`, with counts
  only. Since P04.9b the reply also stores it in `prompt_assemblies` ([Delivered in P04.9b](#delivered-in-p049b)).
- **Not delivered.** Block 4: no state existed before the Character State Manager and no time context exists before
  P07.4, so `StateText` was empty and the frame held blocks 5 and 9. Since P04.6 `load_context_request` fills block 4
  from the chat's stored state ([Block 4](prompting.md#block-4-state-and-time)); a chat whose state was never written
  still has none, and the time lines wait for P07.4. Corrective notes come with P04.8; the anchor takes
  them already. The `context.*` keys as user settings (`ContextSettings` is a constructor value). `last_process`
  measurements (P04.10).
- **Prefix.** While the history fits whole, two replies share the stable text and the history byte for byte. Once the
  history is cut by the room left, its oldest turn moves with each reply, so the cache reuse ends at the stable text
  for `gemma4` and `chatml` until the next checkpoint (for `mistral_v3_tekken`, the default family, the stable text
  already moves with the last turn); P04.10 measures what that costs.

`tests/integration/test_context_builder.py` holds T-MEM-21; `tests/unit/test_context_builder.py` holds T-CON-11 and
T-MOD-05 with the full context ([Testing](testing.md#memory)).

## Working memory

Layer F is the result of the builder:

```python
@dataclass(frozen=True)
class WorkingMemory:
    recent_messages: list[MessageView]
    situation: str              # Scenario, emotional state, time context
    current_topic: str | None
    memories: list[RetrievedMemory]
    goals: list[str]
    pending: list[str]          # Open threads and planned events
```

## Invalidation after message changes

`MessageService` notifies `MemoryConsistencyService` when a message is edited or deleted, or
when another variant becomes active.

1. Find memories, episodes, state rows and summaries that used the old variant.
2. **Memories.** A locked memory only gets `needs_review`. If other valid sources remain, drop
   this one and lower confidence by 0.1. Otherwise set `status = invalidated`.
3. **Episodes.** Same logic.
4. **State.** Mark rows `invalidated` and replay the state from the remaining rows.
5. **Summaries.** Mark every checkpoint covering that sequence `invalidated`, and queue
   `summary_checkpoint`.
6. **Re-evaluation.** Queue `memory_reevaluation` for the window from `seq - 6` to `seq + 6`. The
   new content produces a new `window_hash`, so the run is real.
7. A re-extracted fingerprint that matches an `invalidated` memory reactivates that row with a
   new revision and new sources.

Everything except the model work runs in the same transaction as the message change.

### Delivered in P04.7

`InvalidationService` (`services/invalidation.py`, SQL in `persistence/invalidation.py`) runs steps 1 to 6;
`MessageService` calls it in the transaction of `edit`, `delete`, `regenerate` and `activate_variant`, so the change and
its invalidation commit together. Step 7 is in `MemoryConsistencyService` and the episode path of extraction. The
re-evaluation is `MemoryExtractionService`, registered for `memory_reevaluation`.

- **What a source is.** A source row holds while its message is not deleted and still shows the variant the row names.
  A memory or episode is affected when it has a row of the changed message that no longer holds; a row of the variant
  shown again after a switch back holds again and is not touched. Memories of any status but `invalidated` are
  affected, including superseded history, except since P21.7 a `contradicted` one and since P21.8 a `superseded`
  `identity_candidate`, which is written in the card: both are the user's choice, which rests on no message.
- **Memories (step 2).** The pure rule is `consistency.after_source_change`. A locked memory only gets `needs_review`:
  no revision, no new version, no change of `updated_at`, sources kept. With a source left that holds, the stale rows
  are dropped and the confidence falls by 0.1 (never below 0), with a revision by `consistency`, reason
  `source_changed`; a `user_confirmed` memory keeps 1.0, which the schema requires. Otherwise the memory becomes
  `invalidated` with a revision, reason `invalidated`, and keeps its sources, links and index row.
- **Repairs.** Not in the steps above and decided here, so re-evaluation can restore what still holds without the
  model: when a memory in use is invalidated, the last member in use of its conflict group leaves the group (an
  uncertain one becomes active unless it waits for review; reason `conflict_cleared`), then each memory it had
  superseded becomes `active` again with `valid_to` and the link cleared (reason `replacement_invalidated`). Neither
  happens to a locked memory, nor when a memory in use already has that fingerprint, nor when another lasting memory in
  use holds a different value of the same single-valued subject. Deleting "Ho cambiato lavoro, ora sono da Verdi"
  therefore gives "Lavora allo Studio Rossi" back.
- **Episodes (step 3).** The same rule without confidence: a locked episode is left alone (episodes have no
  `needs_review` column), one with a source left loses the stale rows, others become `invalidated`. The state row's list
  of recent episodes is written again when one is invalidated.
- **State (step 4).** `CharacterStateManager.invalidate` with the changed message. A run's text events cite its whole
  window, so a change to any window message invalidates them.
- **Summaries (step 5).** Every active checkpoint of any level whose range holds the seq becomes `invalidated`. Each
  level-0 range holding the seq whose newest version is invalidated gets a `summary_checkpoint` job with payload
  `{"from_seq", "to_seq"}`, which writes the next version ([Delivered in P04.4](#delivered-in-p044)), unless a queued job
  already names that range. Rollups are not queued: an invalidated rollup is built again only when it was the newest of
  its level, by the usual rollup trigger once its checkpoints are active again.
- **Re-evaluation queue (step 6).** `queue_reevaluation` queues `memory_reevaluation` with `{"from_seq": seq - 6,
  "to_seq": seq + 6}` cut to 1 and `last_extracted_seq`, only when extraction has passed the seq (later messages are
  read by the next extraction) and no queued job names the same range. A regeneration queues none while its reply is
  pending: the stored reply queues it from `ChatInferenceService`. A full queue skips a job, logged as
  `memory_reevaluation_not_queued` or `summary_not_queued`, and invalidates all the same.
- **Offered photo.** Since P30 ([ADR 0117](decisions/0117-a-photo-that-the-character-offers.md)) the photo proposal that
  waits for the user's answer becomes `expired` when the message it followed has the changed message's seq or a later
  one: it was decided on words that the chat no longer shows. A change after that message leaves it.
- **Re-evaluation run.** The window is the readable messages of the range up to the cursor, at most 12 from its start,
  with the 2 readable messages before it as context; the cursor never moves and the extraction trigger is not checked.
  The run is idempotent like an extraction, with one exception: a window whose run was completed before the job was
  queued is generated again, restarting that run with `attempt + 1`, because the change that queued the job may have
  invalidated what it stored. The commit checks the window's messages only.
- **State in a re-evaluation.** A relationship event that cites a message an applied state row already cites is left
  out (`state_skipped`), so a change already counted is not counted twice. The whole state update is left out
  (`state_update_skipped`) when applied rows cite a message after the window, so an old window never overrides a newer
  mood, thread or goal.
- **Older information.** A re-evaluation reads old messages, so `decide` gained an age check: an item that would
  supersede or demote a memory resting on a later message (its target, or a guard-3 rival with another value) is
  stored `superseded` by that memory instead, with `valid_to` set to its `valid_from`, and changes nothing. A normal
  window always comes after every analyzed message, so only re-evaluation meets it. A temporary item of a
  re-evaluation lasts from its newest source message, and one already past its expiry is stored `expired`. Since P21.13
  the same holds for a memory by hand, which has no source: the moment it was written is compared with the time of the
  item's newest message, in a normal window too. Since P25.7 an older message that repeats it leaves its importance too.
- **Reactivation (step 7).** An item that would store a new memory with the fingerprint of an `invalidated` memory of
  the conversation brings that row back instead: a revision by `extraction`, reason `reevaluation`, the decision's
  status, provenance, confidence, review flag and group, the higher importance, its stale sources dropped and the new
  ones added. Its text stays. An episode with the fingerprint of an invalidated one is made `active` again the same
  way. A tombstone still blocks either.
- **Result.** Every extraction result adds `memories_reactivated` and `episodes_reactivated`; a re-evaluation also
  adds `state_skipped` and `state_update_skipped`. Each invalidation logs `derived_data_invalidated` with counts.
- **Not delivered.** A Studio view that groups the memories marked `needs_review` for a decision: the Studio shows the
  **Da rivedere** pill and the **Da rivalutare** status, and lists invalidated memories with the **Stato** filter
  ([Delivered in P04.9a](#delivered-in-p049a)). Rollups that were
  not the newest of their level stay invalidated, and the prompt covers their range with other checkpoints or leaves a
  logged gap. A re-evaluation reads at most 12 messages, so with 13 readable ones in the range the newest is not read
  again. Relationship events of the invalidated rows outside the range are not proposed again.

`tests/integration/test_memory_invalidation.py` holds T-MEM-18, T-MEM-19, T-MEM-20 and T-CON-04;
`tests/unit/test_memory_consistency.py` the age check and `after_source_change` ([Testing](testing.md#memory)).

### Delivered in P04.9a

The Memory Studio reads and corrects this layer through `MemoryStudioService` (`services/memory_studio.py`), with
`MemoryService` for edits and deletions ([API](api.md#memory), [Frontend](frontend.md#5-character-memory-studio)).

- **Reads.** Memories of a character with filters, by-stem search and paging; one memory with its source messages (valid
  while the message exists and still shows the variant read), its conflict group and its revisions; the character's
  episodes with sources and links; a chat's summary checkpoints, relationship state and change log. Every read names its
  owner, so a chat's data never mixes with another's.
- **Writes.** Lock and unlock (no revision), confirm (a revision by `user` with reason `confirm`, then `user_confirmed`
  at confidence 1.0, the review flag cleared; only for a memory in use), and a manual memory (`user_confirmed`, 1.0,
  lasting, active, in the chat's language, no source, indexed in the same transaction; a text equal to a memory in use is
  refused). Since P21.7 also the user's choice in a contradiction ([Contradictions](#contradictions)), and since P21.8
  the end of a proposal ([Proposals for the card](#proposals-for-the-card)).
- **A memory by hand in the interface** (P21.13). The form **Aggiungi ricordo** writes it, for the chosen chat. Its text,
  and the new text of a corrected memory, pass the content guard
  ([Content safeguards](security.md#content-safeguards)). A memory by hand has no subject and no value, and writing it
  compares it with the other memories only for the same content. So one that says something different opens no
  contradiction, and the form sends the user to **Modifica** for a memory that is already there. A later message can
  still change or contradict it, by the rules of every confirmed memory. A message that repeats it can raise its
  importance and make it recent ([Delivered in P25.3](#delivered-in-p253)) but does not become its source: the memory
  rests on the user's word, so it stays when that message is
  edited, deleted or regenerated. A message from before it was written never changes it
  ([Delivered in P04.7](#delivered-in-p047)).
- **Ricorda questo** (P25.7) writes the same kind of memory from the chat ([Delivered in P25.7](#delivered-in-p257)).
- **Not delivered.** "Condividi", edits of episodes and of the relationship
  (`user_correction` rows) and the `memory.updated` event. The diagnostic mode is [P04.9b](#delivered-in-p049b).

`tests/integration/test_memory_studio_api.py` holds the API half of T-MEM-08 and T-MEM-11, and T-MEM-26
([Testing](testing.md#memory)).

### Delivered in P04.9b

The diagnostic mode of the Memory Studio shows the prompt assembly of a reply ([Frontend](frontend.md#5-character-memory-studio),
[API](api.md#messages)). The switch is the application setting `app.diagnostic_mode`
([Configuration](configuration.md#general)), **off by default**; `DiagnosticsService` (`services/diagnostics.py`) reads it
in the same transaction as every read.

- **What is stored.** After a reply is stored, `ChatInferenceService` records the `Assembly` of the prompt that produced
  the delivered text (the last one, when a check made it generate again) with the corrective notes of its anchor. The
  counts, the ids, the scores and the budgets are stored always, so turning the mode on shows earlier replies too; the
  prompt text only while the mode is on, so a reply built while it was off shows "the text was not kept". Memories are
  stored by id and read again when shown: an edited memory shows its current text, a deleted one says so. Since P21.6
  each one is stored with the chat it was learned in, and deleting that chat clears the prompt texts of the other
  chats that held its memories ([ADR 0063](decisions/0063-definitive-deletion-and-debug-mode.md)).
- **What is shown.** Off, both reads answer 404 as if nothing was stored, and the Studio draws no Diagnostica tab. On,
  a reply shows the window, the reply reserve, the safety margin, the room left for the prompt and the targets of
  memories and summaries; the tokens of each block; the notes, reductions and uncovered ranges; each memory with its
  label, score and the nine parts of the score, and the title of the chat it comes from when that is another one; the
  summaries used; and, when kept, the whole prompt.
- **Privacy.** The log line of the record (`assembly_recorded`) holds counts only. No prompt, reply or memory text is
  logged, by this path or by the routes; the log filter drops any field that is not an identifier or a measure
  ([Backend](backend.md#logging)). `tests/integration/test_diagnostics.py` checks that a marker in the message reaches
  the stored prompt text but not the log.
- **Not delivered.** A switch in the interface: `app.diagnostic_mode` is changed with `PATCH /settings` until the General
  settings screen exists. The link per reply in the chat's context panel ([Frontend](frontend.md#2-conversation))
  is not drawn either. The prompt of a reply that failed or was blocked is not stored.

## Settings

| Key | Default | Range |
| --- | --- | --- |
| `memory.extract_every_messages` | 10 | 8 to 12 |
| `memory.idle_flush_minutes` | 15 | 5 to 240 |
| `memory.temporary_default_days` | 7 | 1 to 90 |
| `memory.retrieval.max_items` | 24 | 4 to 48 |
| `memory.retrieval.recency_half_life_days` | 30 | 1 to 365 |
| `memory.retrieval.weight_fts` to `weight_confidence` | See scoring | 0 to 1, normalized |
| `context.reply_reserve_tokens` | 400 | 100 to 1024 |
| `context.safety_margin_tokens` | 64 | 32 to 256 |
| `context.memory_target_tokens` | 900 | 0 to 1400 |
| `context.summary_target_tokens` | 600 | 0 to 900 |
| `summary.chunk_messages` | 40 | 20 to 100 |
| `summary.recent_tail_messages` | 30 | 10 to 100 |

## Verification

Tests are listed in [Testing](testing.md#memory). P04 also runs a retrieval evaluation on a
synthetic fixture of 3 conversations and 60 questions. The target is recall at 8 of at least
80 %. When it fails, tune weights and stop words. Do not add a model.

The fixture is `backend/tests/fixtures/memory_retrieval/evaluation.json`, inside the backend because only `backend/` is
copied into its test stage. Each conversation has 20 memories, including a superseded one and a boundary, and one
episode. Most questions share at least one word stem with their target among distractors that share others; three are
paraphrases with no shared stem. The first run (P04.3) found 58 of 61 relevant items, 95.1 %; the three misses are the
paraphrases, the known limit of [ADR 0011](decisions/0011-memory-retrieval-fts5-without-embeddings.md).

T-QLT-09 asks the same of the whole path, from the message to the answer: extraction, summaries, search and model, over
a chat of 336 or 1,008 messages
([Long-memory and phone-chat protocol](consistency-engine.md#long-memory-and-phone-chat-protocol)). It has not run yet.
