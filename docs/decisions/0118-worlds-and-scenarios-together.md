# ADR 0118: Worlds and scenarios used together

Status: accepted (2026-12-26). Amends: [ADR 0049](0049-worlds-and-lore-entries.md) (which worlds a reply reads).
The owner asked on 2026-12-26 for a better handling of worlds and scenarios and for a filter of the chats by world.

## Context
- A reply read a world in any status, so an archived world was still in the prompts of its characters. The only way to
  stop it was to remove every link, one by one.
- A world was linked from its own page or from a character. Nothing chose one while a chat starts, and nothing said in a
  chat which worlds it reads.
- Every entry and every scenario was written by hand.
- With several worlds the chat list mixes the stories.
- The opening message of a scenario was stored with `{{user}}` and `{{char}}` as they were written, and saving the form
  of a scenario lost its persona.

## Decision
- **An archived world is read by nobody**: no reply, caption, offered photo or message sent first. Its links stay, and
  work again when it is restored. One condition decides, in `persistence/lore.reply_books`.
- **A chat belongs to a world** that is linked to the chat, also through its scenario, or to one of its characters: the
  chats where a reply can read it. `GET /conversations?world_id=` returns those, together with the other filters.
- **The filter of the list** offers the active worlds. The choice lasts as long as the browser's tab: a filter found
  again days later would make chats look lost. The unread total never follows it.
- **Worlds are chosen when a chat starts**, beside the scenario, and a world can start a chat. The details of a chat
  list the worlds it reads with the reason of each: this chat, a character, its own book.
- **A copy** of a scenario keeps its links. A copy of a world has its entries and no link, because two linked copies
  would put every line twice in a prompt.
- **The text model writes a world, more entries, or a scenario, from a description.** One job kind, `story_draft`, is
  used for the three. Nothing is saved until the user has corrected the proposal and saves it.
  - An answer holds at most 8 entries. An entry that the content guard refuses, that repeats another or that has no
    usable keyword is left out and counted.
  - A scenario draft fills only the empty fields. The rule of the phone is part of its instructions
    ([ADR 0068](0068-the-character-writes-from-the-phone.md)).
- The description of a world passes the content guard from now on, because the text model can read it.

## Alternatives
- Remove the links when a world is archived. Restoring it would then need every link again.
- Remember the filter on the server, or for ever. See above.
- Many worlds in the filter at once. One answers the question "which chats of this story", and the search is beside it.
- Save the entries as the model writes them. A wrong fact of a world enters every reply that touches it.
- One answer with twenty entries. At the speed measured for the character drafts it would take about a minute, and one
  mistake in the format would lose them all.

## Consequences
- Chats linked to a world that is already archived stop reading it with this version. The changelog says so.
- How good the entries of a 12B model are has not been measured
  ([Checks still to run](../pending-checks.md#characters-and-worlds)).
- Scenarios in groups belong to [ADR 0120](0120-larger-groups.md).
- Tests: T-LOR-10 to T-LOR-17, T-MSG-23 and T-MSG-24 ([Testing](../testing.md#lore)).
