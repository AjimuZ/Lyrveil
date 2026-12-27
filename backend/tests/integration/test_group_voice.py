"""The voice messages of a group on a real database (T-GRP-07; ADR 0090, ADR 0094, ADR 0095): only the transcript of a
note tells who answers it, and each member speaks with its own voice. Then a group of four, where two answer at a time
(T-GRP-14; ADR 0120), with a member that is asked something while a note waits (T-GRP-16).

The services and the two workers are those of test_spoken_replies.py, with fake runtimes for the speech and the text.
"""

from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from integration.chats import SECOND, add_second_member
from integration.test_conversations import add_character
from integration.test_group_rounds import whose_turn
from integration.test_reply_streaming import NOW, params_of
from integration.test_spoken_replies import Speaker, Talk
from integration.test_voice_messages import reply_id
from lyrveil.domain.messages import PENDING, MessageStatus
from lyrveil.jobs.policy import JobKind, JobStatus
from lyrveil.jobs.scheduler import write
from lyrveil.media.store import MediaStore
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.generation_record import Turn
from lyrveil.services.rounds import insert_reply

FIRST_NAME, SECOND_NAME = "Alba", "Chiara"
THIRD_NAME, FOURTH_NAME = "Bruno", "Dora"


class GroupTalk(Talk):
    """A chat of Alba, the member `first`, and Chiara, the member SECOND, whose notes say `says`, one for each."""

    def __init__(self, engine: Engine, media: MediaStore, *says: str) -> None:
        super().__init__(engine, media, Speaker(*says))
        self.first = self.chats.get(self.id).character_id
        self.names: dict[str | None, str] = {None: "Io", self.first: FIRST_NAME, SECOND: SECOND_NAME}
        write(engine, lambda connection: add_second_member(connection, self.id, NOW))
        self.runtime.current = whose_turn
        self.runtime.answer = lambda name: f"Sono {name}."

    def join(self, first_name: str) -> str:
        """Puts a new character in the group after the others and returns its id."""
        character_id = add_character(self.engine, first_name)
        self.names[character_id] = first_name
        write(self.engine, lambda c: conversation_repository.add_member(c, self.id, character_id))
        return character_id

    def seen(self) -> list[tuple[str, str]]:
        """Returns the first name of who wrote each message, "Io" for the user, with its text, "…" while it is
        awaited."""
        return [
            (self.names[item.character_id], "…" if item.status in PENDING else item.content)
            for item in self.messages.history(self.id).items
        ]

    def awaited(self) -> list[str]:
        """Returns the first names of the members that still have to write, in order."""
        return [name for name, content in self.seen() if name != "Io" and content == "…"]

    async def hear(self) -> None:
        """Runs the worker of the speech once."""
        assert await self.speech.run_once() is not None

    async def answer(self) -> None:
        """Runs the worker of the replies until nobody has to write."""
        while self.awaited():
            assert await self.main.run_once() is not None


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def media(tmp_path: Path) -> MediaStore:
    return MediaStore(tmp_path / "media")


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


@pytest.mark.anyio
async def test_a_note_is_answered_by_the_members_that_its_words_call(migrated: Engine, media: MediaStore) -> None:
    group = GroupTalk(migrated, media, "Come va?", "Chiara, ci sei?")
    sent = group.note("a")
    assert sent.reply is not None
    assert [reply.character_id for reply in (sent.reply, *sent.others)] == [group.first, SECOND]
    # Nobody knows yet whom the note calls. Nobody writes before that is known.
    assert group.seen() == [("Io", "…"), (FIRST_NAME, "…"), (SECOND_NAME, "…")]
    assert await group.main.run_once() is None
    await group.hear()
    assert group.awaited() == [FIRST_NAME, SECOND_NAME]
    await group.answer()

    # Chiara closed that round, so Alba closes this one, until the words name one of them.
    sent = group.note("b")
    assert sent.reply is not None
    assert [reply.character_id for reply in (sent.reply, *sent.others)] == [SECOND, group.first]
    before = len(group.published())
    await group.hear()
    assert group.seen()[-2:] == [("Io", "Chiara, ci sei?"), (SECOND_NAME, "…")]
    assert group.published()[before:] == [("message.updated", sent.message.id), ("message.deleted", sent.others[0].id)]
    assert sorted(group.jobs(JobKind.CHAT_REPLY)) == ["cancelled", "completed", "completed", "queued"]
    # The same upload again answers the note with the one reply that is left.
    again = group.note("b")
    assert (reply_id(again), again.others) == (reply_id(sent), ())
    await group.answer()
    assert group.seen()[-1] == (SECOND_NAME, "Sono Chiara.")


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("written_before", "said", "written_after", "answer"),
    [
        ("Ciao a tutti!", "Chiara, e tu?", None, [FIRST_NAME, SECOND_NAME]),
        ("Alba, ci sei?", "Alba, rispondi!", None, [FIRST_NAME]),
        ("Alba, ci sei?", "Che fate?", None, [FIRST_NAME, SECOND_NAME]),
        (None, "Chiara, come stai?", "Alba, e tu?", [FIRST_NAME, SECOND_NAME]),
        (None, "Chiara, come stai?", "Dimmi, Chiara.", [SECOND_NAME]),
    ],
)
async def test_a_member_that_another_message_calls_stays(
    migrated: Engine,
    media: MediaStore,
    written_before: str | None,
    said: str,
    written_after: str | None,
    answer: list[str],
) -> None:
    group = GroupTalk(migrated, media, said)
    if written_before is not None:
        group.write(written_before)
    group.note()
    if written_after is not None:
        group.write(written_after)
    await group.hear()
    assert group.awaited() == answer


@pytest.mark.anyio
async def test_a_member_that_still_owes_an_answer_gives_it(migrated: Engine, media: MediaStore) -> None:
    group = GroupTalk(migrated, media, "Alba, dove sei?", "Alba, a dopo!")
    group.write("Come va?")
    assert await group.main.run_once() is not None
    # Alba has answered and Chiara not yet: the note calls Alba again, and Chiara still answers the first message.
    group.note("a")
    await group.hear()
    assert group.seen() == [
        ("Io", "Come va?"),
        (FIRST_NAME, "Sono Alba."),
        ("Io", "Alba, dove sei?"),
        (SECOND_NAME, "…"),
        (FIRST_NAME, "…"),
    ]
    await group.answer()
    # Everybody has answered everything, so only Alba is called now.
    group.note("b")
    await group.hear()
    assert group.awaited() == [FIRST_NAME]


@pytest.mark.anyio
async def test_a_note_that_joins_the_reply_to_the_one_before_calls_only_whom_it_names(
    migrated: Engine, media: MediaStore
) -> None:
    group = GroupTalk(migrated, media, "Alba, ci sei?", "Alba, rispondi!", "Chiara, e tu?")
    group.note("a")
    await group.hear()
    assert group.awaited() == [FIRST_NAME]
    # Chiara was let go once. She waits for the second note like anybody, and is let go again.
    group.note("b")
    assert group.awaited() == [FIRST_NAME, SECOND_NAME]
    await group.hear()
    assert group.awaited() == [FIRST_NAME]
    group.note("c")
    await group.hear()
    assert group.awaited() == [FIRST_NAME, SECOND_NAME]
    assert [content for name, content in group.seen() if name == "Io"] == [
        "Alba, ci sei?",
        "Alba, rispondi!",
        "Chiara, e tu?",
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("deleted", [False, True])
async def test_a_note_without_words_leaves_nobody_waiting_for_it(
    migrated: Engine, media: MediaStore, deleted: bool
) -> None:
    group = GroupTalk(migrated, media, "")
    group.write("Chiara, ci sei?")
    sent = group.note()
    assert [reply.character_id for reply in sent.others] == [group.first]
    if deleted:
        assert [kind for kind, _ in group.messages.delete(sent.message.id)] == ["message.deleted"]
    else:
        await group.hear()
        assert group.message(sent.message.id).status is MessageStatus.FAILED
    # Chiara had a message to answer before the note came.
    assert group.awaited() == [SECOND_NAME]
    assert sorted(group.jobs(JobKind.CHAT_REPLY)) == [JobStatus.CANCELLED, JobStatus.QUEUED]


@pytest.mark.anyio
async def test_each_member_speaks_with_its_own_voice(migrated: Engine, media: MediaStore) -> None:
    group = GroupTalk(migrated, media, "Come va?")
    group.note()
    await group.hear()
    await group.answer()
    for _ in range(2):
        await group.hear()
    alba, chiara = group.voices.asked
    assert (alba.text, chiara.text) == ("Sono Alba.", "Sono Chiara.")
    assert alba.voice != chiara.voice
    with migrated.connect() as connection:
        chosen = connection.execute(text("SELECT character_id, voice FROM character_voices"))
        assert {row[0]: row[1] for row in chosen} == {group.first: alba.voice, SECOND: chiara.voice}
        owners = "SELECT character_id FROM voice_clips WHERE source = 'synthesized' ORDER BY id"
        assert [row[0] for row in connection.execute(text(owners))] == [group.first, SECOND]

    # One of them is asked for a voice message, and the other stays silent.
    group.write("Chiara, mandami un vocale")
    await group.answer()
    await group.hear()
    assert group.seen()[-1] == (SECOND_NAME, "Sono Chiara.")
    assert [asked.voice for asked in group.voices.asked] == [alba.voice, chiara.voice, chiara.voice]


@pytest.mark.anyio
async def test_a_voice_message_that_is_asked_of_one_member_is_not_asked_of_another(
    migrated: Engine, media: MediaStore
) -> None:
    """T-GRP-15: the member that the user chooses answers the same message, and that one wants the voice of Chiara."""
    group = GroupTalk(migrated, media)
    group.write("Chiara, mandami un vocale")
    await group.answer()
    group.messages.speak(group.id, group.first)
    await group.answer()
    assert group.seen()[1:] == [(SECOND_NAME, "Sono Chiara."), (FIRST_NAME, "Sono Alba.")]
    assert [message.voice is not None for message in group.shown()] == [False, True, False]


@pytest.mark.anyio
@pytest.mark.parametrize(
    "sent", [["Ciao, come va?", "Alba, mandami un vocale"], ["Alba, mandami un vocale", "Anche tu, Chiara"]]
)
async def test_only_the_member_named_with_the_voice_message_records_it(
    migrated: Engine, media: MediaStore, sent: list[str]
) -> None:
    """T-GRP-15: both members answer both messages, and only one of these asks for a voice, by name."""
    group = GroupTalk(migrated, media)
    for content in sent:
        group.write(content)
    await group.answer()
    assert group.seen()[2:] == [(FIRST_NAME, "Sono Alba."), (SECOND_NAME, "Sono Chiara.")]
    assert [message.voice is not None for message in group.shown()] == [False, False, True, False]


def group_of_four(engine: Engine, media: MediaStore, *says: str) -> GroupTalk:
    group = GroupTalk(engine, media, *says)
    group.join(THIRD_NAME)
    group.join(FOURTH_NAME)
    return group


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("written_before", "said", "written_after", "answer"),
    [
        # Nobody has written yet, so the first two of the chat answer.
        (None, ["Che fate stasera?"], None, [FIRST_NAME, SECOND_NAME]),
        (None, ["Buongiorno a tutti!"], None, [FIRST_NAME, SECOND_NAME, THIRD_NAME, FOURTH_NAME]),
        # The words of each note count as if they had been there from the start.
        (None, ["Che fate?", "Dora, e tu?"], None, [FIRST_NAME, SECOND_NAME, FOURTH_NAME]),
        (None, ["Dora, ci sei?", "Che fate?"], None, [FOURTH_NAME]),
        (None, ["Che fate?"], "Dora, e tu?", [FIRST_NAME, SECOND_NAME, FOURTH_NAME]),
        (None, ["Dora, ci sei?"], "Che fate?", [FOURTH_NAME]),
        # A reply that already waits answers what names nobody.
        ("Ciao!", ["Come va?"], None, [FIRST_NAME, SECOND_NAME]),
        ("Bruno, ci sei?", ["Come va?"], None, [THIRD_NAME]),
        ("Bruno, ci sei?", ["Ragazzi, come va?"], None, [THIRD_NAME, FIRST_NAME, SECOND_NAME, FOURTH_NAME]),
        # A note without words asks for nobody.
        ("Ciao!", [""], None, [FIRST_NAME, SECOND_NAME]),
        (None, ["", "Come va?"], None, [FIRST_NAME, SECOND_NAME]),
        (None, [""], None, []),
        # The photo that a note asks for comes after the replies to what was written before.
        ("Ciao!", ["Mandami una foto"], None, [FIRST_NAME, SECOND_NAME, FIRST_NAME]),
    ],
)
async def test_a_note_in_a_larger_group_keeps_those_that_its_words_would_have_called(
    migrated: Engine,
    media: MediaStore,
    written_before: str | None,
    said: list[str],
    written_after: str | None,
    answer: list[str],
) -> None:
    group = group_of_four(migrated, media, *said)
    if written_before is not None:
        group.write(written_before)
    for number in range(len(said)):
        group.note(f"note-{number}")
    if written_after is not None:
        group.write(written_after)
    # Nobody knows yet whom the notes call, so everybody waits.
    assert sorted(group.awaited()) == sorted([FIRST_NAME, SECOND_NAME, THIRD_NAME, FOURTH_NAME])
    for _ in said:
        await group.hear()
    assert group.awaited() == answer
    replies = [message for message in group.shown() if message.character_id is not None and message.kind == "text"]
    assert [params_of(migrated, reply.id) for reply in replies] == [None] * len(replies), "nobody waits for a note now"


@pytest.mark.anyio
async def test_a_note_in_the_middle_of_a_round_adds_nobody_unless_it_calls_them(
    migrated: Engine, media: MediaStore
) -> None:
    group = group_of_four(migrated, media, "E poi?", "Che fate?", "E domani?")
    group.write("Ciao!")
    assert await group.main.run_once() is not None
    # Alba has answered. Chiara still answers "Ciao!", and the note with it.
    group.note("a")
    assert group.awaited() == [SECOND_NAME, FIRST_NAME, THIRD_NAME, FOURTH_NAME]
    await group.hear()
    assert group.awaited() == [SECOND_NAME]
    await group.answer()

    # Chiara wrote last, and Bruno comes before Dora in the chat.
    group.note("b")
    await group.hear()
    assert group.awaited() == [SECOND_NAME, THIRD_NAME]
    assert await group.main.run_once() is not None
    # Bruno waited for a note too, but its words are there: the next note finds him as one that was asked.
    group.note("c")
    await group.hear()
    assert group.awaited() == [THIRD_NAME]


@pytest.mark.anyio
async def test_a_note_in_a_group_where_everybody_answers(migrated: Engine, media: MediaStore) -> None:
    group = group_of_four(migrated, media, "Dora, ci sei?", "Come va?")
    group.write("Ciao!")
    await group.answer()
    group.chats.update(group.id, {"group_reply_mode": "all"})
    # Bruno did not answer "Ciao!", which had called two: it is not for him now.
    group.note("a")
    await group.hear()
    assert group.awaited() == [FOURTH_NAME]
    await group.answer()
    group.note("b")
    await group.hear()
    assert sorted(group.awaited()) == sorted([FIRST_NAME, SECOND_NAME, THIRD_NAME, FOURTH_NAME])


@pytest.mark.anyio
async def test_the_member_that_the_user_chooses_stays_when_the_note_calls_another_one(
    migrated: Engine, media: MediaStore
) -> None:
    """T-GRP-15: everybody waits for the note, so the choice adds no reply and only holds the one that is there."""
    group = group_of_four(migrated, media, "Alba, ci sei?")
    group.write("Ciao!")
    await group.answer()
    group.note()
    waiting = group.awaited()
    assert sorted(waiting) == sorted([FIRST_NAME, SECOND_NAME, THIRD_NAME, FOURTH_NAME])
    group.messages.speak(group.id, group.chats.get(group.id).member_ids[3])
    assert group.awaited() == waiting
    await group.hear()
    assert group.awaited() == [FOURTH_NAME, FIRST_NAME]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("moves", "said", "answer"),
    [
        # As for written words: the message calls two, and then the user adds one.
        (["note", "choose"], ["Che fate stasera?"], [SECOND_NAME, THIRD_NAME, FOURTH_NAME]),
        # The words of the note find a member that already waits, and call nobody else.
        (["choose", "note"], ["Che fate stasera?"], [FOURTH_NAME]),
        (["note", "choose", "note"], ["", "E poi?"], [FOURTH_NAME]),
        (["note", "choose", "note"], ["Alba, ci sei?", "E poi?"], [FOURTH_NAME, FIRST_NAME]),
        # A second choice changes nothing.
        (["note", "choose", "note", "choose"], ["", "E poi?"], [FOURTH_NAME]),
    ],
)
async def test_the_moment_of_the_choice_tells_what_the_words_of_a_note_add(
    migrated: Engine, media: MediaStore, moves: list[str], said: list[str], answer: list[str]
) -> None:
    """T-GRP-15: the user makes Dora speak before a note, or while its transcript is not there yet."""
    group = group_of_four(migrated, media, *said)
    group.write("Ciao!")
    await group.answer()
    dora = group.chats.get(group.id).member_ids[3]
    for number, move in enumerate(moves):
        if move == "note":
            group.note(f"note-{number}")
        else:
            group.messages.speak(group.id, dora)
    for _ in said:
        await group.hear()
    assert group.awaited() == answer
    chosen = [message for message in group.shown() if message.character_id == dora]
    assert [params_of(migrated, reply.id) for reply in chosen] == [{"turn": "user"}], "nobody waits for a note now"


@pytest.mark.anyio
async def test_a_member_is_chosen_while_the_first_note_of_the_chat_waits(migrated: Engine, media: MediaStore) -> None:
    """T-GRP-15: no message has a text yet, and one member has no reply because the user stopped it."""
    group = group_of_four(migrated, media, "Che fate stasera?")
    sent = group.note()
    [_, bruno, dora] = sent.others
    assert bruno.job_id is not None
    group.control.cancel(bruno.job_id)
    assert group.messages.speak(group.id, dora.character_id or "")[0].id == dora.id
    again, job = group.messages.speak(group.id, bruno.character_id or "")
    assert (again.id != bruno.id, again.job_id) == (True, job.id)
    assert group.awaited() == [FIRST_NAME, SECOND_NAME, FOURTH_NAME, THIRD_NAME]
    # Nobody writes before the transcript is there, the member that was chosen included.
    assert await group.main.run_once() is None
    await group.hear()
    assert group.awaited() == [FIRST_NAME, SECOND_NAME, FOURTH_NAME, THIRD_NAME]
    assert [params_of(migrated, message_id) for message_id in (dora.id, again.id)] == [{"turn": "user"}] * 2


@pytest.mark.anyio
@pytest.mark.parametrize("stopped", [False, True])
async def test_a_note_that_arrives_before_the_question_ends_comes_first(
    migrated: Engine, media: MediaStore, stopped: bool
) -> None:
    """T-GRP-16: the member that is asked something waits for the note as everybody does, and gets no second reply. When
    the user has stopped it, the question does not bring it back."""
    group = group_of_four(migrated, media, "Chiara, ci sei?")
    group.write("Ciao!")

    def speak_up(_index: int) -> None:
        group.runtime.after_token = None
        sent = group.note()
        [bruno] = [reply for reply in sent.others if group.names[reply.character_id] == THIRD_NAME]
        if stopped:
            assert bruno.job_id is not None
            group.control.cancel(bruno.job_id)

    group.runtime.answer = lambda name: "Bruno, tu che fai?" if name == FIRST_NAME else f"Sono {name}."
    group.runtime.after_token = speak_up
    assert await group.main.run_once() is not None
    assert group.seen()[1] == (FIRST_NAME, "Bruno, tu che fai?")
    waiting = [SECOND_NAME, FIRST_NAME, THIRD_NAME, FOURTH_NAME]
    assert group.awaited() == [name for name in waiting if not (stopped and name == THIRD_NAME)]
    await group.hear()
    assert group.awaited() == [SECOND_NAME]
    assert "message.created" not in [kind for kind, _ in group.told()]


@pytest.mark.anyio
@pytest.mark.parametrize("turn", [Turn.USER, Turn.MEMBER])
async def test_a_reply_that_somebody_else_asked_for_stays_and_says_so(
    migrated: Engine, media: MediaStore, turn: Turn
) -> None:
    group = GroupTalk(migrated, media, "Alba, ci sei?")
    group.join(THIRD_NAME)
    dora = group.join(FOURTH_NAME)
    asked = write(migrated, lambda connection: insert_reply(connection, group.id, dora, NOW, turn=turn))
    sent = group.note()
    await group.hear()
    assert group.awaited() == [FOURTH_NAME, FIRST_NAME]
    await group.answer()
    assert group.seen()[1:] == [(FOURTH_NAME, "Sono Dora."), (FIRST_NAME, "Sono Alba.")]
    alba = next(reply for reply in sent.others if reply.character_id == group.first)
    assert params_of(migrated, asked.id)["turn"] == turn.value
    assert "turn" not in params_of(migrated, alba.id)
