"""The photos of a group on a real database (T-GRP-08; ADR 0090, ADR 0070): one member sends the photo that a message or
a voice note asks for, drawn from its own card, its own last photo and its own wardrobe, and nobody else answers.

The image job runs as in test_image_job.py, and the speech worker as in test_group_voice.py, with their fakes.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Connection, Engine

from integration.chats import SECOND, add_second_member, write_message
from integration.test_group_voice import (
    FIRST_NAME,
    FOURTH_NAME,
    SECOND_NAME,
    THIRD_NAME,
    GroupTalk,
    group_of_four,
)
from integration.test_image_caption import CARD
from integration.test_image_job import STAMP, Harness, conversation_of, scalar, scene_prompts
from lyrveil.domain.card import CharacterCard
from lyrveil.domain.errors import ConflictError, ValidationFailedError
from lyrveil.domain.messages import MessageStatus
from lyrveil.jobs.policy import JobKind, JobStatus, RequiredMode
from lyrveil.jobs.scheduler import write
from lyrveil.media.store import MediaStore
from lyrveil.persistence import characters as character_repository
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.prompts.image_scene import EXAMPLE_RESULT
from lyrveil.services.messages import MessageService

CHIARA = CharacterCard.model_validate(
    {
        "identity": {"first_name": "Chiara", "age": 31, "grammatical_gender": "femminile", "setting": "Torino, oggi"},
        "traits": [{"category": "main_trait", "description": "Calma e ironica."}],
        "communication": {"message_length": "medi", "narration": "nessuna"},
        "visual": {
            "subject_tag": "1girl",
            "identity_en": {"hair_color": "black hair", "eye_color": "brown eyes"},
            "usual_outfit_en": ["wool coat"],
            "outfits": [{"key": "festa", "label": "Festa", "tags_en": ["green dress"]}],
        },
    }
)
LAST_PHOTO = "Ultima foto di questa chat, mandata adesso:"


class GroupPhotos(Harness):
    """A chat `id` of Nerea, the member `first`, and Chiara, the member SECOND, whose photos are drawn."""

    def __init__(self, engine: Engine, media: MediaStore) -> None:
        super().__init__(engine, media, [111, 222, 333, 444])
        self.id = conversation_of(engine, CARD)
        self.first = str(scalar(engine, "SELECT character_id FROM conversations WHERE id = :id", id=self.id))
        write(engine, lambda c: character_repository.insert(c, character_id=SECOND, card=CHIARA, now=STAMP))
        write(engine, lambda c: add_second_member(c, self.id, STAMP))

    def written(self) -> list[tuple[str | None, str]]:
        """Returns who wrote each message, None for the user, with its kind."""
        return [(item.character_id, item.kind) for item in MessageService(self.engine).history(self.id).items]

    async def photo(self, request: str, **options: Any) -> dict[str, Any]:
        """Asks for a photo, draws it and returns the metadata of the image."""
        self.images.request(self.id, request, **options)
        done = await self.run_all()
        assert (done.status, done.result is not None) == (JobStatus.COMPLETED, True)
        assert done.result is not None
        return self.images.get(done.result["image_id"])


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
async def test_the_member_that_is_asked_sends_its_own_photo(migrated: Engine, media: MediaStore) -> None:
    group = GroupPhotos(migrated, media)
    write(migrated, lambda c: write_message(c, group.id, group.first, "Sono in spiaggia col costume.", STAMP))
    sent = group.images.request(group.id, "Chiara, mandami una foto")
    assert (sent.reply.kind, sent.reply.character_id, sent.others) == ("image", SECOND, ())
    assert group.job(sent.job.id).character_id == SECOND
    done = await group.run_all()
    assert done.result is not None
    assert group.written() == [(group.first, "text"), (None, "text"), (SECOND, "mixed")]
    assert scalar(migrated, "SELECT count(*) FROM generation_jobs WHERE kind = 'chat_reply'") == 0

    # The picture is drawn from her card, not from that of the first member.
    image = group.images.get(done.result["image_id"])
    assert image["character_id"] == SECOND
    assert "black hair" in image["prompt_positive"]
    assert "wool coat" in image["prompt_positive"]
    assert "red hair" not in image["prompt_positive"]
    # The scene knows who else writes, and that what the others say of themselves is not hers.
    [scene] = scene_prompts(group)
    assert "Questa è una chat di gruppo. Il personaggio dell'immagine è Chiara. Chiunque altro scriva (Nerea)" in scene
    assert "\nNerea: Sono in spiaggia col costume.\n" in scene
    assert "\nUtente: Chiara, mandami una foto\n" in scene

    # The same photo drawn again is still hers.
    again = group.images.regenerate(image["id"])
    assert (again.message.character_id, group.job(again.job.id).character_id) == (SECOND, SECOND)
    await group.run_stage(RequiredMode.IMAGE)
    await group.run_stage(RequiredMode.NONE)
    assert scalar(migrated, "SELECT group_concat(DISTINCT character_id) FROM generated_images") == SECOND


@pytest.mark.anyio
async def test_a_photo_starts_from_the_last_one_of_the_same_member(migrated: Engine, media: MediaStore) -> None:
    group = GroupPhotos(migrated, media)
    # Nobody is named: the members take turns, as in a round of messages.
    assert (await group.photo("Mandami una foto"))["character_id"] == group.first
    group.text.scene = json.dumps({**EXAMPLE_RESULT, "location": ["kitchen", "indoors"]})
    assert (await group.photo("Mandami una foto"))["character_id"] == SECOND
    assert (await group.photo("Nerea, mandami un'altra foto"))["character_id"] == group.first
    first, second, third = scene_prompts(group)
    assert LAST_PHOTO not in first
    # Chiara is not at the harbor where Nerea took hers.
    assert LAST_PHOTO not in second
    [previous] = [line for line in third.split(LAST_PHOTO)[1].splitlines() if line.startswith("{")][:1]
    assert json.loads(previous)["location"] == ["harbor", "pier"]


@pytest.mark.anyio
async def test_who_left_keeps_its_name_in_the_scene_and_its_photo_as_it_is(migrated: Engine, media: MediaStore) -> None:
    """T-GRP-17: the scene still tells who wrote what, names only who is there, and nobody draws for who left."""
    group = GroupPhotos(migrated, media)
    identity = CHIARA.identity.model_copy(update={"first_name": "Tessa"})
    tessa = CHIARA.model_copy(update={"identity": identity})

    def join(connection: Connection) -> None:
        character_repository.insert(connection, character_id="tessa", card=tessa, now=STAMP)
        assert conversation_repository.add_member(connection, group.id, "tessa")
        write_message(connection, group.id, SECOND, "Sono in spiaggia.", STAMP)

    write(migrated, join)
    hers = await group.photo("Chiara, mandami una foto")
    assert hers["character_id"] == SECOND
    write(migrated, lambda c: conversation_repository.remove_member(c, group.id, SECOND))
    with pytest.raises(ConflictError, match="Chiara non è più nel gruppo"):
        group.images.regenerate(hers["id"])

    assert (await group.photo("Nerea, mandami una foto"))["character_id"] == group.first
    scene = scene_prompts(group)[-1]
    assert "\nChiara: Sono in spiaggia.\n" in scene
    assert "Chiunque altro scriva (Tessa)" in scene


def test_an_outfit_comes_from_the_wardrobe_of_the_member_that_sends(migrated: Engine, media: MediaStore) -> None:
    group = GroupPhotos(migrated, media)
    with pytest.raises(ValidationFailedError):
        group.images.request(group.id, "Nerea, mandami una foto", outfit="festa")
    assert group.written() == []
    sent = group.images.request(group.id, "Chiara, mandami una foto", outfit="festa")
    assert sent.reply.character_id == SECOND


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("written_before", "said", "left"),
    [
        (None, "Chiara, mandami una foto", [(SECOND_NAME, "image")]),
        (None, "Mandami una foto", [(FIRST_NAME, "image")]),
        # Alba still has her own message to answer.
        ("Alba, ci sei?", "Chiara, mandami una foto", [(FIRST_NAME, "text"), (SECOND_NAME, "image")]),
        (
            "Ciao a tutti!",
            "Alba, mandami una foto",
            [(FIRST_NAME, "text"), (SECOND_NAME, "text"), (FIRST_NAME, "image")],
        ),
    ],
)
async def test_one_member_sends_the_photo_that_a_note_asks_for(
    migrated: Engine, media: MediaStore, written_before: str | None, said: str, left: list[tuple[str, str]]
) -> None:
    group = GroupTalk(migrated, media, said)
    if written_before is not None:
        group.write(written_before)
    group.note()
    await group.hear()
    names = {group.first: FIRST_NAME, SECOND: SECOND_NAME}
    waiting = [message for message in group.shown() if message.character_id is not None]
    assert [(names[message.character_id or ""], message.kind) for message in waiting] == left
    assert group.jobs(JobKind.IMAGE_REQUEST) == [JobStatus.QUEUED]
    # Sending the upload again draws no other photo.
    group.note()
    assert group.jobs(JobKind.IMAGE_REQUEST) == [JobStatus.QUEUED]


def answers(group: GroupTalk) -> list[tuple[str, str]]:
    """Returns who wrote, or still has to write, each message of the characters, with its kind."""
    return [(group.names[item.character_id], item.kind) for item in group.shown() if item.character_id is not None]


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("larger", "said", "left"),
    [
        (True, ["Dora, mandami una foto", "Che fate?"], [(FIRST_NAME, "text"), (SECOND_NAME, "text")]),
        (True, ["Dora, mandami una foto", "Chiara, ci sei?"], [(SECOND_NAME, "text")]),
        (False, ["Chiara, mandami una foto", "Alba, ci sei?"], [(FIRST_NAME, "text")]),
        # A note without words asks for nothing more.
        (False, ["Chiara, mandami una foto", ""], []),
    ],
)
async def test_the_note_that_a_photo_answers_asks_nobody_else_when_the_next_one_has_its_words(
    migrated: Engine, media: MediaStore, larger: bool, said: list[str], left: list[tuple[str, str]]
) -> None:
    group = group_of_four(migrated, media, *said) if larger else GroupTalk(migrated, media, *said)
    for number in range(len(said)):
        group.note(f"note-{number}")
    for _ in said:
        await group.hear()
    assert answers(group) == [*left, (FOURTH_NAME if larger else SECOND_NAME, "image")]


@pytest.mark.anyio
@pytest.mark.parametrize("spoken", [False, True])
@pytest.mark.parametrize(
    ("said", "sender"), [("Mandami una foto", THIRD_NAME), ("Dora, mandami una foto", FOURTH_NAME)]
)
async def test_the_member_that_waits_sends_the_photo_that_names_nobody(
    migrated: Engine, media: MediaStore, spoken: bool, said: str, sender: str
) -> None:
    """The same words ask the same member, written or spoken."""
    group = group_of_four(migrated, media, said)
    group.write("Bruno, ci sei?")
    if spoken:
        group.note()
        await group.hear()
    else:
        group.write(said)
    assert answers(group) == [(THIRD_NAME, "text"), (sender, "image")]


@pytest.mark.anyio
@pytest.mark.parametrize(("said", "sender"), [("Chiara, mandami una foto", None), ("Mandami una foto", FIRST_NAME)])
async def test_a_member_that_the_user_stopped_sends_no_photo(
    migrated: Engine, media: MediaStore, said: str, sender: str | None
) -> None:
    group = GroupTalk(migrated, media, said)
    sent = group.note()
    [chiara] = sent.others
    assert chiara.job_id is not None
    group.control.cancel(chiara.job_id)
    await group.hear()
    assert group.awaited() == ([] if sender is None else [sender])
    assert len(group.jobs(JobKind.IMAGE_REQUEST)) == (0 if sender is None else 1)


@pytest.mark.anyio
async def test_the_typed_text_of_a_failed_note_asks_one_member_too(migrated: Engine, media: MediaStore) -> None:
    group = GroupTalk(migrated, media, "")
    failed = group.note()
    await group.hear()
    assert group.message(failed.message.id).status is MessageStatus.FAILED
    typed = group.notes.write_text(failed.message.id, "Chiara, mandami una foto")
    assert typed.reply is not None
    assert (typed.reply.kind, typed.reply.character_id, typed.others) == ("image", SECOND, ())
    assert group.awaited() == [SECOND_NAME]
