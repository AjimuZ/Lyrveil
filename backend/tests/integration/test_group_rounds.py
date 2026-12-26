"""The rounds of a group on a real database (T-GRP-05; ADR 0090): each member that a message calls gets its reply and
its job, a message joins the replies that still wait, the replies are written in the order of the chat, and each is cut
and checked as one of its own member. Then a group of three, where two answer at a time (T-GRP-13; ADR 0120)."""

import re

import pytest
from sqlalchemy import Connection, Engine, text

from integration.chats import SECOND, Group
from integration.test_job_queue import LLM_ONLY
from integration.test_reply_streaming import Clock, FakeRuntime, checks_of, events, stored, worker_for
from lyrveil.domain.errors import ConflictError
from lyrveil.events.hub import EventHub
from lyrveil.jobs.policy import JobKind, JobStatus
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.text_runtime import RuntimeUnavailableError
from lyrveil.services.messages import MessageService
from lyrveil.services.rounds import who_sends_photo

# What closes the prompt of a reply of a group (lyrveil.context.chat_words): it names the member that writes.
TURN = re.compile(r"Adesso tocca a te, (\w+):")


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def migrated(engine: Engine) -> Engine:
    upgrade_to_head(engine)
    return engine


def whose_turn(prompt: str) -> str:
    return str(TURN.findall(prompt)[-1])


def jobs(engine: Engine) -> list[tuple[str, str, str]]:
    """Returns the kind, the status and the character of every job, in the order in which they were queued."""
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT kind, status, character_id FROM generation_jobs ORDER BY rowid"))
        return [(row[0], row[1], row[2]) for row in rows]


def test_a_message_gets_one_reply_and_one_job_for_each_member_it_calls(migrated: Engine) -> None:
    group = Group(migrated)
    replies = group.send("Ciao a tutti!", "c-1")
    assert [reply.character_id for reply in replies] == [group.first, SECOND]
    assert group.shown() == [("Io", "Ciao a tutti!"), ("Dario", "…"), ("Chiara", "…")]
    assert jobs(migrated) == [("chat_reply", "queued", group.first), ("chat_reply", "queued", SECOND)]
    assert len({reply.job_id for reply in replies}) == 2

    # The same send again gives the same answer and writes nothing.
    assert group.send("Testo diverso", "c-1") == replies
    assert len(jobs(migrated)) == 2

    # Who opened this round closes the next one, and a member called by name answers alone.
    for reply, content in zip(replies, ("Ciao!", "Eccomi."), strict=True):
        group.finish(reply, content)
    following = group.send("Che fate?")
    assert [reply.character_id for reply in following] == [SECOND, group.first]
    for reply in following:
        group.finish(reply, "Niente.")
    assert [reply.character_id for reply in group.send("chiara, vieni?")] == [SECOND]


def test_a_message_goes_before_the_replies_that_still_wait(migrated: Engine) -> None:
    group = Group(migrated)
    dario, chiara = group.send("Ciao!", "c-1")
    # Both already wait, so naming one of them adds nothing and takes nothing away.
    assert [reply.id for reply in group.send("Dario, ci sei?", "c-2")] == [dario.id, chiara.id]
    waiting = [("Io", "Ciao!"), ("Io", "Dario, ci sei?"), ("Dario", "…"), ("Chiara", "…")]
    assert group.shown() == waiting
    seqs = [item.seq for item in group.messages.history(group.conversation_id).items]
    assert seqs == [1, 2, 3, 4]

    # Dario has answered: he answers the next message too, after Chiara, who still had to write.
    group.finish(dario, "Eccomi.")
    third = group.send("E com'è andata?", "c-3")
    assert [reply.character_id for reply in third] == [SECOND, group.first]
    assert third[0].id == chiara.id
    assert group.shown() == [
        ("Io", "Ciao!"),
        ("Io", "Dario, ci sei?"),
        ("Dario", "Eccomi."),
        ("Io", "E com'è andata?"),
        ("Chiara", "…"),
        ("Dario", "…"),
    ]
    assert len(jobs(migrated)) == 3
    # A repeated send finds the replies that follow its message now.
    assert [reply.id for reply in group.send("Ciao!", "c-1")] == [dario.id]
    assert group.send("E com'è andata?", "c-3") == third


def test_two_of_three_answer_a_message_that_names_nobody(migrated: Engine) -> None:
    group = Group(migrated)
    tessa = group.join("Tessa")
    dario, chiara = group.send("Ciao!")
    assert [dario.character_id, chiara.character_id] == [group.first, SECOND]
    # Both already wait: the next message adds nobody.
    assert [reply.id for reply in group.send("Che fate?")] == [dario.id, chiara.id]
    group.finish(dario, "Ciao!")
    group.finish(chiara, "Niente.")

    # The one that wrote last goes on, with the one that has been silent for longest.
    second = group.send("Che bella serata.")
    assert [reply.character_id for reply in second] == [SECOND, tessa]
    for reply in second:
        group.finish(reply, "Vero.")
    third = group.send("E domani?")
    assert [reply.character_id for reply in third] == [tessa, group.first]
    assert len(jobs(migrated)) == 6

    # Dario still has to write, and the word for everybody brings in the two that do not wait.
    group.finish(third[0], "Pioverà.")
    everybody = group.send("Ragazzi, ci siete?")
    assert [reply.character_id for reply in everybody] == [group.first, tessa, SECOND]
    assert everybody[0].id == third[1].id
    for reply in everybody:
        group.finish(reply, "Eccomi.")
    assert [reply.character_id for reply in group.send("Dario, e tu?")] == [group.first]


def test_the_last_writer_sends_the_photo_and_a_reply_that_failed_was_not_written(migrated: Engine) -> None:
    group = Group(migrated)
    tessa = group.join("Tessa")

    def sender(content: str) -> str:
        def work(connection: Connection) -> str:
            conversation = conversation_repository.get(connection, group.conversation_id)
            assert conversation is not None
            return who_sends_photo(connection, conversation, content)

        return read(migrated, work)

    dario, chiara = group.send("Ciao!")
    group.finish(dario, "Ciao!")
    write(migrated, lambda connection: message_repository.update_message(connection, chiara.id, status="failed"))
    assert sender("Mi mandi una foto?") == group.first
    assert sender("Tessa, mi mandi una foto?") == tessa
    assert [reply.character_id for reply in group.send("Che bella serata.")] == [group.first, SECOND]


def test_a_retry_queues_every_job_that_a_full_queue_or_a_crash_left_out(migrated: Engine) -> None:
    group = Group(migrated, JobQueue(max_active=1))
    with pytest.raises(ConflictError):
        group.send("Ciao!", "c-1")
    # There was room for one job only: neither is queued, and both replies say so.
    assert jobs(migrated) == []
    items = group.messages.history(group.conversation_id).items
    assert [item.status.value for item in items] == ["complete", "failed", "failed"]

    retried = MessageService(migrated).send(group.conversation_id, "Ciao!", client_message_id="c-1")
    assert [retried.reply.id, *(other.id for other in retried.others)] == [items[1].id, items[2].id]
    assert [reply.status.value for reply in (retried.reply, *retried.others)] == ["queued", "queued"]
    assert len(jobs(migrated)) == 2

    # The first send died before its second transaction.
    write(migrated, lambda connection: connection.execute(text("DELETE FROM generation_jobs")))
    MessageService(migrated).send(group.conversation_id, "Ci siete?", client_message_id="c-2")
    assert [character for _, _, character in jobs(migrated)] == [group.first, SECOND]


def test_only_the_last_reply_is_written_again_and_by_its_own_member(migrated: Engine) -> None:
    group = Group(migrated)
    dario, chiara = group.send("Ciao!")
    group.finish(dario, "Ciao!")
    group.finish(chiara, "Eccomi.")
    with pytest.raises(ConflictError):
        group.messages.regenerate(dario.id)
    group.messages.regenerate(chiara.id)
    assert jobs(migrated)[-1] == ("chat_regenerate", "queued", SECOND)


def test_a_reply_waits_for_the_one_before_it_also_while_that_one_waits_to_run_again(migrated: Engine) -> None:
    clock = Clock()
    group = Group(migrated, JobQueue(clock=clock))
    dario, chiara = group.send("Ciao!")

    def following() -> str | None:
        found = read(migrated, lambda connection: group.queue.next_eligible(connection, LLM_ONLY, [JobKind.CHAT_REPLY]))
        return None if found is None else found.message_id

    assert following() == dario.id
    assert dario.job_id is not None
    job_id = dario.job_id
    write(migrated, lambda connection: group.queue.start(connection, job_id, None, "genkey"))
    assert following() is None
    write(
        migrated,
        lambda connection: group.queue.fail(connection, job_id, "RUNTIME_UNAVAILABLE", "no answer", retryable=True),
    )
    assert following() is None, "Chiara must not write before Dario, who tries again in a few seconds"
    clock.advance(5)
    assert following() == dario.id
    group.finish(dario, "Ciao!")
    assert following() == chiara.id


@pytest.mark.anyio
async def test_each_member_writes_in_its_turn_and_only_for_itself(migrated: Engine) -> None:
    group = Group(migrated)
    dario, chiara = group.send("Ciao a tutti!")
    lines = {
        "Dario": "Buonasera. Oggi il mare era calmo.\nChiara: io arrivo tardi!",
        # The same words as Dario's are no repetition of her own.
        "Chiara": " Buonasera. Oggi il mare era calmo.\nUtente: bene!",
    }
    runtime = FakeRuntime(lambda name: lines[name], whose_turn)
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub)
    for _ in range(2):
        done = await scheduler.run_once()
        assert done is not None
        assert done.status is JobStatus.COMPLETED

    assert [whose_turn(request.prompt) for request in runtime.requests] == ["Dario", "Chiara"]
    first, second = runtime.requests
    assert first.stop_sequence[-3:] == ("\nUtente:", "\nChiara:", "\nChiara Riva:")
    assert second.stop_sequence[-3:] == ("\nUtente:", "\nDario:", "\nDario Venturi:")
    # A line written for somebody else ends the reply, and the second member has read the first.
    assert "Dario: Buonasera. Oggi il mare era calmo." in second.prompt
    assert "Dario: Buonasera" not in first.prompt
    for reply in (dario, chiara):
        assert stored(migrated, reply.id)[:2] == ("complete", "Buonasera. Oggi il mare era calmo.")
        assert checks_of(migrated, reply.id)["checks"] == {"V3": 1}
    typing = [data["character_id"] for kind, data in events(hub) if kind == "typing.started"]
    assert typing == [group.first, SECOND]


@pytest.mark.anyio
async def test_a_message_that_arrives_while_the_first_member_writes_is_read_by_everybody(migrated: Engine) -> None:
    group = Group(migrated)
    dario, chiara = group.send("Ciao a tutti!")
    runtime = FakeRuntime(current=whose_turn)

    def answer(name: str) -> str:
        # Runs when the generation starts, before its first token.
        if len(runtime.requests) == 1:
            assert [reply.id for reply in group.send("Che fate stasera?")] == [dario.id, chiara.id]
        return f"Sono {name} e resto a casa."

    runtime.answer = answer
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"))
    for _ in range(2):
        assert await scheduler.run_once() is not None
    assert [whose_turn(request.prompt) for request in runtime.requests] == ["Dario", "Dario", "Chiara"]
    assert ["Che fate stasera?" in request.prompt for request in runtime.requests] == [False, True, True]
    assert group.shown() == [
        ("Io", "Ciao a tutti!"),
        ("Io", "Che fate stasera?"),
        ("Dario", "Sono Dario e resto a casa."),
        ("Chiara", "Sono Chiara e resto a casa."),
    ]


@pytest.mark.anyio
async def test_a_member_that_fails_does_not_stop_the_next(migrated: Engine) -> None:
    clock = Clock()
    group = Group(migrated, JobQueue(clock=clock))
    dario, chiara = group.send("Ciao a tutti!")
    runtime = FakeRuntime(lambda name: f"Sono {name} e resto a casa.", whose_turn)
    runtime.failures += [RuntimeUnavailableError("broken"), RuntimeUnavailableError("still broken")]
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"), queue=group.queue)
    assert await scheduler.run_once() is not None
    clock.advance(5)
    assert await scheduler.run_once() is not None
    assert await scheduler.run_once() is not None
    assert [stored(migrated, reply.id)[0] for reply in (dario, chiara)] == ["failed", "complete"]
