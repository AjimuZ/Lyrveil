"""The marks that tell the character which words were dictated (ADR 0094, docs/prompting.md, Dictated messages).

A model writes the transcript of a voice note, so a word can be wrong, and the character should read it for its sense.
The marks are made with the prompt and never stored: the memory, the search and the checks read the transcript alone.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from lyrveil.domain.messages import Author, Message
from lyrveil.domain.voice import VoiceSource

# Stands before a dictated message, of the history or among written ones. It never changes, so neither does the history.
VOICE_MARK = "(vocale)"


@dataclass(frozen=True)
class Dictation:
    """A current message that was dictated: `whole`, or in part, and then `text` is the message with VOICE_MARK before
    each dictated piece. The frame of the prompt explains both (lyrveil.prompts.formatter)."""

    text: str
    whole: bool


def is_dictated(message: Message) -> bool:
    """Tells whether the text of the message is what a model heard: a voice note of the user, whose transcript they
    neither corrected nor typed."""
    voice = message.voice
    return voice is not None and voice.source is VoiceSource.RECORDED and message.edited_at is None


def marked(message: Message) -> str:
    """Returns the text of the message, after VOICE_MARK when it was dictated."""
    return f"{VOICE_MARK} {message.content}" if is_dictated(message) else message.content


def dictation_of(messages: Sequence[Message], current: Message) -> Dictation | None:
    """Returns how `current` was dictated, or None when all of it was written. `current` is what split_messages made of
    `messages`: the user's messages from its number on, one under the other."""
    burst = [item for item in messages if item.author is Author.USER and item.content and item.seq >= current.seq]
    dictated = [item for item in burst if is_dictated(item)]
    if not dictated:
        return None
    if len(dictated) == len(burst):
        return Dictation(current.content, whole=True)
    return Dictation("\n".join(marked(item) for item in burst), whole=False)
