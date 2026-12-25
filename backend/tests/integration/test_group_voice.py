"""The voice messages of a group on a real database (T-GRP-07; ADR 0090, ADR 0094, ADR 0095): only the transcript of a
note tells who answers it, and each member speaks with its own voice.

The services and the two workers are those of test_spoken_replies.py, with fake runtimes for the speech and the text.
"""

from pathlib import Path

import pytest
from sqlalchemy import Engine, text

from integration.chats import SECOND, add_second_member
from integration.test_group_rounds import whose_turn
from integration.test_reply_streaming import NOW
from integration.test_spoken_replies import Speaker, Talk
from integration.test_voice_messages import reply_id
from lyrveil.domain.messages import PENDING, MessageStatus
from lyrveil.jobs.policy import JobKind, JobStatus
from lyrveil.jobs.scheduler import write
from lyrveil.media.store import MediaStore
from lyrveil.persistence.migrations import upgrade_to_head

FIRST_NAME, SECOND_NAME = "Alba", "Chiara"


class GroupTalk(Talk):
    """A chat of Alba, the member `first`, and Chiara, the member SECOND, whose notes say `says`, one for each."""

    def __init__(self, engine: Engine, media: MediaStore, *says: str) -> None:
        super().__init__(engine, media, Speaker(*says))
        self.first = self.chats.get(self.id).character_id
        write(engine, lambda connection: add_second_member(connection, self.id, NOW))
        self.runtime.current = whose_turn
        self.runtime.answer = lambda name: f"Sono {name}."

    def seen(self) -> list[tuple[str, str]]:
        """Returns the first name of who wrote each message, "Io" for the user, with its text, "…" while it is
        awaited."""
        names = {None: "Io", self.first: FIRST_NAME, SECOND: SECOND_NAME}
        return [
            (names[item.character_id], "…" if item.status in PENDING else item.content)
            for item in self.messages.history(self.id).items
        ]

    def awaited(self) -> list[str]:
        """Returns the first names of the members that still have to write, in order."""
        return [name for name, content in self.seen() if content == "…"]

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
