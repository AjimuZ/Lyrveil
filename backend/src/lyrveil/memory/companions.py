"""What one member of a group takes from messages that other characters wrote too (docs/memory-engine.md, guard 7;
ADR 0090). The model reads all of them in one window and can take one character for another, or for the user, so code
looks at who wrote the sources of an item. Pure, and never used for a chat with one character."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from lyrveil.context.turn_order import called
from lyrveil.domain.memory_extraction import MAX_CONTENT_CHARS, ExtractedMemory
from lyrveil.domain.messages import Author
from lyrveil.memory.consistency import IDENTITY_CANDIDATE, is_about_user, subject_key
from lyrveil.memory.window import WindowMessage

# The user among the names that a text is searched for; no character has this id.
_USER = ""


@dataclass(frozen=True)
class Reader:
    """The member that a run remembers for: its id, the first name of every member that was in the group for the
    messages of the run, itself included, under its id in the order of the chat, and the name of the user."""

    character_id: str
    members: Mapping[str, str]
    user_name: str


def as_kept_by(item: ExtractedMemory, sources: Sequence[WindowMessage], reader: Reader) -> ExtractedMemory | None:
    """Returns `item` as the member may keep it, or None when it is not its own to keep.

    `sources` are the messages that the item cites, at least one. In this order:

    - An `identity_candidate` is None when only another member is asked to change: the user's words call others and not
      this one, or the only character among the sources is another.
    - A `character_fact` told by another member, or about one that the user's words call, is a fact of the story: a
      `fictional` `narrative_event` with no subject, no value and no target. So is a fact about the user that rests on
      the words of another member alone, when neither they nor the item name the user: whoever wrote them was most
      likely speaking of itself.
    - An item that rests on the words of another member alone and names nobody gets that member's name in front, because
      a memory without a name reads as one about the user. With more than one such member it is None.
    """
    writers = {source.character_id for source in sources if source.author is Author.CHARACTER}
    asked = [source.content for source in sources if source.author is Author.USER]
    by_others = bool(writers) and reader.character_id not in writers
    to_others = not writers and _calls_only_others("\n".join(asked), reader)
    if item.kind == IDENTITY_CANDIDATE:
        return None if by_others or _calls_only_others("\n".join(asked), reader) else item
    if item.kind == "character_fact" and (by_others or to_others):
        return _named(_story(item), writers or set(called("\n".join(asked), reader.members)), reader)
    if not by_others or asked:
        return item
    if is_about_user(item.kind, subject_key(item.subject)):
        said = "\n".join([item.content, *(source.content for source in sources)])
        if called(said, {_USER: reader.user_name}):
            return item
        item = _story(item)
    return _named(item, writers, reader)


def concerns(sources: Sequence[WindowMessage], reader: Reader) -> bool:
    """Tells whether a change of the relationship between the member and the user may rest on `sources`: at least one is
    of either of them. What two others say to each other changes nothing between these two."""
    return any(source.author is Author.USER or source.character_id == reader.character_id for source in sources)


def _calls_only_others(text: str, reader: Reader) -> bool:
    names = called(text, reader.members)
    return bool(names) and reader.character_id not in names


def _story(item: ExtractedMemory) -> ExtractedMemory:
    return item.model_copy(
        update={
            "relation": "new",
            "target_ref": None,
            "kind": "narrative_event",
            "provenance": "fictional",
            "subject": None,
            "value": None,
        }
    )


def _named(item: ExtractedMemory, about: set[str | None], reader: Reader) -> ExtractedMemory | None:
    """Returns `item` with the name of the one member of `about` before its content, unless the content names somebody
    already; None when nothing tells which of several it is about."""
    if called(item.content, {**reader.members, _USER: reader.user_name}):
        return item
    names = [name for member_id, name in reader.members.items() if member_id in about]
    if len(names) != 1:
        return None
    return item.model_copy(update={"content": f"{names[0]}: {item.content.strip()}"[:MAX_CONTENT_CHARS].rstrip()})
