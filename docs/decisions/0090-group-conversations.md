# ADR 0090: Group conversations of two or three characters

Status: accepted for building (2026-12-25), proposed 2026-12-24. The owner asked for the product before the
measurement, which still decides whether groups stay as they are: see
[Built before the measurement](#built-before-the-measurement)
([P23](../roadmap.md#p23-group-conversations)). Supersedes: none. Amended by [ADR 0120](0120-larger-groups.md): up to
six characters, who answers from three on, who is in the group, and scenarios.

## Context
- P23 asks for one chat with two or three characters. Until P23.3 a chat had one character everywhere:
  `conversations.character_id`, one relationship state, one extraction cursor, "in una chat privata con" in block 1, one
  reply for each message, one name in the interface.
- **The main risk is the voices.** One text model writes every member, so two characters can sound alike, or one can
  write the other's lines. Other applications met both. SillyTavern swaps the character card at each speaker by default,
  and warns that joining the cards, which helps the prompt cache, can leave "characters being confused about themselves,
  having merged personalities" ([group chats](https://docs.sillytavern.app/usage/core-concepts/groupchats/)). Its
  [issue 2816](https://github.com/SillyTavern/SillyTavern/issues/2816) reports a model that speaks for another member.
  How often the catalog's models do this in Italian is not known.
- **The cost of a change of speaker depends on the template family.** KoboldCpp reuses the cached prompt up to the first
  token that changed ([ADR 0031](0031-stable-prefix-dynamic-context-and-anchor.md)).
  - `chatml` and `gemma4` write the system text, so the character, before the history. Another speaker changes the start,
    and the whole prompt is read again.
  - `mistral_v3_tekken`, the family of the default profile, writes the history first and the system text in the last user
    turn, which every reply reads again anyway. If the history has the same bytes for every member, another speaker
    should cost no more than another reply.
  - This comes from reading `PromptFormatter`, not from a run. At the 2,744 tokens per second measured for
    `rocinante-x-12b` ([evidence](../verification/2026-11-25-rocinante-default-gpu.md)), 4,000 tokens take about 1.5 s
    and a full prompt of 11,800 about 4.3 s.

## Decision
This is what P23.3 to P23.11 build. The probe of T-QLT-11 sends the product's own texts, so what is measured is what
the product does.

- **Members.** Two or three active characters, chosen when the chat starts and fixed. A table `conversation_members`
  holds the chat, the character, its position from 0 to 2 and its own `last_extracted_seq`.
  `conversations.character_id` stays and is the member at position 0, so a chat with one member works as today. The
  measurement covers two members; three open only after a run with three.
- **Author.** `messages` gains `character_id`, filled from the chat for the replies already written.
- **Who answers.** Code decides, never the model:
  - the members named in the message, by whole word on the first name, in the order they are named. SillyTavern's
    "natural order" starts with the same rule;
  - with no name, every member once. The member that opened the previous round goes last, so the first word changes hands.
  - A reply never starts another reply. Each one is its own job, and **Rigenera** stays on the last message.
- **Prompt.** Each reply is written for one member, with only its own card, state and memories:
  - the history is one transcript, `Nome: testo` for every message, the same bytes for every member;
  - block 1 says "chat di gruppo", names everybody and gains a section `Chi c'è nel gruppo:`, which gives for each other
    member the name, the age and the narrative identity, and nothing else of the card;
  - the last user turn holds the frame, the anchor and one instruction that gives the turn to the member
    (`PromptFormatter.proactive`, unchanged).
- **The phone rule** of [ADR 0068](0068-the-character-writes-from-the-phone.md) and
  [ADR 0074](0074-the-phone-rule-outlasts-the-chat.md) holds between all of them: each writes from its own place, and
  nobody touches anybody.
- **Stops.** The name of the user and of every other member ends a reply, as the user's name does today (V3). The reply
  checks, the notes and the previous memories are kept for each member.
- **Memory.** No member reads the memories of another; it knows of the others what they write in the group:
  - extraction runs once for each member, over the same messages, with its own cursor. The relationship state and the
    episodes gain the member in their key;
  - all members read the same messages, so the summaries stay one chain for each chat, and nothing records who saw what;
  - shared memory ([P21.6](../roadmap.md#p21-long-term-coherence), ADR 0079) is a pool read by character and persona,
    with nothing copied. A group with the switch on belongs to the pool of each member, and each reply reads only its
    own member's pool. The switch stays off by default;
  - memory opens for groups only after the extraction and summary prompts, which speak of one character, have been
    measured on group windows (T-QLT-06). A group without memory is not delivered.
- **Persona.** One for the chat, with one note that every member reads ([ADR 0048](0048-user-personas.md)).
- **Safeguards.** The adult rule and the content checks apply to every member as they do today.
- **Not in the first version:** members that join or leave, members that answer each other without the user, proactive
  messages, scenarios, and photos of several members together.

**Measurement.** T-QLT-11 compares this transcript with a second layout, where the other members' messages are user
turns and the member's own have no name in front. Each member also has the same chat alone, with today's prompt. A
layout passes when it meets every target:

| Measure, over the 64 replies of a layout | Target |
| --- | --- |
| Delivered replies that hold a line opened by a name and ":" | 0 |
| Replies whose raw text opens a line for somebody else | At most 5 % |
| Empty replies after the cut | At most 2 % |
| Replies that lose the voice: wrong name, age, gender or address form, or an expression, emoji or sign of somebody else | At most 5 points above the same members alone |
| Replies that repeat what another member wrote (V7) | At most 2 % |
| Replies in person (V14) | At most 2 points above the same members alone |
| Right answers to the 16 questions put to one member by name | At least 90 %, so one miss |
| Extra time to read the prompt when the speaker changes, at the profile's own `SMART_CACHE` | Median of 2 s at most |

If both layouts pass, the one that loses the voice less wins, then the faster. The decision is accepted when the same
layout passes on both catalog text profiles and the owner accepts the measured time of a round. The owner confirms the
targets before the first full run, so that they are not fitted to its result.

The time target is the one `chatml` is likely to miss: at the speed quoted above, a full read passes 2 s from about
5,500 tokens. SmartCache could keep a slot for each member, so the run also records the times with the other
`SMART_CACHE` value. If this is the only target missed, and only on `rocinante-12b-v1.1`, the owner chooses between
groups for the default profile alone, SmartCache, and no groups.

## Built before the measurement
On 2026-12-25 the owner asked to build groups at once. The measurement does not go away, it comes after:

- the product takes the first layout, the transcript. If only the second one passes, the prompt changes and nothing
  else does. If none passes, the owner chooses between new wording, groups for one text model alone, and removing them;
- memory is built with the rest, so no group ever runs without it. The extraction and summary prompts of a one-to-one
  chat keep the same bytes, and a group adds its own lines. T-QLT-06 has 18 group windows, still to be run on a model;
- a group had two members until ADR 0120 raised the limit, before the run with three: one constant, `MAX_MEMBERS`, holds
  it.

What the design above left open:

- **A message sent while members still have to answer** joins the replies that have shown nothing, as in a one-to-one
  chat ([ADR 0100](0100-several-messages-in-a-row-get-one-reply.md)). It goes before all of them, and only a member that
  it calls and that is not already waiting gets one more reply.
- **The replies of a round are written in order.** A reply waits for the one before it in the same chat, also when that
  one failed and will run again, because the second member reads what the first wrote. The rule holds for every chat.
- **A photo** comes from one member: the first of those who would answer. Its scene starts from the last photo of that
  member and is told that the others are somewhere else, because their words are in the same chat. **A voice message**
  has the voice of its member, and the rule of the chat holds for each of them.
- **A voice note of the user** gets a reply of every member at once, as in a one-to-one chat
  ([ADR 0094](0094-voice-notes-in-the-chat.md)), so it keeps its place. Only the transcript tells whom it names: the
  replies that no message asks for then go, before anybody writes. A member that has not answered an earlier message yet
  keeps its reply. The members left keep the order of the turns, not that of the names.
- **Two members, or a member and the persona, cannot have the same first name** when the chat starts: the name is what
  tells who speaks.
- **A deleted character** takes its groups with it, and an archived one hides them, as for its other chats.

## Alternatives
- One hidden chat for each member. The messages would be written twice, and an edit or a deletion would leave the copies
  apart.
- One generation that writes every member. It has no length, check or identity for each one, and it is the failure to
  avoid.
- All the cards in one stable text. The prompt cache would hold for every family, at the price quoted above.
- A model that chooses who answers, or SillyTavern's talkativeness and chance after the names. The first costs one more
  generation for each message, and the second cannot be explained to the user.
- One member at a time when nobody is named, with a control to ask the others. It halves the wait and adds a control.
  The measured time of a round decides.
- Memories common to the members. Kindroid keeps them apart: "Each Kindroid will be able to access its own backstory and
  memories, but not each other's" ([group chats](https://kindroid.ai/v2/docs/groupchats/)). Nomi carries recent context
  between solo and group chats only with an option that is off by default
  ([backchanneling](https://wiki.nomi.ai/Backchanneling)).

## Consequences
- A round costs one generation for each member that answers.
- If no layout passes, the numbers are written here and the owner decides again.
- The most dangerous part was `persistence/memory_extraction.py`: about ten of its queries filtered by chat only. One
  left as it was would give a member the memories of another, with no error. Each now requires the member.
- The last photo was read by chat only too (`persistence/images.py`): by the replies
  ([ADR 0083](0083-a-reply-knows-the-last-photo.md)) and by the next photo
  ([ADR 0070](0070-a-photo-keeps-the-place-and-clothes-of-the-chat.md)). Both queries also filter by
  `generated_images.character_id`, or a member would take the place and the clothes of another for its own.
- A migration must not rebuild `memory_extraction_runs`: with foreign keys on, dropping it sets
  `memory_revisions.run_id` to NULL, which the append-only trigger refuses. It gains a column instead, and the member
  enters `window_hash`.
- In a group two user turns follow each other, the user's message and the frame, and so do two replies. The template in
  the model's file refuses that order for `mistral_v3_tekken`, and `PromptFormatter` already calls it an assumption, so
  the measurement tests it too.
- The checks see marked cases only. Two members that slowly come to sound alike, without a wrong name, age or form of
  address, need the owner's eye on the saved replies.
- The owner's own `gemma4` custom profile is not measured, because the quality level runs catalog profiles. Its family
  is one where a change of speaker costs a full read.
