# ADR 0120: Larger groups

Status: accepted (2026-12-26). Amends: [ADR 0090](0090-group-conversations.md) (how many characters, who answers, who is
in the group, scenarios). The owner asked for groups with more characters on 2026-12-26.

## Context
- A group had two characters, fixed at its start, and both answered every message. ADR 0090 kept a third one for after
  the measurement T-QLT-11, which has not run yet.
- With more characters three things stop working: everybody answering takes too long on one graphics card, block 1 grows
  with each identity, and the interface has room for two names.

## Decision
- **Up to six characters** and the user, `MAX_MEMBERS`. What limits it is the time of a round, one memory job for each
  character, and the number of colours that can be told apart.
- **Who answers** is still decided by code, never by the model or by chance:
  - the characters that the message calls by name, in that order;
  - words such as "ragazzi", "tutti" or "everyone" call everybody;
  - else the choice **Chi risponde** of the chat. *Tutti*, each of them once, stays the rule for two. *Due alla volta* is
    the rule from three: the one who wrote last, whom the user most likely answers, and the one silent for longest.
  - A voice note calls everybody until its transcript is there. Then the replies left are those that the same words
    would have had if they had been written.
- **Fai parlare** makes one character write now. At most 12 messages of characters follow a message of the user, because
  the prompt gives up everything else before them; when a small window has no room for all, the oldest go. A character
  that already waits gets no second reply. When the message that it answers asks another one by name for a voice
  message, it writes.
- **A character can answer another one, once for each message of the user.** When a reply asks a question to another
  character by name, that one answers, and the answer starts nothing more. One that already waits only reads the
  question before it writes. A switch of the chat, on from three characters and off for two.
- **Characters can be added and removed.**
  - Who is added has read the chat and does not claim to remember it: its memories and its relationship start then. No
    message from before is ever extracted for it, not even when it is edited later.
  - In a chat that shares its memories, who is added brings those of its other chats with the same persona, and they
    read what it learns here. The app says so before.
  - Who is removed keeps its memories and reads nothing more. Its messages keep its name. It does not come back to the
    same group, except to undo a removal before anybody has written.
  - Who is removed before anybody has written since it came leaves no trace: a mistake ties no character to a group.
  - A new version of the last message, written after a removal, is not for who left, although it keeps the number of the
    message. From its first words on, that character left before the message, and the removal cannot be undone any more.
    A version stopped before its first words changes nothing.
  - The character that the chat started with stays, because the chat takes its language and its place from it. A group
    never goes below two, and a chat with one character never becomes a group.
  - Nothing changes while somebody is writing.
- **With two or more companions**, block 1 gives the first sentence of each identity, 200 characters at most.
- **A scenario can start a group.** Its own character, or the first one, writes the opening message, and `{{char}}` means
  that one for everybody. That message answers nobody, so it takes no turn from who wrote it.
- Chats with one character and groups of two keep the same prompts, byte by byte. One thing changes for two: a voice
  message that is asked of one character by name is asked of that one alone. The other, when it answers too, writes,
  also after "anche tu, Chiara", which does not name a voice message.

## Alternatives
- Wait for the measurement. The owner wants the product first, as with ADR 0090. If the voices mix, the limit goes down.
- Everybody always answers. Six replies take about half a minute, and nobody reads six answers to "ciao".
- A chance for each character to speak, as other applications do. The user could not understand why nobody answered.
- *Solo chi chiamo*, a rule where nobody answers without a name. A message with no reply would change every route that
  sends one, for something that calling a name already gives.
- Characters that go on talking alone. It would hold the graphics card, and a mistake would feed itself.
- A new character that reads nothing from before. The summaries are one for the whole chat, and each would need its own.

## Consequences
- The measurement of three voices moves to [Checks still to run](../pending-checks.md#memory-and-group-chats).
- Each edited message is weighed again for every character that was there, so up to six short jobs instead of two.
- `conversation.updated` is now really sent, so another open device sees who came and who left.
- Tests: T-GRP-13 to T-GRP-21 ([Testing](../testing.md#group-chats)).
