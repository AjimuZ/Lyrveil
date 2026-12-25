"""T-VOC-10, the pure half: when a character answers with its voice (ADR 0095, ADR 0114)."""

import pytest

from lyrveil.domain.identifiers import new_id
from lyrveil.domain.voice import ChatVoiceReplies, VoiceReplies
from lyrveil.voice.policy import SOMETIMES_ONE_IN, answers_by_voice, habit_of


@pytest.mark.parametrize(
    ("chat", "setting", "habit"),
    [
        ("default", "mirror", "mirror"),
        ("default", "never", "never"),
        ("never", "sometimes", "never"),
        ("sometimes", "never", "sometimes"),
        ("mirror", "sometimes", "mirror"),
    ],
)
def test_a_chat_follows_the_setting_until_it_has_a_habit_of_its_own(
    chat: ChatVoiceReplies, setting: VoiceReplies, habit: VoiceReplies
) -> None:
    assert habit_of(chat, setting) == habit


def test_a_voice_note_or_a_request_is_answered_by_voice_and_another_message_only_sometimes() -> None:
    replies = [new_id() for _ in range(2000)]
    for note, asked in ((True, False), (False, True), (True, True)):
        assert not any(answers_by_voice("never", reply, to_a_note=note, asked=asked) for reply in replies)
        assert all(answers_by_voice("mirror", reply, to_a_note=note, asked=asked) for reply in replies)
        assert all(answers_by_voice("sometimes", reply, to_a_note=note, asked=asked) for reply in replies)
    assert not any(answers_by_voice("mirror", reply, to_a_note=False, asked=False) for reply in replies)
    spoken = [answers_by_voice("sometimes", reply, to_a_note=False, asked=False) for reply in replies]
    # About one in four: the ids are new at each run, and five standard deviations are 97.
    assert abs(sum(spoken) - len(replies) / SOMETIMES_ONE_IN) < 100
    assert [answers_by_voice("sometimes", reply, to_a_note=False, asked=False) for reply in replies] == spoken
