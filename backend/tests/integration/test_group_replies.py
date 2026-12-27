"""The replies of a group on a real database (T-GRP-04; ADR 0090): what the prompt of each member is built from, also
when one came later or has left (T-GRP-17; ADR 0120)."""

import pytest
from sqlalchemy import Connection, Engine, text

from integration.chats import SECOND, add_second_member, write_message
from integration.test_conversation_purge import add_image
from integration.test_conversations import add_character
from integration.test_memory_invalidation import START, start_chat, values
from lyrveil.context.builder import ContextRequest
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.services.chat_inference import load_context_request

NOW = to_utc_text(START)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


class Group:
    """A group of Dario, the first member, and Chiara."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        self.conversation_id = start_chat(engine)
        write(engine, lambda connection: add_second_member(connection, self.conversation_id, NOW))
        [[self.first]] = values(engine, "SELECT character_id FROM conversations")

    def says(self, member: str | None, content: str, **checks: int) -> str:
        return write(
            self.engine,
            lambda connection: write_message(connection, self.conversation_id, member, content, NOW, checks),
        )

    def request(self, member: str | None, before_seq: int = 1000) -> ContextRequest:
        """Returns what the reply of `member` at `before_seq` is built from."""

        def load(connection: Connection) -> ContextRequest | None:
            return load_context_request(
                connection, self.conversation_id, before_seq, now=START, burst=True, character_id=member
            )

        found = read(self.engine, load)
        assert found is not None
        return found


def test_each_member_reads_the_same_messages_with_its_own_card_and_notes(migrated: Engine) -> None:
    group = Group(migrated)
    group.says(None, "Ciao a tutti.")
    group.says(group.first, "Ciao!", V9=1)
    group.says(SECOND, "Eccomi.", V8=1)
    group.says(None, "Che fate stasera?")
    group.says(None, "Io sono libero.")
    dario, chiara = group.request(group.first), group.request(SECOND)

    assert [message.seq for message in dario.history] == [message.seq for message in chiara.history] == [1, 2, 3, 4, 5]
    assert dario.current is None
    assert [dario.card.identity.first_name, chiara.card.identity.first_name] == ["Dario", "Chiara"]
    assert [other.character_id for other in dario.company] == [SECOND]
    assert [other.card.identity.first_name for other in chiara.company] == ["Dario"]
    assert dario.character_id == group.first
    assert chiara.character_id == SECOND
    # The user's messages in a row are what both answer, and the notes come from the member's own replies.
    assert dario.answered_from == chiara.answered_from == 4
    assert dario.current_text == "Che fate stasera?\nIo sono libero."
    assert len(dario.notes) == len(chiara.notes) == 1
    assert dario.notes != chiara.notes
    # Without a member it is the first one's.
    assert group.request(None).character_id == group.first


def test_the_last_member_of_a_round_reads_the_replies_before_its_own(migrated: Engine) -> None:
    group = Group(migrated)
    group.says(None, "Che fate stasera?")
    group.says(group.first, "Resto a casa.")
    chiara = group.request(SECOND)
    assert [message.content for message in chiara.history] == ["Che fate stasera?", "Resto a casa."]
    assert chiara.answered_from == 1
    assert chiara.current_text == "Che fate stasera?"
    # A reply written again reads only what came before it.
    assert [message.content for message in group.request(group.first, 2).history] == ["Che fate stasera?"]


def test_a_group_without_a_word_of_the_user_has_nothing_to_answer(migrated: Engine) -> None:
    group = Group(migrated)
    group.says(group.first, "C'è qualcuno?")

    def load(connection: Connection) -> ContextRequest | None:
        return load_context_request(connection, group.conversation_id, 1000, now=START, character_id=SECOND)

    assert read(migrated, load) is None


def test_who_left_is_still_named_and_who_came_later_reads_what_was_there(migrated: Engine) -> None:
    group = Group(migrated)
    group.says(None, "Ciao a tutti.")
    group.says(SECOND, "Eccomi.")
    tessa = add_character(migrated, "Tessa")

    def change(connection: Connection) -> None:
        assert conversation_repository.add_member(connection, group.conversation_id, tessa)
        conversation_repository.remove_member(connection, group.conversation_id, SECOND)

    write(migrated, change)
    group.says(None, "Tessa, ci sei?")
    hers, his = group.request(tessa), group.request(group.first)

    assert [message.seq for message in hers.history] == [message.seq for message in his.history] == [1, 2, 3]
    assert [other.character_id for other in hers.company] == [group.first]
    assert [other.character_id for other in his.company] == [tessa]
    assert [other.card.identity.first_name for other in (*hers.former, *his.former)] == ["Chiara", "Chiara"]
    assert (hers.joined_later, his.joined_later) == (True, False)


def test_a_character_added_by_mistake_changes_no_prompt(migrated: Engine) -> None:
    """T-GRP-18: nobody wrote while she was there, so the replies of the others are built as before."""
    group = Group(migrated)
    group.says(None, "Ciao a tutti.")
    before = group.request(group.first)
    tessa = add_character(migrated, "Tessa")

    def change(connection: Connection) -> None:
        assert conversation_repository.add_member(connection, group.conversation_id, tessa)
        conversation_repository.remove_member(connection, group.conversation_id, tessa)

    write(migrated, change)
    assert group.request(group.first) == before


def test_the_last_photo_is_the_one_of_the_member(migrated: Engine) -> None:
    group = Group(migrated)
    group.says(None, "Mi mandi una foto?")
    message_id = group.says(group.first, "Eccola.")

    def add_photo(connection: Connection) -> None:
        add_image(connection, "photo", group.first, group.conversation_id)
        connection.execute(
            text(
                "UPDATE generated_images SET message_id = :message, outfit_key = 'scene', created_at = :now, "
                "prompt_positive = 'park, red dress', "
                "scene_json = json_object('location', json_array('park'), 'scene_clothing', json_array('red dress'))"
            ),
            {"message": message_id, "now": NOW},
        )
        connection.execute(
            text("UPDATE message_variants SET image_id = 'photo' WHERE message_id = :id"), {"id": message_id}
        )

    write(migrated, add_photo)
    group.says(None, "Bella!")
    assert group.request(group.first).photo[0].startswith("Nella foto che hai mandato nel gruppo ti si vede così.")
    assert group.request(SECOND).photo == ()
