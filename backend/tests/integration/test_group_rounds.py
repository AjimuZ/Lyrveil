"""The rounds of a group on a real database (T-GRP-05; ADR 0090): each member that a message calls gets its reply and
its job, a message joins the replies that still wait, the replies are written in the order of the chat, and each is cut
and checked as one of its own member. Then a group of three, where two answer at a time (T-GRP-13; ADR 0120), the
member that the user makes write (T-GRP-15), and the one that answers another member (T-GRP-16)."""

import re
from collections.abc import Callable

import pytest
from sqlalchemy import Connection, Engine, text

from integration.chats import SECOND, Group
from integration.test_job_queue import LLM_ONLY
from integration.test_reply_streaming import Clock, FakeRuntime, checks_of, events, params_of, stored, worker_for
from lyrveil.domain.errors import ConflictError, DomainError, NotFoundError
from lyrveil.domain.identifiers import to_utc_text
from lyrveil.domain.messages import JobRef, Message, MessageStatus
from lyrveil.events.hub import EventHub
from lyrveil.jobs.policy import JobKind, JobStatus
from lyrveil.jobs.queue import JobQueue
from lyrveil.jobs.scheduler import read, write
from lyrveil.persistence import conversations as conversation_repository
from lyrveil.persistence import messages as message_repository
from lyrveil.persistence.migrations import upgrade_to_head
from lyrveil.ports.text_runtime import RuntimeUnavailableError
from lyrveil.services import chat_inference
from lyrveil.services.conversations import ConversationService
from lyrveil.services.generation_record import Turn
from lyrveil.services.messages import MessageService
from lyrveil.services.rounds import MAX_ROUND_REPLIES, answer_question, insert_reply, who_sends_photo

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


def test_who_left_writes_no_other_version(migrated: Engine) -> None:
    """T-GRP-17: its message stays as it is, and nobody else writes it."""
    group = Group(migrated)
    group.join("Tessa")
    [reply] = group.send("Chiara, vieni?")
    group.finish(reply, "Non posso.")
    write(migrated, lambda c: conversation_repository.remove_member(c, group.conversation_id, SECOND))
    with pytest.raises(ConflictError, match="Chiara non è più nel gruppo"):
        group.messages.regenerate(reply.id)
    assert group.shown() == [("Io", "Chiara, vieni?"), ("Chiara", "Non posso.")]
    assert len(group.messages.variants(reply.id)) == 1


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


def speak(group: Group, character_id: str) -> tuple[Message, JobRef]:
    return group.messages.speak(group.conversation_id, character_id)


def test_the_user_makes_one_member_write(migrated: Engine) -> None:
    group = Group(migrated)
    tessa = group.join("Tessa")
    for reply in group.send("Che bella serata."):
        group.finish(reply, "Vero.")
    chosen, job = speak(group, tessa)
    assert (chosen.character_id, chosen.status, chosen.job_id) == (tessa, MessageStatus.QUEUED, job.id)
    assert (job.kind, job.status, job.queue_position) == ("chat_reply", "queued", 1)
    assert params_of(migrated, chosen.id) == {"turn": "user"}
    assert group.shown()[-2:] == [("Chiara", "Vero."), ("Tessa", "…")]

    # A second tap finds the reply that waits.
    again, same = speak(group, tessa)
    assert (again.id, same.id) == (chosen.id, job.id)
    assert len(jobs(migrated)) == 3
    group.finish(chosen, "Resto fuori ancora un po'.")
    # One that has already answered writes once more, and the one that wrote last goes on at the next message.
    group.finish(speak(group, group.first)[0], "Io torno a casa.")
    assert [name for name, _ in group.shown()] == ["Io", "Dario", "Chiara", "Tessa", "Dario"]
    assert [reply.character_id for reply in group.send("E domani?")] == [group.first, SECOND]


def test_a_member_that_already_waits_keeps_its_one_reply(migrated: Engine) -> None:
    group = Group(migrated)
    tessa = group.join("Tessa")
    dario, chiara = group.send("Che bella serata.")
    chosen, job = speak(group, SECOND)
    assert (chosen.id, job.id) == (chiara.id, chiara.job_id)
    assert params_of(migrated, chiara.id) == {"turn": "user"}

    # What another member asked for stays the one answer between them. Its lost job is queued.
    def ask(connection: Connection) -> Message:
        return insert_reply(connection, group.conversation_id, tessa, chiara.created_at, turn=Turn.MEMBER)

    asked = write(migrated, ask)
    chosen, job = speak(group, tessa)
    assert (chosen.id, chosen.job_id) == (asked.id, job.id)
    assert params_of(migrated, asked.id) == {"turn": "member"}
    assert [name for name, _ in group.shown()] == ["Io", "Dario", "Chiara", "Tessa"]
    assert len(jobs(migrated)) == 3

    # Of a reply that the user has just stopped nothing more comes, so the member gets another one.
    def stop(connection: Connection) -> None:
        assert dario.job_id is not None
        assert group.queue.start(connection, dario.job_id, None, "genkey") is not None
        assert group.queue.request_cancel(connection, dario.job_id) is not None

    write(migrated, stop)
    assert speak(group, group.first)[0].id != dario.id
    assert [name for name, _ in group.shown()] == ["Io", "Dario", "Chiara", "Tessa", "Dario"]


def archive(group: Group) -> None:
    ConversationService(group.engine).update(group.conversation_id, {"archived": True})


def leave(group: Group) -> None:
    write(group.engine, lambda c: conversation_repository.remove_member(c, group.conversation_id, SECOND))


def write_again(group: Group) -> None:
    group.messages.regenerate(group.messages.history(group.conversation_id).items[-1].id)


def fill_the_queue(group: Group) -> None:
    group.messages = MessageService(group.engine, JobQueue(max_active=0))


@pytest.mark.parametrize(
    ("change", "member", "refusal"),
    [
        (archive, SECOND, ConflictError),
        (leave, SECOND, NotFoundError),
        (lambda _group: None, "nobody", NotFoundError),
        # Chiara wrote last, so the new version is hers.
        (write_again, SECOND, ConflictError),
        (fill_the_queue, SECOND, ConflictError),
    ],
)
def test_a_member_that_cannot_write_now_leaves_no_message(
    migrated: Engine, change: Callable[[Group], None], member: str, refusal: type[DomainError]
) -> None:
    group = Group(migrated)
    group.join("Tessa")
    for reply in group.send("Che bella serata."):
        group.finish(reply, "Vero.")
    change(group)
    shown = group.shown()
    with pytest.raises(refusal):
        speak(group, member)
    assert group.shown() == shown
    assert len(jobs(migrated)) == (3 if change is write_again else 2)


def test_nobody_writes_where_there_is_nothing_to_answer_or_nobody_to_choose(migrated: Engine) -> None:
    group = Group(migrated)
    with pytest.raises(ConflictError):
        speak(group, SECOND)
    alone = ConversationService(migrated).create(group.first).id
    group.messages.send(alone, "Ciao!")
    with pytest.raises(ConflictError):
        group.messages.speak(alone, group.first)
    with pytest.raises(NotFoundError):
        group.messages.speak("nobody", group.first)
    assert group.shown() == []


def test_a_message_of_the_user_has_twelve_messages_of_characters_at_most(migrated: Engine) -> None:
    group = Group(migrated)
    members = [group.first, SECOND, group.join("Tessa")]
    for reply in group.send("Che bella serata."):
        group.finish(reply, "Vero.")
    while len(group.shown()) < 1 + MAX_ROUND_REPLIES:
        newest, _ = speak(group, members[len(group.shown()) % 3])
        group.finish(newest, "Vero.")
    for member in members:
        with pytest.raises(ConflictError):
            speak(group, member)

    # A message that is gone makes room for one, and while that one waits it is still the answer.
    group.messages.delete(group.messages.history(group.conversation_id).items[-1].id)
    last, _ = speak(group, group.first)
    assert speak(group, group.first)[0].id == last.id
    with pytest.raises(ConflictError):
        speak(group, SECOND)
    # The user writes, and the reply that waits is the first of a new round.
    assert [reply.id for reply in group.send("Allora buonanotte.")] == [last.id]
    assert speak(group, SECOND)[0].character_id == SECOND


def answers(group: Group, reply: Message) -> str | None:
    """Does what the job of `reply` does once it is finished, and returns the first name of the member that answers it,
    or None."""
    now = to_utc_text(group.queue.now())
    found = write(group.engine, lambda connection: answer_question(connection, group.queue, reply.id, now))
    return None if found is None else group.names[found.character_id]


def newest(group: Group) -> Message:
    return group.messages.history(group.conversation_id).items[-1]


def test_one_member_answers_another_after_each_message_of_the_user(migrated: Engine) -> None:
    group = Group(migrated)
    members = {group.first, SECOND, group.join("Tessa")}
    dario, chiara = group.send("Che bella serata.")
    group.finish(dario, "Tessa, tu che ne pensi?")
    assert answers(group, dario) == "Tessa"
    # It writes after whoever was already waiting, with a job like any other.
    assert group.shown()[2:] == [("Chiara", "…"), ("Tessa", "…")]
    tessa = newest(group)
    assert params_of(migrated, tessa.id) == {"turn": "member"}
    assert jobs(migrated)[-1] == ("chat_reply", "queued", tessa.character_id)
    assert tessa.job_id is not None

    # Neither another question nor one in the answer itself starts a second one.
    group.finish(chiara, "Dario, tu che fai?")
    assert answers(group, chiara) is None
    group.finish(tessa, "Bella. Dario, vieni anche tu?")
    assert answers(group, tessa) is None
    assert len(jobs(migrated)) == 3
    # It stays the one answer also when it is written again, or deleted.
    group.messages.regenerate(tessa.id)
    group.finish(newest(group), "Bella davvero.")
    assert answers(group, chiara) is None
    group.messages.delete(tessa.id)
    assert answers(group, chiara) is None
    assert [name for name, _ in group.shown()] == ["Io", "Dario", "Chiara"]

    # The next message of the user can have one of its own, from whoever does not answer it already.
    replies = group.send("E domani?")
    [left] = members - {reply.character_id for reply in replies}
    group.finish(replies[0], f"Lavoro. {group.names[left]}, tu che fai?")
    assert answers(group, replies[0]) == group.names[left]


def switch_off(group: Group) -> None:
    ConversationService(group.engine).update(group.conversation_id, {"group_cross_replies": False})


def ask_again(group: Group) -> None:
    write_again(group)
    group.finish(newest(group), "Tessa, tu che ne pensi?")


def cut_short(group: Group) -> None:
    reply = newest(group)
    write(group.engine, lambda c: message_repository.update_message(c, reply.id, status="interrupted"))


def let_tessa_wait(group: Group) -> None:
    [tessa] = [member for member, name in group.names.items() if name == "Tessa" and member is not None]
    speak(group, tessa)


def fill_the_round(group: Group) -> None:
    while len(group.shown()) < 1 + MAX_ROUND_REPLIES:
        group.finish(speak(group, group.first)[0], "Vero.")


def ask_the_user(group: Group) -> None:
    group.finish(newest(group), "Utente, hai sentito Tessa?")


def leave_no_room(group: Group) -> None:
    group.queue = JobQueue(max_active=0)


@pytest.mark.parametrize(
    "change",
    [
        switch_off,
        archive,
        ask_again,
        cut_short,
        let_tessa_wait,
        fill_the_round,
        ask_the_user,
        leave_no_room,
        lambda group: group.send("Ci siete?"),
        lambda group: group.messages.delete(newest(group).id),
    ],
)
def test_a_question_that_nobody_answers(migrated: Engine, change: Callable[[Group], object]) -> None:
    group = Group(migrated)
    group.join("Tessa")
    dario, chiara = group.send("Che bella serata.")
    group.finish(dario, "Vero.")
    group.finish(chiara, "Tessa, tu che ne pensi?")
    change(group)
    shown, queued = group.shown(), jobs(migrated)
    assert answers(group, chiara) is None
    assert (group.shown(), jobs(migrated)) == (shown, queued)


def test_two_characters_answer_each_other_only_when_the_user_wants_it(migrated: Engine) -> None:
    group = Group(migrated)
    [dario] = group.send("Dario, che fai?")
    group.finish(dario, "Niente. E tu, Chiara?")
    assert answers(group, dario) is None
    ConversationService(migrated).update(group.conversation_id, {"group_cross_replies": True})
    assert answers(group, dario) == "Chiara"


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


def test_a_retry_gives_no_turn_to_who_has_left_since(migrated: Engine) -> None:
    """T-GRP-17: after a full queue nobody waits, so a member that was called can leave before the message is sent
    again."""
    group = Group(migrated, JobQueue(max_active=0))
    tessa = group.join("Tessa")
    for content, key in (("Dario, Tessa, ci siete?", "c-1"), ("Tessa, ci sei?", "c-2")):
        with pytest.raises(ConflictError, match="Troppe richieste in coda"):
            group.send(content, key)
    write(migrated, lambda c: conversation_repository.remove_member(c, group.conversation_id, tessa))
    group.messages = MessageService(migrated)

    [reply] = group.send("Dario, Tessa, ci siete?", "c-1")
    assert (reply.character_id, reply.status) == (group.first, MessageStatus.QUEUED)
    with pytest.raises(ConflictError, match="Tessa non è più nel gruppo"):
        group.send("Tessa, ci sei?", "c-2")
    assert jobs(migrated) == [("chat_reply", "queued", group.first)]
    assert group.shown() == [
        ("Io", "Dario, Tessa, ci siete?"),
        ("Dario", "…"),
        ("Tessa", ""),
        ("Io", "Tessa, ci sei?"),
        ("Tessa", ""),
    ]


def test_a_repeated_send_still_finds_the_reply_of_who_has_left(migrated: Engine) -> None:
    group = Group(migrated)
    group.join("Tessa")
    [reply] = group.send("Chiara, vieni?", "c-1")
    group.finish(reply, "Non posso.")
    leave(group)
    [again] = group.send("Chiara, vieni?", "c-1")
    assert (again.id, again.content) == (reply.id, "Non posso.")
    assert len(jobs(migrated)) == 1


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
async def test_the_member_that_the_user_chose_reads_the_replies_before_its_own(migrated: Engine) -> None:
    group = Group(migrated)
    tessa = group.join("Tessa")
    group.send("Che bella serata.")
    chosen, _ = speak(group, tessa)
    runtime = FakeRuntime(lambda name: f"Sono {name} e resto a casa.", whose_turn)
    _, scheduler = worker_for(migrated, runtime, EventHub("boot"))
    for _ in range(3):
        assert await scheduler.run_once() is not None
    assert [whose_turn(request.prompt) for request in runtime.requests] == ["Dario", "Chiara", "Tessa"]
    prompt = runtime.requests[-1].prompt
    assert "Utente: Che bella serata." in prompt
    for name in ("Dario", "Chiara"):
        assert f"{name}: Sono {name} e resto a casa." in prompt
    assert stored(migrated, chosen.id)[:2] == ("complete", "Sono Tessa e resto a casa.")
    assert params_of(migrated, chosen.id)["turn"] == "user"


@pytest.mark.anyio
async def test_a_member_that_is_asked_something_reads_the_question_and_answers_it(migrated: Engine) -> None:
    group = Group(migrated)
    tessa = group.join("Tessa")
    group.send("Che bella serata.")
    lines = {
        "Dario": "Vero. Tessa, tu che fai domani?",
        "Chiara": "Io lavoro. E tu, Dario?",
        "Tessa": "Dormo fino a tardi. E tu, Chiara?",
    }
    runtime = FakeRuntime(lambda name: lines[name], whose_turn)
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, runtime, hub)
    while await scheduler.run_once() is not None:
        pass
    assert group.shown() == [("Io", "Che bella serata."), *lines.items()]
    assert "Dario: Vero. Tessa, tu che fai domani?" in runtime.requests[-1].prompt
    # The mark of the finished reply is what stops the next question, so it survives the run.
    answer = newest(group)
    assert params_of(migrated, answer.id)["turn"] == "member"
    assert "turn" not in params_of(migrated, group.messages.history(group.conversation_id).items[1].id)

    # The empty message is announced once, right after the reply that asks.
    told = events(hub)
    kinds = [kind for kind, _ in told]
    assert kinds.count("message.created") == 1
    place = kinds.index("message.created")
    assert kinds[place - 1] == "message.completed"
    created = told[place][1]["message"]
    assert (created["id"], created["character_id"]) == (answer.id, tessa)
    assert (created["status"], created["content"]) == ("queued", "")
    assert created["job_id"] is not None


@pytest.mark.anyio
async def test_a_reply_is_finished_also_when_its_question_cannot_be_passed_on(
    migrated: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise RuntimeError("no room on the disk")

    monkeypatch.setattr(chat_inference, "answer_question", broken)
    group = Group(migrated)
    group.join("Tessa")
    dario, _ = group.send("Che bella serata.")
    hub = EventHub("boot")
    _, scheduler = worker_for(migrated, FakeRuntime(lambda _name: "Tessa, tu che ne pensi?", whose_turn), hub)
    done = await scheduler.run_once()
    assert done is not None
    assert done.status is JobStatus.COMPLETED
    assert stored(migrated, dario.id)[0] == "complete"
    assert "message.created" not in [kind for kind, _ in events(hub)]
    assert [name for name, _ in group.shown()] == ["Io", "Dario", "Chiara"]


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
