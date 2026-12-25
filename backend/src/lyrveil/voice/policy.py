"""When a character answers with its voice (ADR 0095, ADR 0114): the habit of a chat, and what it says of one reply.
Pure.

Whether a reply can be spoken at all, for its kind, its language and the speech service, is decided elsewhere
(lyrveil.services.spoken_replies).
"""

import hashlib

from lyrveil.domain.voice import ChatVoiceReplies, VoiceReplies

# With `sometimes`, one in this many replies to a written message is spoken.
SOMETIMES_ONE_IN = 4


def habit_of(chat: ChatVoiceReplies, setting: VoiceReplies) -> VoiceReplies:
    """Returns the habit in force in a chat: its own, or `setting` when it follows the setting."""
    return setting if chat == "default" else chat


def answers_by_voice(habit: VoiceReplies, message_id: str, *, to_a_note: bool, asked: bool) -> bool:
    """Tells whether the reply `message_id` is a voice message. `to_a_note` tells that the newest message it answers is
    a voice note of the user, `asked` that one of the messages it answers asks for a voice message in words. Either is
    enough, but not against `never`, by which every reply is written.

    The same reply gets the same answer each time it is written, because the id decides and not a random number: a
    retry, a restart and a new version do not turn a voice message into a written one while the habit is the same.
    """
    if habit == "never":
        return False
    return to_a_note or asked or (habit == "sometimes" and _drawn(message_id))


def _drawn(message_id: str) -> bool:
    return hashlib.sha256(message_id.encode()).digest()[0] % SOMETIMES_ONE_IN == 0
